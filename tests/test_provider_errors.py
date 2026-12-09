"""Client failures are sorted by structured markers only, and say nothing confidential."""
import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_orchestrator_graph import FakePorts, drive_to_stage

from application.agent import AgentError, ErrorCategory
from application.graph import build_graph
from infrastructure.llm.errors import classify


@pytest.mark.parametrize("status, category", [
    (429, ErrorCategory.LIMIT),
    (500, ErrorCategory.UNAVAILABLE), (502, ErrorCategory.UNAVAILABLE),
    (503, ErrorCategory.UNAVAILABLE), (504, ErrorCategory.UNAVAILABLE),
    (529, ErrorCategory.UNAVAILABLE),
    (401, ErrorCategory.AUTH), (403, ErrorCategory.AUTH),
    (402, ErrorCategory.PAYMENT_REQUIRED),
    (400, ErrorCategory.FORMAT), (413, ErrorCategory.FORMAT), (422, ErrorCategory.FORMAT),
])
def test_status_code_gives_its_category(status, category):
    assert classify(status) is category


@pytest.mark.parametrize("status", [None, 0, 200, 404, 418, 451, 599, "429", 429.0, True, [429]])
def test_an_unknown_or_malformed_status_has_no_category(status):
    assert classify(status) is None


SECRET = "sk-ant-api03-SECRET-TOKEN-and-private-customer-text"


def failed_reply(status, subtype="error_during_execution", text=SECRET):
    return json.dumps({"is_error": True, "subtype": subtype, "api_error_status": status,
                       "result": text})


@pytest.mark.parametrize("status, category", [
    (429, ErrorCategory.LIMIT), (529, ErrorCategory.UNAVAILABLE), (401, ErrorCategory.AUTH),
    (402, ErrorCategory.PAYMENT_REQUIRED), (400, ErrorCategory.FORMAT),
    (None, None), (404, None)])
def test_claude_failure_carries_the_category_of_its_status(status, category):
    from infrastructure.llm.claude import parse_reply

    with pytest.raises(AgentError) as failure:
        parse_reply(failed_reply(status))
    assert failure.value.category is category
    assert failure.value.api_error_status == status
    assert failure.value.subtype == "error_during_execution"


def test_a_limit_hidden_in_free_text_is_not_a_limit():
    from infrastructure.llm.claude import parse_reply

    with pytest.raises(AgentError) as failure:
        parse_reply(failed_reply(None, text="429 rate limit exceeded, usage limit reached"))
    assert failure.value.category is None


@pytest.mark.parametrize("status, message", [
    (429, "claude failed: limit - usage limit reached, choose another provider or wait for "
          "the reset (subtype=error_during_execution, api_error_status=429)"),
    (529, "claude failed: unavailable - provider is unavailable, choose another provider or "
          "try again later (subtype=error_during_execution, api_error_status=529)"),
    (None, "claude failed (subtype=error_during_execution, api_error_status=None)"),
    (404, "claude failed (subtype=error_during_execution, api_error_status=404)"),
])
def test_claude_failure_message_is_fixed_and_leaves_out_the_reply_text(status, message):
    from infrastructure.llm.claude import parse_reply

    with pytest.raises(AgentError) as failure:
        parse_reply(failed_reply(status))
    assert str(failure.value) == message


@pytest.mark.parametrize("status, phrase", [
    (429, "usage limit reached, choose another provider or wait for the reset"),
    (503, "provider is unavailable, choose another provider or try again later"),
    (401, "authentication failed, check the provider's sign-in or access"),
    (402, "payment required, check the provider's billing or plan"),
    (400, "the provider rejected the request as malformed"),
])
def test_each_category_has_its_fixed_phrase(status, phrase):
    from infrastructure.llm.errors import failure

    category = classify(status)
    assert str(failure("claude", "error_max_turns", status)) == (
        f"claude failed: {category} - {phrase} (subtype=error_max_turns, "
        f"api_error_status={status})")


def test_a_policy_failure_has_a_phrase_and_no_client_text():
    from infrastructure.llm.errors import PHRASES

    assert set(PHRASES) == set(ErrorCategory)
    assert PHRASES[ErrorCategory.POLICY] == "the provider refused the request by its policy"


