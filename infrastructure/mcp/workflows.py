"""Handlers of the workflow tools. The root, the embedder and the index come from the factory."""

import json
import threading
from dataclasses import asdict
from pathlib import Path

from domain.agent import ToolResult
from domain.retrieval import EmbeddingPort, RetrievedChunk, SearchQuery
from infrastructure.retrieval.project import index_path, open_index

MAX_RESULT_BYTES = 16 * 1024
MIN_CONTENT_CHARS = 200
TRUNCATED = "[truncated]"
# The closed error codes and what the model may do about each. No exception text goes out.
MESSAGES = {
    "invalid_input": "Invalid arguments. Check them against the tool's input schema.",
    "index_missing": "The project has no search index. Ask the human to build it.",
    "internal_error": "The tool failed. Continue without it.",
}


class WorkflowContext:
    """What one server, so one stdio session, remembers between calls."""

    def __init__(self):
        # The chunks of the last successful search, by chunk_id.
        self.catalog: dict[str, RetrievedChunk] = {}
        # The SDK runs sync handlers on worker threads.
        self.lock = threading.Lock()


def encode(result: ToolResult) -> str:
    return json.dumps(asdict(result), ensure_ascii=False)


def failure(code: str) -> ToolResult:
    return ToolResult(ok=False, data={"message": MESSAGES[code]}, error_code=code)


def _bounded(chunks: list[dict]) -> ToolResult:
    """The chunks within MAX_RESULT_BYTES: long content is cut first, then the last hits go."""
    cap = max(len(chunk["content"]) for chunk in chunks)
    count = len(chunks)
    while True:
        shown = [
            chunk if len(chunk["content"]) <= cap
            else {**chunk, "content": chunk["content"][:cap] + TRUNCATED}
            for chunk in chunks[:count]
        ]
        result = ToolResult(ok=True, data={"chunks": shown}, truncated=shown != chunks)
        if len(encode(result).encode("utf-8")) <= MAX_RESULT_BYTES:
            return result
        if cap > MIN_CONTENT_CHARS:
            cap = cap * 3 // 4
        else:
            count -= 1


def search_code_and_adr(
    context: WorkflowContext, project: Path, embedder: EmbeddingPort,
    query: str, limit: int, doc_type: str | None, component: str,
) -> ToolResult:
    try:
        search = SearchQuery(query, top_k=limit, component=component,
                             doc_types=frozenset({doc_type} if doc_type else ()))
    except ValueError:
        return failure("invalid_input")
    with context.lock:
        # Opening an index creates it, so look first: a search never builds one.
        if not index_path(project).is_file():
            return failure("index_missing")
        index = open_index(project, embedder)
        if index.snapshot_id() is None:
            return failure("index_missing")
        hits = index.search(search)
        context.catalog = {hit.chunk_id: hit for hit in hits}
    if not hits:
        return ToolResult(ok=True, data={
            "chunks": [], "message": "No matches. Refine the query or drop the filters.",
        })
    return _bounded([
        {"chunk_id": hit.chunk_id, "score": hit.score, "content": hit.content,
         **{key: hit.metadata[key] for key in (
             "path", "start_line", "end_line", "symbol", "file_sha", "snapshot_id")}}
        for hit in hits
    ])
