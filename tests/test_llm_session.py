"""Role preparation shared by every adapter: context, Developer workspace, copy-back."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ("Do the {} stage. Reply with one JSON object only, as reply_format in the stage "
          "context says.")


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/global.md").write_text("G-RULES")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "rules/global.md"))
    proj = tmp_path / "proj"
    (proj / "tests").mkdir(parents=True)
    (proj / ".git").mkdir()
    (proj / "AGENTS.md").write_text("P-RULES")
    (proj / "app.py").write_text("old\n")
    (proj / "tests/test_app.py").write_text("hidden tests\n")
    (proj / ".git/HEAD").write_text("hidden history\n")
    return proj


def prepare(role, stage, project, tmp_path, **extra):
    from infrastructure.llm import session

    run_dir = tmp_path / "run"
    run_dir.mkdir(exist_ok=True)
    return session.prepare(role, stage, {"project": str(project), **extra}, project, run_dir)


def test_prepared_context_is_global_project_role_then_stage_in_that_order(project, tmp_path):
    prepared = prepare("po", "spec", project, tmp_path)
    role = (ROOT / "agents/po.md").read_text()
    stage = json.dumps({"project": str(project)}, indent=2)
    assert prepared.context_text == (
        f"# Global AGENTS.md\n\nG-RULES\n\n# Project AGENTS.md\n\nP-RULES\n\n# Role\n\n{role}"
        f"\n\n# Stage: spec\n\n```json\n{stage}\n```")
    assert prepared.prompt == PROMPT.format("spec")
    assert prepared.cwd == project
    assert prepared.project == project
    assert prepared.isolated is False


@pytest.mark.parametrize("role, stage, template", [
    ("po", "spec", False), ("po", "tasks", True), ("qa", "tests", False),
    ("qa", "mutation", False), ("qa", "acceptance", True), ("developer", "code", False),
    ("reviewer", "review", False)])
def test_every_role_gets_its_own_prompt_and_stage_in_order(project, tmp_path, role, stage,
                                                          template):
    prepared = prepare(role, stage, project, tmp_path, diff="DIFF-TEXT")
    text = prepared.context_text
    headings = ["# Global AGENTS.md", "# Project AGENTS.md", "# Role\n\n" +
                (ROOT / f"agents/{role}.md").read_text()[:30]]
    if template:
        headings.append("# tasks/template.md (factory repo)")
    headings += [f"# Stage: {stage}", "# Stage input: diff"]
    positions = [text.index(heading) for heading in headings]
    assert positions == sorted(positions)
    assert prepared.prompt == PROMPT.format(stage)
    assert text.count("DIFF-TEXT") == 1


def test_developer_workspace_has_no_tests_or_git_history_and_points_context_at_it(
        project, tmp_path):
    prepared = prepare("developer", "code", project, tmp_path)
    assert prepared.cwd == tmp_path / "run/workspace"
    assert prepared.project == project
    assert prepared.isolated is True
    assert sorted(p.name for p in prepared.cwd.iterdir()) == ["AGENTS.md", "app.py"]
    assert f'"project": "{prepared.cwd}"' in prepared.context_text
    assert str(project) not in prepared.context_text.split("# Stage: code")[1]
    assert "P-RULES" in prepared.context_text
    assert (project / "tests/test_app.py").read_text() == "hidden tests\n"


def test_non_developer_roles_work_in_the_project_itself(project, tmp_path):
    for role, stage in [("po", "spec"), ("qa", "tests"), ("reviewer", "review")]:
        prepared = prepare(role, stage, project, tmp_path)
        assert prepared.cwd == project
        assert prepared.isolated is False
        assert prepared.copy_back() == []
    assert not (tmp_path / "run/workspace").exists()


def test_copy_back_applies_allowed_changes_and_rejects_the_rest(project, tmp_path):
    (project / "gone.py").write_text("x\n")
    (project / "pyproject.toml").write_text("original\n")
    prepared = prepare("developer", "code", project, tmp_path)
    work = prepared.cwd
    (work / "app.py").write_text("new\n")
    (work / "added.py").write_text("added\n")
    (work / "gone.py").unlink()
    (work / "pyproject.toml").write_text("tampered\n")
    (work / "tests").mkdir()
    (work / "tests/test_injected.py").write_text("forbidden\n")
    (work / "tasks").mkdir()
    (work / "tasks/001.md").write_text("forbidden\n")
    (work / "link.py").symlink_to("app.py")
    (work / "node_modules").mkdir()
    (work / "node_modules/x.js").write_text("forbidden\n")
    assert prepared.copy_back() == [
        "link.py", "node_modules/x.js", "pyproject.toml", "tasks/001.md",
        "tests/test_injected.py"]
    assert (project / "app.py").read_text() == "new\n"
    assert (project / "added.py").read_text() == "added\n"
    assert not (project / "gone.py").exists()
    assert (project / "pyproject.toml").read_text() == "original\n"
    assert (project / "tests/test_app.py").read_text() == "hidden tests\n"
    assert sorted(p.name for p in project.iterdir()) == [
        ".git", "AGENTS.md", "added.py", "app.py", "pyproject.toml", "tests"]


def test_prepare_needs_no_claude_binary(project, tmp_path, monkeypatch):
    import shutil

    from infrastructure.llm import claude

    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(claude, "run", lambda *a, **k: pytest.fail("claude was launched"))
    assert shutil.which("claude") is None
    assert prepare("developer", "code", project, tmp_path).isolated is True


def test_session_module_does_not_import_the_claude_driver():
    code = ("import sys; import infrastructure.llm.session; "
            "sys.exit('infrastructure.llm.claude' in sys.modules)")
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False).returncode == 0


@pytest.mark.parametrize("role, stage", [("po", "spec"), ("developer", "code")])
def test_claude_agent_launches_what_prepare_returned(project, tmp_path, monkeypatch, role,
                                                     stage):
    from infrastructure.llm import claude, session

    calls, seen = [], {}
    real = session.prepare

    def spy(*args, **kwargs):
        prepared = real(*args, **kwargs)
        calls.append((args[:2], prepared))
        return prepared

    def run(command, cwd, **kwargs):
        prepared = calls[0][1]
        seen["cwd"] = cwd
        assert command[2] == prepared.prompt
        file = command[command.index("--append-system-prompt-file") + 1]
        assert Path(file).read_text() == prepared.context_text
        return SimpleNamespace(stdout=json.dumps(
            {"subtype": "success", "result": '{"summary": "done"}'}))

    monkeypatch.setattr(session, "prepare", spy)
    monkeypatch.setattr(claude, "run", run)
    result = claude.ClaudeAgent().run_agent(role, stage, {"project": str(project)})
    assert [c[0] for c in calls] == [(role, stage)]
    assert seen["cwd"] == calls[0][1].cwd
    assert ("violations" in result.output) is (role == "developer")
