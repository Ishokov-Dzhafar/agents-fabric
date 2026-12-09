"""The bounded operation runner: retries, repair, tool rounds, budgets (task 006, EC-06/07/08/15).

The seam is `infrastructure.llm.operation.run_operation(adapter, messages, response_schema, tools,
*, dispatch, clock, sleep, jitter) -> OperationResult`. E5's shared API loop does not exist yet, so
this runner is that loop. Assumed contract (spec "Общие бюджеты операции"):

- `OperationResult(output, usage, diagnostics)`: `output` is a ReviewReply, `usage` the sum of the
  known token counts of every response, `diagnostics` a dict (keys in DIAGNOSTIC_KEYS).
- `clock()` is monotonic seconds, `sleep(seconds)` waits, `jitter()` returns seconds in [0, 0.25].
- `dispatch(name, arguments)` returns the review_tools envelope; it runs on the caller's thread.
- Failures are AgentError. Provider errors pass through unchanged. Budget errors have category None
  and a closed subtype: deadline, tool_rounds, tool_calls, tool_results. A protocol violation is
  category FORMAT, a refusal POLICY, an incomplete answer FORMAT.
- A transient error is category UNAVAILABLE, or category LIMIT with api_error_status 429. The
  optional `retry_after` attribute of an AgentError is whole seconds (int) or None/absent.
- A tool result is sent as {"role": "tool", "tool_call_id": id, "content": <json envelope>} after
  {"role": "assistant", "tool_calls": [{"id", "name", "arguments"}, ...]}.
"""
import copy
import json
import threading

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import MESSAGES, TOOLS, VALID_REPLY

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm.adapter import LLMResponse, ToolCall
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA, ReviewReply

FINAL = json.dumps(VALID_REPLY)
EXPECTED_REPLY = ReviewReply("ok", "approve", (), ())
LEAK = "LEAKED-SENTINEL-PATH-/etc/secret"
DIAGNOSTIC_KEYS = {"http_attempts", "retries", "repairs", "rounds", "tool_calls",
                   "request_latencies", "operation_latency", "backoff_durations",
                   "tool_durations", "ttft", "ttft_reason"}
FAIL_ENVELOPE = {"ok": False, "data": None, "error": {"code": "output_limit"},
                 "truncated": False}
TIMEOUT_ENVELOPE = {"ok": False, "data": None, "error": {"code": "tool_timeout"},
                    "truncated": False}


class Clock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class RecordingAdapter(FakeLLMAdapter):
    """A FakeLLMAdapter that snapshots each request and spends fake time per call."""

    def __init__(self, script, clock, durations=()):
        super().__init__(script)
        self.clock, self.durations = clock, list(durations)
        self.snapshots = []

    def complete(self, messages, response_schema, tools, timeout):
        self.snapshots.append({"messages": copy.deepcopy(messages), "schema": response_schema,
                               "tools": copy.deepcopy(tools), "timeout": timeout,
                               "at": self.clock()})
        self.clock.advance(self.durations.pop(0) if self.durations else 0.0)
        return super().complete(messages, response_schema, tools, timeout)


def envelope(text="x"):
    return {"ok": True, "data": {"text": text}, "error": None, "truncated": False}


def size_of(value):
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def sized(total):
    """A valid-looking tool envelope of exactly `total` UTF-8 bytes."""
    return envelope("x" * (total - size_of(envelope(""))))


class Tools:
    def __init__(self, clock, result=None, cost=0.0):
        self.clock, self.result, self.cost = clock, result, cost
        self.calls, self.threads = [], []

    def __call__(self, name, arguments):
        self.calls.append((name, arguments))
        self.threads.append(threading.get_ident())
        self.clock.advance(self.cost)
        outcome = self.result(name, arguments) if callable(self.result) else self.result
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome if outcome is not None else envelope()


