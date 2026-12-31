"""Which of `resume` and `retry` a saved thread takes, for the CLI and the console card, and
the answer to a command of the control store."""
from dataclasses import dataclass

from application.graph import WAITING_PROVIDER

# How each reply word is typed.
FORMS = {"accept": "accept", "rework": "rework [comment]", "answer": 'answer "<text>"',
         "reject": "reject [comment]"}


@dataclass(frozen=True)
class ControlResult:
    outcome: str  # "accepted", "conflict" (an old revision) or "refused"
    revision: int  # of the accepted request, else the current one
    reason: str = ""  # why it is refused, when the human can act on it


def stranded(snapshot):
    """A thread with no next node listed, though its last step was not checkpointed: an ended
    thread's continuation was lost or failed before its node was saved (its pending writes set the
    thread running), or the executor was lost after a node's writes were saved. A `retry` without
    new input applies the writes and runs only what is left."""
    return not snapshot.next and (snapshot.values.get("status") == "running"
                                  or any(task.result is not None for task in snapshot.tasks))


def blocked(command, snapshot):
    """Why `resume` or `retry` cannot act on the saved thread at all, or None: "provider" (a
    provider choice is awaited), "ended", "unfinished" (no gate waits) or "waiting" (nothing
    failed). Which replies a gate takes is in its interrupt: `takes` and `choices`."""
    if command == "retry" and snapshot.values.get("resume_at"):
        return None  # escalated or paused: continue at the stage that failed
    if command == "resume" and snapshot.values.get("status") == WAITING_PROVIDER:
        return "provider"
    if not snapshot.next:
        if not stranded(snapshot):
            return "ended"
        return None if command == "retry" else "unfinished"
    if command == "resume" and not snapshot.interrupts:
        return "unfinished"
    if command == "retry" and snapshot.interrupts and not any(t.error for t in snapshot.tasks):
        return "waiting"
    return None
