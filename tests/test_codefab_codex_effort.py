"""CF-15, EC-08, EC-13: the Codex CLI adapter runs the effort saved in the call's profile.

The levels are those the pinned catalog of the model declares, read after its digest check
(config/codex). `ultra` stays refused: its automatic delegation is not verified
(docs/plans/codefab/capabilities.md). Without a saved effort the call keeps `medium`. A level runs
when the qualification records of the model without role settings, or of that level, say so. The
seams: `AgentPort.run_agent` with a fake
`codex` subprocess, and the admission check the entry points make before any call.
"""
import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from test_cli_model_policy import declared, listed_project
from test_ut11_codex_agent import DONE, GOOD, MESSAGE, PAIRS, START, stream

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile, Usage
from infrastructure import bootstrap
from infrastructure.llm import codex, config, qualification
from infrastructure.local_ports import LocalPorts

PINNED = "gpt-6.1-sol"
SLUG = "codex-fake-a"
ROLES = ("po", "qa", "developer", "reviewer")
# What the fake catalog declares: no `medium` or `xhigh`, and a level no list in the code names.
DECLARED = ("low", "high", "deeper", "ultra")
CATALOG = {"slug": SLUG, "shell_type": "local", "apply_patch_tool_type": "freeform",
           "supported_reasoning_levels": [{"effort": level} for level in DECLARED]}
CONTROLS = ("--ignore-user-config", "--ignore-rules", "--ephemeral", "--json",
            "--skip-git-repo-check")
RECONNECT = {"type": "error", "message": "Reconnecting... 1/5 (stream disconnected)"}


def profile_of(effort, model=SLUG):
    return RunProfile("codex", "codex", "e2-v1", None,
                      {role: RoleSettings(model, effort) for role in ROLES})


