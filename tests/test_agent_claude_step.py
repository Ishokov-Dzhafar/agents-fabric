"""AM-13: `ClaudeStepAdapter`, one bounded `claude -p` per `LLMPort.complete`. Offline only.

Assumed interface (`infrastructure/agent/claude_step.py`):

    ClaudeStepAdapter(process_factory=spawn_claude, *, usage_sink, timeout, grace_timeout=5.0,
                      clock=time.monotonic).complete(messages, tools) -> LLMCallResult
    spawn_claude(argv, *, cwd, env) -> process     # the real Popen-based factory

`spawn_claude` passes argv without a shell, discards the child's stderr, and its `read_line` also
bounds an endless line: it returns an oversized chunk (over 256 KiB, at most 8 MiB) with no "\\n".
`interrupt` and `kill` are harmless after the child was reaped.

- `process_factory(argv: list[str], *, cwd, env) -> process`; OSError when it can't start.
  `cwd` is a new empty directory for each call, `env` is os.environ without `CLAUDE*`
  (config dir and OAuth token are kept) plus `DISABLE_TELEMETRY=1`.
- `process.read_line(timeout) -> str` ("" is EOF, TimeoutError when silent),
  `process.interrupt()` (SIGINT), `process.kill()`,
  `process.wait(timeout) -> int` (reaps; TimeoutError while still running).
  The adapter reads to EOF, also after the terminal event: the fake counts as exited only
  after "" was read or after `kill()`.
- `usage_sink.reserve() -> int` once before the launch, then either `record(usage)` (complete
  terminal metadata) or `recover(invocation_id, captured=None) -> TokenUsage | None` (once).
- AM-14: `record` is repeated when Ctrl-C hit it, so that a known usage gets its journal line
  (the sink writes an invocation once). Tool-call `arguments` nest at most MAX_DEPTH levels.
- `timeout` bounds the whole call, `grace_timeout` the wait after SIGINT, both on `clock`.
- Ctrl-C (KeyboardInterrupt) is a cancel: it is turned into a result, not re-raised.

Error codes: cli_error, cli_timeout, cancelled, launch_failed, process_failed,
stream_incomplete (no terminal result), stream_invalid (a line that is not a JSON object, or is
oversized), invalid_action, usage_journal_failed.
"""

import inspect
import json
import logging
import os
import re
import signal
import sys
import time
import tracemalloc

import pytest
from fake_claude_process import (
    MODEL,
    FakeClock,
    FakeFactory,
    FakeJournal,
    FakeProcess,
    aggregate,
    assistant_event,
    calls_text,
    final_text,
    init_event,
    model_counts,
    result_event,
)

from application.agent_runner import AgentRunner
from domain.agent import (
    AgentDecision,
    AgentExecutionError,
    AgentToolCall,
    TokenUsage,
    ToolSpec,
)
from infrastructure.agent.claude_step import ClaudeStepAdapter, spawn_claude
from infrastructure.paths import REPO_ROOT

TIMEOUT, GRACE = 60.0, 5.0
ERROR_CODES = {"cli_error", "cli_timeout", "cancelled", "launch_failed", "process_failed",
               "stream_incomplete", "stream_invalid", "invalid_action", "usage_journal_failed"}
MESSAGES = [{"role": "user", "content": "why is the build red"}]
TOOLS = [ToolSpec("search_code_and_adr", "Search the indexed sources",
                  {"type": "object", "properties": {"query": {"type": "string"}},
                   "required": ["query"]}, True, False, True)]
DEFAULT_USAGE = TokenUsage(10, 4)  # result_event's default modelUsage
SECRET = "sk-test-SECRET-value"
MAX_DEPTH = 32  # nested objects and arrays of `arguments`, the arguments object included


class Run:
    """One adapter over fakes; `process` scripts are consumed one per `complete`."""

    def __init__(self, *processes, factory_error=None, **journal):
        self.clock = FakeClock()
        self.factory = FakeFactory(self.clock, *processes, error=factory_error)
        self.journal = FakeJournal(self.factory.log, **journal)
        self.adapter = ClaudeStepAdapter(self.factory, usage_sink=self.journal, timeout=TIMEOUT,
                                         grace_timeout=GRACE, clock=self.clock)

    def complete(self, messages=MESSAGES, tools=TOOLS):
        return self.adapter.complete(messages, tools)

    @property
    def log(self):
        return self.factory.log

    def names(self):
        return [entry[0] for entry in self.log]


def answered(text=None, **event):
    """A process that answers normally."""
    return FakeProcess(init_event(), assistant_event(),
                       result_event(final_text() if text is None else text, **event))


def run_one(*lines, **process):
    run = Run(FakeProcess(*lines, **process))
    return run, run.complete()


def assert_reaped(*processes):
    assert all(process.reaped for process in processes)


# ---- the launch ----------------------------------------------------------------------------