class Run:
    def __init__(self, script, *, durations=(), jitter=0.0, result=None, cost=0.0,
                 messages=MESSAGES, tools=TOOLS):
        self.clock = Clock()
        self.adapter = RecordingAdapter(script, self.clock, durations)
        self.tools = Tools(self.clock, result, cost)
        self.sleeps, self.jitter, self.messages, self.tool_specs = [], jitter, messages, tools

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.clock.advance(seconds)

    def go(self):
        from infrastructure.llm.operation import run_operation

        return run_operation(self.adapter, self.messages, REVIEW_REPLY_SCHEMA, self.tool_specs,
                             dispatch=self.tools, clock=self.clock, sleep=self.sleep,
                             jitter=lambda: self.jitter)


def final(text=FINAL, usage=Usage()):
    return LLMResponse("final", text, usage=usage)


def calls(*specs, usage=Usage()):
    return LLMResponse("tool_calls", tool_calls=[
        ToolCall(cid, "read_project_file", args if args is not None else {"path": "a.py"})
        for cid, args in specs], usage=usage)


def call_batch(prefix, count):
    return calls(*[(f"{prefix}{i}", {"path": f"f{i}.py"}) for i in range(count)])


def transient(status=503):
    category = ErrorCategory.LIMIT if status == 429 else ErrorCategory.UNAVAILABLE
    return AgentError("provider failed", None, status, category)


def with_retry_after(error, seconds):
    error.retry_after = seconds
    return error


def fails(run, subtype=None, category=None):
    with pytest.raises(AgentError) as caught:
        run.go()
    assert caught.value.subtype == subtype
    assert caught.value.category == category
    return caught.value


# --- first response, request shape, diagnostics ---------------------------------------------

def test_a_valid_final_on_the_first_response_is_the_result():
    run = Run([final()])
    original = copy.deepcopy(MESSAGES)

    result = run.go()

    assert result.output == EXPECTED_REPLY
    assert len(run.adapter.snapshots) == 1
    request = run.adapter.snapshots[0]
    assert request["messages"] == original and run.messages == original
    assert request["schema"] == REVIEW_REPLY_SCHEMA and request["tools"] == TOOLS
    assert request["timeout"] == 30.0
    assert run.sleeps == [] and run.tools.calls == []


def test_diagnostics_of_a_single_request():
    run = Run([final()], durations=[2.0])

    diagnostics = run.go().diagnostics

    assert set(diagnostics) == DIAGNOSTIC_KEYS
    assert (diagnostics["http_attempts"], diagnostics["retries"], diagnostics["repairs"],
            diagnostics["rounds"], diagnostics["tool_calls"]) == (1, 0, 0, 0, 0)
    assert diagnostics["request_latencies"] == [2.0]
    assert diagnostics["operation_latency"] == 2.0
    assert diagnostics["backoff_durations"] == [] and diagnostics["tool_durations"] == []
    assert diagnostics["ttft"] is None and diagnostics["ttft_reason"] == "non_streaming"


def test_latencies_come_from_the_injected_clock():
    run = Run([transient(), calls(("c1", None), ("c2", None)), final()],
              durations=[2.0, 3.0, 1.5], jitter=0.0)
    run.tools.cost = 0.5

    diagnostics = run.go().diagnostics

    assert diagnostics["request_latencies"] == [2.0, 3.0, 1.5]
    assert diagnostics["backoff_durations"] == [1.0]
    assert diagnostics["tool_durations"] == [0.5, 0.5]
    assert diagnostics["operation_latency"] == 2.0 + 1.0 + 3.0 + 1.0 + 1.5
    assert (diagnostics["http_attempts"], diagnostics["retries"], diagnostics["rounds"],
            diagnostics["tool_calls"]) == (3, 1, 1, 2)


# --- transient errors and retries (EC-07) ----------------------------------------------------

