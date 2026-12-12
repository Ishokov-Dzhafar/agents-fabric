"""The strict ReviewReply and its JSON Schema (structured outputs task 003: EC-02, EC-03)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from application.agent import AgentResult
from domain import replies
from infrastructure.llm.review_reply import (
    MAX_PAYLOAD_BYTES,
    REVIEW_REPLY_SCHEMA,
    ReviewReplyError,
    parse_review_reply,
)

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {"summary", "verdict", "blocking", "non_blocking"}
APPROVE = {"summary": "ok", "verdict": "approve", "blocking": [], "non_blocking": ["nit"]}
CHANGES = {"summary": "bad", "verdict": "changes_requested",
           "blocking": ["a.py:3 EC-01 wrong"], "non_blocking": []}


def text(reply):
    return json.dumps(reply)


def test_a_valid_reply_is_parsed_into_exactly_four_fields():
    reply = parse_review_reply(text(CHANGES))

    assert (reply.summary, reply.verdict) == ("bad", "changes_requested")
    assert list(reply.blocking) == ["a.py:3 EC-01 wrong"]
    assert list(reply.non_blocking) == []
    assert reply.to_output() == CHANGES


def test_an_empty_summary_is_valid():
    assert parse_review_reply(text({**APPROVE, "summary": ""})).summary == ""


def test_whitespace_around_the_object_is_not_text_around_it():
    assert parse_review_reply(f"\n  {text(APPROVE)}\n").verdict == "approve"


@pytest.mark.parametrize("key", sorted(FIELDS))
def test_a_missing_field_is_rejected(key):
    with pytest.raises(ReviewReplyError):
        parse_review_reply(text({k: v for k, v in APPROVE.items() if k != key}))


@pytest.mark.parametrize("extra", ["dispute", "violations", "Summary", ""])
def test_an_extra_field_is_rejected(extra):
    with pytest.raises(ReviewReplyError):
        parse_review_reply(text({**APPROVE, extra: None}))


@pytest.mark.parametrize("key, value", [
    ("summary", 1), ("summary", True), ("summary", None), ("summary", ["x"]),
    ("verdict", True), ("verdict", 1), ("verdict", None), ("verdict", "Approve"),
    ("verdict", "approved"), ("verdict", ""),
    ("blocking", "a.py:1"), ("blocking", None), ("blocking", [1]), ("blocking", [True]),
    ("blocking", [None]), ("blocking", ["  "]), ("blocking", [""]), ("blocking", {"a": "b"}),
    ("non_blocking", "x"), ("non_blocking", [0]), ("non_blocking", [" \n"]),
    ("non_blocking", None),
])
def test_a_wrong_type_or_value_is_rejected_without_coercion(key, value):
    with pytest.raises(ReviewReplyError):
        parse_review_reply(text({**APPROVE, key: value}))


def test_the_verdict_must_agree_with_blocking():
    contradictions = [{**APPROVE, "blocking": ["x"]},
                      {**CHANGES, "blocking": [], "non_blocking": ["only a nit"]}]
    for reply in contradictions:
        with pytest.raises(ReviewReplyError):
            parse_review_reply(text(reply))


def test_the_business_rule_is_the_domain_validator(monkeypatch):
    seen = []

    def spy(role, stage, reply, feature):
        seen.append((role, stage, dict(reply)))
        return []

    monkeypatch.setattr(replies, "check", spy)

    parse_review_reply(text(APPROVE))

    assert seen == [("reviewer", "review", APPROVE)]


def test_a_domain_rejection_becomes_a_review_reply_error(monkeypatch):
    def reject(role, stage, reply, feature):
        raise replies.ReplyError(role, stage, "nope", reply)

    monkeypatch.setattr(replies, "check", reject)

    with pytest.raises(ReviewReplyError):
        parse_review_reply(text(APPROVE))


@pytest.mark.parametrize("raw", [
    "", "not json", "[]", '"approve"', "null", "1", "true",
    "{'summary': 'x'}", '{"summary": "x",}',
])
def test_text_that_is_not_one_json_object_is_rejected(raw):
    with pytest.raises(ReviewReplyError):
        parse_review_reply(raw)


@pytest.mark.parametrize("wrap", [
    "```json\n{}\n```", "```\n{}\n```", "Here is my review: {}", "{}\nThat is all.",
    "{}{}", "{} {}",
])
def test_fenced_json_and_text_around_the_object_are_rejected(wrap):
    with pytest.raises(ReviewReplyError):
        parse_review_reply(wrap.replace("{}", text(APPROVE)))


def test_the_payload_limit_is_65536_bytes():
    assert MAX_PAYLOAD_BYTES == 65536


def padded(size):
    base = len(text({**APPROVE, "summary": ""}).encode())
    return text({**APPROVE, "summary": "a" * (size - base)})


def test_a_payload_of_exactly_the_limit_is_accepted_and_one_byte_more_is_rejected():
    assert len(padded(65536).encode()) == 65536
    assert len(parse_review_reply(padded(65536)).summary) > 65000
    with pytest.raises(ReviewReplyError):
        parse_review_reply(padded(65537))


def test_the_limit_counts_utf8_bytes_not_characters():
    wide = json.dumps({**APPROVE, "summary": "é" * 40000}, ensure_ascii=False)

    assert len(wide) < 65536 < len(wide.encode())
    with pytest.raises(ReviewReplyError):
        parse_review_reply(wide)


def test_the_error_carries_no_part_of_the_model_reply():
    secret = "sk-SECRET-customer-text"
    attempts = [text({**APPROVE, "summary": 5, "extra": secret}),
                f"```json\n{secret}\n```", secret, text({**APPROVE, "blocking": [secret]})]
    for raw in attempts:
        with pytest.raises(ReviewReplyError) as error:
            parse_review_reply(raw)
        assert secret not in str(error.value) and secret not in repr(error.value.args)


def test_the_schema_is_a_closed_object_with_the_four_fields():
    assert REVIEW_REPLY_SCHEMA["type"] == "object"
    assert REVIEW_REPLY_SCHEMA["additionalProperties"] is False
    assert set(REVIEW_REPLY_SCHEMA["properties"]) == FIELDS
    assert set(REVIEW_REPLY_SCHEMA["required"]) == FIELDS
    assert len(REVIEW_REPLY_SCHEMA["required"]) == 4


def test_the_schema_types_match_the_validator():
    props = REVIEW_REPLY_SCHEMA["properties"]

    assert props["summary"]["type"] == "string"
    assert "minLength" not in props["summary"]  # an empty summary is valid
    assert props["verdict"]["enum"] == list(replies.VERDICTS) == ["approve", "changes_requested"]
    for key in ("blocking", "non_blocking"):
        assert props[key]["type"] == "array"
        assert props[key]["items"]["type"] == "string"


def test_the_schema_is_plain_json():
    assert json.loads(json.dumps(REVIEW_REPLY_SCHEMA)) == REVIEW_REPLY_SCHEMA


def test_schema_and_validator_agree_on_what_is_required_and_allowed():
    """Every schema-required key is needed and no key outside `properties` is accepted."""
    for key in REVIEW_REPLY_SCHEMA["required"]:
        with pytest.raises(ReviewReplyError):
            parse_review_reply(text({k: v for k, v in APPROVE.items() if k != key}))
    with pytest.raises(ReviewReplyError):
        parse_review_reply(text({**APPROVE, "unlisted": 1}))
    for verdict in REVIEW_REPLY_SCHEMA["properties"]["verdict"]["enum"]:
        blocking = ["x"] if verdict == "changes_requested" else []
        assert parse_review_reply(text({**APPROVE, "verdict": verdict,
                                        "blocking": blocking})).verdict == verdict


def test_schema_fields_match_the_reply_format_the_agent_is_told():
    told = replies.instructions("reviewer", "review", "feature")["keys"]

    assert set(told) == set(REVIEW_REPLY_SCHEMA["properties"])
    for verdict in replies.VERDICTS:
        assert verdict in told["verdict"]


def test_the_reviewer_prompt_names_the_same_verdicts_and_blocking():
    prompt = (ROOT / "agents" / "reviewer.md").read_text()

    for verdict in REVIEW_REPLY_SCHEMA["properties"]["verdict"]["enum"]:
        assert f"`{verdict}`" in prompt
    assert "blocking" in prompt


def test_the_domain_format_of_the_reviewer_stage_has_the_same_keys_as_the_schema():
    assert set(replies.formats("feature")["reviewer", "review"]) == FIELDS


def test_the_output_keeps_the_old_agent_result_and_checkpoint_shape():
    output = parse_review_reply(text(CHANGES)).to_output()
    result = AgentResult(output=output, tokens=9)

    assert type(output) is dict and set(output) == FIELDS
    assert json.loads(json.dumps(result.output)) == CHANGES
    assert replies.check("reviewer", "review", output, "feature") == []


def test_importing_the_contract_adds_no_pydantic_or_sdk():
    code = ("import sys\n"
            "import infrastructure.llm.review_reply, infrastructure.llm.adapter\n"
            "bad = [m for m in ('pydantic', 'openai', 'anthropic', 'httpx', 'requests') "
            "if m in sys.modules]\n"
            "sys.exit(','.join(bad) or 0)\n")

    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)

    assert done.returncode == 0, done.stderr
