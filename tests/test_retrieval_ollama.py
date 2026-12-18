"""Offline Ollama protocol, batching, validation and transport limits."""

import http.client
import json
from unittest.mock import Mock

import pytest

from domain.retrieval import EmbeddingProfile, RetrievalError
from infrastructure.retrieval import ollama


def response(vectors):
    return 200, json.dumps({"embeddings": vectors}).encode()


def vector(value=1):
    return [value] * 768


class Transport:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.calls = []

    def __call__(self, method, path, body):
        self.calls.append((method, path, json.loads(body) if body else None))
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_document_batches_preserve_order_and_prefix():
    expected = [vector(i) for i in range(20)]
    transport = Transport(response(expected[:16]), response(expected[16:]))
    embedder = ollama.OllamaEmbedder(transport)
    assert embedder.embed_documents([str(i) for i in range(20)]) == [tuple(v) for v in expected]
    assert transport.calls == [
        ("POST", "/api/embed", {"model": ollama.MODEL, "input": [
            f"search_document: {i}" for i in range(start, stop)], "truncate": False})
        for start, stop in [(0, 16), (16, 20)]]
    assert embedder.embed_documents([]) == []


def test_query_prefix_and_no_profile_fetch():
    transport = Transport(response([vector()]))
    assert ollama.OllamaEmbedder(transport).embed_query("x") == tuple(vector())
    assert transport.calls == [("POST", "/api/embed", {
        "model": ollama.MODEL, "input": ["search_query: x"], "truncate": False})]


def test_profile_is_lazy_and_cached():
    transport = Transport((200, json.dumps({"models": [
        {"name": "other", "digest": "bb"}, {"name": ollama.MODEL, "digest": "ab12"}]}).encode()))
    embedder = ollama.OllamaEmbedder(transport)
    assert transport.calls == []
    assert embedder.profile == EmbeddingProfile("ollama", ollama.MODEL, "ab12", 768, ollama.PREP)
    assert embedder.profile.digest == "ab12"
    assert transport.calls == [("GET", "/api/tags", None)]


@pytest.mark.parametrize("failure", [OSError("private"), http.client.HTTPException("private"),
                                     (500, b"private"), (503, b"private")])
def test_transient_requests_retry_independently(failure):
    transport = Transport(failure, failure, response([vector()] * 16),
                          failure, failure, response([vector()]))
    assert len(ollama.OllamaEmbedder(transport).embed_documents(["private"] * 17)) == 17
    assert len(transport.calls) == 6
    assert all(method == "POST" for method, _, _ in transport.calls)


@pytest.mark.parametrize("failure,count", [
    (OSError("private"), 3), (http.client.HTTPException("private"), 3),
    ((500, b"private"), 3), ((400, b"private"), 1), ((302, b"private"), 1),
    ((100, b"private"), 1)])
def test_unavailable_errors_are_safe(failure, count):
    transport = Transport(*([failure] * count))
    with pytest.raises(RetrievalError) as caught:
        ollama.OllamaEmbedder(transport).embed_query("private")
    assert str(caught.value) == "embedding_unavailable"
    assert len(transport.calls) == count
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("body", [
    b"oops", b"\xff", b"{}", b"[]", b'{"embeddings":null}',
    json.dumps({"embeddings": []}).encode(),
    json.dumps({"embeddings": [vector(), vector()]}).encode(),
    json.dumps({"embeddings": [[1, 2, 3]]}).encode(),
    *[json.dumps({"embeddings": [vector(v)]}).encode()
      for v in ["private", True, None, float("nan"), float("inf"), 10**400]],
    b" " * (ollama.MAX_RESPONSE_BYTES + 1),
])
def test_invalid_embeddings_are_safe(body):
    transport = Transport((200, body))
    with pytest.raises(RetrievalError, match="^embedding_invalid$"):
        ollama.OllamaEmbedder(transport).embed_query("private")
    assert len(transport.calls) == 1


@pytest.mark.parametrize("models,code", [
    ([], "embedding_unavailable"), (None, "embedding_invalid"),
    ([None], "embedding_invalid"),
    ([{"name": ollama.MODEL}], "embedding_invalid"),
    ([{"name": ollama.MODEL, "digest": "private"}], "embedding_invalid"),
])
def test_profile_validation(models, code):
    transport = Transport((200, json.dumps({"models": models}).encode()))
    with pytest.raises(RetrievalError, match=f"^{code}$"):
        _ = ollama.OllamaEmbedder(transport).profile


def test_profile_retries_and_failed_profile_is_not_cached():
    transport = Transport((500, b""), (500, b""), (500, b""),
                          (200, b'{"models":[{"name":"nomic-embed-text:latest","digest":"ab"}]}'))
    embedder = ollama.OllamaEmbedder(transport)
    with pytest.raises(RetrievalError, match="embedding_unavailable"):
        _ = embedder.profile
    assert embedder.profile.digest == "ab"
    assert len(transport.calls) == 4


def test_http_transport_is_fixed_bounded_and_closes(monkeypatch):
    connection = Mock()
    connection.getresponse.return_value.status = 200
    connection.getresponse.return_value.read.return_value = b"{}"
    constructor = Mock(return_value=connection)
    monkeypatch.setattr(ollama.http.client, "HTTPConnection", constructor)
    assert ollama.http_transport("POST", "/api/embed", b"{}") == (200, b"{}")
    constructor.assert_called_once_with("127.0.0.1", 11434, timeout=30.0)
    connection.request.assert_called_once_with("POST", "/api/embed", body=b"{}",
                                              headers={"Content-Type": "application/json"})
    connection.getresponse.return_value.read.assert_called_once_with(ollama.MAX_RESPONSE_BYTES + 1)
    connection.close.assert_called_once()


def test_http_transport_closes_on_failure(monkeypatch):
    connection = Mock()
    connection.request.side_effect = OSError("private")
    monkeypatch.setattr(ollama.http.client, "HTTPConnection", Mock(return_value=connection))
    with pytest.raises(OSError):
        ollama.http_transport("GET", "/api/tags", None)
    connection.close.assert_called_once()


@pytest.mark.parametrize("status", [300, 600])
def test_status_boundaries_are_unavailable_without_retries(status):
    transport = Transport((status, response([vector()])[1]))
    with pytest.raises(RetrievalError, match="embedding_unavailable"):
        ollama.OllamaEmbedder(transport).embed_query("x")
    assert len(transport.calls) == 1


def test_response_at_limit_is_accepted():
    payload = response([vector()])[1]
    transport = Transport((200, payload + b" " * (ollama.MAX_RESPONSE_BYTES - len(payload))))
    assert ollama.OllamaEmbedder(transport).embed_query("x") == tuple(vector())
