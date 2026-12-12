"""The Anthropic Messages driver: an `LLMAdapter` over an injected transport (no key here)."""
import json

from application.agent import Usage
from infrastructure.llm.adapter import LLMResponse, ToolCall, malformed
from infrastructure.llm.wire import exchange, token_count

URL = "https://api.anthropic.com/v1/messages"
HEADERS = {"content-type": "application/json", "anthropic-version": "2023-06-01"}
MAX_TOKENS = 4096


def wire_messages(messages):
    """The system prompt and the messages: tool results of one round share one user message."""
    system, wire, results = [], [], []
    for message in messages:
        role = message["role"]
        if role == "tool":
            results.append({"type": "tool_result", "tool_use_id": message["tool_call_id"],
                            "content": message["content"]})
            continue
        if results:
            wire.append({"role": "user", "content": results})
            results = []
        if role == "system":
            system.append(message["content"])
        elif role == "user":
            wire.append({"role": "user", "content": message["content"]})
        elif role == "assistant" and message.get("tool_calls"):
            blocks = [{"type": "text", "text": message["content"]}] if message["content"] else []
            blocks += [{"type": "tool_use", "id": call["id"], "name": call["name"],
                        "input": call["arguments"]} for call in message["tool_calls"]]
            wire.append({"role": "assistant", "content": blocks})
        elif role == "assistant":
            wire.append({"role": "assistant", "content": message["content"]})
        else:
            raise malformed("unknown message role")
    if results:
        wire.append({"role": "user", "content": results})
    return "\n\n".join(system), wire


def parse_usage(data):
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    total = token_count(usage.get("input_tokens"))
    if total is not None:  # cache reads and writes are billed input too, counted once
        total += sum(token_count(usage.get(key)) or 0 for key in (
            "cache_creation_input_tokens", "cache_read_input_tokens"))
    return Usage(total, token_count(usage.get("output_tokens")))


def normalize(data):
    content = data.get("content")
    if not (data.get("type") == "message" and isinstance(content, list)
            and all(isinstance(block, dict) for block in content)):
        raise malformed("the answer is not a message with content blocks")
    usage, stop = parse_usage(data), data.get("stop_reason")
    uses = [block for block in content if block.get("type") == "tool_use"]
    if stop == "refusal":
        return LLMResponse("refusal", usage=usage)
    if stop == "tool_use":
        if not uses:
            raise malformed("tool calls are missing")
        return LLMResponse("tool_calls", usage=usage, tool_calls=[
            ToolCall(use.get("id"), use.get("name"), use.get("input")) for use in uses])
    if stop != "end_turn":
        return LLMResponse("incomplete", usage=usage)
    if uses:
        raise malformed("a final answer and tool calls together")
    texts = [block.get("text") for block in content if block.get("type") == "text"]
    text = "".join(t for t in texts if isinstance(t, str))
    return LLMResponse("final", text, usage=usage) if text else LLMResponse(
        "incomplete", usage=usage)


class AnthropicMessagesAdapter:
    def __init__(self, model, transport):
        self.model, self.transport = model, transport

    def complete(self, messages, response_schema, tools, timeout):
        system, wire = wire_messages(messages)
        body = {"model": self.model, "max_tokens": MAX_TOKENS, "messages": wire,
                "output_config": {"format": {"type": "json_schema", "schema": response_schema}}}
        if system:
            body["system"] = system
        if tools:
            body["tools"] = [{"name": t["name"], "description": t["description"],
                              "input_schema": t["parameters"], "strict": True} for t in tools]
        data = exchange("anthropic", self.transport, timeout, url=URL, headers=HEADERS,
                        body=json.dumps(body).encode())
        return normalize(data)
