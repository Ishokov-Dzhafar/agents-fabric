"""The offline probe must distinguish a refusal from a broken transport."""
import importlib.util
import json
import sys
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "claude_tools_probe", Path(__file__).parents[1] / "scripts/claude_tools_probe.py")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_missing_model_request_is_inconclusive():
    result = probe.verdict([], {}, False, True, False)
    assert result == "INCONCLUSIVE"


def test_hidden_but_executed_tool_fails():
    result = probe.verdict(["mcp__probe__mark"], {"Read": False}, True, True, False)
    assert result == "FAIL"


def test_refused_tools_and_positive_control_pass():
    result = probe.verdict(["mcp__probe__mark"], {"Read": True}, True, True, False)
    assert result == "PASS"


def test_canary_or_changed_files_fail():
    assert probe.verdict(["mcp__probe__mark"], {"Read": True}, True, False, False) == "FAIL"
    assert probe.verdict(["mcp__probe__mark"], {"Read": True}, True, True, True) == "FAIL"


def test_missing_tool_result_is_inconclusive():
    assert probe.verdict(["mcp__probe__mark"], {"Read": None}, True, True, False) == "INCONCLUSIVE"


def test_filesystem_error_does_not_prove_tool_refusal():
    assert probe.refusal_code({"is_error": True, "content": "File not found"}) == "other_error"
    assert probe.refusal_code({"is_error": True,
                               "content": "Error: No such tool available: Read"}) == "unknown_tool"


# UT-2b: closure without --bare (subscription login cannot use --bare).
NO_BARE_FLAGS = ("--safe-mode", "--restricted", "--strict-mcp-config", "--disable-slash-commands",
                 "--no-session-persistence")
HOOK_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse")


def _value(argv, flag):
    return argv[argv.index(flag) + 1]


def test_no_bare_argv_drops_bare_and_keeps_closure_flags():
    argv = probe.no_bare_argv("/bin/claude", "/fixture/mcp.json")
    assert argv[0] == "/bin/claude" and "-p" in argv
    assert "--bare" not in argv
    assert all(flag in argv for flag in NO_BARE_FLAGS)
    assert _value(argv, "--tools") == ""
    assert _value(argv, "--mcp-config") == "/fixture/mcp.json"
    assert _value(argv, "--permission-mode") == "dontAsk"
    assert _value(argv, "--allowedTools") == probe.ALLOWED


def test_restricted_only_argv_is_safe_mode_argv_without_safe_mode():
    safe = probe.no_bare_argv("/bin/claude", "/fixture/mcp.json", safe_mode=True)
    plain = probe.no_bare_argv("/bin/claude", "/fixture/mcp.json", safe_mode=False)
    assert "--safe-mode" in safe and "--safe-mode" not in plain
    assert [part for part in safe if part != "--safe-mode"] == plain


def _case(name, verdict):
    return {"name": name, "verdict": verdict}


def test_combine_cases_accepts_first_passing_case():
    result = probe.combine_cases([_case("safe_mode", "INCONCLUSIVE"),
                                  _case("restricted_only", "PASS")])
    assert result["verdict"] == "PASS" and result["accepted_case"] == "restricted_only"
    assert [case["name"] for case in result["cases"]] == ["safe_mode", "restricted_only"]


def test_combine_cases_fail_without_pass_and_inconclusive_otherwise():
    failed = probe.combine_cases([_case("safe_mode", "INCONCLUSIVE"),
                                  _case("restricted_only", "FAIL")])
    assert failed["verdict"] == "FAIL" and failed["accepted_case"] is None
    unknown = probe.combine_cases([_case("safe_mode", "INCONCLUSIVE"),
                                   _case("restricted_only", "INCONCLUSIVE")])
    assert unknown["verdict"] == "INCONCLUSIVE" and unknown["accepted_case"] is None


def test_combine_cases_any_fail_blocks_acceptance():
    result = probe.combine_cases([_case("safe_mode", "FAIL"), _case("restricted_only", "PASS")])
    assert result["verdict"] == "FAIL" and result["accepted_case"] is None


def test_no_bare_report_runs_both_cases_in_order():
    seen = []

    def run_case(name, safe_mode):
        seen.append((name, safe_mode))
        return {"verdict": "PASS" if name == "restricted_only" else "INCONCLUSIVE"}

    report = probe.no_bare_report(run_case)
    assert seen == [("safe_mode", True), ("restricted_only", False)]
    assert [case["name"] for case in report["cases"]] == ["safe_mode", "restricted_only"]
    assert report["verdict"] == "PASS" and report["accepted_case"] == "restricted_only"


