"""AM-15: McpToolExecutorAdapter over a real stdio child that misbehaves on request.

The fake server speaks raw JSON-RPC, so it can send what the SDK server never would.
"""

import inspect
import json
import logging
import os
import signal
import sys
import threading
import time

import pytest

from application.agent_runner import AgentRunner
from domain.agent import (
    AgentDecision,
    AgentToolCall,
    LLMCallResult,
    StopReason,
    TokenUsage,
    ToolResult,
    ToolSpec,
)
from infrastructure.mcp.client_adapter import McpToolError, McpToolExecutorAdapter

SECRET = "FIXTURE_SECRET_7f3a"
LIMIT = 16 * 1024
SEARCH, READ = "search_code_and_adr", "read_symbol_context"
CHECK, SAVE = "run_readonly_check", "save_patch_proposal"
# (readOnlyHint, destructiveHint, idempotentHint) of the project's server.
HINTS = {SEARCH: (True, False, True), READ: (True, False, True),
         CHECK: (True, False, False), SAVE: (False, True, False)}
HINT_KEYS = ("readOnlyHint", "destructiveHint", "idempotentHint")

FAKE_SERVER = r"""
import json
import os
import select
import sys
import time

scenario = json.load(open(sys.argv[1]))
open(scenario["pid"], "w").write(str(os.getpid()))
buffer = b""
calls = 0
listed = 0
started = False


def noise(stage):
    # Raw lines the client cannot accept, with time for it to report them.
    for line in scenario["noise"].get(stage, []):
        sys.stdout.write(line + "\n")
        sys.stdout.flush()
        time.sleep(0.3)


def log(entry):
    with open(scenario["log"], "a") as file:
        file.write(json.dumps(entry) + "\n")


def send(message_id, body):
    line = json.dumps({"jsonrpc": "2.0", "id": message_id, **body}) + "\n"
    sys.stdout.write(line)
    sys.stdout.flush()


def lines():
    global buffer
    while True:
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            yield json.loads(line)
        chunk = os.read(0, 65536)
        if not chunk:
            return
        buffer += chunk


for message in lines():
    method, message_id = message.get("method"), message.get("id")
    if scenario["start"] == "exit":
        print(scenario["secret"], file=sys.stderr)
        sys.exit(1)
    if scenario["start"] == "hang":
        time.sleep(60)
    if not started:
        started = True
        noise("start")
    if message_id is None:
        continue
    if method == "initialize":
        send(message_id, {"result": {
            "protocolVersion": message["params"]["protocolVersion"],
            "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}}})
    elif method == "tools/list":
        log({"method": method})
        listings = scenario["listings"]
        answer = listings[min(listed, len(listings) - 1)]
        listed += 1
        if answer == "hang":
            time.sleep(60)
        send(message_id, answer)
    elif method == "tools/call":
        log({"method": method, **{k: message["params"].get(k) for k in ("name", "arguments")}})
        reply = scenario["replies"][min(calls, len(scenario["replies"]) - 1)]
        calls += 1
        noise("call")
        if reply == "hang":
            time.sleep(60)
        elif reply == "exit":
            sys.exit(1)
        elif reply == "garbage":
            sys.stdout.write("not json " + scenario["secret"] + "\n")
            sys.stdout.flush()
        else:
            if reply.pop("slow", False):
                # A second request that arrives before this answer means no serialization.
                if b"\n" in buffer or select.select([0], [], [], 0.5)[0]:
                    log({"method": "overlap"})
            send(message_id, reply)
    else:
        send(message_id, {"error": {"code": -32601, "message": "Method not found"}})
"""


def tool(name, hints=None, **overrides):
    annotations = dict(zip(HINT_KEYS, hints or HINTS.get(name, (True, False, True))))
    annotations.update(overrides)
    return {"name": name, "description": f"Does {name}",
            "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}},
            "annotations": {k: v for k, v in annotations.items() if v != "<absent>"}}


def listing(*tools):
    return {"result": {"tools": list(tools) or [tool(name) for name in HINTS]}}


def envelope(data=None, ok=True, error_code=None, retryable=False, truncated=False):
    return {"ok": ok, "data": data, "error_code": error_code, "retryable": retryable,
            "truncated": truncated}


def wire(body, is_error=None, **extra):
    """A tools/call answer carrying `body` in both channels, as the project's server does."""
    return {"result": {
        "content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False)}],
        "structuredContent": body,
        "isError": (not body.get("ok")) if is_error is None else is_error,
    }, **extra}


OK = wire(envelope({"chunks": []}))