def test_one_process_per_call_with_closed_native_tools():
    process = answered()
    run = Run(process)
    run.complete()

    assert len(run.factory.spawns) == 1
    assert_reaped(process)
    spawn = run.factory.spawns[0]
    argv = spawn["argv"]
    assert isinstance(argv, list) and all(isinstance(part, str) for part in argv)
    path = {flag: argv[argv.index(flag) + 1] for flag in FakeFactory.FILE_FLAGS}
    at = argv.index("--json-schema")
    assert argv[:at] + argv[at + 2:] == [
        "claude", "-p", argv[2],
        "--restricted",
        "--tools", "",
        "--strict-mcp-config", "--mcp-config", path["--mcp-config"],
        "--disable-slash-commands",
        "--permission-mode", "dontAsk",
        "--settings", path["--settings"],
        "--system-prompt-file", path["--system-prompt-file"],
        "--output-format", "stream-json", "--verbose",
        "--no-session-persistence",
        "--model", "sonnet",
    ]
    files = spawn["files"]
    assert json.loads(files["--mcp-config"]) == {"mcpServers": {}}
    assert files["--settings"] == (REPO_ROOT / "config" / "role-settings.json").read_text()
    planner = files["--system-prompt-file"]
    assert "final" in planner and "tool_calls" in planner and "arguments" in planner


def test_the_action_schema_is_passed_to_the_cli_as_one_flat_object():
    run = Run(answered())
    run.complete()
    argv = run.factory.spawns[0]["argv"]
    assert argv.count("--json-schema") == 1
    schema = json.loads(argv[argv.index("--json-schema") + 1])

    assert schema["type"] == "object" and not {"oneOf", "anyOf", "allOf"} & schema.keys()
    assert schema["required"] == ["kind"] and schema["additionalProperties"] is False
    properties = schema["properties"]
    assert properties.keys() == {"kind", "text", "tool_calls"}
    assert sorted(properties["kind"]["enum"]) == ["final", "tool_calls"]
    assert properties["text"]["type"] == "string"
    assert properties["tool_calls"]["type"] == "array"
    item = properties["tool_calls"]["items"]
    assert item["type"] == "object" and item["additionalProperties"] is False
    assert item["properties"].keys() == {"id", "name", "arguments"}
    assert sorted(item["required"]) == ["arguments", "id", "name"]
    assert [item["properties"][key]["type"] for key in ("id", "name", "arguments")] == [
        "string", "string", "object"]


def test_planner_forbids_tool_call_syntax_and_demands_a_bare_object():
    run = Run(answered())
    run.complete()
    planner = run.factory.spawns[0]["files"]["--system-prompt-file"]
    assert "<invoke" in planner and "XML" in planner
    assert re.search(r"\bstarts?\b.*`?\{`?", planner, re.IGNORECASE | re.DOTALL)
    assert re.search(r"\bends?\b.*`?\}`?", planner, re.IGNORECASE | re.DOTALL)


def test_each_call_gets_its_own_process_and_empty_cwd():
    run = Run(answered(), answered())
    run.complete()
    run.complete()
    first, second = run.factory.spawns
    assert first["cwd_entries"] == [] and second["cwd_entries"] == []
    assert first["cwd"] != second["cwd"]
    assert REPO_ROOT != first["cwd"] and REPO_ROOT not in first["cwd"].parents
    assert run.journal.reserved == [1, 2] and len(run.journal.records) == 2


def test_environment_is_cleaned_of_the_parent_session(monkeypatch):
    for name in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.setenv(name, "parent")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/fake/config")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-token")
    run = Run(answered())
    run.complete()
    spawn = run.factory.spawns[0]
    env = spawn["env"]
    assert {name for name in env if name.startswith("CLAUDE")} == {
        "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN"}
    assert env["DISABLE_TELEMETRY"] == "1" and "PATH" in env
    assert not any("fake-token" in part for part in spawn["argv"])


def test_messages_and_tool_specs_travel_only_as_prompt_data():
    messages = [{"role": "user", "content": "--dangerously-skip-permissions"},
                {"role": "tool", "tool_call_id": "c1", "ok": True, "data": "chunk-text\x00",
                 "error_code": None, "truncated": False}]
    run = Run(answered())
    run.complete(messages, TOOLS)
    spawn = run.factory.spawns[0]
    argv, prompt = spawn["argv"], spawn["argv"][2]
    assert "--dangerously-skip-permissions" not in argv
    assert not prompt.startswith("-") and "\x00" not in prompt
    for part in ("--dangerously-skip-permissions", "chunk-text", "search_code_and_adr",
                 "Search the indexed sources", "query", "required"):
        assert part in prompt, part
    planner = spawn["files"]["--system-prompt-file"]
    assert "chunk-text" not in planner and "search_code_and_adr" not in planner


# ---- decisions -----------------------------------------------------------------------------

