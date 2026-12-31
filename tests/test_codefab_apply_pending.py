"""CF-21, EC-10, EC-12, EC-13: the pending profile is applied at the next agent call boundary.

The call that runs, with whatever it repeats inside, keeps the profile it was reserved with; the
next call, a new attempt too, takes the pending one. Policy, role support and admission are checked
again before it is applied; a profile that lost them is not called, nor is any other one, until the
human decides. Attempts, finished stages and external operations stay as they are.

Seam: two sequential AgentPort calls through the workflow. Every command goes through `main` or
`change_shown` with the real `LocalPorts`; only the two CLI AgentPort adapters are fakes, and the
side effects of `LocalPorts` are those of `FakePorts`. A request made "during a call" or "before a
reservation" is `run_control.submit_control` from inside the fake call or side effect.

Developer call 1 and its new attempt, call 2, are made by one `resume` at gate tests.
"""
import sqlite3

import pytest
from test_codefab_history import project_dir
from test_codefab_model_options import VERSION, factory, pinned, qualify
from test_codefab_resume import SELECT, console
from test_codefab_start import ROLES, Ports, policy
from test_codefab_waiting_profile import all_roles, settings, shown_roles
from test_orchestrator_graph import FakePorts

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure import bootstrap, local_ports, run_control
from infrastructure.llm import codex
from infrastructure.local_ports import LocalPorts
from orchestrator.__main__ import change_shown, main

A, B, C = "claude-good", "claude-next", "claude-third"
START = ["po/spec", "po/tasks", "qa/tests"]  # the calls made before gate tests


class Crash(BaseException):
    """The executor is lost: nothing of the graph handles it."""


class World:
    """The calls the fake adapters got, and what to do during a call or before a side effect."""

    def __init__(self):
        self.ports = FakePorts()
        self.calls = []  # (role/stage, client, model, effort) as each call started
        self.ended = []  # (model, effort) of the same calls as they ended
        self.during = {}  # call number, from 1: a function run inside that call
        self.before = {}  # name of a side effect: a function run once before it
        self.checked = None  # run once inside the next look at the client version

    def agent(self, client):
        world = self

        class Agent:
            def __init__(self, roles=None, *args, **kwargs):
                self.roles = roles or {}

            def run_agent(self, role, stage, context):
                used = self.roles[role]
                world.calls.append((f"{role}/{stage}", client, used.model, used.effort))
                if during := world.during.pop(len(world.calls), None):
                    during()
                used = self.roles[role]  # read again, as a repeat inside the call would
                world.ended.append((used.model, used.effort))
                return world.ports.run_agent(role, stage, context)

        return Agent

    def side_effect(self, name):
        def call(_ports, *args, **kwargs):
            if before := self.before.pop(name, None):
                before()
            return getattr(self.ports, name)(*args, **kwargs)

        return call

    def version(self, client, **kwargs):
        if checked := self.checked:
            self.checked = None
            checked()
        return VERSION

    def stages(self):
        return [call[0] for call in self.calls]

    def developer(self, field="model"):
        index = {"model": 2, "effort": 3}[field]
        return [call[index] for call in self.calls if call[0] == "developer/code"]


@pytest.fixture(autouse=True)
def world(tmp_path, monkeypatch, factory_models):
    """claude-good, claude-next and claude-third are qualified; codex-a at `medium` and `high`."""
    world = World()
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", world.version)
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # no `codex` process
    factory(factory_models, claude=[A, B, C], codex_models=["codex-a"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "medium", "high"]})
    for model in (A, B, C):
        qualify("claude", model)
    qualify("codex", "codex-a")
    qualify("codex", "codex-a", effort="high")
    monkeypatch.setattr(local_ports, "ClaudeAgent", world.agent("claude"))
    monkeypatch.setattr(codex, "CodexAgent", world.agent("codex"))
    for name in vars(FakePorts):
        if not name.startswith("_") and name != "run_agent":
            monkeypatch.setattr(LocalPorts, name, world.side_effect(name), raising=False)
    return world


def at_tests_gate(capsys, monkeypatch, tmp_path, provider="claude"):
    """A run waiting at gate tests with profile A, so that `resume <thread> accept` calls the
    Developer; its first attempt fails the tests, so a second one is made."""
    project = project_dir(tmp_path / "one")
    policy(project, "claude", "codex")
    (project / "docs" / "factory" / "short").mkdir(parents=True)
    with monkeypatch.context() as patch:
        patch.setenv("FACTORY_MODEL", {"claude": A, "codex": "codex-a"}[provider])
        assert main(["start", "--provider", provider, str(project), "short", "sort"]) == 0
    [thread] = bootstrap.saved_states()
    accept(thread)
    accept(thread)
    capsys.readouterr()
    return thread


