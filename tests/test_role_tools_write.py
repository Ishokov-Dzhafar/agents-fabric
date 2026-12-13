"""UT-7: the shared write tools, checked by role and stage at every call.

Assumed interface (extends `infrastructure.llm.role_tools`; contract
docs/plans/e5-tools-contract.md):

- `ToolContext(root, allowlist=None, api=False, deprecations=None)`: `deprecations` is the run's
  list that the factory passes; with None `deprecate_project_file` is left out of `toolset` and
  dispatch gives `unknown_tool`, recording nothing (fail closed).
- `toolset` of po/spec, po/tasks, qa/tests, qa/mutation, qa/acceptance and developer/code adds
  `write_project_file(path, content)`, `edit_project_file(path, old_text, new_text)` and
  `deprecate_project_file(path, reason)`; the Reviewer (CLI and API) gets none of them.
- Success is `{"ok": True, "data": {"path": path}, "error": None, "truncated": False}`.
- `deprecate_project_file` appends `{"path", "role", "stage", "reason"}` to `deprecations` and
  never touches the file.
- Writes go through a temporary file created with `os.open(..., O_EXCL | O_NOFOLLOW,
  dir_fd=...)` in the target's folder, `os.fsync`, then `os.replace` or `os.rename`.
"""
import os

import pytest

from infrastructure.llm.role_tools import ToolContext, dispatch, toolset

WRITE, EDIT, DEPRECATE = "write_project_file", "edit_project_file", "deprecate_project_file"
WRITE_OPS = {WRITE, EDIT, DEPRECATE}
WRITING_PAIRS = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
                 ("qa", "acceptance"), ("developer", "code")]
PO_PAIRS = [("po", "spec"), ("po", "tasks")]
QA_TEST_PAIRS = [("qa", "tests"), ("qa", "mutation")]
QA_PAIRS = [*QA_TEST_PAIRS, ("qa", "acceptance")]
DEV = ("developer", "code")
KIB = 1024
FILES = {"README.md": "hello\n", "AGENTS.md": "rules\n", "pyproject.toml": "[project]\n",
         "app/login.py": "def login():\n    return 1\n", "app/old.py": "old = 1\n",
         "conftest.py": "fixture = 1\n", "tests/test_login.py": "def test_x():\n    pass\n",
         "tasks/001-login.md": "task\n", "docs/factory/login/spec.md": "spec\n",
         "domain/path_rules.py": "rules = 1\n", ".github/workflows/ci.yml": "on: push\n",
         ".env": "SECRET_VALUE\n", "venv/lib.py": "lib = 1\n"}


def fail(code):
    return {"ok": False, "data": None, "error": {"code": code}, "truncated": False}


def done(path):
    return {"ok": True, "data": {"path": path}, "error": None, "truncated": False}


@pytest.fixture
def root(tmp_path):
    project = tmp_path / "project"
    for name, text in FILES.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("SECRET_VALUE\n")
    return project


def snapshot(top):
    """Every entry below `top` without following links: file bytes, link targets, folders."""
    state = {}
    for folder, dirs, files in os.walk(top):
        for name in dirs + files:
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, top)
            if os.path.islink(path):
                state[rel] = ("link", os.readlink(path))
            elif os.path.isdir(path):
                state[rel] = ("dir",)
            elif not os.path.isfile(path):
                state[rel] = ("special",)
            else:
                with open(path, "rb") as handle:
                    state[rel] = ("file", handle.read())
    return state


def call(role, stage, root, name, arguments, deprecations=None):
    return dispatch(role, stage, ToolContext(root=root, deprecations=deprecations), name,
                    arguments)


def write(role, stage, root, path, content="new = 1\n"):
    return call(role, stage, root, WRITE, {"path": path, "content": content})


def edit(role, stage, root, path, old_text, new_text):
    return call(role, stage, root, EDIT, {"path": path, "old_text": old_text, "new_text": new_text})


def deprecate(role, stage, root, path, deprecations, reason="replaced"):
    return call(role, stage, root, DEPRECATE, {"path": path, "reason": reason}, deprecations)


def assert_all_refused(role, stage, root, paths, code="forbidden_path"):
    """Write, edit and deprecate of each path give `code` and change nothing."""
    before, marks = snapshot(root.parent), []
    for path in paths:
        assert write(role, stage, root, path) == fail(code), (WRITE, path)
        assert edit(role, stage, root, path, "1", "2") == fail(code), (EDIT, path)
        assert deprecate(role, stage, root, path, marks) == fail(code), (DEPRECATE, path)
    assert snapshot(root.parent) == before and marks == []


