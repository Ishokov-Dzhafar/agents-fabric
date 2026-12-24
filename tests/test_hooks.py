"""infrastructure.hooks: the project's declared formatter and what is taken back from its run."""
import pytest

from application.ports import SandboxError
from infrastructure import hooks
from infrastructure.local_ports import LocalPorts, make_tests


def project_with(tmp_path, text, name="project"):
    project = tmp_path / name
    project.mkdir()
    if text is not None:
        (project / "pyproject.toml").write_text(text)
    return project


def test_the_declared_command_is_read(tmp_path):
    declared = '[tool.factory]\nformat = ["ruff", "format"]\n'
    assert hooks.declared_command(project_with(tmp_path, declared)) == ["ruff", "format"]


@pytest.mark.parametrize("text", [None, "[tool.other]\nx = 1\n", "[tool.factory]\n"])
def test_no_declaration_is_none(tmp_path, text):
    assert hooks.declared_command(project_with(tmp_path, text)) is None


@pytest.mark.parametrize("value", [
    '"ruff format"', "[]", '["ruff", 1]', '["ruff", ""]', '["ru\\u0000ff"]', '["-x"]',
    '["x"' + ', "y"' * 20 + "]", '["' + "a" * 201 + '"]', "true"])
def test_an_invalid_declaration_is_a_sandbox_error(tmp_path, value):
    project = project_with(tmp_path, f"[tool.factory]\nformat = {value}\n")
    with pytest.raises(SandboxError, match=r"\[tool.factory\] format"):
        hooks.declared_command(project)


def test_an_unreadable_pyproject_is_a_sandbox_error(tmp_path):
    with pytest.raises(SandboxError, match="pyproject.toml"):
        hooks.declared_command(project_with(tmp_path, "not = [toml"))


def tree(tmp_path):
    project = project_with(tmp_path, None)
    for name in ("app/a.py", "tests/test_a.py", "venv/lib/x.py", "-odd.py", "pyproject.toml"):
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("x=1\n")
    (project / "app" / "link.py").symlink_to(project / "app" / "a.py")
    (project / "elsewhere").mkdir()
    (project / "elsewhere" / "b.py").write_text("x=1\n")
    (project / "linked").symlink_to(project / "elsewhere")
    return project


def test_only_existing_plain_files_the_stage_may_change_are_listed(tmp_path):
    project = tree(tmp_path)
    paths = ["app/a.py", "tests/test_a.py", "venv/lib/x.py", "-odd.py", "pyproject.toml",
             "app/link.py", "linked/b.py", "../x.py", str(project / "app" / "a.py"),
             "app/gone.py", "app"]
    files, rejected = hooks.split_paths(project, "developer", paths)
    assert files == ["app/a.py"]
    assert rejected == [p for p in paths if p != "app/a.py"]
    files, rejected = hooks.split_paths(project, "qa_tests", paths)
    assert files == ["tests/test_a.py"]


def formatted(**fields):
    return {"run_code": 0, "changed": {}, "removed": [], "others": [], "over_limit": False,
            "log": "", **fields}


def test_only_changes_to_the_listed_files_are_written_and_the_rest_is_rejected(tmp_path):
    project = tree(tmp_path)
    report = formatted(changed={"app/a.py": "x = 1\n", "app/other.py": "y = 1\n",
                                "tests/test_a.py": "z = 1\n", "pyproject.toml": "[x]\n"},
                       removed=["app/b.py"], others=["app/c.py"])
    taken, rejected = hooks.take_back(project, ["app/a.py"], report)
    assert taken == ["app/a.py"]
    assert rejected == ["app/other.py", "tests/test_a.py", "pyproject.toml", "app/b.py",
                        "app/c.py"]
    assert (project / "app" / "a.py").read_text() == "x = 1\n"
    assert not (project / "app" / "other.py").exists()
    assert (project / "tests" / "test_a.py").read_text() == "x=1\n"


NOT_COPIED = [".env.template", ".env.test", ".ENV.local", "config/.env", ".env/value.txt"]
ENV_TEMPLATES = [".env.example", "config/.env.sample"]


def formatter_argv(tmp_path, monkeypatch, changed):
    """The files of each formatter run that verify_code makes when the agent changed `changed`."""
    project = project_with(tmp_path, '[tool.factory]\nformat = ["ruff", "format"]\n')
    for name in changed:
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text("x=1\n")
    runs = []

    def run_hooks(image, root, command, files):
        runs.append(files)
        return formatted(), None

    ports = LocalPorts()
    monkeypatch.setattr(make_tests, "run_hooks_in_container", run_hooks)
    monkeypatch.setattr(ports, "changed_paths", lambda root: changed)
    monkeypatch.setattr(ports, "_make_tests", lambda root: {"passed": 1, "failed": 0})
    assert ports.verify_code(str(project), {})[0]
    return runs


def test_env_files_the_container_never_gets_are_not_given_to_the_formatter(tmp_path, monkeypatch):
    changed = ["app.py", *NOT_COPIED]
    assert formatter_argv(tmp_path, monkeypatch, changed) == [["app.py"]]


def test_the_formatter_is_not_run_when_only_env_files_changed(tmp_path, monkeypatch):
    assert formatter_argv(tmp_path, monkeypatch, NOT_COPIED) == []


def test_env_example_and_sample_still_reach_the_formatter(tmp_path, monkeypatch):
    assert formatter_argv(tmp_path, monkeypatch, ENV_TEMPLATES) == [ENV_TEMPLATES]
