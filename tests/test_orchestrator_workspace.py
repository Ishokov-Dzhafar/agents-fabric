import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from orchestrator import ports, workspace
from orchestrator.ports import LocalPorts, parse_porcelain

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
import developer_guard  # noqa: E402


def test_context_in_priority_order_with_headings():
    text = workspace.build_context("GLOBAL", "PROJECT", "ROLE", "code", {"task": "001"})
    headings = [line for line in text.splitlines() if line.startswith("# ")]
    assert headings == ["# Global AGENTS.md", "# Project AGENTS.md", "# Role", "# Stage: code"]
    assert text.index("GLOBAL") < text.index("PROJECT") < text.index("ROLE") < text.index("001")


def test_context_without_project_agents():
    text = workspace.build_context("GLOBAL", None, "ROLE", "spec", {})
    assert "# Project AGENTS.md" not in text
    assert "GLOBAL" in text


def test_load_context_reads_files(tmp_path, monkeypatch):
    (tmp_path / "global.md").write_text("G-RULES")
    (tmp_path / "AGENTS.md").write_text("P-RULES")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    text = workspace.load_context("developer", "code", {"x": 1}, tmp_path)
    assert "G-RULES" in text and "P-RULES" in text
    assert (ROOT / "agents" / "developer.md").read_text()[:40] in text


def test_load_context_missing_global_fails_loud(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "missing.md"))
    with pytest.raises(FileNotFoundError):
        workspace.load_context("po", "spec", {}, tmp_path)


def test_global_agents_file_exists_and_is_short():
    lines = (ROOT / "agents" / "global.md").read_text().splitlines()
    assert 10 <= len(lines) <= 30


def test_path_rules_come_from_developer_guard():
    guard_file = developer_guard.__file__
    assert workspace.is_test_path.__code__.co_filename == guard_file
    assert workspace.is_protected.__code__.co_filename == guard_file
    assert workspace.is_test_path("tests/test_app.py")
    assert workspace.is_protected(".github/workflows/ci.yml")


