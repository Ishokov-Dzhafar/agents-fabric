"""Logged subprocess execution shared by host adapters."""
import logging
import subprocess  # nosec B404 # Host adapters execute fixed argv without a shell.
import time

from infrastructure import logs

log = logging.getLogger("orchestrator.ports")


def run(cmd, cwd=None, check=True, timeout=None):
    """Run a command while logging only lifecycle and numeric diagnostics."""
    logs.event(log, "process_start", level=logging.DEBUG)
    started = time.monotonic()
    proc = subprocess.run(  # nosec B603 # Arguments are passed directly, without a shell.
                          cmd, cwd=cwd, check=False, capture_output=True, text=True,
                          errors="replace",  # a diff may hold bytes that aren't UTF-8
                          stdin=subprocess.DEVNULL, timeout=timeout)
    logs.event(log, "process_done", level=logging.DEBUG, exit_code=proc.returncode,
               duration=round(time.monotonic() - started, 1))
    if proc.returncode:
        logs.event(log, "process_failed", level=logging.ERROR if check else logging.DEBUG,
                   exit_code=proc.returncode)
    if check:
        proc.check_returncode()
    return proc

