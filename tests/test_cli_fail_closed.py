"""A CLI run without a factory model list for its pair is refused (human decision: fail closed).

Design these tests pin:

- `check_cli_model` (so `check_run` and `check_cli_admission`) refuses a CLI profile (client ==
  provider, provider claude or codex) when the policy has no list for its pair: a missing
  `config/llm-models.toml`, or a file without that pair's table. A POLICY error that names the
  file `config/llm-models.toml`, the table `[claude.claude]` or `[codex.codex]` of the profile's
  own provider and the key `allowed`, and never the requested model.
- Loading does not raise for a missing file; an invalid present file still raises.
- API profiles and other providers are not affected. A pair with a list behaves as before.
"""
import dataclasses

import pytest
from test_cli_admission import V, runs_empty
from test_cli_model_policy import (
    REQUESTED,
    declared,
    factory,
    listed_project,
    policy_of,
    project,
    refusal,
)
from test_orchestrator_cli import (
    FakePorts,
    chosen,  # noqa: F401  (a fixture)
    refused_start,
)

from application.agent import RoleSettings, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import config

CLAUDE = RunProfile("claude", "claude", "e2-v1")
CODEX = RunProfile("codex", "codex", "e2-v1")
PAIRS = [CLAUDE, CODEX]
ENVS = [{}, {"FACTORY_MODEL": REQUESTED}]


def table(profile):
    return f"[{profile.provider}.{profile.provider}]"


def other_table(profile):
    return table(CODEX if profile is CLAUDE else CLAUDE)


def admit(policy, profile, env, tmp_path):
    return bootstrap.check_cli_admission(policy, profile, env, store=tmp_path / "q", version=V)


def assert_names_the_way_out(message, profile):
    assert "config/llm-models.toml" in message
    assert table(profile) in message and "allowed" in message
    assert other_table(profile) not in message and REQUESTED not in message


# ---- a missing file ----------------------------------------------------------------------------

def test_a_missing_file_does_not_raise_when_loading(tmp_path):
    assert config.load_factory_models() == ()
    assert config.load_policy(tmp_path).cli_models == ()


@pytest.mark.parametrize("profile", PAIRS)
@pytest.mark.parametrize("env", ENVS)
def test_a_missing_file_refuses_check_run_and_check_cli_model(tmp_path, profile, env):
    # no pyproject.toml, no factory file; codex allowed so that only the list is at issue
    policy = dataclasses.replace(config.load_policy(tmp_path), providers=("claude", "codex"))

    for check in (lambda: config.check_cli_model(policy, profile, env),
                  lambda: config.check_run(policy, profile, env=env)):
        assert_names_the_way_out(refusal(check), profile)


@pytest.mark.parametrize("profile", PAIRS)
@pytest.mark.parametrize("env", ENVS)
def test_a_missing_file_refuses_the_admission_without_a_version_probe(
        tmp_path, monkeypatch, profile, env):
    def boom(client, **kwargs):
        raise AssertionError("the version must not be probed")

    monkeypatch.setattr(bootstrap, "cli_version", boom)

    assert_names_the_way_out(
        refusal(lambda: admit(config.load_policy(tmp_path), profile, env, tmp_path)), profile)


def test_an_empty_file_refuses_like_a_missing_one(tmp_path):
    policy = policy_of(tmp_path, "")

    for profile in PAIRS:
        assert_names_the_way_out(
            refusal(lambda: config.check_run(policy, profile, env={})), profile)


def test_an_invalid_present_file_still_raises_when_loading(tmp_path):
    factory(tmp_path, '[nobody.cli]\nallowed = ["a"]\n')

    refusal(lambda: config.load_policy(tmp_path))


# ---- a file with one pair ----------------------------------------------------------------------

def test_the_claude_pair_alone_refuses_codex_with_the_codex_message_and_keeps_claude(tmp_path):
    policy = policy_of(tmp_path, declared(["haiku"]))

    assert config.check_run(policy, CLAUDE, env={"FACTORY_MODEL": "haiku"}) is None
    for env in ENVS:
        assert_names_the_way_out(refusal(lambda: config.check_run(policy, CODEX, env=env)), CODEX)
        assert_names_the_way_out(refusal(lambda: admit(policy, CODEX, env, tmp_path)), CODEX)


def test_the_codex_pair_alone_refuses_claude_with_the_claude_message_and_keeps_codex(tmp_path):
    policy = policy_of(tmp_path, declared(["gpt"], "codex", "codex"))

    assert config.check_run(policy, CODEX, env={"FACTORY_MODEL": "gpt"}) is None
    for env in ENVS:
        assert_names_the_way_out(
            refusal(lambda: config.check_run(policy, CLAUDE, env=env)), CLAUDE)


