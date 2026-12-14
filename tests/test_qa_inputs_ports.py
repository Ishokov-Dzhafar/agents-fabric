"""UT-6b wiring in LocalPorts: QA gets the interface summary and mutant fragments, not code (Q1).

Human decisions of 2026-12-11: before `qa/tests` the factory writes the summary
(`domain.qa_inputs.interface_summary` of `infrastructure.qa_sources.production_sources`) to
`interfaces.md` next to the spec (`docs/factory/<feature>/interfaces.md`), and the stage context
names it as `interfaces_path`. `surviving_mutants` gives QA only fragments
(`domain.qa_inputs.mutant_fragments`): `{"name", "path", "line", "fragment"}`, no `diff`.

Assumed interface: `LocalPorts.run_agent` does the summary step itself, so `application/graph.py`
keeps its branches. The file is the factory's, not QA's write: `changed_paths` never lists it.
The survivor's path is the file of the `---`/`+++` header of the `mutmut show` diff,
project-relative or under `mutants/` (stripped); an unresolved path gives `line` None and
only the changed lines.
`interfaces.md` is excluded from `changed_paths` by its exact path and never committed.
"""
import difflib
import os
import subprocess

import container_fake
import pytest
from fake_agent import FakeAgent

from infrastructure import container
from infrastructure.local_ports import LocalPorts

SPEC = "docs/factory/login/spec.md"
INTERFACES = "docs/factory/login/interfaces.md"
LOGIN = '''def login(user: str, password: str = "pw-default-marker") -> bool:
    """Check the credentials."""
    body_marker = user == "admin"
    return body_marker
'''
TESTS = "def test_login_marker():\n    assert True\n"


class SeeingAgent(FakeAgent):
    """Records interfaces.md as the agent sees it when it starts."""

    def run_agent(self, role, stage, context):
        path = os.path.join(context["project"], INTERFACES)
        self.seen = open(path).read() if os.path.exists(path) else None
        return super().run_agent(role, stage, context)


def project_with_code(tmp_path):
    project = tmp_path / "project"
    for rel, text in {"app/login.py": LOGIN, "tests/test_login.py": TESTS,
                      SPEC: "# Spec\n", "tasks/001-login.md": "# Task\n"}.items():
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_text(text)
    return project


def qa_context(project):
    return {"project": str(project), "spec_path": SPEC,
            "task": {"id": "001", "path": "tasks/001-login.md"}, "report": None}


def test_the_summary_is_written_next_to_the_spec_before_qa_writes_tests(tmp_path):
    project = project_with_code(tmp_path)
    agent = SeeingAgent(output={"summary": "done"})
    LocalPorts(agent).run_agent("qa", "tests", qa_context(project))
    assert agent.seen is not None
    assert "def login(user: str" in agent.seen
    assert "Check the credentials." in agent.seen
    for hidden in ("body_marker", "pw-default-marker", "test_login_marker"):
        assert hidden not in agent.seen


def test_the_qa_tests_context_points_to_the_summary(tmp_path):
    project = project_with_code(tmp_path)
    agent = FakeAgent(output={"summary": "done"})
    LocalPorts(agent).run_agent("qa", "tests", qa_context(project))
    [(_, _, context)] = agent.calls
    assert context == {**qa_context(project), "interfaces_path": INTERFACES}


def test_a_stale_summary_is_replaced(tmp_path):
    project = project_with_code(tmp_path)
    (project / INTERFACES).write_text("def gone_marker()\n")
    agent = SeeingAgent(output={"summary": "done"})
    LocalPorts(agent).run_agent("qa", "tests", qa_context(project))
    assert "gone_marker" not in agent.seen
    assert "def login(" in agent.seen


@pytest.mark.parametrize("role, stage", [("qa", "mutation"), ("qa", "acceptance"),
                                         ("developer", "code"), ("reviewer", "review")])
def test_other_stages_get_no_summary(tmp_path, role, stage):
    project = project_with_code(tmp_path)
    agent = FakeAgent(output={"summary": "done"})
    LocalPorts(agent).run_agent(role, stage, qa_context(project))
    [(_, _, context)] = agent.calls
    assert "interfaces_path" not in context
    assert not (project / INTERFACES).exists()


def git(cwd, *args):
    config = ["-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "-C", str(cwd), *config, *args], check=True, capture_output=True,
                   env=env)


def test_the_summary_is_not_counted_as_a_qa_change(tmp_path):
    project = project_with_code(tmp_path)
    git(project, "init", "-q", "-b", "main")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "init")
    ports = LocalPorts(FakeAgent(output={"summary": "done"},
                                 files={"tests/test_new.py": TESTS}))
    ports.run_agent("qa", "tests", qa_context(project))
    assert ports.changed_paths(str(project)) == ["tests/test_new.py"]


