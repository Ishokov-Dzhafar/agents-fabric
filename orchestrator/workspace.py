"""Developer workspace copies and compatibility exports for LLM context helpers."""
import hashlib
import importlib.util
import os
import shutil
from pathlib import Path

from orchestrator.llm.context import DIFF_LIMIT as DIFF_LIMIT
from orchestrator.llm.context import build_context as build_context
from orchestrator.llm.context import diff_block as diff_block
from orchestrator.llm.context import load_context as load_context

REPO_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "venv", ".venv", "node_modules"}
# Folders the PO and Reviewer check doesn't look into: environments and tool caches.
UNCHECKED_DIRS = (SKIP_DIRS - {".git"}) | {"__pycache__", ".pytest_cache", ".ruff_cache",
                                           ".mypy_cache"}
# One source of test/protected path rules: the Developer's PreToolUse hook.
_spec = importlib.util.spec_from_file_location(
    "developer_guard", REPO_ROOT / ".claude" / "hooks" / "developer_guard.py")
_guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_guard)
is_test_path, is_protected = _guard.is_test_path, _guard.is_protected


def files(root, skip=()):
    """{relative path: sha256} of regular files; symlinks map to None. Links aren't followed."""
    result = {}
    for top, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not (top == str(root) and d in skip)]
        for name in [*dirs, *names]:
            path = Path(top) / name
            rel = str(path.relative_to(root))
            if path.is_symlink():
                result[rel] = None
            elif path.is_file():
                result[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def copy_out(project, dest):
    """Copy the project to dest without .git, venvs and test paths. Returns the snapshot."""
    for rel, digest in files(project, SKIP_DIRS).items():
        if digest is None or is_test_path(rel):
            continue
        (Path(dest) / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(project) / rel, Path(dest) / rel)
    return files(dest)


def copy_back(workspace, project, before):
    """Apply allowed additions, edits and deletions; return the rejected paths."""
    after = files(workspace)
    changed = {rel for rel, digest in after.items() if before.get(rel, "") != digest}
    changed |= set(before) - set(after)
    violations = []
    for rel in sorted(changed):
        if after.get(rel, "") is None or is_test_path(rel) or is_protected(rel):
            violations.append(rel)
        elif rel in after:
            (Path(project) / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(workspace) / rel, Path(project) / rel)
        else:
            (Path(project) / rel).unlink(missing_ok=True)
    return violations
