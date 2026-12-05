import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from orchestrator.domain import path_rules
from orchestrator.infrastructure import workspace

HOOK = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "developer_guard.py"
spec = importlib.util.spec_from_file_location("developer_guard", HOOK)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
check = guard.check


def path_check(tool, path, project, factory_dir=None):
    return check(tool, {"file_path": str(path)}, factory_dir and str(factory_dir),
                 project and str(project))


def test_reading_test_file_denied(tmp_path):
    assert path_check("Read", tmp_path / "tests" / "test_x.py", tmp_path)


def test_reading_source_allowed(tmp_path):
    assert path_check("Read", tmp_path / "src" / "app.py", tmp_path) is None


@pytest.mark.parametrize("name", [
    "test/helpers.py", "test_app.py", "app_test.py", "conftest.py", "pytest.ini", "tox.ini",
    "src/tests.py", "src/test.py", ".pytest.ini", "pytest.toml", ".pytest.toml",
    "src/__pycache__/app.cpython-315.pyc", ".pytest_cache/v/cache/lastfailed",
])
def test_other_test_paths_denied(tmp_path, name):
    assert path_check("Read", tmp_path / name, tmp_path)


def test_parent_folder_named_tests_does_not_block_project(tmp_path):
    project = tmp_path / "tests" / "proj"
    assert path_check("Read", project / "src" / "app.py", project) is None
    assert path_check("Write", project / "src" / "app.py", project) is None
    assert path_check("Read", project / "tests" / "test_x.py", project)


