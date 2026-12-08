"""scripts/hooks_in_container.py: the entrypoint that runs the project's formatter in the test
container. `run` is replaced by a fake formatter: nothing here starts a real tool or Docker.
"""
import json
from types import SimpleNamespace

from infrastructure.local_ports import hooks_in_container as script


class FakeFormatter:
    """Rewrites files as `edits` says ({path: content or None to delete}) and answers `output`."""

    def __init__(self, edits=None, code=0, output=""):
        self.edits, self.code, self.output = edits or {}, code, output
        self.calls = []

    def __call__(self, argv, cwd, **kwargs):
        self.calls.append((argv, cwd, kwargs))
        for path, content in self.edits.items():
            if content is None:
                (cwd / path).unlink()
            else:
                (cwd / path).parent.mkdir(parents=True, exist_ok=True)
                (cwd / path).write_text(content)
        return SimpleNamespace(returncode=self.code, stdout=self.output, stderr="")


def folders(tmp_path):
    app, tests, out, work = (tmp_path / name for name in ("app", "tests", "out", "work"))
    (app / "app").mkdir(parents=True)
    (app / "app" / "m.py").write_text("x=1\n")
    (tests / "tests").mkdir(parents=True)
    (tests / "tests" / "test_m.py").write_text("def test_m(): pass\n")
    out.mkdir()
    return app, tests, out, work


def report(out):
    return json.loads((out / "hooks.json").read_text())


def test_the_formatter_runs_on_a_copy_with_the_files_appended_and_the_changes_go_to_out(tmp_path):
    app, tests, out, work = folders(tmp_path)
    fmt = FakeFormatter({"app/m.py": "x = 1\n"})
    script.main(out, ["ruff", "format"], ["app/m.py"], app=app, tests=tests, work=work, run=fmt)
    argv, cwd, _ = fmt.calls[0]
    assert argv == ["ruff", "format", "app/m.py"] and cwd == work / "project"
    assert (app / "app" / "m.py").read_text() == "x=1\n"  # the mounted code is untouched
    assert report(out) == {"run_code": 0, "changed": {"app/m.py": "x = 1\n"}, "removed": [],
                           "others": [], "over_limit": False, "log": ""}


def test_a_deleted_listed_file_is_reported_removed(tmp_path):
    app, tests, out, work = folders(tmp_path)
    fmt = FakeFormatter({"app/m.py": None})
    script.main(out, ["fmt"], ["app/m.py"], app=app, tests=tests, work=work, run=fmt)
    assert report(out)["removed"] == ["app/m.py"] and report(out)["changed"] == {}


def test_a_listed_file_the_formatter_left_alone_is_not_reported(tmp_path):
    app, tests, out, work = folders(tmp_path)
    script.main(out, ["fmt"], ["app/m.py", "tests/test_m.py"], app=app, tests=tests, work=work,
                run=FakeFormatter({"app/m.py": "x = 1\n"}))
    assert list(report(out)["changed"]) == ["app/m.py"]


def test_changes_outside_the_list_are_named_without_content(tmp_path):
    app, tests, out, work = folders(tmp_path)
    fmt = FakeFormatter({"app/new.py": "y = 1\n", "tests/test_m.py": "def test_m(): ...\n"})
    script.main(out, ["fmt"], ["app/m.py"], app=app, tests=tests, work=work, run=fmt)
    assert report(out)["others"] == ["app/new.py", "tests/test_m.py"]
    assert report(out)["changed"] == {}


def test_only_the_first_printable_line_of_the_output_is_kept_up_to_300_characters(tmp_path):
    app, tests, out, work = folders(tmp_path)
    fmt = FakeFormatter(code=1, output="\n  error: bad\x1b[0m " + "x" * 400 + "\nsecond line\n")
    script.main(out, ["fmt"], ["app/m.py"], app=app, tests=tests, work=work, run=fmt)
    assert report(out)["run_code"] == 1
    assert report(out)["log"] == "error: bad[0m " + "x" * 286


def test_more_changed_files_than_the_cap_gives_a_flag_and_no_content(tmp_path):
    app, tests, out, work = folders(tmp_path)
    names = [f"app/f{i}.py" for i in range(script.MAX_FILES + 1)]
    for name in names:
        (app / name).write_text("a=1\n")
    script.main(out, ["fmt"], names, app=app, tests=tests, work=work,
                run=FakeFormatter({name: "a = 1\n" for name in names}))
    assert report(out)["over_limit"] is True
    assert report(out)["changed"] == {} and report(out)["others"] == []


def test_a_changed_file_over_the_size_cap_gives_the_flag(tmp_path):
    app, tests, out, work = folders(tmp_path)
    big = "x" * (script.MAX_BYTES + 1)
    script.main(out, ["fmt"], ["app/m.py"], app=app, tests=tests, work=work,
                run=FakeFormatter({"app/m.py": big}))
    assert report(out)["over_limit"] is True and report(out)["changed"] == {}
