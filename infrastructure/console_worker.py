"""The worker process of a console action, and the thread that waits for it."""
import json
import os
import threading
import uuid
from contextlib import suppress

from infrastructure import process, run_control

TIMEOUT_S = 7 * 24 * 3600  # a run has no limit of its own; every call inside it has one
INTERRUPTED = ("Interrupted: the saved steps are kept. A test container the command started "
               "may still run, check with: docker ps")
FAILED = "The command failed; see the diagnostic logs"


class Worker:
    """Runs `argv` with the job as JSON on its stdin: no text of the job is on a command line.
    The job names this process and the execution, by which the worker can be paused."""

    def __init__(self, argv, job):
        self.code, self.errors = -1, ""  # as of a process that could not be run or waited for
        self.execution = uuid.uuid4().hex
        job = {**job, "console": os.getpid(), "execution": self.execution}
        self.thread = threading.Thread(target=self._wait, args=(argv, json.dumps(job)),
                                       daemon=True)  # the process outlives a lost console
        self.thread.start()

    def _wait(self, argv, job):
        with suppress(OSError, process.TimeoutExpired):  # no traceback over the prompt
            done = process.run(argv, check=False, timeout=TIMEOUT_S, detached_input=job)
            self.code, self.errors = done.returncode, done.stderr

    def poll(self):
        """The exit code, None while the process runs."""
        return None if self.thread.is_alive() else self.code

    def pause(self):
        """Ask the worker to stop at its next safe boundary."""
        run_control.request_pause(self.execution)

    def result(self):
        """(exit code, what it printed to stderr); negative code: it was killed or not run."""
        return self.code, self.errors
