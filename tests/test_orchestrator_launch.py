import json
from types import SimpleNamespace

import pytest

from infrastructure.llm import claude
from infrastructure.llm.claude import ClaudeAgent
from infrastructure.local_ports import AgentError, parse_reply

STAGES = {"po": "spec", "qa": "tests", "developer": "code", "reviewer": "review"}


def reply(result, **extra):
    return json.dumps({"is_error": False, "subtype": "success", "result": result,
                       "usage": {"input_tokens": 3, "output_tokens": 4}, **extra})


@pytest.fixture
def launched(tmp_path, monkeypatch):
    seen = {}

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        seen.update(cmd=cmd, cwd=cwd, check=check)
        return SimpleNamespace(returncode=0, stdout=reply("{}"), stderr="")
    monkeypatch.setattr(claude, "run", fake_run)
    monkeypatch.delenv("FACTORY_MODEL", raising=False)

    def go(role, **kw):
        kw.setdefault("stage", STAGES[role])
        run_dir = tmp_path / role
        run_dir.mkdir()
        cwd = tmp_path / "ws"
        cwd.mkdir(exist_ok=True)
        ClaudeAgent().launch(role, "go", "CONTEXT", run_dir, cwd, str(tmp_path / "project"), **kw)
        return seen["cmd"], run_dir, cwd
    return go


def arg(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def test_context_file_is_utf8_even_with_unprintable_characters(tmp_path, monkeypatch):
    monkeypatch.setattr(claude, "run", lambda *a, **kw: SimpleNamespace(stdout=""))
    ClaudeAgent().launch("po", "go", "заметка \udcff", tmp_path, tmp_path, str(tmp_path),
                         stage="spec")
    assert (tmp_path / "context.md").read_bytes() == "заметка ?".encode()


def test_model_from_env(launched, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "haiku")
    cmd, _, _ = launched("qa")
    assert arg(cmd, "--model") == "haiku"


def test_parse_plain_json_result():
    output, tokens = parse_reply(reply('{"questions": ["a"]}'))
    assert output == {"questions": ["a"]} and tokens == 7


def test_parse_fenced_json_result():
    output, _ = parse_reply(reply('Done.\n```json\n{"spec_path": "s.md"}\n```\n'))
    assert output == {"spec_path": "s.md"}


def test_is_error_raises_with_details():
    raw = json.dumps({"is_error": True, "subtype": "error_during_execution",
                      "api_error_status": 429, "result": "usage limit reached"})
    with pytest.raises(AgentError) as info:
        parse_reply(raw)
    assert info.value.subtype == "error_during_execution"
    assert info.value.api_error_status == 429
    assert str(info.value) == (
        "claude failed: limit - usage limit reached, choose another provider or wait for the "
        "reset (subtype=error_during_execution, api_error_status=429)")


def test_non_success_subtype_raises():
    raw = json.dumps({"is_error": False, "subtype": "error_max_turns", "result": "x"})
    with pytest.raises(AgentError) as info:
        parse_reply(raw)
    assert info.value.subtype == "error_max_turns"


@pytest.mark.parametrize("raw", ["not json", reply("I did it"), reply("[1, 2]"), reply("")])
def test_bad_output_raises_clear_error(raw):
    with pytest.raises(AgentError, match="JSON"):
        parse_reply(raw)


@pytest.mark.parametrize("stage", [None, "selftest", "code"])
def test_qa_without_a_known_stage_is_refused_before_claude_runs(tmp_path, monkeypatch, stage):
    calls = []
    monkeypatch.setattr(claude, "run",
                        lambda *a, **kw: calls.append(a) or SimpleNamespace(stdout=""))
    with pytest.raises(AgentError):
        ClaudeAgent().launch("qa", "go", "CONTEXT", tmp_path, tmp_path, str(tmp_path), stage=stage)
    assert calls == []
    assert not (tmp_path / "settings.json").exists()


def test_unknown_role_gets_no_shared_settings_and_claude_does_not_run(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(claude, "run",
                        lambda *a, **kw: calls.append(a) or SimpleNamespace(stdout=""))
    with pytest.raises(AgentError):
        ClaudeAgent().launch("intruder", "go", "CONTEXT", tmp_path, tmp_path, str(tmp_path),
                             stage="spec")
    assert calls == []
    assert not (tmp_path / "settings.json").exists()
