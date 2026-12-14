import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("graph_mutation",
                                               REPO / "scripts" / "graph_mutation.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)


class FakePorts:
    def __init__(self, score, survivors=()):
        self.score, self.survivors, self.asked = score, list(survivors), []

    def mutation_score(self, project, task):
        self.asked.append((project, task))
        return self.score

    def surviving_mutants(self, project, task):
        self.asked.append((project, task))
        return self.survivors


def test_gate_asks_mutmut_for_graph_py_of_this_repo():
    ports = FakePorts(1.0)
    gate.main(ports)
    task = {"id": "graph", "sources": ["application/graph.py"]}
    assert ports.asked == [(str(REPO), task)] * 2


def test_gate_fails_below_the_factory_threshold_and_prints_survivors(capsys):
    survivor = {"name": "application.graph.x_attempt__mutmut_1", "fragment": "- a\n+ b"}
    assert gate.main(FakePorts(0.799, [survivor])) == 1
    out = capsys.readouterr().out
    assert survivor["name"] in out and survivor["fragment"] in out
    assert "79.9%" in out and "minimum 80%" in out


def test_gate_passes_at_exactly_the_threshold():
    assert gate.main(FakePorts(0.8)) == 0


def test_gate_runs_the_factorys_own_mutmut_not_the_container(monkeypatch):
    ports = FakePorts(1.0)
    monkeypatch.setattr(gate, "FactoryMutation", lambda: ports)
    assert gate.main() == 0 and ports.asked
