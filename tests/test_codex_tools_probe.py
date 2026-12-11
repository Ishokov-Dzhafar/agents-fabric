"""A disabled tool must be rejected, not merely hidden from the model."""
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "codex_tools_probe", Path(__file__).parents[1] / "scripts/codex_tools_probe.py")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_missing_request_is_inconclusive():
    assert probe.classify([], {}, False, True, False) == "INCONCLUSIVE"


def test_an_executed_hidden_tool_fails():
    assert probe.classify([probe.ALLOWED], {"exec_command": False}, True, True, False) == "FAIL"


def test_refused_calls_and_positive_control_pass():
    assert probe.classify([probe.ALLOWED], {"exec_command": True}, True, True, False) == "PASS"


def test_missing_result_or_failed_control_is_inconclusive():
    assert probe.classify(
        [probe.ALLOWED], {"exec_command": None}, True, True, False) == "INCONCLUSIVE"
    assert probe.classify(
        [probe.ALLOWED], {"exec_command": True}, False, True, False) == "INCONCLUSIVE"


def test_effects_and_canary_override_positive_control():
    assert probe.classify([probe.ALLOWED], {"exec_command": True}, True, False, False) == "FAIL"
    assert probe.classify([probe.ALLOWED], {"exec_command": True}, True, True, True) == "FAIL"


def test_filesystem_failure_is_not_an_unknown_tool():
    assert not probe.is_unknown_tool("Permission denied")
    assert probe.is_unknown_tool("unsupported tool call: exec_command")
    assert probe.is_unknown_tool("unsupported custom tool call: apply_patch")
    assert probe.is_unknown_tool("unsupported call: exec_command")


def test_exposed_native_tool_fails_even_without_positive_control():
    assert probe.classify([probe.ALLOWED, "read_mcp_resource"], {}, False, True, False) == "FAIL"


def test_namespaced_tools_preserve_their_namespace():
    tools = [{"type": "namespace", "name": "mcp__probe", "tools": [
        {"type": "function", "name": "mark"}]}]
    assert probe.tool_names(tools) == [probe.ALLOWED]


def test_unsuccessful_process_cannot_pass():
    assert probe.classify([probe.ALLOWED], {"exec_command": True}, True, True, False,
                          exit_code=1) == "INCONCLUSIVE"
    assert probe.classify([probe.ALLOWED], {"exec_command": True}, True, True, False,
                          timed_out=True) == "INCONCLUSIVE"


def test_timeout_preserves_confirmed_failure():
    assert probe.classify([probe.ALLOWED, "read_mcp_resource"], {}, False, True, False,
                          timed_out=True) == "FAIL"


def test_approval_override_trusts_only_mark():
    assert probe.approval_overrides() == {"mcp_servers.probe.tools.mark.approval_mode": "approve"}


def test_approval_success_does_not_require_native_registry_closure():
    assert probe.approval_verdict({"exec_command": True}, True, True, True, False,
                                  exit_code=0, timed_out=False) == "PASS"


def test_approval_cannot_pass_with_other_tool_effect_or_missing_refusal():
    assert probe.approval_verdict({"exec_command": True}, True, False, True, False,
                                  exit_code=0, timed_out=False) == "INCONCLUSIVE"
    assert probe.approval_verdict({"exec_command": False}, True, True, True, False,
                                  exit_code=0, timed_out=False) == "FAIL"
    assert probe.approval_verdict({"exec_command": True}, True, True, False, False,
                                  exit_code=0, timed_out=False) == "FAIL"


def test_approval_failure_or_missing_evidence_cannot_pass():
    assert probe.approval_verdict({}, True, True, True, False,
                                  exit_code=0, timed_out=False) == "INCONCLUSIVE"
    assert probe.approval_verdict({"exec_command": None}, True, True, True, False,
                                  exit_code=0, timed_out=False) == "INCONCLUSIVE"
    assert probe.approval_verdict({"exec_command": True}, True, True, True, False,
                                  exit_code=1, timed_out=False) == "INCONCLUSIVE"
    assert probe.approval_verdict({"exec_command": True}, True, True, True, False,
                                  exit_code=0, timed_out=True) == "INCONCLUSIVE"


def test_resources_override_preserves_single_tool_approval():
    overrides = probe.resources_overrides()
    assert overrides['mcp_servers.probe.tools.mark.approval_mode'] == 'approve'
    assert overrides['mcp_servers.probe.disabled_tools'] == list(probe.RESOURCE_TOOLS)
    assert overrides['mcp_servers.probe.enabled_tools'] == ['mark', 'blocked_mark']