@pytest.mark.parametrize("error", [
    AgentError("timeout", None, None, ErrorCategory.UNAVAILABLE),
    AgentError("connection", None, None, ErrorCategory.UNAVAILABLE),
    transient(408), transient(429), transient(500), transient(503), transient(529)])
def test_a_transient_error_is_retried_with_the_same_request_then_succeeds(error):
    run = Run([error, final()], jitter=0.25)

    result = run.go()

    first, second = run.adapter.snapshots
    assert first["messages"] == second["messages"] and first["tools"] == second["tools"]
    assert first["timeout"] == second["timeout"] == 30.0
    assert run.sleeps == [1.25]
    assert result.output == EXPECTED_REPLY
    assert (result.diagnostics["retries"], result.diagnostics["http_attempts"]) == (1, 2)


def test_retries_stop_after_two_and_the_last_error_is_raised():
    last = transient(502)
    run = Run([transient(500), transient(503), last, final()], jitter=0.25)

    error = fails(run, None, ErrorCategory.UNAVAILABLE)

    assert error.api_error_status == 502
    assert len(run.adapter.snapshots) == 3
    assert run.sleeps == [1.25, 2.25]


def test_the_jitter_is_at_most_250_ms():
    run = Run([transient(), final()], jitter=5.0)

    run.go()

    assert run.sleeps == [1.25]


@pytest.mark.parametrize("error", [
    AgentError("auth", None, 401, ErrorCategory.AUTH),
    AgentError("auth", None, 403, ErrorCategory.AUTH),
    AgentError("bad", None, 400, ErrorCategory.FORMAT),
    AgentError("pay", None, 402, ErrorCategory.PAYMENT_REQUIRED),
    AgentError("malformed answer", None, None, ErrorCategory.FORMAT)])
def test_other_provider_errors_are_terminal_and_never_retried(error):
    run = Run([error, final()])

    caught = fails(run, None, error.category)

    assert caught is error
    assert len(run.adapter.snapshots) == 1 and run.sleeps == []


@pytest.mark.parametrize(("retry_after", "expected"), [
    (5, 5.0), (60, 10.0), (10, 10.0), (0, 1.0), (None, 1.0), ("soon", 1.0), (-3, 1.0)])
def test_retry_after_is_bounded_to_ten_seconds_and_a_bad_value_falls_back(retry_after, expected):
    run = Run([with_retry_after(transient(429), retry_after), final()], jitter=0.0)

    run.go()

    assert run.sleeps == [expected]


def test_a_missing_retry_after_attribute_means_normal_backoff():
    error = transient(503)
    assert not hasattr(error, "retry_after") or error.retry_after is None
    run = Run([error, final()])

    run.go()

    assert run.sleeps == [1.0]


def test_retry_after_longer_than_the_remaining_deadline_never_sleeps_past_it():
    # The first request fails at 118 s, leaving 2 s; Retry-After asks for 10 s.
    run = Run([with_retry_after(transient(429), 10), final()], durations=[118.0])

    fails(run, "deadline")

    assert sum(run.sleeps) <= 2.0
    assert len(run.adapter.snapshots) == 1


def test_backoff_is_capped_by_the_remaining_deadline():
    run = Run([transient(), final()], durations=[119.5])

    fails(run, "deadline")

    assert sum(run.sleeps) <= 0.5
    assert len(run.adapter.snapshots) == 1


# --- refusal / incomplete are terminal and never repaired -----------------------------------

@pytest.mark.parametrize(("kind", "category"), [
    ("refusal", ErrorCategory.POLICY), ("incomplete", ErrorCategory.FORMAT)])
def test_refusal_and_incomplete_are_terminal_and_never_repaired(kind, category):
    run = Run([LLMResponse(kind), final()])

    fails(run, None, category)

    assert len(run.adapter.snapshots) == 1 and run.sleeps == []


@pytest.mark.parametrize(("kind", "category"), [
    ("refusal", ErrorCategory.POLICY), ("incomplete", ErrorCategory.FORMAT)])
