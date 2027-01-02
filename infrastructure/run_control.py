"""Who executes a saved run: an exclusive flock for the thread and one for its project checkout,
and the owner record in control.sqlite by which a reader tells a lost executor from none, and the
owner generation, which grows with each record. The same store keeps the control revision of a
thread, its pending profile and the profile and state of each agent call, the pause requests of
a console and the threads stopped by one."""
import fcntl
import hashlib
import json
import os
import sqlite3
import stat
import uuid
from contextlib import closing, contextmanager, suppress
from contextvars import ContextVar
from functools import partial

from application.agent import RunProfile
from application.run_control import ControlResult
from infrastructure import bootstrap

OWNERS = "CREATE TABLE IF NOT EXISTS owners (thread TEXT PRIMARY KEY)"
GENERATIONS = ("CREATE TABLE IF NOT EXISTS generations (thread TEXT PRIMARY KEY, "
               "generation INTEGER NOT NULL)")
PROFILES = ("CREATE TABLE IF NOT EXISTS profiles (thread TEXT PRIMARY KEY, "
            "revision INTEGER NOT NULL, pending TEXT, request_id TEXT, updated_at TEXT)")
REQUESTS = ("CREATE TABLE IF NOT EXISTS requests (thread TEXT, request_id TEXT, "
            "command TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY (thread, request_id))")
INVOCATIONS = ("CREATE TABLE IF NOT EXISTS invocations (id TEXT PRIMARY KEY, thread TEXT NOT NULL, "
               "role TEXT NOT NULL, stage TEXT NOT NULL, provider TEXT NOT NULL, "
               "client TEXT NOT NULL, model TEXT, effort TEXT, state TEXT)")
REQUEST_ID_LIMIT = 64
COMMAND_LIMIT = 16_384  # characters of the command as JSON
REQUESTS_LIMIT = 1000  # accepted requests kept per thread; more choices are refused
CANCEL = json.dumps({"cancel": True})
STOPS = "CREATE TABLE IF NOT EXISTS stops (execution TEXT PRIMARY KEY)"
PAUSED = "CREATE TABLE IF NOT EXISTS paused (thread TEXT PRIMARY KEY)"
_stop_check = ContextVar("stop_check", default=None)


class Refused(RuntimeError):
    """The run must not be executed: it is busy, or its lock cannot be trusted."""


def _folder():
    """The lock folder: a real folder of this user that no one else can write."""
    folder = bootstrap.runs_dir() / "locks"
    folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise Refused("the lock folder is not trusted")
    return folder


@contextmanager
def _flock(name, how):
    """flock a lock file, which is never removed. The descriptor is not inherited by children."""
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    path = _folder() / name  # outside the try: an unusable runs folder is not a refusal
    try:
        fd = os.open(path, flags, 0o600)
    except OSError:
        raise Refused("the lock file is not trusted") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Refused("the lock file is not trusted")
        fcntl.flock(fd, how)
        yield
    finally:
        os.close(fd)


def _name(kind, key):
    return f"{kind}-{hashlib.sha256(os.fsencode(key)).hexdigest()}"  # any text is a safe name


def _guard():
    """Held for an instant, so that looking at a thread lock never makes an executor busy."""
    return _flock("guard", fcntl.LOCK_EX)


@contextmanager
def _exclusive(kind, key, taken=lambda: None):
    """`taken` runs once the lock is held, before any reader can see the new owner."""
    lock = _flock(_name(kind, key), fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        with _guard():
            lock.__enter__()
            taken()
    except BlockingIOError:
        raise Refused(f"another executor holds the {kind}") from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)


@contextmanager
def sole_executor(thread, project_of):
    """The only executor of the thread and of its checkout until the block ends. `project_of`
    reads the project path once the thread is owned; None for an unknown thread."""
    with _exclusive("thread", thread, partial(_abandon_calls, thread)):
        project = project_of()
        if project is None:
            yield
            return
        with _exclusive("checkout", os.path.realpath(project)):
            yield


def _write(*statements):
    """Run (sql, args) statements in one transaction. A store that cannot be written must not
    replace the outcome of the command."""
    store = bootstrap.runs_dir() / "control.sqlite"
    with suppress(sqlite3.Error), closing(sqlite3.connect(store)) as db, db:
        for sql, args in statements:
            db.execute(sql, args)


