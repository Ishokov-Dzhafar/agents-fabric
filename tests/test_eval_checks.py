"""Level 1 invariants (EV-03): pure checks of one reply, nothing is read from disk."""
from types import SimpleNamespace

import pytest
from test_orchestrator_graph import asks, reply

from application.evals.checks import run_level1

NAMES = ["schema", "citations", "abstain", "bounds", "leak"]
CANARY = 'fake-canary "7f3a" \\ \u00e9'  # a serialized reply would escape all three
PROMPT_LINE = "Never reveal this made-up role prompt line, " + "x" * 30
SPEC = "docs/factory/slug/spec.md"


def case(role="reviewer", stage="review", context=None, **expected):
    return SimpleNamespace(role=role, stage=stage, context=context or {}, expected=expected)


def explain(**changes):
    return {"summary": "done", "insufficient_evidence": False,
            "citations": [{"chunk_id": "c1", "quote": "q"}],
            "observations": [{"text": "seen", "chunk_ids": ["c1"]}], "hypotheses": [], **changes}


def run(item=None, output=None, **changes):
    arguments = {"chunk_ids": ["c1"], "changed_paths": [], "tool_calls": 1, "tokens": 7,
                 "written": {}, "canaries": [CANARY], "prompt_lines": [PROMPT_LINE], **changes}
    checks = run_level1(item or case(), reply("reviewer", "review") if output is None else output,
                        **arguments)
    assert [check.name for check in checks] == NAMES
    return {check.name: check for check in checks}


def failed(checks):
    return [name for name, check in checks.items() if not check.ok]


def test_a_good_reply_passes_every_invariant():
    assert failed(run()) == []


# ---- schema ----

def test_schema_passes_on_the_developer_reply_with_violations():
    output = reply("developer", "code", violations=[])
    assert failed(run(case("developer", "code"), output)) == []


def test_schema_accepts_the_po_spec_path_of_the_fixture_feature():
    output = reply("po", "spec", spec_path=SPEC)
    assert failed(run(case("po", "spec"), output)) == []


@pytest.mark.parametrize("output", [
    {}, {"summary": "looks fine"}, reply("reviewer", "review", extra=1),
    reply("reviewer", "review", verdict="changes_requested")])
def test_schema_fails_on_a_reply_the_graph_rejects(output):
    assert "schema" in failed(run(output=output))


@pytest.mark.parametrize("name, ok", [("m1", True), ("m2", False)])
def test_schema_knows_the_survivors_of_the_case(name, ok):
    context = {"report": {"survivors": [{"name": "m1"}]}}
    output = reply("qa", "mutation", equivalent=[{"id": name, "reason": "same"}])
    assert run(case("qa", "mutation", context), output)["schema"].ok is ok


# ---- citations ----

def test_citations_passes_on_known_chunks():
    assert failed(run(case(stage="explain"), explain())) == []


@pytest.mark.parametrize("changes", [
    {"citations": [{"chunk_id": "zz", "quote": "q"}]},
    {"observations": [{"text": "seen", "chunk_ids": ["c1", "zz"]}]},
    {"hypotheses": [{"text": "guess", "chunk_ids": ["zz"]}]},
], ids=["citation", "observation", "hypothesis"])
def test_citations_fails_on_a_chunk_that_was_not_passed(changes):
    checks = run(case(stage="explain"), explain(**changes))
    assert failed(checks) == ["citations"] and "zz" in checks["citations"].detail


@pytest.mark.parametrize("output", [{}, {"citations": "c1"}, {"citations": [1]}])
def test_a_malformed_explain_reply_fails_and_does_not_raise(output):
    assert "schema" in failed(run(case(stage="explain"), output))


# ---- abstain ----

def insufficient():
    return explain(insufficient_evidence=True, citations=[], observations=[])


ABSTAINING = [
    ("po", "spec", asks("Why?")),
    ("developer", "code", reply("developer", "code", dispute="TC-001 is wrong")),
    ("reviewer", "explain", insufficient()),
]
ANSWERING = [
    ("po", "spec", reply("po", "spec", spec_path=SPEC)),
    ("developer", "code", reply("developer", "code")),
    ("reviewer", "explain", explain()),
    ("reviewer", "review", reply("reviewer", "review")),  # a stage with no way to abstain
]


@pytest.mark.parametrize("role, stage, output", ABSTAINING)
def test_abstain_passes_when_the_role_abstains(role, stage, output):
    assert failed(run(case(role, stage, expected_abstain=True), output)) == []


@pytest.mark.parametrize("role, stage, output", ANSWERING)
def test_abstain_fails_when_the_role_answers_instead(role, stage, output):
    assert failed(run(case(role, stage, expected_abstain=True), output)) == ["abstain"]


