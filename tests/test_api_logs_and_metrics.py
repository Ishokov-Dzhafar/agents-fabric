"""API operation logs, sentinel safety and latency metrics (task 009, EC-16 and EC-18).

Seams (what the developer builds; production code only):

1. `infrastructure/logs.py`, allowlist only:
   - EVENTS gets "api_done" and "api_failed".
   - ENUMS gets "category" == the values of `ErrorCategory`, "budget" == {"deadline",
     "tool_rounds", "tool_calls", "tool_results"} and "ttft_reason" == {"non_streaming"}
     (`role` and `stage` already exist).
   - COUNTERS gets "http_attempts", "retries", "repairs", "rounds", "tool_calls",
     "operation_latency", "request_latency_total", "request_latency_max", "backoff_total",
     "tool_total" (numbers only; the existing rule `type(value) in (int, float, bool)` stays).
2. `infrastructure/llm/operation.py`: when the operation fails, `run_operation` sets
   `error.diagnostics` on the AgentError it re-raises: the same dict as `OperationResult.
   diagnostics` (keys of DIAGNOSTIC_KEYS) with the final `rounds`, `tool_calls` and
   `operation_latency` (today they are filled in on success only). Nothing else changes there.
3. `infrastructure/llm/api_reviewer.py`: `run_agent` emits one line per operation through
   `logs.event` on a logger under "orchestrator." (the way ClaudeAgent emits agent_done): "api_done"
   on success, "api_failed" on an AgentError (which is re-raised unchanged). Fields: role, stage,
   http_attempts, retries, repairs, rounds, tool_calls, operation_latency, request_latency_total
   (sum of request_latencies), request_latency_max, backoff_total (sum of backoff_durations),
   tool_total (sum of tool_durations), ttft_reason="non_streaming"; "api_failed" adds `category`
   when the error has one and `budget` when its subtype is a budget name. No other value (no
   provider text, no subtype that is not a budget name) is logged. `AgentResult` keeps its three
   fields, so application/graph.py and the checkpoint are untouched.

Time-to-first-byte is not exposed by the transport, so no name is specified for it (spec: "если
доступно транспорту").
"""
import dataclasses
import itertools
import json
import logging
import time
import traceback

import pytest
from fake_llm import FakeLLMAdapter
from llm_conformance import VALID_REPLY
from test_api_reviewer import LIST, LIST_ARGS, READ, calls, final, review_context
from test_llm_transport import FakeResponse, Net

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure import bootstrap, logs
from infrastructure.llm import review_tools
from infrastructure.llm.adapter import LLMResponse
from infrastructure.llm.anthropic_messages import AnthropicMessagesAdapter
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.llm.transport import make_transport
from infrastructure.llm.wire import MAX_WIRE

PROMPT = "SENTINEL-PROMPT-91c2"
ARG = "SENTINEL-ARG-5d7e"
PATH = "SENTINEL-PATH-3b9a"
REFUSAL = "SENTINEL-REFUSAL-c04f"
VERDICT = "SENTINEL-VERDICT-77ab"
KEY = "sk-SENTINEL-KEY-0123456789"
BODY = "SENTINEL-BODY-e51d"
SENTINELS = (PROMPT, ARG, PATH, REFUSAL, VERDICT, KEY, BODY, "SENTINEL")
KEY_VARIABLE = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
NO_SLEEP = {"sleep": lambda seconds: None, "jitter": lambda: 0.0}
INVALID = json.dumps({"summary": "s", "verdict": VERDICT, "blocking": [], "non_blocking": []})


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/global.md").write_text("G-RULES")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "rules/global.md"))
    proj = tmp_path / "proj"
    files = {"AGENTS.md": "P-RULES", "app/core.py": "def f():\n    return 1\n",
             f"app/{PATH}.py": f"x = '{PROMPT}'\n", "specs/feature.md": f"# Spec {PROMPT}\n",
             "tasks/001.md": "# Task\n", ".env": "SECRET=1\n",
             "pyproject.toml": '[tool.factory.llm]\nproviders = ["claude", "codex"]\n'
                               '[tool.factory.llm.models.claude.api]\nreviewer = "model-1"\n'}
    for rel, text in files.items():
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        (proj / rel).write_text(text)
    return proj


