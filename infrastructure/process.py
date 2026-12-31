"""Logged subprocess execution shared by host adapters."""
import logging
import subprocess  # nosec B404 # Host adapters execute fixed argv without a shell.
import time

from domain.guards import check_command
from infrastructure import logs

log = logging.getLogger("orchestrator.ports")
CalledProcessError = subprocess.CalledProcessError  # likewise
TimeoutExpired = subprocess.TimeoutExpired  # raised by `run`; callers need not import subprocess
DEFAULT_TIMEOUT = 600  # seconds; a caller that needs longer says so


def run(cmd, cwd=None, check=True, timeout=None, env=None, detached_input=None):
    """Run a command while logging only lifecycle and numeric diagnostics. `detached_input` is
    written to its stdin, and it gets a session of its own: the terminal's Ctrl+C misses it."""
    check_command(cmd)
    logs.event(log, "process_start", level=logging.DEBUG)
    started = time.monotonic()
    proc = subprocess.run(  # nosec B603 # Arguments are passed directly, without a shell.
                          cmd, cwd=cwd, check=False, capture_output=True, text=True,
                          errors="replace",  # a diff may hold bytes that aren't UTF-8
                          timeout=timeout or DEFAULT_TIMEOUT,
                          **({"stdin": subprocess.DEVNULL} if detached_input is None else
                             {"input": detached_input, "start_new_session": True}),
                          **({} if env is None else {"env": env}))
    logs.event(log, "process_done", level=logging.DEBUG, exit_code=proc.returncode,
               duration=round(time.monotonic() - started, 1))
    if proc.returncode:
        logs.event(log, "process_failed", level=logging.ERROR if check else logging.DEBUG,
                   exit_code=proc.returncode)
    if check:
        proc.check_returncode()
    return proc

