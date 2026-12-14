"""The CLI model allow-list belongs to the factory, not to the target project (human decision).

Design these tests pin:

- `config.FACTORY_MODELS` is a Path, by default `REPO_ROOT/config/llm-models.toml`. The tests
  point it at a tmp_path file (the autouse fixture `factory_models`), because it is read at call
  time.
- `config.load_factory_models(path=None)` returns ((provider, client, allowed), ...) from the
  tables `[claude.claude]` and `[codex.codex]`, each with the one key `allowed` (a non-empty
  list of non-empty strings). A missing file gives (); anything else wrong is a POLICY error.
- `config.load_policy(project)` always fills `Policy.cli_models` from it, with or without a
  pyproject.toml or a `[tool.factory.llm]` section (then `declared` stays False).
- `bootstrap.available_models(policy, env, now, store, versions, catalog)` says, for each
  (provider, client) with a factory list, what is allowed and what is qualified at the client
  version, plus the codex catalog for information only.
"""
from datetime import UTC, datetime

import pytest
from test_cli_model_policy import declared, factory, project, refusal

from application.agent import AgentError, ErrorCategory, RunProfile
from infrastructure import bootstrap
from infrastructure.llm import config, qualification
from infrastructure.paths import REPO_ROOT

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
CLAUDE = RunProfile("claude", "claude", "e2-v1")
CODEX = RunProfile("codex", "codex", "e2-v1")
BOTH = ('[claude.claude]\nallowed = ["haiku", "sonnet"]\n'
        '[codex.codex]\nallowed = ["gpt-6.1-sol"]\n')


# ---- the location ------------------------------------------------------------------------------

def test_the_default_file_is_config_llm_models_toml_in_the_factory(monkeypatch):
    monkeypatch.undo()  # drop the autouse redirection

    assert config.FACTORY_MODELS == REPO_ROOT / "config" / "llm-models.toml"


# ---- load_factory_models -----------------------------------------------------------------------

def test_both_tables_are_read_in_their_order(tmp_path):
    assert config.load_factory_models(factory(tmp_path, BOTH)) == (
        ("claude", "claude", ("haiku", "sonnet")), ("codex", "codex", ("gpt-6.1-sol",)))


def test_one_table_is_enough(tmp_path):
    assert config.load_factory_models(factory(tmp_path, declared(["a"], "codex", "codex"))) == (
        ("codex", "codex", ("a",)),)


def test_a_missing_file_gives_no_lists(tmp_path):
    assert config.load_factory_models(tmp_path / "nothing.toml") == ()
    assert config.load_factory_models() == ()  # FACTORY_MODELS, absent


def test_an_empty_file_gives_no_lists(tmp_path):
    assert config.load_factory_models(factory(tmp_path, "")) == ()


def test_without_a_path_it_reads_factory_models_at_call_time(tmp_path, monkeypatch):
    factory(tmp_path, BOTH)
    assert config.load_factory_models() == config.load_factory_models(
        tmp_path / "factory-models.toml")
    assert len(config.load_factory_models()) == 2

    other = tmp_path / "other.toml"
    other.write_text(declared(["x"]))
    monkeypatch.setattr(config, "FACTORY_MODELS", other)

    assert config.load_factory_models() == (("claude", "claude", ("x",)),)


def test_an_explicit_path_wins_over_factory_models(tmp_path):
    factory(tmp_path, BOTH)
    other = tmp_path / "other.toml"
    other.write_text(declared(["x"]))

    assert config.load_factory_models(other) == (("claude", "claude", ("x",)),)