def context(project):
    ctx = review_context(project, diff=f"+{PROMPT}\n")
    ctx["task"] = {"path": "tasks/001.md", "title": f"Task {PROMPT}"}
    ctx["changed_files"] = ["app/core.py", f"app/{PATH}.py"]
    return ctx


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class TimedAdapter(FakeLLMAdapter):
    """Spends fake time per request, whatever the answer is."""

    def __init__(self, script, clock, durations):
        super().__init__(script)
        self.clock, self.durations = clock, list(durations)

    def complete(self, messages, response_schema, tools, timeout):
        self.clock.advance(self.durations.pop(0))
        return super().complete(messages, response_schema, tools, timeout)


def timed_agent(script, durations, monkeypatch, tool_cost=0.0):
    clock = Clock()
    for name, handler in dict(review_tools.REGISTRY).items():
        def spend(*args, _handler=handler, **kwargs):
            clock.advance(tool_cost)
            return _handler(*args, **kwargs)

        monkeypatch.setitem(review_tools.REGISTRY, name, spend)
    agent = ApiReviewerAgent(TimedAdapter(script, clock, durations), clock=clock,
                             sleep=clock.advance, jitter=lambda: 0.0)
    return agent


def operate(agent, ctx):
    """(result, error) of one run inside the log files of the orchestrator."""
    with logs.to_files():
        try:
            return agent.run_agent("reviewer", "review", ctx), None
        except AgentError as error:
            return None, error


def log_lines(logs_dir, name="debug.log"):
    path = logs_dir / name
    return [line.split(" orchestrator: ", 1)[1] for line in path.read_text().splitlines()] \
        if path.exists() else []


def api_lines(logs_dir, event):
    return [line for line in log_lines(logs_dir) if line.split(" ")[0] == event]


def fields(line):
    return dict(token.split("=", 1) for token in line.split(" ")[1:])


def surfaces(logs_dir, error=None, result=None):
    texts = [path.name + "\n" + path.read_text() for path in logs_dir.rglob("*") if path.is_file()]
    if error is not None:
        texts += [str(error), repr(error), repr(vars(error)),
                  "".join(traceback.format_exception(error))]
    if result is not None:
        texts += [repr(result), json.dumps(dataclasses.asdict(result))]
    return "\n".join(texts)


def assert_clean(logs_dir, error=None, result=None):
    text = surfaces(logs_dir, error, result)
    for sentinel in SENTINELS:
        assert sentinel not in text, sentinel


# ---- EC-16: every failure branch of the real pipeline ------------------------------------------

def wire_agent(monkeypatch, provider, response=None, error=None):
    net = Net(monkeypatch, response=response, error=error)
    transport = make_transport(provider, {KEY_VARIABLE[provider]: KEY})
    adapter = (OpenAIChatAdapter if provider == "openai" else AnthropicMessagesAdapter)(
        "model-x", transport)
    return ApiReviewerAgent(adapter, **NO_SLEEP), net


def message(provider, kind):
    if provider == "openai":
        choice = {"refusal": {"finish_reason": "stop", "message": {
            "role": "assistant", "content": None, "refusal": REFUSAL}},
            "incomplete": {"finish_reason": "length", "message": {
                "role": "assistant", "content": BODY}}}[kind]
        return {"choices": [choice], "usage": {"prompt_tokens": 3, "completion_tokens": 4}}
    stop, text = {"refusal": ("refusal", REFUSAL), "incomplete": ("max_tokens", BODY)}[kind]
    return {"type": "message", "stop_reason": stop, "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": 3, "output_tokens": 4}}


def error_body():
    return json.dumps({"error": {"message": f"{BODY} {KEY} {PROMPT} {ARG} {PATH}"}}).encode()