@pytest.mark.parametrize("subtype, shown", [
    ("error_max_turns", "error_max_turns"),
    (SECRET, "unknown"), ("x" * 41, "unknown"), (None, "unknown"), (7, "unknown"),
])
def test_only_a_short_plain_subtype_is_shown(subtype, shown):
    from infrastructure.llm.claude import parse_reply

    reply = json.dumps({"is_error": True, "subtype": subtype, "result": SECRET})
    with pytest.raises(AgentError) as failure:
        parse_reply(reply)
    assert str(failure.value) == f"claude failed (subtype={shown}, api_error_status=None)"


@pytest.mark.parametrize("status", [True, "429", [SECRET], {"a": SECRET}, 10**30])
def test_a_status_that_is_not_a_plain_integer_is_not_shown(status):
    from infrastructure.llm.claude import parse_reply

    with pytest.raises(AgentError) as failure:
        parse_reply(failed_reply(status))
    assert str(failure.value) == (
        "claude failed (subtype=error_during_execution, api_error_status=None)")
    assert failure.value.category is None


def test_stdout_that_is_not_a_reply_is_not_repeated():
    from infrastructure.llm.claude import parse_reply

    for stdout in (f"Traceback ... {SECRET}", json.dumps({"no_result": SECRET}),
                   json.dumps([SECRET])):
        with pytest.raises(AgentError) as failure:
            parse_reply(stdout)
        assert str(failure.value) == "claude reply is not JSON with a result"
        assert failure.value.category is None


def test_a_result_that_is_not_one_json_object_is_a_format_error_without_the_text():
    from infrastructure.llm.claude import parse_reply

    for text in (SECRET, f'["{SECRET}"]', f'{{"a": 1}} {SECRET}'):
        with pytest.raises(AgentError) as failure:
            parse_reply(json.dumps({"subtype": "success", "result": text}))
        assert str(failure.value) == "the agent's result is not one JSON object"
        assert failure.value.category is ErrorCategory.FORMAT


class FailingPorts(FakePorts):
    """FakePorts whose first agent call of (role, stage) fails with the scripted AgentError."""

    def __init__(self, failing, error):
        super().__init__()
        self.failing, self.error = failing, error

    def run_agent(self, role, stage, context):
        if (role, stage) == self.failing and self.error:
            error, self.error = self.error, None
            self.calls.append(f"{role}/{stage}")
            raise error
        return super().run_agent(role, stage, context)


# LIMIT and UNAVAILABLE pause the run instead (tests/test_orchestrator_graph.py).
@pytest.mark.parametrize("category", [ErrorCategory.AUTH, None])
@pytest.mark.parametrize("failing, attempts, gates", [
    (("qa", "tests"), {"qa_tests": 1}, ["spec", "tasks"]),
    (("developer", "code"), {"qa_tests": 1, "developer": 1}, ["spec", "tasks", "tests"]),
])
def test_a_failed_client_call_spends_no_attempt_and_retry_runs_the_same_attempt(
        category, failing, attempts, gates):
    ports = FailingPorts(failing, AgentError("claude failed", category=category))
    graph = build_graph(ports, InMemorySaver())
    config = {"configurable": {"thread_id": "t"}}
    with pytest.raises(AgentError):
        drive_to_stage(graph, config, gates)
    saved = graph.get_state(config)
    assert saved.next == (failing[1] == "tests" and "qa_tests" or "developer",)
    assert saved.values["attempts"] == attempts
    result = graph.invoke(None, config)  # what `retry` does
    assert result["__interrupt__"][0].value["gate"] == failing[1]
    assert ports.calls.count("/".join(failing)) == 2
    assert graph.get_state(config).values["attempts"] == attempts


@pytest.mark.parametrize("status, shown", [(99, None), (100, 100), (599, 599), (600, None)])
def test_only_a_http_status_number_is_shown(status, shown):
    from infrastructure.llm.claude import parse_reply

    with pytest.raises(AgentError) as failure:
        parse_reply(failed_reply(status))
    assert failure.value.api_error_status == shown
