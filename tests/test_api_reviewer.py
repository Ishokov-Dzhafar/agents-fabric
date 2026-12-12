"""ApiReviewerAgent (task 008, EC-12, EC-13, EC-14): the AgentPort over the shared API loop.

Seam (new module `infrastructure.llm.api_reviewer`):

- `ApiReviewerAgent(adapter, *, clock=time.monotonic, sleep=time.sleep, jitter=<random in
  [0, 0.25]>)`; `.adapter` is the LLMAdapter it was given. `run_agent(role, stage, context) ->
  AgentResult` (the existing AgentPort).
- Only ("reviewer", "review"): any other pair raises the POLICY AgentError of
  `api_roles.toolset` before the project, the context files or the adapter are touched.
- Messages (the order of tests/test_llm_session.py, what the Claude path gets from
  `session.prepare`): `[{"role": "system", "content": prepared.context_text},
  {"role": "user", "content": prepared.prompt}]`. The project is `context["project"]`; the
  prepared run directory is temporary and removed.
- Tools: `api_roles.toolset("reviewer", "review", project, review_allowlist(context))`; its
  `tool_schemas` go to the adapter, its `dispatch` to `operation.run_operation`, together with
  `REVIEW_REPLY_SCHEMA`.
- Result: `AgentResult(output=ReviewReply.to_output(), tokens=<sum of the known counts, 0 if none>,
  usage=<summed Usage, unknown stays None>)`.
"""
import json
import os
import tempfile
from pathlib import Path

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import VALID_REPLY

from application.agent import AgentError, AgentResult, ErrorCategory, Usage
from domain import replies
from infrastructure.llm import review_tools, session
from infrastructure.llm.adapter import LLMResponse, ToolCall
from infrastructure.llm.anthropic_messages import AnthropicMessagesAdapter
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.context import DIFF_LIMIT
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA

LIST, READ = "list_project_files", "read_project_file"
FINAL = json.dumps(VALID_REPLY)
PROMPT = ("Do the review stage. Reply with one JSON object only, as reply_format in the stage "
          "context says.")
LIST_ARGS = {"prefix": "app", "offset": 0, "limit": 100}
READ_ARGS = {"path": "app/core.py", "offset": 0, "length": 8192}
LIST_RESULT = {"ok": True, "data": {"paths": ["app/core.py", "app/util.py"], "next_offset": None,
                                    "truncated": False}, "error": None, "truncated": False}
READ_RESULT = {"ok": True, "data": {"text": "def f():\n    return 1\n", "next_offset": None,
                                    "truncated": False}, "error": None, "truncated": False}
FORBIDDEN = {"ok": False, "data": None, "error": {"code": "forbidden_path"}, "truncated": False}


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/global.md").write_text("G-RULES")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "rules/global.md"))
    proj = tmp_path / "proj"
    for rel, text in {"AGENTS.md": "P-RULES", "app/core.py": "def f():\n    return 1\n",
                      "app/util.py": "U = 2\n", "app/other.py": "not changed\n",
                      "specs/feature.md": "# Spec\n", "tasks/001.md": "# Task\n",
                      ".env": "SECRET=1\n"}.items():
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text(text)
    return proj


def review_context(project, diff="+added line\n"):
    return {"project": str(project), "spec_path": "specs/feature.md",
            "task": {"path": "tasks/001.md", "title": "Task one"}, "report": {"passed": 3},
            "mutation_score": 0.9, "changed_files": ["app/core.py", "app/util.py"],
            "diff": diff}


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file()}


def final(usage=Usage()):
    return LLMResponse("final", FINAL, usage=usage)


def calls(*items, usage=Usage()):
    return LLMResponse("tool_calls", tool_calls=[ToolCall(*item) for item in items], usage=usage)


def both_tools(usage=Usage()):
    return calls(("call_a", LIST, LIST_ARGS), ("call_b", READ, READ_ARGS), usage=usage)


class Counting:
    """Counts the real review_tools handlers that run (they are looked up at call time)."""

    def __init__(self, monkeypatch):
        self.names = []
        for name, handler in dict(review_tools.REGISTRY).items():
            monkeypatch.setitem(review_tools.REGISTRY, name, self.wrap(name, handler))

    def wrap(self, name, handler):
        def counted(*args, **kwargs):
            self.names.append(name)
            return handler(*args, **kwargs)

        return counted