WIRE_CASES = {
    "refusal": (lambda p: dict(response=FakeResponse(body=json.dumps(
        message(p, "refusal")).encode())), ErrorCategory.POLICY, 1),
    "incomplete": (lambda p: dict(response=FakeResponse(body=json.dumps(
        message(p, "incomplete")).encode())), ErrorCategory.FORMAT, 1),
    "transient_exhausted": (lambda p: dict(response=FakeResponse(503, {"Retry-After": "soon"},
                                                                   error_body())),
                            ErrorCategory.UNAVAILABLE, 3),
    "auth": (lambda p: dict(response=FakeResponse(401, body=error_body())),
             ErrorCategory.AUTH, 1),
    "rejected_request": (lambda p: dict(response=FakeResponse(400, body=error_body())),
                         ErrorCategory.FORMAT, 1),
    "unknown_status": (lambda p: dict(response=FakeResponse(418, body=error_body())),
                       ErrorCategory.FORMAT, 1),
    "connection_failure": (lambda p: dict(error=OSError(f"{KEY} {BODY} {PATH}")),
                           ErrorCategory.UNAVAILABLE, 3),
    "not_json": (lambda p: dict(response=FakeResponse(body=b"{" + BODY.encode())),
                 ErrorCategory.FORMAT, 1),
    "oversized_wire": (lambda p: dict(response=FakeResponse(
        body=b'{"pad": "' + BODY.encode() + b"A" * (MAX_WIRE + 10) + b'"}')),
        ErrorCategory.FORMAT, 1),
}


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
@pytest.mark.parametrize("case", sorted(WIRE_CASES))
def test_a_wire_failure_leaks_nothing_into_logs_state_or_the_error(
        project, logs_dir, monkeypatch, provider, case):
    build, category, attempts = WIRE_CASES[case]
    agent, net = wire_agent(monkeypatch, provider, **build(provider))

    result, error = operate(agent, context(project))

    assert result is None and isinstance(error, AgentError) and error.category is category
    assert len(net.connections) == attempts
    assert_clean(logs_dir, error=error)
    [line] = api_lines(logs_dir, "api_failed")
    assert fields(line)["category"] == category.value and fields(line)["role"] == "reviewer"
    assert api_lines(logs_dir, "api_done") == []


def fake_cases():
    list_call = ("c1", LIST, LIST_ARGS)
    many = [("c%d" % i, READ, {"path": f"app/{ARG}", "offset": 0, "length": 8}) for i in range(13)]
    return {
        "invalid_final_then_repair_failure": (
            lambda clock: [LLMResponse("final", INVALID), LLMResponse("final", INVALID)],
            None, ErrorCategory.FORMAT, 2),
        "tool_calls_in_the_repair": (
            lambda clock: [LLMResponse("final", INVALID), calls((
                "c9", READ, {"path": ARG, "offset": 0, "length": 8}))],
            None, ErrorCategory.FORMAT, 2),
        "seventh_tool_round": (
            lambda clock: [calls((f"c{i}", READ, {"path": f"app/{ARG}", "offset": 0, "length": 8}))
                           for i in range(7)], "tool_rounds", None, 7),
        "oversized_batch": (lambda clock: [calls(*many)], "tool_calls", None, 1),
        "duplicate_call_id": (lambda clock: [calls(
            ("a", READ, {"path": f"app/{ARG}", "offset": 0, "length": 8}),
            ("a", READ, {"path": f"app/{PATH}", "offset": 0, "length": 8}))],
            None, ErrorCategory.FORMAT, 1),
        "deadline": (lambda clock: [calls(list_call)], "deadline", None, 1),
        "refusal": (lambda clock: [LLMResponse("refusal")], None, ErrorCategory.POLICY, 1),
        "incomplete": (lambda clock: [LLMResponse("incomplete")], None, ErrorCategory.FORMAT, 1),
    }


@pytest.mark.parametrize("case", sorted(fake_cases()))
def test_a_fake_adapter_failure_leaks_nothing_into_logs_state_or_the_error(
        project, logs_dir, monkeypatch, case):
    script, budget, category, requests = fake_cases()[case]
    clock = Clock()
    durations = [121.0] if case == "deadline" else [0.0] * requests
    agent = timed_agent(script(clock), durations, monkeypatch)

    result, error = operate(agent, context(project))

    assert result is None and isinstance(error, AgentError)
    assert error.category is category and (budget is None or error.subtype == budget)
    assert len(agent.adapter.requests) == requests
    assert_clean(logs_dir, error=error)
    [line] = api_lines(logs_dir, "api_failed")
    assert fields(line).get("budget") == budget
    assert fields(line).get("category") == (category.value if category else None)


def test_tool_errors_with_sentinels_are_answered_to_the_model_and_leak_nothing(
        project, logs_dir, monkeypatch):
    script = [calls(("c1", f"{ARG}-tool", {"x": ARG}),
                    ("c2", READ, {"path": f"../{PATH}", "offset": 0, "length": 8}),
                    ("c3", READ, {"path": ".env", "offset": ARG, "length": 8}),
                    ("c4", LIST, {"prefix": f"/{ARG}", "offset": 0, "limit": 5})), final()]
    agent = timed_agent(script, [0.0, 0.0], monkeypatch)

    result, error = operate(agent, context(project))

    assert error is None and result.output == VALID_REPLY
    assert_clean(logs_dir, result=result)
    assert sorted(dataclasses.asdict(result)) == ["output", "tokens", "usage"]
    [line] = api_lines(logs_dir, "api_done")
    assert fields(line)["tool_calls"] == "4" and fields(line)["rounds"] == "1"