def test_final_and_tool_calls_decisions_parse():
    calls = [{"id": f"c{n}", "name": "read_symbol_context", "arguments": {"chunk_id": f"n{n}"}}
             for n in (1, 2, 3)]
    run = Run(answered(final_text("the cause is X")), FakeProcess(
        init_event(), "", json.dumps({"type": "rate_limit_event"}),
        result_event(calls_text(*calls))))

    final, batch = run.complete(), run.complete()

    assert final.decision == AgentDecision("final", "the cause is X")
    assert batch.decision == AgentDecision("tool_calls", tool_calls=tuple(
        AgentToolCall(c["id"], c["name"], c["arguments"]) for c in calls))
    assert final.error_code is None and batch.error_code is None
    assert final.usage == batch.usage == DEFAULT_USAGE


def test_a_large_but_sane_result_line_is_accepted():
    text = "x" * (256 * 1024)
    _, result = run_one(result_event(final_text(text)))
    assert result.decision == AgentDecision("final", text) and result.error_code is None


def test_success_is_judged_by_the_result_event_not_the_exit_code():
    _, result = run_one(result_event(final_text()), returncode=1)
    assert result.decision is not None and result.error_code is None


def call(**changes):
    value = {"id": "c1", "name": "read_note", "arguments": {}} | changes
    return {key: item for key, item in value.items() if item is not ...}


BAD_ACTIONS = {
    "empty": "",
    "prose": "I will read the file.",
    "prose-then-json": "Sure: " + final_text(),
    "prose-then-invoke-syntax": 'I will search.\n<invoke name="search_code_and_adr">\n'
                                '<parameter name="query">build</parameter>\n</invoke>',
    "truncated": '{"kind": "final", "text": "a',
    "array": "[1, 2]",
    "string": '"final"',
    "number": "5",
    "null": "null",
    "deeply-nested": "[" * 100_000,
    "empty-object": "{}",
    "unknown-kind": json.dumps({"kind": "delegate", "text": "x"}),
    "kind-not-string": json.dumps({"kind": 1, "text": "x"}),
    "kind-unhashable": json.dumps({"kind": ["final"], "text": "x"}),
    "final-without-text": json.dumps({"kind": "final"}),
    "final-empty-text": final_text(""),
    "final-text-not-string": json.dumps({"kind": "final", "text": {"a": 1}}),
    "final-extra-field": json.dumps({"kind": "final", "text": "x", "x": 1}),
    "final-with-calls": json.dumps({"kind": "final", "text": "x", "tool_calls": [
        {"id": "c1", "name": "read_note", "arguments": {}}]}),
    "final-with-empty-object-calls": json.dumps({"kind": "final", "text": "x",
                                                 "tool_calls": {}}),
    "calls-with-text-not-string": json.dumps({"kind": "tool_calls", "text": 5, "tool_calls": [
        {"id": "c1", "name": "read_note", "arguments": {}}]}),
    "final-lone-surrogate": '{"kind": "final", "text": "\\ud800"}',
    "calls-missing": json.dumps({"kind": "tool_calls"}),
    "calls-empty": calls_text(),
    "calls-not-list": json.dumps({"kind": "tool_calls", "tool_calls": call()}),
    "calls-extra-field": json.dumps({"kind": "tool_calls", "tool_calls": [call()], "x": 1}),
    "call-not-object": calls_text("read_note"),
    "call-without-id": calls_text(call(id=...)),
    "call-without-name": calls_text(call(name=...)),
    "call-without-arguments": calls_text(call(arguments=...)),
    "call-extra-field": calls_text(call(is_destructive=False)),
    "id-not-string": calls_text(call(id=1)),
    "id-empty": calls_text(call(id="")),
    "name-not-string": calls_text(call(name=7)),
    "name-list": calls_text(call(name=["read_note"])),
    "name-empty": calls_text(call(name="")),
    "arguments-string": calls_text(call(arguments="{}")),
    "arguments-list": calls_text(call(arguments=[])),
    "arguments-null": calls_text(call(arguments=None)),
    "surrogate-name": calls_text(call(name="\ud800")),
    "surrogate-id": calls_text(call(id="\udfff")),
    "surrogate-argument-key": calls_text(call(arguments={"\ud800": 1})),
    "surrogate-nested-value": calls_text(call(arguments={"a": [{"b": "\ud800"}]})),
    "not-a-number": calls_text(call(arguments={"n": float("nan")})),
    "infinity": calls_text(call(arguments={"n": float("inf")})),
    "one-bad-call-in-a-batch": calls_text(call(), call(id="c2", name=2)),
}


@pytest.mark.parametrize("text", BAD_ACTIONS.values(), ids=BAD_ACTIONS.keys())
def test_malformed_action_gives_no_decision_but_keeps_usage(text):
    run = Run(answered(text))
    result = run.complete()
    assert (result.decision, result.error_code) == (None, "invalid_action")
    assert result.usage == DEFAULT_USAGE
    assert run.journal.records == [DEFAULT_USAGE] and not run.journal.recoveries


