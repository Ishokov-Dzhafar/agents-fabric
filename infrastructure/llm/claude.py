"""Claude CLI role execution, launch permissions and response decoding."""
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

from application.agent import AgentError, AgentResult, ErrorCategory, Usage
from infrastructure import logs
from infrastructure.llm import session
from infrastructure.llm.config import launch_model
from infrastructure.llm.context import REPO_ROOT
from infrastructure.llm.errors import failure
from infrastructure.llm.role_tools import ToolContext, toolset
from infrastructure.process import run
from infrastructure.run_dirs import RUN_ID, runs_dir

AGENT_TIMEOUT = 1800
log = logging.getLogger("orchestrator.ports")


def run_id():
    """FACTORY_RUN_ID of the process when it is a valid id, else a fresh one."""
    value = os.environ.get("FACTORY_RUN_ID", "")
    return value if RUN_ID.fullmatch(value) else uuid.uuid4().hex[:8]


def mcp_config(role, stage, root, project, runs_file):
    """The one `box` server of a role: tools, role, stage and root come only from its env."""
    env = {"FACTORY_TOOLS_ROLE": role, "FACTORY_TOOLS_STAGE": stage,
           "FACTORY_TOOLS_ROOT": str(root), "FACTORY_RUN_ID": run_id(),
           "FACTORY_RUNS_DIR": runs_dir(), "PYTHONPATH": str(REPO_ROOT),
           "FACTORY_LOGS_DIR": str(logs.folder())}
    if role == "developer":
        env |= {"FACTORY_WORKSPACE": str(root), "FACTORY_PROJECT": str(project),
                "FACTORY_RUNS_FILE": str(runs_file), "FACTORY_MAX_RUNS": "5"}
    # -P: the project's own domain/ or infrastructure/ folder must not shadow the factory's.
    return {"mcpServers": {"box": {"command": sys.executable,
                                   "args": ["-P", "-m", "orchestrator.role_tools_server"],
                                   "env": env}}}


def allowed_tools(role, stage, root):
    """`--allowedTools` value: the shared tools of this role and stage, nothing native."""
    developer = (role, stage) == ("developer", "code")
    context = ToolContext(root=root, deprecations=[],
                          make_tests=(lambda: "") if developer else None)  # only listed here
    return ",".join(f"mcp__box__{tool['name']}" for tool in toolset(role, stage, context))


def count(value):
    """A reported counter, or None when it is not a whole number."""
    return value if type(value) is int else None


def parse_reply(stdout):
    """(output dict, tokens) from `claude -p --output-format json`; AgentError on any failure."""
    try:
        reply = json.loads(stdout)
        text = reply["result"]
    except (ValueError, KeyError, TypeError) as exc:
        raise AgentError("claude reply is not JSON with a result") from exc
    subtype, status = reply.get("subtype"), reply.get("api_error_status")
    if reply.get("is_error") or subtype != "success":
        raise failure("claude", subtype, status)
    try:
        try:
            output = json.loads(text)
        except ValueError:
            fenced = re.search(r"```(?:json)?\s*", text)
            if not fenced:
                raise
            body = text[fenced.end():]
            output, end = json.JSONDecoder().raw_decode(body)
            if not body[end:].lstrip().startswith("```"):
                raise ValueError("JSON fence is not closed")
        if not isinstance(output, dict):
            raise ValueError("not an object")
    except ValueError as exc:
        raise AgentError("the agent's result is not one JSON object",
                         category=ErrorCategory.FORMAT) from exc
    usage = reply.get("usage", {})
    return output, sum(count(usage.get(key)) or 0 for key in ("input_tokens", "output_tokens"))


def parse_usage(stdout):
    """Usage of a reply parse_reply accepted. Input counts the cache read and written once each."""
    usage = json.loads(stdout).get("usage", {})
    new, output = count(usage.get("input_tokens")), count(usage.get("output_tokens"))
    cached = [count(usage.get(key, 0))
              for key in ("cache_read_input_tokens", "cache_creation_input_tokens")]
    if new is None or None in cached:
        return Usage(None, output)
    return Usage(new + sum(cached), output)


