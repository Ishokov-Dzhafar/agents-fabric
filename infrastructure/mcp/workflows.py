"""Handlers of the workflow tools. The root, the embedder and the index come from the factory."""

import codecs
import json
import os
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing, suppress
from dataclasses import asdict, replace
from pathlib import Path

from domain.agent import ToolResult
from domain.retrieval import EmbeddingPort, RetrievedChunk, SearchQuery
from infrastructure.llm.review_tools import _open_regular, _relative_parts, _ToolError
from infrastructure.llm.role_tools import FACTORY_DIRS
from infrastructure.llm.role_tools_mcp import _write_all, open_run_folder
from infrastructure.retrieval.files import EXCLUDED_DIRS, _source_file
from infrastructure.retrieval.project import index_path, open_index
from infrastructure.retrieval.sqlite_index import SCHEMA_VERSION
from infrastructure.run_dirs import RUN_ID, runs_dir

MAX_RESULT_BYTES = 16 * 1024
MIN_CONTENT_CHARS = 200
MAX_METADATA_CHARS = 300
MAX_FAILURES = 5
TRUNCATED = "[truncated]"
PROPOSAL_FILE = "patch-proposal.md"
MAX_PROPOSAL_BYTES = 64 * 1024
RULES_FILE = "AGENTS.md"
RULES_HEADER = f"Project rules from {RULES_FILE}:\n\n"
RULES_UNAVAILABLE = (
    f"The project rules are unavailable. Ask the human to provide a UTF-8 {RULES_FILE} "
    "in the project root."
)
# The closed error codes and what the model may do about each. No exception text goes out.
MESSAGES = {
    "invalid_input": "Invalid arguments. Check them against the tool's input schema.",
    "index_missing": "The project has no search index. Ask the human to build it.",
    "internal_error": "The tool failed. Continue without it.",
    "unknown_chunk": "Unknown chunk_id. Call search_code_and_adr and use an id from its result.",
    "stale_chunk": "The file changed after the search. Run the search again.",
    "source_unavailable": "The source of this chunk cannot be read. Run the search again.",
    "check_timeout": "The check timed out. It may be retried while runs are left.",
    "check_report_unavailable": "The check gave no usable report. It may be retried while "
                                "runs are left.",
    "quota_exhausted": "No check runs are left. Do not call the check again.",
    "sandbox_unavailable": "The test container is unavailable. Ask the human to prepare it.",
    "conflict": "A proposal is already saved for this run and is kept. Do not save it again.",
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


def _cut(text: str, cap: int) -> str:
    return text if len(text) <= cap else text[:cap] + TRUNCATED


def _root_moved(project: Path) -> bool:
    """Whether the root, resolved at assembly, or a parent of it is now a symlink."""
    return os.path.realpath(project) != str(project)


def _has_current_schema(path: Path) -> bool:
    """A read-only look: the index constructor rebuilds any other schema. A lock raises."""
    if not path.is_file():
        return False
    uri = f"{path.resolve().as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as connection:
            row = connection.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
    except sqlite3.OperationalError as error:
        if "no such table" in str(error):
            return False
        raise
    except sqlite3.DatabaseError:
        return False
    return row is not None and row[0] == SCHEMA_VERSION


def _bounded(chunks: list[dict]) -> ToolResult:
    """The chunks within MAX_RESULT_BYTES: long content is cut first, then the last hits go."""
    cap = max(len(chunk["content"]) for chunk in chunks)
    count = len(chunks)
    while True:
        shown = [
            {**chunk, "content": _cut(chunk["content"], cap),
             **{key: _cut(chunk[key], MAX_METADATA_CHARS) for key in ("symbol", "path")}}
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
        if _root_moved(project):
            return failure("internal_error")
        # Opening an index creates or rebuilds it, so look first: a search never writes one.
        if not _has_current_schema(index_path(project)):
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


def _current_source(project: Path, path: str):
    """The source at `path` under the indexing rules, or None. It is opened without links."""
    if _root_moved(project):
        return None
    try:
        folders = [part.casefold() for part in _relative_parts(path)[:-1]]
        # project_files prunes these folders while walking; a single path is checked here.
        if EXCLUDED_DIRS & set(folders) or (folders and folders[0] in FACTORY_DIRS):
            return None
        return _source_file(project, path)
    except (_ToolError, OSError):
        return None


def read_symbol_context(
    context: WorkflowContext, project: Path, chunk_id: str, max_chars: int,
) -> ToolResult:
    with context.lock:
        hit = context.catalog.get(chunk_id)
    if hit is None:
        return failure("unknown_chunk")
    meta = hit.metadata
    source = _current_source(project, meta["path"])
    if source is None:
        return failure("source_unavailable")
    # The text and the SHA come from one read, so what is sliced is what was checked.
    if source.file_sha != meta["file_sha"]:
        return failure("stale_chunk")
    lines = source.text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    content = "\n".join(lines[meta["start_line"] - 1:meta["end_line"]])
    full = {"chunk_id": chunk_id, "content": content,
            **{key: meta[key] for key in (
                "path", "start_line", "end_line", "symbol", "file_sha", "snapshot_id")}}
    cap = max_chars
    while True:
        shown = {**full, "content": _cut(content, cap),
                 **{key: _cut(full[key], MAX_METADATA_CHARS) for key in ("symbol", "path")}}
        result = ToolResult(ok=True, data=shown, truncated=shown != full)
        if len(encode(result).encode("utf-8")) <= MAX_RESULT_BYTES:
            return result
        if not cap:  # the content is all cut and the rest alone is too big
            return failure("internal_error")
        cap = cap * 3 // 4


def run_readonly_check(project: Path, check: Callable[[], ToolResult]) -> ToolResult:
    """One call of the injected check: a closed failure, or its report within MAX_RESULT_BYTES."""
    if _root_moved(project):
        return failure("internal_error")
    outcome = check()
    if not outcome.ok:
        closed = failure(outcome.error_code)
        return replace(closed, data={**closed.data, **(outcome.data or {})},
                       retryable=outcome.retryable)
    report = outcome.data
    cap = MAX_RESULT_BYTES

    def cut(values: dict) -> dict:
        return {key: _cut(value, cap) if isinstance(value, str) else value
                for key, value in values.items()}

    while True:
        shown = {**cut(report),
                 "failures": [cut(case) for case in report["failures"][:MAX_FAILURES]]}
        result = ToolResult(ok=True, data=shown, truncated=shown != report)
        if len(encode(result).encode("utf-8")) <= MAX_RESULT_BYTES:
            return result
        if not cap:  # the strings are all cut and the rest alone is too big
            return failure("internal_error")
        cap = cap * 3 // 4


def _holds(directory: Path, path: Path) -> bool:
    """Whether `path` or an ancestor of it is `directory`, by identity and not by spelling."""
    return directory.exists() and any(
        parent.exists() and parent.samefile(directory) for parent in (path, *path.parents))


def _check_apart(project: Path, run_folder: Path) -> None:
    folder = run_folder.resolve()
    if _holds(project, folder) or _holds(folder, project):
        raise ValueError("the run folder and the project must not contain one another")


def proposal_runs_dir(project: Path, run_id: str) -> Path:
    """The runs folder for this run's proposal. The run folder and `project` must be apart."""
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("invalid run id")
    runs = Path(runs_dir()).resolve()
    _check_apart(project, runs / run_id)
    return runs


def save_patch_proposal(
    project: Path, runs: Path, run_id: str, content_markdown: str,
) -> ToolResult:
    """One new private file in the run folder. Whatever already has its name is left alone."""
    try:
        data = content_markdown.encode("utf-8")
    except UnicodeEncodeError:  # a lone surrogate
        return failure("invalid_input")
    if not data or b"\0" in data or len(data) > MAX_PROPOSAL_BYTES:
        return failure("invalid_input")
    try:
        # Again before anything is made: the runs folder may have been swapped for a link.
        _check_apart(project, runs / run_id)
        folder = open_run_folder(runs, run_id)
        try:
            try:
                fd = os.open(PROPOSAL_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=folder)
            except FileExistsError:
                return failure("conflict")
            try:
                try:
                    os.fchmod(fd, 0o600)
                    _write_all(fd, data)
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except BaseException:
                with suppress(OSError):
                    os.unlink(PROPOSAL_FILE, dir_fd=folder)
                raise
        finally:
            os.close(folder)
    except (OSError, ValueError):
        return failure("internal_error")
    return ToolResult(ok=True, data={
        "artifact_name": PROPOSAL_FILE, "bytes": len(data), "saved": True,
    })


def read_architecture_rules(project: Path) -> str | None:
    """The rules file of the trusted root within MAX_RESULT_BYTES, or None. It is never created."""
    if _root_moved(project):
        return None
    try:
        with open(_open_regular(project, (RULES_FILE,)), "rb") as file:
            data = file.read(MAX_RESULT_BYTES + 1)
        # A read that stopped early may end inside a character, which is not an error.
        text = codecs.getincrementaldecoder("utf-8")().decode(data, len(data) <= MAX_RESULT_BYTES)
    except (_ToolError, OSError, UnicodeDecodeError):
        return None
    if "\0" in text or not text.strip():
        return None
    budget = MAX_RESULT_BYTES - len(RULES_HEADER.encode("utf-8"))
    if len(data) > budget:
        # "ignore" only drops the character that the cut split: the text is already validated.
        text = data[:budget - len(TRUNCATED)].decode("utf-8", "ignore") + TRUNCATED
    return RULES_HEADER + text