def test_refusal_and_incomplete_in_the_repair_phase_are_terminal(kind, category):
    run = Run([final("not json"), LLMResponse(kind), final()])

    fails(run, None, category)

    assert len(run.adapter.snapshots) == 2


# --- one corrective request (EC-06) ----------------------------------------------------------

INVALID = [
    ("not json", "the review reply is not valid JSON"),
    ("```json\n" + FINAL + "\n```", "the review reply is not valid JSON"),
    ("[]", "the review reply is not a JSON object"),
    (json.dumps({"summary": "ok", "verdict": "approve", "blocking": []}),
     "the review reply does not match its format"),
    (json.dumps({**VALID_REPLY, "extra": 1}), "the review reply does not match its format"),
    (json.dumps({**VALID_REPLY, "verdict": "maybe"}),
     "the review reply does not match its format"),
    (json.dumps({**VALID_REPLY, "non_blocking": "x"}),
     "the review reply does not match its format"),
    (json.dumps({**VALID_REPLY, "blocking": ["fix"]}),
     "the review reply does not match its format"),
]


@pytest.mark.parametrize(("candidate", "violation"), INVALID)
def test_an_invalid_final_gets_exactly_one_corrective_request_without_tools(candidate, violation):
    run = Run([final(candidate), final()])

    result = run.go()

    first, repair = run.adapter.snapshots
    assert result.output == EXPECTED_REPLY and result.diagnostics["repairs"] == 1
    assert not repair["tools"]
    assert repair["schema"] == REVIEW_REPLY_SCHEMA
    sent = json.dumps(repair["messages"][len(first["messages"]):], ensure_ascii=False)
    assert repair["messages"][:len(first["messages"])] == first["messages"]
    assert json.dumps(candidate)[1:-1] in sent or candidate in sent
    assert json.dumps(json.dumps(REVIEW_REPLY_SCHEMA))[1:-1] in sent
    assert violation in sent


@pytest.mark.parametrize(("candidate", "violation"), INVALID)
def test_a_second_invalid_final_is_terminal_with_no_third_request(candidate, violation):
    run = Run([final(candidate), final(candidate), final()])

    fails(run, None, ErrorCategory.FORMAT)

    assert len(run.adapter.snapshots) == 2


def test_the_repaired_reply_is_checked_with_the_domain_rules_again():
    run = Run([final("not json"), final(json.dumps({**VALID_REPLY, "blocking": ["fix"]}))])

    fails(run, None, ErrorCategory.FORMAT)


def test_tool_calls_in_the_repair_phase_are_rejected_without_dispatch():
    run = Run([final("not json"), calls(("c1", None)), final()])

    fails(run, None, ErrorCategory.FORMAT)

    assert run.tools.calls == [] and len(run.adapter.snapshots) == 2


def test_a_transient_error_during_the_repair_is_retried_with_the_same_corrective_request():
    run = Run([final("not json"), transient(), final()])

    result = run.go()

    assert [s["messages"] for s in run.adapter.snapshots][1] == (
        run.adapter.snapshots[2]["messages"])
    assert not run.adapter.snapshots[2]["tools"]
    assert result.diagnostics["repairs"] == 1 and result.diagnostics["retries"] == 1


# --- usage -----------------------------------------------------------------------------------

def test_usage_is_summed_over_every_response_including_tool_rounds_and_the_repair():
    run = Run([calls(("c1", None), usage=Usage(10, 1)), final("not json", Usage(20, 2)),
               final(usage=Usage(30, 3))])

    assert run.go().usage == Usage(60, 6)


def test_unknown_usage_stays_unknown_and_is_not_invented():
    run = Run([calls(("c1", None), usage=Usage(None, 3)), final(usage=Usage(None, 4))])

    assert run.go().usage == Usage(None, 7)