def committed_repo(tmp_path):
    project = project_with_code(tmp_path)
    git(project, "init", "-q", "-b", "main")
    # LocalPorts.commit runs a plain `git commit`: a CI runner has no global identity
    git(project, "config", "user.name", "t")
    git(project, "config", "user.email", "t@localhost")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "init")
    return project


def test_a_resumed_run_still_does_not_count_the_summary_as_a_qa_change(tmp_path):
    project = committed_repo(tmp_path)
    LocalPorts(FakeAgent(output={"summary": "done"})).run_agent("qa", "tests", qa_context(project))
    (project / "tests" / "test_new.py").write_text(TESTS)
    assert LocalPorts().changed_paths(str(project)) == ["tests/test_new.py"]


def test_a_factory_commit_never_holds_the_summary(tmp_path):
    project = committed_repo(tmp_path)
    LocalPorts(FakeAgent(output={"summary": "done"})).run_agent("qa", "tests", qa_context(project))
    (project / "tests" / "test_new.py").write_text(TESTS)
    LocalPorts().commit(str(project), "001: tests", ["tests/test_new.py", INTERFACES])
    tracked = subprocess.run(["git", "-C", str(project), "ls-files"], check=True,
                             capture_output=True, text=True).stdout.splitlines()
    assert "tests/test_new.py" in tracked
    assert INTERFACES not in tracked


NESTED_SPEC = "docs/factory/auth/login/spec.md"  # a feature slug may hold "/"
NESTED = "docs/factory/auth/login/interfaces.md"


def tracked_files(project):
    return subprocess.run(["git", "-C", str(project), "ls-files"], check=True,
                          capture_output=True, text=True).stdout.splitlines()


def nested_repo(tmp_path):
    project = committed_repo(tmp_path)
    (project / NESTED_SPEC).parent.mkdir(parents=True)
    (project / NESTED_SPEC).write_text("# Spec\n")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "spec")
    LocalPorts(FakeAgent(output={"summary": "done"})).run_agent(
        "qa", "tests", {**qa_context(project), "spec_path": NESTED_SPEC})
    (project / "tests" / "test_new.py").write_text(TESTS)
    return project


def test_a_nested_feature_keeps_its_summary_out_of_changes_after_a_resume(tmp_path):
    project = nested_repo(tmp_path)
    assert (project / NESTED).exists()
    assert LocalPorts().changed_paths(str(project)) == ["tests/test_new.py"]


def test_a_nested_feature_never_commits_its_summary(tmp_path):
    project = nested_repo(tmp_path)
    LocalPorts().commit(str(project), "001: tests", ["tests/test_new.py", NESTED])
    tracked = tracked_files(project)
    assert "tests/test_new.py" in tracked and NESTED not in tracked