def assert_writes(role, stage, root, path):
    assert write(role, stage, root, path, "first = 1\n") == done(path)
    assert (root / path).read_text() == "first = 1\n"
    assert write(role, stage, root, path, "second = 1\n") == done(path)
    assert edit(role, stage, root, path, "second", "third") == done(path)
    assert (root / path).read_text() == "third = 1\n"
    marks = []
    assert deprecate(role, stage, root, path, marks) == done(path)
    assert marks == [{"path": path, "role": role, "stage": stage, "reason": "replaced"}]
    assert (root / path).read_text() == "third = 1\n"


# Toolset


@pytest.mark.parametrize(("role", "stage"), WRITING_PAIRS)
def test_writing_stage_gets_the_strict_write_tools(root, role, stage):
    context = ToolContext(root=root, deprecations=[])
    tools = {tool["name"]: tool for tool in toolset(role, stage, context)}
    assert WRITE_OPS <= set(tools)
    assert set(tools[WRITE]["parameters"]["properties"]) == {"path", "content"}
    assert set(tools[EDIT]["parameters"]["properties"]) == {"path", "old_text", "new_text"}
    assert set(tools[DEPRECATE]["parameters"]["properties"]) == {"path", "reason"}
    for name in WRITE_OPS:
        params = tools[name]["parameters"]
        assert tools[name]["description"] and params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])
    assert "delete_project_file" not in tools


def test_reviewer_gets_no_write_tools(root):
    assert not WRITE_OPS & {t["name"] for t in toolset("reviewer", "review", ToolContext(root))}
    api = ToolContext(root=root, allowlist=frozenset({"README.md"}), api=True)
    assert not WRITE_OPS & {t["name"] for t in toolset("reviewer", "review", api)}


def test_reviewer_write_calls_are_unknown_and_change_nothing(root):
    before, marks = snapshot(root.parent), []
    api = ToolContext(root=root, allowlist=frozenset({"app/login.py"}), api=True,
                      deprecations=marks)
    for context in (ToolContext(root=root, deprecations=marks), api):
        for name, arguments in [(WRITE, {"path": "app/login.py", "content": "x"}),
                                (EDIT, {"path": "app/login.py", "old_text": "1", "new_text": "2"}),
                                (DEPRECATE, {"path": "app/old.py", "reason": "old"}),
                                ("delete_project_file", {"path": "app/old.py"})]:
            assert dispatch("reviewer", "review", context, name, arguments) \
                == fail("unknown_tool"), name
    assert snapshot(root.parent) == before and marks == []


@pytest.mark.parametrize(("role", "stage"), WRITING_PAIRS)
def test_delete_is_no_operation(root, role, stage):
    assert call(role, stage, root, "delete_project_file", {"path": "app/old.py"}) \
        == fail("unknown_tool")
    assert (root / "app/old.py").exists()


# PO


@pytest.mark.parametrize(("role", "stage"), PO_PAIRS)
@pytest.mark.parametrize("path", ["docs/factory/login/spec.md", "docs/factory/new/spec.md",
                                  "tasks/001-login.md", "tasks/002-new.md"])
def test_po_writes_specs_and_tasks(root, role, stage, path):
    assert_writes(role, stage, root, path)


@pytest.mark.parametrize(("role", "stage"), PO_PAIRS)
def test_po_writes_nothing_else(root, role, stage):
    assert_all_refused(role, stage, root, [
        "README.md", "AGENTS.md", "app/login.py", "docs/factory/login/notes.md",
        "docs/factory/spec.md", "docs/factory/a/b/spec.md", "docs/factory/login/sub/spec.md",
        "tasks/sub/001.md", "tasks/001.txt", "tasks/AGENTS.md", "tasks/CLAUDE.md",
        "tasks/.env.md", "tests/test_login.py", "pyproject.toml", ".github/workflows/ci.yml"])


# QA


@pytest.mark.parametrize(("role", "stage"), QA_TEST_PAIRS)
@pytest.mark.parametrize("path", ["tests/test_login.py", "tests/test_new.py",
                                  "tests/unit/deep/test_a.py", "tests/unit/conftest.py",
                                  "tests/helpers/factory.py", "test/test_y.py"])