def test_a_huge_integer_makes_the_whole_line_unreadable():
    _, result = run_one(result_event(
        '{"kind": "tool_calls", "tool_calls": [{"id": "c1", "name": "n", '
        '"arguments": {"n": ' + "9" * 5000 + "}}]}"))
    assert (result.decision, result.error_code) == (None, "stream_invalid")


def nested_calls(depth, opening='{"a": ', closing="}"):
    """A tool_calls reply whose `arguments` nest `depth` levels. Built as text: json.dumps
    itself recurses."""
    inner = opening * (depth - 1) + "1" + closing * (depth - 1)
    return ('{"kind": "tool_calls", "tool_calls": [{"id": "c1", "name": "read_note", '
            '"arguments": {"a": ' + inner + "}}]}")


@pytest.mark.parametrize("opening,closing", [('{"a": ', "}"), ("[", "]")],
                         ids=["objects", "arrays"])
def test_arguments_within_the_depth_cap_are_accepted(opening, closing):
    _, result = run_one(result_event(nested_calls(MAX_DEPTH, opening, closing)))
    assert result.error_code is None
    [tool_call] = result.decision.tool_calls
    assert tool_call.arguments == json.loads(
        nested_calls(MAX_DEPTH, opening, closing))["tool_calls"][0]["arguments"]


@pytest.mark.parametrize("depth", [MAX_DEPTH + 1, 100, 600, 1000, 3000, 5000])
@pytest.mark.parametrize("opening,closing", [('{"a": ', "}"), ("[", "]")],
                         ids=["objects", "arrays"])
def test_arguments_nested_too_deep_are_an_invalid_action(depth, opening, closing):
    run, result = run_one(result_event(nested_calls(depth, opening, closing)))
    assert result.decision is None
    if depth < 1000:
        assert result.error_code == "invalid_action"
        assert result.usage == DEFAULT_USAGE and run.journal.records == [DEFAULT_USAGE]
    else:  # the parser may give up on the whole line first
        assert result.error_code in {"invalid_action", "stream_invalid"}


def test_the_runner_gets_a_closed_error_for_deep_arguments():
    class Tools:
        def list_tools(self):
            return TOOLS

        def execute(self, tool_name, arguments):
            raise AssertionError("no tool may run")

    run = Run(answered(nested_calls(100)))
    with pytest.raises(AgentExecutionError) as error:
        AgentRunner(run.adapter, Tools()).run("goal")
    assert error.value.code == "invalid_action"
    assert error.value.state.total_tokens == 14


@pytest.mark.parametrize("text", [
    "I will search.", '<invoke name="search_code_and_adr"></invoke>', final_text("other"), "",
    None, 5,
], ids=["prose", "invoke", "another-action", "empty", "null", "number"])
def test_the_decision_comes_from_structured_output_and_result_is_ignored(text):
    _, result = run_one(result_event(
        text, structured_output={"kind": "final", "text": "the cause is X"}))
    assert result.decision == AgentDecision("final", "the cause is X")
    assert result.error_code is None


ABSENT = json.loads(result_event("not an object"))
ABSENT["result"] = final_text()
NOT_AN_ACTION_OBJECT = {
    "absent": json.dumps(ABSENT),
    **{name: result_event(final_text(), structured_output=value) for name, value in {
        "null": None, "empty-list": [], "list": [json.loads(final_text())], "number": 5,
        "string": "x", "action-as-string": final_text(), "bool": True}.items()},
}


@pytest.mark.parametrize("line", NOT_AN_ACTION_OBJECT.values(), ids=NOT_AN_ACTION_OBJECT.keys())
def test_without_a_structured_output_object_a_valid_result_text_is_not_used(line):
    run, result = run_one(line)
    assert (result.decision, result.error_code) == (None, "invalid_action")
    assert result.usage == DEFAULT_USAGE and run.journal.records == [DEFAULT_USAGE]


@pytest.mark.parametrize("text", ["", "I will search."], ids=["empty", "prose"])
def test_a_text_next_to_tool_calls_is_ignored(text):
    _, result = run_one(result_event("", structured_output={
        "kind": "tool_calls", "text": text, "tool_calls": [call()]}))
    assert result.decision == AgentDecision(
        "tool_calls", tool_calls=(AgentToolCall("c1", "read_note", {}),))
    assert result.error_code is None


def test_an_empty_tool_calls_list_next_to_a_final_answer_is_ignored():
    _, result = run_one(result_event("", structured_output={
        "kind": "final", "text": "x", "tool_calls": []}))
    assert result.decision == AgentDecision("final", "x") and result.error_code is None


GARBAGE_LINES = {
    "not-json": "Warning: something happened",
    "torn": '{"type": "assist',
    "array": "[1, 2]",
    "number": "5",
    "null": "null",
    "deeply-nested": "[" * 100_000,
    "huge-integer": '{"n": ' + "9" * 5000 + "}",
}


