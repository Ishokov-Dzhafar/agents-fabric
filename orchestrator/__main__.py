"""CLI: python -m orchestrator start|resume|status. State lives in .runs/orchestrator.sqlite."""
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
  python -m orchestrator status <thread>"""


def open_graph(ports):
    runs = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    runs.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(runs / "orchestrator.sqlite", check_same_thread=False)
    return build_graph(ports, SqliteSaver(conn))


def main(argv=None, ports=None):
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("start", "resume", "status") or len(args) < 2:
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
    if args[0] == "start":
        graph.invoke(start, config)
    elif args[0] == "resume":
        if args[2] == "answer":
            reply = {"answer": args[3]}
        else:
            reply = {"decision": args[2], "comment": " ".join(args[3:])}
        graph.invoke(Command(resume=reply), config)
    snapshot = graph.get_state(config)
    pending = [i.value for i in snapshot.interrupts]
    print(json.dumps({"thread": thread,
                      "status": snapshot.values.get("status", "running"),
                      "reason": snapshot.values.get("reason"),
                      "interrupt": pending[0] if pending else None}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