@pytest.mark.parametrize("body", [
    '[claude.claude]\nallowed = "haiku"\n',
    "[claude.claude]\nallowed = []\n",
    "[claude.claude]\nallowed = [1]\n",
    '[claude.claude]\nallowed = [""]\n',
    "[claude.claude]\n",
    '[claude.claude]\nallowed = ["a"]\nextra = 1\n',
    '[claude.claude]\nallowed = ["a"]\n[claude.claude.sub]\nx = 1\n',
    '[claude.claude]\nallowed = ["a"]\n[claude.api]\nallowed = ["b"]\n',
    '[claude.dsh]\nallowed = ["a"]\n',
    '[codex.api]\nallowed = ["a"]\n',
    '[codex.claude]\nallowed = ["a"]\n',
    '[gemini.antigravity]\nallowed = ["a"]\n',
    '[deepseek.dsh]\nallowed = ["a"]\n',
    '[nobody.cli]\nallowed = ["a"]\n',
    'claude = "haiku"\n',
    '[claude]\nclaude = "haiku"\n',
    '[claude]\nallowed = ["a"]\n',
    'allowed = ["a"]\n',
    '[codex.codex]\nallowed = ["a"]\n[tool.factory.llm]\nproviders = ["codex"]\n',
    "[claude.claude\nallowed = [\n",
])
def test_a_malformed_file_is_a_policy_error(tmp_path, body):
    refusal(lambda: config.load_factory_models(factory(tmp_path, body)))