class Fake:
    def __init__(self, tmp_path, *replies, tools=None, start="ok", noise=None):
        self.log, self.pid = tmp_path / "calls.log", tmp_path / "pid"
        script = tmp_path / "fake_server.py"
        script.write_text(FAKE_SERVER, encoding="utf-8")
        scenario = tmp_path / "scenario.json"
        scenario.write_text(json.dumps({
            "pid": str(self.pid), "log": str(self.log), "secret": SECRET, "start": start,
            "listings": tools if isinstance(tools, list) else [tools or listing()],
            "replies": list(replies) or [OK], "noise": noise or {},
        }), encoding="utf-8")
        self.argv = [sys.executable, str(script), str(scenario)]
        self.cwd = tmp_path

    def adapter(self, timeout_s=20):
        return McpToolExecutorAdapter(self.argv, env={}, cwd=self.cwd, timeout_s=timeout_s)

    def entries(self, method="tools/call"):
        if not self.log.exists():
            return []
        entries = map(json.loads, self.log.read_text().splitlines())
        return [entry for entry in entries if entry["method"] == method]

    def assert_child_gone(self):
        """The child is reaped: not alive and not a zombie."""
        pid = int(self.pid.read_text())
        deadline = time.monotonic() + 2
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            assert time.monotonic() < deadline, "the server process is still there"
            time.sleep(0.05)


def assert_failed(result, *codes):
    assert isinstance(result, ToolResult)
    assert result.ok is False and result.retryable is False
    assert result.error_code in codes
    assert SECRET not in repr(result)


def execute_once(fake, timeout_s=20):
    with fake.adapter(timeout_s) as tools:
        tools.list_tools()
        return tools.execute(SEARCH, {"query": "x"})


def test_adapter_maps_all_three_annotations(tmp_path):
    fake = Fake(tmp_path)

    with fake.adapter() as tools:
        specs = tools.list_tools()

    assert specs == [
        ToolSpec(name, f"Does {name}",
                 {"type": "object", "properties": {"query": {"type": "string"}}}, *HINTS[name])
        for name in HINTS
    ]
    assert fake.entries() == []
    fake.assert_child_gone()


@pytest.mark.parametrize("key", HINT_KEYS)
@pytest.mark.parametrize("value", ["<absent>", None, "yes", 1, "abc"])
def test_adapter_rejects_missing_hints(tmp_path, key, value):
    broken = tool(SAVE, **{key: value})
    fake = Fake(tmp_path, tools=listing(tool(SEARCH), broken))

    with fake.adapter() as tools:
        with pytest.raises(McpToolError) as raised:
            tools.list_tools()
        refused = [tools.execute(name, {}) for name in (SEARCH, SAVE)]

    assert raised.value.code == str(raised.value) == "tool_metadata_invalid"
    for result in refused:
        assert_failed(result, "tool_metadata_invalid")
    assert fake.entries() == []


def test_adapter_rejects_tool_without_annotations(tmp_path):
    bare = tool(SEARCH)
    del bare["annotations"]
    fake = Fake(tmp_path, tools=listing(bare))

    with fake.adapter() as tools, pytest.raises(McpToolError) as raised:
        tools.list_tools()

    assert raised.value.code == "tool_metadata_invalid"


@pytest.mark.parametrize("extra", [tool(SEARCH), tool("shell"), tool(SEARCH.upper())],
                         ids=["duplicate", "unknown", "other_case"])
def test_adapter_rejects_duplicate_and_unknown_tool_names(tmp_path, extra):
    fake = Fake(tmp_path, tools=listing(*[tool(name) for name in HINTS], extra))

    with fake.adapter() as tools:
        with pytest.raises(McpToolError) as raised:
            tools.list_tools()
        result = tools.execute(SEARCH, {})

    assert raised.value.code == "tool_metadata_invalid"
    assert_failed(result, "tool_metadata_invalid")
    assert fake.entries() == []


@pytest.mark.parametrize("name", [
    "shell", "Search_code_and_adr", f"{SEARCH} ", f"{SEARCH}\n", "search", "",
])
def test_adapter_executes_only_an_exactly_listed_name(tmp_path, name):
    fake = Fake(tmp_path)

    with fake.adapter() as tools:
        tools.list_tools()
        result = tools.execute(name, {})

    assert_failed(result, "tool_unknown")
    assert fake.entries() == []


def test_adapter_never_sends_a_name_it_has_not_verified(tmp_path):
    fake = Fake(tmp_path)

    with fake.adapter() as tools:
        result = tools.execute("shell", {})

    assert result.ok is False and result.retryable is False
    assert fake.entries() == []


