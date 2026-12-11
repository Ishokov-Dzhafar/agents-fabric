"""scripts/mutation_in_container.py: the entrypoint that runs mutmut inside the test container.

`run` is replaced by a fake mutmut: nothing here starts mutmut, pytest or Docker.
"""
import json
from types import SimpleNamespace

from infrastructure.local_ports import mutation_in_container as script

STATS = {"killed": 3, "survived": 1, "total": 9, "no_tests": 0, "skipped": 0, "suspicious": 0,
         "timeout": 0}
RESULTS = ("    app.m.x_a__mutmut_1: survived\n"
           "    app.m.x_a__mutmut_2: killed\n"
           "    app.m.x_b__mutmut_1: no tests\n")


class FakeMutmut:
    def __init__(self, stats=STATS, results=RESULTS, run_code=0, run_output=""):
        self.stats, self.results = stats, results
        self.run_code, self.run_output = run_code, run_output
        self.calls = []

    def __call__(self, argv, cwd, **kwargs):
        self.calls.append((argv, cwd, kwargs))
        sub = argv[3]
        if sub == "export-cicd-stats" and self.stats is not None:
            (cwd / "mutants").mkdir(exist_ok=True)
            (cwd / "mutants" / "mutmut-cicd-stats.json").write_text(json.dumps(self.stats))
        stdout = {"run": self.run_output, "results": self.results,
                  "show": "- x = 1\n+ x = 2\n"}.get(sub, "")
        code = self.run_code if sub == "run" else 0
        return SimpleNamespace(returncode=code, stdout=stdout, stderr="")

    def of(self, sub):
        return [call for call in self.calls if call[0][3] == sub]


def folders(tmp_path):
    app, tests, out, work = (tmp_path / name for name in ("app", "tests", "out", "work"))
    (app / "app").mkdir(parents=True)
    (app / "app" / "m.py").write_text("x = 1\n")
    (tests / "tests").mkdir(parents=True)
    (tests / "tests" / "test_m.py").write_text("def test_m(): pass\n")
    out.mkdir()
    return app, tests, out, work


def test_mutmut_runs_on_a_copy_of_code_and_tests_and_the_report_goes_to_out(tmp_path):
    app, tests, out, work = folders(tmp_path)
    mutmut = FakeMutmut()
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work, run=mutmut)
    run_argv, cwd, _ = mutmut.of("run")[0]
    assert run_argv[1:] == ["-m", "mutmut", "run", "app.m.*"]
    assert cwd == work / "project"
    assert (cwd / "app" / "m.py").read_text() == "x = 1\n"
    assert (cwd / "tests" / "test_m.py").exists()
    report = json.loads((out / "mutation.json").read_text())
    assert report["run_code"] == 0 and report["stats"] == STATS
    assert report["no_mutants"] is False


def test_a_run_with_nothing_to_mutate_is_flagged_and_needs_no_stats(tmp_path):
    app, tests, out, work = folders(tmp_path)
    mutmut = FakeMutmut(stats=None, run_code=1, run_output=(
        "AssertionError: Filtered for specific mutants, but nothing matches"))
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work, run=mutmut)
    report = json.loads((out / "mutation.json").read_text())
    assert report["run_code"] == 1 and report["no_mutants"] is True
    assert report["stats"] is None


def test_only_survivors_are_reported_with_their_diffs(tmp_path):
    app, tests, out, work = folders(tmp_path)
    mutmut = FakeMutmut()
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work, run=mutmut)
    report = json.loads((out / "mutation.json").read_text())
    assert report["results"] == ("app.m.x_a__mutmut_1: survived\n"
                                 "app.m.x_b__mutmut_1: no tests\n")
    assert report["diffs"] == {"app.m.x_a__mutmut_1": "- x = 1\n+ x = 2\n",
                               "app.m.x_b__mutmut_1": "- x = 1\n+ x = 2\n"}
    assert mutmut.of("results")[0][0][4:] == ["--all", "true"]
    assert [call[0][4] for call in mutmut.of("show")] == [
        "app.m.x_a__mutmut_1", "app.m.x_b__mutmut_1"]


