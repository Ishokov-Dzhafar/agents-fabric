"""The workflow tools of the stdio MCP server as a ToolExecutorPort.

Failures are closed codes only: exception and server text never leave this module, and
nothing is retried here.
"""

import json
import logging
import os
import re
import threading
from contextlib import contextmanager, suppress
from pathlib import Path

from anyio.from_thread import start_blocking_portal
from mcp import Client, StdioServerParameters, stdio_client
from mcp_types import CallToolRequest, CallToolRequestParams, ListToolsRequest
from pydantic import TypeAdapter, ValidationError

from domain.agent import ToolResult, ToolSpec

_TOOL_NAMES = frozenset({
    "search_code_and_adr", "read_symbol_context", "run_readonly_check", "save_patch_proposal",
})
_HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint")  # the order of ToolSpec's flags
_ENVELOPE = frozenset({"ok", "data", "error_code", "retryable", "truncated"})
_MAX_RESULT_BYTES = 16 * 1024
_MAX_ARGUMENT_DEPTH = 64  # the real schemas are flat; the SDK fails on very deep values
_ERROR_CODE = re.compile(r"[a-z_]{1,40}")
# The SDK loggers that can quote what the server sent, in their messages or tracebacks.
_SDK_LOGGERS = ("client", "mcp.client.client", "mcp.client.stdio", "mcp.shared.jsonrpc_dispatcher")


class McpToolError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class McpToolExecutorAdapter:
    """One server process for the life of the `with` block. A timeout ends it early."""

    def __init__(
        self, argv: list[str], *, env: dict[str, str], cwd: Path,
        timeout_s: float = 360,  # above the 300 s of the check
    ) -> None:
        self._params = StdioServerParameters(command=argv[0], args=argv[1:], env=env, cwd=cwd)
        self._timeout_s = timeout_s
        self._lock = threading.Lock()
        self._session = None  # the open context manager
        self._portal = None
        self._client = None
        self._entered = False
        self._specs: list[ToolSpec] = []  # the latest verified listing
        self._names: frozenset[str] = frozenset()  # verified by the latest listing
        self._catalogue_error: str | None = None

    def __enter__(self):
        if self._entered:  # one server process per adapter: nothing carries over to another
            raise McpToolError("tool_session_failed")
        self._entered = True
        session = self._open()
        try:
            self._portal, self._client = session.__enter__()
        except Exception:
            raise McpToolError("tool_session_failed") from None
        self._session = session
        return self

    def __exit__(self, *exc_info) -> None:
        self._close()

    def list_tools(self) -> list[ToolSpec]:
        with self._lock:
            # The runner lists before every step, also after a timeout has ended the server.
            if self._session is None and self._specs:
                return list(self._specs)
            self._specs, self._names, self._catalogue_error = [], frozenset(), None
            try:
                specs = self._list()
            except McpToolError as error:
                self._catalogue_error = error.code
                raise
            self._specs = specs
            self._names = frozenset(spec.name for spec in specs)
            return list(specs)

    def execute(self, tool_name: str, arguments: dict) -> ToolResult:
        with self._lock:
            if self._session is None:
                return _failed("tool_session_closed")
            if self._catalogue_error:
                return _failed(self._catalogue_error)
            if tool_name not in self._names:
                return _failed("tool_unknown")
            if _too_deep(arguments):
                return _failed("invalid_input")
            try:
                # A lone surrogate would kill the SDK's writer instead of failing the call.
                json.dumps(arguments, ensure_ascii=False, allow_nan=False).encode()
            except (TypeError, ValueError):
                return _failed("invalid_input")
            try:
                params = CallToolRequestParams(name=tool_name, arguments=arguments)
                return _tool_result(self._request(CallToolRequest(params=params)))
            except TimeoutError:
                return _failed("tool_timeout")
            except ValidationError:
                return _failed("tool_response_invalid")
            except Exception:
                return _failed("tool_protocol_error")

    @contextmanager
    def _open(self):
        # The server's stderr is discarded: it may carry project text or secrets.
        with start_blocking_portal() as portal, open(os.devnull, "w") as errlog, \
                _muted_sdk_logs(portal.call(threading.get_ident)):
            client = Client(
                stdio_client(self._params, errlog), read_timeout_seconds=self._timeout_s)
            # The portal enters and leaves the client in one task, as the SDK requires.
            with portal.wrap_async_context_manager(client):
                yield portal, client

    def _close(self) -> None:
        session, self._session = self._session, None
        if session is not None:
            with suppress(Exception):  # a broken server may fail the SDK's own shutdown
                session.__exit__(None, None, None)

    def _request(self, request) -> dict:
        """The raw result: the SDK's models would coerce "yes" or 1 to a boolean."""
        future = self._portal.start_task_soon(
            self._client.session.send_request, request, TypeAdapter(dict),
            2 * self._timeout_s,  # the deadline below fires first
        )
        try:
            return future.result(self._timeout_s)
        except BaseException as error:
            # A timeout or an interrupt leaves the call running: cancel it and end the server.
            if isinstance(error, TimeoutError) or not isinstance(error, Exception):
                future.cancel()
                self._close()
            raise

    def _list(self) -> list[ToolSpec]:
        if self._session is None:
            raise McpToolError("tool_session_closed")
        try:
            listed = self._request(ListToolsRequest())["tools"]
            specs = {}
            for tool in listed:
                name = tool["name"]
                hints = [tool["annotations"][key] for key in _HINTS]
                if (name not in _TOOL_NAMES or name in specs
                        # The runner asks the human only for a tool listed as destructive.
                        or (name == "save_patch_proposal" and hints[1] is not True)
                        or any(type(hint) is not bool for hint in hints)):
                    raise McpToolError("tool_metadata_invalid")
                specs[name] = ToolSpec(
                    name, tool.get("description", ""), tool["inputSchema"], *hints)
        except McpToolError:
            raise
        except TimeoutError:
            raise McpToolError("tool_timeout") from None
        except (ValidationError, KeyError, TypeError):
            raise McpToolError("tool_metadata_invalid") from None
        except Exception:
            raise McpToolError("tool_protocol_error") from None
        return list(specs.values())


