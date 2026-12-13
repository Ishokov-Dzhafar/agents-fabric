"""UT-13: precise assertions that pin the exact values the LLM adapters of Codex and Claude emit.

Every test names a fact a mutant of infrastructure/llm/{codex,claude,config}.py would change:
closed error messages, argv items, file names and encodings, log events and their fields.
"""
import hashlib
import json
import logging
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure.llm import claude, codex, config, session
from infrastructure.llm.errors import failure
from infrastructure.llm.wire import MAX_WIRE
from infrastructure.paths import REPO_ROOT

SLUG = "fake-model"
MODEL = {"slug": SLUG, "shell_type": "local", "apply_patch_tool_type": "freeform"}
START = {"type": "turn.started"}
TEXT = '{"summary": "done"}'
MESSAGE = {"type": "item.completed", "item": {"type": "agent_message", "text": TEXT}}
DONE = {"type": "turn.completed", "usage": {"input_tokens": 12, "output_tokens": 3}}
BAD_STREAM = "codex stream is not one completed JSON turn"


def stream(*events):
    return "\n".join(json.dumps(event) for event in events)


GOOD = stream(START, MESSAGE, DONE)


def fails(stdout, code=0):
    with pytest.raises(AgentError) as info:
        codex.parse_reply(stdout, code)
    return info.value


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    directory = tmp_path / "catalogs"
    directory.mkdir()
    raw = json.dumps(MODEL).encode()
    (directory / f"{SLUG}.json").write_bytes(raw)
    monkeypatch.setattr(codex, "CATALOG_DIR", directory)
    monkeypatch.setattr(codex, "CATALOGS", {SLUG: hashlib.sha256(raw).hexdigest()})
    monkeypatch.setenv("FACTORY_MODEL", SLUG)
    return directory


@pytest.fixture
def spy(monkeypatch):
    state = SimpleNamespace(calls=[], reply=SimpleNamespace(returncode=0, stdout=GOOD, stderr=""))

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        state.calls.append(cmd)
        return state.reply
    monkeypatch.setattr(codex, "run", fake_run)
    return state


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text("old\n")
    (root / "AGENTS.md").write_text("PROJECT RULES")
    return root


def events_of(caplog):
    return [(r.factory_event, r.levelno, r.factory_fields) for r in caplog.records
            if getattr(r, "factory_event", "").startswith("agent_")]


# ---- codex: closed refusals ----

def refusal(call):
    with pytest.raises(AgentError) as info:
        call()
    assert info.value.category == ErrorCategory.POLICY
    return str(info.value)


def launch(tmp_path, text="", prompt="P"):
    run_dir = tmp_path / "run"
    run_dir.mkdir(exist_ok=True)
    return codex.CodexAgent().launch("po", prompt, text, run_dir, tmp_path, str(tmp_path),
                                     stage="spec")


def test_an_unpinned_model_is_refused_with_the_closed_message(catalog, spy, tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "other")
    assert refusal(lambda: launch(tmp_path)) == (
        "the model is not one the factory has pinned for Codex")
    monkeypatch.delenv("FACTORY_MODEL")
    assert refusal(lambda: launch(tmp_path)) == (
        "the model is not one the factory has pinned for Codex")


def test_an_oversized_prompt_is_refused_with_the_closed_message(catalog, spy, tmp_path):
    big = "x" * codex.MAX_PROMPT_BYTES
    assert refusal(lambda: launch(tmp_path, big, "y")) == (
        "the prompt is too large for one argument")
    assert spy.calls == []


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_a_missing_or_changed_catalog_is_refused_and_writes_nothing(catalog, tmp_path, damage):
    path = catalog / f"{SLUG}.json"
    if damage == "missing":
        path.unlink()
    else:
        path.write_bytes(b"{}")
    run_dir = tmp_path / "out"
    run_dir.mkdir()
    assert refusal(lambda: codex.write_catalog(SLUG, run_dir)) == (
        "the model catalog is missing or changed")
    assert list(run_dir.iterdir()) == []


