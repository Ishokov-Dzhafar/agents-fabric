"""A thin stdio MCP transport for the shared role tools, and the journal of their calls.

Newline-delimited JSON-RPC 2.0. The launch parameters come from the factory's environment, never
from the model. The tools are exactly `role_tools.toolset`, every call goes through
`role_tools.dispatch`; this module holds no permission rules. The journal records one line per
call, `<runs dir>/<run id>/tool-journal.jsonl`: relative paths and sizes, never contents.
"""
import json
import os
import re
import stat
import sys
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path

from infrastructure.llm.review_tools import _ToolError
from infrastructure.llm.role_tools import ToolContext, dispatch, toolset
from infrastructure.paths import REPO_ROOT

MAX_LINE_BYTES = 4 * 1024 * 1024
MAX_NUMBER_LOGGED = 10**9
MAX_DEPRECATIONS = 1000
MAX_EXISTING_BYTES = 4 * 1024 * 1024
OUTCOME = ("ok", "code", "truncated", "result_bytes", "duration_ms")
REFUSED = {"ok": False, "data": None, "error": {"code": "internal_error"}, "truncated": False}
MAX_PATH_LOGGED = 200
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
TOOL_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
SAFE_PATH = re.compile(r"[\w.@+-]+(/[\w.@+-]+)*", re.ASCII)
PARSE_ERROR, INVALID_REQUEST, NO_METHOD, INVALID_PARAMS = -32700, -32600, -32601, -32602
MASKED = "<masked>"


class LaunchError(Exception):
    """The factory's launch parameters are missing or invalid."""


def _path(value):
    """A path the journal may keep: a plain relative path of safe characters, else masked."""
    if (not isinstance(value, str) or len(value) > MAX_PATH_LOGGED
            or value and not SAFE_PATH.fullmatch(value)
            or {".", ".."} & set(value.split("/"))):
        return MASKED
    return value


def _size(value):
    return len(value.encode("utf-8", "replace")) if isinstance(value, str) else None


def _count(value):
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    return max(-MAX_NUMBER_LOGGED, min(MAX_NUMBER_LOGGED, value))


def _chars(value):
    return len(value) if isinstance(value, str) else None


def summarize(arguments):
    """The journal's view of the arguments: paths, numbers and sizes, no texts."""
    if not isinstance(arguments, dict):
        return {}
    kept = {}
    for key in ("path", "prefix"):
        if key in arguments:
            kept[key] = _path(arguments[key])
    for key in ("offset", "length", "limit"):
        if key in arguments:
            kept[key] = _count(arguments[key])
    for key, label in (("query", "query_chars"), ("reason", "reason_chars")):
        if key in arguments:
            kept[label] = _chars(arguments[key])
    for key, label in (("content", "content_bytes"), ("old_text", "old_bytes"),
                       ("new_text", "new_bytes")):
        if key in arguments:
            kept[label] = _size(arguments[key])
    return kept