def test_a_file_that_is_not_utf8_is_a_policy_error(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_bytes(b"\xff\xfe\x00")

    refusal(lambda: config.load_factory_models(path))


# ---- load_policy -------------------------------------------------------------------------------

def test_a_project_without_pyproject_gets_the_factory_lists_and_no_declared_policy(tmp_path):
    factory(tmp_path, BOTH)
    root = tmp_path / "empty"
    root.mkdir()

    policy = config.load_policy(root)

    assert policy == config.Policy(cli_models=config.load_factory_models())
    assert policy.declared is False and len(policy.cli_models) == 2


@pytest.mark.parametrize("body", ["[project]\nname = 'x'\n", "[tool.factory]\nx = 1\n"])
def test_a_project_without_a_policy_section_gets_the_factory_lists(tmp_path, body):
    factory(tmp_path, BOTH)
    root = tmp_path / "p"
    root.mkdir()
    (root / "pyproject.toml").write_text(body)

    policy = config.load_policy(root)

    assert policy == config.Policy(cli_models=config.load_factory_models())
    assert policy.declared is False


def test_a_project_with_a_policy_keeps_it_and_gets_the_factory_lists(tmp_path):
    factory(tmp_path, BOTH)
    root = project(tmp_path, '[tool.factory.llm.models.claude.api]\nreviewer = "m"\n',
                   providers=("claude",))

    policy = config.load_policy(root)

    assert policy.providers == ("claude",) and policy.declared is True
    assert policy.models == (("claude", "m"),)
    assert policy.cli_models == config.load_factory_models()


def test_the_lists_come_only_from_the_factory_file(tmp_path):
    root = project(tmp_path, "")

    assert config.load_policy(root).cli_models == ()  # no factory file
    factory(tmp_path, declared(["only"]))
    assert config.load_policy(root).cli_models == (("claude", "claude", ("only",)),)


def test_an_invalid_factory_file_denies_the_policy_even_without_a_project_policy(tmp_path):
    factory(tmp_path, '[nobody.cli]\nallowed = ["a"]\n')
    root = tmp_path / "empty"
    root.mkdir()

    refusal(lambda: config.load_policy(root))
    refusal(lambda: config.load_policy(project(tmp_path, "")))


def test_the_factory_file_is_read_when_the_policy_loads(tmp_path, monkeypatch):
    first = factory(tmp_path, declared(["a"]))
    root = project(tmp_path, "")
    assert config.load_policy(root).cli_models == (("claude", "claude", ("a",)),)
    second = tmp_path / "second.toml"
    second.write_text(declared(["b"], "codex", "codex"))
    monkeypatch.setattr(config, "FACTORY_MODELS", second)

    assert config.load_policy(root).cli_models == (("codex", "codex", ("b",)),)
    assert first.exists()


def test_the_factory_lists_drive_check_run_for_a_project_without_policy(tmp_path):
    factory(tmp_path, declared(["haiku"]))
    policy = config.load_policy(tmp_path)  # no pyproject.toml

    assert config.check_run(policy, CLAUDE, env={"FACTORY_MODEL": "haiku"}) is None
    refusal(lambda: config.check_run(policy, CLAUDE, env={"FACTORY_MODEL": "opus"}))


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_a_project_declaring_a_cli_list_is_refused_with_a_factory_message(tmp_path, provider):
    factory(tmp_path, BOTH)
    root = project(tmp_path, f'[tool.factory.llm.models.{provider}.{provider}]\n'
                             'allowed = ["haiku"]\n')

    message = refusal(lambda: config.load_policy(root))

    assert "factory" in message and "haiku" not in message


def test_a_project_declaring_a_cli_list_is_refused_without_a_policy_providers_key(tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    (root / "pyproject.toml").write_text('[tool.factory.llm.models.claude.claude]\n'
                                         'allowed = ["a"]\n')

    with pytest.raises(AgentError) as denied:
        config.load_policy(root)

    assert denied.value.category is ErrorCategory.POLICY


# ---- available_models --------------------------------------------------------------------------

def qualify(store, profile, model, version, now=NOW):
    for kind in ("self_test", "evals"):
        qualification.record_result(store, profile, kind, True, now, model=model, version=version)


def policy_for(tmp_path, text=BOTH):
    factory(tmp_path, text)
    return config.load_policy(tmp_path)


def versions_of(**found):
    def versions(client):
        value = found[client]
        if isinstance(value, Exception):
            raise value
        return value
    return versions


def test_no_lists_means_an_empty_dict(tmp_path):
    assert bootstrap.available_models(config.Policy(), store=tmp_path / "q",
                                      versions=lambda client: "1") == {}
    assert bootstrap.available_models(policy_for(tmp_path, ""), store=tmp_path / "q",
                                      versions=lambda client: "1") == {}


def test_each_pair_with_a_list_is_keyed_by_provider_and_client(tmp_path):
    result = bootstrap.available_models(
        policy_for(tmp_path), now=NOW, store=tmp_path / "q",
        versions=versions_of(claude="1.0", codex="2.0"))

    assert set(result) == {("claude", "claude"), ("codex", "codex")}
    assert all(set(value) == {"allowed", "qualified", "version", "catalog"}
               for value in result.values())
    assert result["claude", "claude"]["allowed"] == ["haiku", "sonnet"]
    assert result["codex", "codex"]["allowed"] == ["gpt-6.1-sol"]
    assert result["claude", "claude"]["version"] == "1.0"
    assert result["codex", "codex"]["version"] == "2.0"


def test_a_pair_without_a_list_is_absent(tmp_path):
    result = bootstrap.available_models(
        policy_for(tmp_path, declared(["haiku"])), now=NOW, store=tmp_path / "q",
        versions=versions_of(claude="1.0"))

    assert set(result) == {("claude", "claude")}


def test_qualified_is_the_allowed_models_qualified_at_the_client_version(tmp_path):
    store = tmp_path / "q"
    qualify(store, CLAUDE, "sonnet", "1.0")
    qualify(store, CLAUDE, "haiku", "0.9")  # another version
    qualify(store, CLAUDE, "opus", "1.0")  # not allowed
    qualify(store, CODEX, "gpt-6.1-sol", "2.0")

    result = bootstrap.available_models(
        policy_for(tmp_path), now=NOW, store=store, versions=versions_of(claude="1.0", codex="2.0"))

    assert result["claude", "claude"]["qualified"] == ["sonnet"]
    assert result["codex", "codex"]["qualified"] == ["gpt-6.1-sol"]
    assert result["claude", "claude"]["allowed"] == ["haiku", "sonnet"]


def test_qualified_keeps_the_allowed_order(tmp_path):
    store = tmp_path / "q"
    qualify(store, CLAUDE, "sonnet", "1.0")
    qualify(store, CLAUDE, "haiku", "1.0")

    result = bootstrap.available_models(
        policy_for(tmp_path, declared(["haiku", "sonnet"])), now=NOW, store=store,
        versions=versions_of(claude="1.0"))

    assert result["claude", "claude"]["qualified"] == ["haiku", "sonnet"]


def test_a_stale_record_is_not_qualified(tmp_path):
    store = tmp_path / "q"
    qualify(store, CLAUDE, "haiku", "1.0", now=datetime(2026, 10, 1, tzinfo=UTC))
    qualify(store, CLAUDE, "sonnet", "1.0")

    result = bootstrap.available_models(
        policy_for(tmp_path, declared(["haiku", "sonnet"])), now=NOW, store=store,
        versions=versions_of(claude="1.0"))

    assert result["claude", "claude"]["qualified"] == ["sonnet"]


def test_a_failed_version_probe_gives_no_version_and_nothing_qualified(tmp_path):
    store = tmp_path / "q"
    qualify(store, CLAUDE, "haiku", "1.0")
    qualify(store, CODEX, "gpt-6.1-sol", "2.0")
    broken = config.denied("the client version cannot be determined")

    result = bootstrap.available_models(
        policy_for(tmp_path), now=NOW, store=store,
        versions=versions_of(claude=broken, codex="2.0"))

    assert result["claude", "claude"]["version"] is None
    assert result["claude", "claude"]["qualified"] == []
    assert result["claude", "claude"]["allowed"] == ["haiku", "sonnet"]
    assert result["codex", "codex"]["qualified"] == ["gpt-6.1-sol"]


def test_the_default_version_probe_is_cli_version(tmp_path, monkeypatch):
    seen = []

    def probe(client, **kwargs):
        seen.append(client)
        return "3.1"

    monkeypatch.setattr(bootstrap, "cli_version", probe)

    result = bootstrap.available_models(policy_for(tmp_path), now=NOW, store=tmp_path / "q")

    assert sorted(seen) == ["claude", "codex"]
    assert result["claude", "claude"]["version"] == "3.1"


def test_the_default_store_is_the_qualification_store_of_env(tmp_path):
    store = tmp_path / "qual"
    qualify(store, CLAUDE, "haiku", "1.0")

    result = bootstrap.available_models(
        policy_for(tmp_path), env={"FACTORY_QUALIFICATION_DIR": str(store)}, now=NOW,
        versions=versions_of(claude="1.0", codex="2.0"))

    assert result["claude", "claude"]["qualified"] == ["haiku"]


def test_the_catalog_is_listed_sorted_for_codex_only_and_never_qualifies(tmp_path):
    store = tmp_path / "q"
    qualify(store, CLAUDE, "haiku", "1.0")
    asked = []

    def catalog():
        asked.append(1)
        return {"zeta", "gpt-6.1-sol", "alpha"}

    result = bootstrap.available_models(
        policy_for(tmp_path), now=NOW, store=store, catalog=catalog,
        versions=versions_of(claude="1.0", codex="2.0"))

    assert result["codex", "codex"]["catalog"] == ["alpha", "gpt-6.1-sol", "zeta"]
    assert result["codex", "codex"]["qualified"] == []  # in the catalog, but not qualified
    assert result["claude", "claude"]["catalog"] is None
    assert result["claude", "claude"]["qualified"] == ["haiku"]
    assert asked == [1]


def test_without_a_catalog_callable_codex_has_none(tmp_path):
    result = bootstrap.available_models(
        policy_for(tmp_path), now=NOW, store=tmp_path / "q",
        versions=versions_of(claude="1.0", codex="2.0"))

    assert result["codex", "codex"]["catalog"] is None


def test_a_catalog_that_gives_nothing_is_none(tmp_path):
    result = bootstrap.available_models(
        policy_for(tmp_path), now=NOW, store=tmp_path / "q", catalog=lambda: None,
        versions=versions_of(claude="1.0", codex="2.0"))

    assert result["codex", "codex"]["catalog"] is None
