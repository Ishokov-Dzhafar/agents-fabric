"""Who executes a saved run: an exclusive flock for the thread and one for its project checkout,
and the owner record in control.sqlite by which a reader tells a lost executor from none."""
import fcntl
import hashlib
import os
import sqlite3
import stat
from contextlib import closing, contextmanager, suppress

from infrastructure import bootstrap

OWNERS = "CREATE TABLE IF NOT EXISTS owners (thread TEXT PRIMARY KEY)"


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
def _exclusive(kind, key):
    lock = _flock(_name(kind, key), fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        with _guard():
            lock.__enter__()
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
    with _exclusive("thread", thread):
        project = project_of()
        if project is None:
            yield
            return
        with _exclusive("checkout", os.path.realpath(project)):
            yield


def _write(sql, thread):
    """A store that cannot be written must not replace the outcome of the command."""
    store = bootstrap.runs_dir() / "control.sqlite"
    with suppress(sqlite3.Error), closing(sqlite3.connect(store)) as db, db:
        db.execute(OWNERS)
        db.execute(sql, (thread,))


@contextmanager
def recorded(thread):
    """The owner record, while the graph is advanced; it stays only if the process is lost."""
    _write("INSERT OR REPLACE INTO owners VALUES (?)", thread)
    try:
        yield
    finally:
        _write("DELETE FROM owners WHERE thread = ?", thread)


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
