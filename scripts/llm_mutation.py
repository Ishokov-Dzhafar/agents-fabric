"""Mutation score of the LLM modules, using the factory's formula and threshold."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from orchestrator.application.graph import MUTATION_MIN  # noqa: E402
from orchestrator.infrastructure.local_ports import LocalPorts  # noqa: E402

TASK = {"id": "llm", "sources": ["orchestrator/application/agent.py",
        "orchestrator/infrastructure/llm/__init__.py",
        "orchestrator/infrastructure/llm/claude.py",
        "orchestrator/infrastructure/llm/context.py", "orchestrator/infrastructure/process.py"]}


def main(ports=None):
    ports = ports or LocalPorts()
    score = ports.mutation_score(str(ROOT), TASK)
    for mutant in ports.surviving_mutants(str(ROOT), TASK):
        print(f"--- {mutant['name']}\n{mutant['diff']}")
    print(f"mutation score of LLM modules: {score:.1%} (minimum {MUTATION_MIN:.0%})")
    return 0 if score >= MUTATION_MIN else 1


if __name__ == "__main__":
    sys.exit(main())
