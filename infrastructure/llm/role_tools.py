"""The read tools every role shares, checked by role and stage before any file is touched.

`toolset` and `dispatch` take the role and stage and a `ToolContext` from the trusted factory and
only the tool name and arguments from the model. The API Reviewer (a context with an allowlist)
keeps exactly the tools of `api_roles`. Contract: docs/plans/e5-tools-contract.md.
"""
import codecs
import os
from dataclasses import dataclass
from pathlib import Path

from domain.path_rules import is_test_path
from infrastructure.llm import api_roles, review_tools
from infrastructure.llm.config import denied
from infrastructure.llm.review_tools import (
    _check,
    _envelope,
    _fit,
    _is_int,
    _open_dirs,
    _open_regular,
    _read_project_file,
    _relative_parts,
    _ToolError,
    guarded,
    is_secret,
)

MAX_PATH_BYTES = 1024
MAX_SEARCH_LIMIT = 50
MAX_QUERY_CHARS = 200
MAX_LINE_CHARS = 200
MAX_LIST_ENTRIES = 10000
MAX_SEARCH_FILES = 5000
MAX_SEARCH_BYTES = 50 * 1024 * 1024
MAX_SEARCH_FILE_BYTES = 1024 * 1024
QA_TEST_CONFIG = frozenset({"pyproject.toml", ".env.example", ".env.sample"})
REVIEW = ("reviewer", "review")
SKIPPED_DIRS = frozenset({"venv", ".venv", "node_modules", "__pycache__", ".pytest_cache",
                          ".mypy_cache", ".tox", ".git"})
QA_HIDDEN_DIRS = frozenset({"__pycache__", ".pytest_cache"})


@dataclass(frozen=True)
class ToolContext:
    root: Path
    allowlist: frozenset | None = None
    api: bool = False


def _everything(path):
    return True


def _qa(stage):
    def reads(path):
        folded = path.casefold()
        if QA_HIDDEN_DIRS & set(folded.split("/")) or folded.endswith((".pyc", ".pyo")):
            return False
        return (is_test_path(path) or folded.startswith(("tasks/", "docs/factory/"))
                or (stage == "tests" and folded in QA_TEST_CONFIG))
    return reads


# What each role and stage may read; secrets and unsafe paths are refused before this rule.
READS = {("po", "spec"): _everything, ("po", "tasks"): _everything,
         ("qa", "tests"): _qa("tests"), ("qa", "mutation"): _qa("mutation"),
         ("qa", "acceptance"): _qa("acceptance"),
         ("developer", "code"): lambda path: not is_test_path(path), REVIEW: _everything}


class _Rule:
    """A role's read rule in the shape of review_tools' allowlist (`path in rule`)."""

    def __init__(self, reads):
        self.reads = reads

    def __contains__(self, path):
        return ("﻿" not in path and len(path.encode("utf-8")) <= MAX_PATH_BYTES
                and self.reads(path))


def _prefix_parts(prefix, rule):
    prefix = prefix.removesuffix("/")
    if not prefix:
        return []
    parts = _relative_parts(prefix)
    # Everything below a test folder is a test, so a role that reads no tests is refused here.
    if is_test_path(prefix) and f"{prefix}/x" not in rule:
        raise _ToolError("forbidden_path")
    return parts


def _files(root, parts, rule):
    """The regular files below `parts` that the rule reads, sorted, without following a link."""
    found, seen, pending = [], 0, [parts]
    while pending:
        current = pending.pop()
        fd = _open_dirs(root, current)
        try:
            with os.scandir(fd) as entries:
                listed = [(e.name, e.is_dir(follow_symlinks=False),
                           e.is_file(follow_symlinks=False)) for e in entries]
        finally:
            os.close(fd)
        listed = [entry for entry in listed
                  if not (is_secret(entry[0]) or entry[1] and entry[0].casefold() in SKIPPED_DIRS)]
        seen += len(listed)
        if seen > MAX_LIST_ENTRIES:
            raise _ToolError("tool_limit")
        for name, is_dir, is_file in listed:
            if is_dir:
                pending.append([*current, name])
            elif is_file and "/".join([*current, name]) in rule:
                found.append("/".join([*current, name]))
    if not found:
        raise _ToolError("forbidden_path")
    return sorted(found)


