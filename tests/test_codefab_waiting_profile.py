"""CF-17, EC-09, EC-12, EC-16: `/model <model>` and `/effort <level>` change the settings of the
next calls of the selected thread without passing its gate.

The thread waits at a gate, failed, or is paused. The chosen value is saved for all four roles with
the time of the change; provider and client stay. The change acts only on the state of the shown
card, as the owner of the thread, and only if the new profile is admitted; then the card of the
current state is printed. Nothing is continued. `/effort <model>` still lists the levels of a model.
The console is entered through `codefab_main`; its ports, catalog and records are fakes.
"""
from datetime import UTC, datetime, timedelta

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from test_codefab_history import command, project_dir, saved_checkpoints
from test_codefab_model_options import VERSION, factory, pinned, qualify
from test_codefab_resume import SELECT, console
from test_codefab_start import ROLES, Ports, policy
from test_codefab_thread_card import field, saved_finished
from test_orchestrator_graph import FakePorts, asks

from application.agent import AgentError, ErrorCategory, RoleSettings
from application.run_history import list_threads
from infrastructure import bootstrap, run_control
from orchestrator.__main__ import main

CREATED = datetime.now(UTC).replace(microsecond=0)  # near the dates of the fake records
CHANGED = CREATED + timedelta(minutes=5)


