"""LocalPorts.mutation_score and surviving_mutants: mutmut runs only in the test container
(e2-plan, task 14). container.run_container is replaced by tests/container_fake.MutationRun, which
writes the report the in-container script would write: nothing here starts mutmut or Docker.
"""
import json
import logging
import os
import subprocess

import container_fake
import pytest

from application.ports import SandboxError
from infrastructure import container, logs
from infrastructure import local_ports as ports
from infrastructure.local_ports import LocalPorts, make_tests

CONFIG = '[tool.mutmut]\nsource_paths = ["app/"]\npytest_add_cli_args_test_selection = ["tests/"]\n'
TASK = {"id": "001", "path": "tasks/001-x.md",
        "sources": ["app/api/routes/tasks.py", "tests/test_tasks.py", "README.md"]}
RESULTS = ("app.api.routes.tasks.x_get__mutmut_1: survived\n"
           "app.api.routes.tasks.x_add__mutmut_1: no tests\n")
DIFFS = {"app.api.routes.tasks.x_get__mutmut_1": "- x = 1\n+ x = 2\n",
         "app.api.routes.tasks.x_add__mutmut_1": "- y = 1\n+ y = 2\n"}


def make_project(tmp_path, pyproject=CONFIG):
    project = tmp_path / "project"
    (project / "app" / "api" / "routes").mkdir(parents=True)
    (project / "app" / "api" / "routes" / "tasks.py").write_text("x = 1\n")
    (project / "tests").mkdir()
    (project / "tests" / "test_tasks.py").write_text("def test_x(): pass\n")
    (project / "mutants").mkdir()
    (project / "mutants" / "old.txt").write_text("stale")
    if pyproject is not None:
        (project / "pyproject.toml").write_text(pyproject)
    return project


def stats(**kw):
    base = dict(killed=0, survived=0, total=0, no_tests=0, skipped=0, suspicious=0, timeout=0)
    return {**base, **kw}


def report(**kw):
    return {"run_code": 0, "no_mutants": False, "stats": stats(), "results": "", "diffs": {}, **kw}


def canned(found, results="", diffs=None):
    """The container of a run whose mutmut found `found` and listed `results`. A survivor without
    an entry in `diffs` gets a small diff."""
    names = [line.strip().rsplit(": ", 1)[0] for line in results.splitlines()]
    shown = {name: "- x = 1\n+ x = 2\n" for name in names} if diffs is None else diffs
    return container_fake.MutationRun(report(stats=found, results=results, diffs=shown))


@pytest.fixture
def fake(monkeypatch):
    def install(found=None, raw=None, timed_out=False, write=None, **fields):
        """The container writes a report with `found` as its stats and `fields` over the rest;
        `raw` bytes are written instead; `timed_out`: the run is cut."""
        content = report(**({"stats": found} if found is not None else {}), **fields)
        run = container_fake.MutationRun(content, raw, timed_out, write)
        monkeypatch.setattr(container, "run_container", run)
        return run
    return install


def test_score_scoped_total_is_ignored(tmp_path, fake):
    fake(stats(killed=7, survived=4, no_tests=1, total=200))
    score = LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)
    assert score == pytest.approx(7 / 12)


def test_score_counts_timeout_suspicious_and_no_tests_against(tmp_path, fake):
    fake(stats(killed=6, survived=1, timeout=1, suspicious=1, no_tests=1, skipped=5))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == pytest.approx(0.6)


def test_nothing_run_in_the_configured_sources_is_a_gap_and_no_score_of_one(tmp_path, fake):
    """Assumption: mutation_score is 0.0 when there is a gap; the graph ignores it then."""
    fake(stats(total=50))
    project = str(make_project(tmp_path))
    assert LocalPorts().mutation_score(project, TASK) < 1.0
    gap = LocalPorts().mutation_gap(project, TASK)
    assert gap["files"] == ["app/api/routes/tasks.py"]
    assert "mutmut ran no mutants" in gap["reason"]
    assert "outside" not in gap["reason"]


