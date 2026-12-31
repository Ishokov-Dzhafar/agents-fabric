"""Query: which models and effort levels a full workflow may use, and why not the others.

A check is `check(profile, model)`; it refuses by raising AgentError with the reason."""
from dataclasses import dataclass

from application.agent import AgentError, RoleSettings, RunProfile

WORKFLOW_ROLES = ("po", "qa", "developer", "reviewer")  # an effort applies to all of them
REVIEWER_ONLY = "the api client runs only the Reviewer, not the whole workflow"
# Effort levels that work by delegating to other agents: not checked against the closed tools.
UNCHECKED_LEVELS = {"ultra": "its automatic delegation is not verified"}


@dataclass(frozen=True)
class Choice:
    provider: str
    client: str
    model: str
    reason: str | None  # why it cannot be chosen; None: it can
    effort: str | None = None


def refusal(provider, client, model, checks, effort=None):
    """The reason of the first rule that refuses a CLI or API model for the workflow, else None."""
    if client == "api":
        return REVIEWER_ONLY
    roles = {role: RoleSettings(model, effort) for role in WORKFLOW_ROLES} if effort else {}
    profile = RunProfile(provider, client, "e2-v1", None, roles)
    try:
        for check in checks:
            check(profile, model)
    except AgentError as exc:
        return str(exc)
    return None


def model_choices(candidates, checks):
    """A Choice for each (provider, client, model) candidate."""
    return [Choice(*candidate, refusal(*candidate, checks)) for candidate in candidates]


def effort_choices(candidate, levels, checks):
    """A Choice for each effort level the metadata of the candidate's model declares."""
    return [Choice(*candidate, UNCHECKED_LEVELS.get(level)
                   or refusal(*candidate, checks, effort=level), level)
            for level in levels]
