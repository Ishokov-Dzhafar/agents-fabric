"""One definition of the run id pattern and the runs dir: `infrastructure/run_dirs.py`.

`claude.py` keeps its own fallback (a fresh uuid for an invalid id) and `local_ports.py` its own
(no deprecations for an invalid id); both share only `RUN_ID` and `runs_dir()`.
"""
import os
import re
from pathlib import Path

import pytest

from infrastructure import local_ports, run_dirs
from infrastructure.llm import claude, role_tools_mcp
from infrastructure.llm.context import REPO_ROOT

PATTERN = r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}"


def test_run_id_is_the_exact_pattern():
    assert run_dirs.RUN_ID == re.compile(PATTERN)
    assert run_dirs.RUN_ID.pattern == PATTERN


@pytest.mark.parametrize("value", ["a", "0", "run-1", "Run_1.x", "a" * 128, "9" + "-._" * 40])
def test_valid_run_ids(value):
    assert run_dirs.RUN_ID.fullmatch(value)


@pytest.mark.parametrize("value", ["", "a" * 129, ".a", "-a", "_a", "a/b", "a\\b", "../a",
                                   "a\n", "\na", "a b", "a\x00"])
def test_invalid_run_ids(value):
    assert not run_dirs.RUN_ID.fullmatch(value)


def test_runs_dir_from_the_environment(tmp_path):
    assert run_dirs.runs_dir({"FACTORY_RUNS_DIR": str(tmp_path / "r")}) == str(tmp_path / "r")


@pytest.mark.parametrize("env", [{}, {"FACTORY_RUNS_DIR": ""}])
def test_runs_dir_default_is_the_repo_runs_folder(env):
    assert run_dirs.runs_dir(env) == os.path.abspath(REPO_ROOT / ".runs")


def test_runs_dir_relative_becomes_absolute():
    got = run_dirs.runs_dir({"FACTORY_RUNS_DIR": "some/where"})
    assert isinstance(got, str)
    assert got == os.path.abspath("some/where") and os.path.isabs(got)


def test_runs_dir_reads_the_process_environment_by_default(monkeypatch, tmp_path):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path))
    assert run_dirs.runs_dir() == str(tmp_path)
    monkeypatch.delenv("FACTORY_RUNS_DIR")
    assert run_dirs.runs_dir() == os.path.abspath(REPO_ROOT / ".runs")


def test_callers_share_the_one_pattern():
    assert claude.RUN_ID is run_dirs.RUN_ID
    assert local_ports.RUN_ID is run_dirs.RUN_ID
    assert role_tools_mcp.RUN_ID is run_dirs.RUN_ID


def test_callers_do_not_define_their_own_pattern():
    for module in (claude, local_ports):
        assert "A-Za-z0-9._-" not in Path(module.__file__).read_text()


def test_claude_keeps_a_valid_run_id_and_replaces_an_invalid_one(monkeypatch):
    monkeypatch.setenv("FACTORY_RUN_ID", "run-7")
    assert claude.run_id() == "run-7"
    monkeypatch.setenv("FACTORY_RUN_ID", "../x")
    fresh = claude.run_id()
    assert fresh != "../x" and re.fullmatch(r"[0-9a-f]{8}", fresh)


def test_local_ports_deprecations_ignore_an_invalid_run_id(monkeypatch, tmp_path):
    folder = tmp_path / "runs" / "run-1"
    folder.mkdir(parents=True)
    (folder / "deprecations.jsonl").write_text('{"path": "a.py", "reason": "r"}\n')
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("FACTORY_RUN_ID", "run-1")
    assert local_ports._deprecated_files() == [("a.py", "r")]
    monkeypatch.setenv("FACTORY_RUN_ID", "../run-1")
    assert local_ports._deprecated_files() == []