def test_qa_writes_tests(root, role, stage, path):
    assert_writes(role, stage, root, path)


@pytest.mark.parametrize(("role", "stage"), QA_PAIRS)
def test_qa_writes_only_below_a_top_tests_folder(root, role, stage):
    write_files = {"pytest.ini": "[pytest]\n", "tox.ini": "[tox]\n", "app/conftest.py": "a = 1\n",
                   "app/test_x.py": "a = 1\n", "pkg/tests.py": "a = 1\n",
                   "pkg/test/helpers.py": "a = 1\n"}
    for name, text in write_files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    assert_all_refused(role, stage, root, [
        "conftest.py", *write_files, "app/test_new.py", "pkg/tests/test_new.py",
        "Tests/test_x.py", "TEST/test_y.py"])


@pytest.mark.parametrize(("role", "stage"), QA_TEST_PAIRS)
def test_qa_tests_and_mutation_write_only_tests(root, role, stage):
    assert_all_refused(role, stage, root, [
        "app/login.py", "app/old.py", "README.md", "pyproject.toml", "tasks/001-login.md",
        "tasks/new.md", "docs/factory/login/spec.md", "tests/AGENTS.md", "tests/pyproject.toml",
        "tests/.claude/settings.json", ".github/test_ci.py", ".claude/test_x.py",
        "tests/.env", "tests/server.pem"])


def test_qa_acceptance_also_writes_tasks(root):
    assert_writes("qa", "acceptance", root, "tasks/007-bug.md")
    assert_all_refused("qa", "acceptance", root, [
        "app/login.py", "app/old.py", "README.md", "docs/factory/login/spec.md",
        "tasks/sub/007.md", "tasks/AGENTS.md", ".github/workflows/ci.yml", "pyproject.toml",
        "tests/CLAUDE.md"])


# Developer


@pytest.mark.parametrize("path", ["app/login.py", "app/new.py", "app/pkg/deep/mod.py",
                                  "README.md", "docs/guide.md"])
def test_developer_writes_code(root, path):
    assert_writes(*DEV, root, path)


def test_developer_never_writes_tests_settings_or_factory_paths(root):
    assert_all_refused(*DEV, root, [
        "tests/test_login.py", "tests/new.py", "app/test_x.py", "app/x_test.py", "conftest.py",
        "pytest.ini", "tox.ini", "domain/path_rules.py", "domain/path_rules/__init__.py",
        "pyproject.toml", "setup.cfg", "AGENTS.md", "app/CLAUDE.md", ".mcp.json",
        ".gitattributes", ".github/workflows/ci.yml", ".claude/settings.json", ".git/config",
        "app/.git/x.py", "tasks/001-login.md", "tasks/new.md", "docs/factory/login/spec.md",
        "docs/factory/x.md", "venv/lib.py", "venv/new/x.py", "app/.venv/x.py",
        "node_modules/pkg/index.js"])


@pytest.mark.parametrize("path", ["Tests/test_x.py", "TESTS/x.py", "app/Test_X.py",
                                  "AGENTS.MD", "Claude.md", "app/.GIT/x.py", ".GIT/HEAD",
                                  ".Claude/settings.json", "PyProject.toml", "Tasks/001.md",
                                  "Docs/Factory/x.md", "VENV/x.py", "Domain/Path_Rules.py"])
def test_case_variants_do_not_bypass_rules(root, path):
    assert_all_refused(*DEV, root, [path])


@pytest.mark.parametrize(("role", "stage"), WRITING_PAIRS)
@pytest.mark.parametrize("path", [".env", ".env.local", ".ENV", "server.pem", "certs/a.key",
                                  "id_rsa", "keys/id_ed25519.bak", ".netrc", ".npmrc",
                                  ".pypirc", "credentials.json", "tests/.env",
                                  "tests/id_rsa", "tasks/server.key"])
def test_secret_names_are_never_written(root, role, stage, path):
    assert_all_refused(role, stage, root, [path])


# Path syntax, links and special files


@pytest.mark.parametrize(("role", "stage"), [DEV, ("qa", "tests"), ("po", "spec")])
@pytest.mark.parametrize("path", ["../outside/secret.txt", "../outside/new.py",
                                  "app/../README.md", "tests/../app/x.py", "./app/x.py",
                                  "app//x.py", "/etc/x.py", "/tmp/x.py", "", "app/x.py\x00",
                                  "﻿app/x.py", "app/", "a" * 1025])