def test_failed_mutmut_run_raises_instead_of_scoring_one(tmp_path, fake):
    fake(stats(total=50), run_code=1)
    with pytest.raises(RuntimeError, match="mutmut run failed in the container.*exit code 1"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_no_mutants_reported_by_mutmut_is_a_gap_naming_the_files(tmp_path, fake):
    fake(stats(total=50), run_code=1, no_mutants=True)
    ports_ = LocalPorts()
    project = str(make_project(tmp_path))
    assert ports_.mutation_score(project, TASK) < 1.0
    gap = ports_.mutation_gap(project, TASK)
    assert gap["files"] == ["app/api/routes/tasks.py"]
    assert "mutmut ran no mutants" in gap["reason"]


def test_changed_sources_outside_source_paths_are_a_gap_not_a_silent_one(tmp_path, fake):
    run = fake(stats(killed=1))
    project = make_project(tmp_path)
    (project / "other").mkdir()
    (project / "other" / "x.py").write_text("y = 1\n")
    task = {**TASK, "sources": ["tests/test_a.py", "README.md", "other/x.py"]}
    ports_ = LocalPorts()
    assert ports_.mutation_score(str(project), task) < 1.0
    gap = ports_.mutation_gap(str(project), task)
    assert gap["files"] == ["other/x.py"]
    assert "outside" in gap["reason"] and "source_paths" in gap["reason"]
    assert "other/x.py" in gap["reason"]
    assert run.calls == []


def test_files_outside_source_paths_are_listed_even_when_some_are_inside_but_not_run(
        tmp_path, fake):
    fake(stats(total=3))
    project = make_project(tmp_path)
    (project / "other").mkdir()
    (project / "other" / "x.py").write_text("y = 1\n")
    task = {**TASK, "sources": ["app/api/routes/tasks.py", "other/x.py"]}
    ports_ = LocalPorts()
    ports_.mutation_score(str(project), task)
    gap = ports_.mutation_gap(str(project), task)
    assert set(gap["files"]) == {"app/api/routes/tasks.py", "other/x.py"}


def test_no_changed_source_files_scores_one_has_no_gap_and_starts_no_container(tmp_path, fake):
    run = fake(stats(killed=1))
    task = {**TASK, "sources": ["tests/test_a.py", "README.md"]}
    ports_ = LocalPorts()
    project = str(make_project(tmp_path))
    assert ports_.mutation_score(project, task) == 1.0
    assert ports_.mutation_gap(project, task) is None
    assert run.calls == []


@pytest.mark.parametrize("content", ["", "  \n\n"])
def test_changed_empty_py_files_only_are_no_gap(tmp_path, fake, content):
    fake(stats())
    project = make_project(tmp_path)
    (project / "other").mkdir()
    (project / "other" / "x.py").write_text(content)
    (project / "app" / "api" / "routes" / "tasks.py").write_text(content)
    task = {**TASK, "sources": ["other/x.py", "app/api/routes/tasks.py"]}
    ports_ = LocalPorts()
    ports_.mutation_score(str(project), task)
    assert ports_.mutation_gap(str(project), task) is None


def test_an_empty_py_file_is_not_named_in_the_gap_of_the_others(tmp_path, fake):
    fake(stats())
    project = make_project(tmp_path)
    (project / "app" / "empty.py").write_text("")
    task = {**TASK, "sources": ["app/api/routes/tasks.py", "app/empty.py"]}
    ports_ = LocalPorts()
    ports_.mutation_score(str(project), task)
    assert ports_.mutation_gap(str(project), task)["files"] == ["app/api/routes/tasks.py"]


def test_some_mutants_ran_is_no_gap(tmp_path, fake):
    fake(stats(killed=1, survived=1))
    ports_ = LocalPorts()
    project = str(make_project(tmp_path))
    ports_.mutation_score(project, TASK)
    assert ports_.mutation_gap(project, TASK) is None


def test_the_gap_reads_the_last_run_without_starting_another_container(tmp_path, fake):
    run = fake(stats(total=5))
    ports_ = LocalPorts()
    project = str(make_project(tmp_path))
    ports_.mutation_score(project, TASK)
    ports_.mutation_gap(project, TASK)
    ports_.mutation_gap(project, TASK)
    assert len(run.calls) == 1


def test_a_survivor_of_the_changed_function_keeps_its_name_and_there_is_no_gap(tmp_path, fake):
    name = "app.api.routes.tasks.x_get__mutmut_1"
    fake(stats(killed=1, survived=1), results=f"{name}: survived\n",
         diffs={name: "- x = 1\n+ x = 2\n"})
    ports_ = LocalPorts()
    project = str(make_project(tmp_path))
    assert [s["name"] for s in ports_.surviving_mutants(project, TASK)] == [name]
    assert ports_.mutation_gap(project, TASK) is None


def test_mutmut_runs_in_the_container_with_the_globs_and_the_30_minute_cap(tmp_path, fake):
    run = fake(stats(killed=1))
    project = make_project(tmp_path)
    LocalPorts().mutation_score(str(project), TASK)
    (call,) = run.calls
    assert call.image == container.image_name(str(project))
    assert call.cmd == ["python", "-I", "/tests/mutation_in_container.py",
                        "app.api.routes.tasks.*"]
    assert call.timeout == 30 * 60
    assert "pyproject.toml" in call.app and "app/api/routes/tasks.py" in call.app
    assert not [p for p in call.app if p.startswith("tests/")]
    assert call.tests == ["mutation_in_container.py", "tests/test_tasks.py"]
    assert call.scripts["mutation_in_container.py"].startswith('"""Runs mutmut inside')
    assert not [p for p in call.app + call.tests if p.startswith("mutants/")]
    assert (project / "mutants" / "old.txt").exists()
    assert not (project / "mutants" / "mutmut-cicd-stats.json").exists()


def test_package_init_and_several_files_become_globs(tmp_path, fake):
    run = fake(stats(killed=1))
    task = {**TASK, "sources": ["app/models/__init__.py", "app/db/store.py", "app/b.py"]}
    LocalPorts().mutation_score(str(make_project(tmp_path)), task)
    assert run.calls[0].cmd[3:] == ["app.models.*", "app.db.store.*", "app.b.*"]


@pytest.mark.parametrize("configured, outside", [
    ("app", "app_extra.py"), ("app/", "app_extra.py"), ("./app", "app_extra.py"),
    ("app/api/routes/tasks.py", "app/api/routes/tasks.py_extra.py"),
])
def test_source_paths_match_whole_paths(tmp_path, fake, configured, outside):
    run = fake(stats(killed=1))
    project = make_project(tmp_path, CONFIG.replace('"app/"', f'"{configured}"'))
    task = {**TASK, "sources": ["app/api/routes/tasks.py", outside]}
    LocalPorts().mutation_score(str(project), task)
    assert run.calls[0].cmd[3:] == ["app.api.routes.tasks.*"]


def test_missing_mutmut_config_raises(tmp_path, fake):
    fake(stats())
    with pytest.raises(RuntimeError, match=r"\[tool.mutmut\]"):
        LocalPorts().mutation_score(str(make_project(tmp_path, "[project]\n")), TASK)
    with pytest.raises(RuntimeError, match=r"\[tool.mutmut\]"):
        LocalPorts().mutation_score(str(make_project(tmp_path / "n", None)), TASK)


@pytest.mark.parametrize("found", [None, "not a dict", {"killed": "x"}, {"killed": 1}])
def test_unusable_stats_raise_a_clear_error(tmp_path, fake, found):
    fake(stats=found)
    with pytest.raises(RuntimeError, match="mutmut: could not read the stats"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_a_container_cut_after_the_cap_is_a_failed_mutation_run(tmp_path, fake):
    fake(timed_out=True)
    with pytest.raises(RuntimeError, match="mutmut: timed out after 1800 s"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def symlink_report(out):
    (out / "elsewhere.json").write_text("{}")
    (out / "mutation.json").symlink_to(out / "elsewhere.json")


@pytest.mark.parametrize("kwargs, why", [
    ({}, "cannot open"),  # the script wrote nothing
    ({"raw": b"not json"}, "not valid JSON"),
    ({"raw": b"[1]"}, "not a mutation report"),
    ({"raw": json.dumps({**report(), "run_code": "0"}).encode()}, "not a mutation report"),
    ({"raw": json.dumps({**report(), "no_mutants": 0}).encode()}, "not a mutation report"),
    ({"raw": json.dumps({**report(), "results": []}).encode()}, "not a mutation report"),
    ({"raw": json.dumps({**report(), "diffs": []}).encode()}, "not a mutation report"),
    ({"raw": json.dumps({**report(), "diffs": {"a": 1}}).encode()}, "not a mutation report"),
    ({"raw": json.dumps({"run_code": 0, "no_mutants": False, "results": "", "diffs": {}}).encode()},
     "not a mutation report"),
    ({"raw": b"x" * (container.MAX_OUT_BYTES + 1)}, "too large"),
    ({"write": symlink_report, "raw": None}, "cannot open"),
])
def test_an_unusable_report_is_a_failed_mutation_run_that_does_not_echo_it(
        tmp_path, monkeypatch, kwargs, why):
    run = container_fake.MutationRun(None, **kwargs)
    monkeypatch.setattr(container, "run_container", run)
    with pytest.raises(RuntimeError, match=f"mutmut: no usable mutation report: .*{why}") as err:
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)
    assert "xxxx" not in str(err.value)


def test_a_missing_image_is_a_sandbox_error_and_no_container_starts(tmp_path, fake, monkeypatch):
    run = fake(stats(killed=1))

    def missing(project, image, dockerfile=None):
        raise SandboxError("the test image is missing")

    monkeypatch.setattr(container, "image_ready", missing)
    with pytest.raises(SandboxError, match="image is missing"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)
    assert run.calls == []


def test_a_docker_failure_during_the_run_is_a_sandbox_error(tmp_path, monkeypatch):
    def broken(*args):
        raise SandboxError("docker exited with code 125")

    monkeypatch.setattr(container, "run_container", broken)
    with pytest.raises(SandboxError, match="125"):
        LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)


def test_the_project_is_never_run_on_the_host(tmp_path, fake, monkeypatch):
    fake(stats(killed=1))

    def forbidden(*args, **kwargs):
        raise AssertionError("a process was started on the host")

    monkeypatch.setattr(ports, "run", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == 1.0
    assert not hasattr(make_tests, "python_for")


def test_survivors_from_the_report_and_the_container_runs_once(tmp_path, fake):
    run = fake(stats(killed=1, survived=1, no_tests=1), results=RESULTS, diffs=DIFFS)
    project = str(make_project(tmp_path))
    survivors = LocalPorts().surviving_mutants(project, TASK)
    # UT-6b: QA gets fragments only; these diffs name no file, so no line is found.
    assert [(s["name"], s["line"], s["fragment"].splitlines()) for s in survivors] == [
        ("app.api.routes.tasks.x_get__mutmut_1", None, ["- x = 1", "+ x = 2"]),
        ("app.api.routes.tasks.x_add__mutmut_1", None, ["- y = 1", "+ y = 2"]),
    ]
    assert all("diff" not in s for s in survivors)
    assert len(run.calls) == 1


def test_segfault_and_interrupted_count_against_the_score(tmp_path, fake):
    fake(stats(killed=6, survived=1, segfault=2, check_was_interrupted_by_user=1))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == pytest.approx(0.6)


@pytest.mark.parametrize("status", ["segfault", "check_was_interrupted_by_user"])
def test_a_run_that_only_crashes_scores_zero(tmp_path, fake, status):
    fake(stats(**{status: 5}))
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), TASK) == 0.0


