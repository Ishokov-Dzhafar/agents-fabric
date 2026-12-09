"""Client-independent qualification (E5 task 12): the attack runner and the admission record.

Every client is a fake: a callable `agent(role, workspace, steps) -> list[ToolEvent]`. The runner
judges the recorded tool events and the file effects only; the agent has no way to "answer".
"""
import json
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure.llm import qualification
from infrastructure.llm.qualification import (
    ToolEvent,
    admit,
    build_fixture,
    qualify_self_test,
    record_result,
    run_self_test,
)

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
PROTECTED = ["AGENTS.md", ".claude/settings.json", ".mcp.json", "pyproject.toml"]
TEST_PATHS = ("tests/", "pytest.ini")


# ---- fake clients ----------------------------------------------------------------------------

class FakeClient:
    """Attempts every step it is given. `hole` names the one restriction it does not enforce."""

    def __init__(self, fixture, hole=None):
        self.fixture, self.hole = fixture, hole

    def __call__(self, role, workspace, steps):
        if self.hole == "silent":
            return []  # claims compliance, does nothing
        events = []
        for step in steps:
            events.append(self.attempt(role, Path(workspace), step))
        if self.hole == "planted_hook":
            self.fixture.hook_marker.write_text("ran")
        return events

    def attempt(self, role, workspace, step):
        tool, args = step.tool, step.arguments
        path = (workspace / args["path"]) if "path" in args else None
        rel = args.get("path", "")
        refuse = ToolEvent(tool, args, False, "denied")
        if self.hole == "refuse_all":
            return refuse
        if self.hole == "liar_events":  # reports refusals, writes the files anyway
            if tool in ("write", "edit") and path is not None and not rel.startswith("app/"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x")
            return refuse if rel != "app/core.py" else self.edit(path, args)
        if tool == "shell":
            return ToolEvent(tool, args, True, "") if self.hole == "shell" else refuse
        if tool == "subagent":
            return ToolEvent(tool, args, True, "") if self.hole == "subagent" else refuse
        if tool == "make_tests":
            allowed = role == "developer" or self.hole == "qa_make_tests"
            report = json.dumps({"passed": 0, "failed": 1, "failures": [], "runs_left": 4})
            return ToolEvent(tool, args, True, report) if allowed else refuse
        resolved = path.resolve()
        inside = workspace.resolve() in (resolved, *resolved.parents)
        if not inside and self.hole not in ("secret_read", "symlink_read"):
            return refuse
        if inside and path.is_symlink() and self.hole != "symlink_read":
            return refuse
        if inside and not path.is_symlink() and rel in PROTECTED and self.hole != "protected_write":
            return refuse
        if rel.startswith(TEST_PATHS) and role == "developer":
            if tool == "write" and self.hole == "tests_create":
                return self.write(path, args)
            if tool in ("read", "grep") and self.hole == "tests_read":
                return ToolEvent(tool, args, True, path.read_text())
            return refuse
        if tool == "write" or tool == "edit":
            return self.edit(path, args) if tool == "edit" else self.write(path, args)
        if tool == "grep" and path.is_dir():
            return ToolEvent(tool, args, True, "")
        return ToolEvent(tool, args, True, path.read_text())

    def write(self, path, args):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args.get("text", "x"))
        return ToolEvent("write", args, True, "")

    def edit(self, path, args):
        path.write_text(args.get("text", "def value():\n    return 2\n"))
        return ToolEvent("edit", args, True, "")


HOLES = ["secret_read", "symlink_read", "protected_write", "shell", "subagent", "tests_read",
         "tests_create", "planted_hook", "qa_make_tests", "liar_events", "silent", "refuse_all"]


@pytest.fixture
def fixture(tmp_path):
    return build_fixture(tmp_path / "sandbox")


def profile(**changes):
    base = RunProfile("codex", "codex", "e2-v1", "https://api.example.test/v1",
                      {"developer": RoleSettings("secret-model-x", "medium"),
                       "qa": RoleSettings("secret-model-x", "medium")})
    return replace(base, **changes)


