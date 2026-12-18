"""Deterministic embedding adapter for retrieval tests."""

from domain.retrieval import EmbeddingProfile


class FakeEmbedder:
    def __init__(self, table: dict[str, tuple], digest: str = "d1"):
        self.table = table
        self.profile = EmbeddingProfile("fake", "fake-model", digest, 3, "fake-1")
        self.calls: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[tuple[float, ...]]:
        self.calls.append(list(texts))
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> tuple[float, ...]:
        return next((vector for key, vector in self.table.items() if key in text),
                    (0.0, 0.0, 1.0))