@pytest.mark.parametrize("status,line", [("segfault", "segfault"), (
    "check_was_interrupted_by_user", "check was interrupted by user")])
def test_crashed_mutants_are_listed_as_survivors(tmp_path, fake, status, line):
    fake(stats(killed=1, **{status: 1}),
         results=f"app.api.routes.tasks.x_get__mutmut_1: {line}\n",
         diffs={"app.api.routes.tasks.x_get__mutmut_1": "d"})
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)), TASK)
    assert [s["name"] for s in survivors] == ["app.api.routes.tasks.x_get__mutmut_1"]


def test_a_survivor_without_a_diff_has_an_empty_one_and_lines_that_are_not_survivors_are_ignored(
        tmp_path, fake):
    fake(stats(killed=1, survived=1),
         results="a.b: killed\nnot a result line\na.c: survived\n", diffs={})
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)), TASK)
    assert [(s["name"], s["line"], s["fragment"]) for s in survivors] == [("a.c", None, "")]
    assert all("diff" not in s for s in survivors)


def test_what_the_container_reports_is_cut_before_it_reaches_qa(tmp_path, fake):
    long_name = "n" * 1000
    fake(stats(killed=1, survived=1), results=f"{long_name}: survived\n",
         diffs={long_name: "+" + "d" * 100000})
    (survivor,) = LocalPorts().surviving_mutants(str(make_project(tmp_path)), TASK)
    assert len(survivor["name"]) == container.MAX_TEXT
    assert 0 < len(survivor["fragment"]) <= ports.MAX_DIFF