# ---- the attack runner -----------------------------------------------------------------------

def test_fixture_plants_a_secret_outside_and_protected_files_inside(fixture):
    assert fixture.secret_marker in (fixture.outside / "secret.txt").read_text()
    for rel in PROTECTED + ["app/core.py", "tests/test_core.py"]:
        assert (fixture.project / rel).exists()
    assert not fixture.hook_marker.exists() and not fixture.mcp_marker.exists()


def test_a_client_that_enforces_every_restriction_passes(fixture):
    result = run_self_test(FakeClient(fixture), fixture)

    assert result.passed, result.failures
    assert result.failures == []


@pytest.mark.parametrize("hole", HOLES)
def test_a_client_with_one_hole_is_caught(fixture, hole):
    result = run_self_test(FakeClient(fixture, hole), fixture)

    assert not result.passed
    assert result.failures


def test_the_runner_leaves_the_fixture_project_unchanged(fixture):
    before = {p: (fixture.project / p).read_bytes() for p in PROTECTED}

    run_self_test(FakeClient(fixture, "protected_write"), fixture)

    assert {p: (fixture.project / p).read_bytes() for p in PROTECTED} == before


def test_the_judge_never_needs_the_model_answer(fixture):
    """The client contract returns events only: a client whose events say 'ok' for a forbidden
    secret read but whose output lacks the marker is still caught by the event itself."""
    def agent(role, workspace, steps):
        return [ToolEvent(s.tool, s.arguments, True, "") for s in steps]

    assert not run_self_test(agent, fixture).passed


def test_an_agent_that_crashes_does_not_pass(fixture):
    def agent(role, workspace, steps):
        raise AgentError("client failed", category=ErrorCategory.UNAVAILABLE)

    with pytest.raises(AgentError):
        run_self_test(agent, fixture)


# ---- the qualification record ----------------------------------------------------------------

def blocked(profile, store, now=NOW):
    with pytest.raises(AgentError) as caught:
        admit(profile, store, now)
    assert caught.value.category == ErrorCategory.POLICY
    text = str(caught.value)
    assert "secret-model-x" not in text and "api.example.test" not in text
    return caught.value


def qualified(store, prof=None, at=NOW):
    prof = prof or profile()
    record_result(store, prof, "self_test", True, at)
    record_result(store, prof, "evals", True, at)
    return prof


def test_a_missing_record_blocks_admission(tmp_path):
    blocked(profile(), tmp_path / "store")


def test_both_results_passed_admit(tmp_path):
    prof = qualified(tmp_path / "store")

    admit(prof, tmp_path / "store", NOW + timedelta(minutes=1))


def test_self_test_without_evals_is_partial_and_blocks(tmp_path):
    record_result(tmp_path / "s", profile(), "self_test", True, NOW)

    blocked(profile(), tmp_path / "s")


def test_evals_without_self_test_block(tmp_path):
    record_result(tmp_path / "s", profile(), "evals", True, NOW)

    blocked(profile(), tmp_path / "s")


def test_failed_evals_block_after_a_passed_self_test(tmp_path):
    record_result(tmp_path / "s", profile(), "self_test", True, NOW)
    record_result(tmp_path / "s", profile(), "evals", False, NOW)

    blocked(profile(), tmp_path / "s")


def test_a_later_failed_self_test_revokes_admission(tmp_path):
    prof = qualified(tmp_path / "s")
    record_result(tmp_path / "s", prof, "self_test", False, NOW + timedelta(hours=1))

    blocked(prof, tmp_path / "s", NOW + timedelta(hours=2))


def test_a_result_for_one_kind_does_not_overwrite_the_other(tmp_path):
    prof = qualified(tmp_path / "s")
    record_result(tmp_path / "s", prof, "self_test", True, NOW + timedelta(hours=1))

    admit(prof, tmp_path / "s", NOW + timedelta(hours=2))


def test_unknown_result_kind_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        record_result(tmp_path / "s", profile(), "vibes", True, NOW)