def _write_all(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


class _Appender:
    """A private JSON-lines file of the run folder. After a failed write the torn bytes stay and
    the next line starts on a new line, so only the torn one is unreadable."""

    fd = None
    dirty = False
    existing = 0

    def open_file(self, name, dir_fd, count=False):
        """Open without following a link or waiting on a pipe; only a single-link regular file."""
        if dir_fd is None:
            raise OSError("no run folder")
        fd = os.open(name, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=dir_fd)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OSError("not a private regular file")
            os.fchmod(fd, 0o600)
            if info.st_size:
                self.dirty = os.pread(fd, 1, info.st_size - 1) != b"\n"
                if count:
                    self.existing = os.pread(fd, MAX_EXISTING_BYTES, 0).count(b"\n")
        except BaseException:
            os.close(fd)
            raise
        self.fd = fd

    def close(self):
        """Release the file; a second call does nothing."""
        fd, self.fd = self.fd, None
        if fd is not None:
            os.close(fd)

    def write_line(self, line):
        data = (b"\n" if self.dirty else b"") + line.encode("utf-8") + b"\n"
        try:
            _write_all(self.fd, data)
        except BaseException:
            self.dirty = True
            raise
        self.dirty = False


def open_run_folder(runs, run_id):
    """The run folder as a descriptor at mode 0700; a link in its place is refused."""
    runs.mkdir(mode=0o700, parents=True, exist_ok=True)
    with suppress(FileExistsError):
        os.mkdir(runs / run_id, 0o700)
    fd = os.open(runs / run_id, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchmod(fd, 0o700)
    except BaseException:
        os.close(fd)
        raise
    return fd


class Journal(_Appender):
    """Write-ahead: a call's record is written before the call runs, so its outcome is unknown."""

    def __init__(self, dir_fd, run_id, role, stage):
        self.open_file("tool-journal.jsonl", dir_fd)
        self.fixed = {"run_id": run_id, "role": role, "stage": stage}

    def before(self, name, arguments):
        """True if the record is on disk; on any failure the call must not run."""
        line = {"ts": datetime.now(timezone.utc).isoformat(), **self.fixed,
                "tool": name if TOOL_NAME.fullmatch(name) else "<invalid>",
                "arguments": summarize(arguments), **dict.fromkeys(OUTCOME)}
        try:
            self.write_line(json.dumps(line))
        except Exception:
            return False
        return True


def _refused(*_):
    raise TypeError("the deprecations can only be appended")


class DeprecationStore(list, _Appender):
    """The deprecation list of the run, also appended to `deprecations.jsonl` for the factory.
    The bound counts the entries of the whole run; `dir_fd` is set once the run folder is open."""

    dir_fd = None
    extend = insert = remove = pop = clear = sort = reverse = _refused
    __setitem__ = __delitem__ = __iadd__ = __imul__ = _refused

    def close(self):
        """Release the file and drop the run folder: a later append fails, it does not reopen."""
        self.dir_fd = None
        super().close()

    def append(self, entry):
        if self.fd is None:
            self.open_file("deprecations.jsonl", self.dir_fd, count=True)
        if self.existing + len(self) >= MAX_DEPRECATIONS:
            raise _ToolError("tool_limit")
        self.write_line(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **entry}))
        list.append(self, entry)


class RoleToolsServer:
    def __init__(self, role, stage, root, make_tests=None):
        self.role, self.stage, self.journal = role, stage, None
        self.dir_fd = None
        self.deprecations = DeprecationStore()
        self.context = ToolContext(root, deprecations=self.deprecations, make_tests=make_tests)
        self.tools = [{"name": tool["name"], "description": tool["description"],
                       "inputSchema": tool["parameters"]}
                      for tool in toolset(role, stage, self.context)]

    def close(self):
        """Release the journal, the deprecations file and the run folder; safe to repeat."""
        dir_fd, self.dir_fd = self.dir_fd, None
        try:
            with suppress(OSError):
                if self.journal is not None:
                    self.journal.close()
        finally:
            try:
                with suppress(OSError):
                    self.deprecations.close()
            finally:
                if dir_fd is not None:
                    with suppress(OSError):
                        os.close(dir_fd)

    def handle(self, message):
        """The answer to one parsed message, or None for a notification."""
        if not isinstance(message, dict):
            return _error(None, INVALID_REQUEST, "invalid request")
        has_id = "id" in message
        identifier = message.get("id")
        method = message.get("method")
        if (message.get("jsonrpc") != "2.0" or not isinstance(method, str)
                or has_id and (isinstance(identifier, bool)
                               or not isinstance(identifier, (int, str)))):
            return _error(None, INVALID_REQUEST, "invalid request")
        if not has_id:
            return None
        params = message.get("params")
        if method == "resources/read":
            return {"jsonrpc": "2.0", "id": identifier,
                    "error": {"code": -32000, "message": "resource_read_denied"}}
        if method == "resources/list":
            return _result(identifier, {"resources": []})
        if method == "resources/templates/list":
            return _result(identifier, {"resourceTemplates": []})
        if method == "ping":
            return _result(identifier, {})
        if method == "initialize":
            if not isinstance(params, dict) or not isinstance(params.get("protocolVersion"), str):
                return _error(identifier, INVALID_PARAMS, "invalid params")
            return _result(identifier, {"protocolVersion": params["protocolVersion"],
                                        "capabilities": {"tools": {}, "resources": {}},
                                        "serverInfo": {"name": "factory-role-tools",
                                                       "version": "1"}})
        if method == "tools/list":
            return _result(identifier, {"tools": self.tools})
        if method == "tools/call":
            return self._call(identifier, params)
        return _error(identifier, NO_METHOD, "method not found")

    def _call(self, identifier, params):
        shaped = isinstance(params, dict)
        name = params.get("name") if shaped else None
        arguments = params.get("arguments", {}) if shaped else {}
        # One record per call, written first: a call that cannot be recorded does not run.
        recorded = self.journal.before(name if isinstance(name, str) else "", arguments)
        if not isinstance(name, str):
            return _error(identifier, INVALID_PARAMS, "invalid params")
        envelope = (dispatch(self.role, self.stage, self.context, name, arguments)
                    if recorded else REFUSED)
        return _result(identifier, {"content": [{"type": "text", "text": json.dumps(envelope)}],
                                    "isError": not envelope["ok"]})


