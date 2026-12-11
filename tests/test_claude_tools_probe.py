"""The offline probe must distinguish a refusal from a broken transport."""
import importlib.util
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
