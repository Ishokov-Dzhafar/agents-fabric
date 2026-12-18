"""Repository retrieval commands, independent of factory role execution."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from application.agent import AgentError
from domain.retrieval import RetrievalError
from infrastructure.llm import config as llm_config
from infrastructure.retrieval.ollama import OllamaEmbedder
from infrastructure.retrieval.project import reindex

USAGE = """usage:
  python -m orchestrator retrieval index <project>"""


def main(args: list[str], embedder=None) -> int:
    if len(args) != 2 or args[0] != "index":
        print(USAGE, file=sys.stderr)
        return 2
    project = Path(args[1])
    if not project.is_dir():
        print("not a directory", file=sys.stderr)
        return 2
    try:
        llm_config.load_policy(project)
        report = reindex(project, OllamaEmbedder() if embedder is None else embedder)
    except AgentError as error:
        print(error, file=sys.stderr)
        return 2
    except RetrievalError as error:
        print(f"retrieval failed: {error.code}", file=sys.stderr)
        return 2
    print(json.dumps({"status": "indexed", **asdict(report)}))
    return 0
