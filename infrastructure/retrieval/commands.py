"""Repository retrieval commands, independent of factory role execution."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from application.agent import AgentError
from application.retrieval import build_query
from domain.retrieval import RetrievalError, SearchQuery
from infrastructure.llm import config as llm_config
from infrastructure.retrieval.ollama import OllamaEmbedder
from infrastructure.retrieval.project import index_path, open_index, reindex

MAX_INPUT_BYTES = 256 * 1024

USAGE = """usage:
  python -m orchestrator retrieval index <project>
  python -m orchestrator retrieval search <project> (--diff|--error) <file>"""


def main(args: list[str], embedder=None) -> int:
    if args[:1] == ["index"]:
        return _index(args, embedder)
    if args[:1] == ["search"]:
        return _search(args, embedder)
    print(USAGE, file=sys.stderr)
    return 2


def _index(args: list[str], embedder=None) -> int:
    if len(args) != 2:
        print(USAGE, file=sys.stderr)
        return 2
    project = Path(args[1])
    if not project.is_dir():
        print("not a directory", file=sys.stderr)
        return 2
    try:
        llm_config.load_policy(project)
        report = reindex(project, OllamaEmbedder() if embedder is None else embedder)
    except AgentError as error:
        print(error, file=sys.stderr)
        return 2
    except RetrievalError as error:
        print(f"retrieval failed: {error.code}", file=sys.stderr)
        return 2
    print(json.dumps({"status": "indexed", **asdict(report)}))
    return 0


def _search(args: list[str], embedder) -> int:
    if len(args) != 4 or args[2] not in ("--diff", "--error"):
        print(USAGE, file=sys.stderr)
        return 2
    source = "diff" if args[2] == "--diff" else "error"
    project = Path(args[1])
    source_file = Path(args[3])
    if not source_file.is_file() or source_file.stat().st_size > MAX_INPUT_BYTES:
        print("bad input file", file=sys.stderr)
        return 2
    try:
        text = source_file.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        print("bad input file", file=sys.stderr)
        return 2
    if not index_path(project).exists():
        print("retrieval failed: index_missing", file=sys.stderr)
        return 2
    try:
        selected = OllamaEmbedder() if embedder is None else embedder
        report = reindex(project, selected)
        query = build_query(source, text)
        chunks = (open_index(project, selected).search(SearchQuery(query, top_k=8))
                  if query is not None else [])
    except RetrievalError as error:
        print(f"retrieval failed: {error.code}", file=sys.stderr)
        return 2
    if not chunks:
        print(json.dumps({"status": "no_evidence", "chunks": []}))
        return 0
    print(json.dumps({"status": "ok", "snapshot_id": report.snapshot_id, "chunks": [
        {"chunk_id": item.chunk_id, "path": item.metadata["path"],
         "start_line": item.metadata["start_line"], "end_line": item.metadata["end_line"],
         "symbol": item.metadata["symbol"], "kind": item.metadata["kind"],
         "score": item.score, "content": item.content} for item in chunks]}))
    return 0
