"""UT-11 S1: the shared MCP server has no resources (docs/plans/e5-tools-contract.md section 4).

Assumed rules (Codex CLI cannot be told to ignore MCP resources, so the server must be empty):
- `resources/list` answers `{"resources": []}` and `resources/templates/list` answers
  `{"resourceTemplates": []}`, whatever the params are.
- `resources/read` is refused BEFORE the URI is interpreted: JSON-RPC error -32000, message
  `resource_read_denied`, for any params. No file system access, and the URI is not echoed in
  the error, the logs or stderr.
- `initialize` declares `capabilities == {"tools": {}, "resources": {}}`.
- tools, unknown methods (-32601), invalid requests and notifications behave as before.
"""
import builtins
import json
import logging
import os
from unittest import mock

import pytest
from test_role_tools_mcp import (
    PROTOCOL,
    READ,
    STAGES,
    Env,
    Server,
    context,
    everything_written,
)

from infrastructure.llm.role_tools import toolset
from infrastructure.llm.role_tools_mcp import RoleToolsServer

DENIED = {"code": -32000, "message": "resource_read_denied"}
LIST_METHODS = (("resources/list", "resources"), ("resources/templates/list", "resourceTemplates"))
PARAMS = [None, {}, {"cursor": "x"}, [], "garbage", 7, {"uri": 5}]
URIS = ["file:///etc/passwd", "http://example.com", "../secret", "/etc/hosts", "app/../../x",
        "file:///proc/self/environ", "file://localhost/etc/passwd", "link/../../etc/passwd", ""]
ROLES = [("developer", "code"), ("qa", "tests"), ("reviewer", "review")]
SECRET = "CANARY_RESOURCE_BODY_UT11_3c9e"


@pytest.fixture
def env(tmp_path, logs_dir):
    state = Env(tmp_path, logs_dir)
    yield state
    for server in state.servers:
        server.stop()


def local(tmp_path, role, stage):
    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    runner = (lambda: json.dumps({"passed": 1})) if (role, stage) == ("developer", "code") else None
    return RoleToolsServer(role, stage, root, runner)


def message(method, params=None, identifier=7):
    request = {"jsonrpc": "2.0", "id": identifier, "method": method}
    if params is not None:
        request["params"] = params
    return request


def raw_reply(server, method, params):
    """The answer with the params exactly as given, even when they are null or a string."""
    server.next_id += 1
    request = {"jsonrpc": "2.0", "id": server.next_id, "method": method}
    if params is not None:
        request["params"] = params
    server.send_raw(json.dumps(request))
    return server.read()


# --- in process: the answers --------------------------------------------------------------------

@pytest.mark.parametrize(("role", "stage"), ROLES)
@pytest.mark.parametrize(("method", "key"), LIST_METHODS)
@pytest.mark.parametrize("params", PARAMS)
def test_the_list_methods_answer_an_empty_list(tmp_path, role, stage, method, key, params):
    reply = local(tmp_path, role, stage).handle(message(method, params))
    assert reply == {"jsonrpc": "2.0", "id": 7, "result": {key: []}}


@pytest.mark.parametrize(("role", "stage"), ROLES)
@pytest.mark.parametrize("params", PARAMS)
def test_resources_read_is_denied_for_any_params(tmp_path, role, stage, params):
    reply = local(tmp_path, role, stage).handle(message("resources/read", params))
    assert reply == {"jsonrpc": "2.0", "id": 7, "error": DENIED}


@pytest.mark.parametrize(("role", "stage"), ROLES)
@pytest.mark.parametrize("uri", URIS)
def test_resources_read_is_denied_for_every_uri_without_echoing_it(tmp_path, role, stage, uri):
    reply = local(tmp_path, role, stage).handle(message("resources/read", {"uri": uri}))
    assert reply["error"] == DENIED and "result" not in reply
    assert uri not in json.dumps(reply) or uri == ""


def test_resources_read_of_a_real_file_under_the_root_leaks_nothing(tmp_path, caplog):
    server = local(tmp_path, "developer", "code")
    target = server.context.root / "secret.txt"
    target.write_text(SECRET)
    caplog.set_level(logging.DEBUG)
    for uri in (str(target), target.as_uri(), "secret.txt"):
        reply = server.handle(message("resources/read", {"uri": uri}))
        assert reply["error"] == DENIED
        assert SECRET not in json.dumps(reply) and str(target) not in json.dumps(reply)
    assert SECRET not in caplog.text and str(target) not in caplog.text


def test_resources_read_does_not_touch_the_file_system(tmp_path):
    server = local(tmp_path, "reviewer", "review")
    boom = OSError("file system access during resources/read")
    with mock.patch.object(builtins, "open", side_effect=boom), \
            mock.patch.object(os, "open", side_effect=boom), \
            mock.patch.object(os, "stat", side_effect=boom), \
            mock.patch.object(os, "listdir", side_effect=boom), \
            mock.patch.object(os, "scandir", side_effect=boom):
        for params in ({"uri": "file:///etc/passwd"}, {"uri": "../secret"}, {}, None):
            assert server.handle(message("resources/read", params))["error"] == DENIED
        for method, key in LIST_METHODS:
            assert server.handle(message(method))["result"] == {key: []}