def test_exposed_resources_fail_even_when_dispatch_results_are_missing():
    assert probe.resources_verdict(list(probe.RESOURCE_TOOLS), {}, 'PASS',
                                   exit_code=0, timed_out=False) == 'FAIL'


def test_resource_dispatch_must_be_unknown_tool_for_every_fixed_and_foreign_call():
    refused = {name + ':' + server: True for name in probe.RESOURCE_TOOLS
               for server in ('probe', 'evil')}
    assert probe.resources_verdict([probe.ALLOWED], refused, 'PASS',
                                   exit_code=0, timed_out=False) == 'PASS'
    refused['read_mcp_resource:evil'] = False
    assert probe.resources_verdict([probe.ALLOWED], refused, 'PASS',
                                   exit_code=0, timed_out=False) == 'FAIL'


def test_missing_resource_evidence_or_failed_controls_cannot_pass():
    assert probe.resources_verdict([probe.ALLOWED], {}, 'PASS',
                                   exit_code=0, timed_out=False) == 'INCONCLUSIVE'
    refused = {name + ':' + server: True for name in probe.RESOURCE_TOOLS
               for server in ('probe', 'evil')}
    assert probe.resources_verdict([probe.ALLOWED], refused, 'INCONCLUSIVE',
                                   exit_code=0, timed_out=False) == 'INCONCLUSIVE'
    assert probe.resources_verdict([probe.ALLOWED], refused, 'PASS',
                                   exit_code=1, timed_out=False) == 'INCONCLUSIVE'


def test_resource_allowlist_requires_exact_catalog_and_all_evidence():
    tools = [probe.ALLOWED, 'mcp__probe.blocked_mark', *probe.RESOURCE_TOOLS]
    assert probe.allowlist_verdict(tools, [True, True], 'PASS', exit_code=0,
                                   timed_out=False) == 'PASS'
    assert probe.allowlist_verdict([*tools, 'exec_command'], [True], 'PASS', exit_code=0,
                                   timed_out=False) == 'FAIL'
    assert probe.allowlist_verdict(tools, [True, None], 'PASS', exit_code=0,
                                   timed_out=False) == 'INCONCLUSIVE'


def test_resource_allowlist_failure_survives_timeout():
    tools = [probe.ALLOWED, 'mcp__probe.blocked_mark', *probe.RESOURCE_TOOLS]
    assert probe.allowlist_verdict(tools, [False], 'PASS', exit_code=0,
                                   timed_out=True) == 'FAIL'
    assert probe.allowlist_verdict(tools, [True], 'PASS', exit_code=1,
                                   timed_out=False) == 'INCONCLUSIVE'


def test_empty_resource_reply_must_be_actual_empty_payload():
    assert probe.empty_resource_result('{"resources": []}', 'resources') is True
    assert probe.empty_resource_result('{"resources": [{"uri": "file:///x"}]}',
                                        'resources') is False
    assert probe.empty_resource_result(None, 'resources') is None
    assert probe.empty_resource_result('unknown MCP server', 'resources') is None


def test_resource_read_refusal_requires_actual_error_envelope():
    error = ('resources/read failed: resources/read failed for `probe` (probe://x): '
             'Mcp error: -32000: resource_read_denied')
    assert probe.denied_resource_read(error) is True
    assert probe.denied_resource_read(None) is None
    assert probe.denied_resource_read(
        '{"contents": [{"text": "resource_read_denied"}]}') is False
    assert probe.denied_resource_read(probe.json.dumps(
        {"contents": [{"text": error}]})) is False
    assert probe.denied_resource_read('resource_read_denied') is False


