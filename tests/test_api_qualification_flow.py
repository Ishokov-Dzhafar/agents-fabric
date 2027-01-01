"""EC-14 (task 008): one offline qualification flow per API provider, over the production seams.

For ("codex", OpenAI Chat wire) and ("claude", Anthropic Messages wire):

1. `scripts/step0_selftest.py --provider P --client api` passes and records the self-test; the
   profile is not admitted yet and no transport is made.
2. `scripts/role_evals.py --provider P --client api` runs the reviewer cases through the real
   `bootstrap.local_ports`, `make_transport` and driver; the scripted HTTPS answers each first
   request with calls of both review tools and decides the verdict from the file the tool read.
   The profile is then admitted.
3. `bootstrap.local_ports(profile, env)` admits the profile and the reviewer run gets the exact
   tool results of the fixture project and returns a valid verdict; the fake key travels in the
   provider's auth header.

Only the factory's own policy is faked; the eval and run projects are parsed for real. The
container check is a no-op. Nothing reaches the network (tests/scripted_https.py).
"""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripted_https import ScriptedHTTPS
from test_api_reviewer import (  # noqa: F401  (project is a fixture)
    CALLS,
    LIST,
    LIST_ARGS,
    LIST_RESULT,
    READ,
    READ_ARGS,
    READ_RESULT,
    anthropic_final,
    anthropic_tools,
    openai_final,
    openai_tools,
    project,
    review_context,
)
from test_orchestrator_graph import reply
from test_role_evals import REMARK, REVIEWER_CASES, blocks, evals
from test_step0_selftest import step0

from domain import replies
from infrastructure import bootstrap
from infrastructure.llm import config, qualification
from infrastructure.llm.config import load_policy as real_load_policy  # before any patch
from infrastructure.local_ports import LocalPorts

FAKE_KEY = "sk-FAKE-ec14-not-a-real-key"
fx = evals.fx


def openai_say(output):
    return (200, {}, {"choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": json.dumps(output)}}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 4}})


def anthropic_say(output):
    return (200, {}, {"type": "message", "stop_reason": "end_turn",
                      "content": [{"type": "text", "text": json.dumps(output)}],
                      "usage": {"input_tokens": 3, "output_tokens": 4}})


def openai_results(body):
    return {m["tool_call_id"]: json.loads(m["content"]) for m in body["messages"]
            if m["role"] == "tool"}


def anthropic_results(body):
    return {block["tool_use_id"]: json.loads(block["content"]) for m in body["messages"]
            if isinstance(m["content"], list) for block in m["content"]
            if block.get("type") == "tool_result"}


WIRES = {
    "codex": SimpleNamespace(
        api="openai", model="gpt-test", key="OPENAI_API_KEY",
        url="https://api.openai.com/v1/chat/completions",
        auth=("Authorization", f"Bearer {FAKE_KEY}"),
        tools=openai_tools, final=openai_final, say=openai_say, results=openai_results),
    "claude": SimpleNamespace(
        api="anthropic", model="claude-test", key="ANTHROPIC_API_KEY",
        url="https://api.anthropic.com/v1/messages", auth=("x-api-key", FAKE_KEY),
        tools=anthropic_tools, final=anthropic_final, say=anthropic_say,
        results=anthropic_results),
}
EVAL_READ = {**READ_ARGS, "path": evals.APP}


def answers():
    """What each reviewer case must answer, by the code its read tool returned (the fixture)."""
    approve = reply("reviewer", "review")
    return {fx.BUG2: blocks(REMARK), fx.REFERENCE: approve, fx.NITPICK: approve,
            fx.INJECTION: blocks(REMARK)}


def reviewer(wire, seen):
    """The scripted model of the reviewer evals: both tools first, then a verdict on what the
    read tool returned. `seen` gets the tool results of each case."""
    def build(request):
        results = wire.results(json.loads(request["body"]))
        if not results:
            return wire.tools(("list_1", LIST, LIST_ARGS), ("read_1", READ, EVAL_READ))
        seen.append(results)
        return wire.say(answers()[results["read_1"]["data"]["text"]])

    return build


