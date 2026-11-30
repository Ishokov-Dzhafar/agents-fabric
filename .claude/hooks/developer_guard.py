"""PreToolUse hook for the Developer subagent: no tests, no config, only make_tests."""
import json
import os
import re
import sys

ALLOWED_TOOLS = {"Read", "Edit", "Write", "Bash"}
TEST_DIRS = {"tests", "test", "__pycache__", ".pytest_cache"}
TEST_FILES = {"conftest.py", "pytest.ini", "tox.ini", "tests.py", "test.py",
              ".pytest.ini", "pytest.toml", ".pytest.toml"}
PROTECTED_FILES = {"pyproject.toml", "setup.cfg", "agents.md", "claude.md", ".mcp.json"}
PROTECTED_DIRS = {".git", ".github", ".claude"}
MAKE_TESTS = re.compile(r"python3 (/[A-Za-z0-9_./-]*) [A-Za-z0-9_./~][A-Za-z0-9_./~-]*")
NO_PROJECT = "no active project; the orchestrator must run make_tests --reset first"


def is_test_path(path):
    parts = path.lower().split(os.sep)
    name = parts[-1]
    return (bool(TEST_DIRS & set(parts)) or name in TEST_FILES
            or (name.startswith("test_") and name.endswith(".py"))
            or name.endswith("_test.py"))


def is_protected(path):
    parts = path.lower().split(os.sep)
    return parts[-1] in PROTECTED_FILES or bool(PROTECTED_DIRS & set(parts))


def relative_to(path, directory):
    """Path relative to directory (case-insensitive), or None if outside it."""
    for root in {os.path.abspath(directory), os.path.realpath(directory)}:
        if path.lower() == root.lower() or path.lower().startswith(root.lower() + os.sep):
            return path[len(root):].lstrip(os.sep)
    return None


def is_make_tests(command, factory_dir):
    match = MAKE_TESTS.fullmatch(command.strip())
    if not (factory_dir and match):
        return False
    script = os.path.join(factory_dir, "scripts", "make_tests.py")
    return os.path.realpath(match.group(1)) == os.path.realpath(script)


def check(tool_name, tool_input, factory_dir, project):
    if tool_name == "SubagentHandback":
        return None
    if tool_name not in ALLOWED_TOOLS:
        return f"tool {tool_name} is not allowed for the Developer"
    if tool_name == "Bash":
        if is_make_tests(tool_input.get("command", ""), factory_dir):
            return None
        return "only 'python3 <factory>/scripts/make_tests.py <project>' may be run (absolute path)"
    if not project:
        return NO_PROJECT
    raw = tool_input.get("file_path", "")
    for path in {os.path.abspath(raw), os.path.realpath(raw)}:
        if (tool_name == "Read" and factory_dir
                and relative_to(path, factory_dir) == os.path.join("agents", "developer.md")):
            continue
        rel = relative_to(path, project)
        if rel is None:
            return f"access outside the active project is not allowed: {raw}"
        if is_test_path(rel):
            return f"access to test files is not allowed: {raw}"
        if tool_name != "Read" and (
                is_protected(rel) or (factory_dir and relative_to(path, factory_dir) is not None)):
            return f"modifying this file is not allowed: {raw}"
    return None


def active_project(factory_dir):
    default = os.path.join(factory_dir, ".runs") if factory_dir else None
    runs_dir = os.environ.get("FACTORY_RUNS_DIR", default)
    if not runs_dir:
        return None
    try:
        with open(os.path.join(runs_dir, "active.json")) as f:
            project = json.load(f)["project"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return project if isinstance(project, str) else None


def main():
    payload = json.load(sys.stdin)
    factory_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    reason = check(payload.get("tool_name", ""), payload.get("tool_input", {}),
                   factory_dir, active_project(factory_dir))
    if reason:
        print(reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