def make_project(root):
    files = {"app.py": "one = 1\n", "pyproject.toml": "[project]\n", "AGENTS.md": "rules\n",
             "tests/test_app.py": "secret\n", "pkg/conftest.py": "secret\n",
             "pkg/core.py": "core\n", ".git/HEAD": "ref\n", "venv/bin/python": "py\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


def tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def test_copy_out_drops_git_tests_and_venv(tmp_path):
    project = make_project(tmp_path / "project")
    before = workspace.copy_out(project, tmp_path / "ws")
    assert tree(tmp_path / "ws") == ["AGENTS.md", "app.py", "pkg/core.py", "pyproject.toml"]
    assert sorted(before) == tree(tmp_path / "ws")


def test_copy_back_applies_allowed_changes(tmp_path):
    project = make_project(tmp_path / "project")
    ws = tmp_path / "ws"
    before = workspace.copy_out(project, ws)
    (ws / "app.py").write_text("one = 2\n")
    (ws / "new.py").write_text("new\n")
    (ws / "pkg" / "core.py").unlink()
    assert workspace.copy_back(ws, project, before) == []
    assert (project / "app.py").read_text() == "one = 2\n"
    assert (project / "new.py").read_text() == "new\n"
    assert not (project / "pkg" / "core.py").exists()
    assert (project / "tests" / "test_app.py").read_text() == "secret\n"
    assert (project / "venv" / "bin" / "python").exists()


def test_copy_back_reports_test_and_protected_changes(tmp_path):
    project = make_project(tmp_path / "project")
    ws = tmp_path / "ws"
    before = workspace.copy_out(project, ws)
    (ws / "tests").mkdir()
    (ws / "tests" / "test_app.py").write_text("hacked\n")
    (ws / "conftest.py").write_text("hacked\n")
    (ws / "pyproject.toml").write_text("hacked\n")
    (ws / "AGENTS.md").unlink()
    (ws / ".github" / "workflows").mkdir(parents=True)
    (ws / ".github" / "workflows" / "ci.yml").write_text("hacked\n")
    os.symlink("/etc/hosts", ws / "link.py")
    violations = workspace.copy_back(ws, project, before)
    assert violations == [".github/workflows/ci.yml", "AGENTS.md", "conftest.py", "link.py",
                          "pyproject.toml", "tests/test_app.py"]
    assert (project / "tests" / "test_app.py").read_text() == "secret\n"
    assert (project / "pyproject.toml").read_text() == "[project]\n"
    assert (project / "AGENTS.md").exists()
    assert not (project / "conftest.py").exists()
    assert not (project / "link.py").exists()


def deny(name):
    return json.loads((ROOT / "config" / name).read_text())["permissions"]["deny"]


def test_settings_deny_edits_of_protected_paths():
    for name in ("settings.json", "developer-settings.json"):
        rules = deny(name)
        for path in (".claude/**", ".git/**", ".mcp.json", "AGENTS.md", "pyproject.toml"):
            assert f"Edit(./{path})" in rules
            assert f"Write(./{path})" in rules


def test_developer_settings_deny_test_paths_for_every_guard_test_file():
    rules = " ".join(deny("developer-settings.json"))
    for name in developer_guard.TEST_FILES | {"test_*.py", "*_test.py"}:
        assert f"Read(**/{name})" in rules
    for directory in developer_guard.TEST_DIRS - {"__pycache__", ".pytest_cache"}:
        assert f"Read(./{directory}/**)" in rules
    assert "Read(" not in " ".join(deny("settings.json"))


def test_claude_command_uses_given_settings(tmp_path):
    cmd = LocalPorts().claude_command("go", tmp_path / "c.md", tmp_path / "s.json",
                                      tmp_path / "m.json")
    assert cmd[cmd.index("--settings") + 1] == str(tmp_path / "s.json")


def test_parse_porcelain_includes_untracked_deletions_and_renames():
    out = " M app.py\0?? new.py\0 D old.py\0R  moved.py\0orig.py\0"
    assert parse_porcelain(out) == ["app.py", "new.py", "old.py", "moved.py", "orig.py"]


def fake_git(monkeypatch, head):
    calls = []

    def run(cmd, cwd=None, check=True):
        calls.append(cmd)
        if "symbolic-ref" in cmd:
            return SimpleNamespace(returncode=0 if head else 128, stdout=head or "")
        return SimpleNamespace(returncode=0, stdout="")
    monkeypatch.setattr(ports, "run", run)
    return calls


def test_start_branch_from_up_to_date_default(monkeypatch):
    calls = fake_git(monkeypatch, "origin/develop\n")
    LocalPorts().start_branch("/p", "factory/x-002")
    assert calls == [
        ["git", "-C", "/p", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        ["git", "-C", "/p", "switch", "develop"],
        ["git", "-C", "/p", "pull", "--ff-only"],
        ["git", "-C", "/p", "switch", "-c", "factory/x-002"],
    ]


def test_start_branch_without_origin_head_fails_clearly(monkeypatch):
    calls = fake_git(monkeypatch, None)
    with pytest.raises(RuntimeError, match="default branch"):
        LocalPorts().start_branch("/p", "factory/x-001")
    assert len(calls) == 1


def test_start_branch_on_real_repo_with_local_origin(tmp_path):
    def git(*args, cwd=tmp_path):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
    git("init", "--bare", "-b", "main", "origin.git")
    git("clone", "origin.git", "work")
    work = tmp_path / "work"
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-m", "one",
        cwd=work)
    git("push", "-u", "origin", "main", cwd=work)
    git("remote", "set-head", "origin", "main", cwd=work)
    git("switch", "-c", "factory/x-001", cwd=work)
    LocalPorts().start_branch(str(work), "factory/x-002")
    head = subprocess.run(["git", "-C", str(work), "log", "-1", "--format=%D"],
                          capture_output=True, text=True).stdout
    assert "HEAD -> factory/x-002" in head and "main" in head


def allow(name):
    return json.loads((ROOT / "config" / name).read_text())["permissions"]["allow"]


def test_settings_allow_exactly_the_bare_file_tools():
    # dontAsk refuses everything not allowed; deny rules still win (checked manually, step 0).
    for name in ("settings.json", "developer-settings.json"):
        assert allow(name) == ["Read", "Edit", "Write", "Glob", "Grep"]
        assert all("(" not in rule for rule in allow(name))


def test_make_tests_tool_is_allowed_by_the_launch_command_not_settings():
    cmd = LocalPorts().claude_command("go", Path("c.md"), Path("s.json"), Path("m.json"),
                                      "mcp__box__make_tests")
    assert cmd[cmd.index("--allowedTools") + 1] == "mcp__box__make_tests"
    for name in ("settings.json", "developer-settings.json"):
        assert "make_tests" not in (ROOT / "config" / name).read_text()