def test_a_response_without_usage_does_not_hide_the_known_counts_of_others():
    run = Run([calls(("c1", None), usage=Usage(10, None)), final(usage=Usage(7, 5))])

    assert run.go().usage == Usage(17, 5)


def test_all_unknown_usage_is_unknown_not_zero():
    assert Run([final()]).go().usage == Usage(None, None)


# --- tool rounds, call slots, batches (EC-08) -----------------------------------------------

def test_tool_results_come_back_with_the_exact_call_ids_in_order():
    results = {"a.py": envelope("A"), "b.py": envelope("B")}
    run = Run([calls(("call_x", {"path": "a.py"}), ("call_y", {"path": "b.py"})), final()],
              result=lambda name, args: results[args["path"]])

    run.go()

    sent = run.adapter.snapshots[1]["messages"]
    base = len(MESSAGES)
    assert sent[:base] == MESSAGES
    assistant, first, second = sent[base:]
    assert assistant["role"] == "assistant"
    assert [(c["id"], c["name"], c["arguments"]) for c in assistant["tool_calls"]] == [
        ("call_x", "read_project_file", {"path": "a.py"}),
        ("call_y", "read_project_file", {"path": "b.py"})]
    assert (first["role"], first["tool_call_id"]) == ("tool", "call_x")
    assert (second["role"], second["tool_call_id"]) == ("tool", "call_y")
    assert json.loads(first["content"]) == envelope("A")
    assert json.loads(second["content"]) == envelope("B")


def test_calls_in_a_batch_run_one_after_another_on_the_callers_thread():
    run = Run([call_batch("c", 3), final()])

    run.go()

    assert [args["path"] for _, args in run.tools.calls] == ["f0.py", "f1.py", "f2.py"]
    assert set(run.tools.threads) == {threading.get_ident()}


def test_six_tool_rounds_then_a_final_are_allowed():
    run = Run([calls((f"c{i}", None)) for i in range(6)] + [final()])

    result = run.go()

    assert len(run.adapter.snapshots) == 7 and result.diagnostics["rounds"] == 6


def test_the_seventh_tool_round_is_rejected_before_any_handler_runs():
    run = Run([calls((f"c{i}", None)) for i in range(7)] + [final()])

    fails(run, "tool_rounds")

    assert len(run.tools.calls) == 6 and len(run.adapter.snapshots) == 7


def test_twelve_calls_in_six_rounds_are_allowed():
    run = Run([call_batch(f"r{i}_", 2) for i in range(6)] + [final()])

    assert run.go().diagnostics["tool_calls"] == 12


def test_a_batch_over_the_remaining_call_budget_is_rejected_as_a_whole():
    run = Run([call_batch("a", 10), call_batch("b", 3), final()])

    fails(run, "tool_calls")

    assert len(run.tools.calls) == 10  # none of the second batch ran


def test_a_single_batch_of_thirteen_runs_nothing():
    run = Run([call_batch("a", 13), final()])

    fails(run, "tool_calls")

    assert run.tools.calls == []


def test_invalid_and_unknown_calls_spend_a_slot_and_return_a_safe_error_to_the_model():
    refused = {"ok": False, "data": None, "error": {"code": "invalid_arguments"},
               "truncated": False}
    run = Run([call_batch("a", 6), call_batch("b", 6), call_batch("c", 1), final()],
              result=refused)

    fails(run, "tool_calls")

    assert len(run.tools.calls) == 12
    sent = run.adapter.snapshots[1]["messages"][len(MESSAGES) + 1:]
    assert [json.loads(m["content"]) for m in sent] == [refused] * 6


