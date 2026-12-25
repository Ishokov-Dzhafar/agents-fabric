"""The bounded operation runner: one model operation with its retries, one repair and tool rounds.

The budgets are the table "Общие бюджеты операции" of docs/structured-outputs-spec.md. The
adapter, the tool dispatcher, the clock, the sleep and the jitter are injected. Error text holds
closed facts only: never a candidate, tool arguments or a path.
"""
import json
from dataclasses import dataclass

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm.adapter import malformed
from infrastructure.llm.review_reply import ReviewReplyError, parse_review_reply

DEADLINE = 120.0
REQUEST_TIMEOUT = 30.0
MAX_TOOL_ROUNDS = 6
MAX_TOOL_CALLS = 12
TRANSIENT_RETRIES = 2
BACKOFF = 1.0
MAX_JITTER = 0.25
MAX_RETRY_AFTER = 10
TOOL_TIMEOUT = 5.0
MAX_TOOL_RESULT_BYTES = 16384
MAX_TOOL_RESULTS_BYTES = 65536


def _envelope(code):
    return json.dumps({"ok": False, "data": None, "error": {"code": code}, "truncated": False})


OUTPUT_LIMIT = _envelope("output_limit")
TOOL_TIMEOUT_RESULT = _envelope("tool_timeout")


@dataclass(frozen=True)
class OperationResult:
    output: object
    usage: Usage
    diagnostics: dict


def _budget(subtype):
    return AgentError(f"the operation exceeded its {subtype} budget", subtype)


def _transient(error):
    return error.category is ErrorCategory.UNAVAILABLE or (
        error.category is ErrorCategory.LIMIT and error.api_error_status == 429)


def _sum(counts):
    known = [c for c in counts if c is not None]
    return sum(known) if known else None


class _Operation:
    def __init__(self, adapter, schema, dispatch, clock, sleep, jitter, parse):
        self.adapter, self.schema, self.dispatch = adapter, schema, dispatch
        self.clock, self.sleep, self.jitter, self.parse = clock, sleep, jitter, parse
        self.start, self.usages, self.cache = clock(), [], {}
        self.rounds = self.tool_calls = self.result_bytes = 0
        self.diagnostics = {"http_attempts": 0, "retries": 0, "repairs": 0, "rounds": 0,
                            "tool_calls": 0, "request_latencies": [], "operation_latency": None,
                            "backoff_durations": [], "tool_durations": [], "ttft": None,
                            "ttft_reason": "non_streaming"}

    def remaining(self):
        left = DEADLINE - (self.clock() - self.start)
        if left <= 0:
            raise _budget("deadline")
        return left

    def request(self, messages, tools):
        """One response, retrying a transient failure with the same request."""
        diagnostics = self.diagnostics
        while True:
            timeout = min(REQUEST_TIMEOUT, self.remaining())
            diagnostics["http_attempts"] += 1
            began = self.clock()
            try:
                response = self.adapter.complete(messages, self.schema, tools, timeout)
            except AgentError as error:
                diagnostics["request_latencies"].append(self.clock() - began)
                if not _transient(error) or diagnostics["retries"] >= TRANSIENT_RETRIES:
                    raise
                wait = self.backoff(error)
                if wait >= self.remaining():
                    raise _budget("deadline") from None
                diagnostics["retries"] += 1
                diagnostics["backoff_durations"].append(wait)
                self.sleep(wait)
            else:
                diagnostics["request_latencies"].append(self.clock() - began)
                self.usages.append(response.usage)
                return response

    def backoff(self, error):
        seconds = error.retry_after
        if type(seconds) is int and seconds > 0:
            return float(min(seconds, MAX_RETRY_AFTER))
        jitter = min(max(self.jitter(), 0.0), MAX_JITTER)
        return BACKOFF * 2 ** self.diagnostics["retries"] + jitter

    def fit(self, content):
        """The tool result as sent: over a limit it becomes the output_limit envelope."""
        size = len(content.encode())
        if size > MAX_TOOL_RESULT_BYTES or self.result_bytes + size > MAX_TOOL_RESULTS_BYTES:
            content, size = OUTPUT_LIMIT, len(OUTPUT_LIMIT)
            if self.result_bytes + size > MAX_TOOL_RESULTS_BYTES:
                raise _budget("tool_results")
        self.result_bytes += size
        return content

    def run_tool(self, call):
        key = (call.name, call.arguments)
        began = self.clock()
        try:
            content = json.dumps(self.dispatch(call.name, call.arguments), ensure_ascii=False)
        except TimeoutError:
            content = TOOL_TIMEOUT_RESULT
        spent = self.clock() - began
        self.diagnostics["tool_durations"].append(spent)
        return TOOL_TIMEOUT_RESULT if spent > TOOL_TIMEOUT else content, key

    def tool_round(self, messages, response):
        batch = response.tool_calls
        if self.rounds >= MAX_TOOL_ROUNDS:
            raise _budget("tool_rounds")
        if self.tool_calls + len(batch) > MAX_TOOL_CALLS:
            raise _budget("tool_calls")
        seen = {i: (c[0], c[1]) for i, c in self.cache.items()}
        for call in batch:
            if seen.setdefault(call.id, (call.name, call.arguments)) != (call.name, call.arguments):
                raise malformed("a tool call id is reused with other arguments")
        self.remaining()
        self.rounds += 1
        messages.append({"role": "assistant", "content": None, "tool_calls": [
            {"id": c.id, "name": c.name, "arguments": c.arguments} for c in batch]})
        for call in batch:
            self.remaining()
            self.tool_calls += 1
            if call.id not in self.cache:
                content, _ = self.run_tool(call)
                self.cache[call.id] = (call.name, call.arguments, content)
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": self.fit(self.cache[call.id][2])})

    def run(self, messages, tools):
        messages, repairing = list(messages), False
        while True:
            response = self.request(messages, [] if repairing else tools)
            kind = response.completion_kind
            if kind == "refusal":
                raise AgentError("the model refused the request", category=ErrorCategory.POLICY)
            if kind == "incomplete":
                raise malformed("the model answer is incomplete")
            if kind == "tool_calls":
                if repairing:
                    raise malformed("tool calls in the correction")
                self.tool_round(messages, response)
                continue
            try:
                output = self.parse(response.text)
            except ReviewReplyError as error:
                if repairing:
                    raise malformed("the review reply is invalid after the correction") from None
                repairing = True
                self.diagnostics["repairs"] += 1
                messages += [{"role": "assistant", "content": response.text}, {
                    "role": "user", "content": f"{error}. Reply with one JSON object that "
                    f"matches this schema: {json.dumps(self.schema)}"}]
                continue
            return output


def _finish(operation):
    diagnostics = operation.diagnostics
    diagnostics["rounds"], diagnostics["tool_calls"] = operation.rounds, operation.tool_calls
    diagnostics["operation_latency"] = operation.clock() - operation.start


def run_operation(adapter, messages, response_schema, tools, *, dispatch, clock, sleep, jitter,
                  parse=parse_review_reply):
    """The validated reply of one operation, with the summed usage and diagnostics."""
    operation = _Operation(adapter, response_schema, dispatch, clock, sleep, jitter, parse)
    diagnostics = operation.diagnostics
    try:
        output = operation.run(messages, tools)
    except AgentError as error:
        _finish(operation)
        error.diagnostics = diagnostics
        raise
    _finish(operation)
    usage = Usage(_sum(u.input_tokens for u in operation.usages),
                  _sum(u.output_tokens for u in operation.usages))
    return OperationResult(output, usage, diagnostics)