def head(project):
    return subprocess.run(["git", "-C", str(project), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout


def test_a_commit_of_only_the_summary_commits_nothing(tmp_path):
    project = committed_repo(tmp_path)
    LocalPorts(FakeAgent(output={"summary": "done"})).run_agent("qa", "tests", qa_context(project))
    (project / "app" / "human.py").write_text("x = 1\n")
    git(project, "add", "app/human.py")  # the human's own staged change
    before = head(project)
    LocalPorts().commit(str(project), "001: tests", [INTERFACES])
    assert head(project) == before
    staged = subprocess.run(["git", "-C", str(project), "diff", "--cached", "--name-only"],
                            check=True, capture_output=True, text=True).stdout.split()
    assert staged == ["app/human.py"]


def test_a_commit_holds_only_its_checked_paths_and_leaves_the_human_staging(tmp_path):
    project = committed_repo(tmp_path)
    (project / "app" / "human.py").write_text("x = 1\n")
    git(project, "add", "app/human.py")  # the human's own staged change
    (project / "tests" / "test_new.py").write_text(TESTS)
    LocalPorts().commit(str(project), "001: tests", ["tests/test_new.py"])
    shown = subprocess.run(["git", "-C", str(project), "show", "--name-only", "--format=",
                            "HEAD"], check=True, capture_output=True, text=True).stdout.split()
    assert shown == ["tests/test_new.py"]
    staged = subprocess.run(["git", "-C", str(project), "diff", "--cached", "--name-only"],
                            check=True, capture_output=True, text=True).stdout.split()
    assert staged == ["app/human.py"]


@pytest.mark.parametrize("linked", ["docs/factory", "docs/factory/login"])
def test_the_summary_is_never_written_through_a_linked_folder(tmp_path, linked):
    project = project_with_code(tmp_path)
    outside = tmp_path / "outside"
    (outside / "login").mkdir(parents=True)
    for path in (outside / "interfaces.md", outside / "login" / "interfaces.md"):
        path.write_text("untouched\n")
    real = project / linked
    for path in sorted(real.rglob("*"), reverse=True):
        path.unlink() if path.is_file() else path.rmdir()
    real.rmdir()
    os.symlink(outside / "login" if linked.endswith("login") else outside, real)
    try:
        LocalPorts(FakeAgent(output={"summary": "done"})).run_agent(
            "qa", "tests", qa_context(project))
    except (OSError, RuntimeError, ValueError):
        pass  # refusing is fine; writing outside the project is not
    for path in (outside / "interfaces.md", outside / "login" / "interfaces.md"):
        assert path.read_text() == "untouched\n"


CONFIG = '[tool.mutmut]\nsource_paths = ["app/"]\npytest_add_cli_args_test_selection = ["tests/"]\n'
SOURCE = '''import re

KEY = "far-constant-marker"


def normalize(name: str) -> str:
    if not name:
        raise ValueError("far-body-marker")
    lowered = name.lower()
    cleaned = re.sub(r"\\s+", " ", lowered)
    trimmed = cleaned.strip()
    limited = trimmed[:40]
    return limited
'''
ORIGINAL = "    limited = trimmed[:40]\n"
MUTATED = "    limited = trimmed[:41]\n"
NAME = "app.names.x_normalize__mutmut_1"


def show(name=NAME, path="app/names.py"):
    """What `mutmut show` prints: the whole function, original against mutant."""
    lines = SOURCE.splitlines(True)
    function = lines[lines.index("def normalize(name: str) -> str:\n"):]
    mutant = [MUTATED if line == ORIGINAL else line for line in function]
    return f"# {name}: survived\n" + "".join(
        difflib.unified_diff(function, mutant, path, path, n=100))


def mutation_project(tmp_path):
    project = tmp_path / "project"
    (project / "app").mkdir(parents=True)
    (project / "app" / "names.py").write_text(SOURCE)
    (project / "tests").mkdir()
    (project / "tests" / "test_names.py").write_text("def test_x(): pass\n")
    (project / "pyproject.toml").write_text(CONFIG)
    return project


def survivors_for_qa(tmp_path, monkeypatch, path="app/names.py"):
    stats = dict(killed=1, survived=1, total=0, no_tests=0, skipped=0, suspicious=0, timeout=0)
    report = {"run_code": 0, "no_mutants": False, "stats": stats,
              "results": f"{NAME}: survived\n", "diffs": {NAME: show(path=path)}}
    monkeypatch.setattr(container, "run_container", container_fake.MutationRun(report))
    task = {"id": "001", "path": "tasks/001-x.md", "sources": ["app/names.py"]}
    return LocalPorts().surviving_mutants(str(mutation_project(tmp_path)), task)


def test_qa_gets_the_file_line_and_fragment_of_each_survivor(tmp_path, monkeypatch):
    [survivor] = survivors_for_qa(tmp_path, monkeypatch)
    assert set(survivor) == {"name", "path", "line", "fragment"}
    assert survivor["name"] == NAME
    assert survivor["path"] == "app/names.py"
    assert survivor["line"] == SOURCE.splitlines(True).index(ORIGINAL) + 1
    assert "-" + ORIGINAL.rstrip("\n") in survivor["fragment"]
    assert "+" + MUTATED.rstrip("\n") in survivor["fragment"]


def test_qa_never_gets_the_whole_mutated_function(tmp_path, monkeypatch):
    [survivor] = survivors_for_qa(tmp_path, monkeypatch)
    text = repr(survivor)
    for far in ("far-body-marker", "far-constant-marker", "def normalize", "import re"):
        assert far not in text


def test_a_path_under_mutants_is_the_project_file(tmp_path, monkeypatch):
    [survivor] = survivors_for_qa(tmp_path, monkeypatch, path="mutants/app/names.py")
    assert survivor["path"] == "app/names.py"
    assert survivor["line"] == SOURCE.splitlines(True).index(ORIGINAL) + 1


@pytest.mark.parametrize("path", ["elsewhere/names.py", "../app/names.py", "/app/names.py"])
def test_an_unresolved_path_gives_no_line_and_only_the_changed_lines(tmp_path, monkeypatch, path):
    [survivor] = survivors_for_qa(tmp_path, monkeypatch, path=path)
    assert survivor["line"] is None
    lines = [line for line in survivor["fragment"].splitlines() if line]
    assert lines == ["-" + ORIGINAL.rstrip("\n"), "+" + MUTATED.rstrip("\n")]
