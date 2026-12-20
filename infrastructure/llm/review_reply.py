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

_EXPLAIN_ITEM = {
    "type": "object",
    "properties": {"text": {"type": "string"},
                   "chunk_ids": {"type": "array", "items": {"type": "string"}}},
    "required": ["text", "chunk_ids"],
    "additionalProperties": False,
}

_CITATION = {
    "type": "object",
    "properties": {"chunk_id": {"type": "string"}, "quote": {"type": "string"}},
    "required": ["chunk_id", "quote"],
    "additionalProperties": False,
}

EXPLAIN_REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "insufficient_evidence": {"type": "boolean"},
        "citations": {"type": "array", "items": _CITATION,
                      "maxItems": replies.MAX_EXPLAIN_ITEMS},
        "observations": {"type": "array", "items": _EXPLAIN_ITEM,
                         "maxItems": replies.MAX_EXPLAIN_ITEMS},
        "hypotheses": {"type": "array", "items": _EXPLAIN_ITEM,
                       "maxItems": replies.MAX_EXPLAIN_ITEMS},
    },
    "required": ["summary", "insufficient_evidence", "citations", "observations",
                 "hypotheses"],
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


@dataclass(frozen=True)
class ExplainReply:
    summary: str
    insufficient_evidence: bool
    citations: tuple[tuple[str, str], ...]
    observations: tuple[tuple[str, tuple[str, ...]], ...]
    hypotheses: tuple[tuple[str, tuple[str, ...]], ...]

    def to_output(self):
        def items(rows):
            return [{"text": text, "chunk_ids": list(chunk_ids)} for text, chunk_ids in rows]

        citations = [{"chunk_id": chunk_id, "quote": quote}
                     for chunk_id, quote in self.citations]
        return {"summary": self.summary, "insufficient_evidence": self.insufficient_evidence,
                "citations": citations, "observations": items(self.observations),
                "hypotheses": items(self.hypotheses)}


def parse_explain_reply(raw):
    """The ExplainReply in `raw`, which must be exactly one JSON object within the size limit."""
    if len(raw.encode()) > MAX_PAYLOAD_BYTES:
        raise ReviewReplyError("the explain reply is too large")
    try:
        data = json.loads(raw)
    except ValueError:
        raise ReviewReplyError("the explain reply is not valid JSON") from None
    if not isinstance(data, dict):
        raise ReviewReplyError("the explain reply is not a JSON object")
    try:
        replies.check("reviewer", "explain", data, "")
    except replies.ReplyError:
        raise ReviewReplyError("the explain reply does not match its format") from None
    return ExplainReply(data["summary"], data["insufficient_evidence"],
                        tuple((item["chunk_id"], item["quote"]) for item in data["citations"]),
                        tuple((item["text"], tuple(item["chunk_ids"]))
                              for item in data["observations"]),
                        tuple((item["text"], tuple(item["chunk_ids"]))
                              for item in data["hypotheses"]))