# ---- the port and the pairs ------------------------------------------------------------------

def test_it_is_an_agent_port_and_returns_an_agent_result(project):
    agent = ApiReviewerAgent(FakeLLMAdapter([final(Usage(10, 5))]))

    result = agent.run_agent("reviewer", "review", review_context(project))

    assert callable(agent.run_agent)
    assert isinstance(result, AgentResult)
    assert result.output == VALID_REPLY and result.tokens == 15 and result.usage == Usage(10, 5)


@pytest.mark.parametrize("role, stage", [
    ("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"), ("qa", "acceptance"),
    ("developer", "code"), ("reviewer", "spec"), ("reviewer", "code"), ("Reviewer", "review"),
    ("reviewer", "Review"), ("po", "review"), ("", "")])
def test_any_other_role_or_stage_is_refused_before_the_project_or_the_adapter(
        tmp_path, monkeypatch, role, stage):
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "missing-global.md"))
    adapter = FakeLLMAdapter([final()])

    with pytest.raises(AgentError) as refused:
        ApiReviewerAgent(adapter).run_agent(role, stage, {"project": str(tmp_path / "missing")})

    assert refused.value.category is ErrorCategory.POLICY
    assert adapter.requests == []
    assert str(tmp_path) not in str(refused.value)


def test_the_run_changes_nothing_in_the_project_and_leaves_no_run_directory(
        project, tmp_path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    before = tree(project)

    ApiReviewerAgent(FakeLLMAdapter([both_tools(), final()])).run_agent(
        "reviewer", "review", review_context(project))

    assert tree(project) == before and os.listdir(scratch) == []


# ---- messages: order and data are what the Claude path gets (spec, task 008) ------------------

def test_the_messages_are_what_session_prepare_gives_the_claude_path(project, tmp_path):
    context = review_context(project)
    adapter = FakeLLMAdapter([final()])
    run_dir = tmp_path / "ref"
    run_dir.mkdir()
    prepared = session.prepare("reviewer", "review", context, project, run_dir)

    ApiReviewerAgent(adapter).run_agent("reviewer", "review", context)

    [request] = adapter.requests
    assert request["messages"] == [{"role": "system", "content": prepared.context_text},
                                   {"role": "user", "content": PROMPT}]
    assert request["response_schema"] == REVIEW_REPLY_SCHEMA
    assert [tool["name"] for tool in request["tools"]] == [LIST, READ]
    assert 0 < request["timeout"] <= 30.0


def test_the_system_message_orders_global_project_role_stage_then_diff(project):
    adapter = FakeLLMAdapter([final()])

    ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))

    text = adapter.requests[0]["messages"][0]["content"]
    headings = ["# Global AGENTS.md\n\nG-RULES", "# Project AGENTS.md\n\nP-RULES", "# Role\n\n",
                "# Stage: review", '"spec_path": "specs/feature.md"', '"path": "tasks/001.md"',
                '"app/core.py"', '"app/util.py"', "# Stage input: diff", "+added line"]
    positions = [text.index(heading) for heading in headings]
    assert positions == sorted(positions) and len(set(positions)) == len(positions)
    assert text.count("+added line") == 1
    assert '"diff"' not in text  # the diff is its own block, not part of the stage json


def test_a_long_diff_is_bounded_with_the_note_and_the_changed_files_stay(project):
    adapter = FakeLLMAdapter([final()])
    diff = "☃" * (DIFF_LIMIT + 500)

    ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project, diff))

    text = adapter.requests[0]["messages"][0]["content"]
    assert text.count("☃") == DIFF_LIMIT
    assert f"The diff is cut: only {DIFF_LIMIT} of {DIFF_LIMIT + 500} characters are shown." in text
    assert '"changed_files"' in text and '"app/core.py"' in text


# ---- the full pipeline over the FakeLLMAdapter (EC-14) ----------------------------------------

