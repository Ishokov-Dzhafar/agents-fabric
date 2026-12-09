"""The Reviewer's review stage over an HTTP model API: the AgentPort of the bounded operation."""
import secrets
import tempfile
import time

from application.agent import AgentResult
from infrastructure.llm import api_roles, session
from infrastructure.llm.operation import run_operation
from infrastructure.llm.review_reply import REVIEW_REPLY_SCHEMA


class ApiReviewerAgent:
    def __init__(self, adapter, *, clock=time.monotonic, sleep=time.sleep, jitter=None):
        self.adapter, self.clock, self.sleep = adapter, clock, sleep
        self.jitter = jitter or (lambda: secrets.SystemRandom().uniform(0, 0.25))

    def run_agent(self, role, stage, context):
        tools = api_roles.toolset(role, stage, context.get("project"),
                                  api_roles.review_allowlist(context))
        with tempfile.TemporaryDirectory() as run_dir:
            prepared = session.prepare(role, stage, context, context["project"], run_dir)
        messages = [{"role": "system", "content": prepared.context_text},
                    {"role": "user", "content": prepared.prompt}]
        result = run_operation(self.adapter, messages, REVIEW_REPLY_SCHEMA, tools.tool_schemas,
                               dispatch=tools.dispatch, clock=self.clock, sleep=self.sleep,
                               jitter=self.jitter)
        usage = result.usage
        return AgentResult(result.output.to_output(),
                           (usage.input_tokens or 0) + (usage.output_tokens or 0), usage)
