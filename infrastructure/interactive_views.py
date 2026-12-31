"""What the codefab console prints about saved runs: the list rows and the card of one run."""
import json
import os

from application.run_control import FORMS, blocked, stranded
from application.run_history import list_threads

REQUEST_WIDTH = 60  # of the request fragment in the list; the card shows it whole
ACTIVITY = {"running": "running", "unknown": "unknown, its executor was lost"}


def printable(text):
    """Saved text with control and format characters escaped: it must not drive the terminal."""
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode()
                   for char in text)


def shown_path(path):
    return printable(path) + ("" if os.path.isdir(path) else " (unavailable)")


def shown_time(at):
    """A saved UTC time in the local time zone."""
    return "unknown" if at is None else at.astimezone().strftime("%Y-%m-%d %H:%M")


def row(number, run):
    request = printable(run.request)
    if len(request) > REQUEST_WIDTH:
        request = request[:REQUEST_WIDTH] + "..."
    return (f"{number}  {printable(run.thread[:8])}  {shown_time(run.updated_at)}  "
            f"{printable(run.state)}  {shown_path(run.project)}  {printable(run.feature)}  "
            f"{request}")


def stage(snapshot):
    """The stage a stopped run resumes at, else the gate it waits at or its unfinished node."""
    if snapshot.values.get("resume_at"):
        return snapshot.values["resume_at"]
    if snapshot.interrupts:
        return snapshot.interrupts[0].value["gate"]
    if snapshot.next:
        return snapshot.next[0]
    return "unknown" if stranded(snapshot) else "none"


def profile_setting(values, key):
    """The saved model or effort of each role; never assumed for a run that saved none."""
    roles = values.get("profile", {}).get("roles", {})
    return ", ".join(f"{role}={settings.get(key) or 'unknown'}"
                     for role, settings in roles.items()) or "unknown"


def actions(snapshot):
    """The commands the thread takes now, one per line."""
    lines = []
    if blocked("resume", snapshot) is None:
        waiting = snapshot.interrupts[0].value
        for word in waiting["takes"]:
            if word == "answer" and waiting.get("choices"):
                lines += [f"/resume answer {choice}" for choice in waiting["choices"]]
            elif word == "accept" and waiting["gate"] == "equivalent":
                lines.append("/resume accept [<mutant-id> ...]")
            else:
                lines.append(f"/resume {FORMS[word]}")
    if blocked("retry", snapshot) is None:
        lines.append("/retry")
    return lines


def reviewed(waiting):
    """What the waiting gate asks to approve."""
    lines = [f"Branch: {printable(waiting['branch'])}"] if waiting.get("branch") else []
    lines += [f"Path: {printable(path)}" for path in waiting.get("paths") or []]
    summary = waiting.get("summary")
    if summary:
        text = summary if isinstance(summary, str) else json.dumps(summary, ensure_ascii=False)
        lines.append(f"Summary: {printable(text)}")
    return lines


def pending_fields(pending, snapshot):
    """The profile chosen during a call; none for a finished run, which makes no more calls."""
    continues = snapshot.next or snapshot.values.get("resume_at") or stranded(snapshot)
    if not pending or not continues:
        return {}
    return {"Pending model": printable(profile_setting({"profile": pending}, "model")),
            "Pending effort": printable(profile_setting({"profile": pending}, "effort")),
            "Pending applies from": "the next agent call"}


def call_lines(activity, invocation, role, stage, provider, client, model, effort, state):
    """One recorded agent call and its state; model or effort that it did not name stays unknown.
    `started` is said only while a confirmed owner executes the thread."""
    if state != "completed" and (state, activity) != ("started", "running"):
        state = "unknown"
    return [printable(f"Call {invocation}: {role}/{stage} provider={provider} client={client} "
                      f"model={model or 'unknown'} effort={effort or 'unknown'}"),
            printable(f"Call {invocation} state: {state}")]


def card(thread, snapshot, activity=None, pending=None, calls=()):
    """The lines of the card of one saved run; `activity` is what is known of its executor,
    `pending` the profile saved to replace the shown one, `calls` the recorded agent calls."""
    [run] = list_threads({thread: snapshot})
    values = snapshot.values
    fields = {
        "Thread": printable(thread), "Project": shown_path(run.project),
        "Feature": printable(run.feature), "Request": printable(run.request),
        "Status": printable(run.state if activity is None else ACTIVITY[activity]),
        "Stage": printable(stage(snapshot)),
        "Task": printable(values["current"]["id"]) if values.get("current") else "none",
        "Updated": shown_time(run.updated_at), "PR": printable(values.get("pr") or "none"),
        "Model": printable(profile_setting(values, "model")),
        "Effort": printable(profile_setting(values, "effort")),
        **pending_fields(pending, snapshot),
    }
    lines = [f"{label}: {value}" for label, value in fields.items()]
    lines += [line for call in calls for line in call_lines(activity, *call)]
    waiting = snapshot.interrupts[0].value if snapshot.interrupts else {}
    lines += reviewed(waiting)
    asked = [waiting["question"]] if "question" in waiting else waiting.get("questions", [])
    lines += [f"Question: {printable(question)}" for question in asked]
    lines += [f"Mutant {printable(claim['id'])}: {printable(claim['reason'])}"
              for claim in waiting.get("claims", [])]
    # a running thread takes no command until its executor ends
    return lines + ([] if activity == "running" else actions(snapshot))
