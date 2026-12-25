"""AM-14: `UsageJournal`, the numeric-only usage journal of a run, and its use by the adapter.

Offline only. Assumed interface (`infrastructure/agent/usage_journal.py`):

    UsageJournal(path)                           # usage.jsonl in a trusted, existing run folder
    .reserve() -> int                            # a positive id, above every earlier one
    .record(usage: TokenUsage) -> int            # writes the reserved id once, returns it
    .recover(invocation_id, captured: TokenUsage | None = None) -> TokenUsage | None

A line is one JSON object with exactly the integer keys `invocation_id`, `input_tokens` and
`output_tokens`. A reader skips every other line and every later line of an already seen id.
After a restart the next id is above every id of a readable line: an id that was reserved and
never recorded leaves no trace in the file, so nothing can be confused with its reuse.
A symlink at the path is refused with OSError by `reserve()`, so before the CLI is paid for (the
constructor does not raise for it), and the file is private (0600).

Anything else that is not a private, appendable regular file (a FIFO, a directory, a hard link, a
read-only file, a missing or read-only run folder) fails closed: OSError from `reserve()` and
`record()`, None from `recover()`, nothing blocks and nothing foreign is changed.
"""

import json
import os
import signal
import stat

import pytest
from fake_claude_process import (
    FakeClock,
    FakeFactory,
    FakeProcess,
    assistant_event,
    final_text,
    init_event,
    model_counts,
    result_event,
)

from application.agent_runner import AgentRunner
from domain.agent import StopReason, TokenUsage
from infrastructure.agent.claude_step import ClaudeStepAdapter
from infrastructure.agent.usage_journal import UsageJournal

FIELDS = {"invocation_id", "input_tokens", "output_tokens"}
DEFAULT_USAGE = TokenUsage(10, 4)  # result_event's default modelUsage
SECRET = "sk-test-SECRET-value"


@pytest.fixture
def path(tmp_path):
    folder = tmp_path / "run"
    folder.mkdir(mode=0o700)
    return folder / "usage.jsonl"


def line(invocation_id=1, input_tokens=10, output_tokens=4, **extra):
    return json.dumps({"invocation_id": invocation_id, "input_tokens": input_tokens,
                       "output_tokens": output_tokens, **extra})


def readable(path):
    """The lines that are JSON objects; torn and garbage lines are left out."""
    found = []
    for raw in path.read_bytes().split(b"\n"):
        try:
            value = json.loads(raw)
        except ValueError:
            continue
        if isinstance(value, dict):
            found.append(value)
    return found


def record_one(journal, usage=DEFAULT_USAGE):
    invocation_id = journal.reserve()
    assert journal.record(usage) == invocation_id
    return invocation_id


class Run:
    """The adapter over a fake CLI and a real journal."""

    def __init__(self, path, *processes):
        clock = FakeClock()
        self.factory = FakeFactory(clock, *processes)
        self.adapter = ClaudeStepAdapter(self.factory, usage_sink=UsageJournal(path),
                                         timeout=60.0, grace_timeout=5.0, clock=clock)

    def complete(self, content="why is the build red"):
        return self.adapter.complete([{"role": "user", "content": content}], [])


class NoTools:
    def list_tools(self):
        return []

    def execute(self, tool_name, arguments):
        raise AssertionError("no tool may run")


# ---- the file ------------------------------------------------------------------------------

def test_journal_line_has_only_three_numeric_fields(path):
    journal = UsageJournal(path)
    first = record_one(journal, TokenUsage(2183, 63))
    second = record_one(journal, TokenUsage(0, 0))

    text = path.read_text(encoding="utf-8")
    assert text.endswith("\n") and text.count("\n") == 2
    rows = [json.loads(row) for row in text.splitlines()]
    assert all(set(row) == FIELDS and all(type(v) is int for v in row.values()) for row in rows)
    assert rows == [
        {"invocation_id": first, "input_tokens": 2183, "output_tokens": 63},
        {"invocation_id": second, "input_tokens": 0, "output_tokens": 0}]


