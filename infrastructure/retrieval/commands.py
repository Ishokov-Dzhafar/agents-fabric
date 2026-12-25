"""Repository retrieval commands, independent of factory role execution."""

import json
import os
import sys
import unicodedata
from dataclasses import asdict
from pathlib import Path

from application.agent import AgentError
from application.retrieval import build_query, explain, unknown_citations
from domain import replies
from domain.retrieval import RetrievalError, SearchQuery
from infrastructure import bootstrap
from infrastructure.llm import config as llm_config
from infrastructure.retrieval.files import project_files
from infrastructure.retrieval.ollama import OllamaEmbedder
from infrastructure.retrieval.project import index_path, open_index, reindex

MAX_INPUT_BYTES = 256 * 1024

USAGE = """usage:
  python -m orchestrator retrieval index <project>
  python -m orchestrator retrieval search <project> (--diff|--error) <file> \
[--doc-type code|doc|adr]... [--component <folder>]
  python -m orchestrator retrieval explain <project> (--diff <file>|--error <file>) \
[--provider <name>] [--client <name>]"""


def _print_json(payload: dict) -> None:
    """Readable JSON that cannot drive the terminal or fail to print."""
    text = "".join(
        json.dumps(char)[1:-1]
        if char != "\n" and unicodedata.category(char) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
        else char for char in json.dumps(payload, ensure_ascii=False, indent=2))
    try:
        text.encode(sys.stdout.encoding or "utf-8")
    except UnicodeEncodeError:
        text = json.dumps(payload, indent=2)
    print(text)


def main(args: list[str], embedder=None) -> int:
    if args[:1] == ["index"]:
        return _index(args, embedder)
    if args[:1] == ["search"]:
        return _search(args, embedder)
    if args[:1] == ["explain"]:
        return _explain(args, embedder)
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
    _print_json({"status": "indexed", **asdict(report)})
    return 0


def _retrieve(project: Path, source: str, text: str, embedder,
              doc_types=frozenset(), component=""):
    """The reindex report and the chunks of one search, as `search` and `explain` ask for them."""
    selected = OllamaEmbedder() if embedder is None else embedder
    report = reindex(project, selected)
    query = build_query(source, text)
    chunks = (open_index(project, selected).search(
        SearchQuery(query, top_k=8, doc_types=doc_types, component=component))
        if query is not None else [])
    return report, chunks


def _search_filters(options: list[str]):
    """The `--doc-type` values and the `--component` of `search`. None when an option is unknown
    or has no value, or when `--component` is repeated."""
    if len(options) % 2:
        return None
    doc_types, components = set(), []
    for name, value in zip(options[::2], options[1::2], strict=True):
        if name == "--doc-type":
            doc_types.add(value)
        elif name == "--component" and not components:
            components.append(value)
        else:
            return None
    return frozenset(doc_types), components[0] if components else ""


def _search(args: list[str], embedder) -> int:
    filters = _search_filters(args[4:])
    if len(args) < 4 or args[2] not in ("--diff", "--error") or filters is None:
        print(USAGE, file=sys.stderr)
        return 2
    doc_types, component = filters
    try:  # the values are checked by the query itself, before any file or index is touched
        SearchQuery("x", doc_types=doc_types, component=component)
    except ValueError:
        print("bad filter", file=sys.stderr)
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
        report, chunks = _retrieve(project, source, text, embedder, doc_types, component)
    except RetrievalError as error:
        print(f"retrieval failed: {error.code}", file=sys.stderr)
        return 2
    if not chunks:
        _print_json({"status": "no_evidence", "chunks": []})
        return 0
    _print_json({"status": "ok", "snapshot_id": report.snapshot_id, "chunks": [
        {"chunk_id": item.chunk_id, "path": item.metadata["path"],
         "start_line": item.metadata["start_line"], "end_line": item.metadata["end_line"],
         "symbol": item.metadata["symbol"], "kind": item.metadata["kind"],
         "score": item.score, "content": item.content} for item in chunks]})
    return 0


def _explain_options(args: list[str]):
    """The arguments of `explain`: the project, its `--diff` or `--error` file and the trailing
    `--provider` and `--client` options, in that order. None when one of them is missing, repeated
    or unknown, when they are out of order, or when something follows them."""
    if len(args) < 4 or args[2] not in ("--diff", "--error"):
        return None
    options, position, i = {}, {}, 4
    while args[i:i + 1] in (["--provider"], ["--client"]):
        name = args[i][2:]
        if name in options or len(args) < i + 2:
            return None
        options[name], position[name], i = args[i + 1], i, i + 2
    both = "provider" in position and "client" in position
    if (both and position["client"] < position["provider"]) or i != len(args):
        return None
    return args[1], args[2], Path(args[3]), options


def _explain(args: list[str], embedder) -> int:
    parsed = _explain_options(args)
    if parsed is None:
        print(USAGE, file=sys.stderr)
        return 2
    project_arg, flag, source_file, options = parsed
    project = Path(project_arg)
    source = "diff" if flag == "--diff" else "error"
    try:  # the same path as a `start`; another provider is not chosen on an error
        policy = llm_config.load_policy(project)
        profile = llm_config.resolve_profile(policy, **options,
                                            caller=os.environ.get("FACTORY_CALLER"))
        llm_config.check_run(policy, profile)
        bootstrap.check_cli_admission(policy, profile, os.environ,
                                      catalog=bootstrap.codex_catalog)
    except AgentError as error:
        print(error, file=sys.stderr)
        return 2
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
        report, chunks = _retrieve(project, source, text, embedder)
    except RetrievalError as error:
        print(f"retrieval failed: {error.code}", file=sys.stderr)
        return 2
    if not chunks:  # nothing to cite: the agent is not paid for
        _print_json({"status": "no_evidence", "insufficient_evidence": True})
        return 0
    try:
        output = explain(bootstrap.local_ports(profile).agent, str(project.resolve()), source,
                         text, chunks, replies.instructions("reviewer", "explain", ""))
        replies.check("reviewer", "explain", output, "")
    except AgentError:
        print("explain failed: agent", file=sys.stderr)
        return 2
    except replies.ReplyError:
        print("explain failed: bad_reply", file=sys.stderr)
        return 2
    if unknown_citations(output, chunks):
        print("explain failed: unknown_citation", file=sys.stderr)
        return 2
    cited = set()  # a refusal has no sources, whatever its hypotheses name
    if not output["insufficient_evidence"]:
        cited = {item["chunk_id"] for item in output["citations"]}
        cited.update(chunk_id for item in output["observations"] + output["hypotheses"]
                     for chunk_id in item["chunk_ids"])
    current = {item.path: item.file_sha for item in project_files(project)}
    stale = any(item.metadata["file_sha"] != current.get(item.metadata["path"])
                for item in chunks if item.chunk_id in cited)
    _print_json({"status": "stale" if stale else "ok", "snapshot_id": report.snapshot_id,
                 "insufficient_evidence": output["insufficient_evidence"],
                 "summary": output["summary"], "citations": output["citations"],
                 "observations": output["observations"],
                 "hypotheses": output["hypotheses"], "sources": [
                     {"chunk_id": item.chunk_id, "path": item.metadata["path"],
                      "start_line": item.metadata["start_line"],
                      "end_line": item.metadata["end_line"]}
                     for item in chunks if item.chunk_id in cited]})
    return 0
