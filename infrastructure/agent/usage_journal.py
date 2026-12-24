"""The numeric usage journal of a run, `usage.jsonl`: one line of three integers per CLI call.

The path is inside a trusted run folder. Only the numbers of this file are trusted on recovery.
Anything but an appendable regular file with a single name is refused.

Recovery limit: when the process died before any complete usage was captured, there is nothing to
restore, `recover` returns None and the run stops as `usage_unavailable`. After a crash the input
and cache counters may be known while the full output usage is not; that is unavailable usage
too. Counters are never estimated and the model is never called again to get them.
"""

import json
import os
import stat

from domain.agent import TokenUsage

_KEYS = {"invocation_id", "input_tokens", "output_tokens"}


class UsageJournal:
    def __init__(self, path):
        self._path = path
        self._reserved = 0

    def reserve(self) -> int:
        """The next invocation id, above every readable one. OSError when it can't be journaled."""
        with self._open(os.O_APPEND | os.O_CREAT) as file:
            last = max(_entries(file.read()), default=0)
        self._reserved = max(self._reserved, last) + 1
        return self._reserved

    def record(self, usage: TokenUsage) -> int:
        """Append the reserved id once and fsync; a repeated call only fsyncs."""
        if not self._reserved:
            raise ValueError("no invocation id is reserved")
        with self._open(os.O_APPEND | os.O_CREAT) as file:
            os.fchmod(file.fileno(), 0o600)
            data = file.read()
            if self._reserved not in _entries(data):
                row = {"invocation_id": self._reserved, "input_tokens": usage.input_tokens,
                       "output_tokens": usage.output_tokens}
                line = json.dumps(row).encode() + b"\n"
                if data and not data.endswith(b"\n"):  # after a torn line
                    line = b"\n" + line
                while line:
                    line = line[file.write(line):]
            os.fsync(file.fileno())
        return self._reserved

    def recover(self, invocation_id: int,
                captured: TokenUsage | None = None) -> TokenUsage | None:
        """The journaled usage of the id, else what the caller captured."""
        try:
            with self._open() as file:
                return _entries(file.read()).get(invocation_id, captured)
        except OSError:  # no journal, or one that is refused
            return captured

    def _open(self, flags=0):
        """The journal, unbuffered. O_NONBLOCK: a FIFO is refused below instead of waited for."""
        fd = os.open(self._path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | flags, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OSError("the usage journal is not a private regular file")
            return open(fd, "r+b", buffering=0)
        except BaseException:
            os.close(fd)
            raise


def _entries(data: bytes) -> dict[int, TokenUsage]:
    """The first valid line of each id; torn, foreign and damaged lines are skipped."""
    entries = {}
    for line in data.split(b"\n"):
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if (isinstance(row, dict) and row.keys() == _KEYS
                and all(type(value) is int and value >= 0 for value in row.values())):
            entries.setdefault(row["invocation_id"],
                               TokenUsage(row["input_tokens"], row["output_tokens"]))
    return entries
