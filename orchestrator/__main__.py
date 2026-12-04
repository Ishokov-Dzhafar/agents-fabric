"""CLI: python -m orchestrator start|resume|retry|status. State: .runs/orchestrator.sqlite.
Logs: logs/debug.log and logs/errors.log.
"""
import json
import logging
import os
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from orchestrator import logs
from orchestrator.graph import build_graph
from orchestrator.ports import REPO_ROOT, LocalPorts

USAGE = """usage:
  python -m orchestrator start <project> <feature-slug> "<request>"
  python -m orchestrator resume <thread> accept|rework [comment]
  python -m orchestrator resume <thread> answer "<text>"
  python -m orchestrator retry <thread>
  python -m orchestrator status <thread>"""


# How each reply word is typed.
FORMS = {"accept": "accept", "rework": "rework [comment]", "answer": 'answer "<text>"'}
# The keys of a node's update that go into the log.
TRACED = ("status", "reason", "current", "branch", "attempts", "paths", "mutation_score", "next",
          "pr")

log = logging.getLogger("orchestrator.cli")  # not __name__: it is "__main__" under -m


@contextmanager
def open_graph(ports):
    runs = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    runs.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(runs / "orchestrator.sqlite")) as saver:
        yield build_graph(ports, saver)


def matches_usage(args):
    """Whether args are one of the forms in USAGE."""
    match args:
        case ["start", _, _, _]:
            required = args[1:]
        case ["resume", thread, "accept"] | ["resume", thread, "rework", *_]:
            required = [thread]
        case ["resume", thread, "answer", text]:
            required = [thread, text]
        case ["retry" | "status", thread]:
            required = [thread]
        case _:
            return False
    return all(word.strip() for word in required)


def refusal(command, thread, snapshot, reply):
    """Why `resume` or `retry` can't act on this thread, or None."""
    if not snapshot.next:
        return f"thread {thread}: nothing to {command} (unknown or finished thread)"
    if command == "resume" and not snapshot.interrupts:
        return (f"thread {thread}: nothing waits for a reply, the last step did not finish. "
                f"Run: python -m orchestrator retry {thread}")
    if command == "resume":
        gate = snapshot.interrupts[0].value["gate"]
        allowed = snapshot.interrupts[0].value["takes"]
        if reply[0] not in allowed:
            forms = " | ".join(FORMS[name] for name in allowed)
            return f"thread {thread}: gate {gate} takes only {forms}. Nothing changed."
    if command == "retry" and snapshot.interrupts and not any(t.error for t in snapshot.tasks):
        return f"thread {thread}: nothing failed, it waits for you. Use resume (see status)"
    return None


def trace(event):
    """Log one event of `graph.stream(..., stream_mode="tasks")`: a node starting or ending."""
    name = event["name"]
    if "result" not in event:
        log.info("node %s start", name)
    elif event["interrupts"]:
        waiting = event["interrupts"][0]["value"]
        log.info("node %s waits gate=%s task=%s", name, waiting["gate"], waiting["task"])
        if "questions" in waiting:
            log.debug("questions=%s", logs.one_line(waiting["questions"]))
    elif event["error"]:
        log.info("node %s failed", name)  # logs.to_files writes the traceback
    else:
        update = {key: value for key, value in event["result"].items() if key in TRACED}
        report = event["result"].get("report") or {}
        if "offending_paths" in report:  # a path check rejected; [] means nothing was written
            update["offending_paths"] = report["offending_paths"]  # never the whole report
        log.info("node %s done %s", name, update)


def main(argv=None, ports=None):
    args = sys.argv[1:] if argv is None else argv
    if not matches_usage(args):
        print(USAGE, file=sys.stderr)
        return 2
    thread = uuid.uuid4().hex[:8] if args[0] == "start" else args[1]
    with logs.to_files(thread), open_graph(ports or LocalPorts()) as graph:
        return execute(args, thread, graph)


def execute(args, thread, graph):
    log.info("command=%s", args[0])
    if args[0] == "start":
        project, feature, request = args[1:4]
        start = {"project": str(Path(project).resolve()), "feature": feature, "request": request}
        log.info("project=%s feature=%s", start["project"], feature)
        log.debug("request=%s", logs.one_line(request))
    config = {"configurable": {"thread_id": thread}}
    if args[0] != "status":
        if args[0] == "start":
            step = start
        else:
            problem = refusal(args[0], thread, graph.get_state(config), args[2:])
            if problem:
                log.warning("refused: %s", problem)
                print(problem, file=sys.stderr)
                return 2
            if args[0] == "resume":
                log.info("reply=%s", args[2])
            if args[0] == "resume" and any(t.error for t in graph.get_state(config).tasks):
                # LangGraph would give the failed stage its old reply again: fork the
                # checkpoint without it, so this reply is the one applied.
                graph.update_state(config, None, as_node="__copy__")
                for event in graph.stream(None, config, stream_mode="tasks"):
                    trace(event)  # the gate asks again, so a new failure keeps it waiting
            if args[0] == "retry":
                step = None  # LangGraph: run the pending node again from the saved state
            elif args[2] == "answer":
                step = Command(resume={"answer": args[3]})
            else:
                step = Command(resume={"decision": args[2], "comment": " ".join(args[3:])})
            if args[0] == "resume":
                log.debug("resume=%s", logs.one_line(step.resume))  # the comment or answer
        try:
            for event in graph.stream(step, config, stream_mode="tasks"):
                trace(event)
        except Exception:
            print(f"thread {thread} failed; the state is saved. Fix the cause, then run: "
                  f"python -m orchestrator retry {thread}", file=sys.stderr)
            raise
    snapshot = graph.get_state(config)
    if args[0] == "status" and snapshot.created_at is None:  # no checkpoint was ever saved
        print(f"thread {thread}: not found", file=sys.stderr)
        return 2
    pending = [i.value for i in snapshot.interrupts]
    status = snapshot.values.get("status", "running")
    log.info("result status=%s gate=%s", status, pending[0]["gate"] if pending else None)
    print(json.dumps({"thread": thread,
                      "status": status,
                      "reason": snapshot.values.get("reason"),
                      "interrupt": pending[0] if pending else None}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