@pytest.mark.parametrize("line", GARBAGE_LINES.values(), ids=GARBAGE_LINES.keys())
def test_a_garbage_stream_line_fails_closed_and_keeps_usage(line):
    run, result = run_one(init_event(), line, result_event(final_text()))
    assert (result.decision, result.error_code) == (None, "stream_invalid")
    assert result.usage == DEFAULT_USAGE
    assert run.journal.records == [DEFAULT_USAGE]


def test_an_oversized_stream_line_fails_closed_and_keeps_usage():
    line = assistant_event("x" * (8 * 1024 * 1024))
    _, result = run_one(line, result_event(final_text()))
    assert (result.decision, result.error_code) == (None, "stream_invalid")
    assert result.usage == DEFAULT_USAGE


def test_terminal_usage_returned_when_action_json_invalid():
    run = Run(answered("not json", model_usage={MODEL: model_counts(2000, 63, 100, 83)},
                       usage=aggregate(2000, 63, 100, 83)))
    result = run.complete()
    assert result.decision is None and result.error_code == "invalid_action"
    assert result.usage == TokenUsage(2183, 63)


@pytest.mark.parametrize("subtype,is_error", [
    ("error_max_budget_usd", True), ("error_during_execution", True), ("success", True),
    ("error_max_turns", False), (None, False), ("success", None)])
def test_terminal_usage_returned_on_cli_error(subtype, is_error):
    zero = aggregate(0, 0)
    run, result = run_one(result_event(
        final_text(), subtype=subtype, is_error=is_error, usage=zero,
        model_usage={MODEL: model_counts(2204, 1372)}))
    assert (result.decision, result.error_code) == (None, "cli_error")
    assert result.usage == TokenUsage(2204, 1372)
    assert run.journal.records == [result.usage] and not run.journal.recoveries


# ---- usage ---------------------------------------------------------------------------------

def test_model_usage_preferred_and_normalized_once():
    models = {MODEL: model_counts(5, 7, 100, 20), "claude-haiku-test": model_counts(1, 2, 3, 4)}
    event = result_event(final_text(), model_usage=models, usage=aggregate(999, 999))
    run, result = run_one(assistant_event(), event, event)
    assert result.usage == TokenUsage(5 + 100 + 20 + 1 + 3 + 4, 9)
    assert run.journal.records == [result.usage]


def test_cache_counted_once_and_aggregate_not_added():
    _, result = run_one(result_event(
        final_text(), model_usage={MODEL: model_counts(2, 30, 1000, 300)},
        usage=aggregate(2, 30, 1000, 300)))
    assert result.usage == TokenUsage(1302, 30)


@pytest.mark.parametrize("field", ["inputTokens", "outputTokens", "cacheReadInputTokens",
                                   "cacheCreationInputTokens"])
@pytest.mark.parametrize("bad", [True, -1, 1.5, 2.0, "3", None, float("nan")])
def test_bool_negative_float_usage_rejected(field, bad):
    models = {MODEL: model_counts(), "other": model_counts() | {field: bad}}
    run, result = run_one(result_event(final_text(), model_usage=models))
    assert result.usage is None
    assert not run.journal.records and len(run.journal.recoveries) == 1


@pytest.mark.parametrize("field", ["inputTokens", "outputTokens", "cacheReadInputTokens",
                                   "cacheCreationInputTokens"])
def test_missing_counter_gives_none_not_zero(field):
    entry = model_counts()
    del entry[field]
    run, result = run_one(result_event(final_text(), model_usage={MODEL: entry}))
    assert result.usage is None
    assert not run.journal.records


@pytest.mark.parametrize("models", [None, {}, [], "x", {MODEL: None}, {MODEL: [1]}],
                         ids=["absent", "empty", "list", "string", "null-entry", "list-entry"])
def test_the_aggregate_never_replaces_missing_model_usage(models):
    run, result = run_one(result_event(final_text(), model_usage=models,
                                       usage=aggregate(10, 4)))
    assert result.usage is None
    assert not run.journal.records and len(run.journal.recoveries) == 1


# ---- the usage journal seam ----------------------------------------------------------------

def test_full_usage_journaled_before_result_returned():
    run, result = run_one(result_event(final_text()), hang=True)
    assert result.usage == DEFAULT_USAGE
    assert run.journal.records == [DEFAULT_USAGE]
    names = run.names()
    assert names.index("reserve") < names.index("spawn") < names.index("record")
    # written as soon as it is captured, not after a hung process has been dealt with
    assert names.index("record") < names.index("kill")


def test_adapter_calls_recover_once_on_incomplete_metadata():
    recovered = TokenUsage(70, 8)
    run = Run(FakeProcess(result_event(final_text(), model_usage=None)), recovered=recovered)
    result = run.complete()
    assert run.journal.recoveries == [(1, None)]
    assert result.usage == recovered and not run.journal.records
    names = run.names()
    assert names.index("wait") < names.index("recover")  # after the process has ended