def test_unsafe_path_syntax_is_forbidden(root, role, stage, path):
    assert_all_refused(role, stage, root, [path])


def test_absolute_path_inside_root_is_forbidden(root):
    assert_all_refused(*DEV, root, [str(root / "app" / "login.py"), str(root / "app" / "n.py")])


def test_rule_denials_never_touch_the_filesystem(root, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("filesystem touched")

    marks = []
    with monkeypatch.context() as patch:
        for name in ("open", "stat", "lstat", "mkdir", "makedirs", "replace", "rename",
                     "scandir", "listdir"):
            patch.setattr(os, name, boom)
        results = [write(*DEV, root, "tests/absent.py"), write(*DEV, root, "venv/x.py"),
                   edit(*DEV, root, "tasks/001-login.md", "task", "x"),
                   deprecate(*DEV, root, "tests/test_login.py", marks),
                   write("qa", "tests", root, "app/absent.py"),
                   write("po", "spec", root, "docs/factory/login/notes.md"),
                   write("po", "spec", root, "../outside/x.md"),
                   write("reviewer", "review", root, "app/x.py")]
    assert [r["error"]["code"] for r in results] == ["forbidden_path"] * 7 + ["unknown_tool"]
    assert marks == []


def test_symlinked_file_is_refused_and_target_untouched(root):
    outside = root.parent / "outside"
    (root / "app" / "out.py").symlink_to(outside / "secret.txt")
    (root / "app" / "alias.py").symlink_to(root / "app" / "login.py")
    (root / "tests" / "link").symlink_to(root / "tests" / "test_login.py")
    (root / "app" / "dangling.py").symlink_to(outside / "absent.py")
    assert_all_refused(*DEV, root, ["app/out.py", "app/alias.py", "app/dangling.py"])
    assert_all_refused("qa", "tests", root, ["tests/link"])
    assert not (outside / "absent.py").exists()


def test_symlinked_parent_folder_is_refused_and_target_untouched(root):
    outside = root.parent / "outside"
    (root / "app" / "outdir").symlink_to(outside)
    (root / "tests" / "outdir").symlink_to(outside)
    (root / "lib").symlink_to(root / "app")
    assert_all_refused(*DEV, root, ["app/outdir/secret.txt", "app/outdir/new.py",
                                    "app/outdir/deep/new.py", "lib/login.py", "lib/new.py"])
    assert_all_refused("qa", "tests", root, ["tests/outdir/test_x.py"])
    assert sorted(os.listdir(outside)) == ["secret.txt"]


def test_hardlinked_file_is_refused(root):
    os.link(root / "app" / "login.py", root / "app" / "hard.py")
    assert_all_refused(*DEV, root, ["app/hard.py", "app/login.py"])


def test_fifo_and_folder_are_not_files(root):
    os.mkfifo(root / "app" / "pipe")
    assert_all_refused(*DEV, root, ["app/pipe", "app", "docs/factory/login"])


def test_parent_that_is_a_file_is_refused(root):
    before = snapshot(root.parent)
    assert not write(*DEV, root, "app/login.py/x.py")["ok"]
    assert snapshot(root.parent) == before


def test_missing_folders_are_created_only_inside_the_allowed_area(root):
    assert write(*DEV, root, "app/a/b/c.py") == done("app/a/b/c.py")
    assert write("po", "spec", root, "docs/factory/new/spec.md") \
        == done("docs/factory/new/spec.md")
    assert write("qa", "tests", root, "tests/a/b/test_c.py") == done("tests/a/b/test_c.py")
    before = snapshot(root.parent)
    for role, stage, path in [(*DEV, "newdir/.claude/x.py"), (*DEV, "lib/.github/x.py"),
                              (*DEV, "pkg/venv/x.py"), (*DEV, "pkg/tests/x.py"),
                              ("po", "spec", "docs/factory/new/sub/spec.md"),
                              ("qa", "tests", "tests/.git/test_x.py"),
                              ("qa", "tests", "newdir/.claude/test_x.py")]:
        assert write(role, stage, root, path) == fail("forbidden_path"), path
    assert snapshot(root.parent) == before


# Content and limits


def test_write_creates_overwrites_and_leaves_exactly_the_target(root):
    before = set(os.listdir(root / "app"))
    assert write(*DEV, root, "app/new.py", "a = 1\n") == done("app/new.py")
    assert set(os.listdir(root / "app")) == before | {"new.py"}
    assert write(*DEV, root, "app/login.py", "") == done("app/login.py")
    assert (root / "app" / "login.py").read_text() == ""
    assert set(os.listdir(root / "app")) == before | {"new.py"}


def test_write_keeps_utf8_exactly(root):
    assert write(*DEV, root, "app/u.py", "x = 'ПРИВЕТ ✓'\r\n") == done("app/u.py")
    assert (root / "app" / "u.py").read_bytes() == "x = 'ПРИВЕТ ✓'\r\n".encode()


def test_write_content_limits(root):
    assert write(*DEV, root, "app/max.py", "x" * (256 * KIB)) == done("app/max.py")
    before = snapshot(root.parent)
    for content, code in [("x" * (256 * KIB + 1), "invalid_arguments"),
                          ("я" * (128 * KIB + 1), "invalid_arguments"),
                          ("x" * (330 * KIB), "tool_limit"), ("a\x00b", "invalid_arguments"),
                          ("bad\udcff", "invalid_arguments"), (b"x", "invalid_arguments"),
                          (None, "invalid_arguments")]:
        assert write(*DEV, root, "app/login.py", content) == fail(code), repr(content)[:20]
    assert snapshot(root.parent) == before


@pytest.mark.parametrize(("name", "arguments"), [
    (WRITE, {"path": "app/login.py"}),
    (WRITE, {"path": "app/login.py", "content": "x", "mode": "a"}),
    (EDIT, {"path": "app/login.py", "old_text": "1"}),
    (EDIT, {"path": "app/login.py", "old_text": "1", "new_text": "2", "count": 2}),
    (EDIT, {"path": "app/login.py", "old_text": "", "new_text": "2"}),
    (EDIT, {"path": "app/login.py", "old_text": "x" * (64 * KIB + 1), "new_text": "2"}),
    (EDIT, {"path": "app/login.py", "old_text": "1", "new_text": "x" * (64 * KIB + 1)}),
    (EDIT, {"path": "app/login.py", "old_text": "1", "new_text": "a\x00"}),
    (EDIT, {"path": "app/login.py", "old_text": 1, "new_text": "2"}),
    (DEPRECATE, {"path": "app/old.py"}),
    (DEPRECATE, {"path": "app/old.py", "reason": ""}),
    (DEPRECATE, {"path": "app/old.py", "reason": "r" * 501}),
    (DEPRECATE, {"path": "app/old.py", "reason": 5}),
    (DEPRECATE, {"path": "app/old.py", "reason": "r", "x": 1}),
])
def test_bad_write_arguments_are_invalid(root, name, arguments):
    before, marks = snapshot(root.parent), []
    assert call(*DEV, root, name, arguments, marks) == fail("invalid_arguments")
    assert snapshot(root.parent) == before and marks == []


def test_edit_replaces_the_single_exact_match(root):
    assert edit(*DEV, root, "app/login.py", "return 1", "return 2") == done("app/login.py")
    assert (root / "app" / "login.py").read_text() == "def login():\n    return 2\n"
    assert edit(*DEV, root, "app/login.py", "    return 2\n", "") == done("app/login.py")
    assert (root / "app" / "login.py").read_text() == "def login():\n"


def test_edit_accepts_the_largest_texts(root):
    old = "o" * (64 * KIB)
    (root / "app" / "big.py").write_text(f"a{old}b")
    assert edit(*DEV, root, "app/big.py", old, "n" * (64 * KIB)) == done("app/big.py")
    assert (root / "app" / "big.py").read_text() == f"a{'n' * 64 * KIB}b"


@pytest.mark.parametrize("old_text", ["absent", "= 1", "RETURN 1"])
def test_edit_without_a_single_match_is_a_conflict(root, old_text):
    (root / "app" / "login.py").write_text("a = 1\nb = 1\nreturn 1\n")
    before = snapshot(root.parent)
    assert edit(*DEV, root, "app/login.py", old_text, "2") == fail("conflict")
    assert snapshot(root.parent) == before


def test_edit_result_over_one_mib_is_refused(root):
    (root / "app" / "big.py").write_text("x" * (1024 * KIB - 4) + "END\n")
    before = snapshot(root.parent)
    assert edit(*DEV, root, "app/big.py", "END", "y" * (64 * KIB)) == fail("tool_limit")
    assert snapshot(root.parent) == before


def test_edit_of_missing_or_non_text_file(root):
    (root / "app" / "bin.py").write_bytes(b"\xff\xfe1")
    (root / "app" / "nul.py").write_bytes(b"a\x001")
    before = snapshot(root.parent)
    assert edit(*DEV, root, "app/absent.py", "1", "2") == fail("not_found")
    assert edit(*DEV, root, "app/bin.py", "1", "2") == fail("unsupported_file")
    assert edit(*DEV, root, "app/nul.py", "1", "2") == fail("unsupported_file")
    assert snapshot(root.parent) == before


# Atomicity, stale versions and partial failure


def exclusive_open_hook(monkeypatch, action):
    """Run `action` once when the tool creates its temporary file."""
    real = os.open

    def hooked(path, flags, *args, **kwargs):
        if flags & os.O_EXCL and not hooked.fired:
            hooked.fired = True
            action()
        return real(path, flags, *args, **kwargs)

    hooked.fired = False
    monkeypatch.setattr(os, "open", hooked)
    return hooked


def test_edit_of_a_rewritten_file_is_a_conflict(root, monkeypatch):
    target = root / "app" / "login.py"
    hook = exclusive_open_hook(monkeypatch, lambda: target.write_text("changed meanwhile, x\n"))
    result = edit(*DEV, root, "app/login.py", "return 1", "return 2")
    monkeypatch.undo()
    assert hook.fired and result == fail("conflict")
    assert target.read_text() == "changed meanwhile, x\n"
    assert sorted(os.listdir(root / "app")) == ["login.py", "old.py"]


def test_edit_of_a_replaced_file_is_a_conflict(root, monkeypatch):
    target = root / "app" / "login.py"

    def swap():
        other = root / "other.tmp"
        other.write_text("def login():\n    return 9\n")
        os.rename(other, target)

    hook = exclusive_open_hook(monkeypatch, swap)
    result = edit(*DEV, root, "app/login.py", "return 1", "return 2")
    monkeypatch.undo()
    assert hook.fired and result == fail("conflict")
    assert target.read_text() == "def login():\n    return 9\n"
    assert sorted(os.listdir(root / "app")) == ["login.py", "old.py"]


@pytest.mark.parametrize("failing", ["fsync", "rename"])
@pytest.mark.parametrize(("name", "path", "arguments"), [
    (WRITE, "app/login.py", {"content": "new = 1\n"}),
    (WRITE, "app/fresh.py", {"content": "new = 1\n"}),
    (EDIT, "app/login.py", {"old_text": "return 1", "new_text": "return 2"}),
])
def test_partial_failure_keeps_the_original_and_no_temp_file(root, monkeypatch, failing, name,
                                                             path, arguments):
    def boom(*args, **kwargs):
        raise OSError(28, "No space left on device")

    before = snapshot(root.parent)
    with monkeypatch.context() as patch:
        if failing == "fsync":
            patch.setattr(os, "fsync", boom)
        else:
            patch.setattr(os, "replace", boom)
            patch.setattr(os, "rename", boom)
        result = call(*DEV, root, name, {"path": path, **arguments})
    assert result == fail("internal_error")
    assert snapshot(root.parent) == before


def test_failure_message_is_never_returned(root, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("SECRET_VALUE")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", boom)
        result = write(*DEV, root, "app/login.py", "SECRET_VALUE")
    assert result == fail("internal_error") and "SECRET_VALUE" not in repr(result)


# Deprecation list


def test_deprecate_records_without_touching_the_file(root):
    marks, before = [], snapshot(root.parent)
    assert deprecate(*DEV, root, "app/old.py", marks, "moved to app/login.py") \
        == done("app/old.py")
    assert deprecate(*DEV, root, "app/old.py", marks, "still unused") == done("app/old.py")
    assert deprecate("qa", "tests", root, "tests/test_login.py", marks, "r" * 500) \
        == done("tests/test_login.py")
    assert marks == [
        {"path": "app/old.py", "role": "developer", "stage": "code",
         "reason": "moved to app/login.py"},
        {"path": "app/old.py", "role": "developer", "stage": "code", "reason": "still unused"},
        {"path": "tests/test_login.py", "role": "qa", "stage": "tests", "reason": "r" * 500}]
    assert snapshot(root.parent) == before


@pytest.mark.parametrize(("role", "stage", "path", "code"), [
    (*DEV, "app/absent.py", "not_found"),
    (*DEV, "tests/test_login.py", "forbidden_path"),
    (*DEV, "tests/absent.py", "forbidden_path"),
    ("po", "spec", "README.md", "forbidden_path"),
    ("qa", "acceptance", "app/old.py", "forbidden_path"),
    ("qa", "tests", "tests/absent.py", "not_found"),
    ("po", "tasks", "tasks/absent.md", "not_found"),
])
def test_deprecate_refusals_record_nothing(root, role, stage, path, code):
    marks, before = [], snapshot(root.parent)
    assert deprecate(role, stage, root, path, marks) == fail(code)
    assert marks == [] and snapshot(root.parent) == before


@pytest.mark.parametrize(("role", "stage"), WRITING_PAIRS)
def test_deprecate_without_a_list_is_hidden_and_unknown(root, role, stage):
    names = {tool["name"] for tool in toolset(role, stage, ToolContext(root=root))}
    assert DEPRECATE not in names and {WRITE, EDIT} <= names
    before = snapshot(root.parent)
    for path in ("app/old.py", "tests/test_login.py", "tasks/001-login.md"):
        assert call(role, stage, root, DEPRECATE, {"path": path, "reason": "old"}) \
            == fail("unknown_tool"), path
    assert snapshot(root.parent) == before


# Review findings


@pytest.mark.parametrize("char", ["\n", '"', "\\"])
def test_content_size_is_measured_decoded_not_json_escaped(root, char):
    assert write(*DEV, root, "app/escaped.py", char * (200 * KIB)) == done("app/escaped.py")
    assert (root / "app" / "escaped.py").read_bytes() == char.encode() * (200 * KIB)
    before = snapshot(root.parent)
    assert write(*DEV, root, "app/login.py", char * (256 * KIB + 1)) \
        == fail("invalid_arguments")
    assert snapshot(root.parent) == before


@pytest.mark.parametrize("char", ["\n", "\r", "\t", "\x1b", "\x00", "\x7f", "\x85", " ",
                                  " "])
def test_deprecate_reason_is_one_printable_line(root, char):
    marks, before = [], snapshot(root.parent)
    assert deprecate(*DEV, root, "app/old.py", marks, f"moved{char}elsewhere") \
        == fail("invalid_arguments")
    assert marks == [] and snapshot(root.parent) == before


def test_long_file_name_is_written_without_temp_leftovers(root):
    name = "a" * 247 + ".py"
    path = f"app/{name}"
    before = set(os.listdir(root / "app"))
    assert write(*DEV, root, path, "a = 1\n") == done(path)
    assert edit(*DEV, root, path, "a = 1", "a = 2") == done(path)
    assert (root / path).read_text() == "a = 2\n"
    assert set(os.listdir(root / "app")) == before | {name}


def test_parent_folder_race_is_a_conflict(root, monkeypatch):
    def race(*args, **kwargs):
        raise FileExistsError(17, "File exists")

    before = snapshot(root.parent)
    with monkeypatch.context() as patch:
        patch.setattr(os, "mkdir", race)
        result = write(*DEV, root, "app/newdir/x.py")
    assert result == fail("conflict")
    assert snapshot(root.parent) == before


def test_edit_of_a_same_size_change_with_mtime_restored_is_a_conflict(root, monkeypatch):
    target = root / "app" / "login.py"

    def rewrite_in_place():
        stat = os.stat(target)
        with open(target, "r+b") as handle:
            handle.write(b"DEF")
        os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    hook = exclusive_open_hook(monkeypatch, rewrite_in_place)
    result = edit(*DEV, root, "app/login.py", "return 1", "return 2")
    monkeypatch.undo()
    assert hook.fired and result == fail("conflict")
    assert target.read_text() == "DEF login():\n    return 1\n"
    assert sorted(os.listdir(root / "app")) == ["login.py", "old.py"]


@pytest.mark.parametrize(("role", "stage", "path"), [
    ("po", "spec", "Tasks/x.md"), ("po", "spec", "tasks/X.MD"),
    ("po", "tasks", "Docs/Factory/x/spec.md"), ("po", "tasks", "docs/factory/x/SPEC.MD"),
    ("po", "spec", "DOCS/factory/login/spec.md"), ("qa", "acceptance", "Tasks/x.md"),
    ("qa", "acceptance", "tasks/X.Md"),
])
def test_allow_rules_are_case_exact(root, role, stage, path):
    assert_all_refused(role, stage, root, [path])