@contextmanager
def _muted_sdk_logs(thread_id: int):
    """Drop what the SDK logs from one session's event loop thread; other users keep theirs."""
    def other_thread(record: logging.LogRecord) -> bool:
        return record.thread != thread_id

    loggers = [logging.getLogger(name) for name in _SDK_LOGGERS]
    for logger in loggers:
        logger.addFilter(other_thread)
    try:
        yield
    finally:
        for logger in loggers:
            logger.removeFilter(other_thread)


def _too_deep(value: object) -> bool:
    level = [value]
    for _ in range(_MAX_ARGUMENT_DEPTH):
        level = [
            child for item in level if isinstance(item, (dict, list, tuple))
            for child in (item.values() if isinstance(item, dict) else item)
        ]
        if not level:
            return False
    return True


def _failed(code: str) -> ToolResult:
    return ToolResult(ok=False, error_code=code)


def _tool_result(raw: dict) -> ToolResult:
    """The server's envelope, if it is exactly one and agrees with isError."""
    body = raw.get("structuredContent")
    if not (
        isinstance(body, dict)
        and body.keys() == _ENVELOPE
        and all(type(body[key]) is bool for key in ("ok", "retryable", "truncated"))
        and (body["error_code"] is None if body["ok"]
             else isinstance(body["error_code"], str)
             and _ERROR_CODE.fullmatch(body["error_code"]))
        and raw.get("isError", False) is (not body["ok"])
        and len(json.dumps(body, ensure_ascii=False).encode(errors="replace")) <= _MAX_RESULT_BYTES
    ):
        return _failed("tool_response_invalid")
    return ToolResult(**body)
