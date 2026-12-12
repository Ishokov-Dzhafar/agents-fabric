"""Acceptance checks of Structured Outputs on the CLI seam: main(argv, ports) on the real SQLite
checkpoints (EC-03: old checkpoints; EC-16: checkpoint confidentiality)."""
import functools
import json
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from scripted_https import ScriptedHTTPS
from test_api_bootstrap import qualify
from test_api_logs_and_metrics import (
    ARG,
    BODY,
    INVALID,
    KEY,
    KEY_VARIABLE,
    PATH,
    PROMPT,
    REFUSAL,
    VERDICT,
    error_body,
    message,
)
from test_api_reviewer import LIST, READ
from test_orchestrator_cli import CLAUDE_PROFILE, call
from test_orchestrator_graph import FakePorts

from application.agent import AgentError, AgentResult, ErrorCategory, Usage
from infrastructure import bootstrap
from infrastructure.llm import config as llm_config
from infrastructure.llm.api_reviewer import ApiReviewerAgent

# EC-03: checkpoints written by the code of before Structured Outputs. The fixture and the
# literals below come from tests/fixtures/make_old_checkpoints.py; see its docstring.
OLD_DB = Path(__file__).parent / "fixtures" / "checkpoints" / "pre_structured_outputs.sqlite"


def old_runs(runs):
    """A copy of the old checkpoints as the store of this test; the fixture stays untouched."""
    runs.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OLD_DB, runs / "orchestrator.sqlite")


def review_gate(summary):
    return {"gate": "review", "task": "001", "branch": "factory/short-001", "paths": None,
            "summary": {"summary": summary, "verdict": "approve", "blocking": [],
                        "non_blocking": []},
            "takes": ["accept", "rework"]}


class CurrentReviewer(FakePorts):
    """Ports whose reviewer answers with today's AgentResult, token counts included."""

    def run_agent(self, role, stage, context):
        result = super().run_agent(role, stage, context)
        if role != "reviewer":
            return result
        return AgentResult(output={**result.output, "summary": "reviewed again today"},
                           tokens=16, usage=Usage(input_tokens=11, output_tokens=5))


def test_status_of_an_old_thread_at_the_review_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    old_runs(tmp_path)

    assert call(capsys, "status", "old-review", ports=FakePorts()) == {
        "thread": "old-review", "status": "running", "reason": None,
        "interrupt": review_gate("old-review summary written at 87d90f2")}


def test_accept_of_an_old_thread_reaches_the_push_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    old_runs(tmp_path)
    ports = FakePorts()

    out = call(capsys, "resume", "old-review", "accept", ports=ports)

    assert out["status"] == "running" and out["interrupt"]["gate"] == "push"
    assert ports.calls == []  # the accept itself calls no agent


