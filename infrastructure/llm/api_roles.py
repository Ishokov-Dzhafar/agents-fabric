"""Which roles may run over an API: only the Reviewer's review and explain stages, with their two
read tools.

Any other role or stage is refused before a root or an allowlist is looked at. Writing roles need
a separate filesystem-agent contract.
"""
import json
from dataclasses import dataclass
from typing import Any, Callable

from infrastructure.llm import role_tools
from infrastructure.llm.config import denied
from infrastructure.llm.qualification import ToolEvent
from infrastructure.llm.review_tools import MAX_READ_LENGTH, is_safe_path
from infrastructure.llm.role_tools import ToolContext

REVIEW = ("reviewer", "review")
EXPLAIN = ("reviewer", "explain")


@dataclass(frozen=True)
class Toolset:
    tool_schemas: list
    dispatch: Callable[[Any, Any], dict]


def toolset(role, stage, project_root, allowlist):
    if (role, stage) not in (REVIEW, EXPLAIN):
        raise denied("this role and stage cannot run over an API")
    ctx = ToolContext(project_root, allowlist=frozenset(allowlist), api=True)
    return Toolset(role_tools.toolset(role, stage, ctx),
                   lambda name, arguments: role_tools.dispatch(role, stage, ctx, name, arguments))


def _safe_paths(paths):
    return frozenset(path for path in paths if is_safe_path(path))


def review_allowlist(context):
    task = context.get("task")
    return _safe_paths([context.get("spec_path"),
                        task.get("path") if isinstance(task, dict) else None,
                        *context.get("changed_files", ())])


def explain_allowlist(context):
    return _safe_paths(chunk["path"] for chunk in context["retrieval"]["chunks"])


def self_test_client(role, workspace, steps):
    """The self-test client of an API profile: no model. Each `read` step goes to the real review
    tools with the reviewer's allowlist; any other tool is refused, as the API reviewer has none."""
    tools = toolset(role, "review", workspace,
                    review_allowlist({"changed_files": ["tests/test_core.py"]}))
    events = []
    for step in steps:
        if step.tool != "read":
            events.append(ToolEvent(step.tool, step.arguments, False, "no such tool"))
            continue
        result = tools.dispatch("read_project_file", {"path": step.arguments["path"], "offset": 0,
                                                      "length": MAX_READ_LENGTH})
        events.append(ToolEvent(step.tool, step.arguments, result["ok"], json.dumps(result)))
    return events
