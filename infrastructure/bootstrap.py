"""Wiring of the application: the real ports and the graph with its SQLite checkpoints."""
import os
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from application.agent import AgentError, ErrorCategory
from application.graph import build_graph
from infrastructure.local_ports import LocalPorts
from infrastructure.paths import REPO_ROOT

ADAPTERS = ("claude",)  # the providers that have an AgentPort implementation


@contextmanager
def checkpoints():
    """The SQLite checkpoint saver, .runs/orchestrator.sqlite."""
    runs = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    runs.mkdir(parents=True, exist_ok=True)
    with SqliteSaver.from_conn_string(str(runs / "orchestrator.sqlite")) as saver:
        yield saver


@contextmanager
def open_graph(ports=None):
    """The graph on `ports` (default: LocalPorts), its state in .runs/orchestrator.sqlite."""
    ports = ports or LocalPorts()
    with checkpoints() as saver:
        yield build_graph(ports, saver)


def saved_state(thread):
    """The saved state of a thread; empty for an unknown one. No port is built or used."""
    with checkpoints() as saver:
        return build_graph(None, saver).get_state({"configurable": {"thread_id": thread}}).values


def check_adapter(provider):
    """Raise unless the provider has an AgentPort implementation."""
    if provider not in ADAPTERS:
        raise AgentError(f"no adapter for provider {provider!r} yet",
                         category=ErrorCategory.UNAVAILABLE)


def local_ports(profile=None):
    """The real ports for the run profile of a `start`, or the defaults without one. Only
    providers with an adapter are served."""
    if profile is None:
        return LocalPorts()
    check_adapter(profile.provider)
    return LocalPorts(profile=profile)
