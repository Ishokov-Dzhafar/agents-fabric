"""Log files of the orchestrator: logs/debug.log (everything) and logs/errors.log (errors)."""
import hashlib
import logging
import os
import re
import stat
import sys
import traceback
from contextlib import contextmanager, suppress
from pathlib import Path

from application.agent import ErrorCategory
from infrastructure.paths import REPO_ROOT

FORMAT = ("%(asctime)s %(levelname)s thread=%(factory_thread)s pid=%(process)d "
          "%(name)s: %(message)s")
FILES = {"debug.log": logging.DEBUG, "errors.log": logging.ERROR}

log = logging.getLogger("orchestrator")
log.addHandler(logging.NullHandler())  # outside to_files, nothing falls back to stderr


def folder():
    """Absolute, because the make_tests server runs in another working directory."""
    # abspath, not resolve(): on Python 3.12 resolve() raises on a symlink loop.
    return Path(os.path.abspath(os.environ.get("FACTORY_LOGS_DIR", REPO_ROOT / "logs")))


# Only closed vocabulary and numeric counters may cross the log boundary.
EVENTS = {"command", "reply", "refused", "node_start", "node_wait", "node_failed",
          "node_done", "result", "agent_start", "agent_done", "agent_reply_invalid",
          "process_start", "process_done", "process_failed", "make_tests_start",
          "make_tests_done", "make_tests_refused", "make_tests_failed", "mutation",
          "mutants", "equivalent_approved", "equivalent_dishonoured",
          "escalated", "agent_attempt", "mutation_check",
          "changed_paths", "hooks_done", "replay", "unhandled_error", "api_done",
          "api_failed", "commit_paths_dropped", "task_skipped", "verdict_comment_failed",
          "retrieval_context", "retrieval_skipped"}
ENUMS = {
    "command": {"start", "resume", "retry", "status", "model", "effort", "cancel"},
    "reply": {"accept", "rework", "answer", "reject"},
    "role": {"po", "qa", "developer", "reviewer"},
    "stage": {"spec", "tasks", "tests", "code", "mutation", "review", "explain", "acceptance"},
    "status": {"running", "escalated", "done", "subscription_limit"},
    "gate": {"spec", "tasks", "tests", "code", "mutation_tests", "review", "push",
             "acceptance", "questions", "merge", "base", "equivalent"},
    "node": {"po_spec", "questions", "po_tasks", "next_task", "qa_tests", "developer",
             "mutation", "qa_mutation", "reviewer", "open_pr", "wait_merge", "acceptance",
             "check_branch", "gate_base", "snapshot_po_spec", "snapshot_po_tasks",
             "snapshot_reviewer", "check_tests",
             "check_code", "check_mutation_tests", "commit_tests", "commit_code",
             "commit_mutation_tests", "gate_spec", "gate_tasks", "gate_tests", "gate_code",
             "gate_mutation_tests", "gate_review", "gate_push", "gate_acceptance",
             "gate_equivalent"},
    "outcome": {"ok", "nothing_written", "forbidden_paths"},
    "reason": {"attempts_exhausted", "questions_limit", "forbidden_files", "no_task_ready",
               "developer_dispute", "developer_dependency", "pr_closed", "no_new_tests"},
    "category": {c.value for c in ErrorCategory},
    "budget": {"deadline", "tool_rounds", "tool_calls", "tool_results"},
    "ttft_reason": {"non_streaming"},
}
COUNTERS = {"tokens", "violations", "passed", "failed", "runs_left", "paths", "survivors",
            "exit_code", "duration", "score", "error", "ran", "killed", "survived", "no_tests",
            "crashed", "approved", "count", "threshold", "attempt", "attempts", "more", "wrote",
            "survivors_seen",
            "taken", "rejected", "input_tokens", "output_tokens", "http_attempts", "retries",
            "repairs", "rounds", "tool_calls", "operation_latency", "request_latency_total",
            "request_latency_max", "backoff_total", "tool_total"}