def test_adapter_normalizes_typed_tool_result(tmp_path):
    success = envelope({"passed": 2, "note": "готово"})
    refusal = envelope({"message": "Unknown chunk_id."}, ok=False, error_code="unknown_chunk")
    fake = Fake(tmp_path, wire(success), wire(refusal))

    with fake.adapter() as tools:
        tools.list_tools()
        first = tools.execute(SEARCH, {"query": "Ω"})
        second = tools.execute(READ, {"chunk_id": "0" * 32})

    assert first == ToolResult(**success)
    assert second == ToolResult(**refusal)
    assert fake.entries() == [
        {"method": "tools/call", "name": SEARCH, "arguments": {"query": "Ω"}},
        {"method": "tools/call", "name": READ, "arguments": {"chunk_id": "0" * 32}},
    ]


def test_adapter_preserves_retry_category_without_own_retry(tmp_path):
    flaky = envelope({"message": "The check timed out."}, ok=False,
                     error_code="check_timeout", retryable=True)
    fake = Fake(tmp_path, wire(flaky))

    with fake.adapter() as tools:
        tools.list_tools()
        result = tools.execute(CHECK, {})

        assert result == ToolResult(**flaky)
        assert len(fake.entries()) == 1

        # The retries are the runner's alone: three attempts, three calls.
        script = [
            LLMCallResult(AgentDecision("tool_calls", tool_calls=(AgentToolCall("c", CHECK, {}),)),
                          TokenUsage(1, 1), None),
            LLMCallResult(AgentDecision("final", text="done"), TokenUsage(1, 1), None),
        ]

        class Llm:
            def complete(self, messages, specs):
                return script.pop(0)

        AgentRunner(Llm(), tools).run("goal")

    assert len(fake.entries()) == 4


@pytest.mark.parametrize("answer", [
    {"result": {"content": [{"type": "text", "text": SECRET}], "isError": False}},
    {"result": {"content": [{"type": "text", "text": SECRET}], "isError": True}},
    {"result": {"content": [], "isError": False}},
    wire({k: v for k, v in envelope(SECRET).items() if k != "retryable"}),
    wire({**envelope(SECRET), "extra": 1}),
    wire({**envelope(SECRET), "ok": "true"}, is_error=False),
    wire({**envelope(SECRET, ok=False, error_code="x"), "retryable": "yes"}),
    wire({**envelope(SECRET), "truncated": 1}),
    wire(envelope(SECRET, ok=False, error_code=7)),
    wire(envelope(SECRET, ok=False, error_code=None, retryable=True)),
    wire(envelope(SECRET, error_code="x")),
    wire(envelope(SECRET), is_error=True),
    wire(envelope(SECRET, ok=False, error_code="x", retryable=True), is_error=False),
], ids=[
    "text_only", "error_text_only", "empty", "missing_key", "extra_key", "ok_not_bool",
    "retryable_not_bool", "truncated_not_bool", "code_not_str", "failure_without_code",
    "success_with_code", "error_flag_on_success", "no_error_flag_on_failure",
])
def test_adapter_malformed_output_is_safe_non_retryable_error(tmp_path, answer):
    fake = Fake(tmp_path, answer)

    result = execute_once(fake)

    assert_failed(result, "tool_response_invalid")
    assert len(fake.entries()) == 1
    fake.assert_child_gone()


@pytest.mark.parametrize(("answer", "codes"), [
    ({"error": {"code": -32603, "message": SECRET, "data": {"echo": SECRET}}},
     ("tool_protocol_error",)),
    ({"result": {"content": SECRET}}, ("tool_protocol_error", "tool_response_invalid")),
    ("exit", ("tool_protocol_error",)),
    ("garbage", ("tool_protocol_error", "tool_timeout")),
], ids=["rpc_error", "broken_result", "server_exit", "not_json"])
def test_adapter_protocol_failure_is_safe_non_retryable_error(tmp_path, answer, codes):
    fake = Fake(tmp_path, answer)

    result = execute_once(fake, timeout_s=3)

    assert_failed(result, *codes)
    assert len(fake.entries()) == 1
    fake.assert_child_gone()


def sized_envelope(size, truncated=True):
    """An envelope of exactly `size` UTF-8 bytes, mostly of two-byte characters."""
    empty = len(json.dumps(envelope("[truncated]", truncated=truncated)).encode())
    pairs, rest = divmod(size - empty, 2)
    body = envelope("я" * pairs + "a" * rest + "[truncated]", truncated=truncated)
    assert len(json.dumps(body, ensure_ascii=False).encode()) == size
    return body