@pytest.mark.parametrize("process", [
    lambda: FakeProcess(init_event(), assistant_event()),
    lambda: FakeProcess(init_event(), hang=True, on_interrupt=[]),
    lambda: FakeProcess(init_event(), hang=True),
    lambda: FakeProcess(KeyboardInterrupt(), hang=True),
    lambda: FakeProcess(OSError("broken pipe"), hang=True),
], ids=["truncated", "timeout-exit", "timeout-kill", "cancel", "read-error"])
def test_recover_runs_once_after_every_way_a_process_ends(process):
    run = Run(process())
    result = run.complete()
    assert run.journal.recoveries == [(1, None)]
    assert result.usage is None and result.decision is None
    assert result.error_code in ERROR_CODES


def test_adapter_never_calls_recover_on_complete_metadata():
    run = Run(answered(), answered("not json"),
              answered(subtype="error_during_execution", is_error=True),
              FakeProcess(result_event(final_text()), hang=True))
    for _ in range(4):
        run.complete()
    assert run.journal.recoveries == [] and len(run.journal.records) == 4


def test_recover_never_starts_second_cli_process():
    run = Run(FakeProcess(init_event()))  # the factory fails on a second spawn
    result = run.complete()
    assert result.usage is None and len(run.journal.recoveries) == 1
    assert len(run.factory.spawns) == 1


def test_a_failing_recover_leaves_usage_unknown():
    run = Run(FakeProcess(init_event()), recover_error=OSError(SECRET))
    result = run.complete()
    assert result.usage is None and result.error_code == "stream_incomplete"
    assert SECRET not in repr(result)


def test_a_failing_record_is_a_closed_error_and_keeps_the_known_usage():
    run = Run(answered(), record_error=OSError(SECRET))
    result = run.complete()
    assert (result.decision, result.error_code) == (None, "usage_journal_failed")
    assert result.usage == DEFAULT_USAGE and not run.journal.recoveries
    assert SECRET not in repr(result)


class InterruptedJournal(FakeJournal):
    """Ctrl-C arrives during the first `record`, before anything is written."""

    interrupted = False

    def record(self, usage):
        if not self.interrupted:
            self.interrupted = True
            self.log.append(("record interrupted",))
            raise KeyboardInterrupt
        return super().record(usage)


@pytest.mark.parametrize("process", [
    lambda: answered(),
    lambda: FakeProcess(result_event(final_text()), hang=True),
    lambda: FakeProcess(result_event(final_text()), KeyboardInterrupt(), hang=True),
], ids=["exits", "hangs", "second-cancel"])
def test_a_cancel_during_record_keeps_the_usage_and_its_journal_line(process):
    process = process()
    run = Run(process)
    journal = InterruptedJournal(run.log)
    run.adapter = ClaudeStepAdapter(run.factory, usage_sink=journal, timeout=TIMEOUT,
                                    grace_timeout=GRACE, clock=run.clock)
    result = run.complete()

    assert (result.decision, result.error_code) == (None, "cancelled")
    assert result.usage == DEFAULT_USAGE
    assert journal.records == [DEFAULT_USAGE]
    assert len(journal.reserved) == 1 and len(run.factory.spawns) == 1
    assert_reaped(process)


class CancelThenBrokenJournal(FakeJournal):
    """Ctrl-C during the first `record`, and the repeated one fails."""

    attempts = 0

    def record(self, usage):
        self.attempts += 1
        raise KeyboardInterrupt if self.attempts == 1 else OSError(SECRET)


@pytest.mark.parametrize("process", [
    lambda: answered(),
    lambda: FakeProcess(result_event(final_text()), hang=True),
], ids=["exits", "hangs"])
def test_a_cancel_is_not_swallowed_by_a_failing_repeated_record(process):
    process = process()
    run = Run(process)
    journal = CancelThenBrokenJournal(run.log)
    run.adapter = ClaudeStepAdapter(run.factory, usage_sink=journal, timeout=TIMEOUT,
                                    grace_timeout=GRACE, clock=run.clock)
    result = run.complete()

    assert (result.decision, result.error_code) == (None, "cancelled")
    assert result.usage == DEFAULT_USAGE and journal.attempts == 2
    assert process.interrupts == 1
    assert SECRET not in repr(result)
    assert_reaped(process)


# ---- timeout, cancel and broken streams ----------------------------------------------------

def sigint_result():
    return result_event("", subtype="error_during_execution", is_error=True,
                        usage=aggregate(0, 0), model_usage={MODEL: model_counts(2198, 447)})


def test_timeout_sends_sigint_then_kills_after_grace():
    process = FakeProcess(init_event(), hang=True)  # ignores SIGINT
    run = Run(process)
    started = run.clock.now
    result = run.complete()
    moments = {name: entry[0] for name, *entry in run.log if name in ("interrupt", "kill")}
    assert process.interrupts == 1 and process.killed
    assert moments["interrupt"] == pytest.approx(started + TIMEOUT)
    assert moments["kill"] == pytest.approx(started + TIMEOUT + GRACE)
    assert (result.decision, result.usage, result.error_code) == (None, None, "cli_timeout")
    assert_reaped(process)


