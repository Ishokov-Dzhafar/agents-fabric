"""CLI: python -m orchestrator start|resume|retry|status. State: .runs/orchestrator.sqlite."""
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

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


def open_graph(ports):
    runs = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    runs.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(runs / "orchestrator.sqlite", check_same_thread=False)
    return build_graph(ports, SqliteSaver(conn))


def refusal(command, thread, snapshot, reply=()):
    """Why `resume` or `retry` can't act on this thread, or None."""
    if not snapshot.next:
        return f"thread {thread}: nothing to {command} (unknown or finished thread)"
    if command == "resume" and not snapshot.interrupts:
        return (f"thread {thread}: nothing waits for a reply, the last step did not finish. "
                f"Run: python -m orchestrator retry {thread}")
    if command == "resume":
        gate = snapshot.interrupts[0].value["gate"]
        allowed = {"questions": ("answer",), "merge": ("accept",)}.get(gate, ("accept", "rework"))
        word, rest = (reply[0], reply[1:]) if reply else (None, [])
        complete = {"accept": not rest, "rework": True,
                    "answer": len(rest) == 1 and rest[0].strip()}
        if word not in allowed or not complete[word]:
            forms = " | ".join(FORMS[name] for name in allowed)
            return f"thread {thread}: gate {gate} takes only {forms}. Nothing changed."
    if command == "retry" and snapshot.interrupts and not any(t.error for t in snapshot.tasks):
        return f"thread {thread}: nothing failed, it waits for you. Use resume (see status)"
    return None


def main(argv=None, ports=None):
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("start", "resume", "retry", "status") or len(args) < 2:
        print(USAGE, file=sys.stderr)
        return 2
    graph = open_graph(ports or LocalPorts())
    if args[0] == "start":
        project, feature, request = args[1:4]
        thread = uuid.uuid4().hex[:8]
        start = {"project": str(Path(project).resolve()), "feature": feature, "request": request}
    else:
        thread = args[1]
    config = {"configurable": {"thread_id": thread}}
    if args[0] != "status":
        if args[0] == "start":
            step = start
        else:
            problem = refusal(args[0], thread, graph.get_state(config), args[2:])
            if problem:
                print(problem, file=sys.stderr)
                return 2
            if args[0] == "retry":
                step = None  # LangGraph: run the pending node again from the saved state
            elif args[2] == "answer":
                step = Command(resume={"answer": args[3]})
            else:
                step = Command(resume={"decision": args[2], "comment": " ".join(args[3:])})
        try:
            graph.invoke(step, config)
        except Exception:
            print(f"thread {thread} failed; the state is saved. Fix the cause, then run: "
                  f"python -m orchestrator retry {thread}", file=sys.stderr)
            raise
    snapshot = graph.get_state(config)
    pending = [i.value for i in snapshot.interrupts]
    print(json.dumps({"thread": thread,
                      "status": snapshot.values.get("status", "running"),
                      "reason": snapshot.values.get("reason"),
                      "interrupt": pending[0] if pending else None}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