def test_the_loop_continues_after_an_unknown_tool_with_the_real_registry(tmp_path):
    from functools import partial

    from infrastructure.llm.review_tools import dispatch

    (tmp_path / "a.py").write_text("print(1)\n")
    real = partial(dispatch, root=str(tmp_path), allowlist={"a.py"})
    script = [LLMResponse("tool_calls", tool_calls=[
        ToolCall("c1", "rm_rf", {}),
        ToolCall("c2", "read_project_file", {"path": "a.py", "offset": 0, "length": 64})]),
        final()]
    run = Run(script)
    run.tools = real

    result = run.go()

    sent = run.adapter.snapshots[1]["messages"][len(MESSAGES) + 1:]
    assert json.loads(sent[0]["content"])["error"] == {"code": "unknown_tool"}
    assert json.loads(sent[1]["content"])["data"]["text"] == "print(1)\n"
    assert result.diagnostics["tool_calls"] == 2


def test_a_duplicate_call_id_with_other_arguments_is_a_protocol_error_before_any_dispatch():
    run = Run([calls(("c1", {"path": "a.py"})),
               calls(("c2", {"path": "b.py"}), ("c1", {"path": "other.py"})), final()])

    fails(run, None, ErrorCategory.FORMAT)

    assert run.tools.calls == [("read_project_file", {"path": "a.py"})]


def test_a_repeated_call_id_with_the_same_arguments_returns_the_cached_result_and_spends_a_slot():
    run = Run([calls(("c1", None), ("c1", None)), call_batch("n", 11), final()])

    fails(run, "tool_calls")  # 2 slots spent by the pair, 11 more do not fit in 12

    assert len(run.tools.calls) == 1


def test_the_cached_result_of_a_repeated_call_is_the_first_one():
    answers = iter([envelope("first"), envelope("second")])
    run = Run([calls(("c1", None)), calls(("c1", None)), final()],
              result=lambda name, args: next(answers))

    run.go()

    sent = run.adapter.snapshots[2]["messages"]
    assert json.loads(sent[-1]["content"]) == envelope("first")
    assert len(run.tools.calls) == 1


def test_a_transient_retry_never_dispatches_an_executed_tool_again():
    run = Run([calls(("c1", None)), transient(), final()])

    run.go()

    assert len(run.tools.calls) == 1
    assert run.adapter.snapshots[1]["messages"] == run.adapter.snapshots[2]["messages"]


# --- tool results budget ----------------------------------------------------------------------

def test_tool_results_up_to_65536_bytes_in_total_are_sent():
    run = Run([call_batch("a", 4), final()], result=sized(16384))

    run.go()

    sent = run.adapter.snapshots[1]["messages"][len(MESSAGES) + 1:]
    assert [json.loads(m["content"]) for m in sent] == [sized(16384)] * 4


def test_the_operation_stops_when_not_even_the_minimal_envelope_fits_the_total():
    sizes = iter([16384, 16384, 16384, 16384, 100])
    run = Run([call_batch("a", 4), calls(("late", None)), final()],
              result=lambda name, args: sized(next(sizes)))

    fails(run, "tool_results")

    assert len(run.adapter.snapshots) == 2  # the request with the late result is never sent


def test_a_result_that_no_longer_fits_is_replaced_by_the_minimal_output_limit_envelope():
    sizes = iter([16384, 16384, 16384, 16000, 1000])
    run = Run([call_batch("a", 4), calls(("late", None)), final()],
              result=lambda name, args: sized(next(sizes)))

    run.go()

    sent = run.adapter.snapshots[2]["messages"]
    assert json.loads(sent[-1]["content"]) == FAIL_ENVELOPE
    assert [json.loads(m["content"]) for m in sent[-6:-2]] == [
        sized(16384)] * 3 + [sized(16000)]


def test_one_result_over_16384_bytes_is_replaced_by_the_output_limit_envelope():
    run = Run([calls(("c1", None)), final()], result=sized(16385))

    run.go()

    sent = run.adapter.snapshots[1]["messages"]
    assert json.loads(sent[-1]["content"]) == FAIL_ENVELOPE


# --- tool time and deadline (EC-15) -----------------------------------------------------------