def test_a_transcript_that_calls_both_tools_returns_results_by_call_id_and_a_valid_verdict(project):
    adapter = FakeLLMAdapter([both_tools(Usage(100, 20)), final(Usage(150, 30))])

    result = ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))

    assert result.output == VALID_REPLY
    replies.check("reviewer", "review", result.output, "feature")  # what the graph validates
    assert (result.tokens, result.usage) == (300, Usage(250, 50))
    first, second = adapter.requests
    assert len(first["messages"]) == 2
    assert second["messages"][2:] == [
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "call_a", "name": LIST, "arguments": LIST_ARGS},
            {"id": "call_b", "name": READ, "arguments": READ_ARGS}]},
        {"role": "tool", "tool_call_id": "call_a", "content": json.dumps(LIST_RESULT)},
        {"role": "tool", "tool_call_id": "call_b", "content": json.dumps(READ_RESULT)}]


def test_the_tools_read_only_the_allowlist_under_the_project_root(project):
    adapter = FakeLLMAdapter([calls(
        ("c1", READ, {**READ_ARGS, "path": "app/other.py"}),      # in the project, not changed
        ("c2", READ, {**READ_ARGS, "path": ".env"}),
        ("c3", READ, {**READ_ARGS, "path": "../rules/global.md"}),
        ("c4", READ, {**READ_ARGS, "path": "specs/feature.md"}),  # the spec and the task are
        ("c5", READ, {**READ_ARGS, "path": "tasks/001.md"})), final()])  # in the allowlist

    ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))

    results = [json.loads(m["content"]) for m in adapter.requests[1]["messages"] if
               m["role"] == "tool"]
    assert results[:3] == [FORBIDDEN, FORBIDDEN, FORBIDDEN]
    assert [r["data"]["text"] for r in results[3:]] == ["# Spec\n", "# Task\n"]


def test_unknown_usage_is_not_invented(project):
    result = ApiReviewerAgent(FakeLLMAdapter([final()])).run_agent(
        "reviewer", "review", review_context(project))
    partial = ApiReviewerAgent(FakeLLMAdapter([final(Usage(100, None))])).run_agent(
        "reviewer", "review", review_context(project))

    assert (result.tokens, result.usage) == (0, Usage(None, None))
    assert (partial.tokens, partial.usage) == (100, Usage(100, None))


def test_a_provider_error_passes_through_unchanged(project):
    error = AgentError("openai failed", "unknown", 401, ErrorCategory.AUTH)

    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(FakeLLMAdapter([error])).run_agent(
            "reviewer", "review", review_context(project))

    assert raised.value is error


def test_an_invalid_reply_after_the_one_repair_is_a_format_error(project):
    bad = LLMResponse("final", '{"summary": "x"}')

    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(FakeLLMAdapter([bad, bad])).run_agent(
            "reviewer", "review", review_context(project))

    assert raised.value.category is ErrorCategory.FORMAT


# ---- EC-13: a transport retry repeats the messages and never re-dispatches --------------------

def test_a_retry_after_a_transient_error_repeats_the_request_and_does_not_redispatch(
        project, monkeypatch):
    counting = Counting(monkeypatch)
    unavailable = AgentError("down", None, 503, ErrorCategory.UNAVAILABLE)
    adapter = FakeLLMAdapter([calls(("call_a", LIST, LIST_ARGS)), unavailable, final()])
    slept = []
    agent = ApiReviewerAgent(adapter, sleep=slept.append, jitter=lambda: 0.0)

    result = agent.run_agent("reviewer", "review", review_context(project))

    assert result.output == VALID_REPLY
    assert counting.names == [LIST]
    assert slept == [1.0]
    assert len(adapter.requests) == 3
    assert adapter.requests[2]["messages"] == adapter.requests[1]["messages"]
    assert [m["role"] for m in adapter.requests[2]["messages"]] == [
        "system", "user", "assistant", "tool"]


# ---- EC-12 end to end: budgets reject before any handler --------------------------------------

def one_call(n):
    return calls((f"c{n}", LIST, LIST_ARGS))


def test_the_seventh_tool_batch_is_rejected_before_any_handler(project, monkeypatch):
    counting = Counting(monkeypatch)
    adapter = FakeLLMAdapter([one_call(n) for n in range(1, 8)] + [final()])

    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))

    assert raised.value.subtype == "tool_rounds"
    assert counting.names == [LIST] * 6
    assert len(adapter.requests) == 7


