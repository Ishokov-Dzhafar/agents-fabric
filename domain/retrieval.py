"""Pure source, search and embedding contracts for repository retrieval."""

import hashlib
from dataclasses import dataclass
from typing import Protocol

MAX_TEXT_BYTES = 3000
DEFAULT_TOP_K, MAX_TOP_K = 5, 50
KINDS = frozenset({"function", "class", "module", "section"})
DOC_TYPES = frozenset({"code", "doc", "adr"})
MAX_HEADER_BYTES = 256


def component(path: str) -> str:
    """The first folder of a posix path; empty for a file in the root."""
    return path.split("/")[0] if "/" in path else ""


def doc_type(path: str) -> str:
    """One of DOC_TYPES: Markdown under an `adr` folder, other Markdown, or code."""
    if not path.casefold().endswith(".md"):
        return "code"
    folders = path.split("/")[:-1]
    return "adr" if any(name.casefold() == "adr" for name in folders) else "doc"


@dataclass(frozen=True)
class SearchQuery:
    text: str
    top_k: int = DEFAULT_TOP_K
    path_prefix: str = ""
    kinds: frozenset[str] = frozenset()
    doc_types: frozenset[str] = frozenset()
    component: str = ""

    def __post_init__(self):
        if not self.text.strip() or len(self.text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise ValueError("query text must be nonempty and at most 3000 UTF-8 bytes")
        if (not isinstance(self.top_k, int) or isinstance(self.top_k, bool)
                or not 1 <= self.top_k <= MAX_TOP_K):
            raise ValueError("top_k must be an integer from 1 to 50")
        if not self.kinds <= KINDS:
            raise ValueError("unknown chunk kind")
        if not self.doc_types <= DOC_TYPES:
            raise ValueError("unknown doc type")
        if not isinstance(self.component, str) or "/" in self.component:
            raise ValueError("component must be one folder name")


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

    @property
    def header(self) -> str:
        parts = [f"Doc: {self.path}"]
        if self.symbol:
            parts.append(f"Section: {self.symbol}")
        if folder := component(self.path):
            parts.append(f"Component: {folder}")
        header = f"[{' | '.join(parts)}]"
        if len(header.encode("utf-8")) <= MAX_HEADER_BYTES:
            return header
        # One byte is left for the closing bracket; errors="ignore" drops a split character.
        kept = header[:-1].encode("utf-8")[:MAX_HEADER_BYTES - 1]
        return kept.decode("utf-8", errors="ignore") + "]"

    @property
    def embed_text(self) -> str:
        return self.header + "\n" + self.content

    @property
    def embed_sha(self) -> str:
        return hashlib.sha256(self.embed_text.encode("utf-8")).hexdigest()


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
