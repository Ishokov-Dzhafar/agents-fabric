"""The read and write tools every role shares, checked by role and stage before any file is touched.

`toolset` and `dispatch` take the role and stage and a `ToolContext` from the trusted factory and
only the tool name and arguments from the model. The API Reviewer (a context with an allowlist)
keeps exactly the two read tools of `_schemas`; their schemas and dispatch live here, `api_roles`
keeps only the role gate and the allowlist. Contract: docs/plans/e5-tools-contract.md.
"""
import codecs
import json
import os
import secrets
import stat
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from domain.path_rules import is_protected, is_test_path, stage_allows
from infrastructure.llm import review_tools
from infrastructure.llm.config import denied
from infrastructure.llm.review_tools import (
    _check,
    _envelope,
    _failure,
    _fit,
    _is_int,
    _open_dirs,
    _open_error,
    _open_regular,
    _read_project_file,
    _relative_parts,
    _ToolError,
    guarded,
    is_secret,
)
from infrastructure.workspace import ENV_DIRS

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
EXPLAIN = ("reviewer", "explain")
DEVELOPER = ("developer", "code")
MAKE_TESTS = "make_tests"
SKIPPED_DIRS = frozenset({"venv", ".venv", "node_modules", "__pycache__", ".pytest_cache",
                          ".mypy_cache", ".tox", ".git"})
QA_HIDDEN_DIRS = frozenset({"__pycache__", ".pytest_cache"})
FACTORY_DIRS = frozenset({".runs", "logs"})  # top-level folders no role may see
KIB = 1024
MAX_WRITE_INPUT_BYTES = 320 * KIB
MAX_CONTENT_BYTES = 256 * KIB
MAX_EDIT_TEXT_BYTES = 64 * KIB
MAX_EDIT_FILE_BYTES = 1024 * KIB
MAX_REASON_CHARS = 500
WRITE, EDIT, DEPRECATE = "write_project_file", "edit_project_file", "deprecate_project_file"


@dataclass(frozen=True)
class ToolContext:
    root: Path
    allowlist: frozenset | None = None
    api: bool = False
    deprecations: list | None = None
    make_tests: Callable[[], str] | None = None


def _everything(path):
    return True


def _qa_hidden(path):
    folded = path.casefold()
    return bool(QA_HIDDEN_DIRS & set(folded.split("/"))) or folded.endswith((".pyc", ".pyo"))


def _qa(stage):
    def reads(path):
        folded = path.casefold()
        if _qa_hidden(path):
            return False
        return (is_test_path(path) or folded.startswith(("tasks/", "docs/factory/"))
                or (stage == "tests" and folded in QA_TEST_CONFIG))
    return reads


# What each role and stage may read; secrets and unsafe paths are refused before this rule.
READS = {("po", "spec"): _everything, ("po", "tasks"): _everything,
         ("qa", "tests"): _qa("tests"), ("qa", "mutation"): _qa("mutation"),
         ("qa", "acceptance"): _qa("acceptance"),
         ("developer", "code"): lambda path: not is_test_path(path), REVIEW: _everything,
         ("reviewer", "explain"): _everything}


# Allow rules compare exactly; deny rules (tests, protected, secrets) ignore case.
def _task(path):
    parts = path.split("/")
    return len(parts) == 2 and parts[0] == "tasks" and parts[1].endswith(".md")


def _po_writes(path):
    parts = path.split("/")
    return _task(path) or (len(parts) == 4 and parts[:2] == ["docs", "factory"]
                           and parts[3] == "spec.md")


def _qa_writes(path):
    return (path.split("/")[0] in ("tests", "test") and is_test_path(path)
            and not _qa_hidden(path))


def _developer_writes(path):
    folded = path.casefold()
    return (stage_allows("developer", path) and not folded.startswith(("tasks/", "docs/factory/"))
            and not ENV_DIRS & set(folded.split("/")[:-1]))