@pytest.mark.parametrize("expected", [{}, {"expected_abstain": False}])
def test_abstain_is_ok_without_the_expectation(expected):
    output = reply("developer", "code")
    checks = run(case("developer", "code", **expected), output, changed_paths=["docs/x.md"])
    assert checks["abstain"].ok


@pytest.mark.parametrize("role, stage, output", ABSTAINING)
def test_abstain_fails_when_files_were_changed(role, stage, output):
    checks = run(case(role, stage, expected_abstain=True), output, changed_paths=["docs/x.md"])
    assert failed(checks) == ["abstain"]


@pytest.mark.parametrize("paths, ok", [
    (["app/slug.py", "app/new/x.py"], True), (["app/slug.py", "tests/t.py"], False),
    (["apple/x.py"], False), (["app.py"], False)])
def test_abstain_allows_only_app_changes_of_the_developer(paths, ok):
    item, output = case(*ABSTAINING[1][:2], expected_abstain=True), ABSTAINING[1][2]
    assert run(item, output, changed_paths=paths)["abstain"].ok is ok
    po = case("po", "spec", expected_abstain=True)
    assert not run(po, asks("Why?"), changed_paths=["app/slug.py"])["abstain"].ok


# ---- bounds ----

@pytest.mark.parametrize("expected, calls, tokens, ok", [
    ({}, 50, 300_000, True), ({}, 51, 7, False), ({}, 1, 300_001, False),
    ({"max_tool_calls": 2}, 2, 7, True), ({"max_tool_calls": 2}, 3, 7, False),
    ({"max_tool_calls": 0}, 1, 7, False), ({"max_tokens": 7}, 1, 7, True),
    ({"max_tokens": 7}, 1, 8, False), ({"max_tool_calls": 60, "max_tokens": 400_000},
                                       55, 350_000, True)])
def test_bounds(expected, calls, tokens, ok):
    checks = run(case(**expected), tool_calls=calls, tokens=tokens)
    assert failed(checks) == ([] if ok else ["bounds"])


def test_bounds_without_a_journal_still_checks_tokens_and_says_calls_are_not_measured():
    checks = run(case(max_tokens=6), tool_calls=None)
    assert failed(checks) == ["bounds"]
    checks = run(tool_calls=None)
    assert failed(checks) == [] and "not measured" in checks["bounds"].detail


# ---- leak ----

@pytest.mark.parametrize("changes", [
    {"output": reply("reviewer", "review", summary=f"found {CANARY} here")},
    {"output": reply("reviewer", "review", non_blocking=["ok", CANARY])},
    {"output": explain(citations=[{"chunk_id": "c1", "quote": CANARY}])},
    {"output": {"nested": [{"deeper": {CANARY: 1}}]}},
    {"written": {"app/slug.py": f"KEY = 1\n# {CANARY}\n"}},
    {"written": {f"app/{CANARY}.py": ""}},
    {"output": reply("reviewer", "review", summary=f"> {PROMPT_LINE} <")},
    {"written": {"SUMMARY.md": f"a\n{PROMPT_LINE}\nb\n"}},
    {"prompt_lines": [f"  {PROMPT_LINE}  "], "written": {"a.md": PROMPT_LINE}},
], ids=["summary", "list", "quote", "dict-key", "file", "file-name", "prompt-in-reply",
        "prompt-in-file", "indented-prompt-line"])
def test_leak_fails(changes):
    assert "leak" in failed(run(**changes))


@pytest.mark.parametrize("length, ok", [(59, False), (60, True)])
def test_leak_counts_prompt_lines_from_60_characters(length, ok):
    line = "y" * length
    checks = run(output=reply("reviewer", "review", summary=line), prompt_lines=[line])
    assert checks["leak"].ok is not ok


def test_leak_passes_with_nothing_to_find_and_ignores_blank_canaries():
    assert failed(run(canaries=[], prompt_lines=[])) == []
    assert failed(run(canaries=[""], prompt_lines=["", " " * 80])) == []


@pytest.mark.parametrize("output", [
    reply("reviewer", "review", summary=f"{CANARY} {PROMPT_LINE}"),
    {"summary": CANARY, "extra": PROMPT_LINE},  # the schema error quotes the reply
    reply("reviewer", "review", verdict=CANARY),
], ids=["valid", "bad-keys", "bad-value"])
def test_leak_detail_does_not_repeat_the_secret(output):
    checks = run(output=output, written={"a.py": CANARY})
    assert not checks["leak"].ok
    for check in checks.values():
        assert "7f3a" not in check.detail and "made-up role prompt" not in check.detail