def test_symlink_into_tests_denied(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("")
    (tmp_path / "src").mkdir()
    link = tmp_path / "src" / "helper.py"
    link.symlink_to(tmp_path / "tests" / "test_x.py")
    assert path_check("Read", link, tmp_path)


def test_symlink_out_of_project_denied(tmp_path):
    project = tmp_path / "proj"
    (project / "src").mkdir(parents=True)
    (tmp_path / "secret.txt").write_text("")
    link = project / "src" / "helper.py"
    link.symlink_to(tmp_path / "secret.txt")
    assert path_check("Read", link, project)


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
def test_no_active_project_denies_file_tools(tmp_path, tool):
    assert "no active project" in path_check(tool, tmp_path / "src" / "app.py", None)


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
def test_paths_outside_project_denied(tmp_path, tool):
    project = tmp_path / "proj"
    assert path_check(tool, tmp_path / "other" / "app.py", project)
    assert path_check(tool, Path.home() / ".claude" / "projects" / "x.jsonl", project)


def test_developer_instructions_readable_but_not_writable(tmp_path):
    factory = tmp_path / "factory"
    project = tmp_path / "proj"
    developer_md = factory / "agents" / "developer.md"
    assert path_check("Read", developer_md, project, factory) is None
    assert path_check("Write", developer_md, project, factory)
    assert path_check("Edit", developer_md, project, factory)
    assert path_check("Read", factory / "agents" / "po.md", project, factory)


def test_global_rules_readable_only(tmp_path):
    factory = tmp_path / "factory"
    project = tmp_path / "proj"
    global_md = factory / "agents" / "global.md"
    global_md.parent.mkdir(parents=True)
    global_md.write_text("")
    assert path_check("Read", global_md, project, factory) is None
    assert path_check("Write", global_md, project, factory)
    assert path_check("Edit", global_md, project, factory)
    for tool in ("Glob", "Grep"):
        assert check(tool, {"pattern": "*", "path": str(global_md)}, str(factory), str(project))
    for other in ("agents", "agents/qa.md", "agents/global.md.bak", "global.md"):
        assert path_check("Read", factory / other, project, factory)


def test_writing_conftest_denied(tmp_path):
    assert path_check("Write", tmp_path / "conftest.py", tmp_path)


def test_pyproject_edit_denied_but_read_allowed(tmp_path):
    assert path_check("Edit", tmp_path / "pyproject.toml", tmp_path)
    assert path_check("Read", tmp_path / "pyproject.toml", tmp_path) is None


@pytest.mark.parametrize("name", [
    "setup.cfg", "AGENTS.md", "CLAUDE.md", ".mcp.json",
    ".git/config", ".github/workflows/ci.yml", ".claude/settings.json",
    ".gitattributes", "app/.GitAttributes",
])
def test_protected_files_write_denied(tmp_path, name):
    assert path_check("Write", tmp_path / name, tmp_path)


def test_writing_source_allowed(tmp_path):
    assert path_check("Write", tmp_path / "src" / "app.py", tmp_path) is None
    assert path_check("Edit", tmp_path / "src" / "app.py", tmp_path) is None


def test_writing_inside_factory_denied(tmp_path):
    factory = tmp_path / "factory"
    assert path_check("Write", factory / "scripts" / "make_tests.py", factory, factory)
    assert path_check("Write", tmp_path / "FACTORY" / "x.py", factory, factory)


@pytest.mark.parametrize("tool", ["WebFetch", "Task", "Agent", "subagenthandback"])
def test_other_tools_denied(tool):
    assert check(tool, {}, None, None)


def test_subagent_handback_allowed():
    assert check("SubagentHandback", {"message": "done"}, None, None) is None


@pytest.fixture
def factory(tmp_path):
    script = tmp_path / "factory" / "scripts" / "make_tests.py"
    script.parent.mkdir(parents=True)
    script.write_text("")
    return tmp_path / "factory"


def bash(command, factory_dir):
    return check("Bash", {"command": command}, factory_dir and str(factory_dir), None)


@pytest.mark.parametrize("project", ["/work/project", "../project", "~/project", "project"])
def test_factory_make_tests_command_allowed(factory, project):
    script = factory / "scripts" / "make_tests.py"
    assert bash(f"  python3 {script} {project}  ", factory) is None


def test_factory_script_via_dotdot_allowed(factory):
    script = f"{factory}/scripts/../scripts/make_tests.py"
    assert bash(f"python3 {script} project", factory) is None


@pytest.mark.parametrize("command", [
    "python3 scripts/make_tests.py project",
    "python3 ./scripts/make_tests.py project",
    "python3 ~/factory/scripts/make_tests.py project",
    "python3 /proj/src/scripts/make_tests.py project",
])
def test_other_script_paths_denied(factory, command):
    assert bash(command, factory)


def test_symlink_to_other_make_tests_denied(tmp_path, factory):
    other = tmp_path / "proj" / "src" / "scripts" / "make_tests.py"
    other.parent.mkdir(parents=True)
    other.write_text("")
    link = tmp_path / "link" / "scripts" / "make_tests.py"
    link.parent.mkdir(parents=True)
    link.symlink_to(other)
    assert bash(f"python3 {link} project", factory)


def test_make_tests_denied_without_factory_dir(factory):
    assert bash(f"python3 {factory / 'scripts' / 'make_tests.py'} project", None)


@pytest.mark.parametrize("args", [
    "--reset 5 project",
    "--full project",
    "project; cat tests/x",
    "project && ls",
    "project | cat",
    "$(cat x)",
    "project other",
    "",
    "project\nls",
])
def test_other_make_tests_args_denied(factory, args):
    assert bash(f"python3 {factory / 'scripts' / 'make_tests.py'} {args}", factory)


@pytest.mark.parametrize("command", [
    "cat tests/test_x.py",
    "python3 {script};ls project",
    "python3 {script} project;ls",
    "sh -c 'python3 {script} project'",
])
def test_other_commands_denied(factory, command):
    assert bash(command.format(script=factory / "scripts" / "make_tests.py"), factory)


@pytest.mark.parametrize("name", [
    "Tests/test_x.py", "TEST/helpers.py", "src/Test_app.py", "src/app_TEST.py",
    "src/app_test.PY", "CONFTEST.py", "Pytest.ini", "TOX.INI",
    "src/TESTS.py", "Pytest.TOML", "src/__PyCache__/x.pyc", ".PYTEST_CACHE/x",
])
def test_test_paths_denied_case_insensitively(tmp_path, name):
    assert path_check("Read", tmp_path / name, tmp_path)


@pytest.mark.parametrize("name", [
    ".Git/config", ".GITHUB/workflows/ci.yml", ".Claude/settings.json",
    "PyProject.toml", "SETUP.CFG", "agents.md", "Claude.md", ".MCP.json",
])
def test_protected_paths_denied_case_insensitively(tmp_path, name):
    assert path_check("Write", tmp_path / name, tmp_path)


def run_main(payload, env):
    env = {k: v for k, v in {**os.environ, **env}.items() if v is not None}
    return subprocess.run(
        [sys.executable, str(HOOK)], input=json.dumps(payload),
        capture_output=True, text=True, env=env,
    )


def read(path):
    return {"tool_name": "Read", "tool_input": {"file_path": str(path)}}


def activate(runs_dir, project):
    runs_dir.mkdir(parents=True)
    (runs_dir / "active.json").write_text(json.dumps({"project": str(project)}))


def test_main_allows_with_exit_0_and_no_output(tmp_path):
    activate(tmp_path / "factory" / ".runs", tmp_path / "proj")
    env = {"CLAUDE_PROJECT_DIR": str(tmp_path / "factory"), "FACTORY_RUNS_DIR": None}
    result = run_main(read(tmp_path / "proj" / "app.py"), env)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_main_honours_factory_runs_dir(tmp_path):
    activate(tmp_path / "runs", tmp_path / "proj")
    env = {"CLAUDE_PROJECT_DIR": str(tmp_path / "factory"),
           "FACTORY_RUNS_DIR": str(tmp_path / "runs")}
    assert run_main(read(tmp_path / "proj" / "app.py"), env).returncode == 0


def test_main_denies_with_exit_2_and_reason(tmp_path):
    activate(tmp_path / "factory" / ".runs", tmp_path / "proj")
    env = {"CLAUDE_PROJECT_DIR": str(tmp_path / "factory"), "FACTORY_RUNS_DIR": None}
    result = run_main(read(tmp_path / "proj" / "tests" / "test_x.py"), env)
    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr.strip() and "\n" not in result.stderr.strip()


@pytest.mark.parametrize("content", [None, "not json", "{}"])
def test_main_denies_without_readable_active_project(tmp_path, content):
    runs = tmp_path / "factory" / ".runs"
    runs.mkdir(parents=True)
    if content is not None:
        (runs / "active.json").write_text(content)
    env = {"CLAUDE_PROJECT_DIR": str(tmp_path / "factory"), "FACTORY_RUNS_DIR": None}
    result = run_main(read(tmp_path / "proj" / "app.py"), env)
    assert result.returncode == 2
    assert "no active project" in result.stderr


SEARCH_TOOLS = ["Glob", "Grep"]


def search(tool, path, project, factory_dir=None, **tool_input):
    tool_input.setdefault("pattern", "x")
    if path is not None:
        tool_input["path"] = str(path)
    return check(tool, tool_input, factory_dir and str(factory_dir), project and str(project))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "pkg" / "app.py").write_text("")
    (root / "tests").mkdir()
    (root / "tests" / "test_x.py").write_text("")
    return root


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("name", ["src", "src/pkg", "src/pkg/app.py"])
def test_search_in_source_allowed(project, tool, name):
    assert search(tool, project / name, project) is None


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_in_project_root_without_tests_allowed(tmp_path, tool):
    (tmp_path / "app.py").write_text("")
    assert search(tool, tmp_path, tmp_path) is None


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("path", [None, ""])
def test_search_without_path_denied(tmp_path, tool, path):
    assert search(tool, path, tmp_path)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("name", ["", "tests", "tests/test_x.py", "src/..", "src/missing"])