# What each role and stage may change (write, edit, deprecate); never a protected path.
WRITES = {("po", "spec"): _po_writes, ("po", "tasks"): _po_writes,
          ("qa", "tests"): _qa_writes, ("qa", "mutation"): _qa_writes,
          ("qa", "acceptance"): _task,
          ("developer", "code"): _developer_writes}


class _Rule:
    """A role's read rule in the shape of review_tools' allowlist (`path in rule`)."""

    def __init__(self, reads):
        self.reads = reads

    def __contains__(self, path):
        return ("﻿" not in path and len(path.encode("utf-8")) <= MAX_PATH_BYTES
                and path.split("/")[0].casefold() not in FACTORY_DIRS and self.reads(path))


def _prefix_parts(prefix, rule):
    prefix = prefix.removesuffix("/")
    if not prefix:
        return []
    parts = _relative_parts(prefix)
    if parts[0].casefold() in FACTORY_DIRS:
        raise _ToolError("forbidden_path")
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
                  if not (is_secret(entry[0]) or entry[1] and entry[0].casefold() in SKIPPED_DIRS
                          or not current and entry[0].casefold() in FACTORY_DIRS)]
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


def _text_argument(maximum, minimum=0):
    def check(value):
        if not isinstance(value, str) or "\x00" in value:
            return False
        try:
            size = len(value.encode("utf-8"))
        except UnicodeEncodeError:
            return False
        return minimum <= size <= maximum
    return check


def _target(path, rule):
    """The parts of a path the rule lets the role change, checked before any file is touched."""
    parts = _relative_parts(path)
    if path not in rule or is_protected(path):
        raise _ToolError("forbidden_path")
    return parts


def _open_parent(root, parts):
    """Open the target's folder without following a link, creating the missing folders."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        for part in parts[:-1]:
            try:
                nxt = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                try:
                    os.mkdir(part, dir_fd=fd)
                    nxt = os.open(part, flags, dir_fd=fd)
                except OSError:  # Someone else created or replaced it meanwhile.
                    raise _ToolError("conflict") from None
            except OSError:
                raise _ToolError("forbidden_path") from None
            os.close(fd)
            fd = nxt
    except BaseException:
        os.close(fd)
        raise
    return fd


def _open_file(dir_fd, name):
    """A single-link regular file in the folder, opened without following a link."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError as error:
        raise _open_error(error) from None
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        os.close(fd)
        raise _ToolError("forbidden_path")
    return fd, info


