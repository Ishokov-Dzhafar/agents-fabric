"""UT-11 (slice S3): CodexAgent runs a role offline through the shared `box` MCP server.

Contract the implementation must define in `infrastructure/llm/codex.py`:

- `CodexAgent` with `launch(role, prompt, context_text, run_dir, cwd, project,
  output_format="json", stage=None)` and `run_agent(role, stage, context)`, shaped as ClaudeAgent.
- `run` (from infrastructure.process, patched here as `codex.run`), `AGENT_TIMEOUT`,
  `MAX_PROMPT_BYTES`, `CATALOGS` (slug -> sha256 of `<CATALOG_DIR>/<slug>.json`), `CATALOG_DIR`.
- argv: codex --ask-for-approval never exec --ignore-user-config --ignore-rules --ephemeral
  --json --sandbox read-only --skip-git-repo-check --model <slug> {-c key=json.dumps(value)}...
  -- <context_text + prompt>; no --output-schema, no --disable.
- `launch` returns the `run` result (stdout and returncode), as `parse_reply(stdout, code)` needs.
"""
import hashlib
import json
import subprocess
from types import SimpleNamespace

import pytest

from application.agent import AgentError, ErrorCategory, Usage
from infrastructure.llm import claude, codex, role_tools
from infrastructure.paths import REPO_ROOT

PAIRS = [("po", "spec"), ("qa", "tests"), ("qa", "acceptance"), ("developer", "code"),
         ("reviewer", "review")]
SLUG = "fake-model"
CONTEXT, PROMPT = "CONTEXTTEXT", "ROLEPROMPT"
RUN_ID = "a1b2c3d4"
PREFIX = "mcp__box__"
MODEL = {"slug": SLUG, "display_name": "Fake", "shell_type": "local",
         "apply_patch_tool_type": "freeform", "visibility": "list", "priority": 3}
SECRETS = {"OPENAI_API_KEY": "sk-secret", "ANTHROPIC_API_KEY": "sk-ant", "GEMINI_API_KEY": "g",
           "FACTORY_SECRET_TOKEN": "t", "FACTORY_DB_PASSWORD": "p", "ARBITRARY_VAR": "x",
           "FACTORY_MODEL": SLUG, "HTTPS_PROXY": "http://p", "LD_PRELOAD": "/x"}

START = {"type": "turn.started"}
MESSAGE = {"type": "item.completed", "item": {
    "id": "item_0", "type": "agent_message", "text": '{"summary": "done"}'}}
DONE = {"type": "turn.completed", "usage": {"input_tokens": 12, "output_tokens": 3}}


def stream(*events):
    return "\n".join(json.dumps(event) for event in events)


GOOD = stream(START, MESSAGE, DONE)


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    """A small pinned catalog: CATALOG_DIR and CATALOGS point at it."""
    directory = tmp_path / "catalogs"
    directory.mkdir()
    raw = json.dumps(MODEL).encode()
    (directory / f"{SLUG}.json").write_bytes(raw)
    monkeypatch.setattr(codex, "CATALOG_DIR", directory, raising=False)
    monkeypatch.setattr(codex, "CATALOGS", {SLUG: hashlib.sha256(raw).hexdigest()},
                        raising=False)
    monkeypatch.setenv("FACTORY_MODEL", SLUG)
    monkeypatch.setenv("FACTORY_RUN_ID", RUN_ID)
    monkeypatch.delenv("FACTORY_RUNS_DIR", raising=False)
    return directory


@pytest.fixture
def spy(monkeypatch):
    """Replaces codex.run; `calls` holds every call, `reply` the result to hand back."""
    state = SimpleNamespace(calls=[], reply=SimpleNamespace(returncode=0, stdout=GOOD, stderr=""),
                            action=None)

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        state.calls.append({"cmd": cmd, "cwd": cwd, "check": check, "timeout": timeout,
                            "env": env})
        if state.action:
            state.action(cmd, cwd)
        return state.reply
    monkeypatch.setattr(codex, "run", fake_run, raising=False)
    return state


@pytest.fixture
def launched(tmp_path, catalog, spy):
    (tmp_path / "project").mkdir()

    def go(role, stage, **kw):
        run_dir = tmp_path / f"run-{role}-{stage}"
        run_dir.mkdir(exist_ok=True)
        project = tmp_path / "project"
        cwd = tmp_path / "ws" if role == "developer" else project
        cwd.mkdir(exist_ok=True)
        codex.CodexAgent().launch(role, kw.pop("prompt", PROMPT), kw.pop("context", CONTEXT),
                                  run_dir, cwd, str(project), stage=stage, **kw)
        return SimpleNamespace(cmd=spy.calls[-1]["cmd"], seen=spy.calls[-1], run_dir=run_dir,
                               cwd=cwd, project=project)
    return go


