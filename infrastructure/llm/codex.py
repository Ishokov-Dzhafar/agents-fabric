"""Codex CLI role execution under the accepted profile, and decoding of its JSONL replies.

The role gets only the shared `box` MCP tools; the shell and every other tool are closed.
Protocol reference: openai/codex tag rust-v0.175.0, codex-rs/exec/src/exec_events.rs.
"""
import hashlib
import json
import logging
import os
import re
import tempfile
from pathlib import Path

from application.agent import AgentResult, ErrorCategory, Usage
from infrastructure import logs
from infrastructure.llm import session
from infrastructure.llm.adapter import malformed
from infrastructure.llm.claude import AGENT_TIMEOUT, allowed_tools, mcp_config
from infrastructure.llm.config import APPLIED_EFFORT, denied, launch_model
from infrastructure.llm.errors import failure
from infrastructure.llm.wire import MAX_WIRE, token_count
from infrastructure.paths import REPO_ROOT
from infrastructure.process import run

log = logging.getLogger("orchestrator.ports")
# The prompt is one argv item (after `--`). Context caps a diff near 100 KB; this leaves room.
# Linux caps ONE argv item at MAX_ARG_STRLEN = 131072 bytes, so the prompt stays below it;
# larger contexts are refused with the POLICY error before launch.
MAX_PROMPT_BYTES = 120_000
TOOLS_NOTE = ("Files change only through the box tools; "
              "the read-only sandbox note does not apply to them.")
LIMIT_CODES = ("rate_limit_exceeded", "rate_limit_reached")
# The client reports its own stream retry as an `error` event and may still complete the turn.
RECONNECT = re.compile(r"Reconnecting\.\.\. \d+/\d+( \(.*\))?", re.DOTALL)
CATALOG_DIR = REPO_ROOT / "config" / "codex"
CATALOGS = {"gpt-6.1-sol": "da0ea2d43f98e8ad0469dbabdd1aaa4e818728a11f0e484b972d8b675d4b08a2"}
KEPT_ENV = ("PATH", "HOME", "CODEX_HOME", "TMPDIR")
CLOSED = [("web_search", "disabled"), ("features.shell_tool", False),
          ("features.view_image", False), ("agents.enabled", False),
          ("features.multi_agent_v2", False), ("features.apps", False),
          ("features.plugins", False), ("tools.update_plan.enabled", False),
          ("features.goals", False), ("tools.experimental_request_user_input.enabled", False),
          ("approval_policy", "never"), ("model_reasoning_effort", APPLIED_EFFORT["codex"]),
          ("features.sleep_tool", False)]


def read_catalog(slug):
    """The bytes of the pinned catalog file of a model; it must match its digest."""
    try:
        raw = (CATALOG_DIR / f"{slug}.json").read_bytes()
    except OSError:
        raw = b""
    if hashlib.sha256(raw).hexdigest() != CATALOGS.get(slug):
        raise denied("the model catalog is missing or changed")
    return raw


def write_catalog(slug, run_dir):
    """models.json of the pinned model with its shell closed."""
    model = {**json.loads(read_catalog(slug)), "shell_type": "disabled",
             "apply_patch_tool_type": None}
    path = Path(run_dir) / "models.json"
    path.write_text(json.dumps({"models": [model]}), encoding="utf-8")
    return path


class CodexAgent:
    """Run factory roles through the Codex CLI."""

    def __init__(self, roles=None):
        self.roles = roles  # the saved settings by role; empty: FACTORY_MODEL

    def launch(self, role, prompt, context_text, run_dir, cwd, project, output_format="json",
               stage=None):
        """One `codex exec` in a clean session; returns the process result. Files go in run_dir."""
        slug = launch_model("codex", self.roles, role)
        if slug not in CATALOGS:
            raise denied("the model is not one the factory has pinned for Codex")
        effort = self.roles[role].effort if self.roles else None  # checked by launch_model
        tools = allowed_tools(role, stage, cwd)  # an unknown role or stage fails before any file
        text = f"{TOOLS_NOTE}\n\n{context_text}{prompt}"
        if len(text.encode("utf-8", errors="replace")) > MAX_PROMPT_BYTES:
            raise denied("the prompt is too large for one argument")
        catalog = write_catalog(slug, run_dir)
        box = mcp_config(role, stage, cwd, project,
                         Path(run_dir) / "runs.json")["mcpServers"]["box"]
        closed = dict(CLOSED)
        if effort:
            closed["model_reasoning_effort"] = effort  # in place: one override, same position
        items = [("model_catalog_json", str(catalog)), *closed.items(),
                 ("mcp_servers.box.command", box["command"]), ("mcp_servers.box.args", box["args"])]
        items += [(f"mcp_servers.box.env.{key}", value) for key, value in box["env"].items()]
        items += [(f"mcp_servers.box.tools.{name.removeprefix('mcp__box__')}.approval_mode",
                   "approve") for name in tools.split(",")]
        cmd = ["codex", "--ask-for-approval", "never", "exec", "--ignore-user-config",
               "--ignore-rules", "--ephemeral", "--json", "--sandbox", "read-only",
               "--skip-git-repo-check", "--model", slug]
        for key, value in items:
            cmd += ["-c", f"{key}={json.dumps(value)}"]
        env = {key: os.environ[key] for key in KEPT_ENV if key in os.environ}
        return run([*cmd, "--", text], cwd=cwd, check=False, timeout=AGENT_TIMEOUT,
                   env={**env, "DO_NOT_TRACK": "1", "OTEL_SDK_DISABLED": "1"})

    def run_agent(self, role, stage, context):
        """Run one role in a clean `codex exec` session; the Developer's copy-back as in Claude."""
        project = Path(context["project"])
        logs.event(log, "agent_start", role=role, stage=stage)
        with tempfile.TemporaryDirectory() as run_dir:
            run_dir = Path(run_dir)
            prepared = session.prepare(role, stage, context, project, run_dir)
            result = self.launch(role, prepared.prompt, prepared.context_text, run_dir,
                                 prepared.cwd, project, stage=stage)
            try:
                reply = parse_reply(result.stdout, result.returncode)
            except Exception:
                logs.event(log, "agent_reply_invalid", level=logging.DEBUG, role=role, stage=stage)
                raise
            if prepared.isolated:
                reply.output["violations"] = prepared.copy_back()
        logs.event(log, "agent_done", role=role, stage=stage, tokens=reply.tokens,
                   violations=len(reply.output.get("violations", [])),
                   input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens)
        return reply


