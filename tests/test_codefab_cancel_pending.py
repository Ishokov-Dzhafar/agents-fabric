"""CF-22, EC-11: the shown pending profile is cancelled or replaced, checked by the control
revision.

`/cancel` of the console removes the pending choice of the shown card and nothing else. A console
with an older card gets a conflict and the current card. After the next call has been reserved
there is nothing to cancel: the human is told, and the profile of that call stays. A direct change
of a stopped run says that it discarded a pending choice (review of CF-21).

The command seam gets one more command:
    submit_control(thread, request_id, expected_revision, {"cancel": True})
        -> "accepted", "conflict" (an old revision) or "refused" (no pending profile)
"""
from contextlib import nullcontext
from functools import partial

import pytest
import test_codefab_apply_pending as applied
import test_codefab_pending_profile as waiting
from test_codefab_resume import SELECT, console
from test_codefab_start import ROLES, Ports
from test_codefab_thread_card import field
from test_codefab_waiting_profile import all_roles, settings, shown_roles, start
from test_orchestrator_graph import FakePorts

from infrastructure import bootstrap, run_control
from orchestrator.__main__ import main

A, B, C = applied.A, applied.B, applied.C
world = applied.world  # autouse: the fake adapters, the qualified models and a fresh store
clock = waiting.clock  # autouse: a fixed time, later than any time another process saves


def cancel(thread, request="cancel-1", revision=None):
    """A cancel request of another console, on top of what it sees now unless told otherwise."""
    if revision is None:
        revision = run_control.control_state(thread)[0]
    return run_control.submit_control(thread, request, revision, {"cancel": True})


def assert_cancelled(thread):
    result = cancel(thread)
    assert result.outcome == "accepted", result


def choose(thread, model, request):
    applied.ask(thread, request, applied.command_of(model))


def pending_of(model):
    return applied.command_of(model)["profile"]


def test_the_shown_pending_choice_is_cancelled_during_its_call(tmp_path, capsys, monkeypatch,
                                                              clock):
    thread = start(capsys, monkeypatch, tmp_path)

    with waiting.held_call(tmp_path, thread):
        waiting.change(capsys, monkeypatch, f"/model {B}")
        waiting.change(capsys, monkeypatch, f"/model {C}")  # replaces the shown B
        assert applied.pending(thread) == pending_of(C)
        revision, _ = run_control.control_state(thread)
        clock.now = waiting.CHANGED

        shown = waiting.change(capsys, monkeypatch, "/cancel")

        assert "cancelled" in shown.lower(), shown
        after, left = run_control.control_state(thread)
        assert left is None and after > revision
        assert waiting.saved_time(thread) == waiting.CHANGED.isoformat(timespec="microseconds")
        card = waiting.new_card(capsys, monkeypatch)
        assert "Pending" not in card, card
        assert shown_roles(card, "Model") == dict.fromkeys(ROLES, A), card
        assert field(card, "Status") == "running", card
        assert settings(thread) == all_roles(A)
    *_, listed = console(capsys, monkeypatch, Ports(), "/help")
    assert "/cancel" in listed, listed


@pytest.mark.parametrize("running", [True, False], ids=["running", "at-a-gate"])
def test_a_console_with_an_older_card_cannot_cancel_a_newer_choice(tmp_path, capsys, monkeypatch,
                                                                   running):
    thread = start(capsys, monkeypatch, tmp_path)

    with waiting.held_call(tmp_path, thread) if running else nullcontext():
        choose(thread, B, "request-1")

        *_, refused, again = console(capsys, monkeypatch, Ports(), *SELECT,
                                     partial(choose, thread, C, "request-2"), "/cancel",
                                     lambda: assert_pending(thread, C), "/cancel")

        assert "choose again" in refused, refused
        assert shown_roles(refused, "Pending model") == dict.fromkeys(ROLES, C), refused
        assert "cancelled" in again.lower(), again  # chosen again on the current card
        assert applied.pending(thread) is None
        assert settings(thread) == all_roles(A)


def assert_pending(thread, model):
    assert applied.pending(thread) == pending_of(model), "the newer choice must stay"


def test_a_cancel_is_checked_by_the_revision_and_delivered_once():
    choose("thread", B, "request-1")

    stale = cancel("thread", "cancel-0", 0)

    assert (stale.outcome, stale.revision) == ("conflict", 1)
    assert applied.pending("thread") == pending_of(B)
    first = cancel("thread", "cancel-1", 1)
    assert (first.outcome, first.revision) == ("accepted", 2)
    assert run_control.control_state("thread") == (2, None)

    choose("thread", C, "request-2")
    again = cancel("thread", "cancel-1", 1)  # the same request, delivered again

    assert (again.outcome, again.revision) == ("accepted", 2)
    assert run_control.control_state("thread") == (3, pending_of(C))


