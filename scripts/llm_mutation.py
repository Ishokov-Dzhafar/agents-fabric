"""Mutation score of the LLM modules, using the factory's formula and threshold."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from orchestrator.graph import MUTATION_MIN  # noqa: E402
from orchestrator.ports import LocalPorts  # noqa: E402

TASK = {"id": "llm", "sources": ["orchestrator/application/__init__.py",
        "orchestrator/application/agent.py", "orchestrator/llm/__init__.py",
        "orchestrator/llm/claude.py", "orchestrator/llm/context.py", "orchestrator/process.py"]}


def main(ports=None):
    ports = ports or LocalPorts()
    score = ports.mutation_score(str(ROOT), TASK)
    for mutant in ports.surviving_mutants(str(ROOT), TASK):
        print(f"--- {mutant['name']}\n{mutant['diff']}")
    print(f"mutation score of LLM modules: {score:.1%} (minimum {MUTATION_MIN:.0%})")
    return 0 if score >= MUTATION_MIN else 1


if __name__ == "__main__":
    sys.exit(main())
