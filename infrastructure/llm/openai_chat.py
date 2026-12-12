"""The OpenAI Chat Completions driver: an `LLMAdapter` over an injected transport (no key here)."""
import json

from application.agent import Usage
from infrastructure.llm.adapter import LLMResponse, ToolCall, malformed
from infrastructure.llm.wire import exchange, token_count

URL = "https://api.openai.com/v1/chat/completions"
MAX_COMPLETION_TOKENS = 8192  # reasoning tokens count against it


def strict_function(tool):
    parameters = tool["parameters"]
    properties = parameters.get("properties")
    if not (parameters.get("type") == "object" and parameters.get("additionalProperties") is False
            and isinstance(properties, dict)
            and set(parameters.get("required", ())) == set(properties)):
        raise malformed("a tool schema is not strict-compatible")
    return {"type": "function", "function": {
        "name": tool["name"], "description": tool["description"], "strict": True,
        "parameters": parameters}}


def wire_messages(messages):
    known, wire = set(), []
    for message in messages:
        if message["role"] == "assistant" and message.get("tool_calls"):
            known |= {call["id"] for call in message["tool_calls"]}
            message = {"role": "assistant", "content": message.get("content"), "tool_calls": [
                {"id": call["id"], "type": "function", "function": {
                    "name": call["name"], "arguments": json.dumps(call["arguments"])}}
                for call in message["tool_calls"]]}
        elif message["role"] == "tool" and message["tool_call_id"] not in known:
            raise malformed("a tool result has no matching tool call")
        wire.append(dict(message))
    return wire


def parse_call(raw):
    function = raw.get("function") if isinstance(raw, dict) else None
    if not isinstance(function, dict):
        raise malformed("malformed tool call")
    try:
        arguments = json.loads(function.get("arguments"))
    except (TypeError, ValueError):
        raise malformed("tool arguments are not JSON") from None
    return ToolCall(raw.get("id"), function.get("name"), arguments)


def choice_message(data):
    choices = data.get("choices")
    if not (isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict)
            and isinstance(choices[0].get("message"), dict)):
        raise malformed("the answer needs exactly one choice with a message")
    return choices[0]["message"], choices[0].get("finish_reason")


def parse_usage(data):
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return Usage(token_count(usage.get("prompt_tokens")),
                 token_count(usage.get("completion_tokens")))


def normalize(data):
    message, finish = choice_message(data)
    usage = parse_usage(data)
    refusal = message.get("refusal")
    if (isinstance(refusal, str) and refusal) or finish == "content_filter":
        return LLMResponse("refusal", usage=usage)
    if finish not in ("stop", "tool_calls"):
        return LLMResponse("incomplete", usage=usage)
    raw_calls, content = message.get("tool_calls"), message.get("content")
    if raw_calls is not None and not isinstance(raw_calls, list):
        raise malformed("tool calls are not a list")
    if raw_calls:
        if content:
            raise malformed("a final answer and tool calls together")
        return LLMResponse("tool_calls", tool_calls=[parse_call(c) for c in raw_calls],
                           usage=usage)
    if finish == "tool_calls":
        raise malformed("tool calls are missing")
    if isinstance(content, str) and content:
        return LLMResponse("final", content, usage=usage)
    return LLMResponse("incomplete", usage=usage)


class OpenAIChatAdapter:
    def __init__(self, model, transport):
        self.model, self.transport = model, transport

    def complete(self, messages, response_schema, tools, timeout):
        body = {"model": self.model, "n": 1, "max_completion_tokens": MAX_COMPLETION_TOKENS,
                "messages": wire_messages(messages),
                "response_format": {"type": "json_schema", "json_schema": {
                    "name": "response", "strict": True, "schema": response_schema}}}
        if tools:
            body["tools"] = [strict_function(tool) for tool in tools]
        data = exchange("openai", self.transport, timeout, url=URL,
                        headers={"Content-Type": "application/json"},
                        body=json.dumps(body).encode())
        return normalize(data)