def _page(items, key, start, limit):
    page = items[start:start + limit]

    def build(count):
        end = start + count
        more = end < len(items)
        return _envelope({key: page[:count], "next_offset": end if more else None,
                          "truncated": more}, more)

    count = _fit(len(page), build)
    if count == 0 and page:
        raise _ToolError("output_limit")
    return build(count)


def _list(arguments, root, rule):
    _check(arguments, {"prefix": lambda v: isinstance(v, str),
                       "offset": lambda v: _is_int(v) and v >= 0,
                       "limit": lambda v: _is_int(v) and 1 <= v <= review_tools.MAX_LIST_LIMIT})
    parts = _prefix_parts(arguments["prefix"], rule)
    return _page(_files(root, parts, rule), "paths", arguments["offset"], arguments["limit"])


def _text(root, path):
    """The UTF-8 text of a file up to MAX_SEARCH_FILE_BYTES, else None (skipped)."""
    try:
        fd = _open_regular(root, path.split("/"))
    except _ToolError:
        return None, 0
    try:
        data = os.read(fd, MAX_SEARCH_FILE_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_SEARCH_FILE_BYTES:
        return None, len(data)
    try:
        text = codecs.decode(data, "utf-8")
    except UnicodeDecodeError:
        return None, len(data)
    return (None if "\x00" in text else text), len(data)


def _search(arguments, root, rule):
    _check(arguments, {"query": lambda v: isinstance(v, str) and 1 <= len(v) <= MAX_QUERY_CHARS,
                       "prefix": lambda v: isinstance(v, str),
                       "offset": lambda v: _is_int(v) and v >= 0,
                       "limit": lambda v: _is_int(v) and 1 <= v <= MAX_SEARCH_LIMIT})
    parts = _prefix_parts(arguments["prefix"], rule)
    paths = _files(root, parts, rule)
    if len(paths) > MAX_SEARCH_FILES:
        raise _ToolError("tool_limit")
    matches, total, query = [], 0, arguments["query"]
    for path in paths:
        text, size = _text(root, path)
        total += size
        if total > MAX_SEARCH_BYTES:
            raise _ToolError("tool_limit")
        for number, line in enumerate((text or "").splitlines(), 1):
            if query in line:
                matches.append({"path": path, "line": number, "text": line[:MAX_LINE_CHARS]})
    return _page(matches, "matches", arguments["offset"], arguments["limit"])


OPERATIONS = {"list_project_files": _list, "read_project_file": _read_project_file,
              "search_project_files": _search}


def _schemas():
    search = {"name": "search_project_files",
              "description": "Find a literal text in the project files you may read.",
              "parameters": {"type": "object", "properties": {
                  "query": {"type": "string", "minLength": 1, "maxLength": MAX_QUERY_CHARS},
                  "prefix": {"type": "string"}, "offset": api_roles._integer(0),
                  "limit": api_roles._integer(1, MAX_SEARCH_LIMIT)},
                  "required": ["query", "prefix", "offset", "limit"],
                  "additionalProperties": False}}
    return [*api_roles._schemas(), search]


def toolset(role, stage, context):
    if context.api:
        if context.allowlist is None:
            raise denied("the API Reviewer needs an allowlist")
        return api_roles.toolset(role, stage, context.root, context.allowlist).tool_schemas
    if context.allowlist is not None:
        raise denied("an allowlist is only for the API Reviewer")
    if (role, stage) not in READS:
        raise denied("this role and stage have no tools")
    return _schemas()


def dispatch(role, stage, context, name, arguments):
    try:
        if context.api:
            if context.allowlist is None or (role, stage) != REVIEW:
                return review_tools._failure("unknown_tool")
            return review_tools.dispatch(name, arguments, root=context.root,
                                         allowlist=context.allowlist)
        reads = READS.get((role, stage))
        handler = OPERATIONS.get(name) if isinstance(name, str) else None
        if context.allowlist is not None or reads is None or handler is None:
            return review_tools._failure("unknown_tool")
        return guarded(handler, arguments, context.root, _Rule(reads))
    except Exception:  # The contract's closed code for anything unexpected, never its text.
        return review_tools._failure("internal_error")