def test_the_catalog_file_is_models_json_written_as_utf8(catalog, tmp_path, monkeypatch):
    written = []
    original = Path.write_text

    def record(self, data, *args, **kwargs):
        written.append((self.name, kwargs.get("encoding")))
        return original(self, data, *args, **kwargs)
    monkeypatch.setattr(Path, "write_text", record)
    path = codex.write_catalog(SLUG, tmp_path)
    assert path == tmp_path / "models.json" and written == [("models.json", "utf-8")]
    model = {**MODEL, "shell_type": "disabled", "apply_patch_tool_type": None}
    assert path.read_text() == json.dumps({"models": [model]})


# ---- codex: failures keep closed facts ----

NO_FACTS = "codex failed (subtype=unknown, api_error_status=None)"


@pytest.mark.parametrize("stdout,code", [
    (GOOD, 1),
    (stream(START, {"type": "error"}), 0),
    (stream(START, {"type": "turn.failed", "error": {"message": "x"}}), 0),
    (stream(START, {"type": "error", "code": "other_code"}), 0)])
def test_a_failure_names_only_the_client(stdout, code):
    error = fails(stdout, code)
    assert str(error) == NO_FACTS and error.category is None
    assert error.subtype is None and error.api_error_status is None


@pytest.mark.parametrize("event,code", [
    ({"type": "error", "code": "rate_limit_exceeded"}, "rate_limit_exceeded"),
    ({"type": "turn.failed", "error": {"type": "rate_limit_reached"}}, "rate_limit_reached"),
    ({"type": "turn.failed", "error": {"code": "rate_limit_reached"}}, "rate_limit_reached")])
def test_a_rate_limit_is_the_limit_category_with_its_subtype(event, code):
    error = fails(stream(START, event))
    expected = failure("codex", code, None, category=ErrorCategory.LIMIT)
    assert str(error) == str(expected) and error.subtype == code
    assert error.category == ErrorCategory.LIMIT and error.api_error_status is None
    assert str(error).startswith("codex failed") and f"(subtype={code}," in str(error)


@pytest.mark.parametrize("event,expected", [
    ({"code": "rate_limit_reached"}, "rate_limit_reached"),
    ({"type": "rate_limit_exceeded"}, "rate_limit_exceeded"),
    ({"error": {"code": "rate_limit_exceeded"}}, "rate_limit_exceeded"),
    ({"error": {"type": "rate_limit_reached"}}, "rate_limit_reached"),
    ({"code": "x", "error": {"code": "rate_limit_reached"}}, "rate_limit_reached"),
    ({"error": "rate_limit_reached"}, None), ({"code": "other"}, None), ({}, None),
    ({"error": {"code": "other"}}, None)])
def test_limit_code_reads_the_own_or_nested_code_or_type(event, expected):
    assert codex.limit_code(event) == expected


# ---- codex: every rejected stream is one FORMAT error with the closed message ----

def agent_message(**item):
    return stream(START, {"type": "item.completed", "item": {"type": "agent_message", **item}},
                  DONE)


REJECTED = {
    "empty": "",
    "no completed turn": stream(START, MESSAGE),
    "event not an object": "[1]\n" + GOOD,
    "event after finished": stream(START, MESSAGE, DONE, {"type": "thread.started"}),
    "thread after turn": stream(START, {"type": "thread.started"}, MESSAGE, DONE),
    "multiple turns": stream(START, START, MESSAGE, DONE),
    "item before turn": stream(MESSAGE, START, DONE),
    "item not an object": stream(START, {"type": "item.started", "item": 5}, MESSAGE, DONE),
    "item missing": stream(START, {"type": "item.updated"}, MESSAGE, DONE),
    "unknown event": stream(START, {"type": "mystery"}, MESSAGE, DONE),
    "no event type": stream(START, {"x": 1}, MESSAGE, DONE),
    "usage not an object": stream(START, MESSAGE, {"type": "turn.completed", "usage": 5}),
    "text not a string": agent_message(text=5),
    "text missing": agent_message(),
    "final not an object": agent_message(text="[1]"),
    "final not json": agent_message(text="no"),
    "final with NaN": agent_message(text='{"a": NaN}'),
    "final duplicate field": agent_message(text='{"a": 1, "a": 2}'),
    "event with NaN": GOOD.replace("12", "NaN"),
    "event with Infinity": GOOD.replace("12", "Infinity"),
    "event duplicate field": GOOD.replace('"output_tokens": 3', '"output_tokens": 3, '
                                          '"output_tokens": 4'),
    "completed without message": stream(START, DONE),
    "not json": "not json",
}


