"""The Gemini API driver (generateContent): an `LLMAdapter` over an injected transport.

The transport holds the key and adds its header; nothing here sees or sends it. A thoughtSignature
of a function call is kept per call id and put back when the history is replayed.
"""
import json
import re

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm.adapter import LLMResponse, ToolCall, malformed
from infrastructure.llm.openai_chat import strict_function
from infrastructure.llm.wire import exchange, token_count

# A model name is a URL path segment: lower-case letters, digits, dots and dashes, no "..".
SAFE_MODEL = re.compile(r"(?!.*\.\.)[a-z0-9][a-z0-9.-]{0,63}")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
MAX_OUTPUT_TOKENS = 8192  # thinking tokens count against it
# The schema keywords the service honours; it silently drops the others.
KEYWORDS = {"type", "title", "description", "properties", "required", "additionalProperties",
            "enum", "format", "minimum", "maximum", "items", "prefixItems", "minItems",
            "maxItems"}
PART_KEYS = {"text", "thought", "thoughtSignature", "functionCall"}
FILTERED = ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY",
            "IMAGE_PROHIBITED_CONTENT")


def check_schema(node):
    if not isinstance(node, dict):
        return
    if set(node) - KEYWORDS:
        raise malformed("the response schema uses a keyword the service does not honour")
    for sub in node.get("properties", {}).values():
        check_schema(sub)
    for sub in node.get("prefixItems", ()):
        check_schema(sub)
    check_schema(node.get("items"))
    check_schema(node.get("additionalProperties"))


def parse_usage(data):
    usage = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
    out = token_count(usage.get("candidatesTokenCount"))
    thoughts = usage.get("thoughtsTokenCount")  # billed as output, not in the candidates count
    if thoughts is not None:
        thoughts = token_count(thoughts)
        out = None if out is None or thoughts is None else out + thoughts
    return Usage(token_count(usage.get("promptTokenCount")), out)


class GeminiApiAdapter:
    def __init__(self, model, transport):
        if not (isinstance(model, str) and SAFE_MODEL.fullmatch(model)):
            raise AgentError("the Gemini model name is not a safe path segment", None, None,
                             ErrorCategory.POLICY)
        self.model, self.transport = model, transport
        self.issued = 0
        self.synthetic = set()  # the call ids made here: Google never sees them
        self.signatures = {}  # call id -> thoughtSignature

    def wire_contents(self, messages):
        system, contents, results, names = [], [], [], {}
        for message in messages:
            role = message["role"]
            if role == "tool":
                call_id = message["tool_call_id"]
                if call_id not in names:
                    raise malformed("a tool result has no matching tool call")
                answer = {"name": names[call_id], "response": {"result": message["content"]}}
                if call_id not in self.synthetic:
                    answer["id"] = call_id
                results.append({"functionResponse": answer})
                continue
            if results:
                contents.append({"role": "user", "parts": results})
                results = []
            if role == "system":
                system.append(message["content"])
            elif role == "user":
                contents.append({"role": "user", "parts": [{"text": message["content"]}]})
            elif role == "assistant":
                parts = [{"text": message["content"]}] if message["content"] else []
                for call in message.get("tool_calls") or ():
                    names[call["id"]] = call["name"]
                    part = {"functionCall": {"name": call["name"], "args": call["arguments"]}}
                    if call["id"] not in self.synthetic:
                        part["functionCall"]["id"] = call["id"]
                    if call["id"] in self.signatures:
                        part["thoughtSignature"] = self.signatures[call["id"]]
                    parts.append(part)
                contents.append({"role": "model", "parts": parts})
            else:
                raise malformed("unknown message role")
        if results:
            contents.append({"role": "user", "parts": results})
        return "\n\n".join(system), contents

    def parse_call(self, part):
        raw = part["functionCall"]
        if not isinstance(raw, dict):
            raise malformed("malformed tool call")
        if "id" in raw:
            call_id = raw["id"]
        else:
            self.issued += 1
            call_id = f"gemini-call-{self.issued}"
            self.synthetic.add(call_id)
        call = ToolCall(call_id, raw.get("name"), raw.get("args", {}))
        if "thoughtSignature" in part:
            self.signatures[call_id] = part["thoughtSignature"]
        return call

    def normalize(self, data):
        usage = parse_usage(data)
        feedback = data.get("promptFeedback", {})
        if not isinstance(feedback, dict):
            raise malformed("the prompt feedback is not an object")
        if feedback.get("blockReason") not in (None, "BLOCK_REASON_UNSPECIFIED"):
            return LLMResponse("refusal", usage=usage)
        candidates = data.get("candidates")
        if not (isinstance(candidates, list) and len(candidates) == 1
                and isinstance(candidates[0], dict)):
            raise malformed("the answer needs exactly one candidate")
        finish = candidates[0].get("finishReason")
        if finish in FILTERED:
            return LLMResponse("refusal", usage=usage)
        if finish != "STOP":
            return LLMResponse("incomplete", usage=usage)
        content = candidates[0].get("content", {})
        parts = content.get("parts", []) if isinstance(content, dict) else None
        if not (isinstance(parts, list) and all(
                isinstance(part, dict) and set(part) <= PART_KEYS for part in parts)):
            raise malformed("the candidate content is malformed")
        calls = [self.parse_call(part) for part in parts if "functionCall" in part]
        if calls:
            return LLMResponse("tool_calls", tool_calls=calls, usage=usage)
        text = "".join(part["text"] for part in parts
                       if isinstance(part.get("text"), str) and not part.get("thought"))
        return LLMResponse("final", text, usage=usage) if text else LLMResponse(
            "incomplete", usage=usage)

    def complete(self, messages, response_schema, tools, timeout):
        check_schema(response_schema)
        declarations = [{"name": tool["name"], "description": tool["description"],
                         "parametersJsonSchema": strict_function(tool)["function"]["parameters"]}
                        for tool in tools or ()]
        system, contents = self.wire_contents(messages)
        body = {"contents": contents, "generationConfig": {
            "responseMimeType": "application/json", "responseJsonSchema": response_schema,
            "candidateCount": 1, "maxOutputTokens": MAX_OUTPUT_TOKENS}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if declarations:
            body["tools"] = [{"functionDeclarations": declarations}]
        data = exchange("gemini", self.transport, timeout, url=URL.format(self.model),
                        headers={"content-type": "application/json"},
                        body=json.dumps(body).encode())
        return self.normalize(data)
