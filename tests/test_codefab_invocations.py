"""CF-23, EC-13, EC-14: the card of a run lists the profile each agent call actually used.

A call is fixed with its own identity, provider, client, model and effort before the client is
started; a later choice changes none of them, and nothing is assumed for a call made without such
a record. The card shows one line per call, oldest first, next to `Model` and `Pending model`:

    Call <invocation id>: <role>/<stage> provider=<p> client=<c> model=<m> effort=<e|unknown>

Seam: two fake AgentPort calls through the workflow, then the card of a console opened anew
(`run_console`), with the fakes of the CF-21 tests.
"""
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest
import test_codefab_apply_pending as apply_pending
from test_codefab_apply_pending import (
    START,
    A,
    B,
    C,
    Crash,
    accept,
    ask,
    at_tests_gate,
    change_model,
    command_of,
    disqualify,
    fail_first_attempt,
    refused_command,
)
from test_codefab_model_options import VERSION, factory
from test_codefab_start import ROLES
from test_codefab_thread_card import card
from test_codefab_waiting_profile import shown_roles, start

from application.agent import RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import qualification
from orchestrator.__main__ import main

CALL = re.compile(r"^Call (\S+): (\S+) provider=(\S+) client=(\S+) model=(\S+) effort=(\S+)$",
                  re.MULTILINE)
world = apply_pending.world  # the autouse fixture of the fake adapters


def calls(shown):
    """(role/stage, provider, client, model, effort) of the calls the card lists, in order."""
    return [found[1:] for found in CALL.findall(shown)]


def identities(shown):
    return [found[0] for found in CALL.findall(shown)]


def claude(stage, model=A):
    return (stage, "claude", "claude", model, "unknown")


STARTED = [claude(stage) for stage in START]


def test_the_card_names_the_profile_each_call_used(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)
    world.during[4] = lambda: ask(thread, "request-1", command_of("codex-a", "high", "codex"))

    accept(thread)
    capsys.readouterr()
    shown = card(capsys, thread)

    assert calls(shown) == [*STARTED, claude("developer/code"),
                            ("developer/code", "codex", "codex", "codex-a", "high")], shown
    assert len(set(identities(shown))) == 5, "every call, a new attempt too, has its own ID"


def test_a_running_call_is_on_the_card_beside_the_current_and_pending_profiles(
        world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    seen = []

    def look():
        ask(thread, "request-1", command_of(B))
        seen.append(card(capsys, thread))

    world.during[4] = look

    accept(thread)
    capsys.readouterr()

    [running] = seen
    assert calls(running) == [*STARTED, claude("developer/code")], running
    assert shown_roles(running, "Model") == dict.fromkeys(ROLES, A)
    assert shown_roles(running, "Pending model") == dict.fromkeys(ROLES, B)
    after = card(capsys, thread)
    assert identities(after) == identities(running), "the ended call keeps its identity"


def test_a_later_choice_changes_no_past_call(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    accept(thread)
    capsys.readouterr()
    before = CALL.findall(card(capsys, thread))

    change_model(thread, C)
    capsys.readouterr()
    shown = card(capsys, thread)

    assert shown_roles(shown, "Model") == dict.fromkeys(ROLES, C)
    assert [found[1:] for found in before] == [*STARTED, claude("developer/code")]
    assert CALL.findall(shown) == before, shown


def test_a_call_lost_before_the_client_answers_stays_as_it_was_reserved(
        world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)

    def lost():
        raise Crash

    world.during[4] = lost
    with pytest.raises(Crash):
        main(["resume", thread, "accept"])
    capsys.readouterr()
    reserved = CALL.findall(card(capsys, thread))
    assert [found[1:] for found in reserved] == [*STARTED, claude("developer/code")]

    change_model(thread, B)
    assert main(["retry", thread]) == 0
    capsys.readouterr()
    shown = card(capsys, thread)

    assert CALL.findall(shown)[:4] == reserved, shown
    assert calls(shown)[4:] == [claude("developer/code", B)], shown
    assert len(set(identities(shown))) == 5, "the repeat is a new call"


def test_a_blocked_call_is_not_listed_as_used(world, tmp_path, capsys, monkeypatch,
                                              factory_models):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    fail_first_attempt(world)

    def requested_then_lost():
        ask(thread, "request-1", command_of(B))
        disqualify(factory_models)

    world.during[4] = requested_then_lost
    refused_command(capsys, ["resume", thread, "accept"])

    shown = card(capsys, thread)

    assert calls(shown) == [*STARTED, claude("developer/code")], shown


def test_calls_made_before_the_records_are_not_given_the_later_profile(
        world, tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)  # po/spec on other ports: no record of it
    old = card(capsys, thread)
    assert calls(old) == [], old

    change_model(thread, B)
    accept(thread)
    capsys.readouterr()
    shown = card(capsys, thread)

    assert calls(shown) == [claude("po/tasks", B)], shown
    assert shown_roles(shown, "Model") == dict.fromkeys(ROLES, B)


def test_no_call_is_made_if_its_record_cannot_be_saved(world, tmp_path, capsys, monkeypatch):
    thread = at_tests_gate(capsys, monkeypatch, tmp_path)
    store = bootstrap.runs_dir() / "control.sqlite"
    with closing(sqlite3.connect(store)) as db, db:  # a table no record fits into
        db.execute("DROP TABLE IF EXISTS invocations")
        db.execute("CREATE TABLE invocations (unusable)")
    made = list(world.calls)

    with pytest.raises(sqlite3.Error):
        main(["resume", thread, "accept"])

    assert world.calls == made, "the agent was called without a record of the call"


def test_a_card_lists_only_the_calls_of_its_own_thread(world, tmp_path, capsys, monkeypatch):
    threads = {model: start(capsys, monkeypatch, tmp_path / model) for model in (B, C)}
    for model, thread in threads.items():
        change_model(thread, model)
        accept(thread)
    capsys.readouterr()

    shown = {model: card(capsys, thread) for model, thread in threads.items()}

    for model in (B, C):
        assert calls(shown[model]) == [claude("po/tasks", model)], shown[model]
    assert identities(shown[B]) != identities(shown[C])


def test_each_call_records_the_model_of_its_own_role(world, tmp_path, capsys, monkeypatch,
                                                     factory_models):
    fourth = "claude-fourth"
    factory(factory_models, claude=[A, B, C, fourth], codex_models=["codex-a"])
    models = {"po": B, "qa": C, "developer": fourth, "reviewer": A}
    roles = {role: RoleSettings(model) for role, model in models.items()}
    mixed = RunProfile("claude", "claude", "e2-v1", None, roles)
    for model in models.values():  # a mixed profile has its own qualification record per model
        for kind in ("self_test", "evals"):
            qualification.record_result(bootstrap.qualification_store(), mixed, kind, True,
                                        datetime.now(UTC), model=model, version=VERSION)
    thread = start(capsys, monkeypatch, tmp_path)
    (tmp_path / "one" / "app" / "docs" / "factory" / "short").mkdir(parents=True)
    ask(thread, "request-1", {"profile": mixed.to_dict()})

    for _ in range(4):  # the gates spec, tasks, tests and code
        accept(thread)
    capsys.readouterr()
    shown = card(capsys, thread)

    assert calls(shown) == [claude("po/tasks", B), claude("qa/tests", C),
                            claude("developer/code", fourth),
                            claude("reviewer/review", A)], shown
