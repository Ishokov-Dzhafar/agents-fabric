"""CF-14, EC-08, EC-13: the Claude CLI adapter runs the effort saved in the call's profile.

The flag is `--effort`, with the levels CF-01 read in the client's help
(docs/plans/codefab/capabilities.md). `CLAUDE_CODE_EFFORT_LEVEL` outranks the flag there, so a call
with a saved effort must not inherit another value. A level runs when the qualification records of
the model without role settings, or of that very level, say so. The seams: `AgentPort.run_agent`
with a fake `claude` subprocess, and the admission check the entry points make before any call.
"""
import os
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from test_claude_shared_tools_launch import PAIRS, arg, expected_tools, reply
from test_cli_model_policy import declared, listed_project

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile, Usage
from infrastructure import bootstrap
from infrastructure.llm import claude, config, qualification
from infrastructure.local_ports import LocalPorts

MODEL = "claude-fake-a"
OTHER = "claude-fake-b"
LEVELS = ("low", "medium", "high", "xhigh", "max")
ROLES = ("po", "qa", "developer", "reviewer")
OVERRIDE = "CLAUDE_CODE_EFFORT_LEVEL"


def profile_of(effort, model=MODEL):
    return RunProfile("claude", "claude", "e2-v1", None,
                      {role: RoleSettings(model, effort) for role in ROLES})


@pytest.fixture(name="project")
def project_fixture(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv(OVERRIDE, raising=False)
    folder = tmp_path / "project"
    folder.mkdir()
    return str(folder)


@pytest.fixture(name="launches")
def launches_fixture(monkeypatch):
    """The fake `claude`: the argv and environment of every launch."""
    made = []

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        made.append(SimpleNamespace(cmd=cmd, cwd=cwd, env=env))
        return SimpleNamespace(returncode=0, stdout=reply('{"summary": "done"}'), stderr="")

    monkeypatch.setattr(claude, "run", fake_run)
    return made


def call(project, profile, role="po", stage="spec"):
    """One `AgentPort.run_agent` on the real ports; a refused profile fails the test."""
    try:
        return LocalPorts(profile=profile).run_agent(role, stage, {"project": project})
    except AgentError as exc:
        pytest.fail(f"the saved profile was refused: {exc}")


@pytest.mark.parametrize("level", LEVELS)
def test_the_saved_effort_and_model_are_passed_to_claude(project, launches, monkeypatch, level):
    monkeypatch.setenv("FACTORY_MODEL", OTHER)

    call(project, profile_of(level))

    [launch] = launches
    assert launch.cmd.count("--effort") == 1 and arg(launch.cmd, "--effort") == level
    assert launch.cmd.count("--model") == 1 and arg(launch.cmd, "--model") == MODEL


def test_each_role_runs_its_own_saved_effort(project, launches):
    roles = {"po": RoleSettings(MODEL, "low"), "qa": RoleSettings(MODEL, "max"),
             "developer": RoleSettings(MODEL, "high"), "reviewer": RoleSettings(MODEL)}
    profile = RunProfile("claude", "claude", "e2-v1", None, roles)

    call(project, profile)
    call(project, profile, "qa", "tests")
    call(project, profile, "reviewer", "review")

    po, qa, reviewer = (launch.cmd for launch in launches)
    assert (arg(po, "--effort"), arg(qa, "--effort")) == ("low", "max")
    assert "--effort" not in reviewer  # nothing saved, nothing assumed


@pytest.mark.parametrize("inherited", ["low", "max", "auto"])
def test_the_client_setting_in_the_environment_does_not_replace_the_saved_effort(
        project, monkeypatch, launches, inherited):
    """Refusing before the launch is as good as removing or overwriting the variable."""
    monkeypatch.setenv(OVERRIDE, inherited)

    try:
        LocalPorts(profile=profile_of("high")).run_agent("po", "spec", {"project": project})
    except AgentError as exc:
        assert exc.category is ErrorCategory.POLICY and OVERRIDE in str(exc), exc
        assert launches == []
    else:
        [launch] = launches
        assert launch.env.get(OVERRIDE) in (None, "high")
        assert arg(launch.cmd, "--effort") == "high"
    assert os.environ[OVERRIDE] == inherited  # only the call's own environment may change


@pytest.mark.parametrize("level", ["ultra", "minimal", "HIGH", "high --model x", ""])
def test_a_level_the_client_does_not_declare_is_refused_before_any_launch(project, launches,
                                                                          level):
    call(project, profile_of("high"))  # the control: a declared level launches
    launches.clear()

    with pytest.raises(AgentError) as refused:
        LocalPorts(profile=profile_of(level)).run_agent("po", "spec", {"project": project})

    assert refused.value.category is ErrorCategory.POLICY
    assert launches == []


@pytest.mark.parametrize("role,stage", PAIRS)
def test_tools_limits_reply_and_usage_stay_with_an_effort(project, tmp_path, launches, role,
                                                          stage):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    agent = claude.ClaudeAgent(profile_of("xhigh").roles)

    try:
        agent.launch(role, "go", "CONTEXT", run_dir, project, project, stage=stage)
    except AgentError as exc:
        pytest.fail(f"the saved profile was refused: {exc}")

    cmd = launches[0].cmd
    assert arg(cmd, "--effort") == "xhigh"
    assert arg(cmd, "--tools") == "" and arg(cmd, "--permission-mode") == "dontAsk"
    assert set(arg(cmd, "--allowedTools").split(",")) == expected_tools(role, stage, project)
    for flag in ("--restricted", "--strict-mcp-config", "--disable-slash-commands",
                 "--no-session-persistence", "--settings", "--mcp-config"):
        assert cmd.count(flag) == 1, flag
    assert arg(cmd, "--output-format") == "json"
    assert launches[0].env["DISABLE_TELEMETRY"] == "1"


def test_the_reply_and_its_usage_are_read_as_before(project, launches):
    result = call(project, profile_of("medium"))

    assert result.output == {"summary": "done"}
    assert (result.tokens, result.usage) == (7, Usage(3, 4))


def admission(tmp_path, effort, qualified_effort):
    """The admission of a thread saved with `effort`, the records made for `qualified_effort`."""
    policy = config.load_policy(listed_project(tmp_path, declared([MODEL])))
    store = tmp_path / "qualification"
    recorded = (profile_of(qualified_effort) if qualified_effort
                else RunProfile("claude", "claude", "e2-v1"))
    for kind in ("self_test", "evals"):
        qualification.record_result(store, recorded, kind, True, datetime.now(UTC),
                                    model=MODEL, version="1.0")
    bootstrap.check_cli_admission(policy, profile_of(effort), {}, store=store, version="1.0")


def test_an_effort_qualified_for_the_model_is_admitted(tmp_path, project):
    try:
        admission(tmp_path, "high", "high")
    except AgentError as exc:
        pytest.fail(f"a qualified effort was refused: {exc}")


@pytest.mark.parametrize("level", LEVELS)
def test_a_record_of_the_model_alone_admits_every_effort(tmp_path, project, level):
    try:
        admission(tmp_path, level, None)
    except AgentError as exc:
        pytest.fail(f"one qualification must cover every effort: {exc}")


def test_a_record_of_one_effort_does_not_admit_another(tmp_path, project):
    with pytest.raises(AgentError, match="not qualified") as refused:
        admission(tmp_path, "high", "low")

    assert refused.value.category is ErrorCategory.POLICY
