"""Mutation score of application/graph.py, with the factory's own formula and threshold."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from orchestrator.application.graph import MUTATION_MIN  # noqa: E402
from orchestrator.infrastructure.local_ports import LocalPorts  # noqa: E402

TASK = {"id": "graph", "sources": ["orchestrator/application/graph.py"]}


def main(ports=None):
    ports = ports or LocalPorts()
    score = ports.mutation_score(str(ROOT), TASK)  # mutmut runs once, in a temp copy
    for mutant in ports.surviving_mutants(str(ROOT), TASK):
        print(f"--- {mutant['name']}\n{mutant['diff']}")
    print(f"mutation score of orchestrator/application/graph.py: {score:.1%} "
          f"(minimum {MUTATION_MIN:.0%})")
    return 0 if score >= MUTATION_MIN else 1


if __name__ == "__main__":
    sys.exit(main())
