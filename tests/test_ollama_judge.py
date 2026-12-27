"""`infrastructure/llm/ollama_judge.py`: the local Ollama adapter of the judge (spec §5).

No Ollama is needed: the transport is injected, or `http.client.HTTPConnection` is replaced.
"""
import http.client
import inspect
import json

import pytest

from infrastructure.llm.ollama_judge import OllamaJudge

MESSAGES = [{"role": "system", "content": "judge"}, {"role": "user", "content": "artifact"}]
ANSWER = '{"reasoning": "holds", "verdict": "PASS"}'


def response(**changes):
    return json.dumps({"message": {"role": "assistant", "content": ANSWER}, "done": True,
                       "prompt_eval_count": 11, "eval_count": 7, **changes}).encode()


class Transport:
    """Answers with the `replies` in order, the last one forever; an exception is raised."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies) or [(200, response())], []

    def __call__(self, method, path, body):
        self.calls.append((method, path, body))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def complete(transport):
    return OllamaJudge("local-judge:7b", transport=transport).complete(MESSAGES, [])


def test_the_request_is_one_non_streaming_chat_with_the_schema_and_temperature_0():
    transport = Transport()

    complete(transport)

    [(method, path, body)] = transport.calls
    assert (method, path) == ("POST", "/api/chat")
    sent = json.loads(body)
    assert sent["model"] == "local-judge:7b" and sent["messages"] == MESSAGES
    assert sent["stream"] is False and sent["options"]["temperature"] == 0
    # A prompt longer than the context is an error, never silently cut.
    assert sent["truncate"] is False and sent["shift"] is False
    assert sent["options"]["num_ctx"] == 16384
    schema = sent["format"]
    assert list(schema["properties"]) == ["reasoning", "verdict"]
    assert schema["properties"]["reasoning"]["type"] == "string"
    assert schema["properties"]["verdict"]["enum"] == ["PASS", "FAIL"]
    assert schema["required"] == ["reasoning", "verdict"]
    assert schema["type"] == "object" and schema["additionalProperties"] is False


def test_the_answer_is_a_final_decision_with_the_tokens_of_ollama():
    result = complete(Transport())

    assert result.error_code is None
    assert (result.decision.kind, result.decision.text) == ("final", ANSWER)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (11, 7)


@pytest.mark.parametrize("changes", [
    {"prompt_eval_count": None}, {"eval_count": None}, {"eval_count": -1},
    {"prompt_eval_count": "11"}, {"eval_count": True}])
def test_missing_or_invalid_token_counts_give_unknown_usage_not_zero(changes):
    result = complete(Transport((200, response(**changes))))

    assert result.usage is None and result.decision.text == ANSWER


@pytest.mark.parametrize("reply", [
    (404, b"{}"), (302, b""), (200, b"not json"), (200, b"[]"), (200, b"{}"),
    (200, response(message="text")), (200, response(message={"role": "assistant"})),
    (200, response(message={"content": 5})),
    (200, response(padding="x" * (8 * 1024 * 1024))),
], ids=["not-found", "redirect", "not-json", "list", "no-message", "message-text",
        "no-content", "content-number", "oversize"])
def test_a_bad_response_is_an_error_result_and_is_not_repeated(reply):
    transport = Transport(reply)

    result = complete(transport)

    assert result.decision is None and result.error_code
    assert len(transport.calls) == 1


@pytest.mark.parametrize("failure", [
    OSError("refused"), TimeoutError(), http.client.HTTPException("bad"), (503, b"busy")],
    ids=["os", "timeout", "http", "5xx"])
def test_a_transient_failure_is_tried_three_times_then_is_an_error_result(failure):
    transport = Transport(failure)

    result = complete(transport)

    assert result.decision is None and result.error_code
    assert len(transport.calls) == 3


def test_a_transient_failure_followed_by_an_answer_succeeds():
    result = complete(Transport(OSError("refused"), (500, b""), (200, response())))

    assert result.decision.text == ANSWER


@pytest.mark.parametrize("model", [
    "gpt-oss:120b-cloud", "kimi:cloud", "", "kimi:Cloud", "gpt-oss:120b-CLOUD", "kimi:cloud ",
    "kimi:cloud\n", " "])
def test_a_cloud_or_empty_model_name_is_refused_before_any_request(model):
    transport = Transport()

    with pytest.raises(ValueError):
        OllamaJudge(model, transport=transport)

    assert transport.calls == []


def test_the_endpoint_is_not_configurable():
    assert list(inspect.signature(OllamaJudge).parameters) == ["model", "transport"]


def test_the_default_transport_connects_only_to_loopback_whatever_ollama_host_says(monkeypatch):
    made = []

    class Connection:
        status = 200

        def __init__(self, host, port=None, **kwargs):
            made.append((host, port, kwargs.get("timeout")))

        def request(self, method, path, body=None, headers=None):
            pass

        def getresponse(self):
            return self

        def read(self, amount=None):
            return response()

        def close(self):
            pass

    monkeypatch.setenv("OLLAMA_HOST", "http://example.invalid:80")
    monkeypatch.setattr(http.client, "HTTPConnection", Connection)

    assert OllamaJudge("local-judge:7b").complete(MESSAGES, []).decision.text == ANSWER
    [(host, port, timeout)] = made
    assert (host, port) == ("127.0.0.1", 11434) and timeout
