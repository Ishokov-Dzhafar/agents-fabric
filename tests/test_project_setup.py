import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from scripts import graph_mutation, llm_mutation

REPO = Path(__file__).resolve().parent.parent


def test_check_runs_security_alongside_lint_and_coverage():
    result = subprocess.run(["make", "-n", "check"], cwd=REPO, check=True,
                            capture_output=True, text=True)
    assert "ruff check" in result.stdout
    assert "lint-imports" in result.stdout
    assert "pytest --cov=application.graph" in result.stdout
    assert "-m pre_commit run --all-files" in result.stdout


@pytest.mark.parametrize("inherited_bin", [False, True])
def test_install_upgrades_pip_then_installs_project_and_dev_group(tmp_path, inherited_bin):
    tools = tmp_path / "tools"
    tools.mkdir()
    calls = tmp_path / "calls"
    python = tools / "python3"
    python.write_text('#!/bin/sh\n'
                      'printf "python3 %s\\n" "$*" >> "$SETUP_CALLS"\n'
                      'mkdir -p "$3/bin"\n'
                      'cp "$FAKE_PIP" "$3/bin/pip"\n')
    python.chmod(0o755)
    pip = tools / "pip"
    pip.write_text('#!/bin/sh\n'
                   'printf "pip %s\\n" "$*" >> "$SETUP_CALLS"\n')
    pip.chmod(0o755)
    environment = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}",
                   "SETUP_CALLS": str(calls), "FAKE_PIP": str(pip)}
    if inherited_bin:
        environment["MAKEFLAGS"] = f" -- BIN={tmp_path / 'outside'}"
    venv = tmp_path / "venv"
    subprocess.run(["make", "install", f"VENV={venv}", f"BIN={venv / 'bin'}"],
                   cwd=REPO, env=environment, check=True, capture_output=True, text=True)
    assert calls.read_text().splitlines() == [
        f"python3 -m venv {venv}",
        "pip install -U pip",
        "pip install -e . --group dev",
    ]


def test_paths_named_by_the_mutation_and_coverage_gates_exist():
    # A path that matches nothing gives no mutants, which scores 100%.
    mutmut = tomllib.loads((REPO / "pyproject.toml").read_text())["tool"]["mutmut"]
    for pattern in mutmut["only_mutate"]:
        assert list(REPO.glob(pattern)), pattern
    modules = re.findall(r"--cov=(\S+)", (REPO / "Makefile").read_text())
    assert modules
    named = [*mutmut["source_paths"], *mutmut["pytest_add_cli_args_test_selection"],
             *graph_mutation.TASK["sources"], *llm_mutation.TASK["sources"],
             *(module.replace(".", "/") + ".py" for module in modules)]
    assert [path for path in named if not (REPO / path).exists()] == []


def test_every_top_level_package_is_installed_and_copied_for_mutmut():
    # The layers are top-level packages: setuptools must install them (an editable install maps
    # each name) and mutmut's copy must hold them, or their imports fail there.
    config = tomllib.loads((REPO / "pyproject.toml").read_text())
    packages = config["tool"]["importlinter"]["root_packages"]
    includes = config["tool"]["setuptools"]["packages"]["find"]["include"]
    copied = [path.strip("/") for path in config["tool"]["mutmut"]["source_paths"]]
    assert {"domain", "application", "infrastructure", "orchestrator"} <= set(packages)
    for package in packages:
        assert f"{package}*" in includes, package
        assert package in copied, package
        assert (REPO / package / "__init__.py").is_file()


def test_mutmut_copies_the_eval_data_its_selected_tests_read():
    # scripts/role_evals.py loads evals/golden at import, so collection fails in a copy without it.
    mutmut = tomllib.loads((REPO / "pyproject.toml").read_text())["tool"]["mutmut"]
    assert "evals/" in mutmut["also_copy"]


def test_mutmut_selects_the_local_judge_tests():
    # infrastructure/llm/ is mutated as a whole, so unselected tests leave the judges surviving.
    mutmut = tomllib.loads((REPO / "pyproject.toml").read_text())["tool"]["mutmut"]
    selected = mutmut["pytest_add_cli_args_test_selection"]
    assert {"tests/test_lan_judge.py", "tests/test_ollama_judge.py"} <= set(selected)