def _replace(dir_fd, name, data, mode, expected=None):
    """Write a temporary file beside the target, then rename it over the target; on any error the
    target stays as it was and the temporary file is removed. With `expected`, a target changed
    since it was read is a conflict."""
    temporary = f".tmp-{secrets.token_hex(8)}"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o666 if mode is None else 0o600, dir_fd=dir_fd)
    try:
        try:
            if mode is not None:
                os.fchmod(fd, mode)
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
        if expected is not None:
            try:
                now = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
            except OSError:
                raise _ToolError("conflict") from None
            if (now.st_ino, now.st_size, now.st_mtime_ns, now.st_ctime_ns) != (
                    expected.st_ino, expected.st_size, expected.st_mtime_ns,
                    expected.st_ctime_ns):
                raise _ToolError("conflict")
        os.replace(temporary, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        with suppress(OSError):
            os.unlink(temporary, dir_fd=dir_fd)
        raise


def _write(arguments, context, role, stage, rule):
    _check(arguments, {"path": lambda v: isinstance(v, str),
                       "content": _text_argument(MAX_CONTENT_BYTES)})
    parts = _target(arguments["path"], rule)
    dir_fd = _open_parent(context.root, parts)
    try:
        mode = None
        try:
            fd, info = _open_file(dir_fd, parts[-1])
            os.close(fd)
            mode = info.st_mode & 0o7777
        except _ToolError as error:
            if error.code != "not_found":
                raise
        _replace(dir_fd, parts[-1], arguments["content"].encode("utf-8"), mode)
    finally:
        os.close(dir_fd)
    return _envelope({"path": arguments["path"]}, False)


def _edit(arguments, context, role, stage, rule):
    _check(arguments, {"path": lambda v: isinstance(v, str),
                       "old_text": _text_argument(MAX_EDIT_TEXT_BYTES, 1),
                       "new_text": _text_argument(MAX_EDIT_TEXT_BYTES)})
    parts = _target(arguments["path"], rule)
    dir_fd = _open_dirs(context.root, parts[:-1])
    try:
        fd, info = _open_file(dir_fd, parts[-1])
        try:
            if info.st_size > MAX_EDIT_FILE_BYTES:
                raise _ToolError("tool_limit")
            data = os.pread(fd, MAX_EDIT_FILE_BYTES + 1, 0)
        finally:
            os.close(fd)
        try:
            text = codecs.decode(data, "utf-8")
        except UnicodeDecodeError:
            raise _ToolError("unsupported_file") from None
        if "\x00" in text:
            raise _ToolError("unsupported_file")
        if len(data) > MAX_EDIT_FILE_BYTES or text.count(arguments["old_text"]) != 1:
            raise _ToolError("conflict")
        result = text.replace(arguments["old_text"], arguments["new_text"]).encode("utf-8")
        if len(result) > MAX_EDIT_FILE_BYTES:
            raise _ToolError("tool_limit")
        _replace(dir_fd, parts[-1], result, info.st_mode & 0o7777, info)
    finally:
        os.close(dir_fd)
    return _envelope({"path": arguments["path"]}, False)


def _deprecate(arguments, context, role, stage, rule):
    _check(arguments, {"path": lambda v: isinstance(v, str),
                       "reason": lambda v: isinstance(v, str) and v.isprintable()
                       and 1 <= len(v) <= MAX_REASON_CHARS})
    path = arguments["path"]
    parts = _target(path, rule)
    dir_fd = _open_dirs(context.root, parts[:-1])
    try:
        fd, _ = _open_file(dir_fd, parts[-1])
        os.close(fd)
    finally:
        os.close(dir_fd)
    context.deprecations.append({"path": path, "role": role, "stage": stage,
                                 "reason": arguments["reason"]})
    return _envelope({"path": path}, False)


def _decoded_limit(handler):
    """Cap the UTF-8 size of the argument values, not their JSON-escaped size."""
    def run(arguments, *context):
        if sum(len(value.encode("utf-8")) for value in arguments.values()
               if isinstance(value, str)) > MAX_WRITE_INPUT_BYTES:
            raise _ToolError("tool_limit")
        return handler(arguments, *context)
    return run


WRITE_OPERATIONS = {WRITE: (_decoded_limit(_write), None), EDIT: (_decoded_limit(_edit), None),
                    DEPRECATE: (_deprecate, review_tools.MAX_TOOL_INPUT_BYTES)}


OPERATIONS = {"list_project_files": _list, "read_project_file": _read_project_file,
              "search_project_files": _search}


def _integer(minimum, maximum=None):
    prop = {"type": "integer", "minimum": minimum}
    if maximum is not None:
        prop["maximum"] = maximum
    return prop


def _schemas():
    def declare(name, description, properties):
        return {"name": name, "description": description,
                "parameters": {"type": "object", "properties": properties,
                               "required": list(properties), "additionalProperties": False}}

    return [
        declare("list_project_files", "List the project files you may read, under a prefix.",
                {"prefix": {"type": "string"}, "offset": _integer(0),
                 "limit": _integer(1, review_tools.MAX_LIST_LIMIT)}),
        declare("read_project_file", "Read a window of a project file you may read.",
                {"path": {"type": "string"}, "offset": _integer(0),
                 "length": {**_integer(review_tools.MIN_READ_LENGTH, review_tools.MAX_READ_LENGTH),
                            "description": "Number of characters, from "
                            f"{review_tools.MIN_READ_LENGTH} to {review_tools.MAX_READ_LENGTH}"}})]


def _read_schemas():
    search = {"name": "search_project_files",
              "description": "Find a literal text in the project files you may read.",
              "parameters": {"type": "object", "properties": {
                  "query": {"type": "string", "minLength": 1, "maxLength": MAX_QUERY_CHARS},
                  "prefix": {"type": "string"}, "offset": _integer(0),
                  "limit": _integer(1, MAX_SEARCH_LIMIT)},
                  "required": ["query", "prefix", "offset", "limit"],
                  "additionalProperties": False}}
    return [*_schemas(), search]


def _write_schemas(deprecating):
    def declare(name, description, properties):
        return {"name": name, "description": description,
                "parameters": {"type": "object", "properties": properties,
                               "required": list(properties), "additionalProperties": False}}

    text = {"type": "string"}
    schemas = [
        declare(WRITE, "Create or fully overwrite a project file you may change.",
                {"path": text, "content": text}),
        declare(EDIT, "Replace the single exact occurrence of old_text in a file you may change.",
                {"path": text, "old_text": {"type": "string", "minLength": 1},
                 "new_text": text})]
    if deprecating:
        schemas.append(declare(DEPRECATE, "Mark a file you may change for manual deletion.",
                               {"path": text, "reason": {"type": "string", "minLength": 1,
                                                         "maxLength": MAX_REASON_CHARS}}))
    return schemas


def toolset(role, stage, context):
    if context.api:
        if context.allowlist is None:
            raise denied("the API Reviewer needs an allowlist")
        if (role, stage) not in (REVIEW, EXPLAIN):
            raise denied("this role and stage cannot run over an API")
        return _schemas()
    if context.allowlist is not None:
        raise denied("an allowlist is only for the API Reviewer")
    if (role, stage) not in READS:
        raise denied("this role and stage have no tools")
    if (role, stage) not in WRITES:
        return _read_schemas()
    schemas = [*_read_schemas(), *_write_schemas(context.deprecations is not None)]
    if (role, stage) == DEVELOPER and context.make_tests is not None:
        schemas.append({"name": MAKE_TESTS, "description": "Run the project's tests on your code.",
                        "parameters": {"type": "object", "properties": {}, "required": [],
                                       "additionalProperties": False}})
    return schemas


def dispatch(role, stage, context, name, arguments):
    try:
        if context.api:
            if context.allowlist is None or (role, stage) not in (REVIEW, EXPLAIN):
                return review_tools._failure("unknown_tool")
            return review_tools.dispatch(name, arguments, root=context.root,
                                         allowlist=context.allowlist)
        reads, writes = READS.get((role, stage)), WRITES.get((role, stage))
        name = name if isinstance(name, str) else None
        if context.allowlist is not None or reads is None:
            return _failure("unknown_tool")
        if name in OPERATIONS:
            return guarded(OPERATIONS[name], arguments, context.root, _Rule(reads))
        if name == MAKE_TESTS:
            if (role, stage) != DEVELOPER or context.make_tests is None:
                return _failure("unknown_tool")
            if not isinstance(arguments, dict) or arguments:
                return _failure("invalid_arguments")
            # The runner owns the paths, limits and run counter; its report passes through.
            return _envelope(json.loads(context.make_tests()), False)
        if (name not in WRITE_OPERATIONS or writes is None
                or name == DEPRECATE and context.deprecations is None):
            return _failure("unknown_tool")
        handler, limit = WRITE_OPERATIONS[name]
        return guarded(handler, arguments, context, role, stage, _Rule(writes), limit=limit)
    except Exception:  # The contract's closed code for anything unexpected, never its text.
        return review_tools._failure("internal_error")