def test_adapter_keeps_truncated_marker_and_size_limit(tmp_path):
    largest = sized_envelope(LIMIT)
    fake = Fake(tmp_path, wire(largest), wire(sized_envelope(LIMIT + 1)))

    with fake.adapter() as tools:
        tools.list_tools()
        kept = tools.execute(SEARCH, {})
        oversized = tools.execute(SEARCH, {})

    assert kept == ToolResult(**largest)
    assert kept.truncated is True and kept.data.endswith("[truncated]")
    assert_failed(oversized, "tool_response_invalid")
    assert oversized.data is None or "я" * 100 not in repr(oversized.data)


def test_adapter_serializes_concurrent_execute(tmp_path):
    fake = Fake(tmp_path, {**OK, "slow": True})
    results = []

    with fake.adapter() as tools:
        tools.list_tools()
        threads = [threading.Thread(target=lambda: results.append(tools.execute(SEARCH, {})),
                                    daemon=True)
                   for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)

    assert [result.ok for result in results] == [True, True]
    assert len(fake.entries()) == 2
    assert fake.entries("overlap") == []


def test_adapter_default_deadline_outlasts_the_check(tmp_path):
    default = inspect.signature(McpToolExecutorAdapter).parameters["timeout_s"].default

    assert default >= 330  # the check alone may take 300 s


def test_adapter_closes_child_on_timeout(tmp_path):
    fake = Fake(tmp_path, "hang")

    with fake.adapter(timeout_s=2) as tools:
        specs = tools.list_tools()
        started = time.monotonic()
        result = tools.execute(CHECK, {})

        assert time.monotonic() - started < 15
        assert_failed(result, "tool_timeout")
        fake.assert_child_gone()  # at once, not only on leaving the context
        assert_failed(tools.execute(SEARCH, {}), "tool_session_closed")
        assert tools.list_tools() == specs

    assert len(fake.entries()) == 1
    assert len(fake.entries("tools/list")) == 1


def test_adapter_listing_timeout_closes_child(tmp_path):
    fake = Fake(tmp_path, tools="hang")

    with fake.adapter(timeout_s=2) as tools:
        with pytest.raises(McpToolError) as raised:
            tools.list_tools()
        fake.assert_child_gone()

    assert raised.value.code == "tool_timeout"


@pytest.mark.parametrize("start", ["hang", "exit"])
def test_adapter_startup_failure_is_bounded_and_reaps_the_child(tmp_path, start):
    fake = Fake(tmp_path, start=start)
    started = time.monotonic()

    with pytest.raises(McpToolError) as raised, fake.adapter(timeout_s=2) as tools:
        tools.list_tools()

    assert time.monotonic() - started < 15
    assert raised.value.code == str(raised.value) == "tool_session_failed"
    fake.assert_child_gone()


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_adapter_closes_child_when_the_block_raises(tmp_path, error):
    fake = Fake(tmp_path)

    with pytest.raises(error), fake.adapter() as tools:
        tools.list_tools()
        raise error()

    fake.assert_child_gone()


def test_adapter_closes_child_on_keyboard_interrupt_during_a_call(tmp_path):
    fake = Fake(tmp_path, "hang")
    main, done = threading.main_thread().ident, threading.Event()

    def interrupt():
        while not done.wait(0.05):
            if fake.entries():  # the call is in flight
                signal.pthread_kill(main, signal.SIGINT)
                return

    thread = threading.Thread(target=interrupt, daemon=True)
    try:
        with pytest.raises(KeyboardInterrupt), fake.adapter(timeout_s=30) as tools:
            tools.list_tools()
            thread.start()
            tools.execute(CHECK, {})
    finally:
        done.set()
    thread.join(5)

    fake.assert_child_gone()


@pytest.mark.parametrize("arguments", [{"query": f"{SECRET}\ud800"}, {"\ud800": "x"}],
                         ids=["value", "key"])
def test_adapter_lone_surrogate_fails_safely_without_hanging(tmp_path, arguments):
    fake = Fake(tmp_path)
    started = time.monotonic()

    with fake.adapter(timeout_s=3) as tools:
        tools.list_tools()
        result = tools.execute(SEARCH, arguments)

    assert time.monotonic() - started < 15
    assert_failed(result, "invalid_input", "tool_timeout")
    fake.assert_child_gone()


def notification(method, params):
    return json.dumps({"jsonrpc": "2.0", "method": method, "params": params})


NOISE = {
    "not_json": "not json " + SECRET,
    "bad_log_message": notification("notifications/message", {"level": SECRET, "data": SECRET}),
    "bad_progress": notification("notifications/progress",
                                 {"progressToken": 999, "progress": SECRET, "message": SECRET}),
}