@pytest.mark.parametrize("name", sorted(REJECTED))
def test_a_bad_stream_is_the_format_error_with_the_closed_message(name):
    error = fails(REJECTED[name])
    assert error.category == ErrorCategory.FORMAT and str(error) == BAD_STREAM
    assert error.__cause__ is None and error.__suppress_context__ is True


@pytest.mark.parametrize("stdout", [None, b"x", 5, ["a"]])
def test_a_stream_that_is_not_text_is_refused(stdout):
    error = fails(stdout)
    assert error.category == ErrorCategory.FORMAT
    assert str(error) == "codex stream is not bounded text"


def test_the_stream_bound_is_inclusive():
    exact = GOOD + " " * (MAX_WIRE - len(GOOD))
    assert len(exact) == MAX_WIRE and codex.parse_reply(exact, 0).output == {"summary": "done"}
    error = fails(exact + " ")
    assert str(error) == "codex stream is not bounded text"


def test_item_events_of_other_kinds_neither_set_nor_break_the_final_message():
    other = {"type": "item.completed", "item": {"type": "command_execution"}}
    started = {"type": "item.started", "item": {"type": "agent_message"}}
    updated = {"type": "item.updated", "item": {"type": "agent_message", "text": 5}}
    thread = {"type": "thread.started", "thread_id": "t"}
    reply = codex.parse_reply(stream(thread, START, started, updated, other, MESSAGE, DONE), 0)
    assert reply.output == {"summary": "done"}


def test_only_the_last_agent_message_counts_and_a_later_other_item_keeps_it():
    first = {"type": "item.completed", "item": {"type": "agent_message", "text": '{"a": 1}'}}
    other = {"type": "item.completed", "item": {"type": "reasoning"}}
    assert codex.parse_reply(stream(START, first, MESSAGE, other, DONE), 0).output == {
        "summary": "done"}


@pytest.mark.parametrize("usage,expected", [
    ({"input_tokens": 10, "cached_input_tokens": 4, "output_tokens": 5,
      "reasoning_output_tokens": 2}, (10, 5, 15)),
    ({"input_tokens": 10}, (10, None, 10)),
    ({"output_tokens": 5}, (None, 5, 5)),
    ({}, (None, None, 0)), (None, (None, None, 0)),
    ({"input_tokens": -1, "output_tokens": True}, (None, None, 0)),
    ({"input_tokens": "7", "output_tokens": 2.0}, (None, None, 0)),
    ({"input_tokens": 0, "output_tokens": 0}, (0, 0, 0))])
def test_usage_counts_the_totals_only_and_missing_counters_stay_unknown(usage, expected):
    done = {"type": "turn.completed"}
    if usage is not None:
        done["usage"] = usage
    reply = codex.parse_reply(stream(START, MESSAGE, done), 0)
    assert (reply.usage.input_tokens, reply.usage.output_tokens, reply.tokens) == expected


# ---- codex: run_agent ----

def run_codex(project, role="developer", stage="code"):
    return codex.CodexAgent().run_agent(role, stage, {"project": str(project)})


def test_run_agent_prepares_with_its_exact_arguments(catalog, spy, project, monkeypatch):
    seen = []
    original = session.prepare

    def record(*args):
        seen.append(args)
        return original(*args)
    monkeypatch.setattr(codex.session, "prepare", record)
    run_codex(project, "reviewer", "review")
    (role, stage, context, root, run_dir), = seen
    assert (role, stage, context, root) == ("reviewer", "review", {"project": str(project)},
                                            project)
    assert isinstance(run_dir, Path) and run_dir.name != ""