def test_the_timeout_bounds_a_process_that_keeps_talking():
    process = FakeProcess(*[assistant_event()] * 100, line_time=TIMEOUT / 4)
    run = Run(process)
    result = run.complete()
    assert process.interrupts == 1 and process.killed
    assert result.error_code == "cli_timeout" and result.usage is None
    assert_reaped(process)


def test_terminal_result_after_sigint_is_kept():
    process = FakeProcess(init_event(), assistant_event(), hang=True,
                          on_interrupt=[sigint_result()])
    run = Run(process)
    result = run.complete()
    assert result.usage == TokenUsage(2198, 447)
    assert (result.decision, result.error_code) == (None, "cli_timeout")
    assert run.journal.records == [result.usage] and not run.journal.recoveries
    assert process.interrupts == 1 and not process.killed
    assert_reaped(process)


@pytest.mark.parametrize("on_interrupt", [[sigint_result()], None],
                         ids=["result-in-grace", "ignores-sigint"])
def test_cancelled_process_is_reaped(on_interrupt):
    process = FakeProcess(init_event(), KeyboardInterrupt(), hang=True,
                          on_interrupt=on_interrupt)
    run = Run(process)
    result = run.complete()
    assert process.interrupts == 1
    assert process.killed == (on_interrupt is None)
    assert (result.decision, result.error_code) == (None, "cancelled")
    assert result.usage == (TokenUsage(2198, 447) if on_interrupt else None)
    assert_reaped(process)


def test_a_second_cancel_during_grace_still_kills_and_reaps():
    process = FakeProcess(KeyboardInterrupt(), hang=True, on_interrupt=[KeyboardInterrupt()])
    run = Run(process)
    result = run.complete()
    assert process.killed and result.error_code == "cancelled"
    assert_reaped(process)


def test_a_read_error_kills_and_reaps_the_process():
    process = FakeProcess(init_event(), OSError("broken pipe"), hang=True)
    run = Run(process)
    result = run.complete()
    assert process.killed and result.error_code == "process_failed"
    assert_reaped(process)


def test_a_process_that_closes_stdout_but_stays_alive_is_killed_and_reaped():
    process = FakeProcess(result_event(final_text()), stuck_after_eof=True)
    run = Run(process)
    result = run.complete()
    assert result.usage == DEFAULT_USAGE
    assert process.killed
    assert_reaped(process)


def test_truncated_stream_without_result_gives_usage_none():
    process = FakeProcess(init_event(), assistant_event(output=447))
    run = Run(process)
    result = run.complete()
    assert (result.decision, result.usage, result.error_code) == (None, None, "stream_incomplete")
    assert not run.journal.records
    assert_reaped(process)


def test_a_process_that_cannot_start_is_a_closed_error():
    run = Run(factory_error=FileNotFoundError(SECRET))
    result = run.complete()
    assert (result.decision, result.usage, result.error_code) == (None, None, "launch_failed")
    assert SECRET not in repr(result) and len(run.factory.spawns) == 1


@pytest.mark.parametrize("make", [
    lambda: Run(FakeProcess(result_event(SECRET, subtype=SECRET, is_error=True))),
    lambda: Run(FakeProcess(SECRET, result_event(SECRET))),
    lambda: Run(FakeProcess(result_event(SECRET))),
    lambda: Run(FakeProcess(assistant_event(SECRET))),
    lambda: Run(FakeProcess(OSError(SECRET), hang=True)),
    lambda: Run(factory_error=OSError(SECRET)),
], ids=["cli-error", "garbage", "bad-action", "truncated", "read-error", "launch"])
def test_no_secret_or_prompt_in_errors(make, caplog, logs_dir):
    caplog.set_level(logging.DEBUG)
    result = make().complete([{"role": "user", "content": f"the key is {SECRET}-PROMPT"}])
    assert result.decision is None and result.error_code in ERROR_CODES
    assert SECRET not in repr(result)
    assert SECRET not in caplog.text
    for path in logs_dir.rglob("*"):
        if path.is_file():
            assert SECRET not in path.read_text(errors="replace")


# ---- the real process factory, against harmless Python children ---------------------------

PATIENCE = 20.0  # only reached when something is broken


@pytest.fixture
def spawn(tmp_path):
    """`spawn(code, *args)`: a Python child through `spawn_claude`, always killed and reaped."""
    started = []

    def go(code, *args, env=None):
        process = spawn_claude([sys.executable, "-c", code, *args], cwd=tmp_path,
                               env=dict(os.environ) | (env or {}))
        started.append(process)
        return process

    yield go
    for process in started:
        process.kill()
        process.wait(PATIENCE)


