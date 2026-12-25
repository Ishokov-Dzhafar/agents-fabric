"""RR-13a (reviewer/explain): the explain reply format and its read-only toolset.

These tests are red until the ("reviewer", "explain") stage exists: ``replies.check`` raises
KeyError because the pair is absent from ``formats``, and ``role_tools.toolset`` refuses the pair
because it is absent from ``READS``. The dispatch refusal and the review regression already hold.
"""
import pytest

from domain import replies
from infrastructure.llm import role_tools

READ_TOOLS = {"list_project_files", "read_project_file", "search_project_files"}
BASE = {"summary": "s",
        "insufficient_evidence": False,
        "citations": [{"chunk_id": "a", "quote": "q"}],
        "observations": [{"text": "t", "chunk_ids": ["a"]}],
        "hypotheses": [{"text": "h", "chunk_ids": []}]}


def test_a_valid_explain_reply_passes():
    assert replies.check("reviewer", "explain", dict(BASE), "f") == []


@pytest.mark.parametrize("reply", [
    {key: value for key, value in BASE.items() if key != "hypotheses"},
    {**BASE, "verdict": "approve"},
    {**BASE, "observations": [{"text": "t", "chunk_ids": []}]},
    {**BASE, "observations": [{"text": "", "chunk_ids": ["a"]}]},
    {**BASE, "observations": [{"text": "t", "chunk_ids": ["a"], "extra": 1}]},
    {**BASE, "observations": [{"text": "t", "chunk_ids": [f"c{i}"]} for i in range(21)]},
], ids=["missing_hypotheses", "unknown_key", "empty_chunk_ids", "empty_text", "extra_key",
        "too_many_observations"])
def test_an_invalid_explain_reply_is_rejected(reply):
    with pytest.raises(replies.ReplyError):
        replies.check("reviewer", "explain", reply, "f")


def test_explain_gets_only_the_read_tools(tmp_path):
    context = role_tools.ToolContext(root=tmp_path)

    explain = {tool["name"] for tool in role_tools.toolset("reviewer", "explain", context)}
    review = {tool["name"] for tool in role_tools.toolset("reviewer", "review", context)}

    assert explain == READ_TOOLS
    assert explain == review


def test_dispatch_refuses_write_tools_for_explain(tmp_path):
    result = role_tools.dispatch("reviewer", "explain", role_tools.ToolContext(root=tmp_path),
                                 "write_project_file", {"path": "a.py", "content": "x"})

    assert result["ok"] is False
    assert result["error"]["code"] == "unknown_tool"


def test_review_still_rejects_a_contradicting_verdict():
    reply = {"summary": "s", "verdict": "approve", "blocking": ["x"], "non_blocking": []}

    with pytest.raises(replies.ReplyError):
        replies.check("reviewer", "review", reply, "f")


def test_review_still_accepts_a_consistent_approve():
    reply = {"summary": "s", "verdict": "approve", "blocking": [], "non_blocking": []}

    assert replies.check("reviewer", "review", reply, "f") == []