def test_run_agent_logs_start_and_done_with_their_closed_fields(catalog, spy, project, caplog):
    caplog.set_level(logging.DEBUG, logger="orchestrator.ports")
    run_codex(project, "reviewer", "review")
    assert events_of(caplog) == [
        ("agent_start", logging.INFO, {"role": "reviewer", "stage": "review"}),
        ("agent_done", logging.INFO, {"role": "reviewer", "stage": "review", "tokens": 15,
                                      "violations": 0, "input_tokens": 12, "output_tokens": 3})]


def test_an_isolated_run_reports_the_count_of_violations(catalog, spy, project, caplog,
                                                         monkeypatch):
    caplog.set_level(logging.DEBUG, logger="orchestrator.ports")
    original = codex.CodexAgent.launch

    def edit(self, role, prompt, context_text, run_dir, cwd, *args, **kwargs):
        (cwd / "tests").mkdir(exist_ok=True)
        (cwd / "tests" / "test_injected.py").write_text("x\n")
        (cwd / "tests" / "test_injected2.py").write_text("x\n")
        return original(self, role, prompt, context_text, run_dir, cwd, *args, **kwargs)
    monkeypatch.setattr(codex.CodexAgent, "launch", edit)
    reply = run_codex(project)
    assert sorted(reply.output["violations"]) == ["tests/test_injected.py",
                                                  "tests/test_injected2.py"]
    assert events_of(caplog)[-1][2]["violations"] == 2


def test_an_invalid_reply_is_logged_at_debug_and_reraised(catalog, spy, project, caplog):
    caplog.set_level(logging.DEBUG, logger="orchestrator.ports")
    spy.reply = SimpleNamespace(returncode=0, stdout="nope", stderr="")
    with pytest.raises(AgentError) as info:
        run_codex(project, "reviewer", "review")
    assert str(info.value) == BAD_STREAM
    assert events_of(caplog) == [
        ("agent_start", logging.INFO, {"role": "reviewer", "stage": "review"}),
        ("agent_reply_invalid", logging.DEBUG, {"role": "reviewer", "stage": "review"})]


# ---- claude ----

def test_the_run_id_is_the_valid_process_one_or_eight_fresh_hex_digits(monkeypatch):
    monkeypatch.delenv("FACTORY_RUN_ID", raising=False)
    fresh = claude.run_id()
    assert len(fresh) == 8 and int(fresh, 16) >= 0
    monkeypatch.setenv("FACTORY_RUN_ID", "abc.1-2_")
    assert claude.run_id() == "abc.1-2_"
    monkeypatch.setenv("FACTORY_RUN_ID", "")
    assert len(claude.run_id()) == 8


@pytest.fixture
def claude_run(monkeypatch):
    state = SimpleNamespace(calls=[], stdout=json.dumps({
        "subtype": "success", "result": TEXT,
        "usage": {"input_tokens": 5, "output_tokens": 2, "cache_read_input_tokens": 3}}))

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        state.calls.append(SimpleNamespace(cmd=cmd, cwd=cwd, check=check, timeout=timeout,
                                           env=env))
        return SimpleNamespace(stdout=state.stdout, returncode=0)
    monkeypatch.setattr(claude, "run", fake_run)
    return state


def test_claude_launch_writes_its_three_named_files_with_the_exact_options(
        claude_run, tmp_path, monkeypatch):
    kwargs, copies = {}, []
    original, copy = Path.write_text, shutil.copy

    def record(self, data, *args, **options):
        kwargs[self.name] = options
        return original(self, data, *args, **options)

    def record_copy(src, dst):
        copies.append((Path(src), Path(dst)))
        return copy(src, dst)
    monkeypatch.setattr(Path, "write_text", record)
    monkeypatch.setattr(claude.shutil, "copy", record_copy)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    claude.ClaudeAgent().launch("po", "P", "a\ud800b", run_dir, tmp_path, str(tmp_path),
                                stage="spec")
    assert sorted(path.name for path in run_dir.iterdir()) == [
        "context.md", "mcp.json", "role-settings.json"]
    assert (run_dir / "context.md").read_bytes() == b"a?b"
    assert kwargs["context.md"] == {"encoding": "utf-8", "errors": "replace"}
    assert copies == [(REPO_ROOT / "config" / "role-settings.json",
                       run_dir / "role-settings.json")]
    assert list(json.loads((run_dir / "mcp.json").read_text())["mcpServers"]) == ["box"]