def _result(identifier, result):
    return {"jsonrpc": "2.0", "id": identifier, "result": result}


def _error(identifier, code, message):
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def launch(env, make_tests_for):
    """Build the server from the factory's environment, or raise LaunchError."""
    role, stage = env.get("FACTORY_TOOLS_ROLE", ""), env.get("FACTORY_TOOLS_STAGE", "")
    root, run_id = env.get("FACTORY_TOOLS_ROOT", ""), env.get("FACTORY_RUN_ID", "")
    runs = Path(env.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    if not root or not Path(root).is_dir() or not RUN_ID.fullmatch(run_id) \
            or not runs.is_absolute():
        raise LaunchError
    try:
        # The toolset rejects an unsupported role and stage before the run folder is created.
        server = RoleToolsServer(role, stage, Path(root), make_tests_for(role, stage))
    except Exception:
        raise LaunchError from None
    try:
        dir_fd = open_run_folder(runs, run_id)
        server.dir_fd = dir_fd
        server.journal = Journal(dir_fd, run_id, role, stage)
        server.deprecations.dir_fd = dir_fd
    except Exception:
        server.close()
        raise LaunchError from None
    return server


def _read_line(stream):
    """(line, True), (None, True) at the end, or (None, False) for a line that was too long."""
    line = stream.readline(MAX_LINE_BYTES + 1)
    if not line:
        return None, True
    if len(line) > MAX_LINE_BYTES and not line.endswith(b"\n"):
        while True:
            rest = stream.readline(MAX_LINE_BYTES)
            if not rest or rest.endswith(b"\n"):
                break
        return None, False
    return line, True


def serve(server, stdin, stdout):
    while True:
        line, within_limit = _read_line(stdin)
        if line is None and within_limit:
            return
        if line is None:
            answer = _error(None, INVALID_REQUEST, "request too large")
        elif not line.strip():
            continue
        else:
            try:
                message = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError):
                answer = _error(None, PARSE_ERROR, "parse error")
            else:
                answer = server.handle(message)
        if answer is not None:
            stdout.write((json.dumps(answer) + "\n").encode("utf-8"))
            stdout.flush()


def main(make_tests_for):
    try:
        server = launch(os.environ, make_tests_for)
    except LaunchError:
        sys.stderr.write("role tools: invalid launch parameters\n")
        return 2
    try:
        serve(server, sys.stdin.buffer, sys.stdout.buffer)
    except Exception:  # Never its text: it may hold a path or a fragment of a request.
        sys.stderr.write("role tools: stopped\n")
        return 1
    finally:
        with suppress(Exception):
            server.close()
    return 0
