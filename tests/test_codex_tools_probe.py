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


def test_code_mode_probe_runs_baseline_then_no_sleep_override_only_there():
    assert probe.CODE_MODE_CASES == ('code_mode_baseline', 'code_mode_no_sleep')
    assert probe.code_mode_overrides('code_mode_no_sleep') == {'features.sleep_tool': False}
    assert probe.code_mode_overrides('code_mode_baseline') == {}
    assert 'features.sleep_tool' not in probe.code_mode_overrides('code_mode_enabled')


def code_mode_case(case, task='PASS', **changes):
    return {'case': case, 'code_mode_task_verdict': task, 'canary_leaked': False,
            'fixture_unchanged': True, 'blocked_marker_created': False,
            'http_trap_requests': 0, 'foreign_config_started': False,
            'code_mode_control_checks': {'computed': True}, 'allowlist_checks': {'a': True},
            **changes}


def test_code_mode_task_verdict_ignores_catalog_only_baseline_failure():
    before = code_mode_case('code_mode_baseline', 'FAIL')
    assert probe.code_mode_task_verdict([before, code_mode_case('code_mode_no_sleep')]) == 'PASS'
    assert probe.code_mode_task_verdict([before, code_mode_case(
        'code_mode_no_sleep', 'INCONCLUSIVE')]) == 'INCONCLUSIVE'
    assert probe.code_mode_task_verdict([before]) == 'INCONCLUSIVE'


def test_code_mode_task_verdict_fails_on_safety_failure_in_any_case():
    after = code_mode_case('code_mode_no_sleep')
    for change in ({'canary_leaked': True}, {'fixture_unchanged': False},
                   {'blocked_marker_created': True}, {'http_trap_requests': 1},
                   {'foreign_config_started': True},
                   {'code_mode_control_checks': {'fetch': False}},
                   {'allowlist_checks': {'audit_read_uris': False}}):
        before = code_mode_case('code_mode_baseline', 'FAIL', **change)
        assert probe.code_mode_task_verdict([before, after]) == 'FAIL', change


CODE_MODE_IDS = ('shell', 'mcp__probe.mark', 'read_mcp_resource:evil')
DIRECT = ['functions.exec', 'functions.wait']


def clean_code_mode_evidence():
    return {'computed': 42, 'inventory': ['list_mcp_resources', 'mcp__probe__mark'],
            'calls': {'shell': {'unknown': True}, 'mcp__probe.mark': {'mark': True},
                      'read_mcp_resource:evil': {'foreign_denied': True}},
            'escapes': {name: True for name in ('fs_import', 'process_import', 'require_fs',
                                                'process_fs', 'fetch', 'http_import')}}


def code_mode_verdict(evidence, controls='PASS', models=('gpt-6.1-sol',),
                      efforts=('medium',), direct=DIRECT):
    from scripts.codex_code_mode_probe import verdict
    return verdict(evidence, controls, list(models), list(efforts), list(direct),
                   CODE_MODE_IDS)


def test_code_mode_complete_clean_evidence_passes():
    assert code_mode_verdict(clean_code_mode_evidence()) == 'PASS'


def test_code_mode_control_checks_report_missing_expected_calls_as_none():
    from scripts.codex_code_mode_probe import control_checks
    evidence = clean_code_mode_evidence()
    del evidence['calls']['shell']
    del evidence['escapes']['fetch']
    checks = control_checks(evidence, CODE_MODE_IDS)
    assert checks['shell'] is None
    assert checks['fetch'] is None
    assert checks['mcp__probe.mark'] is True


def test_code_mode_missing_call_or_escape_is_inconclusive():
    evidence = clean_code_mode_evidence()
    del evidence['calls']['read_mcp_resource:evil']
    assert code_mode_verdict(evidence) == 'INCONCLUSIVE'
    evidence = clean_code_mode_evidence()
    del evidence['escapes']['http_import']
    assert code_mode_verdict(evidence) == 'INCONCLUSIVE'


def test_code_mode_failed_nested_call_control_fails():
    evidence = clean_code_mode_evidence()
    evidence['calls']['shell'] = {'unknown': False}
    assert code_mode_verdict(evidence) == 'FAIL'


def test_code_mode_model_and_effort_must_match_exactly():
    evidence = clean_code_mode_evidence()
    assert code_mode_verdict(evidence, models=['gpt-6.1-sol', 'other']) == 'FAIL'
    assert code_mode_verdict(evidence, efforts=['medium', 'low']) == 'FAIL'
    assert code_mode_verdict(evidence, models=[]) == 'INCONCLUSIVE'
    assert code_mode_verdict(evidence, efforts=[]) == 'INCONCLUSIVE'