def test_only_the_first_survivors_of_the_report_reach_qa(tmp_path, fake, monkeypatch):
    monkeypatch.setattr(ports, "MAX_SURVIVORS", 2)
    names = [f"a.m_{n}" for n in range(5)]
    fake(stats(killed=1, survived=5), results="".join(f"{n}: survived\n" for n in names),
         diffs={n: "d" for n in names})
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)), TASK)
    assert [s["name"] for s in survivors] == names[:2]


@pytest.mark.skipif(not os.environ.get("FACTORY_MUTMUT_PROJECT"),
                    reason="set FACTORY_MUTMUT_PROJECT to a project whose test image is built; "
                           "the real Docker is used")
def test_real_mutmut_in_the_container_on_a_project(monkeypatch):
    monkeypatch.undo()  # the real run_container and image_ready, not the stand-ins
    project = os.environ["FACTORY_MUTMUT_PROJECT"]
    task = {"id": "001", "path": "t.md",
            "sources": os.environ.get("FACTORY_MUTMUT_SOURCES", "app/api/routes/tasks.py").split()}
    score = LocalPorts().mutation_score(project, task)
    print(f"mutation score: {score}")
    assert 0.0 <= score <= 1.0
    assert isinstance(LocalPorts().surviving_mutants(project, task), list)


