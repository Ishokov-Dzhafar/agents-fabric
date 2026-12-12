"""Mutation score of the LLM modules, using the factory's formula and threshold."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from application.graph import MUTATION_MIN  # noqa: E402
from scripts.factory_mutation import FactoryMutation  # noqa: E402

TASK = {"id": "llm", "sources": ["application/agent.py",
        "infrastructure/llm/__init__.py", "infrastructure/llm/adapter.py",
        "infrastructure/llm/anthropic_messages.py", "infrastructure/llm/api_reviewer.py",
        "infrastructure/llm/api_roles.py",
        "infrastructure/llm/claude.py", "infrastructure/llm/codex.py",
        "infrastructure/llm/config.py", "infrastructure/llm/context.py",
        "infrastructure/llm/errors.py", "infrastructure/llm/gemini_api.py",
        "infrastructure/llm/openai_chat.py",
        "infrastructure/llm/operation.py", "infrastructure/llm/qualification.py",
        "infrastructure/llm/review_reply.py", "infrastructure/llm/review_tools.py",
        "infrastructure/llm/session.py", "infrastructure/llm/transport.py",
        "infrastructure/llm/wire.py", "infrastructure/process.py"]}


def main(ports=None):
    ports = ports or FactoryMutation()
    score = ports.mutation_score(str(ROOT), TASK)
    for mutant in ports.surviving_mutants(str(ROOT), TASK):
        print(f"--- {mutant['name']}\n{mutant['fragment']}")
    print(f"mutation score of LLM modules: {score:.1%} (minimum {MUTATION_MIN:.0%})")
    return 0 if score >= MUTATION_MIN else 1


if __name__ == "__main__":
    sys.exit(main())