class Clock:
    now = CREATED

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(bootstrap, "now", clock)
    return clock


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch, factory_models):
    """claude-good and claude-next are qualified, claude-new is not. codex-a is qualified at the
    applied `medium` and at `high`, not at its declared `low`; codex-b only alone."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kwargs: VERSION)
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # no `codex` process
    factory(factory_models, claude=["claude-good", "claude-next", "claude-new"],
            codex_models=["codex-a", "codex-b"])
    pinned(tmp_path, monkeypatch,
           **{"codex-a": ["low", "medium", "high"], "codex-b": ["medium"]})
    qualify("claude", "claude-good")
    qualify("claude", "claude-next")
    qualify("codex", "codex-a")
    qualify("codex", "codex-a", effort="high")
    qualify("codex", "codex-b")


def start(capsys, monkeypatch, tmp_path, provider="claude", ports=None):
    """A saved run waiting at gate spec, its profile pinned by FACTORY_MODEL."""
    project = project_dir(tmp_path / "one")
    policy(project, "claude", "codex")
    with monkeypatch.context() as patch:
        patch.setenv("FACTORY_MODEL", {"claude": "claude-good", "codex": "codex-a"}[provider])
        out = command(capsys, "start", "--provider", provider, str(project), "short", "sort",
                      ports=ports or FakePorts())
    return out["thread"]


def fail_next_stage(capsys, thread, error):
    """Accept the spec; the tasks stage then raises `error`."""
    ports = FakePorts(agents={("po", "tasks"): [error]})
    if isinstance(error, AgentError):  # a pause, not a crash
        command(capsys, "resume", thread, "accept", ports=ports)
    else:
        with pytest.raises(type(error)):
            main(["resume", thread, "accept"], ports=ports)
    capsys.readouterr()


def saved(thread):
    return bootstrap.saved_states()[thread]


def settings(thread):
    """{role: (model, effort)} of the saved profile."""
    roles = saved(thread).values["profile"]["roles"]
    return {role: (value["model"], value["effort"]) for role, value in roles.items()}


def all_roles(model, effort=None):
    return dict.fromkeys(ROLES, (model, effort))


def position(thread):
    """Everything a change of the profile must leave as it was."""
    snapshot = saved(thread)
    values = {key: value for key, value in snapshot.values.items()
              if key not in ("profile", "updated_at")}
    return (values, snapshot.next, [waiting.value for waiting in snapshot.interrupts],
            [bool(task.error) for task in snapshot.tasks])


def built_for(monkeypatch, ports):
    """A console step: from here on the fake ports note the profile they are built for."""
    def build(profile=None, *args, **kwargs):
        ports.profile = profile
        return ports

    return lambda: monkeypatch.setattr(bootstrap, "local_ports", build)


def new_card(capsys, monkeypatch):
    """The card as a console opened now shows it."""
    return console(capsys, monkeypatch, FakePorts(), *SELECT)[-1]


def shown_roles(card, label):
    return dict(item.split("=") for item in field(card, label).split(", "))


def test_model_changed_at_a_gate_is_on_the_card_of_a_new_console(tmp_path, capsys, monkeypatch,
                                                                  clock):
    thread = start(capsys, monkeypatch, tmp_path)
    before, ports, clock.now = position(thread), Ports(), CHANGED

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/model claude-next")

    assert settings(thread) == all_roles("claude-next"), shown
    assert saved(thread).values["profile"]["provider"] == "claude"
    for card in (shown, new_card(capsys, monkeypatch)):
        assert shown_roles(card, "Model") == dict.fromkeys(ROLES, "claude-next"), card
        assert field(card, "Updated") == CHANGED.astimezone().strftime("%Y-%m-%d %H:%M")
        assert "spec" in field(card, "Stage")
    assert position(thread) == before
    assert ports.calls == [], "a change must not continue the run"


def test_effort_changed_at_a_gate_is_on_the_card_of_a_new_console(tmp_path, capsys, monkeypatch,
                                                                   clock):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")
    before, ports, clock.now = position(thread), Ports(), CHANGED

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/effort high")

    assert settings(thread) == all_roles("codex-a", "high"), shown
    card = new_card(capsys, monkeypatch)
    assert shown_roles(card, "Effort") == dict.fromkeys(ROLES, "high"), card
    assert saved(thread).values["updated_at"] == CHANGED.isoformat(timespec="microseconds")
    assert position(thread) == before
    assert ports.calls == []


def test_a_change_moves_the_thread_to_the_top_of_the_history(tmp_path, capsys, monkeypatch,
                                                             clock):
    thread = start(capsys, monkeypatch, tmp_path)
    clock.now = CREATED + timedelta(minutes=1)
    later = saved_finished("9later00", tmp_path, updated_at=clock.now.isoformat())
    assert [run.thread for run in list_threads(bootstrap.saved_states())] == [later, thread]
    clock.now = CHANGED

    console(capsys, monkeypatch, Ports(), "/threads", "/status 2", "/model claude-next")

    assert [run.thread for run in list_threads(bootstrap.saved_states())] == [thread, later]


def test_every_checkpoint_with_the_new_profile_carries_its_time(tmp_path, capsys, monkeypatch,
                                                                clock):
    thread = start(capsys, monkeypatch, tmp_path)
    clock.now = CHANGED

    console(capsys, monkeypatch, Ports(), *SELECT, "/model claude-next")

    assert settings(thread) == all_roles("claude-next")
    for _, checkpoint in saved_checkpoints():
        values = checkpoint["channel_values"]
        roles = values.get("profile", {}).get("roles", {})
        if any(role["model"] == "claude-next" for role in roles.values()):
            assert values["updated_at"] == CHANGED.isoformat(timespec="microseconds")


@pytest.mark.parametrize("entry", ["console", "command line"])
def test_the_next_call_after_a_separate_resume_uses_the_new_settings(tmp_path, capsys,
                                                                     monkeypatch, entry):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")
    ports = Ports()
    console(capsys, monkeypatch, ports, *SELECT, "/effort high")
    assert ports.made == []
    monkeypatch.setenv("FACTORY_MODEL", "codex-b")  # the saved choice wins

    if entry == "console":
        console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports),
                "/resume accept")
    else:
        def build(profile=None, *args, **kwargs):
            ports.profile = profile
            return ports

        monkeypatch.setattr(bootstrap, "local_ports", build)
        assert main(["resume", thread, "accept"]) == 0

    assert ports.made == [("po/tasks", RoleSettings("codex-a", "high"))]


def test_model_can_replace_one_that_lost_its_admission(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    qualify("claude", "claude-good", passed=False)

    *_, shown = console(capsys, monkeypatch, Ports(), *SELECT, "/model claude-next")

    assert settings(thread) == all_roles("claude-next"), shown


def test_a_failed_thread_keeps_its_retry_and_takes_the_new_model(tmp_path, capsys, monkeypatch,
                                                                 clock):
    thread = start(capsys, monkeypatch, tmp_path)
    clock.now = CREATED + timedelta(minutes=1)  # the failure has its own time
    fail_next_stage(capsys, thread, RuntimeError("boom"))
    before, ports, clock.now = position(thread), Ports(), CHANGED

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/model claude-next")

    assert settings(thread) == all_roles("claude-next"), shown
    assert saved(thread).values["updated_at"] == CHANGED.isoformat(timespec="microseconds")
    assert position(thread) == before
    assert ports.calls == []
    assert "/retry" in shown.splitlines()

    console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports), "/retry")

    assert ports.made == [("po/tasks", RoleSettings("claude-next", None))]
    assert saved(thread).interrupts[0].value["gate"] == "tasks"


def test_a_paused_thread_keeps_its_resume_point_and_takes_the_new_model(tmp_path, capsys,
                                                                        monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    fail_next_stage(capsys, thread, AgentError("limit", category=ErrorCategory.LIMIT))
    before, ports = position(thread), Ports()
    assert before[0]["resume_at"] == "po_tasks"

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/model claude-next")

    assert settings(thread) == all_roles("claude-next"), shown
    assert position(thread) == before
    assert ports.calls == []

    console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports), "/retry")

    assert ports.made == [("po/tasks", RoleSettings("claude-next", None))]


def test_the_answer_the_user_already_gave_survives_the_change(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path,
                   ports=FakePorts(agents={("po", "spec"): [asks("Which store?")]}))
    with pytest.raises(RuntimeError, match="boom"):
        main(["resume", thread, "answer", "SQLite"],
             ports=FakePorts(agents={("po", "spec"): [RuntimeError("boom")]}))
    capsys.readouterr()
    before, ports = position(thread), Ports()

    console(capsys, monkeypatch, ports, *SELECT, "/model claude-next")

    assert settings(thread) == all_roles("claude-next")
    assert position(thread) == before

    console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports), "/retry")

    [context] = ports.contexts["po/spec"]
    assert "SQLite" in str(context)


def refused_change(capsys, monkeypatch, thread, line, reason):
    """Type the change and expect a refusal that names one of `reason` and saves nothing."""
    before, checkpoints, ports = dict(saved(thread).values), saved_checkpoints(), Ports()

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, line)

    assert any(word in shown.lower() for word in reason.split("|")), shown
    # the command takes the argument as a choice: it is not an unknown command or a listing
    assert "is unavailable" not in shown and "No effort level for" not in shown, shown
    assert saved(thread).values == before
    assert saved_checkpoints() == checkpoints
    assert ports.calls == []


@pytest.mark.parametrize("model,reason", [("claude-new", "qualif"), ("claude-other", "allow")])
def test_a_refused_model_keeps_the_old_profile(tmp_path, capsys, monkeypatch, model, reason):
    thread = start(capsys, monkeypatch, tmp_path)

    refused_change(capsys, monkeypatch, thread, f"/model {model}", reason)


def test_the_project_policy_read_at_the_change_can_refuse_it(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    policy(tmp_path / "one" / "app", "codex")  # claude was allowed when the run started

    refused_change(capsys, monkeypatch, thread, "/model claude-next", "policy")


@pytest.mark.parametrize("level,reason", [("low", "qualif"), ("xhigh", "effort")])
def test_a_refused_effort_keeps_the_old_profile(tmp_path, capsys, monkeypatch, level, reason):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")
    qualify("codex", "codex-a", passed=False)  # only the record of `high` still admits

    refused_change(capsys, monkeypatch, thread, f"/effort {level}", reason)


def test_a_claude_run_takes_an_effort_and_uses_it(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    before, ports = position(thread), Ports()

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/effort max")

    assert settings(thread) == all_roles("claude-good", "max"), shown
    assert position(thread) == before

    console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports), "/resume accept")

    assert ports.made == [("po/tasks", RoleSettings("claude-good", "max"))]


def test_a_new_model_is_checked_with_the_saved_effort(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")
    console(capsys, monkeypatch, Ports(), *SELECT, "/effort high")
    assert settings(thread) == all_roles("codex-a", "high")

    refused_change(capsys, monkeypatch, thread, "/model codex-b", "effort|qualif")  # no `high`


def test_a_finished_thread_takes_no_change(tmp_path, capsys, monkeypatch):
    project = project_dir(tmp_path / "one")
    policy(project, "claude")
    profile = {"provider": "claude", "client": "claude", "endpoint": None,
               "restrictions": "e2-v1",
               "roles": {role: {"model": "claude-good", "effort": None} for role in ROLES}}
    thread = saved_finished("0done000", project, profile=profile)

    refused_change(capsys, monkeypatch, thread, "/model claude-next", "finished")


def test_a_thread_another_executor_owns_is_not_changed(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)

    with run_control.sole_executor(thread, lambda: saved(thread).values["project"]):
        refused_change(capsys, monkeypatch, thread, "/model claude-next", "executor")


def test_a_change_on_an_outdated_card_is_refused_and_shows_the_current_one(tmp_path, capsys,
                                                                           monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)

    def another_client():
        command(capsys, "resume", thread, "accept", ports=FakePorts())

    *_, stale, chosen_again = console(
        capsys, monkeypatch, Ports(), *SELECT, another_client,
        "/model claude-next", "/model claude-next")

    assert "changed" in stale, stale
    assert "tasks" in field(stale, "Stage")
    assert shown_roles(stale, "Model") == dict.fromkeys(ROLES, "claude-good"), stale
    assert settings(thread) == all_roles("claude-next"), chosen_again


def test_a_change_made_by_another_console_is_not_overwritten_silently(tmp_path, capsys,
                                                                      monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")

    def another_console():
        console(capsys, monkeypatch, Ports(), *SELECT, "/effort high")

    *_, stale = console(capsys, monkeypatch, Ports(), *SELECT, another_console, "/model codex-b")

    assert "changed" in stale, stale
    assert shown_roles(stale, "Effort") == dict.fromkeys(ROLES, "high"), stale
    assert settings(thread) == all_roles("codex-a", "high")


def test_a_reply_on_a_card_with_the_old_profile_is_refused(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    ports = Ports()

    def another_console():
        console(capsys, monkeypatch, Ports(), *SELECT, "/model claude-next")

    *_, stale = console(capsys, monkeypatch, ports, *SELECT, another_console, "/resume accept")

    assert "changed" in stale, stale
    assert shown_roles(stale, "Model") == dict.fromkeys(ROLES, "claude-next"), stale
    assert saved(thread).interrupts[0].value["gate"] == "spec"
    assert ports.calls == []


def latest(thread):
    with bootstrap.checkpoints() as saver:
        return saver.get_tuple({"configurable": {"thread_id": thread, "checkpoint_ns": ""}})


def retry_and_crash(monkeypatch, capsys, thread, model, *options):
    """A retry that saves a profile and whose stage crashes: it stays a pending write."""
    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="again"):
        patch.setenv("FACTORY_MODEL", model)
        main(["retry", *options, thread],
             ports=FakePorts(agents={("po", "tasks"): [RuntimeError("again")]}))
    capsys.readouterr()
    assert "profile" in [channel for _, channel, _ in latest(thread).pending_writes]


def pending_profile(capsys, monkeypatch, tmp_path):
    """A failed thread saved without a model, retried with FACTORY_MODEL, failed again."""
    thread = start(capsys, monkeypatch, tmp_path)
    fail_next_stage(capsys, thread, RuntimeError("boom"))
    saved_tuple = latest(thread)
    saved_tuple.checkpoint["channel_values"]["profile"]["roles"] = {}
    with bootstrap.checkpoints() as saver:
        saver.put(saved_tuple.parent_config, saved_tuple.checkpoint, saved_tuple.metadata, {})
    retry_and_crash(monkeypatch, capsys, thread, "claude-next")
    assert settings(thread) == all_roles("claude-next")
    return thread


def test_a_change_replaces_the_profile_of_a_retry_that_crashed(tmp_path, capsys, monkeypatch):
    thread = pending_profile(capsys, monkeypatch, tmp_path)
    before, ports = position(thread), Ports()

    *_, shown = console(capsys, monkeypatch, ports, *SELECT, "/model claude-good")

    assert settings(thread) == all_roles("claude-good"), shown
    card = new_card(capsys, monkeypatch)
    assert shown_roles(card, "Model") == dict.fromkeys(ROLES, "claude-good"), card
    assert position(thread) == before
    assert ports.calls == []

    console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports), "/retry")

    assert ports.made == [("po/tasks", RoleSettings("claude-good", None))]
    assert settings(thread) == all_roles("claude-good")


def test_a_thread_whose_provider_switch_crashed_says_why_it_takes_no_change(tmp_path, capsys,
                                                                            monkeypatch):
    """Such a thread waits for nothing: `retry` refuses it too."""
    thread = start(capsys, monkeypatch, tmp_path)
    fail_next_stage(capsys, thread, AgentError("limit", category=ErrorCategory.LIMIT))
    retry_and_crash(monkeypatch, capsys, thread, "codex-a", "--provider", "codex")

    refused_change(capsys, monkeypatch, thread, "/model codex-b", "did not finish")


def forget_profile(thread):
    """Make the latest checkpoint one of a thread saved before run profiles."""
    saved_tuple = latest(thread)
    del saved_tuple.checkpoint["channel_values"]["profile"]
    del saved_tuple.checkpoint["channel_versions"]["profile"]
    with bootstrap.checkpoints() as saver:
        saver.put(saved_tuple.parent_config, saved_tuple.checkpoint, saved_tuple.metadata, {})


def test_a_thread_saved_before_profiles_keeps_the_chosen_model(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)
    forget_profile(thread)
    ports = Ports()
    assert "profile" not in saved(thread).values

    console(capsys, monkeypatch, ports, *SELECT, "/model claude-next")
    console(capsys, monkeypatch, ports, *SELECT, built_for(monkeypatch, ports), "/resume accept")

    assert ports.made == [("po/tasks", RoleSettings("claude-next", None))]
    assert settings(thread) == all_roles("claude-next")


def other_writes(saved_tuple):
    return [write for write in saved_tuple.pending_writes
            if write[1] not in ("profile", "updated_at")]


def test_save_profile_changes_only_the_profile_of_the_latest_checkpoint(tmp_path, capsys,
                                                                        monkeypatch, clock):
    thread = pending_profile(capsys, monkeypatch, tmp_path)
    before, clock.now = latest(thread), CHANGED
    profile = {**saved(thread).values["profile"],
               "roles": {role: {"model": "claude-good", "effort": None} for role in ROLES}}

    bootstrap.save_profile(thread, profile)

    after = latest(thread)
    assert (after.config, after.parent_config) == (before.config, before.parent_config)
    assert after.metadata == before.metadata
    assert other_writes(after) == other_writes(before)
    assert saved(thread).values["profile"] == profile

    assert main(["retry", thread], ports=FakePorts()) == 0  # po/tasks, up to gate tasks
    capsys.readouterr()

    assert latest(thread).config != before.config
    assert latest(thread).checkpoint["channel_values"]["profile"] == profile


def test_a_failed_save_leaves_the_pending_profile_as_it_was(tmp_path, capsys, monkeypatch):
    thread = pending_profile(capsys, monkeypatch, tmp_path)
    before = latest(thread)

    def broken(*args):
        raise OSError("disk full")

    with monkeypatch.context() as patch, pytest.raises(OSError, match="disk full"):
        patch.setattr(SqliteSaver, "put", broken)
        bootstrap.save_profile(thread, {"provider": "other"})

    assert latest(thread).pending_writes == before.pending_writes