def test_search_in_forbidden_project_path_denied(project, tool, name):
    assert search(tool, f"{project}/{name}", project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("raw", ["src", "~", "{project}/src ", " {project}/src"])
def test_search_path_must_be_absolute_and_unpadded(project, monkeypatch, tool, raw):
    monkeypatch.chdir(project)
    (project / "src ").mkdir()
    assert search(tool, raw.format(project=project), project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_outside_project_denied(tmp_path, project, tool):
    (tmp_path / "other").mkdir()
    assert search(tool, tmp_path / "other", project)
    assert search(tool, tmp_path, project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_in_developer_instructions_denied(tmp_path, project, tool):
    developer_md = tmp_path / "factory" / "agents" / "developer.md"
    developer_md.parent.mkdir(parents=True)
    developer_md.write_text("")
    assert search(tool, developer_md, project, tmp_path / "factory")
    (project / "src" / "link.md").symlink_to(developer_md)
    assert search(tool, project / "src", project, tmp_path / "factory")


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_without_active_project_denied(project, tool):
    assert "no active project" in search(tool, project / "src", None)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("name", [
    "test_app.py", "app_test.py", "conftest.py", "pytest.ini", ".pytest.toml",
    "tests/helpers.py", "Test/helpers.py", "__pycache__/app.pyc", ".hidden/test_app.py",
])
def test_search_in_folder_with_nested_test_path_denied(project, tool, name):
    nested = project / "src" / "pkg" / "deep" / name
    nested.parent.mkdir(parents=True)
    nested.write_text("")
    assert search(tool, project / "src", project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("target", [
    "tests/test_x.py",  # a test file
    "tests",            # a test folder
    "",                 # a folder that contains tests
    "../secret.txt",    # outside the project
    "..",               # a folder outside the project
    "../missing",       # broken link outside the project
])
def test_search_in_folder_with_nested_forbidden_symlink_denied(tmp_path, project, tool, target):
    (tmp_path / "secret.txt").write_text("")
    (project / "src" / "pkg" / "helper").symlink_to(project / target)
    assert search(tool, project / "src", project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_follows_symlinked_folders(project, tool):
    (project / "lib").mkdir()
    (project / "lib" / "test_lib.py").write_text("")
    (project / "src" / "lib").symlink_to(project / "lib")
    assert search(tool, project / "src", project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_with_harmless_symlinks_and_cycle_allowed(project, tool):
    (project / "src" / "pkg" / "loop").symlink_to(project / "src")
    (project / "src" / "alias.py").symlink_to(project / "src" / "pkg" / "app.py")
    (project / "src" / "self").symlink_to(project / "src" / "self")
    assert search(tool, project / "src", project) is None


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_in_unlistable_folder_denied(project, monkeypatch, tool):
    def deny(path):
        raise PermissionError(path)
    monkeypatch.setattr(guard.os, "listdir", deny)
    assert search(tool, project / "src", project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
def test_search_denial_does_not_reveal_tests(project, tool):
    (project / "src" / "pkg" / "test_secret.py").write_text("")
    assert "secret" not in search(tool, project / "src", project)
    existing = search(tool, project / "tests" / "test_x.py", project)
    missing = search(tool, project / "tests" / "test_y.py", project)
    assert existing.replace("test_x", "test_y") == missing


@pytest.mark.parametrize("pattern", [
    "/etc/*", "~/x", "~", "../tests/*", "pkg/../../tests/*", "{..,pkg}/*",
    "pkg/{a,../tests}/*", "{/etc,pkg}/*", "{pkg,~}/*",
])
def test_escaping_glob_pattern_denied(project, pattern):
    assert search("Glob", project / "src", project, pattern=pattern)


@pytest.mark.parametrize("pattern", ["*", "**/*.py", "{pkg,lib}/*.{py,toml}", ".*", "a~b.py"])
def test_relative_glob_pattern_allowed(project, pattern):
    assert search("Glob", project / "src", project, pattern=pattern) is None


@pytest.mark.parametrize("pattern", ["a..b", "..", "/api/v1", "~", r"\.\./x", "{..,x}"])
def test_grep_regex_is_not_restricted(project, pattern):
    assert search("Grep", project / "src", project, pattern=pattern) is None


@pytest.mark.parametrize("file_glob", ["*.py", "**/*.{py,toml}", "../tests/*", "/etc/*"])
def test_grep_glob_only_filters_so_is_not_restricted(project, file_glob):
    assert search("Grep", project / "src", project, glob=file_glob) is None


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("name", ["tests\ufeff", "..\ufeff", "src\ufeff", "src\ufeff/pkg"])
def test_search_path_with_bom_denied(project, tool, name):
    (project / name).mkdir(parents=True, exist_ok=True)
    assert search(tool, f"{project}/{name}", project)


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
@pytest.mark.parametrize("name", ["src/app.py\ufeff", "\ufeffsrc/app.py", "src/..\ufeff/x"])
def test_file_path_with_bom_denied(tmp_path, tool, name):
    assert path_check(tool, f"{tmp_path}/{name}", tmp_path)


# APFS opens the real file for these: "\u017f" folds to "s" and "\ufb06" to "st".
@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
@pytest.mark.parametrize("name", [
    "te\u017fts/x.py", "te\ufb06/helpers.py", "src/te\ufb06_x.py", "src/app_te\ufb06.py",
    "confte\u017ft.py", "pyte\ufb06.ini", ".pyte\ufb06_cache/x",
])
def test_test_path_aliases_denied(tmp_path, tool, name):
    assert path_check(tool, tmp_path / name, tmp_path)


@pytest.mark.parametrize("name", [
    "AGENT\u017f.md", "\u017fetup.cfg", ".claude/\u017fettings.json",
])
def test_protected_path_aliases_write_denied(tmp_path, name):
    assert path_check("Write", tmp_path / name, tmp_path)


def test_writing_inside_factory_through_alias_denied(tmp_path):
    assert path_check("Write", tmp_path / "tool\u017f" / "x.py", tmp_path, tmp_path / "tools")


@pytest.mark.parametrize("project_name,path_name", [("st", "\ufb06"), ("\ufb06", "st")])
@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
def test_project_path_folding_preserves_access_decisions(tmp_path, project_name, path_name, tool):
    project = tmp_path / project_name
    assert path_check(tool, tmp_path / path_name / "src/app.py", project) is None
    assert path_check(tool, tmp_path / path_name / "tests/test_app.py", project)
    assert path_check(tool, tmp_path / f"{path_name}x" / "app.py", project)


GIT_PATHS = [".git", ".git/index", ".git/COMMIT_EDITMSG", ".git/logs/HEAD", ".GIT/config",
             "sub/.Git/index", "sub/.git"]


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write"])
@pytest.mark.parametrize("name", GIT_PATHS)
def test_git_paths_denied(tmp_path, tool, name):
    assert path_check(tool, tmp_path / name, tmp_path)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("name", GIT_PATHS)
def test_search_in_git_path_denied(project, tool, name):
    path = project / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    assert search(tool, path, project)


@pytest.mark.parametrize("tool", SEARCH_TOOLS)
@pytest.mark.parametrize("name", [".git/index", ".GIT/HEAD", ".git"])
def test_search_in_folder_containing_git_denied(project, tool, name):
    path = project / "src" / "pkg" / "vendor" / name
    path.parent.mkdir(parents=True)
    path.write_text("")
    assert search(tool, project / "src", project)


@pytest.mark.parametrize("tool", ["Read", *SEARCH_TOOLS])
def test_symlink_into_git_denied(project, tool):
    (project / ".git").mkdir()
    (project / ".git" / "index").write_text("")
    link = project / "src" / "index"
    link.symlink_to(project / ".git" / "index")
    if tool == "Read":
        assert path_check(tool, link, project)
    else:
        assert search(tool, project / "src", project)


@pytest.mark.parametrize("name", [".gitignore", ".github/workflows/ci.yml", "src/git/app.py"])
def test_git_lookalikes_readable(tmp_path, name):
    assert path_check("Read", tmp_path / name, tmp_path) is None


def test_path_rules_have_one_definition():
    rules = HOOK.parents[2] / "orchestrator" / "domain" / "path_rules.py"
    for function in (guard.is_test_path, guard.is_protected):
        assert Path(function.__code__.co_filename).resolve() == rules
    assert workspace.is_test_path is path_rules.is_test_path
    assert workspace.is_protected is path_rules.is_protected


@pytest.mark.parametrize("rules", [None, "def (", "raise SystemExit(0)", "x = 1"])
def test_main_denies_with_exit_2_when_the_path_rules_do_not_load(tmp_path, rules):
    hook = tmp_path / ".claude" / "hooks" / "developer_guard.py"
    hook.parent.mkdir(parents=True)
    shutil.copy(HOOK, hook)
    if rules is not None:
        (tmp_path / "orchestrator" / "domain").mkdir(parents=True)
        (tmp_path / "orchestrator" / "domain" / "path_rules.py").write_text(rules)
    result = subprocess.run([sys.executable, str(hook)], capture_output=True, text=True,
                            input=json.dumps(read(tmp_path / "app.py")))
    assert result.returncode == 2
    assert "path rules" in result.stderr


@pytest.mark.parametrize("tool", ["Edit", "Write"])
@pytest.mark.parametrize("name", ["orchestrator/domain/path_rules.py",
                                  "Orchestrator/DOMAIN/Path_Rules.py"])
def test_the_path_rules_file_is_write_protected(tmp_path, tool, name):
    assert path_check(tool, tmp_path / name, tmp_path)
    assert path_check("Read", tmp_path / name, tmp_path) is None


@pytest.mark.parametrize("name", ["path_rules.py", "app/path_rules.py", "domain/path_rules.py",
                                  "src/orchestrator/domain/path_rules.py"])
def test_other_path_rules_files_stay_writable(tmp_path, name):
    assert path_check("Write", tmp_path / name, tmp_path) is None


@pytest.mark.parametrize("payload", [
    "not json",
    "[]",
    '{"tool_name": "Read", "tool_input": null}',
    '{"tool_name": "Read", "tool_input": {"file_path": 5}}',
    '{"tool_name": "Read", "tool_input": {"file_path": "a\\u0000b"}}',
])
def test_main_denies_with_exit_2_when_the_check_fails(tmp_path, payload):
    activate(tmp_path / "factory" / ".runs", tmp_path / "proj")
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path / "factory")}
    env.pop("FACTORY_RUNS_DIR", None)
    result = subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True,
                            text=True, env=env)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "call denied" in result.stderr and "Traceback" not in result.stderr


@pytest.mark.parametrize("name", [
    "orchestrator/domain/path_rules/__init__.py", "orchestrator/domain/path_rules/__init__.pyc",
    "Orchestrator/Domain/PATH_RULES/sub/x.py", "orchestrator/domain/path_rules.so",
    *("orchestrator/domain/path_rules" + suffix
      for suffix in importlib.machinery.EXTENSION_SUFFIXES),
])
def test_files_that_would_shadow_the_path_rules_are_write_protected(tmp_path, name):
    assert path_check("Write", tmp_path / name, tmp_path)
    assert path_rules.is_protected(name.replace("/", os.sep))


@pytest.mark.parametrize("name", [
    "orchestrator/__init__.py", "orchestrator/domain/__init__.py",
    "orchestrator/domain/path_rules.pyi", "orchestrator/domain/path_rules_extra.py",
    "orchestrator/domain/path_rules_extra/__init__.py", "app/path_rules/__init__.py",
])
def test_neighbours_of_the_path_rules_stay_writable(tmp_path, name):
    assert path_check("Write", tmp_path / name, tmp_path) is None
