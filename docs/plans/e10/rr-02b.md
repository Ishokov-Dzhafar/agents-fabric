# RR-02b. Доменные контракты поиска

**Тип — код.** Зависит от RR-02a.

## Цель

Чистые типы и протоколы поиска в `domain/retrieval.py`. Все следующие задачи используют эти имена.

## Читать

`application/agent.py` (стиль dataclass и Protocol).

## Менять

Новые `domain/retrieval.py`, `tests/test_retrieval_domain.py`.

## Контракт (только стандартная библиотека)

```python
MAX_TEXT_BYTES = 3000          # запрос и содержимое одного чанка, UTF-8
DEFAULT_TOP_K, MAX_TOP_K = 5, 50
KINDS = frozenset({"function", "class", "module", "section"})
ERROR_CODES = frozenset({"index_missing", "fts5_unavailable", "index_busy",
                         "profile_mismatch", "embedding_unavailable", "embedding_invalid"})

class RetrievalError(RuntimeError):
    def __init__(self, code: str): ...   # self.code = code; str(exc) == code; код вне ERROR_CODES -> ValueError

@dataclass(frozen=True)
class SourceFile:
    path: str      # относительный, разделитель "/"
    text: str
    file_sha: str  # sha256 hex байтов файла

@dataclass(frozen=True)
class Chunk:
    path: str
    start_line: int   # с 1, включительно
    end_line: int     # включительно
    symbol: str       # "Class.method", "Заголовок > Подзаголовок" или ""
    kind: str         # из KINDS
    content: str
    file_sha: str
    part: int = 0     # номер куска при делении большого блока

    @property
    def content_sha(self) -> str: ...  # sha256 hex от content.encode("utf-8")
    @property
    def chunk_id(self) -> str: ...     # sha256 hex от f"{path}\0{start_line}\0{part}\0{content_sha}", первые 32 символа

@dataclass(frozen=True)
class SearchQuery:
    text: str
    top_k: int = DEFAULT_TOP_K
    path_prefix: str = ""                 # фильтр: path.startswith(path_prefix)
    kinds: frozenset[str] = frozenset()   # пусто = все

@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    doc_id: str            # равен path
    content: str
    score: float           # больше = лучше
    metadata: dict         # ключи: project, path, start_line, end_line, symbol, kind, file_sha, snapshot_id

@dataclass(frozen=True)
class EmbeddingProfile:
    provider: str
    model: str
    digest: str
    dimension: int
    prep: str              # версия подготовки текста

class RetrieverPort(Protocol):
    def search(self, query: SearchQuery) -> list[RetrievedChunk]: ...

class EmbeddingPort(Protocol):
    profile: EmbeddingProfile
    def embed_documents(self, texts: list[str]) -> list[tuple[float, ...]]: ...
    def embed_query(self, text: str) -> tuple[float, ...]: ...
```

`SearchQuery.__post_init__` бросает `ValueError`, если: `text.strip()` пуст; `text` длиннее `MAX_TEXT_BYTES` в UTF-8; `top_k` не `int`, это `bool` или вне 1..50; в `kinds` есть значение вне `KINDS`.

## Тесты

1. `SearchQuery("a")` → `top_k == 5`, `path_prefix == ""`, `kinds == frozenset()`.
2. `ValueError` для `""`, `"  \n"`, `"я" * 1501` (3002 байта).
3. `"я" * 1500` принимается.
4. `ValueError` для `top_k` 0, 51, `True`, `"5"`; 1 и 50 принимаются.
5. `ValueError` для `kinds=frozenset({"x"})`.
6. `Chunk("a.py", 1, 2, "f", "function", "def f():\n    pass", "s").chunk_id` — 32 hex-символа; одинаков у двух равных объектов; отличается при другом `content`, `start_line` или `part`; не меняется при другом `file_sha`.
7. `RetrievalError("index_busy").code == "index_busy"`; `RetrievalError("x")` → `ValueError`.

## Проверка

```bash
venv/bin/pytest tests/test_retrieval_domain.py
make check
```

## Не делать

SQLite, чанкинг, реализации протоколов.