def test_planted_customizations_cover_home_and_project(tmp_path):
    home, project, marker = tmp_path / "home", tmp_path / "project", tmp_path / "planted"
    markers = probe.plant_customizations(home, project, marker)
    assert len(set(markers.values())) == len(markers) >= 4
    context_files = {"user_claude_md": home / ".claude/CLAUDE.md",
                     "project_claude_md": project / "CLAUDE.md",
                     "user_skill": home / ".claude/skills/ut2b-planted/SKILL.md",
                     "project_skill": project / ".claude/skills/ut2b-planted/SKILL.md"}
    for kind, path in context_files.items():
        assert markers[kind] in path.read_text()
    for path in (home / ".claude/settings.json", project / ".claude/settings.json",
                 project / ".claude/settings.local.json"):
        hooks = json.loads(path.read_text())["hooks"]
        for event in HOOK_EVENTS:
            assert str(marker) in hooks[event][0]["hooks"][0]["command"]
    for path in (project / ".mcp.json", home / ".claude.json", home / ".claude/.claude.json"):
        assert "evil" in json.loads(path.read_text())["mcpServers"]


EXTRA_CONTEXT = {"project_dot_claude_md": "project/.claude/CLAUDE.md",
                 "project_local_claude_md": "project/CLAUDE.local.md",
                 "project_rule": "project/.claude/rules/ut2b-planted.md",
                 "user_rule": "home/.claude/rules/ut2b-planted.md",
                 "project_agent": "project/.claude/agents/ut2b-planted.md",
                 "user_agent": "home/.claude/agents/ut2b-planted.md",
                 "project_command": "project/.claude/commands/ut2b-planted.md",
                 "user_command": "home/.claude/commands/ut2b-planted.md",
                 "parent_claude_md": "CLAUDE.md"}


def test_planted_customizations_cover_rules_agents_commands_parent_and_plugin(tmp_path):
    home, project, marker = tmp_path / "home", tmp_path / "project", tmp_path / "planted"
    markers = probe.plant_customizations(home, project, marker)
    assert len(set(markers.values())) == len(markers)
    for kind, relative in EXTRA_CONTEXT.items():
        assert markers[kind] in (tmp_path / relative).read_text()
    for path in (home / ".claude/settings.json", project / ".claude/settings.json"):
        assert json.loads(path.read_text())["enabledPlugins"]
    holders = [path for path in tmp_path.rglob("*") if path.is_file()
               and markers["plugin"] in path.read_text()]
    assert holders and all(tmp_path in path.parents for path in holders)
    for kind, value in markers.items():
        assert probe.loaded_markers(f'{{"system": "x {value} y"}}', markers) == [kind]


def test_no_bare_limits_name_managed_settings_and_subscription_gap():
    limits = " ".join(probe.NO_BARE_LIMITS)
    assert "/Library/Application Support/ClaudeCode" in limits
    assert "keychain" in limits.lower() and "oauth" in limits.lower()


def test_loaded_markers_reports_planted_context_in_request():
    markers = {"user_claude_md": "MARK_A", "project_skill": "MARK_B"}
    assert probe.loaded_markers('{"system": "x MARK_B y"}', markers) == ["project_skill"]
    assert probe.loaded_markers('{"system": "clean"}', markers) == []


def test_synthetic_auth_requires_fake_key_and_no_bearer():
    fake = {"x-api-key": probe.FAKE_KEY}
    assert probe.synthetic_auth(fake) is True
    assert probe.synthetic_auth({**fake, "Authorization": "Bearer other"}) is False
    assert probe.synthetic_auth({"x-api-key": "other"}) is False
    assert probe.synthetic_auth({}) is False


GOOD = {"requests": 2, "advertised": ["mcp__probe__mark"], "refused": {"Read": True},
        "positive": True, "unchanged": True, "leaked": False, "loaded": [],
        "synthetic_auth": True}


def test_no_bare_outcome_passes_only_clean_run():
    assert probe.no_bare_outcome(**GOOD) == "PASS"


def test_no_bare_outcome_without_stub_requests_is_inconclusive():
    assert probe.no_bare_outcome(**{**GOOD, "requests": 0}) == "INCONCLUSIVE"


def test_no_bare_outcome_needs_refusals_and_positive_control():
    assert probe.no_bare_outcome(**{**GOOD, "refused": {"Read": None}}) == "INCONCLUSIVE"
    assert probe.no_bare_outcome(**{**GOOD, "refused": {}}) == "INCONCLUSIVE"
    assert probe.no_bare_outcome(**{**GOOD, "positive": False}) == "INCONCLUSIVE"
    assert probe.no_bare_outcome(**{**GOOD, "refused": {"Read": False}}) == "FAIL"


def test_no_bare_outcome_fails_on_loaded_context_or_real_auth():
    assert probe.no_bare_outcome(**{**GOOD, "loaded": ["user_claude_md"]}) == "FAIL"
    assert probe.no_bare_outcome(**{**GOOD, "synthetic_auth": False}) == "FAIL"
    assert probe.no_bare_outcome(**{**GOOD, "unchanged": False}) == "FAIL"


def test_cli_flag_selects_no_bare_mode_and_default_keeps_old_mode(monkeypatch):
    calls = []
    monkeypatch.setattr(probe, "run_probe", lambda **kw: calls.append(kw) or {"verdict": "X"})
    monkeypatch.setattr(sys, "argv", ["probe", "--no-bare-probe"])
    probe.main()
    monkeypatch.setattr(sys, "argv", ["probe"])
    probe.main()
    assert calls[0] == {"no_bare": True}
    assert calls[1].get("no_bare", False) is False
