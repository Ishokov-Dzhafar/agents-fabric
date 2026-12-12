"""Offline preparation of Codex exec commands and JSONL replies.

Runtime admission requires enforceable role tools and a qualified profile (E5 tasks 14 and 23).
Protocol reference: openai/codex tag rust-v0.175.0, codex-rs/exec/src/exec_events.rs.
"""
import json

from application.agent import AgentResult, Usage
from infrastructure.llm.adapter import malformed
from infrastructure.llm.errors import failure
from infrastructure.llm.wire import MAX_WIRE, token_count


def exec_command(settings, schema_path, prompt):
    """Build candidate argv only. The caller must establish role isolation before execution."""
    command = ["codex", "--ask-for-approval", "never", "exec", "--ignore-user-config",
               "--ignore-rules", "--ephemeral", "--json", "--sandbox", "read-only",
               "--disable", "shell_tool", "-c", "agents.enabled=false",
               "-c", "features.multi_agent_v2=false", "--model", settings.model,
               "--output-schema", str(schema_path)]
    if settings.effort is not None:
        command += ["-c", "model_reasoning_effort=" + json.dumps(settings.effort)]
    return [*command, "--", prompt]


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


def parse_reply(stdout, returncode):
    """Decode one successful turn into AgentResult, with closed diagnostics on any failure.

    Cached input and reasoning output are subsets of their respective totals, counted once.
    Missing counters remain unknown. A completed assistant message requires turn.completed
    and a zero process exit before its output can be accepted.
    """
    if returncode != 0:
        raise failure("codex", None, None)
    if not isinstance(stdout, str) or len(stdout) > MAX_WIRE:
        raise malformed("codex stream is not bounded text")
    started, finished, final_text, usage = False, False, None, Usage()
    try:
        for line in stdout.splitlines():
            event = json.loads(line, parse_constant=reject_constant,
                               object_pairs_hook=unique_object)
            if not isinstance(event, dict) or finished:
                raise ValueError("invalid event")
            kind = event.get("type")
            if kind in ("error", "turn.failed"):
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
            raise ValueError("missing completed turn")
    except (ValueError, TypeError):
        raise malformed("codex stream is not one completed JSON turn") from None
    return AgentResult(output, (usage.input_tokens or 0) + (usage.output_tokens or 0), usage)