def test_the_count_limit_of_requests_does_not_block_a_cancel(monkeypatch):
    monkeypatch.setattr(run_control, "REQUESTS_LIMIT", 1)
    choose("thread", B, "request-1")

    assert_cancelled("thread")

    assert applied.pending("thread") is None


def test_a_cancel_with_nothing_pending_says_so_and_changes_nothing(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)

    result = cancel(thread)

    assert (result.outcome, result.revision) == ("refused", 0)
    assert "no pending" in result.reason, result
    *_, shown = console(capsys, monkeypatch, Ports(), *SELECT, "/cancel")
    assert "no pending" in shown.lower(), shown
    assert run_control.control_state(thread) == (0, None)
    assert settings(thread) == all_roles(A)


@pytest.mark.parametrize("moment", ["before_the_reservation", "during_the_recheck"])
def test_a_cancel_accepted_before_the_reservation_keeps_the_profile(world, tmp_path, capsys,
                                                                    monkeypatch, moment):
    thread = applied.at_tests_gate(capsys, monkeypatch, tmp_path)
    applied.fail_first_attempt(world)
    cancels = partial(assert_cancelled, thread)

    def asked_then_cancelled():
        choose(thread, B, "request-1")
        if moment == "before_the_reservation":
            cancels()
        else:
            world.checked = cancels  # while the boundary admits B

    world.before["verify_code"] = asked_then_cancelled

    applied.accept(thread)

    assert world.checked is None
    assert world.developer() == [A, A]
    assert settings(thread) == all_roles(A)
    assert applied.pending(thread) is None


def test_a_cancel_after_the_reservation_leaves_the_started_call_alone(world, tmp_path, capsys,
                                                                      monkeypatch):
    thread = applied.at_tests_gate(capsys, monkeypatch, tmp_path)
    applied.fail_first_attempt(world)
    seen, results = [], []

    def asked():
        choose(thread, B, "request-1")
        seen.append(run_control.control_state(thread)[0])

    def too_late():  # inside call 2, reserved with B
        results.append(cancel(thread, "cancel-1", seen[0]))
        results.append(cancel(thread, "cancel-2"))

    world.during[4] = asked
    world.during[5] = too_late

    applied.accept(thread)

    stale, current = results
    assert stale.outcome == "conflict", stale
    assert current.outcome == "refused" and "no pending" in current.reason, current
    assert world.developer() == [A, B]
    assert world.ended[4] == (B, None), "the started call keeps its profile"
    assert settings(thread) == all_roles(B)


def test_a_console_is_told_that_the_shown_choice_is_already_in_use(tmp_path, capsys, monkeypatch):
    thread = start(capsys, monkeypatch, tmp_path)

    with waiting.held_call(tmp_path, thread):
        choose(thread, B, "request-1")

        def reserve():
            """What the boundary does with the pending profile before the next call."""
            revision, pending = run_control.control_state(thread)
            save = partial(bootstrap.save_profile, thread, pending)
            assert run_control.clear_pending(thread, revision, apply=save)

        *_, refused, again = console(capsys, monkeypatch, Ports(), *SELECT, reserve, "/cancel",
                                     "/cancel")

        assert "choose again" in refused, refused
        assert shown_roles(refused, "Model") == dict.fromkeys(ROLES, B), refused
        assert "Pending" not in refused, refused
        assert "no pending" in again.lower(), again
        assert settings(thread) == all_roles(B)


def test_a_cancel_of_a_blocked_choice_lets_the_run_continue(world, tmp_path, capsys, monkeypatch):
    thread = applied.at_tests_gate(capsys, monkeypatch, tmp_path)
    applied.blocked_at_attempt_two(world, thread, capsys)  # B lost its qualification

    with monkeypatch.context() as patch:  # the console builds its own ports
        *_, shown = console(capsys, patch, Ports(), *SELECT, "/cancel")

    assert "cancelled" in shown.lower(), shown
    assert applied.pending(thread) is None
    assert main(["retry", thread]) == 0
    assert world.developer() == [A, A]
    assert applied.attempts(thread) == 2
    applied.run_once_done(world)


@pytest.mark.parametrize("line,effort", [("/model codex-a", "medium"), ("/effort high", "high")])
def test_a_direct_change_says_that_it_discarded_the_pending_choice(tmp_path, capsys, monkeypatch,
                                                                   line, effort):
    thread = start(capsys, monkeypatch, tmp_path, provider="codex")
    applied.ask(thread, "request-1", applied.command_of("codex-a", "high", "codex"))

    *_, shown, again = console(capsys, monkeypatch, FakePorts(), *SELECT, line, line)

    assert "pending" in shown.lower() and "discarded" in shown.lower(), shown
    assert "discarded" not in again.lower(), again  # there was nothing left to discard
    assert settings(thread) == all_roles("codex-a", effort), "built from the current profile"
    assert applied.pending(thread) is None