def accept(thread):
    assert main(["resume", thread, "accept"]) == 0


def fail_first_attempt(world):
    world.ports.queues["verify"] = [(False, {"failed": 1})]


def command_of(model, effort=None, provider="claude"):
    roles = {role: RoleSettings(model, effort) for role in ROLES}
    return {"profile": RunProfile(provider, provider, "e2-v1", None, roles).to_dict()}


def ask(thread, request, command):
    """A request of another console, on top of what it sees now."""
    revision, _ = run_control.control_state(thread)
    result = run_control.submit_control(thread, request, revision, command)
    assert result.outcome == "accepted", result


def asking(thread, model, request="request-1"):
    return lambda: ask(thread, request, command_of(model))


def pending(thread):
    return run_control.control_state(thread)[1]


def attempts(thread):
    return bootstrap.saved_state(thread)["attempts"]["developer"]


def used_models(thread, stage="code"):
    """The models the saved history names for the Developer's stage, one entry per model."""
    return [entry["model"] for entry in bootstrap.saved_state(thread)["usage_detail"][stage]]


def run_once_done(world):
    """No finished stage and no external operation was repeated."""
    messages = [message for message, _ in world.ports.commits]
    assert messages == ["short: spec and tasks", "001: tests"]
    assert [call for call in world.ports.calls if call.startswith("branch ")] == [
        "branch factory/short-001"]


def refused_command(capsys, argv):
    """Run a command that may end by an error or a code; everything it said."""
    try:
        main(argv)
    except AgentError as exc:
        said = str(exc)
    else:
        said = ""
    out = capsys.readouterr()
    return (said + out.out + out.err).lower()


def change_model(thread, model):
    """`/model <model>` of the console on the current card."""
    version = bootstrap.card_version(bootstrap.saved_snapshot(thread))
    revision, _ = run_control.control_state(thread)
    assert change_shown(thread, version, revision, "model", model) == 0


