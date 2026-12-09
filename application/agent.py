"""The AI-call port, with its result and failure types."""
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class ErrorCategory(StrEnum):
    LIMIT = "limit"
    UNAVAILABLE = "unavailable"
    AUTH = "auth"
    POLICY = "policy"
    FORMAT = "format"
    PAYMENT_REQUIRED = "payment_required"


@dataclass(frozen=True)
class Usage:
    """Token counts of one call. None means unknown, which is not the same as 0."""

    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class RoleSettings:
    model: str
    effort: str | None = None


@dataclass(frozen=True)
class RunProfile:
    """What a run uses, checkpointed with it. Holds no secrets."""

    provider: str
    client: str
    restrictions: str
    endpoint: str | None = None
    roles: dict[str, RoleSettings] = field(default_factory=dict)

    def to_dict(self):
        return {"provider": self.provider, "client": self.client, "endpoint": self.endpoint,
                "restrictions": self.restrictions,
                "roles": {role: {"model": r.model, "effort": r.effort}
                          for role, r in self.roles.items()}}

    @classmethod
    def from_dict(cls, data):
        roles = {role: RoleSettings(r["model"], r["effort"]) for role, r in data["roles"].items()}
        return cls(data["provider"], data["client"], data["restrictions"], data["endpoint"], roles)


@dataclass
class AgentResult:
    output: dict
    tokens: int
    usage: Usage = Usage()


class AgentError(RuntimeError):
    """`claude -p` failed or its reply isn't one JSON object (for example a usage limit)."""

    def __init__(self, message, subtype=None, api_error_status=None, category=None):
        super().__init__(message)
        self.subtype, self.api_error_status = subtype, api_error_status
        self.category = category
        self.retry_after = None  # whole seconds from a Retry-After header, else None


class AgentPort(Protocol):
    def run_agent(self, role: str, stage: str, context: dict) -> AgentResult: ...