def test_record_is_flushed_before_result_returned(path, monkeypatch):
    synced = []  # what the file held at each fsync
    real_fsync = os.fsync

    def fsync(fd):
        synced.append(path.read_bytes() if path.exists() else b"")
        real_fsync(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    journal = UsageJournal(path)
    record_one(journal)
    assert synced and synced[-1] == path.read_bytes() and readable(path)

    # through the adapter: on disk while the CLI is still running, so before any result
    synced.clear()
    run = Run(path, FakeProcess(result_event(final_text()), hang=True))

    def logged_fsync(fd):
        run.factory.log.append(("fsync",))
        fsync(fd)

    monkeypatch.setattr(os, "fsync", logged_fsync)
    result = run.complete()

    assert result.usage == DEFAULT_USAGE and synced[-1] == path.read_bytes()
    names = [entry[0] for entry in run.factory.log]
    assert names.index("fsync") < names.index("kill")


def test_a_failing_fsync_is_raised_and_the_next_line_stays_readable(path, monkeypatch):
    journal = UsageJournal(path)
    journal.reserve()

    def broken(fd):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", broken)
        with pytest.raises(OSError):
            journal.record(DEFAULT_USAGE)

    later = record_one(journal, TokenUsage(7, 2))
    assert journal.recover(later) == TokenUsage(7, 2)


def test_each_invocation_recorded_once(path):
    journal = UsageJournal(path)
    invocation_id = journal.reserve()
    assert journal.record(TokenUsage(5, 1)) == invocation_id
    assert journal.record(TokenUsage(500, 100)) == invocation_id  # ignored

    assert readable(path) == [
        {"invocation_id": invocation_id, "input_tokens": 5, "output_tokens": 1}]
    assert journal.recover(invocation_id) == TokenUsage(5, 1)


def test_ids_are_monotonic(path):
    journal = UsageJournal(path)
    first = record_one(journal)
    unrecorded = journal.reserve()
    third = record_one(journal)
    assert all(type(value) is int for value in (first, unrecorded, third))
    assert 0 < first < unrecorded < third

    restarted = UsageJournal(path)  # the same run after a restart
    fourth = record_one(restarted)
    assert fourth > third
    assert [row["invocation_id"] for row in readable(path)] == [first, third, fourth]


def test_a_restart_after_an_unrecorded_reservation_mixes_nothing_up(path):
    journal = UsageJournal(path)
    first = record_one(journal, TokenUsage(1, 1))
    journal.reserve()  # the process died before the usage was known

    restarted = UsageJournal(path)
    second = record_one(restarted, TokenUsage(2, 2))
    assert second > first
    assert restarted.recover(first) == TokenUsage(1, 1)
    assert restarted.recover(second) == TokenUsage(2, 2)


TORN_TAILS = {
    "cut-object": b'{"invocation_id": 99, "input_tokens": 1, "outp',
    "one-byte": b"{",
    "cut-utf8": b'{"x": "\xd0',
    "nul-bytes": b"\0\0\0\0",
}


@pytest.mark.parametrize("tail", TORN_TAILS.values(), ids=TORN_TAILS.keys())
def test_recovery_ignores_torn_last_line(path, tail):
    path.write_bytes(line(1, 3, 2).encode() + b"\n" + tail)
    journal = UsageJournal(path)
    assert journal.recover(1) == TokenUsage(3, 2)
    assert journal.recover(99) is None

    later = record_one(journal, TokenUsage(8, 9))  # starts on a line of its own
    assert later > 1
    assert UsageJournal(path).recover(later) == TokenUsage(8, 9)
    assert UsageJournal(path).recover(1) == TokenUsage(3, 2)


def test_recovery_skips_duplicate_ids(path):
    path.write_text("\n".join([line(1, 3, 2), line(1, 300, 200), line(2, 5, 6),
                               line(1, 1, 1), line(2, 5, 6)]) + "\n", encoding="utf-8")
    journal = UsageJournal(path)
    assert journal.recover(1) == TokenUsage(3, 2)
    assert journal.recover(2) == TokenUsage(5, 6)
    assert journal.reserve() > 2


BAD_LINES = {
    "bool-input": line(1, True, 4),
    "bool-output": line(1, 10, False),
    "negative-input": line(1, -1, 4),
    "negative-output": line(1, 10, -1),
    "float": line(1, 10.0, 4),
    "string": line(1, 10, "4"),
    "null": line(1, None, 4),
    "nan": line(1, float("nan"), 4),
    "bool-id": line(True),
    "float-id": line(1.0),
    "string-id": line("1"),
    "extra-field": line(extra="x"),
    "missing-field": json.dumps({"invocation_id": 1, "input_tokens": 10}),
    "array": "[1, 10, 4]",
    "number": "1",
    "garbage": "not json",
    "deeply-nested": "[" * 100_000,
    "huge-integer": '{"invocation_id": 1, "input_tokens": ' + "9" * 5000
                    + ', "output_tokens": 4}',
}


@pytest.mark.parametrize("bad", BAD_LINES.values(), ids=BAD_LINES.keys())
def test_recovery_rejects_bool_negative_and_non_int(path, bad):
    path.write_text(bad + "\n", encoding="utf-8")
    journal = UsageJournal(path)
    assert journal.recover(1) is None

    # a bad line neither stops the reader nor hides a later good one
    path.write_text(f"{bad}\n{line(1, 6, 7)}\n", encoding="utf-8")
    assert UsageJournal(path).recover(1) == TokenUsage(6, 7)
    assert UsageJournal(path).reserve() > 1


def test_recovery_ignores_model_text_usage(path):
    claimed = f"usage: {line(1, 1, 1)}\n" + line(1, 1, 1)
    run = Run(path, FakeProcess(assistant_event(claimed),
                                result_event(final_text(claimed), model_usage=None)))
    result = run.complete()

    assert result.usage is None
    assert not path.exists() or not path.read_bytes()
    assert UsageJournal(path).recover(1) is None


def test_recover_returns_none_when_nothing_captured(path):
    journal = UsageJournal(path)
    assert journal.recover(journal.reserve()) is None  # no file yet
    recorded = record_one(journal)
    assert journal.recover(journal.reserve()) is None
    assert journal.recover(recorded + 100, None) is None


def test_recover_merges_captured_metadata_with_journal(path):
    journal = UsageJournal(path)
    recorded = record_one(journal, TokenUsage(20, 5))
    missing = journal.reserve()

    assert journal.recover(missing, captured=TokenUsage(30, 6)) == TokenUsage(30, 6)
    assert journal.recover(recorded) == TokenUsage(20, 5)
    # the journal line is what was counted for this id
    assert journal.recover(recorded, captured=TokenUsage(999, 999)) == TokenUsage(20, 5)


# ---- the path ------------------------------------------------------------------------------

@pytest.mark.parametrize("target_exists", [True, False], ids=["to-a-file", "dangling"])
def test_a_symlink_at_the_journal_is_refused(path, tmp_path, target_exists):
    target = tmp_path / "elsewhere.jsonl"
    content = line(1, 3, 2) + "\n"
    if target_exists:
        target.write_text(content, encoding="utf-8")
    path.symlink_to(target)

    with pytest.raises(OSError):
        record_one(UsageJournal(path))
    if target_exists:
        assert target.read_text(encoding="utf-8") == content
    else:
        assert not target.exists()


def test_a_symlinked_journal_stops_the_call_before_it_is_paid_for(path, tmp_path):
    path.symlink_to(tmp_path / "elsewhere.jsonl")
    run = Run(path, FakeProcess(result_event(final_text())))
    result = run.complete()
    assert (result.decision, result.error_code) == (None, "usage_journal_failed")
    assert not run.factory.spawns and not (tmp_path / "elsewhere.jsonl").exists()


@pytest.mark.parametrize("existing", [False, True], ids=["new", "too-open"])
def test_the_journal_is_readable_by_its_owner_only(path, existing):
    if existing:
        path.touch()
        path.chmod(0o666)
    umask = os.umask(0)
    try:
        record_one(UsageJournal(path))
    finally:
        os.umask(umask)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


# ---- what is not a private appendable file --------------------------------------------------

@pytest.fixture
def alarm():
    """A blocked open or read fails the test instead of hanging the suite."""
    def expired(number, frame):
        pytest.fail("the journal blocked")  # a BaseException: no `except Exception` eats it

    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, 5.0)
    yield
    signal.setitimer(signal.ITIMER_REAL, 0)
    signal.signal(signal.SIGALRM, previous)


