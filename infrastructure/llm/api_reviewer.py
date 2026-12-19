"""The Reviewer's review and explain stages over an HTTP model API: the AgentPort of the bounded
operation."""
import logging
import secrets
import tempfile
import time

from application.agent import AgentError, AgentResult
from infrastructure import logs
from infrastructure.llm import api_roles, session
from infrastructure.llm.operation import run_operation
from infrastructure.llm.review_reply import (
    EXPLAIN_REPLY_SCHEMA,
    REVIEW_REPLY_SCHEMA,
    parse_explain_reply,
    parse_review_reply,
)

log = logging.getLogger("orchestrator.api")


def _counters(diagnostics):
    """The numbers of one operation for the log: sums of the per-request lists, never text."""
    return {
        "http_attempts": diagnostics.get("http_attempts"), "retries": diagnostics.get("retries"),
        "repairs": diagnostics.get("repairs"), "rounds": diagnostics.get("rounds"),
        "tool_calls": diagnostics.get("tool_calls"),
        "operation_latency": diagnostics.get("operation_latency"),
        "request_latency_total": sum(diagnostics.get("request_latencies", [])),
        "request_latency_max": max(diagnostics.get("request_latencies", [0.0])),
        "backoff_total": sum(diagnostics.get("backoff_durations", [])),
        "tool_total": sum(diagnostics.get("tool_durations", [])),
        "ttft_reason": diagnostics.get("ttft_reason")}


class ApiReviewerAgent:
    def __init__(self, adapter, *, clock=time.monotonic, sleep=time.sleep, jitter=None):
        self.adapter, self.clock, self.sleep = adapter, clock, sleep
        self.jitter = jitter or (lambda: secrets.SystemRandom().uniform(0, 0.25))

    def run_agent(self, role, stage, context):
        if stage == "explain":
            allowlist, schema, parse = (api_roles.explain_allowlist(context),
                                        EXPLAIN_REPLY_SCHEMA, parse_explain_reply)
        else:
            allowlist, schema, parse = (api_roles.review_allowlist(context),
                                        REVIEW_REPLY_SCHEMA, parse_review_reply)
        tools = api_roles.toolset(role, stage, context.get("project"), allowlist)
        with tempfile.TemporaryDirectory() as run_dir:
            prepared = session.prepare(role, stage, context, context["project"], run_dir)
        messages = [{"role": "system", "content": prepared.context_text},
                    {"role": "user", "content": prepared.prompt}]
        try:
            result = run_operation(self.adapter, messages, schema, tools.tool_schemas,
                                   dispatch=tools.dispatch, parse=parse, clock=self.clock,
                                   sleep=self.sleep, jitter=self.jitter)
        except AgentError as error:
            category = error.category
            logs.event(log, "api_failed", role=role, stage=stage,
                       **_counters(getattr(error, "diagnostics", {})),
                       category=category.value if category else None, budget=error.subtype)
            raise
        logs.event(log, "api_done", role=role, stage=stage, **_counters(result.diagnostics))
        usage = result.usage
        return AgentResult(result.output.to_output(),
                           (usage.input_tokens or 0) + (usage.output_tokens or 0), usage)