def test_rework_of_an_old_thread_reviews_again_with_todays_result(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    old_runs(tmp_path)
    ports = CurrentReviewer()

    out = call(capsys, "resume", "old-review", "rework", "check names", ports=ports)

    assert out["interrupt"]["summary"]["summary"] == "reviewed again today"
    assert out["interrupt"]["gate"] == "review"
    assert ports.contexts["reviewer/review"][0]["comment"] == "check names"
    values = bootstrap.saved_state("old-review")
    # the old entry had unknown counts (None); unknown plus known stays unknown
    assert values["usage_detail"]["review"] == [
        {"provider": "claude", "model": None, "input_tokens": None, "output_tokens": None}]
    assert values["usage"]["review"] == 26


def test_status_of_an_old_paused_thread_follows_the_current_contract(tmp_path, monkeypatch,
                                                                    capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    old_runs(tmp_path)

    assert call(capsys, "status", "old-paused", ports=FakePorts()) == {
        "thread": "old-paused", "status": "waiting_provider", "reason": "provider unavailable",
        "interrupt": None, "alternatives": [], "qualified": False,
        "message": "provider is unavailable, choose another provider or try again later"}


def test_plain_resume_of_an_old_paused_thread_repeats_the_review(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    old_runs(tmp_path)
    ports = FakePorts()

    out = call(capsys, "resume", "old-paused", ports=ports)

    assert out == {"thread": "old-paused", "status": "running", "reason": None,
                   "interrupt": review_gate("done")}
    assert ports.calls.count("reviewer/review") == 1


def test_a_thread_saved_before_e5_continues_from_the_review_gate_on_the_legacy_profile(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    old_runs(tmp_path)
    chosen = []
    monkeypatch.setattr(bootstrap, "LocalPorts",
                        lambda profile=None: chosen.append(profile) or FakePorts())
    assert call(capsys, "status", "pre-e5-review", ports=FakePorts())["interrupt"] == review_gate(
        "pre-e5-review summary written at 865ac7d")

    out = call(capsys, "resume", "pre-e5-review", "accept", ports=None)

    assert out["interrupt"]["gate"] == "push"
    assert chosen == [CLAUDE_PROFILE]


# EC-16: what the real API reviewer pipeline leaves in the SQLite checkpoints. Only ("reviewer",
# "review") runs over the API (bootstrap.local_ports: real admission, transport, driver and
# ApiReviewerAgent); HTTPS is the scripted fake of tests/scripted_https.py.
FILE_SENTINEL = "FILE-SENTINEL-6a1f"  # in app.py: the model reads it through the tool
ENV_SENTINEL = "ENV-SENTINEL-2c8d"  # in .env: the tool refuses it
MARKER = "SUMMARY-OK-MARKER"  # the summary of the valid final: the positive control
FORBIDDEN = (KEY, BODY, ENV_SENTINEL, FILE_SENTINEL, ARG, PATH, REFUSAL, VERDICT)
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
WIRE = {"claude": "anthropic", "codex": "openai"}
KEY_HEADER = {"anthropic": ("x-api-key", KEY), "openai": ("Authorization", f"Bearer {KEY}")}


def tool_calls(wire, *calls):
    if wire == "openai":
        return {"choices": [{"finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": None, "tool_calls": [
                {"id": i, "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
                for i, n, a in calls]}}], "usage": {"prompt_tokens": 3, "completion_tokens": 4}}
    return {"type": "message", "stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": i, "name": n, "input": a} for i, n, a in calls],
        "usage": {"input_tokens": 3, "output_tokens": 4}}


def final_text(wire, text):
    if wire == "openai":
        return {"choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4}}
    return {"type": "message", "stop_reason": "end_turn",
            "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": 3, "output_tokens": 4}}


def success(wire):
    reads = tool_calls(wire, ("c1", READ, {"path": ".env", "offset": 0, "length": 64}),
                       ("c2", READ, {"path": "app.py", "offset": 0, "length": 64}),
                       ("c3", LIST, {"prefix": f"{ARG}/{PATH}", "offset": 0, "limit": 5}))
    valid = {"summary": MARKER, "verdict": "approve", "blocking": [], "non_blocking": []}
    return [(503, {}, error_body()), (200, {}, reads), (200, {}, final_text(wire, INVALID)),
            (200, {}, final_text(wire, json.dumps(valid)))]


SCENARIOS = {
    "success": success,
    "auth": lambda wire: [(401, {}, error_body())],
    "transient_exhausted": lambda wire: [(503, {}, error_body())] * 3,
    "refusal": lambda wire: [(200, {}, message(wire, "refusal"))],
}


class ApiReviewerPorts(FakePorts):
    """FakePorts, except that the Reviewer is the real API pipeline of the run profile."""

    def __init__(self, profile):
        super().__init__()
        self.profile = profile

    def branch_diff(self, project, branch, base=None):
        super().branch_diff(project, branch, base)
        return {"changed_files": ["app.py"], "diff": f"+{PROMPT}\n"}

    def run_agent(self, role, stage, context):
        if (role, stage) != ("reviewer", "review"):
            return super().run_agent(role, stage, context)
        self.calls.append("reviewer/review")
        return bootstrap.local_ports(self.profile, None, NOW).run_agent(role, stage, context)


def api_project(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "AGENTS.md").write_text("P-RULES")
    (project / "app.py").write_text(f"x = '{FILE_SENTINEL}'\n")
    (project / ".env").write_text(f"SECRET={ENV_SENTINEL}\n")
    (project / "pyproject.toml").write_text(
        '[tool.factory.llm]\nproviders = ["claude", "codex"]\n'
        '[tool.factory.llm.models.claude.api]\nreviewer = "model-1"\n'
        '[tool.factory.llm.models.codex.api]\nreviewer = "model-2"\n')
    return str(project)


def run_api_review(tmp_path, monkeypatch, capsys, provider, scenario):
    """Start an API run and accept up to the review: (ports, net, the CLI output or the error)."""
    runs = tmp_path / "runs"
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs))
    for name in ("FACTORY_CALLER", "FACTORY_QUALIFICATION_DIR", "ANTHROPIC_BASE_URL",
                 "OPENAI_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    wire = WIRE[provider]
    monkeypatch.setenv(KEY_VARIABLE[wire], KEY)
    sleeps = []
    monkeypatch.setattr(bootstrap, "ApiReviewerAgent", functools.partial(
        ApiReviewerAgent, sleep=sleeps.append, jitter=lambda: 0.0))
    project = api_project(tmp_path)
    profile = llm_config.resolve_profile(llm_config.load_policy(project), provider=provider,
                                         client="api")
    qualify({"FACTORY_RUNS_DIR": str(runs)}, profile, at=NOW)
    ports = ApiReviewerPorts(profile)
    thread = call(capsys, "start", "--provider", provider, "--client", "api", project, "short",
                  "make it", ports=ports)["thread"]
    net = ScriptedHTTPS(monkeypatch, SCENARIOS[scenario](wire))
    for _ in range(3):  # spec, tasks, tests
        call(capsys, "resume", thread, "accept", ports=ports)
    try:  # the accept of the code runs the Reviewer
        out = call(capsys, "resume", thread, "accept", ports=ports)
    except AgentError as error:
        out = error
    assert net.script == [] and ports.calls.count("reviewer/review") == 1
    return net, out, sleeps


def store_bytes(runs):
    files = sorted(runs.glob("orchestrator.sqlite*"))
    assert files[0].name == "orchestrator.sqlite"
    return b"".join(path.read_bytes() for path in files)


def decoded_store(runs):
    """repr of every checkpoint, its metadata and every pending write, decoded as LangGraph does."""
    serde = JsonPlusSerializer()
    with closing(sqlite3.connect(runs / "orchestrator.sqlite")) as db:
        checkpoints = db.execute("SELECT type, checkpoint, metadata FROM checkpoints").fetchall()
        writes = db.execute("SELECT type, value FROM writes").fetchall()
    assert checkpoints and writes
    values = [repr(serde.loads_typed((kind, blob))) for kind, blob, _ in checkpoints]
    values += [repr(serde.loads_typed((kind, blob))) for kind, blob in writes]
    metadata = [repr(json.loads(meta)) for _, _, meta in checkpoints]
    return "\n".join(values), "\n".join(metadata)


def error_writes(runs):
    """(task path, decoded value) of every __error__ write: what a failed node left behind."""
    serde = JsonPlusSerializer()
    with closing(sqlite3.connect(runs / "orchestrator.sqlite")) as db:
        rows = db.execute(
            "SELECT task_path, type, value FROM writes WHERE channel = '__error__'").fetchall()
    return [(path, serde.loads_typed((kind, blob))) for path, kind, blob in rows]


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
def test_the_checkpoints_of_an_api_review_hold_no_secret_or_provider_text(
        tmp_path, monkeypatch, capsys, provider, scenario):
    net, out, sleeps = run_api_review(tmp_path, monkeypatch, capsys, provider, scenario)

    expected = {"success": "review", "transient_exhausted": "waiting_provider",
                "auth": ErrorCategory.AUTH, "refusal": ErrorCategory.POLICY}[scenario]
    if isinstance(expected, ErrorCategory):
        assert isinstance(out, AgentError) and out.category is expected
    elif expected == "review":
        assert out["interrupt"]["gate"] == "review"
        assert out["interrupt"]["summary"]["summary"] == MARKER
    else:
        assert out["status"] == "waiting_provider"
    assert sleeps == {"success": [1.0], "transient_exhausted": [1.0, 2.0]}.get(scenario, [])
    name, value = KEY_HEADER[WIRE[provider]]
    assert net.requests and all(  # the key was really sent
        r["headers"][name] == value for r in net.requests)
    sent = b"".join(r["body"] for r in net.requests)
    assert PROMPT.encode() in sent and ENV_SENTINEL.encode() not in sent
    assert (FILE_SENTINEL.encode() in sent) is (scenario == "success")  # read through the tool
    raw = store_bytes(tmp_path / "runs")
    values, metadata = decoded_store(tmp_path / "runs")
    for sentinel in FORBIDDEN:
        assert sentinel.encode() not in raw, sentinel
        assert sentinel not in values and sentinel not in metadata, sentinel
    assert PROMPT not in metadata  # the diff may be state (threat model), never metadata
    assert (MARKER.encode() in raw) is (scenario == "success")
    assert (MARKER in values) is (scenario == "success")
    failed = {  # the positive control of the failures: the reviewer's error itself was saved
        "auth": f'AgentError("{WIRE[provider]} failed: auth - authentication failed, check the '
                f'provider\'s sign-in or access (subtype=unknown, api_error_status=401)")',
        "refusal": "AgentError('the model refused the request')"}.get(scenario)
    assert error_writes(tmp_path / "runs") == (
        [("~__pregel_pull, reviewer", failed)] if failed else [])