def test_a_model_changed_at_the_merge_gate_repeats_no_commit_push_or_pr(world, tmp_path, capsys,
                                                                        monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    for _ in range(4):  # gates tests, code, review and push: the PR is opened
        accept(thread)
    assert bootstrap.saved_snapshot(thread).interrupts[0].value["gate"] == "merge"

    def done():
        return list(world.ports.commits), [call for call in world.ports.calls
                                           if call.startswith(("commit ", "pr ", "branch "))]

    before, made = done(), len(world.calls)
    assert before[1].count("pr factory/short-001") == 1  # `open_pr` pushes and opens the PR

    change_model(thread, B)
    accept(thread)

    assert [call[:3] for call in world.calls[made:]] == [("qa/acceptance", "claude", B)]
    assert done() == before


def test_a_model_asked_during_a_call_is_used_by_the_next_one(world, tmp_path, capsys,
                                                             monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    world.during[4] = asking(thread, B)

    accept(thread)

    assert world.stages() == [*START, "developer/code", "developer/code"]
    assert world.developer() == [A, B]
    assert world.ended[3] == (A, None), "the running call keeps its profile to the end"
    assert settings(thread) == all_roles(B)
    assert pending(thread) is None
    assert used_models(thread) == [A, B], "the history names what each call used"
    assert attempts(thread) == 2
    run_once_done(world)


def test_an_effort_asked_during_a_call_is_used_by_the_next_one(world, tmp_path, capsys,
                                                               monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path, provider="codex")
    fail_first_attempt(world)
    world.during[4] = lambda: ask(thread, "request-1", command_of("codex-a", "high", "codex"))

    accept(thread)

    assert world.developer("effort") == ["medium", "high"]
    assert settings(thread) == all_roles("codex-a", "high")
    assert pending(thread) is None


def test_the_latest_choice_made_before_the_reservation_wins(world, tmp_path, capsys,
                                                            monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    world.during[4] = asking(thread, B)
    world.before["verify_code"] = asking(thread, C, "request-2")  # call 1 ended, 2 is not reserved

    accept(thread)

    assert world.developer() == [A, C]
    assert settings(thread) == all_roles(C)
    assert pending(thread) is None


def test_a_choice_made_between_two_calls_is_used_by_the_second(world, tmp_path, capsys,
                                                               monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    world.before["verify_code"] = asking(thread, B)

    accept(thread)

    assert world.developer() == [A, B]
    assert pending(thread) is None


def test_a_choice_that_arrives_during_the_recheck_is_not_lost(world, tmp_path, capsys,
                                                              monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    arrived = []

    def another_choice():
        try:
            ask(thread, "request-2", command_of(C))
        except sqlite3.OperationalError:  # the check holds the store: C was not accepted
            return
        arrived.append(C)

    def armed():
        ask(thread, "request-1", command_of(B))
        world.checked = another_choice

    world.before["verify_code"] = armed

    accept(thread)

    assert world.checked is None, "the admission is checked again before call 2"
    used = world.developer()[1]
    assert used in (B, C)
    if arrived and used == B:
        assert pending(thread) == command_of(C)["profile"], "the unapplied choice must stay"
    else:
        assert pending(thread) is None
    assert settings(thread) == all_roles(used)


def test_a_save_that_fails_leaves_the_choice_pending(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    ask(thread, "request-1", command_of(B))
    before = run_control.control_state(thread)

    def fails(*args):
        raise OSError("the checkpoint cannot be written")

    monkeypatch.setattr(bootstrap, "save_profile", fails)
    with pytest.raises(OSError, match="cannot be written"):
        main(["resume", thread, "accept"])

    assert run_control.control_state(thread) == before
    assert world.stages() == START, "no agent is called"
    assert settings(thread) == all_roles(A)


def test_no_choice_is_accepted_while_the_pending_one_is_saved(world, tmp_path, capsys,
                                                              monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    ask(thread, "request-1", command_of(B))
    save, refusals = bootstrap.save_profile, []

    def another_choice_meanwhile(*args):
        try:
            ask(thread, "request-2", command_of(C))  # as `/model` of a running thread does
        except sqlite3.OperationalError as exc:
            refusals.append(str(exc))
        save(*args)

    monkeypatch.setattr(bootstrap, "save_profile", another_choice_meanwhile)
    accept(thread)

    assert refusals == ["database is locked"]
    assert world.developer() == [B]
    assert settings(thread) == all_roles(B)
    assert pending(thread) is None


def test_a_choice_left_at_a_gate_is_used_by_the_first_call_after_it(world, tmp_path, capsys,
                                                                    monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    ask(thread, "request-1", command_of(B))

    accept(thread)

    assert world.developer() == [B]
    assert settings(thread) == all_roles(B)
    assert pending(thread) is None
    run_once_done(world)


def disqualify(_factory_models):
    qualify("claude", B, passed=False)


def disallow(factory_models):
    factory(factory_models, claude=[A, C], codex_models=["codex-a"])


@pytest.mark.parametrize("lose,reason", [(disqualify, "qualif"), (disallow, "allow")])
def test_a_lost_admission_blocks_the_next_call(world, tmp_path, capsys, monkeypatch,
                                               factory_models, lose, reason):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)

    def requested_then_lost():
        ask(thread, "request-1", command_of(B))
        lose(factory_models)

    world.during[4] = requested_then_lost

    with pytest.raises(AgentError):
        main(["resume", thread, "accept"])
    err = capsys.readouterr().err  # not the exception: what the human is told

    assert world.developer() == [A], "neither B nor A is called without the human"
    assert f"thread {thread}: the pending profile is not applied: " in err, err
    assert reason in err.lower(), err
    assert settings(thread) == all_roles(A)
    assert pending(thread) == command_of(B)["profile"]
    assert used_models(thread) == [A]
    assert attempts(thread) == 2

    refused_command(capsys, ["retry", thread])  # the same answer until something changes

    assert world.developer() == [A]
    assert pending(thread) == command_of(B)["profile"]
    assert attempts(thread) == 2
    run_once_done(world)


def test_a_profile_without_the_role_blocks_the_next_call(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    reviewer_only = RunProfile("claude", "api", "e2-v1", None,
                               {"reviewer": RoleSettings(B)}).to_dict()
    world.during[4] = lambda: ask(thread, "request-1", {"profile": reviewer_only})

    refused_command(capsys, ["resume", thread, "accept"])

    assert world.developer() == [A]
    assert settings(thread) == all_roles(A)
    assert pending(thread) == reviewer_only


def blocked_at_attempt_two(world, thread, capsys):
    fail_first_attempt(world)

    def requested_then_lost():
        ask(thread, "request-1", command_of(B))
        qualify("claude", B, passed=False)

    world.during[4] = requested_then_lost
    refused_command(capsys, ["resume", thread, "accept"])
    assert world.developer() == [A]


def test_admitted_again_the_blocked_call_takes_the_pending_one(world, tmp_path, capsys,
                                                               monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    blocked_at_attempt_two(world, thread, capsys)
    qualify("claude", B)  # the human's decision: qualify it

    assert main(["retry", thread]) == 0

    assert world.developer() == [A, B]
    assert pending(thread) is None
    assert settings(thread) == all_roles(B)
    assert used_models(thread) == [A, B]
    assert attempts(thread) == 2
    run_once_done(world)


def test_the_human_chooses_another_model_for_the_blocked_call(world, tmp_path, capsys,
                                                              monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    blocked_at_attempt_two(world, thread, capsys)
    change_model(thread, C)
    capsys.readouterr()

    assert main(["retry", thread]) == 0

    assert world.developer() == [A, C]
    assert pending(thread) is None
    assert attempts(thread) == 2
    run_once_done(world)


def test_a_failed_call_repeated_by_retry_takes_the_pending_one(world, tmp_path, capsys,
                                                               monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)

    def fails_after_the_request():
        ask(thread, "request-1", command_of(B))
        raise RuntimeError("the call failed")

    world.during[4] = fails_after_the_request
    with pytest.raises(RuntimeError):
        main(["resume", thread, "accept"])

    assert main(["retry", thread]) == 0

    assert world.developer() == [A, B]
    assert pending(thread) is None
    assert attempts(thread) == 1
    run_once_done(world)


def lost_after_applying(world, thread):
    """The executor is lost in the first call that takes B, before anything of it is saved."""
    def crash():
        raise Crash

    fail_first_attempt(world)
    world.during[4] = asking(thread, B)
    world.during[5] = crash
    with pytest.raises(Crash):
        main(["resume", thread, "accept"])
    assert world.developer() == [A, B]


def test_an_applied_profile_survives_a_lost_executor(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    lost_after_applying(world, thread)
    revision, left = run_control.control_state(thread)

    with monkeypatch.context() as patch:  # the console builds its own ports
        card = console(capsys, patch, Ports(), *SELECT)[-1]
    shown = shown_roles(card, "Pending model" if left else "Model")
    assert shown == dict.fromkeys(ROLES, B), card

    assert main(["retry", thread]) == 0

    assert world.developer() == [A, B, B]
    assert pending(thread) is None
    assert settings(thread) == all_roles(B)
    if left is None:  # it was cleared when it was applied: never a second time
        assert run_control.control_state(thread)[0] == revision
    run_once_done(world)


def test_an_applied_profile_does_not_return_over_a_later_choice(world, tmp_path, capsys,
                                                                monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    lost_after_applying(world, thread)
    change_model(thread, C)
    revision, _ = run_control.control_state(thread)
    capsys.readouterr()

    assert main(["retry", thread]) == 0
    accept(thread)  # gate code: the Reviewer is called

    assert world.developer() == [A, B, C]
    assert world.calls[-1][:3] == ("reviewer/review", "claude", C)
    assert run_control.control_state(thread) == (revision, None)
    assert settings(thread) == all_roles(C)


def test_an_applied_profile_is_cleared_once(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    revisions = []
    world.during[4] = asking(thread, B)
    world.during[5] = lambda: revisions.append(run_control.control_state(thread))
    accept(thread)

    accept(thread)  # gate code: the Reviewer is called

    [(revision, left)] = revisions
    assert left is None, "cleared before the call that takes it starts"
    assert world.calls[-1][:3] == ("reviewer/review", "claude", B)
    assert run_control.control_state(thread) == (revision, None)


def test_an_applied_profile_stays_when_its_call_pauses_the_run(world, tmp_path, capsys,
                                                               monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)

    def limit():
        raise AgentError("limit", category=ErrorCategory.LIMIT)

    world.during[4] = asking(thread, B)
    world.during[5] = limit

    accept(thread)

    assert settings(thread) == all_roles(B), "the pause must not bring back the old profile"
    assert pending(thread) is None

    assert main(["retry", thread]) == 0

    assert world.developer() == [A, B, B]
