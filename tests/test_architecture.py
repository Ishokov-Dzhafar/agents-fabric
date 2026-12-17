"""The layers (top-level packages) and the import rules (ADR 0001)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from application import ports as application_ports
from infrastructure import bootstrap, logs, paths, workspace
from infrastructure import local_ports as ports
from infrastructure.llm import context
from orchestrator import __main__ as cli

REPO = Path(__file__).resolve().parent.parent


def copy_code(tmp_path, path=None, line=""):
    """A copy of the code in `tmp_path`, with `line` appended to `path`."""
    for package in ("domain", "application", "infrastructure", "orchestrator"):
        shutil.copytree(REPO / package, tmp_path / package,
                        ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "scripts").mkdir()
    shutil.copy(REPO / "scripts" / "import_contracts.py", tmp_path / "scripts")
    shutil.copy(REPO / "pyproject.toml", tmp_path)
    if path:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        with open(tmp_path / path, "a") as module:
            module.write(f"\n{line}\n")


LINT = [Path(sys.executable).parent / "lint-imports", "--no-cache"]


def lint_copy(tmp_path, path=None, line=""):
    """Run the import contracts on a copy of the code, with `line` appended to `path`."""
    copy_code(tmp_path, path, line)
    return subprocess.run(LINT, cwd=tmp_path, capture_output=True, text=True)


def test_closed_packages_looks_at_the_repo_of_the_contract_not_the_working_directory(tmp_path):
    repo, elsewhere = tmp_path / "repo", tmp_path / "elsewhere"
    elsewhere.mkdir()
    repo.mkdir()
    copy_code(repo, "newlayer/__init__.py")
    result = subprocess.run([*LINT, str(repo / "pyproject.toml")], cwd=elsewhere,
                            capture_output=True, text=True,
                            env=dict(os.environ, PYTHONPATH=str(repo)))
    assert result.returncode != 0
    assert f"{CLOSED} BROKEN" in result.stdout and "- newlayer" in result.stdout


def test_the_current_code_keeps_the_import_contracts(tmp_path):
    result = lint_copy(tmp_path)
    assert result.returncode == 0, result.stdout


STDLIB = "domain imports only the standard library and itself"
DOMAIN_DB = "domain has no database drivers"
DOMAIN_AI = "domain has no LangGraph, MCP or LLM SDKs"
APPLICATION_AI = "application has no MCP or LLM SDKs"
ENTRY = "layers do not import the entry points"
CLOSED = "the repository root holds only the layers and the entry points"
SCRIPTS = "layers do not import scripts"
DIRECTION = "infrastructure, then application, then domain"


@pytest.mark.parametrize("layer,line,imported,rules", [
    ("domain", "import sqlite3", "sqlite3", [DOMAIN_DB]),
    ("domain", "import psycopg", "psycopg", [STDLIB, DOMAIN_DB]),
    ("domain", "import pgvector", "pgvector", [STDLIB, DOMAIN_DB]),
    ("domain", "import openai", "openai", [STDLIB, DOMAIN_AI]),
    ("domain", "import pytest", "pytest", [STDLIB]),
    ("domain", "def late():\n    import hypothesis", "hypothesis", [STDLIB]),
    ("domain", "from orchestrator import make_tests_server", "orchestrator.make_tests_server",
     [STDLIB, ENTRY]),
    ("domain", "from application import agent", "application.agent",
     [STDLIB]),
    ("domain", "import langgraph.graph", "langgraph", [STDLIB, DOMAIN_AI]),
    ("domain", "import mcp", "mcp", [STDLIB, DOMAIN_AI]),
    ("domain", "import anthropic", "anthropic", [STDLIB, DOMAIN_AI]),
    ("application", "import mcp", "mcp", [APPLICATION_AI]),
    ("application", "import openai", "openai", [APPLICATION_AI]),
    ("application", "from orchestrator import make_tests_server",
     "orchestrator.make_tests_server", [ENTRY]),
    ("application", "from infrastructure import logs", "infrastructure.logs", [DIRECTION]),
    ("domain", "import infrastructure.paths", "infrastructure.paths", [STDLIB, DIRECTION]),
    ("infrastructure", "from orchestrator import __main__", "orchestrator.__main__", [ENTRY]),
    ("domain", "import scripts.tool", "scripts", [STDLIB, SCRIPTS]),
    ("application", "from scripts import make_tests", "scripts", [SCRIPTS]),
    ("infrastructure", "def late():\n    import scripts.step0_selftest", "scripts", [SCRIPTS]),
])
def test_a_forbidden_import_fails_and_names_the_module_and_rule(tmp_path, layer, line, imported,
                                                                rules):
    result = lint_copy(tmp_path, f"{layer}/__init__.py", line)
    assert result.returncode != 0
    assert imported in result.stdout and f"{layer}" in result.stdout
    for rule in rules:
        assert f"{rule} BROKEN" in result.stdout


@pytest.mark.parametrize("path,name", [
    ("newlayer/__init__.py", "newlayer"), ("newmodule.py", "newmodule"),
    ("orchestrator/new.py", "orchestrator/new"),
    ("orchestrator/new/__init__.py", "orchestrator/new"),
    ("nopkg/mod.py", "nopkg"), ("nopkg/sub/deep/mod.py", "nopkg"),
])
def test_a_package_outside_the_layers_and_entry_points_is_forbidden(tmp_path, path, name):
    result = lint_copy(tmp_path, path)
    assert result.returncode != 0
    assert f"{CLOSED} BROKEN" in result.stdout
    assert f"- {name}" in result.stdout


def ruff(path, source):
    return subprocess.run([Path(sys.executable).parent / "ruff", "check", "--no-cache",
                           "--stdin-filename", path, "-"],
                          cwd=REPO, input=source, capture_output=True, text=True)


@pytest.mark.parametrize("layer", ["domain", "application"])
@pytest.mark.parametrize("source", ["import importlib\n", "import importlib.util\n",
                                    "from importlib import import_module\n"])
def test_inner_layers_may_not_import_importlib(layer, source):
    result = ruff(f"{layer}/new.py", source)
    assert result.returncode == 1 and "TID251" in result.stdout, result.stdout
    assert f"{layer}/new.py" in result.stdout


@pytest.mark.parametrize("path", ["orchestrator/make_tests_server.py", "infrastructure/new.py",
                                  "scripts/new.py", "tests/new.py"])
def test_importlib_is_allowed_outside_the_inner_layers(path):
    result = ruff(path, "import importlib\n\nprint(importlib)\n")
    assert result.returncode == 0, result.stdout


def test_ports_is_declared_in_application():
    assert application_ports.Ports.__module__ == "application.ports"
    assert ports.Ports is application_ports.Ports


def test_there_is_one_repo_root():
    assert paths.REPO_ROOT == REPO
    assert workspace.REPO_ROOT is paths.REPO_ROOT is context.REPO_ROOT


def test_default_log_folder_is_in_the_repo(monkeypatch):
    monkeypatch.delenv("FACTORY_LOGS_DIR", raising=False)
    assert logs.folder() == REPO / "logs"


def test_make_tests_is_found_from_the_repo_root():
    assert ports.MAKE_TESTS == REPO / "scripts" / "make_tests.py"


def test_the_entry_point_leaves_the_wiring_to_bootstrap(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(tmp_path / "logs"))
    built = []
    monkeypatch.setattr(bootstrap, "LocalPorts", lambda: built.append(True) or object())
    assert cli.main(["status", "unknown"]) == 2
    assert built == [True]
    assert cli.open_graph is bootstrap.open_graph
    assert not hasattr(cli, "SqliteSaver") and not hasattr(cli, "LocalPorts")
