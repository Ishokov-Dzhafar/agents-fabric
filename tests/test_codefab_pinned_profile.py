"""CF-13, EC-08, EC-09, EC-14: the model and effort saved in a thread decide its later calls.

The choice of a new thread comes from FACTORY_MODEL once and is saved in `RunProfile.roles`, for
every workflow role; the Codex effort is the `medium` its adapter runs today, Claude's is unknown.
Later commands and the ports use the saved values, whatever FACTORY_MODEL says then. A thread saved
without them takes them from the environment before its next call; its past calls stay unknown.
The seam: `main`, the console, the saved state, and the profile the ports are built with.
"""
import hashlib
import json
from datetime import UTC, datetime

import pytest
from fake_agent import FakeAgent
from langgraph.types import Command
from test_cli_model_policy import declared, listed_project
from test_codefab_resume import SELECT, console
from test_orchestrator_cli import call
from test_orchestrator_graph import FakePorts

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import claude, codex, qualification
from infrastructure.local_ports import LocalPorts
from orchestrator.__main__ import main

ROLES = ("po", "qa", "developer", "reviewer")
CLAUDE = RunProfile("claude", "claude", "e2-v1")
CODEX = RunProfile("codex", "codex", "e2-v1")
A, B = "claude-fake-a", "claude-fake-b"
CODEX_A, CODEX_B = "codex-fake-a", "codex-fake-b"
# provider -> (bare profile, the model chosen first, the other model, the effort saved)
CASES = {"claude": (CLAUDE, A, B, None), "codex": (CODEX, CODEX_A, CODEX_B, "medium")}


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    """Both models of each client are allowed and qualified, as profiles without roles."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kw: "1.0")
    for profile, first, other, _ in CASES.values():
        for model in (first, other):
            for kind in ("self_test", "evals"):
                qualification.record_result(bootstrap.qualification_store(), profile, kind, True,
                                            datetime.now(UTC), model=model, version="1.0")


@pytest.fixture(name="project")
def project_fixture(tmp_path):
    return str(listed_project(
        tmp_path, declared([A, B]) + declared([CODEX_A, CODEX_B], "codex", "codex")))


class Ports(FakePorts):
    """Fake ports that note the settings each call was made with."""

    def __init__(self, profile, made, failures):
        super().__init__()
        self.profile, self.made, self.failures = profile, made, failures

    def run_agent(self, role, stage, context):
        self.made.append((f"{role}/{stage}", self.profile.roles.get(role)))
        if self.failures:
            raise self.failures.pop()
        return super().run_agent(role, stage, context)


@pytest.fixture(name="ports")
def ports_fixture(monkeypatch):
    """Replace the real ports: (the calls made, the failures the next calls raise)."""
    made, failures = [], []
    monkeypatch.setattr(bootstrap, "local_ports",
                        lambda profile=None, *args, **kwargs: Ports(profile, made, failures))
    return made, failures


def change_model(monkeypatch, model):
    if model is None:
        monkeypatch.delenv("FACTORY_MODEL", raising=False)
    else:
        monkeypatch.setenv("FACTORY_MODEL", model)


def start(capsys, monkeypatch, project, provider="claude"):
    change_model(monkeypatch, CASES[provider][1])
    return call(capsys, "start", "--provider", provider, project, "short", "make it",
                ports=None)["thread"]


def saved_roles(thread):
    return RunProfile.from_dict(bootstrap.saved_state(thread)["profile"]).roles


@pytest.mark.parametrize("provider", CASES)
def test_a_new_thread_saves_model_and_effort_for_every_role(capsys, monkeypatch, project, ports,
                                                            provider):
    made, _ = ports
    _, model, _, effort = CASES[provider]

    thread = start(capsys, monkeypatch, project, provider)

    assert saved_roles(thread) == {role: RoleSettings(model, effort) for role in ROLES}
    assert made == [("po/spec", RoleSettings(model, effort))]


@pytest.mark.parametrize("provider, changed", [
    ("claude", B), ("claude", None), ("codex", CODEX_B)])
def test_resume_keeps_the_saved_settings_when_factory_model_changes(
        capsys, monkeypatch, project, ports, provider, changed):
    made, _ = ports
    _, model, _, effort = CASES[provider]
    thread = start(capsys, monkeypatch, project, provider)
    saved = bootstrap.saved_state(thread)["profile"]

    change_model(monkeypatch, changed)
    call(capsys, "resume", thread, "accept", ports=None)

    assert made[-1] == ("po/tasks", RoleSettings(model, effort))
    assert bootstrap.saved_state(thread)["profile"] == saved


def test_retry_keeps_the_saved_model_when_factory_model_changes(capsys, monkeypatch, project,
                                                                ports):
    made, failures = ports
    thread = start(capsys, monkeypatch, project)
    failures.append(RuntimeError("boom"))
    with pytest.raises(RuntimeError):
        main(["resume", thread, "accept"])
    capsys.readouterr()

    change_model(monkeypatch, B)
    call(capsys, "retry", thread, ports=None)

    assert made[1:] == [("po/tasks", RoleSettings(A))] * 2


def test_the_console_resume_keeps_the_saved_model(capsys, monkeypatch, project, ports):
    made, _ = ports
    start(capsys, monkeypatch, project)
    capture = bootstrap.local_ports

    change_model(monkeypatch, B)
    console(capsys, monkeypatch, None, lambda: monkeypatch.setattr(bootstrap, "local_ports",
                                                                   capture),
            *SELECT, "/resume accept")

    assert made[-1] == ("po/tasks", RoleSettings(A))


def test_a_saved_model_no_longer_allowed_is_not_replaced_by_factory_model(
        tmp_path, capsys, monkeypatch, project, ports):
    made, _ = ports
    thread = start(capsys, monkeypatch, project)
    listed_project(tmp_path, declared([B]))
    calls = list(made)

    change_model(monkeypatch, B)
    assert main(["resume", thread, "accept"]) == 2

    assert made == calls
    assert A not in capsys.readouterr().err
    assert saved_roles(thread)["po"] == RoleSettings(A)


@pytest.mark.parametrize("changed", [B, None])
def test_the_real_ports_call_the_agent_on_the_saved_model(monkeypatch, project, changed):
    agent = FakeAgent(output={})
    profile = RunProfile("claude", "claude", "e2-v1", None,
                         {role: RoleSettings(A) for role in ROLES})
    change_model(monkeypatch, changed)

    try:
        LocalPorts(agent=agent, profile=profile).run_agent("po", "spec", {"project": project})
    except AgentError as exc:
        pytest.fail(f"the saved model was not the one checked: {exc}")

    assert [role for role, _, _ in agent.calls] == ["po"]


def legacy_thread(project, profile):
    """A thread at its first gate, saved as older code did: `profile` without roles, or none."""
    state = {"project": project, "feature": "short", "request": "make it"}
    if profile is not None:
        state["profile"] = profile.to_dict()
    with bootstrap.open_graph(FakePorts()) as graph:
        graph.invoke(state, {"configurable": {"thread_id": "legacy01"}}, durability="sync")
    return "legacy01"


def used_models(thread):
    return {stage: [entry["model"] for entry in entries]
            for stage, entries in bootstrap.saved_state(thread)["usage_detail"].items()}


@pytest.mark.parametrize("provider, profile", [
    ("claude", CLAUDE), ("claude", None), ("codex", CODEX)],
    ids=["claude", "before-profiles", "codex"])
def test_a_legacy_thread_pins_future_settings_and_leaves_past_calls_unknown(
        capsys, monkeypatch, project, ports, provider, profile):
    made, _ = ports
    _, model, other, effort = CASES[provider]
    thread = legacy_thread(project, profile)
    past = used_models(thread)
    assert list(past.values()) == [[None]]

    change_model(monkeypatch, model)
    call(capsys, "resume", thread, "accept", ports=None)

    assert made == [("po/tasks", RoleSettings(model, effort))]
    assert saved_roles(thread) == {role: RoleSettings(model, effort) for role in ROLES}
    after = used_models(thread)
    assert {stage: after.pop(stage) for stage in past} == past
    assert list(after.values()) == [[model]]

    change_model(monkeypatch, other)
    call(capsys, "resume", thread, "rework", "again", ports=None)

    assert made[-1] == ("po/tasks", RoleSettings(model, effort))


class Launched(Exception):
    """The fake process was reached; nothing is started."""


@pytest.fixture(name="processes")
def processes_fixture(tmp_path, monkeypatch):
    """Fake processes of both clients and a pinned Codex catalog of both fake models. What each
    launch got: (the command, the slugs of the model catalog written for Codex)."""
    folder, digests = tmp_path / "catalog", {}
    folder.mkdir()
    for slug in (CODEX_A, CODEX_B):
        raw = json.dumps({"slug": slug, "supported_reasoning_levels": []}).encode()
        (folder / f"{slug}.json").write_bytes(raw)
        digests[slug] = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(codex, "CATALOG_DIR", folder)
    monkeypatch.setattr(codex, "CATALOGS", digests)
    launched = []

    def run(cmd, **kwargs):
        slugs = None
        for item in cmd:
            if item.startswith("model_catalog_json="):
                with open(json.loads(item.partition("=")[2])) as file:
                    slugs = [model["slug"] for model in json.load(file)["models"]]
        launched.append((cmd, slugs))
        raise Launched

    monkeypatch.setattr(claude, "run", run)
    monkeypatch.setattr(codex, "run", run)
    return launched


def with_settings(profile, model, effort):
    return RunProfile(profile.provider, profile.client, profile.restrictions, None,
                      {role: RoleSettings(model, effort) for role in ROLES})


@pytest.mark.parametrize("provider", CASES)
def test_the_ports_built_for_a_saved_profile_launch_its_model(monkeypatch, project, processes,
                                                              provider):
    bare, model, other, effort = CASES[provider]
    change_model(monkeypatch, other)

    ports = bootstrap.local_ports(with_settings(bare, model, effort))
    with pytest.raises(Launched):
        ports.run_agent("po", "spec", {"project": project, "feature": "short",
                                       "request": "make it"})

    [(cmd, slugs)] = processes
    assert cmd[0] == provider
    assert cmd[cmd.index("--model") + 1] == model
    assert slugs == ([model] if provider == "codex" else None)


@pytest.mark.parametrize("provider", CASES)
def test_resume_refuses_a_saved_effort_the_client_does_not_run(capsys, monkeypatch, project,
                                                               ports, processes, provider):
    made, _ = ports
    bare, model, _, _ = CASES[provider]
    profile = with_settings(bare, model, "ultra")
    for kind in ("self_test", "evals"):  # qualified, so only the effort can refuse it
        qualification.record_result(bootstrap.qualification_store(), profile, kind, True,
                                    datetime.now(UTC), model=model, version="1.0")
    thread = legacy_thread(project, profile)
    saved = bootstrap.saved_state(thread)
    change_model(monkeypatch, model)

    assert main(["resume", thread, "accept"]) == 2

    assert "effort" in capsys.readouterr().err
    assert made == []
    assert bootstrap.saved_state(thread) == saved


@pytest.mark.parametrize("provider", CASES)
def test_an_adapter_refuses_a_saved_effort_before_any_run_file(tmp_path, project, processes,
                                                               provider):
    bare, model, _, _ = CASES[provider]
    roles = with_settings(bare, model, "ultra").roles
    agent = {"claude": claude.ClaudeAgent, "codex": codex.CodexAgent}[provider](roles)
    run_dir = tmp_path / "run"
    run_dir.mkdir()

    with pytest.raises(AgentError) as refused:
        agent.launch("po", "prompt", "context", run_dir, project, project, stage="spec")

    assert refused.value.category is ErrorCategory.POLICY
    assert "effort" in str(refused.value)
    assert list(run_dir.iterdir()) == []
    assert processes == []


@pytest.mark.parametrize("command", ["resume", "retry"])
@pytest.mark.parametrize("provider", CASES)
def test_a_refused_saved_model_names_the_other_qualified_models(capsys, monkeypatch, project,
                                                                ports, provider, command):
    made, failures = ports
    bare, model, other, _ = CASES[provider]
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # no `codex` process
    thread = start(capsys, monkeypatch, project, provider)
    if command == "retry":
        failures.append(RuntimeError("boom"))
        with pytest.raises(RuntimeError):
            main(["resume", thread, "accept"])
    qualification.record_result(bootstrap.qualification_store(), bare, "evals", False,
                                datetime.now(UTC), model=model, version="1.0")
    capsys.readouterr()
    calls = list(made)

    assert main([command, thread, *(["accept"] if command == "resume" else [])]) == 2

    err = capsys.readouterr().err
    assert made == calls
    assert f"qualified models: {other}" in err
    assert "none of the allowed" not in err
    assert model not in err


def failed_legacy_thread(project, profile):
    """A legacy thread whose next node, po/tasks, failed and is still unfinished."""
    thread = legacy_thread(project, profile)

    class Failing(FakePorts):
        def run_agent(self, role, stage, context):
            raise RuntimeError("boom")

    with bootstrap.open_graph(Failing()) as graph, pytest.raises(RuntimeError):
        graph.invoke(Command(resume={"decision": "accept", "comment": ""}),
                     {"configurable": {"thread_id": thread}}, durability="sync")
    return thread


@pytest.mark.parametrize("provider, profile", [
    ("claude", CLAUDE), ("claude", None), ("codex", CODEX)],
    ids=["claude", "before-profiles", "codex"])
def test_retry_of_a_failed_legacy_thread_runs_the_node_on_the_pinned_settings(
        capsys, monkeypatch, project, ports, provider, profile):
    made, _ = ports
    _, model, other, effort = CASES[provider]
    thread = failed_legacy_thread(project, profile)
    past = used_models(thread)

    change_model(monkeypatch, model)
    call(capsys, "retry", thread, ports=None)

    assert made == [("po/tasks", RoleSettings(model, effort))]
    assert saved_roles(thread) == {role: RoleSettings(model, effort) for role in ROLES}
    after = used_models(thread)
    assert {stage: after.pop(stage) for stage in past} == past
    assert list(after.values()) == [[model]]

    change_model(monkeypatch, other)
    call(capsys, "resume", thread, "rework", "again", ports=None)

    assert made[-1] == ("po/tasks", RoleSettings(model, effort))