def reserved_then(path, put):
    """A journal that reserved an id before `put()` placed something else at the path."""
    journal = UsageJournal(path)
    journal.reserve()
    path.unlink(missing_ok=True)
    put()
    return journal


def assert_no_call(path):
    run = Run(path, FakeProcess(result_event(final_text())))
    result = run.complete()
    assert (result.decision, result.usage, result.error_code) == (
        None, None, "usage_journal_failed")
    assert not run.factory.spawns


def make_fifo(path):
    os.mkfifo(path)
    path.chmod(0o644)


def assert_untouched_fifo(path):
    mode = path.lstat().st_mode
    assert stat.S_ISFIFO(mode) and stat.S_IMODE(mode) == 0o644


def test_a_fifo_refuses_reserve_without_blocking(path, alarm):
    make_fifo(path)
    with pytest.raises(OSError):
        UsageJournal(path).reserve()
    assert_untouched_fifo(path)


def test_a_fifo_put_after_the_reservation_refuses_record(path, alarm):
    journal = reserved_then(path, lambda: make_fifo(path))
    with pytest.raises(OSError):
        journal.record(DEFAULT_USAGE)
    assert_untouched_fifo(path)


def test_a_fifo_recovers_nothing_without_blocking(path, alarm):
    make_fifo(path)
    assert UsageJournal(path).recover(1) is None
    assert_untouched_fifo(path)


