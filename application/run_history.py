"""Query over the saved runs: one summary per workflow thread."""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ThreadSummary:
    thread: str
    project: str
    feature: str
    request: str
    state: str  # what the run waits for or where it stopped
    updated_at: datetime | None  # UTC; None: unknown


def describe(snapshot):
    """A node left unfinished is not called running: no executor is known to be alive."""
    if snapshot.interrupts:
        return f"waiting at {snapshot.interrupts[0].value['gate']}"
    if snapshot.next:
        return f"unfinished at {snapshot.next[0]}, activity unconfirmed"
    return snapshot.values.get("status", "unknown")


def saved_time(snapshot):
    at = snapshot.values.get("updated_at")
    return datetime.fromisoformat(at) if at else None


def list_threads(snapshots):
    """Summaries ordered by thread ID, from {thread ID: latest StateSnapshot}."""
    return [ThreadSummary(thread, *(snapshot.values.get(key, "unknown")
                                    for key in ("project", "feature", "request")),
                          describe(snapshot), saved_time(snapshot))
            for thread, snapshot in sorted(snapshots.items())]