def tools_of(role, stage, root):
    names = claude.allowed_tools(role, stage, root).split(",")
    return [name.removeprefix(PREFIX) for name in names]


def pairs(items):
    out = []
    for key, value in items:
        out += ["-c", key + "=" + json.dumps(value)]
    return out


def expected_argv(launch, role, stage, prompt=None):
    """The accepted argv; the prompt tail defaults to the launched one (see the note tests)."""
    prompt = launch.cmd[-1] if prompt is None else prompt
    box = claude.mcp_config(role, stage, launch.cwd, launch.project,
                            launch.run_dir / "runs.json")["mcpServers"]["box"]
    items = [("model_catalog_json", str(launch.run_dir / "models.json")),
             ("web_search", "disabled"), ("features.shell_tool", False),
             ("features.view_image", False), ("agents.enabled", False),
             ("features.multi_agent_v2", False), ("features.apps", False),
             ("features.plugins", False), ("tools.update_plan.enabled", False),
             ("features.goals", False), ("tools.experimental_request_user_input.enabled", False),
             ("approval_policy", "never"), ("model_reasoning_effort", "medium"),
             ("features.sleep_tool", False), ("mcp_servers.box.command", box["command"]),
             ("mcp_servers.box.args", box["args"])]
    items += [(f"mcp_servers.box.env.{key}", value) for key, value in box["env"].items()]
    items += [(f"mcp_servers.box.tools.{name}.approval_mode", "approve")
              for name in tools_of(role, stage, launch.cwd)]
    return ["codex", "--ask-for-approval", "never", "exec", "--ignore-user-config",
            "--ignore-rules", "--ephemeral", "--json", "--sandbox", "read-only",
            "--skip-git-repo-check", "--model", SLUG, *pairs(items), "--", prompt]


# ---- argv ----

@pytest.mark.parametrize("role,stage", PAIRS)
def test_the_argv_is_exactly_the_accepted_profile(launched, role, stage):
    launch = launched(role, stage)
    assert launch.cmd == expected_argv(launch, role, stage)


@pytest.mark.parametrize("role,stage", PAIRS)
def test_no_output_schema_no_disable_and_the_prompt_is_the_last_argument(launched, role, stage):
    cmd = launched(role, stage).cmd
    assert "--output-schema" not in cmd and "--disable" not in cmd
    assert cmd[-2] == "--" and cmd.count("--") == 1
    assert CONTEXT in cmd[-1] and cmd[-1].endswith(PROMPT)


@pytest.mark.parametrize("role,stage", PAIRS)
def test_the_approved_tools_are_exactly_the_toolset_of_the_stage(launched, role, stage):
    launch = launched(role, stage)
    approved = {arg.split("=", 1)[0].split(".")[3] for arg in launch.cmd
                if arg.startswith("mcp_servers.box.tools.")}
    developer = (role, stage) == ("developer", "code")
    context = role_tools.ToolContext(root=launch.cwd, deprecations=[],
                                     make_tests=(lambda: "{}") if developer else None)
    assert approved == {tool["name"] for tool in role_tools.toolset(role, stage, context)}
    assert ("make_tests" in approved) == developer
    assert all(arg.endswith('.approval_mode="approve"') for arg in launch.cmd
               if arg.startswith("mcp_servers.box.tools."))


@pytest.mark.parametrize("role,stage", PAIRS)
def test_the_box_server_env_is_the_one_claude_gets(launched, role, stage):
    launch = launched(role, stage)
    env = {arg.split("=", 1)[0].removeprefix("mcp_servers.box.env."): json.loads(
        arg.split("=", 1)[1]) for arg in launch.cmd if arg.startswith("mcp_servers.box.env.")}
    assert env == claude.mcp_config(role, stage, launch.cwd, launch.project,
                                    launch.run_dir / "runs.json")["mcpServers"]["box"]["env"]
    assert env["FACTORY_TOOLS_ROOT"] == str(launch.cwd)
    developer = role == "developer"
    assert ("FACTORY_WORKSPACE" in env) == developer
    if developer:
        assert env["FACTORY_PROJECT"] == str(launch.project)
        assert env["FACTORY_RUNS_FILE"] == str(launch.run_dir / "runs.json")
        assert env["FACTORY_MAX_RUNS"] == "5"