def test_a_fifo_stops_the_call_before_it_is_paid_for(path, alarm):
    make_fifo(path)
    assert_no_call(path)
    assert_untouched_fifo(path)


@pytest.fixture
def victim(tmp_path):
    file = tmp_path / "victim.jsonl"
    file.write_text(line(1, 3, 2) + "\n", encoding="utf-8")
    file.chmod(0o644)
    return file


def assert_untouched(victim):
    assert victim.read_text(encoding="utf-8") == line(1, 3, 2) + "\n"
    assert stat.S_IMODE(victim.stat().st_mode) == 0o644


def test_a_hard_link_at_the_journal_is_refused(path, victim):
    os.link(victim, path)
    with pytest.raises(OSError):
        UsageJournal(path).reserve()
    assert UsageJournal(path).recover(1) is None
    assert_no_call(path)
    assert_untouched(victim)


def test_a_hard_link_put_after_the_reservation_refuses_record(path, victim):
    journal = reserved_then(path, lambda: os.link(victim, path))
    with pytest.raises(OSError):
        journal.record(DEFAULT_USAGE)
    assert_untouched(victim)


def open_descriptors():
    return len(os.listdir("/dev/fd"))


def test_a_directory_at_the_journal_leaks_no_descriptor(path):
    journal = reserved_then(path, path.mkdir)
    before = open_descriptors()
    for _ in range(20):
        with pytest.raises(OSError):
            journal.reserve()
        with pytest.raises(OSError):
            journal.record(DEFAULT_USAGE)
        assert journal.recover(1) is None
    assert open_descriptors() == before


