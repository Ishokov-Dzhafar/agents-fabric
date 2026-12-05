"""PreToolUse hook for the Developer subagent: no tests, no config, only make_tests."""
import importlib.util
import json
import os
import re
import sys

# The test and protected path rules, loaded by file path: the hook runs without the package.
RULES = os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir, os.pardir,
                     "orchestrator", "domain", "path_rules.py")
try:
    _spec = importlib.util.spec_from_file_location("path_rules", RULES)
    _rules = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_rules)
    is_test_path, is_protected = _rules.is_test_path, _rules.is_protected
except BaseException as exc:  # a crashed hook (exit 1) would let the call through
    print(f"path rules unavailable ({RULES}): {exc!r}", file=sys.stderr)
    sys.exit(2)

ALLOWED_TOOLS = {"Read", "Edit", "Write", "Bash", "Glob", "Grep"}
INSTRUCTIONS = {os.path.join("agents", name) for name in ("global.md", "developer.md")}
MAKE_TESTS = re.compile(r"python3 (/[A-Za-z0-9_./-]*) [A-Za-z0-9_./~][A-Za-z0-9_./~-]*")
NO_PROJECT = "no active project; the orchestrator must run make_tests --reset first"
# Absolute or "~" (also as a brace alternative), or ".." anywhere.
ESCAPING_GLOB = re.compile(r"(^|[{,])[/~]|\.\.")
# One message for every refused path, so it can't reveal which tests exist.
NO_SEARCH = ("search needs 'path': the absolute path of a source folder or file in the project, "
             "with no tests, caches, .git or links to them inside")


def relative_to(path, directory):
    """Path relative to directory (case-insensitive), or None if outside it."""
    parts = path.split(os.sep)
    for root in {os.path.abspath(directory), os.path.realpath(directory)}:
        # Compared by components: casefold() can change a name's length.
        depth = len(root.split(os.sep))
        if os.sep.join(parts[:depth]).casefold() == root.casefold():
            return os.sep.join(parts[depth:])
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
    # The tool's trim() removes U+FEFF and Python's strip() doesn't.
    if "\ufeff" in tool_input.get("file_path", "") + tool_input.get("path", ""):
        return "paths containing U+FEFF are not allowed"
    if tool_name in ("Glob", "Grep"):
        return check_search(tool_name, tool_input, factory_dir, project)
    return check_path(tool_name, tool_input.get("file_path", ""), factory_dir, project)


def check_path(tool_name, raw, factory_dir, project):
    for path in {os.path.abspath(raw), os.path.realpath(raw)}:
        if (tool_name == "Read" and factory_dir
                and relative_to(path, factory_dir) in INSTRUCTIONS):
            continue
        rel = relative_to(path, project)
        if rel is None:
            return f"access outside the active project is not allowed: {raw}"
        if is_test_path(rel):
            return f"access to test files is not allowed: {raw}"
        if ".git" in rel.casefold().split(os.sep):  # holds test names and commit messages
            return f"access to .git is not allowed: {raw}"
        if tool_name in ("Edit", "Write") and (
                is_protected(rel) or (factory_dir and relative_to(path, factory_dir) is not None)):
            return f"modifying this file is not allowed: {raw}"
    return None


def check_search(tool_name, tool_input, factory_dir, project):
    """Allow a search only if everything under its path passes the path check."""
    # A Grep pattern is a regex and its glob only filters files under path.
    if tool_name == "Glob" and ESCAPING_GLOB.search(tool_input.get("pattern", "")):
        return "the Glob pattern must be relative, without '~' or '..'"
    raw = tool_input.get("path", "")
    # The tool strips whitespace, so a padded path would be checked as another one.
    if not (os.path.isabs(raw) and raw == raw.strip() and os.path.exists(raw)):
        return NO_SEARCH
    pending, seen = [os.path.abspath(raw), os.path.realpath(raw)], set()
    while pending:
        path = pending.pop()
        if check_path(tool_name, path, factory_dir, project):
            return NO_SEARCH
        real = os.path.realpath(path)
        if real not in seen and os.path.isdir(real):
            seen.add(real)
            try:
                pending += [os.path.join(path, name) for name in os.listdir(path)]
            except OSError:  # a crashed hook would let the call through
                return NO_SEARCH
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
    try:
        payload = json.load(sys.stdin)
        factory_dir = os.environ.get("CLAUDE_PROJECT_DIR")
        reason = check(payload.get("tool_name", ""), payload.get("tool_input", {}),
                       factory_dir, active_project(factory_dir))
    except BaseException as exc:  # a crashed hook (exit 1) would let the call through
        # Only the type: a message could name a test file.
        reason = f"the check failed ({type(exc).__name__}): call denied"
    if reason:
        print(reason, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