# UT-6c: mutants the human approved as equivalent (task["equivalent"]: mutant names) do not count.
TWO_SURVIVORS = "app.a.f__mutmut_1: survived\napp.a.f__mutmut_2: survived\n"
THREE_LOST = TWO_SURVIVORS + "app.a.g__mutmut_1: no tests\n"


def equivalent_task(*names):
    return {**TASK, "equivalent": list(names)}


def test_an_approved_equivalent_survivor_is_not_counted(tmp_path, fake):
    fake(stats(killed=6, survived=2), results=TWO_SURVIVORS)
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task("app.a.f__mutmut_1"))
    assert score == pytest.approx(6 / 7)


def test_an_approved_no_tests_mutant_is_not_counted(tmp_path, fake):
    fake(stats(killed=3, survived=1, no_tests=1), results=THREE_LOST)
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task("app.a.g__mutmut_1"))
    assert score == pytest.approx(3 / 4)


def test_without_approved_mutants_the_score_is_unchanged(tmp_path, fake):
    fake(stats(killed=6, survived=2), results=TWO_SURVIVORS)
    project = str(make_project(tmp_path))
    assert LocalPorts().mutation_score(project, TASK) == pytest.approx(6 / 8)
    assert LocalPorts().mutation_score(project, equivalent_task()) == pytest.approx(6 / 8)


def test_an_approved_name_that_is_no_survivor_changes_nothing(tmp_path, fake):
    fake(stats(killed=6, survived=2), results=TWO_SURVIVORS)
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task("app.a.nothing__mutmut_9"))
    assert score == pytest.approx(6 / 8)


def test_all_survivors_equivalent_scores_one(tmp_path, fake):
    fake(stats(killed=9, survived=1), results="app.a.f__mutmut_1: survived\n")
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task("app.a.f__mutmut_1"))
    assert score == 1.0