# Lists of mutant names (mutmut: `module.function__mutmut_3`), by kind. The one value that is
# not a number or a word of the vocabulary; an element that doesn't match is left out.
IDENTIFIERS = {"survived_ids", "no_tests_ids", "crashed_ids", "approved_ids"}
IDENTIFIER = re.compile(r"[A-Za-z0-9_.]{1,120}")
ERROR_TYPES = {"Exception", "RuntimeError", "ValueError", "TypeError", "AttributeError",
               "KeyError", "FileExistsError", "FileNotFoundError", "PermissionError",
               "OSError", "JSONDecodeError", "AgentError", "ReplyError", "StateError",
               "CalledProcessError", "TimeoutExpired", "GuardError"}
SOURCES = {"orchestrator/__main__.py", "orchestrator/make_tests_server.py",
           "application/graph.py", "domain/replies.py", "domain/path_rules.py", "domain/guards.py",
           "infrastructure/logs.py", "infrastructure/process.py", "infrastructure/local_ports.py",
           "infrastructure/workspace.py", "infrastructure/bootstrap.py", "infrastructure/paths.py",
           "infrastructure/llm/claude.py", "infrastructure/llm/context.py"}


def event(logger, name, *, level=logging.INFO, **fields):
    """Emit an event using approved vocabulary, excluding free text at the sink."""
    logger.log(level, "event", extra={"factory_event": name, "factory_fields": fields},
               exc_info=name in {"unhandled_error", "make_tests_failed"})


def metadata(record):
    name = getattr(record, "factory_event", None)
    if type(name) is not str or name not in EVENTS:
        return "unstructured_event"
    parts = [name]
    fields = getattr(record, "factory_fields", {})
    if type(fields) is not dict:
        return name
    for key, value in fields.items():
        if type(key) is not str:
            continue
        if key in ENUMS and type(value) is str and value in ENUMS[key]:
            parts.append(f"{key}={value}")
        elif key in COUNTERS and type(value) in (int, float, bool):
            parts.append(f"{key}={value}")
        elif key in IDENTIFIERS and type(value) is list:
            names = [name for name in value
                     if type(name) is str and IDENTIFIER.fullmatch(name)]
            if names:
                parts.append(f"{key}={','.join(names)}")
    return " ".join(parts)


class SafeFormatter(logging.Formatter):
    """Discard unstructured messages and all exception-controlled text."""

    def __init__(self, thread):
        super().__init__(FORMAT)
        value = thread if type(thread) is str else "-"
        self.thread = hashlib.sha256(value.encode()).hexdigest()[:12]

    def format(self, record):
        safe = logging.makeLogRecord(record.__dict__.copy())
        safe.msg = metadata(record)
        safe.factory_thread = self.thread
        safe.args = ()
        safe.name = "orchestrator"
        safe.exc_text = None
        safe.stack_info = None
        return super().format(safe)

    def formatException(self, exc_info):
        name = type(exc_info[1]).__name__
        name = name if name in ERROR_TYPES else "Exception"
        frames = ["Traceback (diagnostic locations only):"]
        for frame, lineno in traceback.walk_tb(exc_info[2]):
            relative = os.path.relpath(frame.f_code.co_filename, REPO_ROOT)
            if relative in SOURCES:
                frames.append(f"  {relative} line {lineno}")
        return "\n".join([*frames, name])


class LogFile(logging.FileHandler):
    """A log file that can't be written warns instead of raising or printing a traceback."""

    def __init__(self, path, warn):
        # delay: errors.log appears with the first error.
        super().__init__(path, encoding="utf-8", errors="backslashreplace", delay=True)
        self.warn = warn
        if os.path.lexists(path):
            try:
                self.stream = self._open()
            except OSError as exc:
                warn(exc)

    def _open(self):
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(self.baseFilename, flags, 0o600)
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OSError("log destination must be a private regular file")
            os.fchmod(descriptor, 0o600)
            return os.fdopen(descriptor, "a", encoding=self.encoding, errors=self.errors)
        except Exception:
            os.close(descriptor)
            raise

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
                sys.stderr.write("warning: logging is unavailable\n")

    path = folder()
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError as exc:
        warn(exc)
    handlers = []
    for name, level in FILES.items():
        handler = LogFile(path / name, warn)
        handler.setLevel(level)
        handler.setFormatter(SafeFormatter(thread))
        log.addHandler(handler)
        handlers.append(handler)
    log.setLevel(logging.DEBUG)
    log.propagate = False  # MCPServer sets up a root handler that prints to stderr
    try:
        yield
    except Exception:
        event(log, "unhandled_error", level=logging.ERROR)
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