def test_the_report_stays_small_however_many_survive(tmp_path, monkeypatch):
    app, tests, out, work = folders(tmp_path)
    monkeypatch.setattr(script, "MAX_SURVIVORS", 2)
    monkeypatch.setattr(script, "MAX_DIFF", 5)
    results = "".join(f"    app.m.x__mutmut_{n}: survived\n" for n in range(5))
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work,
                run=FakeMutmut(results=results))
    report = json.loads((out / "mutation.json").read_text())
    assert report["results"].count("\n") == 2
    assert all(len(diff) <= 5 for diff in report["diffs"].values())


class LongShow(FakeMutmut):
    """`mutmut show` of a long function whose change is far below the head."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.head = "".join(f"     line_{n} = {n}\n" for n in range(400))
        self.tail = "".join(f"     after_{n} = {n}\n" for n in range(400))

    def __call__(self, argv, cwd, **kwargs):
        done = super().__call__(argv, cwd, **kwargs)
        if argv[3] == "show":
            done.stdout = ("# app.m.x_a__mutmut_1: survived\n--- app/m.py\n+++ app/m.py\n"
                           "@@ -1,803 +1,803 @@\n def a():\n" + self.head
                           + "-    changed = 1\n+    changed = 2\n" + self.tail)
        return done


def test_a_long_diff_is_cut_around_the_change_not_at_its_head(tmp_path):
    """UT-6b: QA's fragment needs the changed lines and the file name of the header."""
    app, tests, out, work = folders(tmp_path)
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work,
                run=LongShow(results="    app.m.x_a__mutmut_1: survived\n"))
    diff = json.loads((out / "mutation.json").read_text())["diffs"]["app.m.x_a__mutmut_1"]
    assert len(diff) <= script.MAX_DIFF
    assert "-    changed = 1\n+    changed = 2\n" in diff
    assert "--- app/m.py\n" in diff and "+++ app/m.py\n" in diff
    assert "     after_0 = 0\n" in diff and "     line_399 = 399\n" in diff


def test_crashed_mutants_are_survivors_and_killed_ones_are_not(tmp_path):
    app, tests, out, work = folders(tmp_path)
    results = ("    app.m.x__mutmut_1: segfault\n"
               "    app.m.x__mutmut_2: check was interrupted by user\n"
               "    app.m.x__mutmut_3: killed\n    app.m.x__mutmut_4: timeout\n")
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work,
                run=FakeMutmut(results=results))
    report = json.loads((out / "mutation.json").read_text())
    assert report["results"] == ("app.m.x__mutmut_1: segfault\n"
                                 "app.m.x__mutmut_2: check was interrupted by user\n")


def test_unreadable_stats_are_reported_as_missing(tmp_path):
    app, tests, out, work = folders(tmp_path)
    mutmut = FakeMutmut()

    def corrupt(argv, cwd, **kwargs):
        done = mutmut(argv, cwd, **kwargs)
        if argv[3] == "export-cicd-stats":
            (cwd / "mutants" / "mutmut-cicd-stats.json").write_text("not json")
        return done

    script.main(out, ["app.m.*"], app=app, tests=tests, work=work, run=corrupt)
    assert json.loads((out / "mutation.json").read_text())["stats"] is None


def test_mutmut_gets_a_writable_home_and_no_stdin(tmp_path):
    app, tests, out, work = folders(tmp_path)
    mutmut = FakeMutmut()
    script.main(out, ["app.m.*"], app=app, tests=tests, work=work, run=mutmut)
    for _, _, kwargs in mutmut.calls:
        assert kwargs["env"]["HOME"] == str(work)
        assert kwargs["stdin"] == script.subprocess.DEVNULL
