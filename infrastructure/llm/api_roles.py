"""Which roles may run over an API: only the Reviewer's review stage, with its two read tools.

Any other role or stage is refused before a root or an allowlist is looked at. Writing roles need
a separate filesystem-agent contract.
"""
import json
from dataclasses import dataclass
from typing import Any, Callable

from infrastructure.llm.config import denied
from infrastructure.llm.qualification import ToolEvent
from infrastructure.llm.review_tools import (
    MAX_LIST_LIMIT,
    MAX_READ_LENGTH,
    MIN_READ_LENGTH,
    dispatch,
    is_safe_path,
)

REVIEW = ("reviewer", "review")


def _integer(minimum, maximum=None):
    prop = {"type": "integer", "minimum": minimum}
    if maximum is not None:
        prop["maximum"] = maximum
    return prop


def _schemas():
    def declare(name, description, properties):
        return {"name": name, "description": description,
                "parameters": {"type": "object", "properties": properties,
                               "required": list(properties), "additionalProperties": False}}

    return [
        declare("list_project_files", "List the project files you may read, under a prefix.",
                {"prefix": {"type": "string"}, "offset": _integer(0),
                 "limit": _integer(1, MAX_LIST_LIMIT)}),
        declare("read_project_file", "Read a window of a project file you may read.",
                {"path": {"type": "string"}, "offset": _integer(0),
                 "length": _integer(MIN_READ_LENGTH, MAX_READ_LENGTH)})]


@dataclass(frozen=True)
class Toolset:
    tool_schemas: list
    dispatch: Callable[[Any, Any], dict]


def toolset(role, stage, project_root, allowlist):
    if (role, stage) != REVIEW:
        raise denied("this role and stage cannot run over an API")
    allowed = frozenset(allowlist)
    return Toolset(_schemas(), lambda name, arguments: dispatch(
        name, arguments, root=project_root, allowlist=allowed))


def review_allowlist(context):
    task = context.get("task")
    paths = [context.get("spec_path"), task.get("path") if isinstance(task, dict) else None,
             *context.get("changed_files", ())]
    return frozenset(path for path in paths if is_safe_path(path))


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
