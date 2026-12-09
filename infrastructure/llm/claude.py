"""Claude CLI role execution, launch permissions and response decoding."""
import json
import logging
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from application.agent import AgentError, AgentResult, ErrorCategory, Usage
from infrastructure import logs, workspace
from infrastructure.llm.context import REPO_ROOT, load_context
from infrastructure.llm.errors import failure
from infrastructure.process import run

AGENT_TIMEOUT = 1800
WRITE_TOOLS = "Read,Edit,Write,Glob,Grep"
READ_TOOLS = "Read,Glob,Grep"
# Permission settings by role; QA's depend on the stage (acceptance may also write bug tasks).
SETTINGS = {"po": "po-settings.json", "developer": "developer-settings.json",
            "reviewer": "reviewer-settings.json"}
QA_SETTINGS = {"tests": "qa-settings.json", "mutation": "qa-settings.json",
               "acceptance": "qa-acceptance-settings.json"}

log = logging.getLogger("orchestrator.ports")


def mcp_config(role, workspace_dir, project, runs_file):
    if role != "developer":
        return {"mcpServers": {}}
    env = {"FACTORY_WORKSPACE": str(workspace_dir), "FACTORY_PROJECT": str(project),
           "FACTORY_RUNS_FILE": str(runs_file), "FACTORY_MAX_RUNS": "5",
           "PYTHONPATH": str(REPO_ROOT), "FACTORY_LOGS_DIR": str(logs.folder())}
    # -P: the project's own domain/ or infrastructure/ folder must not shadow the factory's.
    return {"mcpServers": {"box": {"command": sys.executable,
                                   "args": ["-P", "-m", "orchestrator.make_tests_server"],
                                   "env": env}}}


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

    def claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool=None,
                       output_format="json", tools=WRITE_TOOLS):
        # Launch checked manually on 2026-12-01 (design §14); scripts/step0_selftest.py repeats it.
        cmd = ["claude", "-p", prompt,
               "--restricted",
               "--tools", tools,
               "--strict-mcp-config", "--mcp-config", str(mcp_file),
               "--permission-mode", "dontAsk",
               "--settings", str(settings_file),
               "--append-system-prompt-file", str(context_file),
               "--output-format", output_format,
               "--no-session-persistence"]
        if output_format == "stream-json":
            cmd.append("--verbose")
        if allowed_tool:
            cmd += ["--allowedTools", allowed_tool]
        if os.environ.get("FACTORY_MODEL"):
            cmd += ["--model", os.environ["FACTORY_MODEL"]]
        return cmd

    def launch(self, role, prompt, context_text, run_dir, cwd, project, output_format="json",
               stage=None):
        """One `claude -p` in a clean session; returns its stdout. The per-run files go in run_dir.

        Settings and mcp.json are per-run copies the agent can't change. Only the Developer gets
        the make_tests server, which tests `project` against the code in `cwd`.
        """
        run_dir = Path(run_dir)
        developer = role == "developer"
        name = QA_SETTINGS[stage] if role == "qa" else SETTINGS[role]
        (run_dir / "context.md").write_text(context_text, encoding="utf-8", errors="replace")
        shutil.copy(REPO_ROOT / "config" / name, run_dir / name)
        (run_dir / "mcp.json").write_text(json.dumps(
            mcp_config(role, cwd, project, run_dir / "runs.json")))
        cmd = self.claude_command(prompt, run_dir / "context.md", run_dir / name,
                                  run_dir / "mcp.json",
                                  "mcp__box__make_tests" if developer else None, output_format,
                                  READ_TOOLS if role == "reviewer" else WRITE_TOOLS)
        return run(cmd, cwd=cwd, check=False, timeout=AGENT_TIMEOUT).stdout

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
            cwd, before = project, None
            if role == "developer":
                cwd = run_dir / "workspace"
                before = workspace.copy_out(project, cwd)
                context = {**context, "project": str(cwd)}
            prompt = (f"Do the {stage} stage. Reply with one JSON object only, as "
                      "reply_format in the stage context says.")
            stdout = self.launch(role, prompt,
                                 load_context(role, stage, context, project),
                                 run_dir, cwd, project, stage=stage)
            try:
                output, tokens = parse_reply(stdout)
            except Exception:  # AgentError, or a TypeError or AttributeError on a null field
                logs.event(log, "agent_reply_invalid", level=logging.DEBUG, role=role, stage=stage)
                raise
            if before is not None:
                output["violations"] = workspace.copy_back(cwd, project, before)
        usage = parse_usage(stdout)
        logs.event(log, "agent_done", role=role, stage=stage, tokens=tokens,
                   violations=len(output.get("violations", [])),
                   input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)
        return AgentResult(output=output, tokens=tokens, usage=usage)