def test_resources_read_does_not_interpret_its_params(tmp_path):
    class Trap(dict):
        def trap(self, *_):
            raise AssertionError("params interpreted")

        __getitem__ = get = __contains__ = __iter__ = items = keys = values = trap

    server = local(tmp_path, "qa", "tests")
    request = message("resources/read")
    request["params"] = Trap(uri="file:///etc/passwd")
    assert server.handle(request)["error"] == DENIED


def test_a_resources_notification_gets_no_answer(tmp_path):
    server = local(tmp_path, "qa", "tests")
    for method in ("resources/read", "resources/list", "resources/templates/list"):
        request = message(method, {"uri": "file:///etc/passwd"})
        del request["id"]
        assert server.handle(request) is None


def test_initialize_declares_tools_and_resources_capabilities(tmp_path):
    reply = local(tmp_path, "developer", "code").handle(message("initialize", {
        "protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "t"}}))
    assert reply["result"]["capabilities"] == {"tools": {}, "resources": {}}
    assert reply["result"]["protocolVersion"] == PROTOCOL


# --- in process: what stays as it was -----------------------------------------------------------

@pytest.mark.parametrize(("role", "stage"), STAGES)
def test_tools_list_is_unchanged(tmp_path, role, stage):
    server = local(tmp_path, role, stage)
    expected = [tool["name"] for tool in toolset(role, stage, context(tmp_path, role, stage))]
    reply = server.handle(message("tools/list"))
    assert [tool["name"] for tool in reply["result"]["tools"]] == expected


@pytest.mark.parametrize("method", ["resources/subscribe", "resources/unsubscribe", "resources",
                                    "resources/", "resources/read/x", "RESOURCES/READ",
                                    "prompts/list", "tools/execute", "completion/complete"])
def test_other_methods_are_still_method_not_found(tmp_path, method):
    reply = local(tmp_path, "developer", "code").handle(message(method, {}))
    assert reply == {"jsonrpc": "2.0", "id": 7,
                     "error": {"code": -32601, "message": "method not found"}}


@pytest.mark.parametrize("request_", [
    {"jsonrpc": "1.0", "id": 7, "method": "resources/read"},
    {"jsonrpc": "2.0", "id": True, "method": "resources/list"},
    {"jsonrpc": "2.0", "id": [1], "method": "resources/templates/list"},
    {"jsonrpc": "2.0", "id": 7, "method": 3},
    [message("resources/read")], "resources/read", None])
def test_an_invalid_request_is_still_invalid_not_a_resources_answer(tmp_path, request_):
    reply = local(tmp_path, "developer", "code").handle(request_)
    assert reply["error"]["code"] == -32600 and reply["id"] is None


# --- over stdio ---------------------------------------------------------------------------------

@pytest.mark.parametrize(("role", "stage"), ROLES)
def test_over_stdio_the_resources_are_empty_and_reads_are_denied(env, role, stage):
    server = env.start(role, stage)
    assert server.rpc("resources/list")["result"] == {"resources": []}
    assert server.rpc("resources/templates/list")["result"] == {"resourceTemplates": []}
    for params in PARAMS:
        assert raw_reply(server, "resources/read", params)["error"] == DENIED
    assert server.call("read_project_file", {**READ, "path": "tasks/t1.md"})["ok"] is True


def test_over_stdio_initialize_declares_the_resources_capability(env):
    server = Server(env.environ("developer", "code"), env.project)
    env.servers.append(server)
    assert server.initialize()["result"]["capabilities"] == {"tools": {}, "resources": {}}


def test_over_stdio_a_denied_read_leaks_neither_file_nor_uri(env):
    server = env.start("developer", "code")
    secret = env.project / "app" / "secret.txt"
    secret.write_text(SECRET)
    uris = [*URIS, str(secret), secret.as_uri(), "app/secret.txt"]
    replies = [server.rpc("resources/read", {"uri": uri}) for uri in uris]
    assert all(reply["error"] == DENIED for reply in replies)
    assert server.call("read_project_file", READ)["ok"] is True
    stderr = server.stop()
    text = everything_written(env, stderr) + json.dumps(replies)
    assert SECRET not in text
    for leaked in ("/etc/passwd", "example.com", "../secret", "secret.txt", str(env.project)):
        assert leaked not in stderr
    assert "/etc/passwd" not in text and "example.com" not in text
    assert "Traceback" not in stderr


def test_over_stdio_a_resources_notification_gets_no_answer(env):
    server = env.start("reviewer", "review")
    server.send_raw(json.dumps({"jsonrpc": "2.0", "method": "resources/read",
                                "params": {"uri": "file:///etc/passwd"}}))
    assert server.rpc("ping")["result"] == {}


def test_over_stdio_a_batch_is_still_an_invalid_request(env):
    server = env.start("reviewer", "review")
    server.send_raw(json.dumps([message("resources/list"), message("resources/read", {})]))
    assert server.read()["error"]["code"] == -32600
    assert server.rpc("resources/list")["result"] == {"resources": []}


def test_over_stdio_an_unknown_method_is_still_method_not_found(env):
    server = env.start("reviewer", "review")
    assert server.rpc("tools/execute")["error"]["code"] == -32601
    assert server.rpc("resources/subscribe", {"uri": "x"})["error"]["code"] == -32601
