"""Log files of the orchestrator: logs/debug.log (everything) and logs/errors.log (errors)."""
import json
import logging
import os
import sys
from contextlib import contextmanager, suppress
from pathlib import Path

from orchestrator.infrastructure.paths import REPO_ROOT

FORMAT = ("%(asctime)s %(levelname)s thread=%(factory_thread)s pid=%(process)d "
          "%(name)s: %(message)s")
FILES = {"debug.log": logging.DEBUG, "errors.log": logging.ERROR}

log = logging.getLogger("orchestrator")
log.addHandler(logging.NullHandler())  # outside to_files, nothing falls back to stderr


def folder():
    """Absolute, because the make_tests server runs in another working directory."""
    # abspath, not resolve(): on Python 3.12 resolve() raises on a symlink loop.
    return Path(os.path.abspath(os.environ.get("FACTORY_LOGS_DIR", REPO_ROOT / "logs")))


def one_line(value):
    """A whole value on its record's one line, so that a grep by thread finds all of it."""
    return json.dumps(value, ensure_ascii=False)


class LogFile(logging.FileHandler):
    """A log file that can't be written warns instead of raising or printing a traceback."""

    def __init__(self, path, warn):
        # delay: errors.log appears with the first error.
        super().__init__(path, encoding="utf-8", errors="backslashreplace", delay=True)
        self.warn = warn

    def emit(self, record):
        try:
            super().emit(record)
        except Exception:  # before Python 3.14 an error of opening the file escapes emit
            self.handleError(record)

    def handleError(self, record):
        self.warn(sys.exc_info()[1])


@contextmanager
def to_files(thread="-"):
    """Append the orchestrator's records to the log files, an escaping error included.

    Logging never changes what the caller does: its first failure is one line on stderr.
    """
    warned = []

    def warn(error):
        if not warned:
            warned.append(error)
            with suppress(Exception):  # stderr itself may be closed
                sys.stderr.write(f"warning: logging is unavailable: {error}\n")

    path = folder()
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        warn(exc)
    handlers = []
    for name, level in FILES.items():
        handler = LogFile(path / name, warn)
        handler.setLevel(level)
        handler.setFormatter(logging.Formatter(FORMAT, defaults={"factory_thread": thread}))
        log.addHandler(handler)
        handlers.append(handler)
    log.setLevel(logging.DEBUG)
    log.propagate = False  # MCPServer sets up a root handler that prints to stderr
    try:
        yield
    except Exception:
        log.exception("unhandled error")
        raise
    finally:
        log.setLevel(logging.NOTSET)
        log.propagate = True
        for handler in handlers:
            log.removeHandler(handler)
            try:
                handler.close()
            except OSError as exc:
                warn(exc)