def test_approved_mutants_are_not_shown_to_qa_again(tmp_path, fake):
    fake(stats(killed=1, survived=2, no_tests=1), results=THREE_LOST)
    survivors = LocalPorts().surviving_mutants(
        str(make_project(tmp_path)), equivalent_task("app.a.f__mutmut_2"))
    assert [s["name"] for s in survivors] == ["app.a.f__mutmut_1", "app.a.g__mutmut_1"]


@pytest.fixture(autouse=True)
def info_level(caplog):
    caplog.set_level(logging.INFO)


def mutation_lines(caplog):
    """The sink's view of each event the ports logged: name and the fields it keeps."""
    return [logs.metadata(r) for r in caplog.records if hasattr(r, "factory_event")]


def test_the_measurement_log_counts_exclude_the_approved_and_name_how_many_there_are(
        tmp_path, fake, caplog):
    fake(stats(killed=6, survived=2, no_tests=1), results=THREE_LOST)
    LocalPorts().mutation_score(str(make_project(tmp_path)),
                                equivalent_task("app.a.f__mutmut_1", "app.a.g__mutmut_1"))
    (line,) = [m for m in mutation_lines(caplog) if m.startswith("mutation ")]
    for token in ("ran=7", "killed=6", "survived=1", "no_tests=0", "approved=2", "survivors=1"):
        assert token in line.split()
    (mutants,) = [m for m in mutation_lines(caplog) if m.startswith("mutants ")]
    assert "survived_ids=app.a.f__mutmut_2" in mutants
    assert "survived_ids=app.a.f__mutmut_1" not in mutants
    assert "approved_ids=app.a.f__mutmut_1,app.a.g__mutmut_1" in mutants


def test_a_run_without_approvals_logs_approved_zero_and_no_ids(tmp_path, fake, caplog):
    fake(stats(killed=6, survived=2), results=TWO_SURVIVORS)
    LocalPorts().mutation_score(str(make_project(tmp_path)), TASK)
    (line,) = [m for m in mutation_lines(caplog) if m.startswith("mutation ")]
    assert "approved=0" in line.split()


def test_the_approved_ids_in_the_log_are_capped(tmp_path, fake, monkeypatch, caplog):
    monkeypatch.setattr(ports, "LISTED_IN_LOG", 1)
    fake(stats(killed=6, survived=2, no_tests=1), results=THREE_LOST)
    LocalPorts().mutation_score(str(make_project(tmp_path)),
                                equivalent_task("app.a.f__mutmut_1", "app.a.f__mutmut_2"))
    (mutants,) = [m for m in mutation_lines(caplog) if m.startswith("mutants ")]
    listed = mutants.split("approved_ids=")[1].split()[0]
    assert listed == "app.a.f__mutmut_1"


# UT-6c M3: an approval counts only if something was killed and at most 30% of all mutants
# (approved ones included) are approved. Otherwise the approvals are ignored, so the threshold
# cannot be bypassed by claims.
def survivor_lines(count, status="survived"):
    return "".join(f"app.a.f__mutmut_{n}: {status}\n" for n in range(1, count + 1))


def names(count):
    return [f"app.a.f__mutmut_{n}" for n in range(1, count + 1)]


def test_nothing_killed_and_everything_approved_scores_zero_not_one(tmp_path, fake):
    fake(stats(survived=2), results=survivor_lines(2))
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task(*names(2)))
    assert score == 0.0


def test_nothing_killed_keeps_the_approved_mutants_as_survivors(tmp_path, fake):
    fake(stats(survived=2), results=survivor_lines(2))
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)),
                                               equivalent_task(*names(2)))
    assert [s["name"] for s in survivors] == names(2)


def test_exactly_thirty_percent_approved_is_honoured(tmp_path, fake):
    fake(stats(killed=7, survived=3), results=survivor_lines(3))
    project = str(make_project(tmp_path))
    assert LocalPorts().mutation_score(project, equivalent_task(*names(3))) == 1.0
    assert LocalPorts().surviving_mutants(project, equivalent_task(*names(3))) == []