def test_the_real_factory_is_the_default():
    parameters = inspect.signature(ClaudeStepAdapter).parameters
    assert parameters["process_factory"].default is spawn_claude
    for name in ("usage_sink", "timeout"):
        assert parameters[name].default is inspect.Parameter.empty, name
        assert parameters[name].kind is inspect.Parameter.KEYWORD_ONLY, name


def test_spawned_lines_are_read_one_by_one_until_eof(spawn):
    process = spawn("import sys\n"
                    "sys.stdout.buffer.write('first \\u00e9\\nsecond\\n\\nlast'.encode())\n"
                    "sys.exit(3)")
    lines = [process.read_line(PATIENCE) for _ in range(6)]
    assert lines == ["first \u00e9\n", "second\n", "\n", "last", "", ""]
    assert process.wait(PATIENCE) == 3


def test_spawn_passes_argv_without_a_shell_and_uses_cwd_and_env(spawn, tmp_path):
    process = spawn("import os, sys\n"
                    "print(sys.argv[1]); print(os.getcwd()); print(os.environ['AM13_MARK'])",
                    "$HOME; echo injected", env={"AM13_MARK": "passed"})
    assert process.read_line(PATIENCE) == "$HOME; echo injected\n"
    assert os.path.samefile(process.read_line(PATIENCE).rstrip("\n"), tmp_path)
    assert process.read_line(PATIENCE) == "passed\n"


def test_read_timeout_holds_for_a_partial_line_and_interrupt_sends_sigint(spawn):
    process = spawn(
        "import signal, sys, time\n"
        "def stop(number, frame):\n"
        "    print(f'-got {number}', flush=True)\n"
        "    sys.exit(0)\n"
        "signal.signal(signal.SIGINT, stop)\n"
        "sys.stdout.write('ready\\npartial'); sys.stdout.flush()\n"
        "time.sleep(60)")
    assert process.read_line(PATIENCE) == "ready\n"
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        process.read_line(0.3)
    assert 0.25 <= time.monotonic() - started < 5
    process.interrupt()
    # the partial line survived the timeout
    assert process.read_line(PATIENCE) == f"partial-got {int(signal.SIGINT)}\n"
    assert process.read_line(PATIENCE) == ""
    assert process.wait(PATIENCE) == 0


def test_kill_and_wait_reap_a_child_that_ignores_sigint(spawn):
    process = spawn("import os, signal, time\n"
                    "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
                    "print(os.getpid(), flush=True)\n"
                    "time.sleep(60)")
    pid = int(process.read_line(PATIENCE))
    process.interrupt()
    with pytest.raises(TimeoutError):
        process.wait(0.3)
    process.kill()
    assert process.wait(PATIENCE) == -signal.SIGKILL
    with pytest.raises(ChildProcessError):
        os.waitpid(pid, os.WNOHANG)
    assert process.read_line(PATIENCE) == ""
    process.kill()  # harmless once reaped
    process.interrupt()


def test_a_child_flooding_stderr_neither_deadlocks_nor_leaks(spawn, capfd, logs_dir):
    process = spawn("import sys\n"
                    "for _ in range(128):\n"
                    "    sys.stderr.write(sys.argv[1] * 4096)\n"
                    "sys.stderr.flush()\n"
                    "print('ok')", SECRET)
    assert process.read_line(PATIENCE) == "ok\n"
    assert process.read_line(PATIENCE) == ""
    assert process.wait(PATIENCE) == 0
    captured = capfd.readouterr()
    assert SECRET not in captured.out + captured.err
    for path in logs_dir.rglob("*"):
        if path.is_file():
            assert SECRET not in path.read_text(errors="replace")


def test_an_endless_line_is_read_in_bounded_memory(spawn):
    tracemalloc.start()
    try:
        process = spawn("import os\n"
                        "while True:\n"
                        "    os.write(1, b'x' * 65536)")
        first = process.read_line(PATIENCE)
        time.sleep(0.5)  # an unbounded background reader would keep growing here
        second = process.read_line(PATIENCE)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    for chunk in (first, second):
        assert 256 * 1024 < len(chunk) <= 8 * 1024 * 1024 and "\n" not in chunk
    assert peak < 64 * 1024 * 1024


def test_a_program_that_cannot_start_raises_oserror(tmp_path):
    with pytest.raises(OSError):
        spawn_claude([str(tmp_path / "no-such-program")], cwd=tmp_path, env=dict(os.environ))


def test_the_adapter_works_over_a_real_process():
    event = result_event(final_text("from a child"))

    def child(argv, *, cwd, env):  # only the program is replaced
        return spawn_claude([sys.executable, "-c", "import sys; print(sys.argv[1])", event],
                            cwd=cwd, env=env)

    journal = FakeJournal([])
    adapter = ClaudeStepAdapter(child, usage_sink=journal, timeout=PATIENCE)
    result = adapter.complete(MESSAGES, TOOLS)
    assert result.decision == AgentDecision("final", "from a child")
    assert (result.usage, result.error_code) == (DEFAULT_USAGE, None)
    assert journal.records == [DEFAULT_USAGE]
