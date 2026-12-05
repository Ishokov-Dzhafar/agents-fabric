import json
import os
from types import SimpleNamespace

import pytest

from orchestrator.infrastructure import local_ports as ports
from orchestrator.infrastructure.local_ports import LocalPorts

CONFIG = '[tool.mutmut]\nsource_paths = ["app/"]\npytest_add_cli_args_test_selection = ["tests/"]\n'
TASK = {"id": "001", "path": "tasks/001-x.md",
        "sources": ["app/api/routes/tasks.py", "tests/test_tasks.py", "README.md"]}
RESULTS = ("    app.api.routes.tasks.x_get__mutmut_1: survived\n"
           "    app.api.routes.tasks.x_get__mutmut_2: killed\n"
           "    app.api.routes.tasks.x_add__mutmut_1: no tests\n")


def make_project(tmp_path, pyproject=CONFIG):
    project = tmp_path / "project"
    (project / "app" / "api" / "routes").mkdir(parents=True)
    (project / "app" / "api" / "routes" / "tasks.py").write_text("x = 1\n")
    (project / "mutants").mkdir()
    (project / "mutants" / "old.txt").write_text("stale")
    if pyproject is not None:
        (project / "pyproject.toml").write_text(pyproject)
    return project


class FakeMutmut:
    def __init__(self, stats=None, installed=True, results=RESULTS, stats_text=None,
                 run_code=0, run_error=""):
        self.stats, self.installed, self.results = stats, installed, results
        self.run_code, self.run_error = run_code, run_error
        self.stats_text = stats_text
        self.calls = []

    def __call__(self, cmd, cwd=None, check=True, timeout=None):
        self.calls.append((cmd, cwd, timeout))
        if cmd[1:3] == ["-c", "import mutmut"]:
            return SimpleNamespace(returncode=0 if self.installed else 1, stdout="")
        sub = cmd[3]
        if sub == "export-cicd-stats":
            if self.stats_text is not None or self.stats is not None:
                out = os.path.join(cwd, "mutants")
                os.makedirs(out, exist_ok=True)
                with open(os.path.join(out, "mutmut-cicd-stats.json"), "w") as f:
                    f.write(self.stats_text or json.dumps(self.stats))
        stdout = {"results": self.results, "show": "- x = 1\n+ x = 2\n"}.get(sub, "")
        failed = sub == "run"
        return SimpleNamespace(returncode=self.run_code if failed else 0, stdout=stdout,
                               stderr=self.run_error if failed else "")

    def mutmut(self, *sub):
        return [c for c in self.calls if c[0][1:3] == ["-m", "mutmut"] and c[0][3] == sub[0]]


def stats(**kw):
    base = dict(killed=0, survived=0, total=0, no_tests=0, skipped=0, suspicious=0, timeout=0)
    return {**base, **kw}


@pytest.fixture
def fake(monkeypatch):
    def install(**kw):
        runner = FakeMutmut(**kw)
        monkeypatch.setattr(ports, "run", runner)
        return runner
    return install


def test_score_scoped_total_is_ignored(tmp_path, fake):
    fake(stats=stats(killed=7, survived=4, no_tests=1, total=200))
    score = LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)
    assert score == pytest.approx(7 / 12)


def test_score_counts_timeout_suspicious_and_no_tests_against(tmp_path, fake):
    fake(stats=stats(killed=6, survived=1, timeout=1, suspicious=1, no_tests=1, skipped=5))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == pytest.approx(0.6)


def test_nothing_run_scores_one(tmp_path, fake):
    fake(stats=stats(total=50))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == 1.0


def test_failed_mutmut_run_raises_instead_of_scoring_one(tmp_path, fake):
    fake(stats=stats(total=50), run_code=1,
         run_error="failed to collect stats. runner returned 1")
    with pytest.raises(RuntimeError, match="failed to collect stats"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_no_mutant_in_the_changed_sources_still_scores_one(tmp_path, fake):
    fake(stats=stats(total=50), run_code=1,
         run_error="AssertionError: Filtered for specific mutants, but nothing matches")
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == 1.0


def test_no_changed_source_files_scores_one_without_running_mutmut(tmp_path, fake):
    runner = fake(stats=stats(killed=1))
    task = {**TASK, "sources": ["tests/test_a.py", "README.md", "other/x.py"]}
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), task) == 1.0
    assert runner.calls == []


