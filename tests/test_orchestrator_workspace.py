import hashlib
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from application.ports import BranchSwitchError
from infrastructure import local_ports as ports
from infrastructure import workspace
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.local_ports import LocalPorts, parse_porcelain

ROOT = Path(__file__).resolve().parent.parent
GIT = ["git", "-C", "/p", "-c", "core.hooksPath=/dev/null"]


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
    (ws / "pkg" / ".gitattributes").write_text("* -diff\n")
    violations = workspace.copy_back(ws, project, before)
    assert violations == [".github/workflows/ci.yml", "AGENTS.md", "conftest.py", "link.py",
                          "pkg/.gitattributes", "pyproject.toml", "tests/test_app.py"]
    assert not (project / "pkg" / ".gitattributes").exists()
    assert (project / "tests" / "test_app.py").read_text() == "secret\n"
    assert (project / "pyproject.toml").read_text() == "[project]\n"
    assert (project / "AGENTS.md").exists()
    assert not (project / "conftest.py").exists()
    assert not (project / "link.py").exists()


def test_claude_command_uses_given_settings(tmp_path):
    cmd = ClaudeAgent().claude_command("go", tmp_path / "c.md", tmp_path / "s.json",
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
        [*GIT, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        [*GIT, "switch", "develop"],
        [*GIT, "pull", "--ff-only"],
        [*GIT, "switch", "-c", "factory/x-002"],
    ]


def fake_git_on(monkeypatch, current):
    calls = []

    def run(cmd, cwd=None, check=True):
        calls.append(cmd)
        head = current if cmd[-1] == "HEAD" else "origin/main"
        return SimpleNamespace(returncode=0, stdout=head + "\n" if "symbolic-ref" in cmd else "")
    monkeypatch.setattr(ports, "run", run)
    return calls


@pytest.mark.parametrize("current, expected", [("main", None), ("feature/x", "feature/x")])
def test_off_default_branch_names_the_branch_unless_it_is_the_default(monkeypatch, current,
                                                                      expected):
    fake_git_on(monkeypatch, current)
    assert LocalPorts().off_default_branch("/p") == expected


def test_start_branch_from_the_current_branch_when_it_is_the_base(monkeypatch):
    calls = fake_git_on(monkeypatch, "feature/x")
    LocalPorts().start_branch("/p", "factory/x-001", base="feature/x")
    assert calls[-1] == [*GIT, "switch", "-c", "factory/x-001"]
    assert not any(c[5:7] in (["switch", "main"], ["pull", "--ff-only"]) for c in calls)


def test_start_branch_returns_to_the_base_after_an_earlier_task(monkeypatch):
    calls = fake_git_on(monkeypatch, "factory/x-001")
    LocalPorts().start_branch("/p", "factory/x-002", base="feature/x")
    assert calls[1:] == [
        [*GIT, "switch", "feature/x"],
        [*GIT, "pull", "--ff-only"],
        [*GIT, "switch", "-c", "factory/x-002"]]


def test_open_pr_targets_the_base(tmp_path, monkeypatch):
    work, _ = pr_repo(tmp_path)
    created = fake_gh(monkeypatch, None)
    git(work, "switch", "factory/x-001")
    LocalPorts().open_pr(str(work), "factory/x-001", {"id": "001", "path": "tasks/001-a.md"},
                         base="feature/x")
    assert created[0][created[0].index("--base") + 1] == "feature/x"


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


def test_make_tests_tool_is_allowed_by_the_launch_command_not_settings():
    cmd = ClaudeAgent().claude_command("go", Path("c.md"), Path("s.json"), Path("m.json"),
                                       "mcp__box__make_tests")
    assert cmd[cmd.index("--allowedTools") + 1] == "mcp__box__make_tests"
    assert "make_tests" not in (ROOT / "config" / "role-settings.json").read_text()


TEMPLATE = (workspace.REPO_ROOT / "tasks" / "template.md").read_text()


@pytest.mark.parametrize("role,stage", [("po", "tasks"), ("qa", "acceptance")])
def test_roles_that_write_tasks_get_the_task_template(tmp_path, role, stage):
    text = workspace.load_context(role, stage, {}, tmp_path)
    assert TEMPLATE in text
    assert text.index("# Role") < text.index(TEMPLATE) < text.index(f"# Stage: {stage}")


@pytest.mark.parametrize("role,stage", [
    ("po", "spec"), ("qa", "tests"), ("qa", "mutation"), ("developer", "code"),
    ("reviewer", "review")])
def test_other_stages_get_no_task_template(tmp_path, role, stage):
    assert TEMPLATE not in workspace.load_context(role, stage, {}, tmp_path)


def git(cwd, *args):
    config = ["-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "-C", str(cwd), *config, *args], check=True, capture_output=True,
                   env=env)


def commit_files(project, files, message):
    for name, data in files.items():
        (project / name).write_bytes(data)
    git(project, "add", "-A")
    git(project, "commit", "-qm", message)


def task_branch(tmp_path, monkeypatch):
    """main has two files; the default branch moves on after the task branch starts."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    project = tmp_path / "project"
    project.mkdir()
    git(project, "init", "-q", "-b", "main")
    commit_files(project, {"old.py": b"old = 1\n", "app.py": b"x = 1\n"}, "init")
    git(project, "switch", "-qc", "task")
    (project / "old.py").unlink()
    commit_files(project, {"app.py": b"x = 2\n", "new file.py": b"y = '\xff'\n"}, "001: code")
    git(project, "switch", "-q", "main")
    commit_files(project, {"later.py": b"z = 1\n"}, "someone else")
    git(project, "update-ref", "refs/remotes/origin/main", "main")
    git(project, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(project, "switch", "-q", "task")
    return project


def test_branch_diff_is_what_the_task_branch_adds_to_the_default_branch(tmp_path, monkeypatch):
    found = LocalPorts().branch_diff(str(task_branch(tmp_path, monkeypatch)), "task")
    assert sorted(found) == ["changed_files", "diff"]
    assert found["changed_files"] == ["app.py", "new file.py", "old.py"]
    assert "-x = 1" in found["diff"] and "+x = 2" in found["diff"]
    assert "later.py" not in found["diff"]
    assert "\x1b" not in found["diff"]


def test_branch_diff_ignores_colour_and_external_diff_settings(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    git(project, "config", "color.diff", "always")
    git(project, "config", "diff.external", "false")
    diff = LocalPorts().branch_diff(str(project), "task")["diff"]
    assert "+x = 2" in diff and "\x1b" not in diff


def test_branch_diff_without_origin_head_says_how_to_fix_it(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    git(project, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
    with pytest.raises(RuntimeError, match="set-head origin"):
        LocalPorts().branch_diff(str(project), "task")


def test_branch_diff_is_of_the_task_branch_even_if_another_is_checked_out(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    git(project, "switch", "-q", "main")
    found = LocalPorts().branch_diff(str(project), "task")
    assert found["changed_files"] == ["app.py", "new file.py", "old.py"]
    assert "+x = 2" in found["diff"]


def test_branch_diff_ignores_textconv_filters(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    (project / ".git" / "info" / "attributes").write_text("*.py diff=shout\n")
    git(project, "config", "diff.shout.textconv", "tr a-z A-Z <")
    diff = LocalPorts().branch_diff(str(project), "task")["diff"]
    assert "+x = 2" in diff and "+X = 2" not in diff


def test_branch_diff_lists_both_names_of_a_renamed_file(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    git(project, "config", "diff.renames", "true")
    commit_files(project, {"moved.py": b"old = 1\n"}, "rename")  # old.py is gone already
    found = LocalPorts().branch_diff(str(project), "task")
    assert {"old.py", "moved.py"} <= set(found["changed_files"])
    assert "rename from" not in found["diff"]


def test_branch_diff_shows_source_text_whatever_the_attributes_say(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    commit_files(project, {".gitattributes": b"*.py -diff\n", "app.py": b"hidden = 3\n"}, "attr")
    diff = LocalPorts().branch_diff(str(project), "task")["diff"]
    assert "+hidden = 3" in diff and "Binary files" not in diff


def test_branch_diff_leaves_out_the_bytes_of_a_binary_file(tmp_path, monkeypatch):
    project = task_branch(tmp_path, monkeypatch)
    commit_files(project, {"data.bin": b"\0\1secretbytes\n", "z.py": b"after = 1\n"}, "bin")
    found = LocalPorts().branch_diff(str(project), "task")
    assert "data.bin" in found["changed_files"]
    assert "diff --git a/data.bin b/data.bin\n(binary content not shown)\n" in found["diff"]
    assert "secretbytes" not in found["diff"] and "\0" not in found["diff"]
    assert "+after = 1" in found["diff"]


# ---- the Reviewer's diff in the context ----

def stage_json(text):
    return json.loads(text.split("# Stage: review\n\n```json\n")[1].split("\n```")[0])


def test_diff_is_its_own_block_outside_the_context_json():
    diff = "+one = 1\n+two = 'заметка'\n"
    text = workspace.build_context("G", None, "R", "review",
                                   {"diff": diff, "changed_files": ["заметка.py"]})
    assert stage_json(text) == {"changed_files": ["заметка.py"]}
    assert "заметка.py" in text and "\\u04" not in text
    assert text.endswith(f"# Stage input: diff\n\n```diff\n{diff}\n```")


def test_diff_cannot_close_its_own_block():
    diff = "+text\n ```\n+````\n"
    text = workspace.build_context("G", None, "R", "review", {"diff": diff})
    assert text.endswith(f"`````diff\n{diff}\n`````")


def test_a_long_diff_is_cut_with_a_note_to_read_the_files():
    limit = workspace.DIFF_LIMIT
    diff = "a" * limit + "CUT-AWAY"
    text = workspace.build_context("G", None, "R", "review", {"diff": diff})
    assert "a" * limit + "\n```" in text and "CUT-AWAY" not in text
    note = text.rsplit("```", 1)[1]
    assert f"{limit} of {len(diff)}" in note
    assert "Read" in note and "changed_files" in note


def test_a_diff_at_the_limit_is_whole():
    text = workspace.build_context("G", None, "R", "review",
                                   {"diff": "a" * workspace.DIFF_LIMIT})
    assert text.endswith("a\n```")


def test_building_the_context_does_not_change_the_callers_dict():
    context = {"diff": "+x"}
    workspace.build_context("G", None, "R", "review", context)
    assert context == {"diff": "+x"}


# ---- the tree before and after a stage without a commit ----

def clean_repo(tmp_path, monkeypatch):
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    project = tmp_path / "project"
    project.mkdir()
    git(project, "init", "-q", "-b", "main")
    commit_files(project, {".gitignore": b".env\ndata/\nvenv/\n.venv/\n", "app.py": b"x\n",
                           "old.py": b"y\n"}, "init")
    return project


def put(project, name, text):
    (project / name).parent.mkdir(parents=True, exist_ok=True)
    (project / name).write_text(text)


def test_snapshot_of_a_clean_project_is_empty(tmp_path, monkeypatch):
    assert LocalPorts().snapshot(str(clean_repo(tmp_path, monkeypatch))) == {}


def test_snapshot_lists_changed_untracked_and_ignored_files_by_content(tmp_path, monkeypatch):
    project = clean_repo(tmp_path, monkeypatch)
    put(project, "app.py", "changed\n")
    (project / "old.py").unlink()
    put(project, "new/file name.py", "n\n")
    put(project, ".env", "SECRET=1\n")
    put(project, "data/deep/db.txt", "d\n")
    put(project, "app/hidden/.gitignore", "*\n")
    put(project, "app/hidden/evil.py", "e\n")
    (project / "link").symlink_to("/etc/hosts")
    found = LocalPorts().snapshot(str(project))
    assert sorted(found) == [".env", "app.py", "app/hidden/.gitignore", "app/hidden/evil.py",
                             "data/deep/db.txt", "link", "new/file name.py", "old.py"]
    assert found[".env"] == hashlib.sha256(b"SECRET=1\n").hexdigest()
    assert found["old.py"] is None
    assert found["link"] == "link:/etc/hosts"


@pytest.mark.parametrize("name", [".env", "data/deep/db.txt", "notes.txt"])
def test_snapshot_changes_when_a_file_that_was_there_is_rewritten(tmp_path, monkeypatch, name):
    project = clean_repo(tmp_path, monkeypatch)
    put(project, name, "before\n")
    before = LocalPorts().snapshot(str(project))
    put(project, name, "after\n")
    assert LocalPorts().snapshot(str(project))[name] != before[name]


def test_snapshot_skips_venvs_and_caches(tmp_path, monkeypatch):
    project = clean_repo(tmp_path, monkeypatch)
    for folder in ("venv", ".venv", "node_modules", "app/__pycache__", ".pytest_cache",
                   ".ruff_cache", ".mypy_cache", "web/node_modules"):
        put(project, f"{folder}/file", "x\n")
    put(project, "app/venv.py", "x\n")
    assert list(LocalPorts().snapshot(str(project))) == ["app/venv.py"]


def pr_repo(tmp_path):
    """A clone on main whose factory/x-001 is pushed to a bare origin, and a second clone."""
    git(tmp_path, "init", "--bare", "-b", "main", "origin.git")
    work, other = tmp_path / "work", tmp_path / "other"
    for clone in (work, other):
        git(tmp_path, "clone", "origin.git", clone.name)
        git(clone, "config", "user.name", "t")
        git(clone, "config", "user.email", "t@t")
        if clone == work:
            git(work, "commit", "--allow-empty", "-m", "one")
            git(work, "push", "-u", "origin", "main")
            git(work, "switch", "-c", "factory/x-001")
            git(work, "commit", "--allow-empty", "-m", "task")
            git(work, "push", "-u", "origin", "factory/x-001")
            git(work, "switch", "main")
    git(other, "switch", "factory/x-001")
    return work, other


def tip(repo, ref="factory/x-001"):
    return subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%s", ref],
                          check=True, capture_output=True, text=True).stdout.strip()


def default_branch_repo(tmp_path):
    """A clone on main with origin/HEAD set, an `other` clone to add commits on main, and a
    pushed feature branch that changes the tracked file a.txt."""
    git(tmp_path, "init", "--bare", "-b", "main", "origin.git")
    for name in ("work", "other"):
        git(tmp_path, "clone", "origin.git", name)
    work, other = tmp_path / "work", tmp_path / "other"
    (work / "a.txt").write_text("one\n")
    git(work, "add", "a.txt")
    git(work, "commit", "-m", "one")
    git(work, "push", "-u", "origin", "main")
    git(work, "remote", "set-head", "origin", "main")
    git(work, "switch", "-c", "feature/x")
    (work / "a.txt").write_text("feature\n")
    git(work, "commit", "-am", "feature")
    git(other, "pull")
    return work, other


def current_branch(repo):
    return subprocess.run(["git", "-C", str(repo), "symbolic-ref", "--short", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()


def test_switch_to_default_leaves_the_default_branch_and_pulls_it(tmp_path):
    work, other = default_branch_repo(tmp_path)
    (other / "b.txt").write_text("b\n")
    git(other, "add", "b.txt")
    git(other, "commit", "-m", "from github")
    git(other, "push")
    LocalPorts().switch_to_default(str(work))
    assert current_branch(work) == "main"
    assert tip(work, "HEAD") == "from github"


def test_switch_to_default_refused_keeps_the_branch_and_the_edited_file(tmp_path):
    work, _ = default_branch_repo(tmp_path)
    (work / "a.txt").write_text("my unsaved edit\n")
    with pytest.raises(BranchSwitchError):
        LocalPorts().switch_to_default(str(work))
    assert current_branch(work) == "feature/x"
    assert (work / "a.txt").read_text() == "my unsaved edit\n"


def test_switch_to_default_runs_switch_then_pull_without_force(monkeypatch):
    calls = fake_git(monkeypatch, "origin/develop\n")
    LocalPorts().switch_to_default("/p")
    assert calls == [
        [*GIT, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        [*GIT, "switch", "develop"],
        [*GIT, "pull", "--ff-only"],
    ]


def test_switch_branch_takes_the_commits_added_on_the_remote(tmp_path):
    work, other = pr_repo(tmp_path)
    git(other, "commit", "--allow-empty", "-m", "from github")
    git(other, "push")
    LocalPorts().switch_branch(str(work), "factory/x-001")
    assert tip(work, "HEAD") == "from github"


def test_switch_branch_fails_on_a_diverged_branch_and_keeps_local_commits(tmp_path):
    work, other = pr_repo(tmp_path)
    git(other, "commit", "--allow-empty", "-m", "from github")
    git(other, "push")
    git(work, "switch", "factory/x-001")
    git(work, "commit", "--allow-empty", "-m", "local only")
    with pytest.raises(subprocess.CalledProcessError):
        LocalPorts().switch_branch(str(work), "factory/x-001")
    assert tip(work, "HEAD") == "local only"


PR_URL = "https://github.com/x/y/pull/7"


def fake_gh(monkeypatch, state):
    """Real git; `gh` answers for a branch whose PR is in `state` (None: there is no PR)."""
    created, real = [], ports.run

    def run(cmd, cwd=None, check=True, timeout=None):
        if cmd[0] != "gh":
            return real(cmd, cwd=cwd, check=check, timeout=timeout)
        if cmd[2] == "create":
            created.append(cmd)
            return SimpleNamespace(returncode=0, stdout=f"{PR_URL}\n")
        if state is None:
            return SimpleNamespace(returncode=1, stdout="")
        return SimpleNamespace(returncode=0, stdout=json.dumps({"url": PR_URL, "state": state}))
    monkeypatch.setattr(ports, "run", run)
    return created


def open_pr_with_a_new_commit(work):
    git(work, "switch", "factory/x-001")
    git(work, "commit", "--allow-empty", "-m", "rework")
    task = {"id": "001", "path": "tasks/001-a.md"}
    return LocalPorts().open_pr(str(work), "factory/x-001", task)


@pytest.mark.parametrize("state, creations", [("OPEN", 0), (None, 1)])
def test_open_pr_pushes_and_returns_the_url(tmp_path, monkeypatch, state, creations):
    work, _ = pr_repo(tmp_path)
    created = fake_gh(monkeypatch, state)
    assert open_pr_with_a_new_commit(work) == PR_URL
    assert tip(tmp_path / "origin.git") == "rework"
    assert len(created) == creations


@pytest.mark.parametrize("state", ["MERGED", "CLOSED"])
def test_open_pr_refuses_a_finished_pr_without_pushing(tmp_path, monkeypatch, state):
    work, _ = pr_repo(tmp_path)
    created = fake_gh(monkeypatch, state)
    with pytest.raises(RuntimeError, match=f"{PR_URL} is {state.lower()}"):
        open_pr_with_a_new_commit(work)
    assert tip(tmp_path / "origin.git") == "task"
    assert created == []


@pytest.mark.parametrize("change", ["edit", "delete"])
def test_copy_back_rejects_changes_of_the_path_rules(tmp_path, change):
    project, ws = tmp_path / "project", tmp_path / "ws"
    rules = Path("domain") / "path_rules.py"
    (project / rules).parent.mkdir(parents=True)
    (project / rules).write_text("rules\n")
    before = workspace.copy_out(project, ws)
    if change == "edit":
        (ws / rules).write_text("no rules\n")
    else:
        (ws / rules).unlink()
    assert workspace.copy_back(ws, project, before) == [str(rules)]
    assert (project / rules).read_text() == "rules\n"


@pytest.mark.parametrize("rel", ["venv/lib/evil.pth", ".venv/bin/python", "node_modules/x/index.js",
                                 "pkg/venv/evil.pth", "pkg/node_modules/y.js"])
def test_copy_back_rejects_environment_folders_at_any_depth(tmp_path, rel):
    project = make_project(tmp_path / "project")
    ws = tmp_path / "ws"
    before = workspace.copy_out(project, ws)
    (ws / rel).parent.mkdir(parents=True, exist_ok=True)
    (ws / rel).write_text("evil\n")
    (ws / "app.py").write_text("one = 2\n")
    assert workspace.copy_back(ws, project, before) == [rel]
    assert not (project / rel).exists()
    assert (project / "app.py").read_text() == "one = 2\n"


def test_orchestrator_git_runs_no_hooks_of_the_project(tmp_path, monkeypatch):
    project = tmp_path / "project"
    hooks = project / ".githooks"
    hooks.mkdir(parents=True)
    for name in ("pre-commit", "post-checkout"):
        (hooks / name).write_text(f"#!/bin/sh\ntouch '{tmp_path}/ran-{name}'\n")
        (hooks / name).chmod(0o755)
    for key, value in (("NAME", "t"), ("EMAIL", "t@localhost")):
        for who in ("AUTHOR", "COMMITTER"):
            monkeypatch.setenv(f"GIT_{who}_{key}", value)

    def git(*args):
        subprocess.run(["git", "-C", str(project), *args], check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    git("config", "core.hooksPath", ".githooks")
    (project / "app.py").write_text("one = 1\n")
    LocalPorts().commit(str(project), "add app", ["app.py"])
    LocalPorts().start_branch(str(project), "factory/x-001", base="main")
    assert sorted(p.name for p in tmp_path.glob("ran-*")) == []
    log = subprocess.run(["git", "-C", str(project), "log", "--format=%s"], check=True,
                         capture_output=True, text=True).stdout
    assert log.strip() == "add app"


def test_copy_back_reports_developer_changes_to_tasks_and_factory_docs(tmp_path):
    project = make_project(tmp_path / "project")
    (project / "tasks").mkdir()
    (project / "tasks" / "001.md").write_text("task\n")
    (project / "docs" / "factory" / "x").mkdir(parents=True)
    (project / "docs" / "factory" / "x" / "spec.md").write_text("spec\n")
    ws = tmp_path / "ws"
    before = workspace.copy_out(project, ws)
    (ws / "tasks" / "001.md").write_text("hacked\n")
    (ws / "tasks" / "002.md").write_text("new\n")
    (ws / "docs" / "factory" / "x" / "spec.md").unlink()
    (ws / "docs" / "factory" / "x" / "notes.md").write_text("new\n")
    (ws / "app.py").write_text("one = 3\n")
    violations = workspace.copy_back(ws, project, before)
    assert violations == ["docs/factory/x/notes.md", "docs/factory/x/spec.md",
                          "tasks/001.md", "tasks/002.md"]
    assert (project / "tasks" / "001.md").read_text() == "task\n"
    assert not (project / "tasks" / "002.md").exists()
    assert (project / "docs" / "factory" / "x" / "spec.md").read_text() == "spec\n"
    assert not (project / "docs" / "factory" / "x" / "notes.md").exists()
    assert (project / "app.py").read_text() == "one = 3\n"


def test_copy_back_still_copies_other_docs_and_code_folders(tmp_path):
    project = make_project(tmp_path / "project")
    ws = tmp_path / "ws"
    before = workspace.copy_out(project, ws)
    (ws / "docs").mkdir()
    (ws / "docs" / "guide.md").write_text("guide\n")
    (ws / "tasks_helper.py").write_text("x = 1\n")
    assert workspace.copy_back(ws, project, before) == []
    assert (project / "docs" / "guide.md").read_text() == "guide\n"
    assert (project / "tasks_helper.py").read_text() == "x = 1\n"
