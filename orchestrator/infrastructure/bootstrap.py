"""Wiring of the application: the real ports and the graph with its SQLite checkpoints."""
import os
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from orchestrator.application.graph import build_graph
from orchestrator.infrastructure.local_ports import LocalPorts
from orchestrator.infrastructure.paths import REPO_ROOT


@contextmanager
def open_graph(ports=None):
    """The graph on `ports` (default: LocalPorts), its state in .runs/orchestrator.sqlite."""
    ports = ports or LocalPorts()
    runs = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    runs.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(runs / "orchestrator.sqlite")) as saver:
        yield build_graph(ports, saver)