def _abandon_calls(thread):
    """Only the holder of the thread lock calls an agent, so a call still `started` when the lock
    is taken was lost with its executor."""
    if (bootstrap.runs_dir() / "control.sqlite").exists():
        _write(("UPDATE invocations SET state = 'unknown' WHERE thread = ? AND "
                "state = 'started'", (thread,)))


@contextmanager
def recorded(thread):
    """The owner record, while the graph is advanced; it stays only if the process is lost.
    Each record starts a new owner generation, so an older card cannot act any more. The thread
    is no longer paused."""
    _write((PAUSED, ()), ("DELETE FROM paused WHERE thread = ?", (thread,)),
           (OWNERS, ()), ("INSERT OR REPLACE INTO owners VALUES (?)", (thread,)),
           (GENERATIONS, ()),
           ("INSERT INTO generations VALUES (?, 1) ON CONFLICT (thread) DO UPDATE SET "
            "generation = generation + 1", (thread,)))
    try:
        yield
    finally:
        _write(("DELETE FROM owners WHERE thread = ?", (thread,)))


def request_pause(execution):
    """Ask one execution to stop at its next safe boundary. Raises if it cannot be saved."""
    store = bootstrap.runs_dir() / "control.sqlite"
    with closing(sqlite3.connect(store)) as db, db:
        db.execute(STOPS)
        db.execute("INSERT OR IGNORE INTO stops VALUES (?)", (execution,))


@contextmanager
def stoppable(console, execution):
    """This execution is one of the console with the process ID `console`: it is to stop once
    that console asks for it, or is no longer the parent of this process (it was lost)."""
    def asked():
        return os.getppid() != console or bool(bootstrap.control_rows(
            "stops", "SELECT 1 FROM stops WHERE execution = ?", (execution,)))

    token = _stop_check.set(asked)
    try:
        yield
    finally:
        _stop_check.reset(token)


def stop_check():
    """Whether to stop now, as a function; None for an executor that nothing pauses."""
    return _stop_check.get()


def record_pause(thread):
    """The thread was stopped between two saved nodes."""
    _write((PAUSED, ()), ("INSERT OR IGNORE INTO paused VALUES (?)", (thread,)))


def _is_recorded(thread):
    return bool(bootstrap.control_rows("owners", "SELECT 1 FROM owners WHERE thread = ?",
                                       (thread,)))


def activity(thread):
    """"running" for a confirmed owner, "unknown" for a recorded one that cannot be confirmed,
    None for a thread no one executes. Takes no lock that an executor could find busy."""
    try:
        if not _is_recorded(thread):
            return None
        with _guard():
            if not _is_recorded(thread):  # released in between
                return None
            try:
                with _flock(_name("thread", thread), fcntl.LOCK_SH | fcntl.LOCK_NB):
                    return "unknown"
            except BlockingIOError:
                return "running"
    except (OSError, sqlite3.Error, Refused):
        return "unknown"