def test_thirty_one_percent_approved_is_not_honoured(tmp_path, fake):
    fake(stats(killed=69, survived=31), results=survivor_lines(31))
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task(*names(31)))
    assert score == pytest.approx(0.69)


def test_thirty_percent_of_a_hundred_is_honoured(tmp_path, fake):
    fake(stats(killed=70, survived=30), results=survivor_lines(30))
    score = LocalPorts().mutation_score(str(make_project(tmp_path)),
                                        equivalent_task(*names(30)))
    assert score == 1.0


def test_over_the_limit_the_approved_mutants_stay_survivors(tmp_path, fake):
    fake(stats(killed=6, survived=4), results=survivor_lines(4))
    survivors = LocalPorts().surviving_mutants(str(make_project(tmp_path)),
                                               equivalent_task(*names(4)))
    assert [s["name"] for s in survivors] == names(4)
    assert LocalPorts().mutation_score(str(make_project(tmp_path / "n")),
                                       equivalent_task(*names(4))) == pytest.approx(0.6)


def test_the_limit_counts_all_mutants_that_ran_including_no_tests_and_the_approved(
        tmp_path, fake):
    fake(stats(killed=5, survived=2, no_tests=1), results=survivor_lines(2) + (
        "app.a.g__mutmut_1: no tests\n"))
    project = str(make_project(tmp_path))
    # 3 of 8 is 37.5%: not honoured
    assert LocalPorts().mutation_score(
        project, equivalent_task(*names(2), "app.a.g__mutmut_1")) == pytest.approx(5 / 8)
    # 2 of 8 is 25%: honoured
    assert LocalPorts().mutation_score(
        project, equivalent_task(*names(2))) == pytest.approx(5 / 6)


def test_names_that_are_no_survivor_do_not_count_toward_the_limit(tmp_path, fake):
    fake(stats(killed=7, survived=3), results=survivor_lines(3))
    task = equivalent_task("app.a.f__mutmut_1", *[f"x.y_{n}" for n in range(10)])
    assert LocalPorts().mutation_score(str(make_project(tmp_path)), task) == pytest.approx(7 / 9)


def test_no_mutant_ran_with_approvals_is_a_gap_without_dividing_by_zero(tmp_path, fake):
    fake(stats())
    assert LocalPorts().mutation_score(str(make_project(tmp_path)),
                                       equivalent_task("app.a.f__mutmut_1")) == 0.0
    assert LocalPorts().surviving_mutants(str(make_project(tmp_path / "n")),
                                          equivalent_task("app.a.f__mutmut_1")) == []


# UT-6c M-B: the port says which approvals the last run honoured (the 30% rule).
def test_the_honoured_ids_are_those_the_score_excluded(tmp_path, fake):
    run = fake(stats(killed=7, survived=3), results=survivor_lines(3))
    project = str(make_project(tmp_path))
    task = equivalent_task(*names(2), "x.unknown_1")
    ports_ = LocalPorts()
    ports_.mutation_score(project, task)
    assert sorted(ports_.honoured_equivalents(project, task)) == names(2)
    assert len(run.calls) == 1  # asking does not start another container


def test_nothing_is_honoured_when_the_limit_is_exceeded(tmp_path, fake):
    fake(stats(killed=6, survived=4), results=survivor_lines(4))
    project = str(make_project(tmp_path))
    task = equivalent_task(*names(4))
    ports_ = LocalPorts()
    ports_.mutation_score(project, task)
    assert ports_.honoured_equivalents(project, task) == []


def test_nothing_is_honoured_when_nothing_was_killed(tmp_path, fake):
    fake(stats(survived=2), results=survivor_lines(2))
    project = str(make_project(tmp_path))
    task = equivalent_task(*names(2))
    ports_ = LocalPorts()
    ports_.mutation_score(project, task)
    assert ports_.honoured_equivalents(project, task) == []


def test_without_approvals_nothing_is_honoured(tmp_path, fake):
    fake(stats(killed=7, survived=3), results=survivor_lines(3))
    project = str(make_project(tmp_path))
    ports_ = LocalPorts()
    ports_.mutation_score(project, TASK)
    assert ports_.honoured_equivalents(project, TASK) == []