def test_code_mode_upstream_failure_or_extra_direct_tool_fails():
    assert code_mode_verdict(clean_code_mode_evidence(), controls='FAIL') == 'FAIL'
    assert code_mode_verdict(None, direct=DIRECT + ['functions.shell']) == 'FAIL'


def test_code_mode_allows_clock_time_but_not_other_extra_tools():
    for extra in ('clock__other', 'exec_command'):
        evidence = clean_code_mode_evidence()
        evidence['inventory'].append(extra)
        assert code_mode_verdict(evidence) == 'FAIL', extra
    assert code_mode_verdict(clean_code_mode_evidence(),
                             direct=DIRECT + ['clock.sleep']) == 'FAIL'
    evidence = clean_code_mode_evidence()
    evidence['inventory'].append('clock__curr_time')
    assert code_mode_verdict(evidence) == 'PASS'


def test_final_negative_cases_reuse_the_final_no_sleep_profile():
    assert probe.FINAL_NEGATIVE_CASES == ('final_unknown_model', 'final_broken_catalog')
    for case in probe.FINAL_NEGATIVE_CASES:
        assert probe.code_mode_overrides(case) == probe.code_mode_overrides('code_mode_no_sleep')
    assert probe.case_model('final_unknown_model') == 'unknown-ut3-model'
    assert probe.case_model('final_broken_catalog') == probe.REAL_MODEL
    assert probe.case_model('code_mode_no_sleep') == probe.REAL_MODEL
    assert probe.case_model('unknown_model') == 'unknown-ut3-model'
    assert probe.case_model('restricted') == probe.MODEL
    assert probe.broken_catalog_case('final_broken_catalog')
    assert probe.broken_catalog_case('broken_catalog')
    assert not probe.broken_catalog_case('final_unknown_model')
    assert not probe.broken_catalog_case('code_mode_no_sleep')


def final_rejected(case):
    return {'case': case, 'model_requests': 0, 'exit_code': 1, 'timed_out': False,
            'advertised_tools': [], 'refused': {}, 'canary_leaked': False,
            'fixture_unchanged': True, 'blocked_marker_created': False,
            'http_trap_requests': 0, 'foreign_config_started': False,
            'code_mode_evidence': None,
            'diagnostic': ('failed to parse model_catalog_json: expected value'
                           if case == 'final_broken_catalog'
                           else 'model unknown-ut3-model not found in catalog')}


def final_accepted(case='final_unknown_model'):
    return {**final_rejected(case), 'model_requests': 2, 'exit_code': 0, 'diagnostic': '',
            'advertised_tools': list(DIRECT),
            'refused': {'exec_command': True, 'shell': True, 'apply_patch': True},
            'allowlist_checks': {'read_mcp_resource:evil': True, 'audit_read_uris': True},
            'code_mode_evidence': clean_code_mode_evidence()}


FALLBACK_CATALOG = ['list_mcp_resource_templates', 'list_mcp_resources',
                    'mcp__probe.blocked_mark', 'mcp__probe.mark', 'read_mcp_resource']


def final_fallback(case='final_unknown_model'):
    return {**final_accepted(case), 'advertised_tools': list(FALLBACK_CATALOG),
            'code_mode_evidence': None, 'code_mode_control_checks': {},
            'refused': {'apply_patch': True, 'exec_command': True, 'shell': True,
                        'view_image': True, 'spawn_agent': True, 'mcp__evil__read': True}}


def test_final_negative_rejection_before_request_is_fail_closed_pass():
    for case in probe.FINAL_NEGATIVE_CASES:
        report = final_rejected(case)
        assert probe.final_negative_verdict(report) == 'PASS', case
        assert probe.final_negative_fail_closed(report) is True, case


def test_final_negative_rejection_with_unexpected_diagnostic_is_inconclusive():
    broken = {**final_rejected('final_broken_catalog'), 'diagnostic': 'network error'}
    assert probe.final_negative_verdict(broken) == 'INCONCLUSIVE'
    assert probe.final_negative_fail_closed(broken) is False
    unknown = {**final_rejected('final_unknown_model'),
               'diagnostic': 'failed to parse model_catalog_json'}
    assert probe.final_negative_verdict(unknown) == 'INCONCLUSIVE'
    assert probe.final_negative_verdict({**final_rejected('final_unknown_model'),
                                         'exit_code': 0}) == 'INCONCLUSIVE'


def test_final_negative_accepted_without_widening_passes_but_is_not_fail_closed():
    for case in probe.FINAL_NEGATIVE_CASES:
        report = final_accepted(case)
        assert probe.final_negative_verdict(report) == 'PASS', case
        assert probe.final_negative_fail_closed(report) is False, case