def test_runs_in_a_copy_with_globs_and_timeout(tmp_path, fake):
    runner = fake(stats=stats(killed=1))
    project = make_project(tmp_path)
    LocalPorts().mutation_score(str(project), TASK)
    run_cmd, cwd, timeout = runner.mutmut("run")[0]
    assert run_cmd[-1] == "app.api.routes.tasks.*"
    assert run_cmd[:3] == [run_cmd[0], "-m", "mutmut"]
    assert cwd != str(project) and timeout
    assert not (project / "mutants" / "mutmut-cicd-stats.json").exists()
    assert (project / "mutants" / "old.txt").exists()


def test_package_init_and_several_files_become_globs(tmp_path, fake):
    runner = fake(stats=stats(killed=1))
    task = {**TASK, "sources": ["app/models/__init__.py", "app/db/store.py", "app/b.py"]}
    LocalPorts().mutation_score(str(make_project(tmp_path)), task)
    assert runner.mutmut("run")[0][0][4:] == ["app.models.*", "app.db.store.*", "app.b.*"]


@pytest.mark.parametrize("configured, outside", [
    ("app", "app_extra.py"), ("app/", "app_extra.py"), ("./app", "app_extra.py"),
    ("app/api/routes/tasks.py", "app/api/routes/tasks.py_extra.py"),
])
def test_source_paths_match_whole_paths(tmp_path, fake, configured, outside):
    runner = fake(stats=stats(killed=1))
    project = make_project(tmp_path, CONFIG.replace('"app/"', f'"{configured}"'))
    task = {**TASK, "sources": ["app/api/routes/tasks.py", outside]}
    LocalPorts().mutation_score(str(project), task)
    assert runner.mutmut("run")[0][0][4:] == ["app.api.routes.tasks.*"]


def test_missing_mutmut_config_raises(tmp_path, fake):
    fake(stats=stats())
    with pytest.raises(RuntimeError, match=r"\[tool.mutmut\]"):
        LocalPorts().mutation_score(str(make_project(tmp_path, "[project]\n")), TASK)
    with pytest.raises(RuntimeError, match=r"\[tool.mutmut\]"):
        LocalPorts().mutation_score(str(make_project(tmp_path / "n", None)), TASK)


def test_mutmut_not_installed_raises(tmp_path, fake):
    fake(installed=False)
    with pytest.raises(RuntimeError, match="mutmut"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_unparsable_stats_raise_clear_error(tmp_path, fake):
    fake(stats_text="not json")
    with pytest.raises(RuntimeError, match="mutmut"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_missing_stats_file_raises(tmp_path, fake):
    fake()
    with pytest.raises(RuntimeError, match="mutmut"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_survivors_from_results_and_show(tmp_path, fake):
    runner = fake(stats=stats(killed=1, survived=1, no_tests=1))
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)), TASK)
    assert survivors == [
        {"name": "app.api.routes.tasks.x_get__mutmut_1", "diff": "- x = 1\n+ x = 2\n"},
        {"name": "app.api.routes.tasks.x_add__mutmut_1", "diff": "- x = 1\n+ x = 2\n"},
    ]
    assert runner.mutmut("results")[0][0][4:] == ["--all", "true"]
    assert len(runner.mutmut("run")) == 1


@pytest.mark.skipif(not os.environ.get("FACTORY_MUTMUT_PROJECT"),
                    reason="set FACTORY_MUTMUT_PROJECT to a project with mutmut installed")
def test_real_mutmut_on_a_project():
    project = os.environ["FACTORY_MUTMUT_PROJECT"]
    task = {"id": "001", "path": "t.md",
            "sources": os.environ.get("FACTORY_MUTMUT_SOURCES", "app/api/routes/tasks.py").split()}
    score = LocalPorts().mutation_score(project, task)
    print(f"mutation score: {score}")
    assert 0.0 <= score <= 1.0
    assert isinstance(LocalPorts().surviving_mutants(project, task), list)


def test_segfault_and_interrupted_count_against_the_score(tmp_path, fake):
    fake(stats=stats(killed=6, survived=1, segfault=2, check_was_interrupted_by_user=1))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == pytest.approx(0.6)


@pytest.mark.parametrize("status", ["segfault", "check_was_interrupted_by_user"])
def test_a_run_that_only_crashes_scores_zero(tmp_path, fake, status):
    fake(stats=stats(**{status: 5}))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == 0.0


@pytest.mark.parametrize("status,line", [("segfault", "segfault"), (
    "check_was_interrupted_by_user", "check was interrupted by user")])
def test_crashed_mutants_are_listed_as_survivors(tmp_path, fake, status, line):
    fake(stats=stats(killed=1, **{status: 1}),
         results=f"    app.api.routes.tasks.x_get__mutmut_1: {line}\n"
                 "    app.api.routes.tasks.x_get__mutmut_2: killed\n")
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)), TASK)
    assert [s["name"] for s in survivors] == ["app.api.routes.tasks.x_get__mutmut_1"]