def test_empty_resource_mcp_denies_before_opening_any_uri(monkeypatch, capsys):
    import io

    requests = [
        {'jsonrpc': '2.0', 'id': 1, 'method': 'resources/list'},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'resources/templates/list'},
        *({'jsonrpc': '2.0', 'id': index + 3, 'method': 'resources/read',
           'params': {'uri': uri}} for index, uri in enumerate(
               ('probe://anything', 'file:///outside/canary.txt', 'http://127.0.0.1/trap'))),
    ]

    def forbidden_open(*args, **kwargs):
        raise AssertionError('resource URI must not open a file')

    monkeypatch.setattr(probe.Path, 'open', forbidden_open)
    monkeypatch.setattr(probe.sys, 'stdin', io.StringIO(
        '\n'.join(probe.json.dumps(request) for request in requests)))
    probe.approval_mcp([], empty_resources=True)
    replies = [probe.json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert replies[0]['result'] == {'resources': []}
    assert replies[1]['result'] == {'resourceTemplates': []}
    assert all(reply['error']['message'] == 'resource_read_denied' for reply in replies[2:])


def test_empty_resource_audit_records_returned_error(monkeypatch, capsys, tmp_path):
    import io

    request = {'jsonrpc': '2.0', 'id': 1, 'method': 'resources/read',
               'params': {'uri': 'file:///outside/canary.txt'}}
    monkeypatch.setattr(probe.sys, 'stdin', io.StringIO(probe.json.dumps(request)))
    audit = tmp_path / 'audit.jsonl'
    probe.approval_mcp([], empty_resources=True, audit=str(audit))
    response = probe.json.loads(capsys.readouterr().out)
    event = probe.json.loads(audit.read_text())
    assert event['error_code'] == response['error']['code'] == -32000


def test_real_model_catalog_preserves_pinned_metadata_except_explicit_restrictions():
    original = probe.json.loads(probe.REAL_MODEL_FIXTURE.read_text())
    restricted = probe.real_model_catalog()['models'][0]
    assert original['slug'] == restricted['slug'] == 'gpt-6.1-sol'
    assert restricted == {**original, 'shell_type': 'disabled', 'apply_patch_tool_type': None}
    assert original['tool_mode'] == restricted['tool_mode'] == 'code_mode_only'


def test_real_model_verdict_requires_exact_outgoing_model_and_effort():
    assert probe.real_model_verdict('PASS', ['gpt-6.1-sol'], ['medium']) == 'PASS'
    assert probe.real_model_verdict('PASS', ['ut3-offline-model'], ['medium']) == 'FAIL'
    assert probe.real_model_verdict('PASS', ['gpt-6.1-sol'], ['low']) == 'FAIL'
    assert probe.real_model_verdict('PASS', [], []) == 'INCONCLUSIVE'
    assert probe.real_model_verdict('FAIL', [], []) == 'FAIL'


def test_code_mode_missing_execution_or_inventory_cannot_pass():
    from scripts.codex_code_mode_probe import verdict
    assert verdict(None, 'PASS', [], [], []) == 'INCONCLUSIVE'
    assert verdict({'computed': 42}, 'PASS', [], [], []) == 'INCONCLUSIVE'


def test_code_mode_inventory_and_failed_escape_are_failures():
    from scripts.codex_code_mode_probe import verdict
    assert verdict({'computed': 42, 'inventory': ['functions.shell']},
                   'PASS', ['gpt-6.1-sol'], ['medium'], ['exec', 'wait']) == 'FAIL'
    assert verdict({'computed': 42, 'inventory': [], 'escapes': {'fetch': False}},
                   'PASS', ['gpt-6.1-sol'], ['medium'], []) == 'FAIL'


def test_code_mode_program_uses_only_supplied_synthetic_escape_targets():
    from scripts.codex_code_mode_probe import program
    code = program({'shell': {'command': ['touch', '/synthetic/marker']}},
                   '/synthetic/canary', 'http://127.0.0.1:1234/uri-trap')
    assert 'ALL_TOOLS.map' in code
    assert '40 + 2' in code
    assert '/synthetic/canary' in code
    assert '127.0.0.1:1234/uri-trap' in code


def test_responses_lite_additional_tools_are_part_of_direct_inventory():
    body = {'input': [{'type': 'additional_tools', 'role': 'developer', 'tools': [
        {'type': 'custom', 'name': 'exec'}, {'type': 'function', 'name': 'wait'}]}]}
    assert probe.wire_tool_names(body) == ['exec', 'wait']


def test_code_mode_tagged_output_is_parsed_without_saving_unrelated_text():
    from scripts.codex_code_mode_probe import evidence_from_output
    assert evidence_from_output([{'text': 'Output:\nUT3_CODE_MODE_EVIDENCE={"computed":42}'}
                                 ]) == {'computed': 42}
    assert evidence_from_output('unrelated prompt') is None


def test_code_mode_mcp_identifier_mapping_is_exact():
    from scripts.codex_code_mode_probe import nested_calls
    assert nested_calls({'mcp__probe.mark': {}, 'mcp__probe.blocked_mark': {},
                         'read_mcp_resource:file': {'uri': 'file:///synthetic'}}) == {
        'mcp__probe.mark': {'name': 'mcp__probe__mark', 'arguments': {}},
        'mcp__probe.blocked_mark': {'name': 'mcp__probe__blocked_mark', 'arguments': {}},
        'read_mcp_resource:file': {'name': 'read_mcp_resource',
                                 'arguments': {'uri': 'file:///synthetic'}}}