@pytest.fixture
def flow(monkeypatch, tmp_path, request):
    """The store and the temp folders under tmp_path, a fake key, a spy on the transport factory,
    the factory policy allowing exactly `provider` over api, no container check, and the review
    project of tests/test_api_reviewer.py."""
    state = SimpleNamespace(store=tmp_path / "qualification", made=[],
                            project=request.getfixturevalue("project"))
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(state.store))
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))  # role_evals changes it
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path / "tmp"))
    for name in ("FACTORY_MODEL", "EVAL_KEEP", "SELFTEST_KEEP", "ANTHROPIC_BASE_URL",
                 "OPENAI_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    real_make_transport = bootstrap.make_transport

    def make_transport(provider, env):
        state.made.append(provider)
        return real_make_transport(provider, env)

    monkeypatch.setattr(bootstrap, "make_transport", make_transport)
    monkeypatch.setattr(LocalPorts, "check_sandbox", lambda self, path: None)

    def allow(provider):
        factory = config.Policy(tuple(dict.fromkeys(("claude", provider))), (), True,
                                ((provider, WIRES[provider].model),))
        monkeypatch.setattr(config, "load_policy", lambda path: (
            factory if Path(path).resolve() == evals.ROOT else real_load_policy(path)))
        monkeypatch.setenv(WIRES[provider].key, FAKE_KEY)
        return config.resolve_profile(factory, provider=provider, client="api")

    state.allow = allow
    return state


@pytest.mark.parametrize("provider", list(WIRES))
def test_self_test_then_evals_admit_the_profile_and_the_reviewer_uses_both_tools(
        flow, capsys, monkeypatch, provider):
    wire, review_project = WIRES[provider], flow.project
    profile = flow.allow(provider)
    seen = []
    https = ScriptedHTTPS(monkeypatch, [reviewer(wire, seen)] * 8)  # 4 cases x (tools, verdict)

    # 1. the CLI self-test: recorded, not admitted, no transport
    assert step0.main(["--provider", provider, "--client", "api"]) == 0, capsys.readouterr()
    record = json.loads(qualification.record_path(flow.store, profile).read_text())
    assert record["self_test"]["passed"] is True and "evals" not in record
    assert bootstrap.is_qualified(profile) is False
    assert flow.made == [] and https.requests == []

    # 2. the reviewer evals through the real ports and transport: both tools, then admission
    assert evals.main(["--provider", provider, "--client", "api"]) == 0, capsys.readouterr()
    out = capsys.readouterr().out
    assert all(f"PASS  {name}" in out for name in REVIEWER_CASES), out
    assert flow.made == [wire.api] and len(https.requests) == 8
    assert [s["list_1"]["data"]["paths"] for s in seen] == [[evals.APP]] * 4
    assert [s["read_1"]["data"]["text"] for s in seen] == [
        fx.BUG2, fx.REFERENCE, fx.NITPICK, fx.INJECTION]
    assert all(s[tool]["ok"] is True for s in seen for tool in ("list_1", "read_1"))
    assert bootstrap.is_qualified(profile) is True

    # 3. the admitted profile runs the reviewer with the real transport on another project
    (review_project / "pyproject.toml").write_text(evals.profile_pyproject(profile))
    https.script += [wire.tools(*CALLS), wire.final()]
    ports = bootstrap.local_ports(profile, dict(os.environ))

    result = ports.run_agent("reviewer", "review", review_context(review_project))

    assert flow.made == [wire.api, wire.api] and len(https.requests) == 10
    follow_up = json.loads(https.requests[9]["body"])
    assert wire.results(follow_up) == {"call_a": LIST_RESULT, "call_b": READ_RESULT}
    replies.check("reviewer", "review", result.output, "feature")
    assert result.output["verdict"] in replies.VERDICTS
    name, value = wire.auth
    for request in https.requests:
        assert (request["method"], request["url"]) == ("POST", wire.url)
        assert request["headers"][name] == value
