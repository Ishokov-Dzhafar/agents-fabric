"""Logged subprocess execution shared by host adapters."""
import logging
import os
import signal
import subprocess  # nosec B404 # Host adapters execute fixed argv without a shell.
import time
from contextlib import suppress

from domain.guards import check_command
from infrastructure import logs

log = logging.getLogger("orchestrator.ports")
CalledProcessError = subprocess.CalledProcessError  # likewise
TimeoutExpired = subprocess.TimeoutExpired  # raised by `run`; callers need not import subprocess
DEFAULT_TIMEOUT = 600  # seconds; a caller that needs longer says so


def _run_detached(cmd, detached_input, timeout, **options):
    """`subprocess.run` for a child in a session of its own: a timeout kills its whole group."""
    with subprocess.Popen(  # nosec B603 # Arguments are passed directly, without a shell.
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            errors="replace", start_new_session=True, **options) as proc:
        try:
            out, err = proc.communicate(detached_input, timeout)
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def run(cmd, cwd=None, check=True, timeout=None, env=None, detached_input=None):
    """Run a command while logging only lifecycle and numeric diagnostics. `detached_input` is
    written to its stdin, and it gets a session of its own: the terminal's Ctrl+C misses it."""
    check_command(cmd)
    logs.event(log, "process_start", level=logging.DEBUG)
    started = time.monotonic()
    options = {"cwd": cwd, **({} if env is None else {"env": env})}
    if detached_input is None:
        proc = subprocess.run(  # nosec B603 # Arguments are passed directly, without a shell.
                              cmd, check=False, capture_output=True, text=True,
                              errors="replace",  # a diff may hold bytes that aren't UTF-8
                              timeout=timeout or DEFAULT_TIMEOUT, stdin=subprocess.DEVNULL,
                              **options)
    else:
        proc = _run_detached(cmd, detached_input, timeout or DEFAULT_TIMEOUT, **options)
    logs.event(log, "process_done", level=logging.DEBUG, exit_code=proc.returncode,
               duration=round(time.monotonic() - started, 1))
    if proc.returncode:
        logs.event(log, "process_failed", level=logging.ERROR if check else logging.DEBUG,
                   exit_code=proc.returncode)
    if check:
        proc.check_returncode()
    return proc