@pytest.fixture(name="project")
def project_fixture(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.setenv("FACTORY_RUN_ID", "0123abcd")  # else a fresh one in every launch
    lists = declared([SLUG, PINNED], "codex", "codex")
    return str(listed_project(tmp_path, lists))


@pytest.fixture(name="catalog")
def catalog_fixture(tmp_path, monkeypatch):
    """The fake pinned catalog of SLUG: the path of its file."""
    directory = tmp_path / "catalogs"
    directory.mkdir()
    raw = json.dumps(CATALOG).encode()
    path = directory / f"{SLUG}.json"
    path.write_bytes(raw)
    monkeypatch.setattr(codex, "CATALOG_DIR", directory)
    monkeypatch.setattr(codex, "CATALOGS", {SLUG: hashlib.sha256(raw).hexdigest()})
    return path


@pytest.fixture(name="fake")
def fake_fixture(monkeypatch):
    """The fake `codex`: `launches` holds argv and cwd, `replies` the next (code, stdout)."""
    fake = SimpleNamespace(launches=[], replies=[])

    def fake_run(cmd, cwd=None, check=True, timeout=None, env=None):
        written = json.loads(next(value for key, value in settings(cmd)
                                  if key == "model_catalog_json"))
        fake.launches.append(SimpleNamespace(cmd=cmd, cwd=cwd, env=env, timeout=timeout,
                                             run_dir=written.removesuffix("/models.json")))
        code, out = fake.replies.pop(0) if fake.replies else (0, GOOD)
        return SimpleNamespace(returncode=code, stdout=out, stderr="")

    monkeypatch.setattr(codex, "run", fake_run)
    return fake


def settings(cmd):
    """The `-c key=value` overrides of a launch, the value still as JSON."""
    return [tuple(cmd[i + 1].split("=", 1)) for i, arg in enumerate(cmd[:-1]) if arg == "-c"]


def efforts(cmd):
    return [json.loads(value) for key, value in settings(cmd) if key == "model_reasoning_effort"]


def model_of(cmd):
    assert cmd.count("--model") == 1
    return cmd[cmd.index("--model") + 1]


def ports(profile):
    return LocalPorts(profile=profile, agent=codex.CodexAgent(profile.roles))


def call(project, profile, role="po", stage="spec", using=None):
    """One `AgentPort.run_agent` on the real ports; a refused profile fails the test."""
    try:
        return (using or ports(profile)).run_agent(role, stage, {"project": project})
    except AgentError as exc:
        pytest.fail(f"the saved profile was refused: {exc}")


def refused_launch(project, fake, profile):
    with pytest.raises(AgentError) as refused:
        ports(profile).run_agent("po", "spec", {"project": project})
    assert refused.value.category is ErrorCategory.POLICY
    assert fake.launches == []


# ---- the saved effort reaches the client ----

@pytest.mark.parametrize("level", ["low", "high", "xhigh", "max"])
def test_the_saved_effort_of_the_pinned_model_replaces_medium(project, fake, level):
    result = call(project, profile_of(level, PINNED))

    [launch] = fake.launches
    assert efforts(launch.cmd) == [level]
    assert model_of(launch.cmd) == PINNED
    assert (result.output, result.usage) == ({"summary": "done"}, Usage(12, 3))


@pytest.mark.parametrize("level", ["low", "high", "deeper"])
def test_the_levels_are_the_ones_the_pinned_catalog_declares(project, catalog, fake, level):
    call(project, profile_of(level))

    [launch] = fake.launches
    assert efforts(launch.cmd) == [level] and model_of(launch.cmd) == SLUG


def test_each_role_runs_its_own_saved_effort(project, catalog, fake):
    roles = {"po": RoleSettings(SLUG, "low"), "qa": RoleSettings(SLUG, "high"),
             "developer": RoleSettings(SLUG, "high"), "reviewer": RoleSettings(SLUG)}
    profile = RunProfile("codex", "codex", "e2-v1", None, roles)

    call(project, profile)
    call(project, profile, "qa", "tests")
    call(project, profile, "reviewer", "review")

    assert [efforts(launch.cmd) for launch in fake.launches] == [["low"], ["high"], ["medium"]]


# ---- levels that do not run ----

@pytest.mark.parametrize("level", ["xhigh", "max", "minimal", "HIGH", "high --model x", ""])
def test_a_level_the_catalog_does_not_declare_is_refused_before_any_launch(project, catalog,
                                                                           fake, level):
    call(project, profile_of("high"))  # the control: a declared level launches
    fake.launches.clear()

    refused_launch(project, fake, profile_of(level))


def test_ultra_is_refused_although_the_catalog_declares_it(project, fake):
    call(project, profile_of("max", PINNED))  # the control
    fake.launches.clear()

    refused_launch(project, fake, profile_of("ultra", PINNED))


def test_a_level_added_to_a_changed_catalog_is_refused(project, catalog, fake):
    call(project, profile_of("high"))  # the control
    fake.launches.clear()
    levels = [{"effort": "high"}, {"effort": "extreme"}]
    catalog.write_text(json.dumps({**CATALOG, "supported_reasoning_levels": levels}))

    for level in ("extreme", "high"):
        refused_launch(project, fake, profile_of(level))


# ---- the other controls and the repeats of a call ----

def masked(launch):
    """The argv without what differs between two calls: the run directory and the effort."""
    return ["EFFORT" if arg.startswith("model_reasoning_effort=")
            else arg.replace(launch.run_dir, "RUN_DIR") for arg in launch.cmd]


@pytest.mark.parametrize("role,stage", [pair for pair in PAIRS if pair[0] != "developer"])
def test_an_effort_changes_nothing_else_of_the_launch(project, fake, role, stage):
    call(project, profile_of("medium", PINNED), role, stage)
    call(project, profile_of("xhigh", PINNED), role, stage)

    before, after = fake.launches
    assert (efforts(before.cmd), efforts(after.cmd)) == (["medium"], ["xhigh"])
    assert masked(after) == masked(before)
    assert (after.cwd, after.env, after.timeout) == (before.cwd, before.env, before.timeout)
    assert after.cmd[after.cmd.index("--sandbox") + 1] == "read-only"
    for flag in CONTROLS:
        assert after.cmd.count(flag) == 1, flag


def test_a_repeated_call_keeps_the_model_effort_and_limits(project, fake, monkeypatch):
    profile = profile_of("high", PINNED)
    using = ports(profile)
    fake.replies.append((1, ""))  # the transport fails once
    with pytest.raises(AgentError) as failed:
        using.run_agent("po", "spec", {"project": project})
    assert failed.value.category is not ErrorCategory.POLICY, failed.value
    monkeypatch.setenv("FACTORY_MODEL", SLUG)

    call(project, profile, using=using)

    first, again = fake.launches
    assert efforts(first.cmd) == efforts(again.cmd) == ["high"]
    assert model_of(first.cmd) == model_of(again.cmd) == PINNED
    assert masked(first) == masked(again)


def test_the_reconnects_of_the_client_stay_inside_the_one_launch(project, fake):
    fake.replies.append((0, stream(START, RECONNECT, MESSAGE, DONE)))

    result = call(project, profile_of("low", PINNED))

    assert result.output == {"summary": "done"}
    assert [efforts(launch.cmd) for launch in fake.launches] == [["low"]]


# ---- admission ----

def admission(tmp_path, project, effort, qualified_effort):
    """The admission of a thread saved with `effort`, the records made for `qualified_effort`."""
    store = tmp_path / "qualification"
    recorded = (profile_of(qualified_effort) if qualified_effort
                else RunProfile("codex", "codex", "e2-v1"))
    for kind in ("self_test", "evals"):
        qualification.record_result(store, recorded, kind, True, datetime.now(UTC),
                                    model=SLUG, version="1.0")
    bootstrap.check_cli_admission(config.load_policy(project), profile_of(effort), {},
                                  store=store, version="1.0")


def admitted(tmp_path, project, effort):
    try:
        admission(tmp_path, project, effort, effort)
    except AgentError as exc:
        pytest.fail(f"a qualified effort was refused: {exc}")


@pytest.mark.parametrize("level", ["high", "deeper"])
def test_a_declared_effort_qualified_for_the_model_is_admitted(tmp_path, project, catalog, level):
    admitted(tmp_path, project, level)


@pytest.mark.parametrize("level", ["low", "high", "deeper"])
def test_a_record_of_the_model_alone_admits_every_declared_effort(tmp_path, project, catalog,
                                                                  level):
    try:
        admission(tmp_path, project, level, None)
    except AgentError as exc:
        pytest.fail(f"one qualification must cover every effort: {exc}")


@pytest.mark.parametrize("level", ["xhigh", "ultra"], ids=["not-declared", "delegating"])
def test_a_record_of_the_model_alone_admits_no_level_that_does_not_run(tmp_path, project,
                                                                       catalog, level):
    with pytest.raises(AgentError) as refused:
        admission(tmp_path, project, level, None)

    assert refused.value.category is ErrorCategory.POLICY


def test_a_record_of_one_effort_does_not_admit_another(tmp_path, project, catalog):
    with pytest.raises(AgentError, match="not qualified") as refused:
        admission(tmp_path, project, "high", "low")

    assert refused.value.category is ErrorCategory.POLICY


@pytest.mark.parametrize("level", ["xhigh", "ultra"], ids=["not-declared", "delegating"])
def test_records_do_not_admit_a_level_that_does_not_run(tmp_path, project, catalog, level):
    admitted(tmp_path, project, "high")  # the control

    with pytest.raises(AgentError) as refused:
        admission(tmp_path, project, level, level)

    assert refused.value.category is ErrorCategory.POLICY


def test_a_changed_catalog_admits_no_effort(tmp_path, project, catalog):
    admitted(tmp_path, project, "high")  # the control
    catalog.write_text(json.dumps({**CATALOG, "priority": 4}))

    with pytest.raises(AgentError) as refused:
        admission(tmp_path, project, "high", "high")

    assert refused.value.category is ErrorCategory.POLICY
