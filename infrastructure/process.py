"""Logged subprocess execution shared by host adapters."""
import logging
import re
import shlex
import subprocess
import time

log = logging.getLogger("orchestrator.ports")


def run(cmd, cwd=None, check=True, timeout=None):
    """subprocess.run, logged. The claude prompt and stdout (replies, diffs) stay out of it."""
    shown = [*cmd[:2], "<prompt>", *cmd[3:]] if cmd[0] == "claude" else cmd
    shown = shlex.join(map(str, shown))
    log.debug("run: %s (cwd=%s)", shown, cwd)
    started = time.monotonic()
    proc = subprocess.run(cmd, cwd=cwd, check=False, capture_output=True, text=True,
                          errors="replace",  # a diff may hold bytes that aren't UTF-8
                          stdin=subprocess.DEVNULL, timeout=timeout)
    log.debug("exit %s after %.1fs: %s", proc.returncode, time.monotonic() - started, shown)
    if proc.returncode:
        # CalledProcessError's traceback leaves stderr out. Mask URL credentials, then cut.
        stderr = re.sub(r"://[^/\s]+@", "://***@", proc.stderr)[-2000:]
        log.log(logging.ERROR if check else logging.DEBUG, "stderr of %s: %s", shown, stderr)
    if check:
        proc.check_returncode()
    return proc