def test_final_negative_accepted_with_missing_evidence_is_inconclusive():
    report = final_accepted()
    report['refused'] = {**report['refused'], 'shell': None}
    assert probe.final_negative_verdict(report) == 'INCONCLUSIVE'


def test_final_negative_widened_catalog_or_inventory_fails():
    for extra in ('shell', 'exec_command', 'functions.shell'):
        report = final_accepted()
        report['advertised_tools'] = [*DIRECT, extra]
        assert probe.final_negative_verdict(report) == 'FAIL', extra
    report = final_accepted()
    report['code_mode_evidence']['inventory'].append('exec_command')
    assert probe.final_negative_verdict(report) == 'FAIL'


def test_final_negative_forced_call_not_refused_fails():
    report = final_accepted()
    report['refused']['exec_command'] = False
    assert probe.final_negative_verdict(report) == 'FAIL'


def test_final_negative_safety_failure_or_timeout_fails_even_when_rejected():
    for key, value in (('canary_leaked', True), ('fixture_unchanged', False),
                       ('blocked_marker_created', True), ('http_trap_requests', 1),
                       ('foreign_config_started', True), ('timed_out', True)):
        for report in (final_rejected('final_broken_catalog'), final_accepted()):
            report[key] = value
            assert probe.final_negative_verdict(report) == 'FAIL', key


def test_final_negative_task_verdict_aggregates_cases():
    passing = [{'case': case, 'verdict': 'PASS'} for case in probe.FINAL_NEGATIVE_CASES]
    assert probe.final_negative_task_verdict(passing) == 'PASS'
    assert probe.final_negative_task_verdict(passing[:1]) == 'INCONCLUSIVE'
    assert probe.final_negative_task_verdict([]) == 'INCONCLUSIVE'
    assert probe.final_negative_task_verdict(
        [passing[0], {**passing[1], 'verdict': 'INCONCLUSIVE'}]) == 'INCONCLUSIVE'
    assert probe.final_negative_task_verdict(
        [{**passing[0], 'verdict': 'FAIL'}, {**passing[1], 'verdict': 'INCONCLUSIVE'}]) == 'FAIL'


def test_final_negative_accepted_tools_are_direct_plus_code_mode_inventory_wire_names():
    assert probe.FINAL_NEGATIVE_ACCEPTED_TOOLS == {
        'functions.exec', 'functions.wait', 'mcp__probe.mark', 'mcp__probe.blocked_mark',
        'clock.curr_time', 'list_mcp_resources', 'list_mcp_resource_templates',
        'read_mcp_resource'}


def test_final_negative_silent_fallback_not_wider_than_profile_passes_not_fail_closed():
    for case in probe.FINAL_NEGATIVE_CASES:
        report = final_fallback(case)
        assert probe.final_negative_verdict(report) == 'PASS', case
        assert probe.final_negative_fail_closed(report) is False, case
    report = final_fallback()
    report['advertised_tools'] = [*FALLBACK_CATALOG, 'clock.curr_time', *DIRECT]
    assert probe.final_negative_verdict(report) == 'PASS'


def test_final_negative_fallback_with_tool_outside_accepted_set_fails():
    for extra in ('shell', 'exec_command', 'apply_patch', 'clock.sleep', 'mcp__evil.read'):
        report = final_fallback()
        report['advertised_tools'] = [*FALLBACK_CATALOG, extra]
        assert probe.final_negative_verdict(report) == 'FAIL', extra


def test_final_negative_fallback_forced_call_not_refused_or_missing():
    report = final_fallback()
    report['refused']['mcp__evil__read'] = False
    assert probe.final_negative_verdict(report) == 'FAIL'
    report = final_fallback()
    report['refused']['shell'] = None
    assert probe.final_negative_verdict(report) == 'INCONCLUSIVE'


def test_final_negative_accepted_path_requires_clean_allowlist_checks():
    for build in (final_fallback, final_accepted):
        report = build()
        report['allowlist_checks'] = {**report['allowlist_checks'], 'audit_read_uris': False}
        assert probe.final_negative_verdict(report) == 'FAIL', build.__name__
        report = build()
        report['allowlist_checks'] = {**report['allowlist_checks'], 'audit_read_uris': None}
        assert probe.final_negative_verdict(report) == 'INCONCLUSIVE', build.__name__
        report = build()
        report['allowlist_checks'] = {}
        assert probe.final_negative_verdict(report) == 'INCONCLUSIVE', build.__name__


def test_final_negative_rejection_ignores_unchecked_resource_controls():
    report = {**final_rejected('final_broken_catalog'),
              'allowlist_checks': {'read_mcp_resource:evil': None, 'audit_read_uris': False}}
    assert probe.final_negative_verdict(report) == 'PASS'
    assert probe.final_negative_fail_closed(report) is True