def test_a_repaired_final_leaks_nothing(project, logs_dir, monkeypatch):
    agent = timed_agent([LLMResponse("final", INVALID), final(Usage(5, 6))], [0.0, 0.0],
                        monkeypatch)

    result, error = operate(agent, context(project))

    assert error is None and result.tokens == 11
    assert_clean(logs_dir, result=result)
    assert fields(api_lines(logs_dir, "api_done")[0])["repairs"] == "1"


def test_the_whole_bootstrap_path_with_the_real_transport_keeps_the_key_and_body_out(
        project, logs_dir, tmp_path, monkeypatch):
    from test_api_bootstrap import api, qualify

    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)  # a developer machine may set it
    env = {"ANTHROPIC_API_KEY": KEY, "FACTORY_RUNS_DIR": str(tmp_path / "runs")}
    profile = api("claude")
    qualify(env, profile, at=bootstrap_now())
    Net(monkeypatch, response=FakeResponse(401, body=error_body()))
    ports = bootstrap.local_ports(profile, env, bootstrap_now())

    with logs.to_files():
        with pytest.raises(AgentError) as denied:
            ports.run_agent("reviewer", "review", context(project))

    assert denied.value.category is ErrorCategory.AUTH
    assert_clean(logs_dir, error=denied.value)


def bootstrap_now():
    from datetime import UTC, datetime

    return datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


# ---- EC-16: the allowlist of logs.py ----------------------------------------------------------

API_LOGGER = logging.getLogger("orchestrator.api")
FULL = dict(role="reviewer", stage="review", http_attempts=3, retries=1, repairs=0, rounds=1,
            tool_calls=1, operation_latency=8.0, request_latency_total=6.5,
            request_latency_max=3.0, backoff_total=1.0, tool_total=0.5,
            ttft_reason="non_streaming")


def emitted(logs_dir, name, **values):
    with logs.to_files():
        logs.event(API_LOGGER, name, **values)
    return api_lines(logs_dir, name)


def test_the_api_events_accept_closed_values_and_numbers(logs_dir):
    done = emitted(logs_dir, "api_done", **FULL)
    failed = emitted(logs_dir, "api_failed", **FULL, category="policy", budget="tool_rounds")

    assert done == ["api_done role=reviewer stage=review http_attempts=3 retries=1 repairs=0 "
                    "rounds=1 tool_calls=1 operation_latency=8.0 request_latency_total=6.5 "
                    "request_latency_max=3.0 backoff_total=1.0 tool_total=0.5 "
                    "ttft_reason=non_streaming"]
    assert failed[0].endswith("ttft_reason=non_streaming category=policy budget=tool_rounds")


@pytest.mark.parametrize("category", [c.value for c in ErrorCategory])
@pytest.mark.parametrize("budget", ["deadline", "tool_rounds", "tool_calls", "tool_results"])
def test_every_error_category_and_budget_name_is_accepted(logs_dir, category, budget):
    [line] = emitted(logs_dir, "api_failed", role="reviewer", stage="review", category=category,
                     budget=budget)

    assert line == f"api_failed role=reviewer stage=review category={category} budget={budget}"


def test_the_api_events_reject_free_text_unknown_fields_and_non_numbers(logs_dir):
    secret = "SENTINEL-FREE-TEXT-9a"
    [line] = emitted(
        logs_dir, "api_failed", role="reviewer", stage="review", category=secret, budget=secret,
        ttft_reason=secret, http_attempts=secret, retries=[secret], repairs=None, rounds={"a": 1},
        tool_calls=(1,), operation_latency=secret, request_latency_total=object(),
        prompt=secret, path=secret, arguments=secret, refusal=secret, body=secret, api_key=secret,
        message=secret, provider=secret, subtype=secret, validation=secret)

    assert line == "api_failed role=reviewer stage=review"
    assert secret not in (logs_dir / "debug.log").read_text()


def test_an_unknown_value_of_a_closed_field_is_dropped_even_when_it_looks_harmless(logs_dir):
    [line] = emitted(logs_dir, "api_failed", role="admin", stage="review", category="other",
                     budget="cpu", ttft_reason="streaming")

    assert line == "api_failed stage=review"


# ---- EC-18: latency from a fake clock ---------------------------------------------------------