def reject_constant(value):
    """NaN and Infinity are accepted by Python's decoder but are not JSON numbers."""
    raise ValueError("not a JSON number")


def unique_object(pairs):
    """Keep ambiguous duplicate fields out of events and final JSON objects."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def limit_code(event):
    """Return the rate-limit code in the event's own or nested error `code`/`type`, else None."""
    nested = event.get("error")
    for source in (event, nested if isinstance(nested, dict) else {}):
        for field in ("code", "type"):
            if source.get(field) in LIMIT_CODES:
                return source[field]
    return None


def reconnect_notice(event):
    """True for the client's retry notice without a rate-limit code; only turn.completed
    after it makes the stream good."""
    message = event.get("message")
    return (event.get("type") == "error" and isinstance(message, str)
            and RECONNECT.fullmatch(message) is not None and limit_code(event) is None)


def parse_reply(stdout, returncode):
    """Decode one successful turn into AgentResult, with closed diagnostics on any failure.

    Cached input and reasoning output are subsets of their respective totals, counted once.
    Missing counters remain unknown. A completed assistant message requires turn.completed
    and a zero process exit before its output can be accepted. A reconnect notice is skipped
    only when turn.completed follows it.
    """
    if returncode != 0:
        raise failure("codex", None, None)
    if not isinstance(stdout, str) or len(stdout) > MAX_WIRE:
        raise malformed("codex stream is not bounded text")
    started, finished, final_text, usage = False, False, None, Usage()
    reconnecting = False
    try:
        for line in stdout.splitlines():
            event = json.loads(line, parse_constant=reject_constant,
                               object_pairs_hook=unique_object)
            if not isinstance(event, dict) or finished:
                raise ValueError("invalid event")
            kind = event.get("type")
            if reconnect_notice(event):
                reconnecting = True
                continue
            if kind in ("error", "turn.failed"):
                code = limit_code(event)
                if code:
                    raise failure("codex", code, None, category=ErrorCategory.LIMIT)
                raise failure("codex", None, None)
            if kind == "thread.started":
                if started:
                    raise ValueError("thread after turn")
            elif kind == "turn.started":
                if started:
                    raise ValueError("multiple turns")
                started = True
            elif kind in ("item.started", "item.updated", "item.completed"):
                item = event.get("item")
                if not started or not isinstance(item, dict):
                    raise ValueError("invalid item")
                if kind == "item.completed" and item.get("type") == "agent_message":
                    final_text = item.get("text")
                    if not isinstance(final_text, str):
                        raise ValueError("message text is missing")
            elif kind == "turn.completed":
                if not started or final_text is None:
                    raise ValueError("incomplete turn")
                output = json.loads(final_text, parse_constant=reject_constant,
                                    object_pairs_hook=unique_object)
                if not isinstance(output, dict):
                    raise ValueError("final message is not an object")
                counters = event.get("usage")
                if counters is None:
                    counters = {}
                if not isinstance(counters, dict):
                    raise ValueError("invalid usage")
                usage = Usage(token_count(counters.get("input_tokens")),
                              token_count(counters.get("output_tokens")))
                finished = True
            else:
                raise ValueError("unknown event")
        if not finished:
            if reconnecting:
                raise failure("codex", None, None)
            raise ValueError("missing completed turn")
    except (ValueError, TypeError):
        raise malformed("codex stream is not one completed JSON turn") from None
    return AgentResult(output, (usage.input_tokens or 0) + (usage.output_tokens or 0), usage)