@pytest.mark.parametrize("role,stage", [("po", "spec"), ("reviewer", "review"), ("qa", "tests")])
def test_the_tools_of_a_non_developer_never_include_make_tests(role, stage):
    assert "make_tests" not in claude.allowed_tools(role, stage, Path("."))
    assert "mcp__box__make_tests" in claude.allowed_tools("developer", "code", Path("."))


def run_claude(project):
    return claude.ClaudeAgent().run_agent("reviewer", "review", {"project": str(project)})


def test_claude_run_agent_logs_its_closed_fields(claude_run, project, caplog):
    caplog.set_level(logging.DEBUG, logger="orchestrator.ports")
    reply = run_claude(project)
    assert (reply.tokens, reply.usage.input_tokens, reply.usage.output_tokens) == (7, 8, 2)
    assert events_of(caplog) == [
        ("agent_start", logging.INFO, {"role": "reviewer", "stage": "review"}),
        ("agent_done", logging.INFO, {"role": "reviewer", "stage": "review", "tokens": 7,
                                      "violations": 0, "input_tokens": 8, "output_tokens": 2})]


def test_claude_logs_an_invalid_reply_at_debug(claude_run, project, caplog):
    caplog.set_level(logging.DEBUG, logger="orchestrator.ports")
    claude_run.stdout = "nope"
    with pytest.raises(AgentError):
        run_claude(project)
    assert events_of(caplog)[-1] == ("agent_reply_invalid", logging.DEBUG,
                                     {"role": "reviewer", "stage": "review"})


# ---- config ----

def policy_of(tmp_path, body):
    (tmp_path / "pyproject.toml").write_text(body)
    return config.load_policy(tmp_path)


def message_of(tmp_path, body):
    with pytest.raises(AgentError) as info:
        policy_of(tmp_path, body)
    assert info.value.category == ErrorCategory.POLICY
    return str(info.value)


LLM = '[tool.factory.llm]\nproviders = ["claude"]\n'


@pytest.mark.parametrize("body,message", [
    (LLM + 'models = "x"\n', "the project's policy models must be a table"),
    (LLM + "[tool.factory.llm.models.mistral.api]\nreviewer = 'm'\n",
     "the project's policy declares models for an unknown provider"),
    (LLM + "[tool.factory.llm.models.gemini.api]\nqa = 'm'\n",
     "the project's policy declares models only for the api reviewer"),
    (LLM + "[tool.factory.llm.models.gemini.api]\nreviewer = ''\n",
     "the project's policy needs each model as a non-empty string"),
    (LLM + "[tool.factory.llm.models.gemini.api]\nreviewer = 'A b'\n",
     "the project's policy needs a Gemini model name that is safe in a URL path"),
    (LLM + "[tool.factory.llm.models.claude.claude]\nallowed = []\n",
     "the project's policy declares the claude models only as a list allowed"),
    (LLM + "[tool.factory.llm.models.codex.codex]\nother = 1\n",
     "the project's policy declares the codex models only as a list allowed"),
    ('[tool.factory]\nllm = "x"\n', "the project's policy [tool.factory.llm] must be a table"),
    ("[tool.factory.llm]\n", "the project's policy needs providers as a list of strings"),
    ('[tool.factory.llm]\nproviders = [""]\n',
     "the project's policy needs providers as a list of strings"),
    (LLM + "endpoints = 5\n", "the project's policy needs endpoints as a list of strings"),
    ("not [ toml", "cannot read the project's pyproject.toml for its provider policy")])
def test_a_bad_policy_is_refused_with_its_closed_message(tmp_path, body, message):
    assert message_of(tmp_path, body) == message


def test_a_policy_without_endpoints_has_none_and_one_with_models_keeps_them(tmp_path):
    policy = policy_of(tmp_path, LLM + "[tool.factory.llm.models.claude.claude]\n"
                       "allowed = ['a', 'b']\n[tool.factory.llm.models.gemini.api]\n"
                       "reviewer = 'g-1'\n")
    assert policy.providers == ("claude",) and policy.endpoints == () and policy.declared
    assert policy.cli_models == (("claude", "claude", ("a", "b")),)
    assert policy.models == (("gemini", "g-1"),)


