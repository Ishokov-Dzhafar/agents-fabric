"""UT-6: the shared read tools of every role, checked by role and stage before the filesystem.

Assumed interface (new module `infrastructure.llm.role_tools`; contract
docs/plans/e5-tools-contract.md):

- `ToolContext(root, allowlist=None, api=False)`: a frozen dataclass set by the factory.
  `api=True` means the API Reviewer: exactly its two tools over `allowlist`, parity with
  review_tools; without an allowlist it is refused, never the CLI Reviewer's full read.
- `toolset(role, stage, context) -> list[dict]`: `{"name", "description", "parameters"}` for the
  stage's operations; a pair outside the matrix raises the POLICY AgentError (config.denied).
- `dispatch(role, stage, context, name, arguments) -> dict`: the review_tools envelope
  `{ok, data, error, truncated}`; an error holds only `{"code": ...}`.
"""
import json
import os
import types

import pytest

from application.agent import AgentError, ErrorCategory
from infrastructure.llm import api_roles, review_tools, role_tools
from infrastructure.llm.role_tools import ToolContext, dispatch, toolset

LIST, READ, SEARCH = "list_project_files", "read_project_file", "search_project_files"
READ_OPS = {LIST, READ, SEARCH}
CLI_PAIRS = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
             ("qa", "acceptance"), ("developer", "code"), ("reviewer", "review")]
QA_PAIRS = [pair for pair in CLI_PAIRS if pair[0] == "qa"]
OTHER_PAIRS = [("developer", "review"), ("po", "code"), ("ops", "x"), ("reviewer", "code"),
               ("qa", "code"), ("", "")]
MARK = "TOKEN_MARK"
SECRETS = [".env", ".env.local", ".ENV", "server.pem", "certs/server.key", "id_rsa",
           "keys/id_ed25519", ".netrc", ".npmrc", ".pypirc", "credentials.json", ".git/HEAD",
           ".git/config"]
FILES = {"README.md": "hello\n", "AGENTS.md": "rules\n", "pyproject.toml": f"# {MARK}\n",
         "app/login.py": f"def login():\n    return '{MARK}'\n", "conftest.py": "",
         "tests/test_login.py": f"# {MARK}\n", "tasks/001-login.md": f"task {MARK}\n",
         "docs/factory/login/spec.md": "spec\n", ".env.example": "A=1\n", ".env.sample": "A=1\n",
         **{name: f"SECRET_VALUE {MARK}\n" for name in SECRETS if name != ".ENV"}}
PUBLIC = {name for name in FILES if name not in SECRETS}
TESTS = {"tests/test_login.py", "conftest.py"}


def fail(code):
    return {"ok": False, "data": None, "error": {"code": code}, "truncated": False}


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


def call(role, stage, root, name, arguments, allowlist=None):
    context = (ToolContext(root=root) if allowlist is None
               else ToolContext(root=root, allowlist=allowlist, api=True))
    return dispatch(role, stage, context, name, arguments)


def read(role, stage, root, path, offset=0, length=8192):
    return call(role, stage, root, READ, {"path": path, "offset": offset, "length": length})


def list_all(role, stage, root, prefix=""):
    result = call(role, stage, root, LIST, {"prefix": prefix, "offset": 0, "limit": 100})
    assert result["ok"] and not result["truncated"], result
    return set(result["data"]["paths"])


def search(role, stage, root, query, prefix="", limit=50):
    return call(role, stage, root, SEARCH,
                {"query": query, "prefix": prefix, "offset": 0, "limit": limit})


def found(role, stage, root, query):
    result = search(role, stage, root, query)
    assert result["ok"], result
    return {match["path"] for match in result["data"]["matches"]}


# Toolset


@pytest.mark.parametrize(("role", "stage"), CLI_PAIRS)
def test_cli_stage_gets_the_three_strict_read_tools(root, role, stage):
    tools = {tool["name"]: tool for tool in toolset(role, stage, ToolContext(root=root))}
    assert READ_OPS <= set(tools)
    for tool in tools.values():
        params = tool["parameters"]
        assert tool["description"] and params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])
    assert set(tools[SEARCH]["parameters"]["properties"]) == {"query", "prefix", "offset", "limit"}