@contextmanager
def _transaction():
    """One write transaction of the control store; nothing is kept if the block raises."""
    store = bootstrap.runs_dir() / "control.sqlite"
    with closing(sqlite3.connect(store, isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")  # the revision cannot change between the check and write
        db.execute(PROFILES)
        db.execute(REQUESTS)
        yield db
        db.execute("COMMIT")


def control_state(thread):
    """(control revision, pending profile as a dict or None) of a thread."""
    rows = bootstrap.control_rows(
        "profiles", "SELECT revision, pending FROM profiles WHERE thread = ?", (thread,))
    revision, pending = rows[0] if rows else (0, None)
    return revision, json.loads(pending) if pending else None


def _is_profile_command(command):
    try:
        RunProfile.from_dict(command["profile"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    return set(command) == {"profile"}


def submit_control(thread, request_id, expected_revision, command):
    """Save `{"profile": ...}` as the pending profile of a thread, in place of an older one, or
    drop the pending one with `{"cancel": True}`, if the control revision is still
    `expected_revision`. A request delivered again gets its earlier result and changes nothing.
    The caller has checked the admission of a saved profile."""
    text = json.dumps(command)
    cancel = text == CANCEL
    valid = (0 < len(request_id) <= REQUEST_ID_LIMIT and len(text) <= COMMAND_LIMIT
             and (cancel or _is_profile_command(command)))
    with _transaction() as db:
        row = db.execute("SELECT revision, updated_at, pending FROM profiles WHERE thread = ?",
                         (thread,)).fetchone()
        revision, updated_at, pending = row or (0, None, None)
        if not valid:
            return ControlResult("refused", revision)
        earlier = db.execute("SELECT command, revision FROM requests WHERE thread = ? AND "
                             "request_id = ?", (thread, request_id)).fetchone()
        if earlier:
            if json.loads(earlier[0]) != command:
                return ControlResult("refused", revision)
            return ControlResult("accepted", earlier[1])
        if revision != expected_revision:
            return ControlResult("conflict", revision)
        if cancel and not pending:
            return ControlResult("refused", revision, "there is no pending profile to cancel")
        [(kept,)] = db.execute("SELECT count(*) FROM requests WHERE thread = ?", (thread,))
        if kept >= REQUESTS_LIMIT and not cancel:  # a cancel is never blocked by the limit
            return ControlResult("refused", revision,
                                 f"the thread has reached the limit of {REQUESTS_LIMIT} "
                                 "saved choices")
        at = max(bootstrap.now().isoformat(timespec="microseconds"), updated_at or "")
        chosen = (None, None) if cancel else (json.dumps(command["profile"]), request_id)
        db.execute("INSERT OR REPLACE INTO profiles VALUES (?, ?, ?, ?, ?)",
                   (thread, revision + 1, *chosen, at))
        db.execute("INSERT INTO requests VALUES (?, ?, ?, ?)",
                   (thread, request_id, text, revision + 1))
    return ControlResult("accepted", revision + 1)


def clear_pending(thread, expected_revision=None, apply=None):
    """A newer direct choice of the profile, or the pending one being applied: no pending one is
    left, and the revision moves on. False, and nothing changes, if the revision is no longer
    `expected_revision`; None, of a provider switch, clears at any revision. `apply` saves the
    pending profile while no other choice can be accepted; if it raises, the choice stays."""
    with _transaction() as db:
        if expected_revision is not None:
            row = db.execute("SELECT revision FROM profiles WHERE thread = ?", (thread,)).fetchone()
            if (row[0] if row else 0) != expected_revision:
                return False
        if apply:
            apply()
        db.execute("INSERT INTO profiles (thread, revision) VALUES (?, 1) ON CONFLICT (thread) "
                   "DO UPDATE SET revision = revision + 1, pending = NULL, request_id = NULL",
                   (thread,))
    return True


@contextmanager
def record_call(thread, role, stage, profile):
    """Fix what one agent call uses, under a new invocation ID, before the client is started.
    Raises if it cannot be saved, so that no unrecorded call is made. The call is `started` while
    the block runs, then `completed`; `unknown` if the block raises."""
    settings = profile.roles.get(role)
    invocation = uuid.uuid4().hex
    with _transaction() as db:
        db.execute(INVOCATIONS)
        if "state" not in [column[1] for column in db.execute("PRAGMA table_info(invocations)")]:
            db.execute("ALTER TABLE invocations ADD COLUMN state TEXT")  # saved before states
        db.execute("INSERT INTO invocations VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'started')",
                   (invocation, thread, role, stage, profile.provider, profile.client,
                    settings and settings.model, settings and settings.effort))
    state = "unknown"
    try:
        yield
        state = "completed"
    finally:
        _write(("UPDATE invocations SET state = ? WHERE id = ?", (state, invocation)))


def recorded_calls(thread):
    """(id, role, stage, provider, client, model, effort, state) of the thread's calls, oldest
    first; model and effort are None if the call named none, state if it was saved without."""
    rows = bootstrap.control_rows(
        "invocations", "SELECT * FROM invocations WHERE thread = ? ORDER BY rowid", (thread,))
    return [(row[0], *row[2:8], row[8] if len(row) > 8 else None) for row in rows]
