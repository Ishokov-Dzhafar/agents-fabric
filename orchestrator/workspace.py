"""Agent context and the Developer's workspace: a project copy without .git and tests."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "venv", ".venv", "node_modules"}
# Folders the PO and Reviewer check doesn't look into: environments and tool caches.
UNCHECKED_DIRS = (SKIP_DIRS - {".git"}) | {"__pycache__", ".pytest_cache", ".ruff_cache",
                                           ".mypy_cache"}
DIFF_LIMIT = 100_000  # characters of the Reviewer's diff that go into its context
# Stages that write task files. The template is outside their workspace, so it goes in context.
TASK_WRITERS = {("po", "tasks"), ("qa", "acceptance")}

# One source of test/protected path rules: the Developer's PreToolUse hook.
_spec = importlib.util.spec_from_file_location(
    "developer_guard", REPO_ROOT / ".claude" / "hooks" / "developer_guard.py")
_guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_guard)
is_test_path, is_protected = _guard.is_test_path, _guard.is_protected


def build_context(global_rules, project_rules, role_prompt, stage, context, template=None):
    """Agent context in priority order, highest first (design §8)."""
    context = dict(context)
    diff = context.pop("diff", None)
    stage_json = json.dumps(context, indent=2, ensure_ascii=False)
    parts = [("Global AGENTS.md", global_rules), ("Project AGENTS.md", project_rules),
             ("Role", role_prompt), ("tasks/template.md (factory repo)", template),
             (f"Stage: {stage}", f"```json\n{stage_json}\n```"),
             ("Stage input: diff", None if diff is None else diff_block(diff))]
    return "\n\n".join(f"# {title}\n\n{text}" for title, text in parts if text is not None)


def diff_block(diff):
    """A fenced block, so the diff keeps its lines; cut at DIFF_LIMIT with a note."""
    note = ""
    if len(diff) > DIFF_LIMIT:
        note = (f"\n\nThe diff is cut: only {DIFF_LIMIT} of {len(diff)} characters are shown. "
                "Read the files listed in `changed_files` to see the rest.")
        diff = diff[:DIFF_LIMIT]
    # Longer than any run of backticks inside, so the diff can't close the block.
    fence = "`" * max([3, *(len(ticks) + 1 for ticks in re.findall("`+", diff))])
    return f"{fence}diff\n{diff}\n{fence}{note}"


def load_context(role, stage, context, project):
    """Reads the context files. A missing global.md is an error; project AGENTS.md is optional."""
    global_md = Path(os.environ.get("FACTORY_GLOBAL_AGENTS", REPO_ROOT / "agents" / "global.md"))
    project_md = Path(project) / "AGENTS.md"
    template = ((REPO_ROOT / "tasks" / "template.md").read_text()
                if (role, stage) in TASK_WRITERS else None)
    return build_context(global_md.read_text(),
                         project_md.read_text() if project_md.exists() else None,
                         (REPO_ROOT / "agents" / f"{role}.md").read_text(), stage, context,
                         template)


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
