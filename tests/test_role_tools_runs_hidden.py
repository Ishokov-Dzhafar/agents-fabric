"""UT-10 review fix: the top-level `.runs/` and `logs/` folders are never visible to a role.

Read, list and search refuse them (case-insensitive, every role and stage) with the code the
secrets get, forbidden_path, and leave them out of the listings and the matches. A folder of the
same name deeper in the tree (`src/logs/`) is an ordinary folder.
"""
import pytest

from infrastructure.llm.role_tools import ToolContext, dispatch

PAIRS = [("po", "spec"), ("po", "tasks"), ("qa", "tests"), ("qa", "mutation"),
         ("qa", "acceptance"), ("developer", "code"), ("reviewer", "review")]
MARK = "HIDDEN_MARK_5E2"
FILES = {
    "src/app.py": f"{MARK} app\n", "src/logs/app.py": f"{MARK} nested\n",
    "tests/test_old.py": f"{MARK} test\n", "tasks/001-old.md": f"{MARK} task\n",
    ".runs/run-1/tool-journal.jsonl": f"{MARK} journal\n", ".runs/a.txt": f"{MARK}\n",
    ".runs/tests/test_a.py": f"{MARK}\n",
    "logs/debug.log": f"{MARK} log\n", "logs/tests/test_a.py": f"{MARK}\n",
    "logs/tasks/x.md": f"{MARK}\n",
}
HIDDEN = [".runs/a.txt", ".runs/run-1/tool-journal.jsonl", ".runs/tests/test_a.py",
          "logs/debug.log", "logs/tests/test_a.py", "logs/tasks/x.md",
          ".RUNS/a.txt", ".Runs/tests/test_a.py", "LOGS/debug.log", "Logs/tests/test_a.py"]
PREFIXES = [".runs", ".runs/", ".runs/run-1", ".runs/tests", "logs", "logs/", "logs/tests",
            "logs/tasks", ".RUNS", "Logs", "LOGS/tests"]


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "project"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


def call(role, stage, root, name, arguments):
    return dispatch(role, stage, ToolContext(root=root, deprecations=[]), name, arguments)


def refused(result):
    return result["ok"] is False and result["error"] == {"code": "forbidden_path"}


def hidden(path):
    return path.casefold().split("/")[0] in (".runs", "logs")


@pytest.mark.parametrize("path", HIDDEN)
@pytest.mark.parametrize("role,stage", PAIRS)
def test_read_refuses_runs_and_logs(root, role, stage, path):
    result = call(role, stage, root, "read_project_file",
                  {"path": path, "offset": 0, "length": 100})
    assert refused(result), result
    assert MARK not in str(result)


@pytest.mark.parametrize("prefix", PREFIXES)
@pytest.mark.parametrize("role,stage", PAIRS)
def test_list_and_search_refuse_a_prefix_in_runs_or_logs(root, role, stage, prefix):
    listed = call(role, stage, root, "list_project_files",
                  {"prefix": prefix, "offset": 0, "limit": 100})
    found = call(role, stage, root, "search_project_files",
                 {"query": MARK, "prefix": prefix, "offset": 0, "limit": 50})
    assert refused(listed), listed
    assert refused(found), found


@pytest.mark.parametrize("role,stage", PAIRS)
def test_list_from_the_root_leaves_runs_and_logs_out(root, role, stage):
    result = call(role, stage, root, "list_project_files",
                  {"prefix": "", "offset": 0, "limit": 100})
    assert result["ok"], result
    paths = result["data"]["paths"]
    assert paths and not [p for p in paths if hidden(p)]


@pytest.mark.parametrize("role,stage", PAIRS)
def test_search_from_the_root_finds_nothing_in_runs_or_logs(root, role, stage):
    result = call(role, stage, root, "search_project_files",
                  {"query": MARK, "prefix": "", "offset": 0, "limit": 50})
    assert result["ok"], result
    matches = result["data"]["matches"]
    assert matches and not [m for m in matches if hidden(m["path"])]


def test_a_folder_named_logs_below_the_top_level_is_still_readable(root):
    read = call("developer", "code", root, "read_project_file",
                {"path": "src/logs/app.py", "offset": 0, "length": 100})
    assert read["ok"], read
    listed = call("developer", "code", root, "list_project_files",
                  {"prefix": "src/logs", "offset": 0, "limit": 100})
    assert listed["ok"] and listed["data"]["paths"] == ["src/logs/app.py"]