@pytest.mark.parametrize("body", ["[project]\nname = 'x'\n", "[tool.ruff]\nx = 1\n",
                                  "[tool.factory]\nx = 1\n"])
def test_a_project_without_a_policy_table_gets_the_default(tmp_path, body):
    assert policy_of(tmp_path, body) == config.Policy()


def test_a_project_without_pyproject_gets_the_default_and_the_file_is_pyproject_toml(
        tmp_path, monkeypatch):
    assert config.load_policy(tmp_path) == config.Policy()
    read = []
    original = Path.read_text
    (tmp_path / "pyproject.toml").write_text("[project]\n")

    def record(self, *args, **kwargs):
        read.append(self.name)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", record)
    config.load_policy(tmp_path)
    assert read == ["pyproject.toml"]


@pytest.mark.parametrize("url,expected", [
    ("http://h/a!b", ("http", "h", 80, "/a!b")),
    ("https://h:8443/a/b/", ("https", "h", 8443, "/a/b")),
    ("http://host./x", ("http", "host", 80, "/x")),
    ("http://h/aX/", ("http", "h", 80, "/aX")), ("http://h/a//", ("http", "h", 80, "/a")),
    ("http://h/a%41", None), ("http://h/a\\b", None), ("http://h/a b", None),
    ("ftp://h/", None), ("http://", None), ("http://u@h/", None), ("http://h/?q=1", None),
    ("http://h/a/../b", None)])
def test_parse_endpoint_keeps_only_plain_http_endpoints(url, expected):
    assert config.parse_endpoint(url) == expected


def test_a_url_without_a_parsable_endpoint_is_not_local():
    assert config.is_local("http://") is False and config.is_local("ftp://localhost") is False
    assert config.is_local("http://localhost:1") and config.is_local("http://127.0.0.1/x")
    assert config.is_local("http://example.com") is False


def test_ollama_refusals_carry_their_closed_messages():
    bare = RunProfile("ollama", "ollama", "e2-v1")
    with pytest.raises(AgentError) as info:
        config.check_ollama(bare)
    assert str(info.value) == "ollama needs an explicit local endpoint"
    cloud = RunProfile("ollama", "ollama", "e2-v1", "http://localhost:11434",
                       {"po": RoleSettings("x:cloud")})
    with pytest.raises(AgentError) as info:
        config.check_ollama(cloud)
    assert str(info.value) == "ollama model is routed to the cloud, only local models are allowed"


def check(policy, profile, env=None):
    with pytest.raises(AgentError) as info:
        config.check_run(policy, profile, {} if env is None else env)
    assert info.value.category == ErrorCategory.POLICY
    return str(info.value)


def test_an_api_profile_must_carry_exactly_the_reviewer():
    profile = RunProfile("claude", "api", "e2-v1", None, {"po": RoleSettings("m")})
    assert check(config.Policy(), profile) == "the api profile must carry exactly the reviewer role"


def test_a_provider_without_override_settings_passes_a_declared_policy():
    policy = config.Policy(providers=("other",), declared=True)
    assert config.check_run(policy, RunProfile("other", "cli", "e2-v1"), {}) is None


def test_the_model_refusal_lists_at_most_five_allowed_models_joined_by_commas():
    allowed = ("a", "b", "c", "d", "e", "f")
    policy = config.Policy(providers=("codex",), cli_models=(("codex", "codex", allowed),))
    assert check(policy, RunProfile("codex", "codex", "e2-v1")) == (
        "set FACTORY_MODEL to a model the project's policy allows: a, b, c, d, e")


def test_a_capability_refusal_and_a_missing_api_model_have_closed_messages():
    profile = RunProfile("claude", "api", "e2-v1", None, {"reviewer": RoleSettings("m")})
    with pytest.raises(AgentError) as info:
        config.check_capability(profile, "reviewer", set())
    assert str(info.value) == "the provider or model has no structured output support"
    with pytest.raises(AgentError) as info:
        config.resolve_profile(config.Policy(), "claude", "api")
    assert str(info.value) == "the api client has no model declared by the project's policy"
