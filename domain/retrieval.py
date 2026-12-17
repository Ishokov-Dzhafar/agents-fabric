"""Pure source, search and embedding contracts for repository retrieval."""

import hashlib
from dataclasses import dataclass
from typing import Protocol

MAX_TEXT_BYTES = 3000
DEFAULT_TOP_K, MAX_TOP_K = 5, 50
KINDS = frozenset({"function", "class", "module", "section"})


@dataclass(frozen=True)
class SearchQuery:
    text: str
    top_k: int = DEFAULT_TOP_K
    path_prefix: str = ""
    kinds: frozenset[str] = frozenset()

    def __post_init__(self):
        if not self.text.strip() or len(self.text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise ValueError("query text must be nonempty and at most 3000 UTF-8 bytes")
        if (not isinstance(self.top_k, int) or isinstance(self.top_k, bool)
                or not 1 <= self.top_k <= MAX_TOP_K):
            raise ValueError("top_k must be an integer from 1 to 50")
        if not self.kinds <= KINDS:
            raise ValueError("unknown chunk kind")


ERROR_CODES = frozenset({"index_missing", "fts5_unavailable", "index_busy",
                         "profile_mismatch", "embedding_unavailable", "embedding_invalid"})


class RetrievalError(RuntimeError):
    def __init__(self, code: str):
        if code not in ERROR_CODES:
            raise ValueError("unknown retrieval error code")
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class SourceFile:
    path: str
    text: str
    file_sha: str


@dataclass(frozen=True)
class Chunk:
    path: str
    start_line: int
    end_line: int
    symbol: str
    kind: str
    content: str
    file_sha: str
    part: int = 0

    @property
    def content_sha(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()

    @property
    def chunk_id(self) -> str:
        identity = f"{self.path}\0{self.start_line}\0{self.part}\0{self.content_sha}"
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    content: str
    score: float
    metadata: dict


@dataclass(frozen=True)
class EmbeddingProfile:
    provider: str
    model: str
    digest: str
    dimension: int
    prep: str


class RetrieverPort(Protocol):
    def search(self, query: SearchQuery) -> list[RetrievedChunk]: ...


class EmbeddingPort(Protocol):
    profile: EmbeddingProfile

    def embed_documents(self, texts: list[str]) -> list[tuple[float, ...]]: ...
    def embed_query(self, text: str) -> tuple[float, ...]: ...