def test_the_prompt_is_the_context_then_the_role_prompt(launched):
    cmd = launched("po", "spec", context="alpha é\n", prompt="beta").cmd
    assert "alpha é\n" in cmd[-1] and cmd[-1].endswith("beta")


# ---- model catalog ----

def test_models_json_is_the_pinned_model_with_the_shell_closed(launched):
    launch = launched("qa", "tests")
    written = json.loads((launch.run_dir / "models.json").read_text())
    assert written == {"models": [{**MODEL, "shell_type": "disabled",
                                   "apply_patch_tool_type": None}]}
    assert not set(p.name for p in launch.run_dir.iterdir()) - {"models.json"}


def test_the_real_catalog_is_pinned_in_the_repo():
    path = REPO_ROOT / "config" / "codex" / "gpt-6.1-sol.json"
    assert codex.CATALOG_DIR == REPO_ROOT / "config" / "codex"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert codex.CATALOGS["gpt-6.1-sol"] == digest
    fixture = REPO_ROOT / "tests" / "fixtures" / "codex-gpt-6.1-sol.json"
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == digest


# ---- refusals before anything starts ----

def refused(launched, spy, tmp_path, secret=None):
    with pytest.raises(AgentError) as info:
        launched("po", "spec")
    assert info.value.category == ErrorCategory.POLICY
    assert spy.calls == []
    assert list((tmp_path / "run-po-spec").iterdir()) == []
    assert str(tmp_path) not in str(info.value)
    if secret:
        assert secret not in str(info.value)


@pytest.mark.parametrize("slug", ["evil-model-xyz", "gpt-5", "fake-model ", "../fake-model"])
def test_an_unknown_model_is_refused_without_echoing_it(launched, spy, tmp_path, monkeypatch,
                                                        slug):
    monkeypatch.setenv("FACTORY_MODEL", slug)
    refused(launched, spy, tmp_path, secret=slug.strip())


def test_an_empty_or_missing_model_is_refused(launched, spy, tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "")
    refused(launched, spy, tmp_path)
    monkeypatch.delenv("FACTORY_MODEL")
    refused(launched, spy, tmp_path)


def test_a_missing_catalog_file_is_refused(launched, spy, tmp_path, catalog):
    (catalog / f"{SLUG}.json").unlink()
    refused(launched, spy, tmp_path)


def test_a_changed_catalog_file_is_refused(launched, spy, tmp_path, catalog):
    (catalog / f"{SLUG}.json").write_text(json.dumps({**MODEL, "priority": 4}))
    refused(launched, spy, tmp_path)


@pytest.mark.parametrize("role,stage", [("reviewer", "unknown"), ("nobody", "code"),
                                        ("po", "code"), ("developer", "spec"), ("", ""),
                                        ("reviewer", None)])
def test_an_unknown_role_or_stage_is_refused_before_any_file(tmp_path, catalog, spy, role,
                                                             stage):
    run_dir, cwd = tmp_path / "run", tmp_path / "ws"
    run_dir.mkdir()
    cwd.mkdir()
    with pytest.raises(AgentError):
        codex.CodexAgent().launch(role, PROMPT, CONTEXT, run_dir, cwd, str(tmp_path), stage=stage)
    assert spy.calls == [] and list(run_dir.iterdir()) == []


# ---- prompt bound ----

def test_the_prompt_bound_fits_one_linux_argument():
    # MAX_ARG_STRLEN is 131072 bytes for a single argv item; keep headroom below it
    assert type(codex.MAX_PROMPT_BYTES) is int and 0 < codex.MAX_PROMPT_BYTES <= 120_000


