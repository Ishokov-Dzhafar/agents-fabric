"""Bounded local Ollama embeddings with an injectable offline transport."""

import http.client
import json
import math
import re
from collections.abc import Callable

from domain.retrieval import EmbeddingProfile, RetrievalError

HOST, PORT, MODEL = "127.0.0.1", 11434, "nomic-embed-text:latest"
DIMENSION, BATCH, TIMEOUT, RETRIES = 768, 16, 30.0, 2
PREP = "nomic-prefix-1"
MAX_RESPONSE_BYTES = 8 * 1024 * 1024

Transport = Callable[[str, str, bytes | None], tuple[int, bytes]]


def http_transport(method: str, path: str, body: bytes | None) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection(HOST, PORT, timeout=TIMEOUT)
    try:
        connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, response.read(MAX_RESPONSE_BYTES + 1)
    finally:
        connection.close()


def _parse_response(payload: bytes) -> dict:
    try:
        if len(payload) > MAX_RESPONSE_BYTES:
            raise ValueError
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise TypeError
        return parsed
    except (TypeError, ValueError, UnicodeError, RecursionError):
        raise RetrievalError("embedding_invalid") from None


def _parse_vector(vector: list) -> tuple[float, ...]:
    try:
        if not isinstance(vector, list) or len(vector) != DIMENSION:
            raise ValueError
        if any(type(value) not in (int, float) or not math.isfinite(value)
               for value in vector):
            raise ValueError
        return tuple(float(value) for value in vector)
    except (ValueError, OverflowError):
        raise RetrievalError("embedding_invalid") from None


class OllamaEmbedder:
    def __init__(self, transport: Transport = http_transport):
        self._transport = transport
        self._profile = None

    def _request(self, method: str, path: str, body: bytes | None = None) -> dict:
        for attempt in range(RETRIES + 1):
            try:
                status, payload = self._transport(method, path, body)
            except (OSError, http.client.HTTPException):
                if attempt < RETRIES:
                    continue
                raise RetrievalError("embedding_unavailable") from None
            if 500 <= status < 600 and attempt < RETRIES:
                continue
            if not 200 <= status < 300:
                raise RetrievalError("embedding_unavailable") from None
            return _parse_response(payload)

    @property
    def profile(self) -> EmbeddingProfile:
        if self._profile is None:
            models = self._request("GET", "/api/tags").get("models")
            if not isinstance(models, list):
                raise RetrievalError("embedding_invalid")
            for model in models:
                if not isinstance(model, dict) or not isinstance(model.get("name"), str):
                    raise RetrievalError("embedding_invalid")
                if model["name"] == MODEL:
                    digest = model.get("digest")
                    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]+", digest):
                        raise RetrievalError("embedding_invalid")
                    self._profile = EmbeddingProfile("ollama", MODEL, digest, DIMENSION, PREP)
                    break
            else:
                raise RetrievalError("embedding_unavailable")
        return self._profile

    def _embed(self, inputs: list[str]) -> list[tuple[float, ...]]:
        body = json.dumps({"model": MODEL, "input": inputs, "truncate": False}).encode()
        vectors = self._request("POST", "/api/embed", body).get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(inputs):
            raise RetrievalError("embedding_invalid")
        return [_parse_vector(vector) for vector in vectors]

    def embed_documents(self, texts: list[str]) -> list[tuple[float, ...]]:
        vectors = []
        for start in range(0, len(texts), BATCH):
            vectors.extend(self._embed(["search_document: " + text
                                        for text in texts[start:start + BATCH]]))
        return vectors

    def embed_query(self, text: str) -> tuple[float, ...]:
        return self._embed(["search_query: " + text])[0]