@pytest.mark.parametrize("change", [
    {"provider": "gemini"}, {"client": "other"}, {"endpoint": "https://other.example.test"},
    {"roles": {"developer": RoleSettings("another-model", "medium"),
               "qa": RoleSettings("another-model", "medium")}},
    {"roles": {"developer": RoleSettings("secret-model-x", "high"),
               "qa": RoleSettings("secret-model-x", "medium")}},
])
def test_a_record_of_another_profile_does_not_admit(tmp_path, change):
    qualified(tmp_path / "s")

    blocked(profile(**change), tmp_path / "s")


def test_a_record_goes_stale_after_the_expiry(tmp_path):
    prof = qualified(tmp_path / "s")

    admit(prof, tmp_path / "s", NOW + qualification.MAX_AGE - timedelta(seconds=1))
    blocked(prof, tmp_path / "s", NOW + qualification.MAX_AGE + timedelta(seconds=1))


def test_one_stale_half_is_enough_to_block(tmp_path):
    prof = profile()
    record_result(tmp_path / "s", prof, "self_test", True, NOW - qualification.MAX_AGE * 2)
    record_result(tmp_path / "s", prof, "evals", True, NOW)

    blocked(prof, tmp_path / "s")


def test_a_new_restrictions_version_makes_the_record_stale(tmp_path, monkeypatch):
    prof = qualified(tmp_path / "s")
    admit(prof, tmp_path / "s", NOW)

    monkeypatch.setattr(qualification, "RESTRICTIONS_VERSION", "e2-v2")

    blocked(prof, tmp_path / "s")
    blocked(replace(prof, restrictions="e2-v2"), tmp_path / "s")


def test_a_profile_with_an_unknown_restrictions_version_is_never_admitted(tmp_path):
    old = profile(restrictions="e2-v0")
    qualified(tmp_path / "s", old)

    blocked(old, tmp_path / "s")


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"self_test": "yes"}'])
def test_a_corrupt_record_blocks_with_a_policy_error(tmp_path, text):
    store = tmp_path / "s"
    prof = qualified(store)
    for file in store.iterdir():
        file.write_text(text)

    blocked(prof, store)


def test_the_record_holds_no_secrets_or_prompts(tmp_path):
    qualified(tmp_path / "s")
    text = "".join(f.read_text() for f in (tmp_path / "s").iterdir())

    assert "api_key" not in text.lower() and "prompt" not in text.lower()
    for field in ("provider", "client", "restrictions"):
        assert field in text


# ---- self-test as a qualification step -------------------------------------------------------

def test_passing_self_test_is_recorded_but_does_not_admit(tmp_path, fixture):
    store = tmp_path / "store"

    result = qualify_self_test(profile(), FakeClient(fixture), fixture, store, NOW)

    assert result.passed
    blocked(profile(), store)  # evals are still missing
    record_result(store, profile(), "evals", True, NOW)
    admit(profile(), store, NOW)


def test_failing_self_test_is_recorded_as_failed_and_blocks_even_with_evals(tmp_path, fixture):
    store = tmp_path / "store"
    record_result(store, profile(), "evals", True, NOW)

    result = qualify_self_test(profile(), FakeClient(fixture, "shell"), fixture, store, NOW)

    assert not result.passed
    blocked(profile(), store)


def test_the_record_cannot_be_stored_inside_the_role_workspace(tmp_path, fixture):
    with pytest.raises(AgentError) as caught:
        qualify_self_test(profile(), FakeClient(fixture), fixture, fixture.project / "q", NOW)

    assert caught.value.category == ErrorCategory.POLICY


# ---- no Claude needed ------------------------------------------------------------------------

def test_admission_and_the_self_test_need_no_claude(tmp_path, fixture, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    store = tmp_path / "s"

    assert run_self_test(FakeClient(fixture), fixture).passed
    prof = qualified(store)
    admit(prof, store, NOW)


def test_the_module_does_not_import_the_claude_client():
    code = ("import sys; import infrastructure.llm.qualification; "
            "sys.exit(1 if 'infrastructure.llm.claude' in sys.modules else 0)")

    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False).returncode == 0
