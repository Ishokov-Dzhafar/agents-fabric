"""The strict reply of the Reviewer: parsing and its JSON Schema."""
import json
from dataclasses import dataclass

from domain import replies

MAX_PAYLOAD_BYTES = 65536

REVIEW_REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "verdict": {"type": "string", "enum": list(replies.VERDICTS)},
        "blocking": {"type": "array", "items": {"type": "string"}},
        "non_blocking": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "verdict", "blocking", "non_blocking"],
    "additionalProperties": False,
}


class ReviewReplyError(ValueError):
    """The reply is not a valid review. The message never includes any part of the reply."""


@dataclass(frozen=True)
class ReviewReply:
    summary: str
    verdict: str
    blocking: tuple[str, ...]
    non_blocking: tuple[str, ...]

    def to_output(self):
        return {"summary": self.summary, "verdict": self.verdict,
                "blocking": list(self.blocking), "non_blocking": list(self.non_blocking)}


def parse_review_reply(raw):
    """The ReviewReply in `raw`, which must be exactly one JSON object within the size limit."""
    if len(raw.encode()) > MAX_PAYLOAD_BYTES:
        raise ReviewReplyError("the review reply is too large")
    try:
        data = json.loads(raw)
    except ValueError:
        raise ReviewReplyError("the review reply is not valid JSON") from None
    if not isinstance(data, dict):
        raise ReviewReplyError("the review reply is not a JSON object")
    try:
        replies.check("reviewer", "review", data, "feature")
    except replies.ReplyError:
        raise ReviewReplyError("the review reply does not match its format") from None
    return ReviewReply(data["summary"], data["verdict"], tuple(data["blocking"]),
                       tuple(data["non_blocking"]))