def sized(total):
    """A context of multi-byte characters so that context + PROMPT is `total` UTF-8 bytes."""
    rest = total - len(PROMPT.encode()) - len("SECRETMARK")
    return "SECRETMARK" + "é" * (rest // 2) + "a" * (rest % 2)


def overhead(launched):
    """Bytes the tools note adds in front of the context."""
    return len(launched("po", "spec", context="").cmd[-1].encode()) - len(PROMPT.encode())


def test_a_prompt_of_exactly_the_bound_is_accepted_and_fits_one_argument(launched, spy):
    context = sized(codex.MAX_PROMPT_BYTES - overhead(launched))
    spy.calls.clear()
    assert len((context + PROMPT).encode()) + overhead(launched) == codex.MAX_PROMPT_BYTES
    spy.calls.clear()
    cmd = launched("po", "spec", context=context).cmd
    assert len(spy.calls) == 1 and cmd[-1].endswith(context + PROMPT)
    assert max(len(item.encode()) for item in cmd) <= 131072


def test_a_prompt_one_byte_over_the_bound_is_refused_before_any_file(launched, spy, tmp_path):
    context = sized(codex.MAX_PROMPT_BYTES + 1)
    assert len((context + PROMPT).encode()) == codex.MAX_PROMPT_BYTES + 1
    with pytest.raises(AgentError) as info:
        launched("po", "spec", context=context)
    assert info.value.category == ErrorCategory.POLICY
    assert spy.calls == [] and list((tmp_path / "run-po-spec").iterdir()) == []
    assert "SECRETMARK" not in str(info.value) and PROMPT not in str(info.value)


def test_a_prompt_over_the_bound_in_bytes_is_refused_before_launch(launched, spy, monkeypatch):
    text = "é" * 20  # 40 bytes in UTF-8, 20 characters
    size = len((text + PROMPT).encode()) + overhead(launched)
    monkeypatch.setattr(codex, "MAX_PROMPT_BYTES", size, raising=False)
    assert launched("po", "spec", context=text).cmd[-1].endswith(text + PROMPT)
    spy.calls.clear()
    monkeypatch.setattr(codex, "MAX_PROMPT_BYTES", size - 1, raising=False)
    with pytest.raises(AgentError) as info:
        launched("po", "spec", context=text)
    assert spy.calls == [] and info.value.category == ErrorCategory.POLICY


# ---- process environment, cwd, timeout ----

def test_only_the_whitelisted_environment_reaches_codex(launched, monkeypatch):
    for key, value in SECRETS.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("HOME", "/home/x")
    monkeypatch.setenv("CODEX_HOME", "/home/x/.codex")
    monkeypatch.setenv("TMPDIR", "/tmp/x")
    env = launched("developer", "code").seen["env"]
    assert env == {"PATH": "/usr/bin", "HOME": "/home/x", "CODEX_HOME": "/home/x/.codex",
                   "TMPDIR": "/tmp/x", "DO_NOT_TRACK": "1", "OTEL_SDK_DISABLED": "1"}


def test_absent_whitelisted_variables_are_not_invented(launched, monkeypatch):
    for key in ("CODEX_HOME", "TMPDIR"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("HOME", "/home/x")
    assert launched("po", "spec").seen["env"] == {
        "PATH": "/usr/bin", "HOME": "/home/x", "DO_NOT_TRACK": "1", "OTEL_SDK_DISABLED": "1"}


@pytest.mark.parametrize("role,stage", PAIRS)
def test_cwd_timeout_and_check(launched, role, stage):
    launch = launched(role, stage)
    assert launch.seen["cwd"] == launch.cwd and launch.seen["check"] is False
    assert launch.seen["timeout"] == claude.AGENT_TIMEOUT == codex.AGENT_TIMEOUT


# ---- run_agent ----

@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text("old\n")
    (root / "AGENTS.md").write_text("PROJECT RULES")
    (root / "tests/test_app.py").write_text("hidden tests\n")
    return root


def edit_workspace(cmd, cwd):
    (cwd / "app.py").write_text("new\n")
    (cwd / "tests").mkdir(exist_ok=True)
    (cwd / "tests/test_injected.py").write_text("forbidden\n")


def test_a_developer_run_copies_back_only_the_allowed_changes(catalog, spy, project):
    seen = {}

    def action(cmd, cwd):
        assert not (cwd / "tests").exists()  # hidden tests are not in the workspace
        env = {a.split("=", 1)[0]: json.loads(a.split("=", 1)[1]) for a in cmd
               if a.startswith("mcp_servers.box.env.")}
        seen.update(root=env["mcp_servers.box.env.FACTORY_TOOLS_ROOT"],
                    workspace=env["mcp_servers.box.env.FACTORY_WORKSPACE"],
                    project=env["mcp_servers.box.env.FACTORY_PROJECT"], cwd=str(cwd))
        edit_workspace(cmd, cwd)
    spy.action = action
    result = codex.CodexAgent().run_agent("developer", "code", {"project": str(project)})
    assert seen["root"] == seen["workspace"] == seen["cwd"] != str(project)
    assert seen["project"] == str(project)
    assert result.output == {"summary": "done", "violations": ["tests/test_injected.py"]}
    assert (result.tokens, result.usage) == (15, Usage(12, 3))
    assert (project / "app.py").read_text() == "new\n"
    assert not (project / "tests/test_injected.py").exists()
    assert (project / "tests/test_app.py").read_text() == "hidden tests\n"


def test_a_non_developer_run_returns_the_reply_in_the_project(catalog, spy, project):
    spy.reply = SimpleNamespace(returncode=0, stdout=GOOD, stderr="")
    result = codex.CodexAgent().run_agent("reviewer", "review", {"project": str(project)})
    assert result.output == {"summary": "done"} and result.usage == Usage(12, 3)
    assert spy.calls[0]["cwd"] == project


@pytest.mark.parametrize("reply", [
    SimpleNamespace(returncode=1, stdout=GOOD, stderr=""),
    SimpleNamespace(returncode=0, stdout=stream(START, MESSAGE), stderr=""),
    SimpleNamespace(returncode=0, stdout="", stderr=""),
    SimpleNamespace(returncode=0, stdout=stream(START, {"type": "turn.failed"}), stderr="")])
def test_a_failed_run_raises_and_copies_nothing_back(catalog, spy, project, reply):
    spy.reply, spy.action = reply, edit_workspace
    with pytest.raises(AgentError):
        codex.CodexAgent().run_agent("developer", "code", {"project": str(project)})
    assert (project / "app.py").read_text() == "old\n"
    assert not (project / "tests/test_injected.py").exists()


def test_a_timeout_propagates_and_copies_nothing_back(catalog, spy, project):
    def action(cmd, cwd):
        edit_workspace(cmd, cwd)
        raise subprocess.TimeoutExpired(cmd, codex.AGENT_TIMEOUT)
    spy.action = action
    with pytest.raises(subprocess.TimeoutExpired):
        codex.CodexAgent().run_agent("developer", "code", {"project": str(project)})
    assert (project / "app.py").read_text() == "old\n"


def test_a_refused_model_never_starts_codex_in_run_agent(catalog, spy, project, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "evil-model-xyz")
    with pytest.raises(AgentError):
        codex.CodexAgent().run_agent("developer", "code", {"project": str(project)})
    assert spy.calls == [] and (project / "app.py").read_text() == "old\n"


# ---- failure classification by the structured error code only ----

LIMIT_CODES = ["rate_limit_exceeded", "rate_limit_reached"]


def failed(event, returncode=0):
    with pytest.raises(AgentError) as info:
        codex.parse_reply(stream(START, MESSAGE, event), returncode)
    return info.value


def shapes(code, kind):
    return [{"type": kind, "code": code},
            {"type": kind, "error": {"code": code}},
            {"type": kind, "error": {"type": code}}]


@pytest.mark.parametrize("code", LIMIT_CODES)
@pytest.mark.parametrize("kind", ["error", "turn.failed"])
@pytest.mark.parametrize("where", [0, 1, 2])
def test_a_structured_rate_limit_code_is_a_limit_failure(code, kind, where):
    event = {**shapes(code, kind)[where], "message": "HOSTILE client text sk-secret"}
    if "error" in event:
        event["error"] = {**event["error"], "message": "HOSTILE client text sk-secret"}
    error = failed(event)
    assert error.category == ErrorCategory.LIMIT and error.subtype == code
    assert "HOSTILE" not in str(error) and "sk-secret" not in str(error)


@pytest.mark.parametrize("bad", [
    "RATE_LIMIT_EXCEEDED", "rate_limit_exceeded ", " rate_limit_reached", "rate_limit",
    "rate_limit_exceeded2", "", 429, True, ["rate_limit_exceeded"],
    {"x": "rate_limit_exceeded"}, None])
@pytest.mark.parametrize("kind", ["error", "turn.failed"])
def test_a_near_miss_code_is_not_a_limit(bad, kind):
    for event in shapes(bad, kind):
        error = failed(event)
        assert error.category is None and error.subtype is None


@pytest.mark.parametrize("kind", ["error", "turn.failed"])
@pytest.mark.parametrize("code", LIMIT_CODES)
def test_a_code_nested_too_deep_is_not_searched(kind, code):
    for event in ({"type": kind, "error": {"error": {"code": code}}},
                  {"type": kind, "error": {"error": {"type": code}}},
                  {"type": kind, "error": [{"code": code}]},
                  {"type": kind, "error": code}):
        assert failed(event).category is None


@pytest.mark.parametrize("event", [
    {"type": "error", "message": "You've hit your usage limit"},
    {"type": "turn.failed", "error": {"message": "You've hit your usage limit"}},
    {"type": "turn.failed", "error": {"code": "other", "message": "rate_limit_exceeded"}},
    {"type": "error", "code": "other", "message": "usage limit 429 rate_limit_reached"},
])
def test_the_message_text_never_decides_the_category(event):
    error = failed(event)
    assert error.category is None and "limit" not in str(error).lower()


def test_a_nonzero_exit_with_no_stream_stays_uncategorised():
    with pytest.raises(AgentError) as info:
        codex.parse_reply("", 1)
    assert info.value.category is None
    with pytest.raises(AgentError) as info:
        codex.parse_reply(stream({"type": "error", "code": "rate_limit_exceeded"}), 1)
    assert info.value.category is None


@pytest.mark.parametrize("event", [
    {"type": "error", "code": "rate_limit_exceeded"},
    {"type": "turn.failed", "error": {"type": "rate_limit_reached"}}])
def test_a_limit_failure_propagates_from_run_agent_and_copies_nothing_back(catalog, spy, project,
                                                                          event):
    spy.reply = SimpleNamespace(returncode=0, stdout=stream(START, event), stderr="")
    spy.action = edit_workspace
    with pytest.raises(AgentError) as info:
        codex.CodexAgent().run_agent("developer", "code", {"project": str(project)})
    assert info.value.category == ErrorCategory.LIMIT
    assert (project / "app.py").read_text() == "old\n"
    assert not (project / "tests/test_injected.py").exists()


# ---- reconnect notices of the client ----

def notice(message="Reconnecting... 1/5 (Selected model is at capacity. Please try a different "
                   "model.)", **extra):
    return {"type": "error", "message": message, **extra}


GENERIC = "codex failed (subtype=unknown, api_error_status=None)"
NOT_NOTICES = [
    "stream disconnected", "Reconnecting...", "Reconnecting... 1", "Reconnecting... a/b",
    "Reconnecting... 1/5 and gave up", "Error: Reconnecting... 1/5", 5, True, None,
    ["Reconnecting... 1/5"], {"text": "Reconnecting... 1/5"}]


@pytest.mark.parametrize("events", [
    (START, notice(), MESSAGE, DONE),
    (START, MESSAGE, notice(), DONE),
    (START, notice("Reconnecting... 1/5"), notice("Reconnecting... 2/5 (busy)"), MESSAGE,
     notice("Reconnecting... 12/20"), DONE)])
def test_a_reconnect_notice_before_a_completed_turn_is_ignored(events):
    assert codex.parse_reply(stream(*events), 0) == codex.parse_reply(GOOD, 0)


@pytest.mark.parametrize("events", [
    (START, notice()),
    (START, MESSAGE, notice()),
    (START, notice(), MESSAGE),
    (START, notice(), {"type": "turn.failed"}),
    (START, notice(), notice("stream disconnected"), MESSAGE, DONE),
    (START, notice(), MESSAGE, {"type": "turn.failed"})])
def test_a_reconnect_notice_does_not_save_a_failed_turn(events):
    with pytest.raises(AgentError) as info:
        codex.parse_reply(stream(*events), 0)
    assert str(info.value) == GENERIC and info.value.category is None


@pytest.mark.parametrize("message", NOT_NOTICES)
def test_any_other_error_event_still_fails_a_completed_turn(message):
    for event in (notice(message), {"type": "error"}):
        with pytest.raises(AgentError) as info:
            codex.parse_reply(stream(START, event, MESSAGE, DONE), 0)
        assert str(info.value) == GENERIC


@pytest.mark.parametrize("extra", [{"code": "rate_limit_exceeded"},
                                   {"error": {"type": "rate_limit_reached"}}])
def test_a_reconnect_notice_with_a_limit_code_is_a_limit(extra):
    for events in ((START, notice(**extra), MESSAGE, DONE),
                   (START, notice(), notice(**extra), MESSAGE, DONE)):
        with pytest.raises(AgentError) as info:
            codex.parse_reply(stream(*events), 0)
        assert info.value.category == ErrorCategory.LIMIT


def test_a_reconnect_notice_after_the_completed_turn_is_rejected():
    with pytest.raises(AgentError):
        codex.parse_reply(stream(START, MESSAGE, DONE, notice()), 0)
