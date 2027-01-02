"""Query over the saved runs: one summary per workflow thread."""
from dataclasses import dataclass
from datetime import UTC, datetime

from application.run_control import stranded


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
        return f"waiting at {snapshot.interrupts[0].value.get('gate', 'unknown')}"
    if snapshot.values.get("paused"):
        return f"paused at a safe boundary before {snapshot.next[0]}"
    if snapshot.next:
        return f"unfinished at {snapshot.next[0]}, activity unconfirmed"
    if stranded(snapshot):
        return "unfinished, activity unconfirmed"
    return snapshot.values.get("status", "unknown")


def saved_time(snapshot):
    at = snapshot.values.get("updated_at")
    return datetime.fromisoformat(at) if at else None


def list_threads(snapshots, project=None, search=""):
    """Summaries from {thread ID: latest StateSnapshot}, latest change first.

    Equal times are ordered by thread ID, unknown times come last. `project` keeps one saved
    path, `search` is looked up in the feature and the request, ignoring case."""
    threads = [ThreadSummary(thread, *(str(snapshot.values.get(key, "unknown"))
                                       for key in ("project", "feature", "request")),
                             describe(snapshot), saved_time(snapshot))
               for thread, snapshot in sorted(snapshots.items())]
    needle = search.casefold()
    found = [run for run in threads
             if project in (None, run.project)
             and (needle in run.feature.casefold() or needle in run.request.casefold())]
    # a reversed sort keeps equal keys in their order, so the thread IDs stay ascending
    return sorted(found, key=lambda run: run.updated_at or datetime.min.replace(tzinfo=UTC),
                  reverse=True)
