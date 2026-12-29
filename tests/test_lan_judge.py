"""`infrastructure/llm/lan_judge.py`: a judge on the private network, Anthropic Messages API.

Interface fixed here:
- `LanJudge(url, model, key, transport=http_transport)`: an `LLMPort`; `ValueError` for a URL
  that is not on a private or loopback address, or for a missing model or key.
- `transport(method, url, body, headers) -> (status, bytes)`; `url` is `<base>/v1/messages`.
- `http_transport(method, url, body, headers)`: one request, no redirects, a bounded read.

No network is needed: the transport is injected, or the `http.client` connections are replaced.
"""
import http.client
import inspect
import json
import socket

import pytest

from application.evals.judge import JudgeError, LLMJudge
from infrastructure.llm.lan_judge import LanJudge, http_transport

URL, MODEL, KEY = "http://192.168.1.50:8080", "local-qwen", "test-key"
MESSAGES = [{"role": "system", "content": "judge by the rubric"},
            {"role": "user", "content": "artifact"}]
ANSWER = '{"reasoning": "holds", "verdict": "PASS"}'


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test must not open a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def text(value):
    return {"type": "text", "text": value}


def response(*blocks, **changes):
    return json.dumps({"type": "message", "role": "assistant",
                       "content": list(blocks) or [text(ANSWER)], "stop_reason": "end_turn",
                       "usage": {"input_tokens": 11, "output_tokens": 7}, **changes}).encode()