def test_a_pair_with_a_list_still_refuses_a_missing_or_unlisted_model_as_before(tmp_path):
    policy = policy_of(tmp_path, declared(["haiku"]))

    for env in ENVS:
        message = refusal(lambda: config.check_run(policy, CLAUDE, env=env))

        assert "FACTORY_MODEL" in message and "haiku" in message and REQUESTED not in message


# ---- what is not affected ----------------------------------------------------------------------

def test_an_api_profile_passes_without_a_file(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["claude"]\n'
                                         '[tool.factory.llm.models.claude.api]\n'
                                         'reviewer = "claude-reviewer-fake"\n')
    profile = RunProfile("claude", "api", "e2-v1",
                         roles={"reviewer": RoleSettings("claude-reviewer-fake")})
    policy = config.load_policy(root)

    for env in ENVS:
        assert config.check_cli_model(policy, profile, env) is None
        assert config.check_run(policy, profile, env=env) is None


@pytest.mark.parametrize("profile", [
    RunProfile("gemini", "antigravity", "e2-v1"), RunProfile("deepseek", "dsh", "e2-v1")])
def test_other_providers_pass_without_a_file(tmp_path, profile):
    policy = config.Policy(providers=("gemini", "deepseek"))

    for env in ENVS:
        assert config.check_cli_model(policy, profile, env) is None
        assert config.check_run(policy, profile, env=env) is None


def test_ollama_is_not_refused_for_the_missing_file(tmp_path):
    profile = RunProfile("ollama", "ollama", "e2-v1", "http://localhost:11434",
                         {"po": RoleSettings("llama3")})

    assert config.check_cli_model(config.Policy(providers=("ollama",)), profile, {}) is None


# ---- the CLI -----------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [(), ("--provider", "codex")])
def test_start_without_a_factory_file_exits_2_before_any_run_file(
        argv, chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, "")
    (tmp_path / "factory-models.toml").unlink()
    monkeypatch.setenv("FACTORY_MODEL", REQUESTED)
    monkeypatch.setenv("FACTORY_QUALIFICATION_DIR", str(tmp_path / "qual"))
    ports = FakePorts()

    err = refused_start(capsys, *argv, str(root), "short", "make it", ports=ports)

    provider = CODEX if argv else CLAUDE
    assert_names_the_way_out(err, provider)
    assert chosen == [] and ports.calls == [] and runs_empty(tmp_path)


def test_start_codex_with_only_the_claude_pair_exits_2_with_the_codex_message(
        chosen, tmp_path, monkeypatch, capsys):  # noqa: F811
    root = listed_project(tmp_path, declared())
    monkeypatch.setenv("FACTORY_MODEL", REQUESTED)

    err = refused_start(capsys, "--provider", "codex", str(root), "short", "make it")

    assert_names_the_way_out(err, CODEX)
    assert chosen == [] and runs_empty(tmp_path)


# ---- the agent call and the evals --------------------------------------------------------------

def test_run_agent_without_a_factory_list_is_refused_before_the_agent_runs(tmp_path):
    from fake_agent import FakeAgent

    from infrastructure.local_ports import LocalPorts
    agent = FakeAgent({})
    root = project(tmp_path, "")

    err = refusal(lambda: LocalPorts(agent, CLAUDE).run_agent("po", "spec", {"project": str(root)}))

    assert_names_the_way_out(err, CLAUDE)
    assert agent.calls == []


def test_evals_without_factory_model_are_refused_against_a_present_list(
        tmp_path, monkeypatch, capsys):
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location("role_evals_fc", root / "scripts/role_evals.py")
    evals = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evals)
    factory(tmp_path, declared())
    monkeypatch.delenv("FACTORY_MODEL", raising=False)

    code = evals.main(["--provider", "claude", "--client", "claude"], FakePorts())

    assert code == 2
    assert "FACTORY_MODEL" in capsys.readouterr().err


def test_evals_with_a_rubric_case_and_no_judge_model_are_refused_before_any_role_call(
        tmp_path, monkeypatch, capsys):
    """The judge has no default model: a full CLI run is refused (spec §5)."""
    from test_role_evals import evals

    factory(tmp_path, declared(["haiku"]))
    monkeypatch.setenv("FACTORY_MODEL", "haiku")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_JUDGE_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_JUDGE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)  # refused before the judge check
    ports = FakePorts()

    code = evals.main(["--provider", "claude", "--client", "claude"], ports)

    assert code == 2
    assert "FACTORY_JUDGE_MODEL" in capsys.readouterr().err
    assert ports.calls == []