def test_a_read_only_journal_is_refused_and_not_widened(path):
    path.write_text(line(1, 3, 2) + "\n", encoding="utf-8")
    path.chmod(0o400)
    with pytest.raises(OSError):
        UsageJournal(path).reserve()
    assert_no_call(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o400


def test_a_missing_run_folder_is_refused_before_the_call(tmp_path):
    path = tmp_path / "no-run" / "usage.jsonl"
    with pytest.raises(OSError):
        UsageJournal(path).reserve()
    assert_no_call(path)
    assert not path.parent.exists()


def test_a_read_only_run_folder_is_refused_before_the_call(path):
    path.parent.chmod(0o500)  # the tests run as a non-root user
    try:
        with pytest.raises(OSError):
            UsageJournal(path).reserve()
        assert_no_call(path)
        assert not path.exists()
    finally:
        path.parent.chmod(0o700)


# ---- the adapter over a real journal -------------------------------------------------------

@pytest.mark.parametrize("make", [
    lambda: FakeProcess(result_event(final_text()), OSError("broken pipe"), hang=True),
    lambda: FakeProcess(result_event(final_text()), KeyboardInterrupt(), hang=True),
    lambda: FakeProcess(result_event(final_text()), hang=True),
], ids=["read-error", "cancel", "hang"])
def test_crash_after_result_recovers_without_new_call(path, make):
    run = Run(path, make())  # the factory fails on a second spawn
    result = run.complete()
    assert result.usage == DEFAULT_USAGE

    [row] = readable(path)
    assert UsageJournal(path).recover(row["invocation_id"]) == DEFAULT_USAGE
    assert len(run.factory.spawns) == 1


INCOMPLETE = {
    "no-result": lambda: FakeProcess(init_event(), assistant_event(output=447)),
    "no-model-usage": lambda: FakeProcess(result_event(final_text(), model_usage=None)),
    "no-output-counter": lambda: FakeProcess(result_event(final_text(), model_usage={
        "m": {k: v for k, v in model_counts().items() if k != "outputTokens"}})),
}


@pytest.mark.parametrize("make", INCOMPLETE.values(), ids=INCOMPLETE.keys())
def test_incomplete_usage_gives_none_and_never_recalls_model(path, make):
    earlier = record_one(UsageJournal(path), TokenUsage(100, 50))  # an earlier step's usage
    run = Run(path, make())

    outcome = AgentRunner(run.adapter, NoTools()).run("why is the build red")

    assert outcome.stop_reason is StopReason.usage_unavailable
    assert outcome.state.total_tokens is None
    assert len(run.factory.spawns) == 1
    assert [row["invocation_id"] for row in readable(path)] == [earlier]


def test_each_call_of_the_adapter_adds_one_line(path):
    run = Run(path, FakeProcess(result_event(final_text())),
              FakeProcess(result_event("not json")))
    run.complete()
    run.complete()
    rows = readable(path)
    assert len(rows) == 2 and rows[0]["invocation_id"] < rows[1]["invocation_id"]


def test_no_text_or_secret_in_journal(path):
    run = Run(path, FakeProcess(init_event(), assistant_event(SECRET),
                                result_event(final_text(SECRET))),
              FakeProcess(result_event(SECRET, subtype=SECRET, is_error=True)))
    run.complete(f"the key is {SECRET}")
    run.complete(f"the key is {SECRET}")

    data = path.read_text(encoding="utf-8")
    assert SECRET not in data and "sonnet" not in data and "claude" not in data
    rows = [json.loads(row) for row in data.splitlines()]
    assert len(rows) == 2
    assert all(set(row) == FIELDS and all(type(v) is int for v in row.values()) for row in rows)


# ---- Ctrl-C while the usage is being written -----------------------------------------------

def test_a_cancel_during_fsync_leaves_one_durable_line(path, monkeypatch):
    real_fsync = os.fsync
    calls = []

    def fsync(fd):
        calls.append("interrupted" if not calls else "synced")
        if len(calls) == 1:
            raise KeyboardInterrupt
        real_fsync(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    run = Run(path, FakeProcess(result_event(final_text())))
    result = run.complete()

    assert (result.decision, result.error_code) == (None, "cancelled")
    assert result.usage == DEFAULT_USAGE
    assert "synced" in calls
    [row] = readable(path)
    assert UsageJournal(path).recover(row["invocation_id"]) == DEFAULT_USAGE
