"""The Reviewer's two read tools behind a fixed registry, checked before any file is touched.

`dispatch` takes a tool name and its arguments from the model, and the root and allowlist from the
trusted orchestrator. It returns the envelope `{ok, data, error, truncated}`; `error` holds only a
closed code, never a path, a content fragment or an exception text.
"""
import codecs
import errno
import json
import os
import stat

MAX_TOOL_INPUT_BYTES = 4096
MAX_RESULT_BYTES = 16384
MAX_LIST_LIMIT = 100
MIN_READ_LENGTH = 4
MAX_READ_LENGTH = 8192

SECRET_NAMES = frozenset({".git", ".netrc", ".npmrc", ".pypirc", "credentials.json"})
PRIVATE_KEYS = ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
ENV_EXAMPLES = frozenset({".env.example", ".env.sample"})


class _ToolError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check(arguments, spec):
    if set(arguments) != set(spec):
        raise _ToolError("invalid_arguments")
    for key, check in spec.items():
        if not check(arguments[key]):
            raise _ToolError("invalid_arguments")


def _relative_parts(path):
    """The components of a safe relative path, else a forbidden_path error."""
    if not isinstance(path, str) or not path or "\x00" in path or path.startswith("/"):
        raise _ToolError("forbidden_path")
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise _ToolError("forbidden_path")
    if any(is_secret(part) for part in parts):
        raise _ToolError("forbidden_path")
    return parts


def is_safe_path(path):
    """True if `path` passes the same checks as a path the model sends."""
    try:
        _relative_parts(path)
    except _ToolError:
        return False
    return True


def is_secret(name):
    name = name.casefold()
    if name in ENV_EXAMPLES:
        return False
    return (name in SECRET_NAMES or name == ".env" or name.startswith(".env.")
            or name.endswith((".pem", ".key")) or name.startswith(PRIVATE_KEYS))


def is_env(name):
    """An `.env` or `.env.*` name that is not a template."""
    return name.casefold().startswith(".env") and is_secret(name)


def _open_error(error):
    return _ToolError("not_found" if error.errno == errno.ENOENT else "forbidden_path")


def _open_dirs(root, parts):
    """Open the directory chain below root without following a symlink; return the last fd."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            try:
                nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except OSError as error:
                raise _open_error(error) from None
            os.close(fd)
            fd = nxt
    except BaseException:
        os.close(fd)
        raise
    return fd


def _open_regular(root, parts):
    dir_fd = _open_dirs(root, parts[:-1])
    try:
        try:
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        except OSError as error:
            raise _open_error(error) from None
    finally:
        os.close(dir_fd)
    info = os.fstat(fd)
    # A hard link can name a file from outside the allowed paths, so only single links are read.
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        os.close(fd)
        raise _ToolError("forbidden_path")
    return fd


def _envelope(data, truncated):
    return {"ok": True, "data": data, "error": None, "truncated": truncated}


def _failure(code):
    return {"ok": False, "data": None, "error": {"code": code}, "truncated": False}


def _size(result):
    return len(json.dumps(result, ensure_ascii=False).encode("utf-8"))


def _fit(count, build):
    """The largest n <= count for which build(n) fits MAX_RESULT_BYTES (sizes only grow with n)."""
    low, high = 0, count
    while low < high:
        mid = (low + high + 1) // 2
        if _size(build(mid)) <= MAX_RESULT_BYTES:
            low = mid
        else:
            high = mid - 1
    return low


def _list_project_files(arguments, root, allowlist):
    _check(arguments, {"prefix": lambda v: isinstance(v, str),
                       "offset": lambda v: _is_int(v) and v >= 0,
                       "limit": lambda v: _is_int(v) and 1 <= v <= MAX_LIST_LIMIT})
    prefix = arguments["prefix"].removesuffix("/")
    parts = _relative_parts(prefix)
    names = set()
    for entry in allowlist:
        try:
            _relative_parts(entry)
        except _ToolError:
            continue
        names.add(entry)
    paths = sorted(name for name in names if name.startswith(prefix + "/"))
    if not paths:
        raise _ToolError("forbidden_path")
    os.close(_open_dirs(root, parts))
    start = arguments["offset"]
    page = paths[start:start + arguments["limit"]]

    def build(count):
        end = start + count
        more = end < len(paths)
        return _envelope({"paths": page[:count], "next_offset": end if more else None,
                          "truncated": more}, more)

    count = _fit(len(page), build)
    if count == 0 and page:
        raise _ToolError("output_limit")
    return build(count)


def _read_project_file(arguments, root, allowlist):
    _check(arguments, {"path": lambda v: isinstance(v, str),
                       "offset": lambda v: _is_int(v) and v >= 0,
                       "length": lambda v: _is_int(v) and MIN_READ_LENGTH <= v <= MAX_READ_LENGTH})
    path = arguments["path"]
    parts = _relative_parts(path)
    if path not in allowlist:
        raise _ToolError("forbidden_path")
    fd = _open_regular(root, parts)
    try:
        size = os.fstat(fd).st_size
        offset = arguments["offset"]
        if offset > size:
            raise _ToolError("invalid_arguments")
        window = os.pread(fd, arguments["length"], offset)
    finally:
        os.close(fd)
    if offset < size and 0x80 <= window[0] <= 0xBF:
        raise _ToolError("invalid_arguments")
    final = offset + len(window) >= size
    try:
        text = codecs.getincrementaldecoder("utf-8")().decode(window, final)
    except UnicodeDecodeError:
        raise _ToolError("unsupported_file") from None
    if "\x00" in text:
        raise _ToolError("unsupported_file")

    def build(count):
        end = offset + len(text[:count].encode("utf-8"))
        more = end < size
        return _envelope({"text": text[:count], "next_offset": end if more else None,
                          "truncated": more}, more)

    count = _fit(len(text), build)
    if count == 0 and text:
        raise _ToolError("output_limit")
    return build(count)


REGISTRY = {"list_project_files": _list_project_files, "read_project_file": _read_project_file}


def dispatch(name, arguments, *, root, allowlist):
    handler = REGISTRY.get(name) if isinstance(name, str) else None
    if handler is None:
        return _failure("unknown_tool")
    return guarded(handler, arguments, root, frozenset(allowlist))


def guarded(handler, arguments, *context, limit=MAX_TOOL_INPUT_BYTES):
    """Run a tool handler after the argument type and size checks; a tool error becomes its code."""
    if not isinstance(arguments, dict):
        return _failure("invalid_arguments")
    try:
        encoded = json.dumps(arguments, ensure_ascii=False).encode("utf-8")
    except (TypeError, ValueError):
        return _failure("invalid_arguments")
    if limit is not None and len(encoded) > limit:
        return _failure("tool_limit")
    try:
        return handler(arguments, *context)
    except _ToolError as error:
        return _failure(error.code)