def test_a_tool_that_takes_five_seconds_is_accepted():
    run = Run([calls(("c1", None)), final()], cost=5.0, result=envelope("kept"))

    run.go()

    assert json.loads(run.adapter.snapshots[1]["messages"][-1]["content"]) == envelope("kept")


@pytest.mark.parametrize("outcome", [envelope("late"), TimeoutError()])
def test_a_tool_over_five_seconds_becomes_a_tool_timeout_and_the_loop_continues(outcome):
    run = Run([calls(("c1", None)), final()], cost=5.5, result=outcome)

    result = run.go()

    assert json.loads(run.adapter.snapshots[1]["messages"][-1]["content"]) == TIMEOUT_ENVELOPE
    assert result.diagnostics["tool_calls"] == 1


def test_the_request_timeout_is_the_remaining_deadline_when_below_thirty_seconds():
    run = Run([calls(("c1", None)), final()], durations=[95.0])

    run.go()

    assert [s["timeout"] for s in run.adapter.snapshots] == [30.0, 25.0]


def test_no_request_starts_once_the_deadline_is_used_up():
    run = Run([calls(("c1", None)), final()], durations=[0.0], cost=120.0)

    fails(run, "deadline")

    assert len(run.adapter.snapshots) == 1


def test_a_tool_round_answered_after_the_deadline_dispatches_nothing():
    run = Run([calls(("c1", None)), final()], durations=[121.0])

    fails(run, "deadline")

    assert run.tools.calls == []


def test_no_further_tool_starts_after_the_deadline_passes_inside_a_batch():
    run = Run([calls(("c1", None), ("c2", None)), final()], durations=[118.0], cost=3.0)

    fails(run, "deadline")

    assert len(run.tools.calls) == 1 and len(run.adapter.snapshots) == 1


def test_the_deadline_is_one_hundred_twenty_seconds_for_the_whole_operation():
    # Requests of 40 s each: the third ends at 120 s and a fourth cannot start.
    run = Run([calls(("a", None)), calls(("b", None)), calls(("c", None)), final()],
              durations=[40.0, 40.0, 40.0])

    fails(run, "deadline")

    assert len(run.adapter.snapshots) == 3


# --- budgets are shared and never reset -------------------------------------------------------

def test_two_transient_retries_are_shared_by_the_whole_operation():
    run = Run([transient(), calls(("c1", None)), transient(), final("not json"), transient(),
               final()])

    fails(run, None, ErrorCategory.UNAVAILABLE)

    assert len(run.adapter.snapshots) == 5 and run.sleeps == [1.0, 2.0]


def test_the_backoff_of_the_second_retry_is_two_seconds_even_across_phases():
    run = Run([calls(("c1", None)), transient(), calls(("c2", None)), transient(), final()],
              jitter=0.25)

    run.go()

    assert run.sleeps == [1.25, 2.25]


def test_the_largest_possible_operation_makes_exactly_ten_http_attempts():
    script = ([transient(), transient()] + [calls((f"c{i}", None)) for i in range(6)]
              + [final("not json"), final()])
    run = Run(script)

    result = run.go()

    assert len(run.adapter.snapshots) == 10
    assert (result.diagnostics["http_attempts"], result.diagnostics["retries"],
            result.diagnostics["repairs"], result.diagnostics["rounds"]) == (10, 2, 1, 6)


# --- safe errors ------------------------------------------------------------------------------

@pytest.mark.parametrize("script", [
    [calls(("c1", {"path": LEAK}))] * 7,
    [final(LEAK), final(LEAK)],
    [LLMResponse("refusal")],
    [transient(), transient(), transient()],
])
def test_error_text_never_carries_arguments_candidates_or_paths(script):
    run = Run(script)

    with pytest.raises(AgentError) as caught:
        run.go()

    assert LEAK not in str(caught.value) and "etc/secret" not in str(caught.value)
    assert LEAK not in repr(caught.value.args)