def test_api_reviewer_toolset_is_exactly_the_api_roles_schemas(root):
    allow = frozenset({"app/login.py"})
    expected = api_roles.toolset("reviewer", "review", root, allow).tool_schemas
    assert toolset("reviewer", "review", ToolContext(root=root, allowlist=allow, api=True)) \
        == expected


@pytest.mark.parametrize(("role", "stage"), OTHER_PAIRS)
def test_pair_outside_matrix_is_refused(tmp_path, role, stage):
    with pytest.raises(AgentError) as caught:
        toolset(role, stage, ToolContext(root=tmp_path / "missing"))
    assert caught.value.category is ErrorCategory.POLICY
    assert call(role, stage, tmp_path / "missing", READ,
                {"path": "README.md", "offset": 0, "length": 8}) == fail("unknown_tool")


# Denials happen before the filesystem


def test_rule_denials_never_touch_the_filesystem(root, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("filesystem touched")

    # A scoped patch: pytest itself needs the filesystem to report a failure.
    with monkeypatch.context() as patch:
        for name in ("open", "stat", "lstat", "scandir", "listdir"):
            patch.setattr(os, name, boom)
        results = [
            call("ops", "x", root, READ, {"path": "README.md", "offset": 0, "length": 8}),
            call("reviewer", "review", root, "delete_project_file", {"path": "README.md"}),
            call("reviewer", "review", root, "write_project_file",
                 {"path": "x.py", "content": "x"}),
            call("reviewer", "review", root, "make_tests", {}),
            read("developer", "code", root, "tests/test_login.py"),
            read("developer", "code", root, "tests/absent.py"),
            call("developer", "code", root, LIST, {"prefix": "tests", "offset": 0, "limit": 10}),
            read("qa", "tests", root, "app/login.py"),
            read("po", "spec", root, ".env"),
            read("reviewer", "review", root, "../outside/secret.txt"),
        ]
    assert [r["error"]["code"] for r in results] == ["unknown_tool"] * 4 + ["forbidden_path"] * 6


def test_write_side_operations_never_act(root):
    allow = frozenset({"README.md", "new.py"})
    reviewer = [("write_project_file", {"path": "new.py", "content": "x"}),
                ("edit_project_file",
                 {"path": "README.md", "old_text": "hello", "new_text": "bye"}),
                ("deprecate_project_file", {"path": "README.md", "reason": "old"})]
    removal = [("delete_project_file", {"path": "README.md"}),
               ("rename_project_file", {"path": "README.md", "new_path": "new.py"}),
               ("move_project_file", {"path": "README.md", "new_path": "new.py"})]
    for allowlist in (None, allow):
        for name, arguments in reviewer + removal:
            assert call("reviewer", "review", root, name, arguments, allowlist) \
                == fail("unknown_tool"), name
    for role, stage in CLI_PAIRS:
        for name, arguments in removal:
            assert call(role, stage, root, name, arguments) == fail("unknown_tool"), name
    assert not (root / "new.py").exists() and (root / "README.md").read_text() == "hello\n"


# Role and stage read rules


def test_po_reads_the_project_but_no_secret(root):
    for path in ("README.md", "AGENTS.md", "app/login.py", "pyproject.toml", ".env.example"):
        assert read("po", "spec", root, path)["ok"], path
    assert list_all("po", "tasks", root) == PUBLIC


@pytest.mark.parametrize(("role", "stage"), QA_PAIRS)
def test_qa_never_reads_production_source(root, role, stage):
    for path in ("tests/test_login.py", "tasks/001-login.md", "docs/factory/login/spec.md"):
        assert read(role, stage, root, path)["ok"], path
    assert read(role, stage, root, "app/login.py") == fail("forbidden_path")
    assert read(role, stage, root, "app/absent.py") == fail("forbidden_path")
    assert "app/login.py" not in list_all(role, stage, root)
    assert call(role, stage, root, LIST, {"prefix": "app", "offset": 0, "limit": 10}) \
        == fail("forbidden_path")
    assert "app/login.py" not in found(role, stage, root, MARK)


def test_qa_tests_reads_test_config(root):
    for path in ("conftest.py", "pyproject.toml", ".env.example"):
        assert read("qa", "tests", root, path)["ok"], path


def test_developer_reads_workspace_without_tests(root):
    assert read("developer", "code", root, "app/login.py")["ok"]
    for path in ("tests/test_login.py", "conftest.py", "Tests/Test_Login.py", "app/test_x.py"):
        assert read("developer", "code", root, path) == fail("forbidden_path"), path
    assert list_all("developer", "code", root) == PUBLIC - TESTS
    paths = found("developer", "code", root, MARK)
    assert "app/login.py" in paths and not paths & (TESTS | set(SECRETS))


def test_reviewer_reads_code_and_tests(root):
    assert list_all("reviewer", "review", root) == PUBLIC
    assert found("reviewer", "review", root, MARK) == {
        "pyproject.toml", "app/login.py", "tests/test_login.py", "tasks/001-login.md"}
    assert read("reviewer", "review", root, "app/absent.py") == fail("not_found")


def test_api_reviewer_matches_review_tools(root):
    allow = frozenset({"app/login.py", "tasks/001-login.md", "tests/test_login.py"})
    cases = [(READ, {"path": "app/login.py", "offset": 0, "length": 8192}),
             (READ, {"path": "tasks/001-login.md", "offset": 3, "length": 4}),
             (READ, {"path": "README.md", "offset": 0, "length": 8}),
             (READ, {"path": "../x", "offset": 0, "length": 8}),
             (READ, {"path": "app/login.py", "offset": 0, "length": 9000}),
             (LIST, {"prefix": "app", "offset": 0, "limit": 100}),
             (LIST, {"prefix": "tests/", "offset": 0, "limit": 1}),
             (LIST, {"prefix": "docs", "offset": 0, "limit": 100}),
             (LIST, {"prefix": "", "offset": 0, "limit": 100}),
             (SEARCH, {"query": MARK, "prefix": "", "offset": 0, "limit": 5})]
    for name, arguments in cases:
        expected = review_tools.dispatch(name, arguments, root=root, allowlist=allow)
        actual = call("reviewer", "review", root, name, arguments, allow)
        assert actual == expected, (name, arguments)


# Secrets


@pytest.mark.parametrize(("role", "stage"), CLI_PAIRS)
def test_secrets_are_closed_for_every_role(root, role, stage):
    for path in SECRETS:
        assert read(role, stage, root, path) == fail("forbidden_path"), path
    assert not found(role, stage, root, "SECRET_VALUE")
    assert call(role, stage, root, LIST, {"prefix": ".git", "offset": 0, "limit": 10}) \
        == fail("forbidden_path")


def test_api_reviewer_cannot_read_a_secret_even_if_allowlisted(root):
    allow = frozenset({"id_rsa", "server.pem", "certs/server.key"})
    for path in allow:
        assert call("reviewer", "review", root, READ,
                    {"path": path, "offset": 0, "length": 8}, allow) == fail("forbidden_path")


@pytest.mark.parametrize("path", [".env.example", ".env.sample"])
def test_env_examples_are_readable(root, path):
    assert read("reviewer", "review", root, path)["data"]["text"] == "A=1\n"


# Paths, links and special files


@pytest.mark.parametrize("path", ["../outside/secret.txt", "app/../README.md", "./README.md",
                                  "app//login.py", "/etc/passwd", "", "README.md\x00",
                                  "﻿README.md", "a" * 1025, "app/"])
def test_unsafe_path_syntax_is_forbidden(root, path):
    assert read("reviewer", "review", root, path) == fail("forbidden_path")


def test_absolute_path_inside_root_is_forbidden(root):
    assert read("reviewer", "review", root, str(root / "README.md")) == fail("forbidden_path")


def test_symlinks_are_forbidden_and_hidden(root):
    (root / "out.txt").symlink_to(root.parent / "outside" / "secret.txt")
    (root / "notes.txt").symlink_to(root / ".env")
    (root / "outdir").symlink_to(root.parent / "outside")
    (root / "app" / "alias.py").symlink_to(root / "app" / "login.py")
    for path in ("out.txt", "notes.txt", "outdir/secret.txt", "app/alias.py"):
        assert read("reviewer", "review", root, path) == fail("forbidden_path"), path
    assert list_all("reviewer", "review", root) == PUBLIC
    assert not found("reviewer", "review", root, "SECRET_VALUE")


def test_fifo_and_directory_are_not_files(root):
    os.mkfifo(root / "pipe")
    assert read("reviewer", "review", root, "pipe") == fail("forbidden_path")
    assert read("reviewer", "review", root, "app") == fail("forbidden_path")
    assert "pipe" not in list_all("reviewer", "review", root)
    assert found("reviewer", "review", root, "def")


# Arguments and limits


@pytest.mark.parametrize(("name", "arguments", "code"), [
    (READ, {"path": "README.md", "offset": 0, "length": 8193}, "invalid_arguments"),
    (READ, {"path": "README.md", "offset": 0, "length": 3}, "invalid_arguments"),
    (READ, {"path": "README.md", "offset": True, "length": 8}, "invalid_arguments"),
    (READ, {"path": "README.md", "offset": 0}, "invalid_arguments"),
    (READ, {"path": "README.md", "offset": 0, "length": 8, "x": 1}, "invalid_arguments"),
    (READ, {"path": "a" * 5000, "offset": 0, "length": 8}, "tool_limit"),
    (LIST, {"prefix": "", "offset": 0, "limit": 101}, "invalid_arguments"),
    (SEARCH, {"query": "", "prefix": "", "offset": 0, "limit": 5}, "invalid_arguments"),
    (SEARCH, {"query": "q" * 201, "prefix": "", "offset": 0, "limit": 5}, "invalid_arguments"),
    (SEARCH, {"query": "q", "prefix": "", "offset": 0, "limit": 51}, "invalid_arguments"),
    (SEARCH, {"query": "q", "prefix": "", "offset": -1, "limit": 5}, "invalid_arguments"),
])
def test_bad_arguments_get_a_closed_code(root, name, arguments, code):
    assert call("reviewer", "review", root, name, arguments) == fail(code)


def test_read_pages_and_refuses_non_text(root):
    (root / "big.txt").write_text("x" * 20000)
    (root / "bin.dat").write_bytes(b"\xff\xfe\x00bad")
    (root / "nul.txt").write_text("a\x00b")
    page = read("reviewer", "review", root, "big.txt")
    assert page["truncated"] and page["data"]["next_offset"] == 8192
    assert len(page["data"]["text"]) == 8192
    assert len(json.dumps(page).encode()) <= 16384
    for path in ("bin.dat", "nul.txt"):
        assert read("reviewer", "review", root, path) == fail("unsupported_file"), path


def test_list_pages(root):
    first = call("reviewer", "review", root, LIST, {"prefix": "", "offset": 0, "limit": 2})
    assert first["truncated"] and first["data"]["next_offset"] == 2
    assert first["data"]["paths"] == sorted(PUBLIC)[:2]


def test_search_is_literal_paged_and_bounded(root):
    (root / "docs" / "a.md").write_text("abc\nfirst NEEDLE " + "z" * 300 + "\n")
    (root / "docs" / "b.md").write_text("NEEDLE\n")
    (root / "docs" / "c.md").write_text("NEEDLE\n")
    (root / "docs" / "huge.md").write_text("NEEDLE\n" + "y" * (1024 * 1024))
    result = search("reviewer", "review", root, "NEEDLE", prefix="docs", limit=2)
    assert result["truncated"] and result["data"]["next_offset"] == 2
    first = result["data"]["matches"][0]
    assert (first["path"], first["line"]) == ("docs/a.md", 2) and len(first["text"]) <= 200
    assert found("reviewer", "review", root, "NEEDLE") == {"docs/a.md", "docs/b.md", "docs/c.md"}
    assert not found("reviewer", "review", root, "a.c")
    assert not found("reviewer", "review", root, "[NEEDLE]")
    assert found("reviewer", "review", root, "login()") == {"app/login.py"}


# Review findings


PYCACHE = {"app/__pycache__/login.cpython-312.pyc": "PROD_STRING\n",
           "app/login.pyc": "PROD_STRING\n", "app/login.pyo": "PROD_STRING\n",
           ".pytest_cache/v/cache/nodeids": "PROD_STRING\n"}
SKIPPED = ["venv", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".tox",
           ".git", "app/__pycache__"]


def write_files(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


@pytest.mark.parametrize(("role", "stage"), QA_PAIRS)
def test_qa_never_reads_bytecode_or_caches(root, role, stage):
    write_files(root, PYCACHE)
    for path in PYCACHE:
        assert read(role, stage, root, path) == fail("forbidden_path"), path
    assert not set(PYCACHE) & list_all(role, stage, root)
    assert call(role, stage, root, LIST, {"prefix": "app/__pycache__", "offset": 0, "limit": 10}) \
        == fail("forbidden_path")
    assert not found(role, stage, root, "PROD_STRING")


def test_walk_skips_dependency_and_cache_dirs(root, monkeypatch):
    monkeypatch.setattr(role_tools, "MAX_LIST_ENTRIES", 80)
    write_files(root, {f"venv/lib/m{i}.py": f"# {MARK}\n" for i in range(100)})
    write_files(root, {f"{folder}/x/m.py": f"# {MARK}\n" for folder in SKIPPED})
    paths = list_all("reviewer", "review", root)
    assert not {p for p in paths if p.startswith(tuple(f"{f}/" for f in SKIPPED))}
    assert "app/login.py" in paths
    assert "app/login.py" in found("reviewer", "review", root, MARK)


def test_unencodable_file_name_gives_internal_error(root, monkeypatch):
    real = os.scandir

    class Listing:
        def __init__(self, fd):
            self.real = real(fd)

        def __enter__(self):
            bad = types.SimpleNamespace(name="bad\udcff.py", is_dir=lambda **k: False,
                                        is_file=lambda **k: True)
            return [*self.real.__enter__(), bad]

        def __exit__(self, *exc):
            return self.real.__exit__(*exc)

    monkeypatch.setattr(os, "scandir", Listing)
    for name, arguments in [(LIST, {"prefix": "", "offset": 0, "limit": 100}),
                            (SEARCH, {"query": MARK, "prefix": "", "offset": 0, "limit": 5})]:
        assert call("reviewer", "review", root, name, arguments) == fail("internal_error")


def test_hardlinked_file_is_refused(root):
    os.link(root / "app" / "login.py", root / "app" / "hard.py")
    assert read("reviewer", "review", root, "app/hard.py") == fail("forbidden_path")


@pytest.mark.parametrize("name", ["id_rsa.bak", "id_ed25519.old", "id_ecdsa", "id_dsa.pub",
                                  "keys/ID_RSA_backup"])
def test_private_key_names_with_any_suffix_are_secrets(root, name):
    write_files(root, {name: "SECRET_VALUE\n"})
    assert read("reviewer", "review", root, name) == fail("forbidden_path")
    assert call("reviewer", "review", root, READ, {"path": name, "offset": 0, "length": 8},
                frozenset({name})) == fail("forbidden_path")


def test_id_prefixed_source_stays_readable(root):
    write_files(root, {"app/id_utils.py": "x = 1\n"})
    assert read("reviewer", "review", root, "app/id_utils.py")["ok"]


def test_api_reviewer_without_allowlist_is_refused(root):
    context = ToolContext(root=root, api=True)
    with pytest.raises(AgentError) as caught:
        toolset("reviewer", "review", context)
    assert caught.value.category is ErrorCategory.POLICY
    for name, arguments in [(READ, {"path": "README.md", "offset": 0, "length": 8}),
                            (LIST, {"prefix": "", "offset": 0, "limit": 10}),
                            (SEARCH, {"query": "hello", "prefix": "", "offset": 0, "limit": 5})]:
        assert not dispatch("reviewer", "review", context, name, arguments)["ok"]


@pytest.mark.parametrize(("role", "stage"), CLI_PAIRS)
def test_allowlist_without_api_mode_is_refused(root, role, stage):
    context = ToolContext(root=root, allowlist=frozenset({"README.md"}), api=False)
    with pytest.raises(AgentError) as caught:
        toolset(role, stage, context)
    assert caught.value.category is ErrorCategory.POLICY
    for name, arguments in [(READ, {"path": "README.md", "offset": 0, "length": 8}),
                            (LIST, {"prefix": "", "offset": 0, "limit": 10}),
                            (SEARCH, {"query": "hello", "prefix": "", "offset": 0, "limit": 5})]:
        result = dispatch(role, stage, context, name, arguments)
        assert not result["ok"] and result["data"] is None


def test_api_mode_unexpected_error_is_internal_error(root, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("SECRET_VALUE")

    allow = frozenset({"README.md"})
    with monkeypatch.context() as patch:
        patch.setattr(os, "pread", boom)
        result = call("reviewer", "review", root, READ,
                      {"path": "README.md", "offset": 0, "length": 8}, allow)
    assert result == fail("internal_error")
