"""Developer workspace copies and compatibility exports for LLM context helpers."""
import hashlib
import os
import shutil
from pathlib import Path

from domain.path_rules import is_protected as is_protected
from domain.path_rules import is_test_path as is_test_path
from infrastructure.llm.context import DIFF_LIMIT as DIFF_LIMIT
from infrastructure.llm.context import build_context as build_context
from infrastructure.llm.context import diff_block as diff_block
from infrastructure.llm.context import load_context as load_context
from infrastructure.paths import REPO_ROOT as REPO_ROOT

SKIP_DIRS = {".git", "venv", ".venv", "node_modules"}
ENV_DIRS = SKIP_DIRS - {".git"}
# Folders the PO and Reviewer check doesn't look into: environments and tool caches.
UNCHECKED_DIRS = ENV_DIRS | {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}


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
        if (after.get(rel, "") is None or is_test_path(rel) or is_protected(rel)
                or rel.casefold().startswith(("tasks/", "docs/factory/"))
                or ENV_DIRS & set(rel.split("/")[:-1])):
            violations.append(rel)
        elif rel in after:
            (Path(project) / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(workspace) / rel, Path(project) / rel)
        else:
            (Path(project) / rel).unlink(missing_ok=True)
    return violations