def test_a_batch_over_the_remaining_calls_is_rejected_whole_before_any_handler(
        project, monkeypatch):
    counting = Counting(monkeypatch)
    batch = lambda start, size: calls(*((f"c{n}", LIST, LIST_ARGS)  # noqa: E731
                                        for n in range(start, start + size)))
    adapter = FakeLLMAdapter([batch(1, 5), batch(6, 5), batch(11, 3), final()])

    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))

    assert raised.value.subtype == "tool_calls"
    assert counting.names == [LIST] * 10  # the 3 calls of the third batch never ran


def test_invalid_requests_spend_their_slots(project, monkeypatch):
    Counting(monkeypatch)
    adapter = FakeLLMAdapter([
        calls(*((f"c{n}", "no_such_tool", {}) for n in range(12))), one_call(99), final()])

    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))

    assert raised.value.subtype == "tool_calls"
    results = [json.loads(m["content"]) for m in adapter.requests[1]["messages"]
               if m["role"] == "tool"]
    assert len(results) == 12
    assert {r["error"]["code"] for r in results} == {"unknown_tool"}


def test_the_same_id_with_other_arguments_is_terminal_and_the_same_call_uses_the_cache(
        project, monkeypatch):
    counting = Counting(monkeypatch)
    other = {**LIST_ARGS, "limit": 1}
    adapter = FakeLLMAdapter([calls(("same", LIST, LIST_ARGS)),
                              calls(("same", LIST, LIST_ARGS)), final()])
    ApiReviewerAgent(adapter).run_agent("reviewer", "review", review_context(project))
    assert counting.names == [LIST]  # the repeated id answered from the cache

    clash = FakeLLMAdapter([calls(("same", LIST, LIST_ARGS)), calls(("same", LIST, other))])
    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(clash).run_agent("reviewer", "review", review_context(project))

    assert raised.value.category is ErrorCategory.FORMAT
    assert counting.names == [LIST, LIST]  # one more run for the first batch of `clash` only


# ---- the real drivers over an injected fake transport -----------------------------------------

class Wire:
    """A fake transport: answers the next scripted (status, headers, body) and records requests."""

    def __init__(self, script):
        self.script, self.requests = list(script), []

    def __call__(self, *, url, headers, body, timeout):
        self.requests.append({"url": url, "headers": headers, "body": json.loads(body),
                              "raw": body, "timeout": timeout})
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        status, headers, answer = item
        return status, headers, json.dumps(answer).encode()


def openai_tools(*calls_, usage=(100, 20)):
    return (200, {}, {"choices": [{"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None, "tool_calls": [
            {"id": i, "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
            for i, n, a in calls_]}}], "usage": {"prompt_tokens": usage[0],
                                                 "completion_tokens": usage[1]}})


def openai_final(usage=(150, 30)):
    return (200, {}, {"choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": FINAL}}],
        "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]}})


def anthropic_tools(*calls_, usage=(100, 20)):
    return (200, {}, {"type": "message", "stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": i, "name": n, "input": a} for i, n, a in calls_],
        "usage": {"input_tokens": usage[0], "output_tokens": usage[1]}})


def anthropic_final():
    return (200, {}, {"type": "message", "stop_reason": "end_turn",
                      "content": [{"type": "text", "text": FINAL}],
                      "usage": {"input_tokens": 150, "cache_read_input_tokens": 50,
                                "output_tokens": 30}})


CALLS = (("call_a", LIST, LIST_ARGS), ("call_b", READ, READ_ARGS))


def context_text(project, tmp_path, context):
    run_dir = tmp_path / "ref"
    run_dir.mkdir(exist_ok=True)
    return session.prepare("reviewer", "review", context, project, run_dir).context_text