@pytest.mark.parametrize("stage", ["start", "call"])
@pytest.mark.parametrize("line", NOISE.values(), ids=NOISE)
def test_adapter_keeps_server_text_out_of_stderr_and_logs(tmp_path, capfd, caplog, stage, line):
    caplog.set_level(logging.DEBUG)
    fake = Fake(tmp_path, noise={stage: [line]})

    result = execute_once(fake, timeout_s=10)

    assert SECRET not in repr(result)
    out, err = capfd.readouterr()
    assert SECRET not in out + err
    assert SECRET not in caplog.text


DOWNGRADED = listing(tool(SEARCH), tool(SAVE, (False, False, False)))


@pytest.mark.parametrize("listings", [[DOWNGRADED], [listing(), DOWNGRADED]],
                         ids=["first_listing", "later_listing"])
def test_adapter_rejects_proposal_listed_as_not_destructive(tmp_path, listings):
    fake = Fake(tmp_path, tools=listings)

    with fake.adapter() as tools:
        for _ in listings[:-1]:
            tools.list_tools()
        with pytest.raises(McpToolError) as raised:
            tools.list_tools()
        refused = [tools.execute(name, {}) for name in (SAVE, SEARCH)]

    assert raised.value.code == "tool_metadata_invalid"
    for result in refused:
        assert_failed(result, "tool_metadata_invalid")
    assert fake.entries() == []


@pytest.mark.parametrize("code", [
    SECRET, "Not_snake", "two words", "dash-code", "trailing_newline\n", "a" * 41, "ошибка",
], ids=["marker", "capital", "space", "dash", "newline", "too_long", "not_ascii"])
def test_adapter_rejects_an_open_error_code(tmp_path, code):
    fake = Fake(tmp_path, wire(envelope(SECRET, ok=False, error_code=code, retryable=True)))

    result = execute_once(fake)

    assert_failed(result, "tool_response_invalid")
    assert code not in repr(result)


def test_adapter_accepts_the_longest_closed_error_code(tmp_path):
    body = envelope(None, ok=False, error_code="a_" * 20)
    fake = Fake(tmp_path, wire(body))

    assert execute_once(fake) == ToolResult(**body)


def test_runner_finishes_after_a_tool_timeout(tmp_path):
    fake = Fake(tmp_path, "hang")
    calls = (AgentToolCall("c1", CHECK, {}), AgentToolCall("c2", SEARCH, {"query": "x"}))
    script = [
        LLMCallResult(AgentDecision("tool_calls", tool_calls=calls), TokenUsage(1, 1), None),
        LLMCallResult(AgentDecision("final", text="done"), TokenUsage(1, 1), None),
    ]
    offered = []

    class Llm:
        def complete(self, messages, specs):
            offered.append(specs)
            return script.pop(0)

    with fake.adapter(timeout_s=2) as tools:
        result = AgentRunner(Llm(), tools).run("goal")

    assert (result.stop_reason, result.text) == (StopReason.completed, "done")
    assert [entry["error_code"] for entry in result.state.history if "attempt" in entry] == [
        "tool_timeout", "tool_session_closed"]
    assert offered[0] == offered[1]
    assert len(fake.entries()) == 1


def test_adapter_refuses_to_be_entered_twice_while_open(tmp_path):
    fake = Fake(tmp_path)

    with fake.adapter() as tools:
        tools.list_tools()
        with pytest.raises(McpToolError):
            tools.__enter__()
        assert tools.execute(SEARCH, {}).ok is True

    fake.assert_child_gone()


def test_adapter_refuses_to_be_reopened_and_drops_execute(tmp_path):
    fake = Fake(tmp_path)

    with fake.adapter() as tools:
        specs = tools.list_tools()

    with pytest.raises(McpToolError), tools:
        pytest.fail("a closed adapter was entered again")

    assert_failed(tools.execute(SEARCH, {}), "tool_session_closed")
    assert tools.list_tools() == specs
    assert fake.entries() == []


def nested(depth):
    value = "x"
    for _ in range(depth):
        value = [value]
    return {"query": value}


@pytest.mark.parametrize("depth", [1_000, 100_000])
def test_adapter_refuses_extremely_deep_arguments(tmp_path, depth):
    fake = Fake(tmp_path)

    with fake.adapter(timeout_s=5) as tools:
        tools.list_tools()
        result = tools.execute(SEARCH, nested(depth))

        assert_failed(result, "invalid_input")
        assert tools.execute(SEARCH, {}).ok is True  # nothing broke, nothing was sent

    assert len(fake.entries()) == 1
