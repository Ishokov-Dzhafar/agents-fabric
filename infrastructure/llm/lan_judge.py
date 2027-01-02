"""The judge's model on the private network, Anthropic Messages API (docs/plans/e13/spec.md §5)."""
import http.client
import ipaddress
import json
import re
from collections.abc import Callable
from urllib.parse import urlsplit

from domain.agent import AgentDecision, LLMCallResult, TokenUsage, ToolSpec
from infrastructure.retrieval.ollama import MAX_RESPONSE_BYTES, RETRIES

TIMEOUT = 300.0  # a local model loads and generates text
MAX_TOKENS = 4000
NETWORKS = tuple(map(ipaddress.ip_network, (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "::1/128")))
# the server has no structured-output switch, so the prompt has to ask for the shape
JSON_ONLY = ('\n\nReply with only the JSON object, no other text: "reasoning" first, at most '
             '80 words, then "verdict".')
THINK = re.compile(r"\A<think>.*?</think>", re.DOTALL)
FENCE = re.compile(r"```(?:json)?\n(.*)\n```", re.DOTALL)
FINISHED = ("end_turn", "stop_sequence")

Transport = Callable[[str, str, bytes, dict[str, str]], tuple[int, bytes]]


def http_transport(method: str, url: str, body: bytes,
                   headers: dict[str, str]) -> tuple[int, bytes]:
    """One request straight to the address of `url`: no proxy, no redirect."""
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    connection_type = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    # an explicit port: without one http.client would read it out of an IPv6 address
    connection = connection_type(parts.hostname, parts.port or (443 if secure else 80),
                                 timeout=TIMEOUT)
    try:
        connection.request(method, parts.path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.read(MAX_RESPONSE_BYTES + 1)
    finally:
        connection.close()


def _private(url: str) -> bool:
    """`http(s)` to a literal private or loopback address or `localhost`, and nothing else."""
    if not (url.isascii() and url.isprintable()) or any(char in url for char in " \\?#"):
        return False
    try:
        parts = urlsplit(url)
        if (parts.scheme not in ("http", "https") or "@" in parts.netloc or not parts.hostname
                or parts.port == 0):  # reading the port raises on an invalid one
            return False
        if parts.hostname == "localhost":
            return True
        address = ipaddress.ip_address(parts.hostname)  # a host name is not resolved
    except ValueError:
        return False
    return any(address in network for network in NETWORKS)


def _answer(text: str) -> str:
    """The reply as one JSON object, after at most a leading `<think>` block and one code fence.

    Nothing else may surround it: a judge that quotes the artifact's object must not pass it.
    """
    text = THINK.sub("", text.strip()).strip()
    if fenced := FENCE.fullmatch(text):
        text = fenced[1].strip()
    if not text.startswith("{"):
        raise ValueError
    json.loads(text)  # refuses anything after the object; duplicate keys are LLMJudge's check
    return text


def _parse(payload: bytes) -> LLMCallResult:
    try:
        if len(payload) > MAX_RESPONSE_BYTES:
            raise ValueError
        reply = json.loads(payload)
        blocks = reply["content"]
        if reply.get("stop_reason", "end_turn") not in FINISHED:
            raise ValueError
        text = _answer("".join(block["text"] for block in blocks if block["type"] == "text"))
    except (KeyError, TypeError, ValueError, RecursionError):
        return LLMCallResult(None, None, "judge_invalid")
    usage = reply.get("usage")
    try:
        usage = TokenUsage(usage["input_tokens"], usage["output_tokens"])
    except (KeyError, TypeError, ValueError):  # missing or invalid counts: unknown, not zero
        usage = None
    return LLMCallResult(AgentDecision("final", text=text), usage, None)


class LanJudge:
    """An `LLMPort` for the judge. It offers the model no tools."""

    def __init__(self, url: str, model: str, key: str, transport: Transport = http_transport):
        # no message repeats a value: the URL may carry a password and the key is a secret
        if not _private(url or ""):
            raise ValueError("FACTORY_JUDGE_URL must be http(s) to a private or loopback IP "
                             "address or localhost, without user, query or fragment")
        if not (model or "").strip():
            raise ValueError("set FACTORY_JUDGE_MODEL to the model of the judge's server")
        if not ((key or "").strip() and key.isascii() and key.isprintable()):
            raise ValueError("set FACTORY_JUDGE_API_KEY to printable ASCII")
        self._url, self._model, self._key = f"{url.rstrip('/')}/v1/messages", model, key
        self._transport = transport

    def complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult:
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        body = json.dumps({
            "model": self._model, "max_tokens": MAX_TOKENS, "temperature": 0,
            "system": system + JSON_ONLY,
            "messages": [m for m in messages if m["role"] != "system"]}).encode()
        headers = {"Content-Type": "application/json", "anthropic-version": "2023-06-01",
                   "x-api-key": self._key, "Authorization": f"Bearer {self._key}"}
        for _ in range(RETRIES + 1):
            try:
                status, payload = self._transport("POST", self._url, body, headers)
            except (OSError, http.client.HTTPException):
                continue
            if 500 <= status < 600:
                continue
            if 200 <= status < 300:
                return _parse(payload)
            break
        return LLMCallResult(None, None, "judge_unavailable")