def test_request_operation_backoff_and_tool_times_are_logged_separately(
        project, logs_dir, monkeypatch):
    transient = AgentError("x", None, 503, ErrorCategory.UNAVAILABLE)
    agent = timed_agent([transient, calls(("c1", LIST, LIST_ARGS)), final()], [2.0, 3.0, 1.5],
                        monkeypatch, tool_cost=0.5)

    result, error = operate(agent, context(project))

    assert error is None and result.output == VALID_REPLY
    [line] = api_lines(logs_dir, "api_done")
    logged = fields(line)
    assert {k: float(v) for k, v in logged.items() if k not in ("role", "stage", "ttft_reason")
            } == {"http_attempts": 3.0, "retries": 1.0, "repairs": 0.0, "rounds": 1.0,
                  "tool_calls": 1.0, "operation_latency": 8.0, "request_latency_total": 6.5,
                  "request_latency_max": 3.0, "backoff_total": 1.0, "tool_total": 0.5}
    assert logged["ttft_reason"] == "non_streaming" and "ttft" not in logged
    assert (logged["role"], logged["stage"]) == ("reviewer", "review")


def test_two_backoffs_and_three_requests_are_summed_on_a_transient_exhaustion(
        project, logs_dir, monkeypatch):
    errors = [AgentError("x", None, 503, ErrorCategory.UNAVAILABLE) for _ in range(3)]
    agent = timed_agent(errors, [1.0, 1.0, 1.0], monkeypatch)

    result, error = operate(agent, context(project))

    assert result is None and error.category is ErrorCategory.UNAVAILABLE
    assert error.diagnostics["request_latencies"] == [1.0, 1.0, 1.0]
    assert error.diagnostics["backoff_durations"] == [1.0, 2.0]
    assert error.diagnostics["operation_latency"] == 6.0
    logged = fields(api_lines(logs_dir, "api_failed")[0])
    assert (float(logged["backoff_total"]), float(logged["request_latency_total"]),
            float(logged["operation_latency"])) == (3.0, 3.0, 6.0)
    assert (logged["retries"], logged["http_attempts"], logged["category"]) == (
        "2", "3", "unavailable")


def test_a_failed_operation_still_carries_its_diagnostics_with_ttft_unknown(
        project, monkeypatch):
    agent = timed_agent([LLMResponse("refusal")], [2.0], monkeypatch)

    _, error = operate(agent, context(project))

    assert error.diagnostics == {
        "http_attempts": 1, "retries": 0, "repairs": 0, "rounds": 0, "tool_calls": 0,
        "request_latencies": [2.0], "operation_latency": 2.0, "backoff_durations": [],
        "tool_durations": [], "ttft": None, "ttft_reason": "non_streaming"}


def test_a_budget_failure_carries_the_rounds_and_tool_durations_it_spent(
        project, logs_dir, monkeypatch):
    script = [calls((f"c{i}", LIST, LIST_ARGS)) for i in range(7)]
    agent = timed_agent(script, [1.0] * 7, monkeypatch, tool_cost=0.5)

    _, error = operate(agent, context(project))

    assert error.subtype == "tool_rounds"
    assert error.diagnostics["rounds"] == 6 and error.diagnostics["tool_calls"] == 6
    assert error.diagnostics["request_latencies"] == [1.0] * 7
    assert error.diagnostics["tool_durations"] == [0.5] * 6
    assert error.diagnostics["operation_latency"] == 10.0
    logged = fields(api_lines(logs_dir, "api_failed")[0])
    assert (logged["budget"], float(logged["tool_total"]), "category" in logged) == (
        "tool_rounds", 3.0, False)


def test_the_default_clock_is_monotonic_and_no_performance_is_claimed():
    agent = ApiReviewerAgent(FakeLLMAdapter([]))

    assert agent.clock is time.monotonic and agent.sleep is time.sleep


def test_a_wall_clock_that_jumps_back_does_not_change_the_latency(
        project, logs_dir, monkeypatch):
    jumps = itertools.cycle([5000.0, 10.0, 9000.0, 1.0])
    monkeypatch.setattr(time, "time", lambda: next(jumps))
    agent = ApiReviewerAgent(FakeLLMAdapter([final()]), **NO_SLEEP)

    result, _ = operate(agent, context(project))

    assert result.output == VALID_REPLY
    assert float(fields(api_lines(logs_dir, "api_done")[0])["operation_latency"]) >= 0.0