class ClaudeAgent:
    """Run factory roles through the Claude CLI."""

    def __init__(self, roles=None):
        self.roles = roles  # the saved settings by role; empty: FACTORY_MODEL

    def claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool=None,
                       output_format="json", model=None, effort=None):
        # Launch checked manually on 2026-12-01 (design §14); scripts/step0_selftest.py repeats it.
        cmd = ["claude", "-p", prompt,
               "--restricted",
               "--tools", "",
               "--strict-mcp-config", "--mcp-config", str(mcp_file),
               "--disable-slash-commands",
               "--permission-mode", "dontAsk",
               "--settings", str(settings_file),
               "--append-system-prompt-file", str(context_file),
               "--output-format", output_format,
               "--no-session-persistence"]
        if output_format == "stream-json":
            cmd.append("--verbose")
        if allowed_tool:
            cmd += ["--allowedTools", allowed_tool]
        model = model or os.environ.get("FACTORY_MODEL")
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["--effort", effort]
        return cmd

    def launch(self, role, prompt, context_text, run_dir, cwd, project, output_format="json",
               stage=None):
        """One `claude -p` in a clean session; returns its stdout. The per-run files go in run_dir.

        Settings and mcp.json are per-run copies the agent can't change. Every role gets only the
        shared `box` tools; the Developer's make_tests tests `project` against the code in `cwd`.
        """
        run_dir = Path(run_dir)
        model = launch_model("claude", self.roles, role)  # also checks the saved effort
        effort = self.roles[role].effort if self.roles else None
        tools = allowed_tools(role, stage, cwd)  # an unknown role or stage fails before any file
        (run_dir / "context.md").write_text(context_text, encoding="utf-8", errors="replace")
        shutil.copy(REPO_ROOT / "config" / "role-settings.json", run_dir / "role-settings.json")
        (run_dir / "mcp.json").write_text(json.dumps(
            mcp_config(role, stage, cwd, project, run_dir / "runs.json")))
        cmd = self.claude_command(prompt, run_dir / "context.md", run_dir / "role-settings.json",
                                  run_dir / "mcp.json", tools, output_format, model, effort)
        # No telemetry from the role's session (UT-2b).
        env = {**os.environ, "DISABLE_TELEMETRY": "1"}
        if effort:
            env.pop("CLAUDE_CODE_EFFORT_LEVEL", None)  # it would outrank --effort
        return run(cmd, cwd=cwd, check=False, timeout=AGENT_TIMEOUT, env=env).stdout

    def run_agent(self, role, stage, context):
        """Run one role in a clean `claude -p` session and return its JSON reply.

        Context: agents/global.md -> project AGENTS.md -> role prompt -> stage context.
        The Developer runs in a copy without .git and tests; only allowed changes come back,
        the rest is returned in output["violations"]. Launch flags and permission rules were
        checked manually on 2026-12-01 (design §14); the end-to-end run is not done yet.
        """
        project = Path(context["project"])
        logs.event(log, "agent_start", role=role, stage=stage)
        with tempfile.TemporaryDirectory() as run_dir:
            run_dir = Path(run_dir)
            prepared = session.prepare(role, stage, context, project, run_dir)
            stdout = self.launch(role, prepared.prompt, prepared.context_text, run_dir,
                                 prepared.cwd, project, stage=stage)
            try:
                output, tokens = parse_reply(stdout)
            except Exception:  # AgentError, or a TypeError or AttributeError on a null field
                logs.event(log, "agent_reply_invalid", level=logging.DEBUG, role=role, stage=stage)
                raise
            if prepared.isolated:
                output["violations"] = prepared.copy_back()
        usage = parse_usage(stdout)
        logs.event(log, "agent_done", role=role, stage=stage, tokens=tokens,
                   violations=len(output.get("violations", [])),
                   input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)
        return AgentResult(output=output, tokens=tokens, usage=usage)