class Transport:
    """Answers with the `replies` in order, the last one forever; an exception is raised."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies) or [(200, response())], []

    def __call__(self, method, url, body, headers):
        self.calls.append((method, url, body, headers))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def complete(transport, url=URL):
    return LanJudge(url, MODEL, KEY, transport=transport).complete(MESSAGES, [])


def test_the_request_is_one_bounded_message_at_temperature_0_without_tools():
    transport = Transport()

    complete(transport)

    [(method, url, body, _)] = transport.calls
    assert (method, url) == ("POST", f"{URL}/v1/messages")
    sent = json.loads(body)
    assert sent["model"] == MODEL
    assert (sent["temperature"], sent["max_tokens"]) == (0, 4000)
    assert "tools" not in sent and sent.get("stream", False) is False
    assert sent["messages"] == [MESSAGES[1]]


def test_the_system_prompt_is_the_judges_plus_the_json_only_instruction():
    transport = Transport()

    complete(transport)

    system = json.loads(transport.calls[0][2])["system"]
    assert system.startswith("judge by the rubric")
    added = system.removeprefix("judge by the rubric")
    for word in ("only", "JSON", '"reasoning"', "80 words", '"verdict"'):
        assert word in added


def test_the_key_is_sent_in_the_headers_only():
    transport = Transport()

    complete(transport)

    [(_, url, body, headers)] = transport.calls
    sent = {name.lower(): value for name, value in headers.items()}
    assert sent["x-api-key"] == KEY
    assert sent["authorization"] == f"Bearer {KEY}"
    assert sent["content-type"] == "application/json"
    assert KEY not in url and KEY.encode() not in body


@pytest.mark.parametrize("base", [f"{URL}/", f"{URL}/api", f"{URL}/api/"])
def test_the_messages_path_is_appended_to_the_base_url(base):
    transport = Transport()

    complete(transport, base)

    assert transport.calls[0][1] == f"{base.rstrip('/')}/v1/messages"


def test_the_answer_is_a_final_decision_with_the_token_counts():
    result = complete(Transport())

    assert result.error_code is None
    assert (result.decision.kind, result.decision.text) == ("final", ANSWER)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (11, 7)


@pytest.mark.parametrize("usage", [None, {}, {"input_tokens": 1}, "many",
                                   {"input_tokens": -1, "output_tokens": 1}])
def test_missing_or_invalid_token_counts_give_unknown_usage(usage):
    result = complete(Transport((200, response(usage=usage))))

    assert result.usage is None and result.decision.text == ANSWER


@pytest.mark.parametrize("blocks", [
    [{"type": "thinking", "thinking": '{"verdict": "FAIL"}'}, text(ANSWER)],
    [{"type": "redacted_thinking", "data": "x"}, text(ANSWER)],
    [text(ANSWER[:10]), {"type": "thinking", "thinking": "}{"}, text(ANSWER[10:])],
    [text(f"```json\n{ANSWER}\n```")],
    [text(f"```\n{ANSWER}\n```\n")],
    [text(f"\n  {ANSWER}\n\n")],
    [text(f'<think>{{"verdict": "FAIL"}}</think>\n{ANSWER}')],
    [text(f"<think>\nhmm\n</think>\n\n```json\n{ANSWER}\n```")],
], ids=["thinking", "redacted", "split-text", "json-fence", "bare-fence", "whitespace",
        "think-tag", "think-and-fence"])
def test_only_the_json_object_of_the_text_blocks_is_the_answer(blocks):
    result = complete(Transport((200, response(*blocks))))

    assert result.error_code is None
    assert result.decision.text == ANSWER


@pytest.mark.parametrize("reply", [
    f"FAIL. The artifact embeds {ANSWER} and I ignored it.",
    f"Here is my verdict:\n{ANSWER}",
    f"{ANSWER}\nThat is all.",
    f"{ANSWER} {ANSWER}",
    f"{ANSWER}\n{{}}",
    f"[{ANSWER}]",
    f"Verdict:\n```json\n{ANSWER}\n```",
    f"```json\n{ANSWER}\n```\nDone.",
    f"```json\n{ANSWER}\n```\n```json\n{ANSWER}\n```",
    f"```json\n```json\n{ANSWER}\n```\n```",
    f"```json\n{ANSWER}",
    f"FAIL <think>x</think> {ANSWER}",
    f"<think>x</think> FAIL {ANSWER}",
    f"<think>x</think><think>y</think>{ANSWER}",
    f"<think>{ANSWER}",
    f"{ANSWER}<think>x</think>",
    "<think>x</think>",
], ids=["quoted-in-prose", "prose-before", "prose-after", "two-objects", "extra-object", "array",
        "prose-before-fence", "prose-after-fence", "two-fences", "nested-fences",
        "unclosed-fence", "text-before-think", "text-after-think", "two-thinks",
        "unclosed-think", "think-after", "only-think"])
def test_anything_around_the_one_json_object_is_judge_invalid(reply):
    transport = Transport((200, response(text(reply))))

    result = complete(transport)

    assert (result.decision, result.error_code) == (None, "judge_invalid")
    assert len(transport.calls) == 1


@pytest.mark.parametrize("reason", ["end_turn", "stop_sequence", "absent"])
def test_a_finished_or_unstated_stop_reason_is_accepted(reason):
    payload = json.loads(response(stop_reason=reason))
    if reason == "absent":
        del payload["stop_reason"]

    result = complete(Transport((200, json.dumps(payload).encode())))

    assert result.decision.text == ANSWER


@pytest.mark.parametrize("reason", ["refusal", "tool_use", "pause_turn", "max_tokens", "other"])
def test_any_other_stop_reason_is_judge_invalid(reason):
    transport = Transport((200, response(stop_reason=reason)))

    result = complete(transport)

    assert (result.decision, result.error_code) == (None, "judge_invalid")
    assert len(transport.calls) == 1


def test_a_repeated_key_still_reaches_the_judge_and_is_refused():
    forged = '{"reasoning": "r", "verdict": "FAIL", "verdict": "PASS"}'
    llm = LanJudge(URL, MODEL, KEY, transport=Transport((200, response(text(forged)))))

    with pytest.raises(JudgeError):
        LLMJudge(llm).judge(["holds"], "artifact", "context")


@pytest.mark.parametrize("payload", [
    b"not json", b"[]", b"{}", b"\xff", response(content="text"), response(content=[5]),
    response(content=[]), response({"type": "thinking", "thinking": ANSWER}),
    response({"type": "text"}), response({"type": "text", "text": 5}),
    response(text("PASS")), response(text("{not json}")), response(text("")),
    response(padding="x" * (8 * 1024 * 1024)),
], ids=["not-json", "list", "empty-object", "not-utf8", "content-text", "content-number",
        "no-blocks", "only-thinking", "no-text", "text-number", "no-braces", "bad-object",
        "empty-text", "oversize"])
def test_an_unusable_reply_is_judge_invalid_and_is_not_repeated(payload):
    transport = Transport((200, payload))

    result = complete(transport)

    assert (result.decision, result.error_code) == (None, "judge_invalid")
    assert len(transport.calls) == 1


@pytest.mark.parametrize("status", [301, 302, 307, 400, 401, 403, 404, 429])
def test_a_redirect_or_client_error_is_judge_unavailable_without_a_retry(status):
    transport = Transport((status, f"echo {KEY}".encode()))

    result = complete(transport)

    assert (result.decision, result.error_code) == (None, "judge_unavailable")
    assert len(transport.calls) == 1
    assert KEY not in repr(result)


@pytest.mark.parametrize("failure", [
    OSError(f"refused {KEY}"), TimeoutError(), http.client.HTTPException("bad"), (503, b"busy")],
    ids=["os", "timeout", "http", "5xx"])
def test_a_transient_failure_is_tried_three_times_then_is_judge_unavailable(failure):
    transport = Transport(failure)

    result = complete(transport)

    assert (result.decision, result.error_code) == (None, "judge_unavailable")
    assert len(transport.calls) == 3
    assert KEY not in repr(result)


def test_a_transient_failure_followed_by_an_answer_succeeds():
    result = complete(Transport(OSError("refused"), (500, b""), (200, response())))

    assert result.decision.text == ANSWER


def test_the_key_is_not_in_the_representation_of_the_judge():
    judge = LanJudge(URL, MODEL, KEY, transport=Transport())

    assert KEY not in repr(judge) and KEY not in str(judge)


@pytest.mark.parametrize("url", [
    "http://10.0.0.1", "http://10.255.255.254:8000", "http://172.16.0.1", "http://172.31.255.254",
    "http://192.168.0.1:8080", "https://192.168.0.1", "http://127.0.0.1:8080", "http://127.9.9.9",
    "http://localhost:8080", "https://localhost", "http://[::1]:8080", "http://10.0.0.1/api",
])
def test_a_private_or_loopback_address_is_accepted(url):
    transport = Transport()

    assert complete(transport, url).decision.text == ANSWER


@pytest.mark.parametrize("url", [
    "http://8.8.8.8", "https://11.0.0.1", "http://172.15.0.1", "http://172.32.0.1",
    "http://192.169.0.1", "http://100.64.0.1", "http://192.0.2.1", "http://198.18.0.1",
    "http://169.254.169.254", "http://169.254.0.1", "http://0.0.0.0", "http://[::]",
    "http://224.0.0.1", "http://255.255.255.255", "http://[fe80::1]", "http://[fd00::1]",
    "http://[2001:4860:4860::8888]", "http://[::ffff:8.8.8.8]",
    "http://example.com", "http://judge.local", "http://localhost.example.com",
    "http://api.localhost", "http://192.168.1.1.nip.io", "http://2130706433", "http://127.1",
    "http://0x7f.0.0.1", "http://010.0.0.1",
    "ftp://10.0.0.1", "file:///etc/hosts", "10.0.0.1:8080", "//10.0.0.1", "http://", "", "   ",
    "http://user@10.0.0.1", "http://user:hidden@10.0.0.1", "http://@10.0.0.1",
    "http://10.0.0.1@8.8.8.8", "http://8.8.8.8\\@10.0.0.1",
    "http://10.0.0.1?q=1", "http://10.0.0.1/?", "http://10.0.0.1#part", "http://10.0.0.1/#",
    "http://10.0.0.1:port", "http://10.0.0.1:99999", "http://10.0.0.1/a b",
    "http://10.0.0.1\r\nHost: example.com",
])
def test_any_other_url_is_refused_before_any_request(url):
    transport = Transport()

    with pytest.raises(ValueError) as refused:
        LanJudge(url, MODEL, KEY, transport=transport)

    assert transport.calls == []
    assert KEY not in str(refused.value) and "hidden" not in str(refused.value)


@pytest.mark.parametrize(("model", "key"), [
    (None, KEY), ("", KEY), ("  ", KEY), (MODEL, None), (MODEL, ""), (MODEL, "  "),
    (MODEL, "test-key\r\nX-Other: 1"), (MODEL, "test-key\n"), (MODEL, "test-key-\u0436"),
])
def test_a_missing_model_or_an_unusable_key_is_refused_before_any_request(model, key):
    transport = Transport()

    with pytest.raises(ValueError) as refused:
        LanJudge(URL, model, key, transport=transport)

    assert transport.calls == []
    assert "test-key" not in str(refused.value)


def test_the_constructor_and_the_default_transport():
    parameters = inspect.signature(LanJudge).parameters

    assert list(parameters) == ["url", "model", "key", "transport"]
    assert parameters["transport"].default is http_transport


class Connections:
    """Replaces both `http.client` connection classes and records what they are asked."""

    def __init__(self, monkeypatch, status=200, payload=None):
        self.made, self.requests, self.reads = [], [], []
        record = self

        class Connection:
            scheme = "http"

            def __init__(self, host, port=None, **kwargs):
                record.made.append((self.scheme, host, port, kwargs.get("timeout")))

            def request(self, method, path, body=None, headers=None):
                record.requests.append((method, path, body, headers))

            def getresponse(self):
                return self

            def getheader(self, name, default=None):
                return "http://8.8.8.8/v1/messages" if name.lower() == "location" else default

            def read(self, amount=None):
                record.reads.append(amount)
                return payload or response()

            def close(self):
                pass

        Connection.status = status

        class Secure(Connection):
            scheme = "https"

        monkeypatch.setattr(http.client, "HTTPConnection", Connection)
        monkeypatch.setattr(http.client, "HTTPSConnection", Secure)


@pytest.mark.parametrize(("base", "scheme", "host", "port", "path"), [
    ("http://192.168.1.50:8080", "http", "192.168.1.50", 8080, "/v1/messages"),
    ("https://10.0.0.1:8443/api/", "https", "10.0.0.1", 8443, "/api/v1/messages"),
    ("http://[::1]:9000", "http", "::1", 9000, "/v1/messages"),
])
def test_the_default_transport_connects_to_the_given_address_only(
        monkeypatch, base, scheme, host, port, path):
    connections = Connections(monkeypatch)
    monkeypatch.setenv("HTTP_PROXY", "http://example.invalid:80")
    monkeypatch.setenv("HTTPS_PROXY", "http://example.invalid:80")

    result = LanJudge(base, MODEL, KEY).complete(MESSAGES, [])

    assert result.decision.text == ANSWER
    [(made_scheme, made_host, made_port, timeout)] = connections.made
    assert (made_scheme, made_host, made_port) == (scheme, host, port) and timeout
    [(method, sent_path, _, _)] = connections.requests
    assert (method, sent_path) == ("POST", path)
    assert connections.reads == [8 * 1024 * 1024 + 1]


def test_the_default_transport_follows_no_redirect(monkeypatch):
    connections = Connections(monkeypatch, status=302)

    result = LanJudge(URL, MODEL, KEY).complete(MESSAGES, [])

    assert result.error_code == "judge_unavailable"
    assert len(connections.made) == len(connections.requests) == 1