def test_the_openai_driver_runs_the_whole_pipeline(project, tmp_path):
    wire = Wire([openai_tools(*CALLS), openai_final()])
    context = review_context(project)

    result = ApiReviewerAgent(OpenAIChatAdapter("gpt-test", wire)).run_agent(
        "reviewer", "review", context)

    assert result.output == VALID_REPLY
    assert (result.tokens, result.usage) == (300, Usage(250, 50))
    first, second = (r["body"] for r in wire.requests)
    assert first["messages"] == [{"role": "system", "content": context_text(
        project, tmp_path, context)}, {"role": "user", "content": PROMPT}]
    assert [t["function"]["name"] for t in first["tools"]] == [LIST, READ]
    assert second["messages"][3:] == [
        {"role": "tool", "tool_call_id": "call_a", "content": json.dumps(LIST_RESULT)},
        {"role": "tool", "tool_call_id": "call_b", "content": json.dumps(READ_RESULT)}]


def test_the_anthropic_driver_runs_the_whole_pipeline(project, tmp_path):
    wire = Wire([anthropic_tools(*CALLS), anthropic_final()])
    context = review_context(project)

    result = ApiReviewerAgent(AnthropicMessagesAdapter("claude-test", wire)).run_agent(
        "reviewer", "review", context)

    assert result.output == VALID_REPLY
    assert (result.tokens, result.usage) == (350, Usage(300, 50))
    first, second = (r["body"] for r in wire.requests)
    assert first["system"] == context_text(project, tmp_path, context)
    assert first["messages"] == [{"role": "user", "content": PROMPT}]
    assert [t["name"] for t in first["tools"]] == [LIST, READ]
    assert second["messages"][-1] == {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "call_a", "content": json.dumps(LIST_RESULT)},
        {"type": "tool_result", "tool_use_id": "call_b", "content": json.dumps(READ_RESULT)}]}


@pytest.mark.parametrize("make, tools, last", [
    (lambda wire: OpenAIChatAdapter("gpt-test", wire), openai_tools, openai_final),
    (lambda wire: AnthropicMessagesAdapter("claude-test", wire), anthropic_tools,
     anthropic_final)])
def test_a_transport_retry_resends_the_same_bytes_and_does_not_redispatch(
        project, monkeypatch, make, tools, last):
    counting = Counting(monkeypatch)
    wire = Wire([tools(("call_a", LIST, LIST_ARGS)), OSError("reset"), (503, {}, {}), last()])
    slept = []
    agent = ApiReviewerAgent(make(wire), sleep=slept.append, jitter=lambda: 0.0)

    result = agent.run_agent("reviewer", "review", review_context(project))

    assert result.output == VALID_REPLY
    assert counting.names == [LIST]
    assert slept == [1.0, 2.0]
    assert len(wire.requests) == 4
    assert wire.requests[1]["raw"] == wire.requests[2]["raw"] == wire.requests[3]["raw"]


def test_the_seventh_batch_over_the_real_driver_sends_no_seventh_dispatch(project, monkeypatch):
    counting = Counting(monkeypatch)
    wire = Wire([openai_tools((f"c{n}", LIST, LIST_ARGS)) for n in range(1, 8)])

    with pytest.raises(AgentError) as raised:
        ApiReviewerAgent(OpenAIChatAdapter("gpt-test", wire)).run_agent(
            "reviewer", "review", review_context(project))

    assert raised.value.subtype == "tool_rounds"
    assert counting.names == [LIST] * 6 and len(wire.requests) == 7


def test_a_path_the_project_only_links_to_outside_is_not_readable(project, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("TOP-SECRET-OUTSIDE\n")
    (project / "app/link.py").symlink_to(outside)
    context = {**review_context(project), "changed_files": ["app/link.py"]}
    adapter = FakeLLMAdapter([calls(("c1", READ, {**READ_ARGS, "path": "app/link.py"})),
                              final()])

    ApiReviewerAgent(adapter).run_agent("reviewer", "review", context)

    content = adapter.requests[1]["messages"][-1]["content"]
    assert "TOP-SECRET-OUTSIDE" not in content and json.loads(content)["ok"] is False


def test_the_module_does_not_import_the_claude_driver_and_runs_no_process():
    source = (Path(__file__).resolve().parent.parent
              / "infrastructure/llm/api_reviewer.py").read_text()

    assert "llm.claude" not in source and "import claude" not in source
    for banned in ("shell=True", "subprocess", "os.environ"):
        assert banned not in source
