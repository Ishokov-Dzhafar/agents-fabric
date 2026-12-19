"""Which project paths are tests and which are protected.

The Developer's PreToolUse hook loads this file by its path, so it imports the standard
library only.
"""
import os
import re

TEST_DIRS = {"tests", "test", "__pycache__", ".pytest_cache"}
TEST_FILES = {"conftest.py", "pytest.ini", "tox.ini", "tests.py", "test.py",
              ".pytest.ini", "pytest.toml", ".pytest.toml"}
PROTECTED_FILES = {"pyproject.toml", "setup.cfg", "agents.md", "claude.md", ".mcp.json",
                   ".gitattributes"}
PROTECTED_DIRS = {".git", ".github", ".claude"}
# These rules, for a Developer working on the factory itself, from the root only: the file, and
# what `import` would take instead of it (a package folder or an extension module).
RULES_PATHS = re.compile(re.escape(os.path.join("domain", "path_rules"))
                         + rf"(\.py|{re.escape(os.sep)}.*|(\.[^.]+)?\.so)", re.DOTALL)


def is_test_path(path):
    parts = path.casefold().replace(os.sep, "/").split("/")
    name = parts[-1]
    return (bool(TEST_DIRS & set(parts)) or name in TEST_FILES
            or (name.startswith("test_") and name.endswith(".py"))
            or name.endswith("_test.py"))


def is_protected(path):
    parts = path.casefold().replace(os.sep, "/").split("/")
    return (parts[-1] in PROTECTED_FILES or bool(PROTECTED_DIRS & set(parts))
            or bool(RULES_PATHS.fullmatch(path.casefold())))


def stage_allows(stage, path):
    """Whether `stage` (qa_tests, qa_mutation or developer) may change `path`."""
    if stage == "developer":
        return not (is_test_path(path) or is_protected(path))
    if stage in ("qa_tests", "qa_mutation"):
        return is_test_path(path)
    raise ValueError(f"unknown stage: {stage}")
