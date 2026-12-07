"""Guardrails: nothing outside the allowlist, no hostile name or path reaches a command."""
from types import SimpleNamespace

import pytest
from test_orchestrator_graph import FakePorts

from domain.guards import GuardError, check_ref
from infrastructure import local_ports as ports
from infrastructure import process
from infrastructure.local_ports import LocalPorts
from orchestrator.__main__ import main

GIT = ["git", "-C", "/p", "-c", "core.hooksPath=/dev/null"]


@pytest.fixture
def spawned(monkeypatch):
    """Every subprocess.run call; none really starts."""
    calls = []

    def fake(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return SimpleNamespace(returncode=0, stdout="", stderr="", check_returncode=lambda: None)
    monkeypatch.setattr(process.subprocess, "run", fake)
    return calls


@pytest.mark.parametrize("cmd", [
    [],
    ["git"],
    ["git", "-C", "/p", "clone", "https://example.com/x.git"],
    ["git", "-C", "/p", "config", "core.sshCommand", "touch x"],
    ["git", "-C", "/p", "fetch", "origin"],
    ["git", "-C", "/p", "status; touch pwned"],
    ["git", "-C", "/p", "-c", "core.sshCommand=touch pwned", "status"],
    ["git", "-c", "alias.status=!touch pwned", "status"],
    [*GIT, "-c", "core.sshCommand=touch pwned", "status"],
    ["git", "--exec-path=/tmp/x", "status"],
    ["git", "-C", "/p", "diff", "--output=/tmp/x"],
    ["git", "-C", "/p", "diff", "--output", "/tmp/x"],
    ["git", "-C", "/p", "push", "--receive-pack=touch pwned", "origin", "b"],
    ["git", "-C", "/p", "pull", "--upload-pack=touch pwned"],
    ["git", "-C", "/p", "pull", "--exec=touch pwned"],
    ["git", "-C", "/p", "diff", "--config=x"],
    ["gh"],
    ["gh", "api", "/user"],
    ["gh", "auth", "token"],
    ["gh", "pr", "view", "--output=x"],
    ["python", "-c", "a\0b"],
    ["python", 5],
    [None],
    ["git", "-C", "/p", "status", "a\0b"],
])
def test_command_outside_the_allowlist_is_refused_before_anything_starts(spawned, cmd):
    with pytest.raises(GuardError):
        process.run(cmd)
    assert spawned == []


@pytest.mark.parametrize("cmd", [
    [*GIT, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
    [*GIT, "switch", "-c", "factory/x-001"],
    [*GIT, "pull", "--ff-only"],
    [*GIT, "status", "--porcelain", "-z", "--untracked-files=all", "--ignored"],
    [*GIT, "diff", "--text", "--no-color", "--no-ext-diff", "a...b", "--name-only"],
    [*GIT, "add", "-A", "--", "--output=file-named-like-a-flag.py"],
    [*GIT, "commit", "-m", "001: code"],
    [*GIT, "push", "-u", "origin", "factory/x-001"],
    ["gh", "pr", "create", "--head", "factory/x-001", "--title", "t", "--body", "b"],
    ["python", "-c", "print(1)"],
    ["claude", "-p", "any prompt", "--tools", "Read"],
])
def test_commands_the_factory_uses_pass_unchanged(spawned, cmd):
    process.run(cmd)
    assert [call[0] for call in spawned] == [cmd]


def test_a_command_never_gets_a_shell(spawned):
    process.run(["python", "-c", "1"])
    assert "shell" not in spawned[0][1] and not isinstance(spawned[0][0], str)


def test_a_command_without_a_timeout_gets_a_hard_one(spawned):
    process.run(["python", "-c", "1"])
    process.run(["python", "-c", "1"], timeout=None)
    assert [call[1]["timeout"] for call in spawned] == [process.DEFAULT_TIMEOUT] * 2
    assert 0 < process.DEFAULT_TIMEOUT <= 600


def test_an_explicit_timeout_is_kept(spawned):
    process.run(["python", "-c", "1"], timeout=1800)
    assert spawned[0][1]["timeout"] == 1800


BAD_REFS = ["main; echo PWNED", "../../.env", "--exec=touch /tmp/x", "$(id)", "a b", "-c",
            "", "/abs", "a//b", "a/", "a..b", "x.lock", "a\nb", "a\0b", "ünï", "a" * 101,
            "`id`", "a|b", "a&b", "a>b", "a*", "a:b", "a~1", "a^", "a@{1}"]


@pytest.fixture
def no_commands(monkeypatch):
    """LocalPorts must refuse before any command: run records calls and none may happen."""
    calls = []
    monkeypatch.setattr(ports, "run", lambda *args, **kwargs: calls.append(args))
    monkeypatch.setattr(process.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    return calls


@pytest.mark.parametrize("name", BAD_REFS)
@pytest.mark.parametrize("call", [
    lambda p, name: p.start_branch("/p", name),
    lambda p, name: p.switch_branch("/p", name),
    lambda p, name: p.branch_diff("/p", name),
    lambda p, name: p.open_pr("/p", name, {"id": "001", "path": "tasks/001-x.md"}),
], ids=["start_branch", "switch_branch", "branch_diff", "open_pr"])
def test_a_hostile_branch_name_is_refused_before_any_command(no_commands, call, name):
    with pytest.raises(GuardError):
        call(LocalPorts(), name)
    assert no_commands == []


@pytest.mark.parametrize("name", ["main", "factory/short-001", "factory/a.b_c-9", "a" * 100])
def test_an_ordinary_branch_name_is_accepted(name):
    assert check_ref(name) == name


def test_the_branch_name_reaches_git_after_the_check(monkeypatch):
    calls = []

    def run(cmd, cwd=None, check=True):
        calls.append(cmd)
        return SimpleNamespace(returncode=0, stdout="origin/main\n")
    monkeypatch.setattr(ports, "run", run)
    LocalPorts().switch_branch("/p", "factory/x-001")
    assert calls[0] == [*GIT, "switch", "factory/x-001"]


def test_the_error_does_not_repeat_the_name():
    with pytest.raises(GuardError) as caught:
        check_ref("secret; value")
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize("feature", ["main; echo PWNED", "../../.env", "--exec=touch /tmp/x",
                                     "$(id)", "Not A Slug!", "-c"])
def test_start_with_a_hostile_feature_slug_is_refused_before_anything_runs(
        tmp_path, monkeypatch, capsys, feature):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("FACTORY_LOGS_DIR", str(tmp_path / "logs"))
    fake = FakePorts()
    assert main(["start", "/p", feature, "make it"], ports=fake) == 2
    out = capsys.readouterr()
    assert out.out == "" and "feature slug" in out.err and feature not in out.err
    assert fake.calls == [] and list(tmp_path.iterdir()) == []


def test_files_outside_the_project_are_invalid_even_through_a_symlink(tmp_path):
    project, outside = tmp_path / "project", tmp_path / "outside"
    project.mkdir()
    outside.mkdir()
    (project / "ok.py").write_text("x = 1\n")
    (outside / ".env").write_text("SECRET=1\n")
    (project / "link.py").symlink_to(outside / ".env")
    (project / "linked").symlink_to(outside, target_is_directory=True)
    paths = ["../outside/.env", "../../.env", "/etc/passwd", str(outside / ".env"), "link.py",
             "linked/.env", "missing.py", "ok.py"]
    assert LocalPorts().invalid_files(str(project), paths) == paths[:-1]
