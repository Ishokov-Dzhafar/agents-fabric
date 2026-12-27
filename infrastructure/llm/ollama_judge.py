"""The judge's model: a local Ollama chat, on loopback only (docs/plans/e13/spec.md §5)."""
import http.client
import json

from domain.agent import AgentDecision, LLMCallResult, TokenUsage, ToolSpec
from infrastructure.retrieval.ollama import HOST, MAX_RESPONSE_BYTES, PORT, RETRIES, Transport

TIMEOUT = 300.0  # a chat loads the model and generates text: the embedding timeout is too short
NUM_CTX = 16384
SCHEMA = {
    "type": "object",
    "properties": {"reasoning": {"type": "string"},
                   "verdict": {"type": "string", "enum": ["PASS", "FAIL"]}},
    "required": ["reasoning", "verdict"],
    "additionalProperties": False,
}


def http_transport(method: str, path: str, body: bytes | None) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection(HOST, PORT, timeout=TIMEOUT)
    try:
        connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, response.read(MAX_RESPONSE_BYTES + 1)
    finally:
        connection.close()


def _parse(payload: bytes) -> LLMCallResult:
    try:
        if len(payload) > MAX_RESPONSE_BYTES:
            raise ValueError
        reply = json.loads(payload)
        text = reply["message"]["content"]
        if not isinstance(text, str):
            raise TypeError
    except (KeyError, TypeError, ValueError, RecursionError):
        return LLMCallResult(None, None, "judge_invalid")
    try:
        usage = TokenUsage(reply.get("prompt_eval_count"), reply.get("eval_count"))
    except ValueError:  # missing or invalid counts: unknown, not zero
        usage = None
    return LLMCallResult(AgentDecision("final", text=text), usage, None)


class OllamaJudge:
    """An `LLMPort` for the judge. It offers the model no tools."""

    def __init__(self, model: str, transport: Transport = http_transport):
        name = (model or "").strip().casefold()
        if not name or name.endswith(("-cloud", ":cloud")):
            raise ValueError("the judge needs the name of a local Ollama model, not a cloud one")
        self._model, self._transport = model, transport

    def complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult:
        body = json.dumps({"model": self._model, "messages": messages, "stream": False,
                           "format": SCHEMA, "truncate": False, "shift": False,  # too long: error
                           "options": {"temperature": 0, "num_ctx": NUM_CTX}}).encode()
        for _ in range(RETRIES + 1):
            try:
                status, payload = self._transport("POST", "/api/chat", body)
            except (OSError, http.client.HTTPException):
                continue
            if 500 <= status < 600:
                continue
            if 200 <= status < 300:
                return _parse(payload)
            break
        return LLMCallResult(None, None, "judge_unavailable")
