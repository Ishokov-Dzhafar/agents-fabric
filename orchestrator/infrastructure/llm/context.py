"""Assemble the ordered prompt and stage context supplied to an LLM."""
import json
import os
import re
from pathlib import Path

from orchestrator.infrastructure.paths import REPO_ROOT

DIFF_LIMIT = 100_000  # characters of the Reviewer's diff that go into its context
# Stages that write task files. The template is outside their workspace, so it goes in context.
TASK_WRITERS = {("po", "tasks"), ("qa", "acceptance")}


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

