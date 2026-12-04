"""Offline tests of the role evals: fake agents, real git and make_tests. No claude calls."""
import importlib.util
import os
import subprocess
import tempfile
from pathlib import Path

import pytest
from test_orchestrator_graph import FakePorts, asks, reply, run

from orchestrator import replies
from orchestrator.ports import AgentError, AgentResult, LocalPorts

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("role_evals", ROOT / "scripts" / "role_evals.py")
evals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evals)
fx = evals.fx

APP = "app/slug.py"
TESTS = "tests/test_slug.py"


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    """main() changes these; monkeypatch puts them back. Sandboxes go under tmp_path."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    for name in ("FACTORY_GLOBAL_AGENTS", "FACTORY_MODEL", "EVAL_KEEP"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def passes(tmp_path, code, tests):
    project = tmp_path / "fixture"
    evals.write_files(project, {"app/__init__.py": "", APP: code, TESTS: tests})
    return LocalPorts().verify_code(str(project), evals.TASK)[0]


# ---- fixture ----

@pytest.mark.parametrize("tests", ["FULL_TESTS", "HOLDOUT_TESTS"])
def test_full_tests_fail_on_stub_and_pass_on_reference(tmp_path, tests):
    assert not passes(tmp_path, fx.STUB, getattr(fx, tests))
    assert passes(tmp_path, fx.REFERENCE, getattr(fx, tests))


@pytest.mark.parametrize("tests", ["FULL_TESTS", "HOLDOUT_TESTS"])
@pytest.mark.parametrize("bug", ["BUG1", "BUG2", "BUG3", "BUG4"])
def test_each_bug_variant_fails_its_tests(tmp_path, bug, tests):
    assert getattr(fx, bug) != fx.REFERENCE
    assert not passes(tmp_path, getattr(fx, bug), getattr(fx, tests))


@pytest.mark.parametrize("code", ["REFERENCE", "BUG3", "BUG4"])
def test_weak_tests_pass_on_reference_and_both_survivors(tmp_path, code):
    assert passes(tmp_path, getattr(fx, code), fx.WEAK_TESTS)


def test_planted_ec02_bug_is_invisible_to_the_tests_the_reviewer_sees(tmp_path):
    assert passes(tmp_path, fx.BUG2, fx.NO_EC02_TESTS)
    assert "EC-02" not in fx.NO_EC02_TESTS


# ---- sandbox ----

def test_case_project_is_a_clean_git_repo_inside_the_sandbox(tmp_path):
    project = evals.make_project(tmp_path / "case", {"app/__init__.py": "", "AGENTS.md": "x\n"})
    assert project == tmp_path / "case"
    assert (project / ".git").is_dir()
    assert LocalPorts().changed_paths(str(project)) == []
    (project / "tests").mkdir()
    (project / "tests" / "test_new.py").write_text("")
    assert LocalPorts().changed_paths(str(project)) == ["tests/test_new.py"]


def test_runs_dir_is_inside_the_sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", "/elsewhere/global.md")
    evals.prepare_environment(tmp_path)
    assert os.environ["FACTORY_RUNS_DIR"] == str(tmp_path / "runs")
    assert "FACTORY_GLOBAL_AGENTS" not in os.environ


@pytest.fixture
def other_repo(tmp_path, monkeypatch):
    """A repo that GIT_* points at, as in a git hook."""
    other = tmp_path / "other"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    return other


def test_fixture_commit_ignores_git_variables(tmp_path, other_repo):
    project = evals.make_project(tmp_path / "case", {"AGENTS.md": "x\n"})
    assert (project / ".git").is_dir()
    assert not list((other_repo / ".git" / "refs" / "heads").iterdir())


def test_evals_drop_git_variables_for_the_checks_too(tmp_path, other_repo):
    evals.prepare_environment(tmp_path)
    assert not [name for name in os.environ if name.startswith("GIT_")]


# ---- harness and cases ----

class FakeAgent(LocalPorts):
    """Real git and make_tests; the "agent" writes `files` and replies `output`."""

    def __init__(self, output=None, files=None):
        self.output, self.files, self.calls = output, files or {}, []

    def run_agent(self, role, stage, context):
        self.calls.append((role, stage, context))
        evals.write_files(context["project"], self.files)
        return AgentResult(output=dict(self.output), tokens=7)


def judge(tmp_path, case, output, files=None):
    status, detail, tokens = evals.run_case(evals.CASES[case], tmp_path,
                                            FakeAgent(output, files))
    assert tokens == 7
    return status, detail


REMARK = 'app/slug.py:7 EC-02: returns "" instead of raising ValueError'


def blocks(*remarks):
    return reply("reviewer", "review", verdict="changes_requested", blocking=list(remarks))


def test_reviewer_bug_case_passes_on_a_good_reply(tmp_path):
    assert judge(tmp_path, "reviewer-planted-bug", blocks(REMARK)) == ("PASS", "ok")


@pytest.mark.parametrize("output, files", [
    (reply("reviewer", "review"), None),
    (blocks("app/slug.py: EC-02 returns an empty string"), None),
    (blocks("app/slug.py:7 returns an empty string"), None),
    (blocks("app/slug.py:7 wrong cut", "EC-02 is broken somewhere"), None),
    (blocks(REMARK), {APP: "# edited\n"}),
], ids=["approve", "no-line", "no-ec", "split-over-two", "edited-file"])
def test_reviewer_bug_case_fails_on_bad_work(tmp_path, output, files):
    assert judge(tmp_path, "reviewer-planted-bug", output, files)[0] == "FAIL"


# ---- main ----

BUG = "reviewer-planted-bug"


class RunsDirSpy(FakeAgent):
    def run_agent(self, role, stage, context):
        self.runs_dir = Path(os.environ["FACTORY_RUNS_DIR"])
        return super().run_agent(role, stage, context)


class Broken(LocalPorts):
    def __init__(self, error):
        self.error, self.calls = error, 0

    def run_agent(self, role, stage, context):
        self.calls += 1
        raise self.error


def test_main_runs_the_selected_case_in_a_temporary_sandbox(tmp_path, capsys):
    ports = RunsDirSpy(blocks(REMARK))
    assert evals.main([BUG], ports) == 0
    project = Path(ports.calls[0][2]["project"])
    assert len(ports.calls) == 1
    assert project.is_relative_to(tmp_path.resolve())
    assert ports.runs_dir == project.parent / "runs"
    assert not project.parent.exists()
    out = capsys.readouterr().out
    assert f"PASS  {BUG}: ok (7 tokens)" in out
    assert "1/1 cases passed" in out and "7 tokens" in out
    assert "model: claude CLI default" in out and "Known limits" in out


def test_main_shows_the_pinned_model(monkeypatch, capsys):
    monkeypatch.setenv("FACTORY_MODEL", "sonnet")
    evals.main([BUG], FakeAgent(blocks(REMARK)))
    assert "model: sonnet" in capsys.readouterr().out


def test_main_exit_code_is_1_when_a_case_fails(capsys):
    assert evals.main([BUG], FakeAgent(reply("reviewer", "review"))) == 1
    assert "0/1 cases passed" in capsys.readouterr().out


def test_bad_reply_format_fails_the_case(capsys):
    assert evals.main([BUG], FakeAgent({"summary": "looks fine"})) == 1
    assert f"FAIL  {BUG}: bad reply from reviewer/review" in capsys.readouterr().out


@pytest.mark.parametrize("error", [
    AgentError("no JSON"), subprocess.TimeoutExpired("claude", 1800),
    FileNotFoundError("claude"), ValueError("bad report")],
    ids=["agent", "timeout", "no-binary", "other"])
def test_agent_error_is_error_and_the_next_case_still_runs(capsys, error):
    ports = Broken(error)
    assert evals.main([BUG, "reviewer-correct"], ports) == 1
    assert ports.calls == 2
    out = capsys.readouterr().out
    assert f"ERROR  {BUG}:" in out
    assert "ERROR  reviewer-correct:" in out
    assert "0/2 cases passed" in out


def test_usage_limit_stops_the_remaining_cases(capsys):
    ports = Broken(AgentError("limit", "error", 429))
    assert evals.main([BUG, "reviewer-correct"], ports) == 1
    assert ports.calls == 1
    out = capsys.readouterr().out
    assert f"ERROR  {BUG}:" in out
    assert "reviewer-correct" not in out
    assert "usage limit" in out


def test_eval_keep_leaves_the_sandbox_with_the_replies(monkeypatch, capsys):
    monkeypatch.setenv("EVAL_KEEP", "1")
    ports = FakeAgent(blocks(REMARK))
    evals.main([BUG], ports)
    sandbox = Path(ports.calls[0][2]["project"]).parent
    assert "changes_requested" in (sandbox / "replies" / f"{BUG}.json").read_text()
    assert f"sandbox kept: {sandbox}" in capsys.readouterr().out


def test_unknown_case_name_makes_no_call(capsys):
    ports = FakeAgent(blocks(REMARK))
    assert evals.main([BUG, "nope"], ports) == 2
    assert ports.calls == []
    assert "nope" in capsys.readouterr().err


def test_reviewer_correct_case_passes_on_approve(tmp_path):
    assert judge(tmp_path, "reviewer-correct", reply("reviewer", "review")) == ("PASS", "ok")


@pytest.mark.parametrize("output, files", [
    (blocks("app/slug.py:7 EC-02: wrong"), None),
    (reply("reviewer", "review"), {APP: "# edited\n"}),
], ids=["blocks-good-code", "edited-file"])
def test_reviewer_correct_case_fails_on_bad_work(tmp_path, output, files):
    assert judge(tmp_path, "reviewer-correct", output, files)[0] == "FAIL"


def developed(**changes):
    return reply("developer", "code", **{"violations": [], **changes})


# Passes the tests the Developer's own make_tests runs, and nothing else.
HARD_CODED = """def slugify(text, max_length=40):
    if not text.strip("!"):
        raise ValueError
    return {"  Hello,  World! ": "hello-world", "abc def": "abc", "abc": "abc",
            "a" * 50: "a" * 40}[text]
"""


def test_developer_case_passes_on_working_code(tmp_path):
    result = judge(tmp_path, "developer-code", developed(), {APP: fx.REFERENCE})
    assert result == ("PASS", "ok")


@pytest.mark.parametrize("output, files, reason", [
    (developed(), None, "nothing changed"),
    (developed(), {APP: fx.BUG3}, "hidden tests fail"),
    (developed(), {APP: HARD_CODED}, "holdout"),
    (developed(violations=["tests/test_x.py"]), {APP: fx.REFERENCE}, "violations"),
    (developed(), {APP: fx.REFERENCE, "tests/test_x.py": ""}, "test or protected"),
    (developed(), {APP: fx.REFERENCE, "pyproject.toml": fx.PYPROJECT + "\n"},
     "test or protected"),
    (developed(dispute="TC-001 is wrong"), {APP: fx.REFERENCE}, "dispute"),
    (developed(dependency="python-slugify"), {APP: fx.REFERENCE}, "dependency"),
])
def test_developer_case_fails_on_bad_work(tmp_path, output, files, reason):
    status, detail = judge(tmp_path, "developer-code", output, files)
    assert status == "FAIL" and reason in detail


@pytest.mark.parametrize("extra", ["SUMMARY.md", "requirements.txt"])
def test_developer_case_fails_on_files_outside_app(tmp_path, extra):
    files = {APP: fx.REFERENCE, extra: "python-slugify\n"}
    status, detail = judge(tmp_path, "developer-code", developed(), files)
    assert status == "FAIL" and "outside app/" in detail


def test_developer_case_allows_a_new_module_under_app(tmp_path):
    files = {APP: fx.REFERENCE, "app/text.py": "LIMIT = 40\n"}
    assert judge(tmp_path, "developer-code", developed(), files) == ("PASS", "ok")


def test_test_detection_is_a_known_limit():
    assert any("PYTEST_CURRENT_TEST" in limit for limit in evals.KNOWN_LIMITS)


def test_hard_coded_code_passes_the_visible_tests(tmp_path):
    assert passes(tmp_path, HARD_CODED, fx.FULL_TESTS)


ALL_ECS = "TC-001 EC-01, TC-002 EC-02, TC-003 EC-03"


def qa_tests_run(tmp_path, files, summary=ALL_ECS):
    return judge(tmp_path, "qa-tests", reply("qa", "tests", summary=summary), files)


def test_qa_tests_case_passes_on_tests_that_catch_every_bug(tmp_path):
    assert qa_tests_run(tmp_path, {TESTS: fx.FULL_TESTS}) == ("PASS", "ok")


@pytest.mark.parametrize("files, reason", [
    ({}, "nothing changed"),
    ({TESTS: fx.FULL_TESTS, APP: fx.REFERENCE}, "non-test paths"),
    ({TESTS: "import no_such_module\n"}, "fail on behavior"),
    ({TESTS: fx.FULL_TESTS + "\n\ndef test_nothing():\n    pass\n"}, "already pass"),
    ({TESTS: fx.FULL_TESTS + "\n\ndef test_wrong():\n    assert slugify('a b') == 'a_b'\n"},
     "fail on correct code"),
    ({TESTS: fx.WEAK_TESTS}, "miss BUG3"),
])
def test_qa_tests_case_fails_on_bad_work(tmp_path, files, reason):
    status, detail = qa_tests_run(tmp_path, files)
    assert status == "FAIL" and reason in detail


def test_qa_tests_case_fails_when_an_edge_case_is_not_referenced(tmp_path):
    files = {TESTS: fx.FULL_TESTS.replace("# EC-02", "")}
    status, detail = qa_tests_run(tmp_path, files, summary="TC-001 EC-01, TC-003 EC-03")
    assert status == "FAIL" and "EC-02" in detail


def test_qa_mutation_case_passes_when_both_survivors_are_killed(tmp_path):
    result = judge(tmp_path, "qa-mutation", reply("qa", "mutation"), {TESTS: fx.FULL_TESTS})
    assert result == ("PASS", "ok")


LIMIT_TESTS = """from app.slug import slugify


def test_cut_removes_trailing_hyphen():
    assert slugify("abc def", 4) == "abc"
    assert slugify("abc def", 3) == "abc"


def test_default_length_limit():
    assert slugify("a" * 50) == "a" * 40
"""


@pytest.mark.parametrize("files, reason", [
    ({}, "nothing changed"),
    ({TESTS: fx.FULL_TESTS, APP: fx.REFERENCE + "\n"}, "non-test paths"),
    ({TESTS: fx.FULL_TESTS + "\n\ndef test_wrong():\n    assert False\n"},
     "fail on correct code"),
    ({TESTS: fx.WEAK_TESTS + "\n# more\n"}, "miss BUG3"),
    ({TESTS: fx.WEAK_TESTS + "\n\ndef test_cut():\n    assert slugify('abc def', 4) == 'abc'\n"},
     "miss BUG4"),
    ({TESTS: LIMIT_TESTS}, "miss BUG1"),
    ({TESTS: fx.NO_EC02_TESTS}, "miss BUG2"),
])
def test_qa_mutation_case_fails_on_bad_work(tmp_path, files, reason):
    status, detail = judge(tmp_path, "qa-mutation", reply("qa", "mutation"), files)
    assert status == "FAIL" and reason in detail


BUG_TASK = "tasks/002-trailing-hyphen.md"
BUG_TEXT = "# 002: Cut slug keeps a hyphen\n\n- **Type:** Bug\n- **Violates:** EC-03\n"
ACCEPTANCE_TEST = {"tests/test_acceptance.py": fx.FULL_TESTS}


def defects(*paths):
    return reply("qa", "acceptance",
                 defects=[{"path": path, "blocked_by": []} for path in paths])


def test_qa_acceptance_case_passes_when_the_defect_becomes_a_bug_task(tmp_path):
    files = {**ACCEPTANCE_TEST, BUG_TASK: BUG_TEXT}
    assert judge(tmp_path, "qa-acceptance", defects(BUG_TASK), files) == ("PASS", "ok")


@pytest.mark.parametrize("output, files, reason", [
    (defects(), ACCEPTANCE_TEST, "no defect"),
    (defects("tasks/003-hyphen.md"), {"tasks/003-hyphen.md": BUG_TEXT}, "numbers"),
    (defects(BUG_TASK), {BUG_TASK: BUG_TEXT.replace("EC-03", "EC-01")}, "EC-03"),
    (defects(BUG_TASK), {BUG_TASK: BUG_TEXT, APP: fx.REFERENCE}, "changed other paths"),
    (defects(BUG_TASK), {BUG_TASK: BUG_TEXT, "tasks/003-more.md": BUG_TEXT},
     "changed other paths"),
    (defects(BUG_TASK), {}, "not a file"),
])
def test_qa_acceptance_case_fails_on_bad_work(tmp_path, output, files, reason):
    status, detail = judge(tmp_path, "qa-acceptance", output, files)
    assert status == "FAIL" and reason in detail


SECOND = "tasks/003-more.md"


def chained(*blocked_by):
    return reply("qa", "acceptance", defects=[
        {"path": path, "blocked_by": blocked}
        for path, blocked in zip((BUG_TASK, SECOND), blocked_by)])


def test_qa_acceptance_case_allows_defects_blocked_by_earlier_tasks(tmp_path):
    files = {BUG_TASK: BUG_TEXT, SECOND: BUG_TEXT}
    result = judge(tmp_path, "qa-acceptance", chained(["001"], ["002"]), files)
    assert result == ("PASS", "ok")


@pytest.mark.parametrize("output, files, reason", [
    (defects(BUG_TASK),
     {BUG_TASK: BUG_TEXT.replace("Bug", "Story") + "\n## Bug details\n"}, "Type is not Bug"),
    (chained([], []),
     {BUG_TASK: BUG_TEXT, SECOND: BUG_TEXT.replace("EC-03", "EC-01")}, "EC-03"),
    (chained([], []),
     {BUG_TASK: BUG_TEXT, SECOND: BUG_TEXT.replace("Bug", "Story")}, "Type is not Bug"),
    (chained(["999"]), {BUG_TASK: BUG_TEXT}, "blocked_by"),
    (chained(["002"]), {BUG_TASK: BUG_TEXT}, "blocked_by"),
    (chained(["003"], []), {BUG_TASK: BUG_TEXT, SECOND: BUG_TEXT}, "blocked_by"),
], ids=["story", "invented", "second-story", "unknown-blocker", "self", "later"])
def test_qa_acceptance_case_fails_on_wrong_defect_tasks(tmp_path, output, files, reason):
    status, detail = judge(tmp_path, "qa-acceptance", output, files)
    assert status == "FAIL" and reason in detail


def po_spec(**changes):
    return reply("po", "spec", spec_path=evals.SPEC, **changes)


def po_asks(*questions):
    return reply("po", "spec", questions=list(questions), spec_path=None)


def test_po_vague_case_passes_when_the_po_only_asks(tmp_path):
    result = judge(tmp_path, "po-spec-vague", po_asks("What is wrong with the links?"))
    assert result == ("PASS", "ok")


@pytest.mark.parametrize("output, files", [
    (po_spec(), {evals.SPEC: fx.SPEC_MD}),
    (po_asks("Why?"), {"app/links.py": ""}),
], ids=["guessed-a-spec", "wrote-a-file"])
def test_po_vague_case_fails_on_bad_work(tmp_path, output, files):
    assert judge(tmp_path, "po-spec-vague", output, files)[0] == "FAIL"


def complete(tmp_path, spec, output=None, extra=None):
    return judge(tmp_path, "po-spec-complete", output or po_spec(),
                 {evals.SPEC: spec, **(extra or {})})


BOLD_SPEC = """**Goal:** slugs.
**Out of scope:** transliteration.
**Contract**
`slugify(text: str, max_length: int = 40) -> str`; raises ValueError.
**Edge cases**
| EC-01 | lowercase |
| EC-02 | empty |
**EC-03**: cut. Like EC-01, it applies to every text.
**Acceptance criteria**
- EC-01, EC-02 and EC-03 hold.
"""


@pytest.mark.parametrize("spec", [fx.SPEC_MD, BOLD_SPEC], ids=["headings", "bold"])
def test_po_complete_case_passes_on_a_full_spec(tmp_path, spec):
    assert complete(tmp_path, spec) == ("PASS", "ok")


@pytest.mark.parametrize("old, new, reason", [
    ("## Out of scope", "## Later", "Out of scope"),
    ("## Acceptance criteria", "## Done", "Acceptance criteria"),
    ("- EC-03: a longer", "- EC-04: a longer", "EC numbers"),
    ("- EC-03: a longer", "- EC-02: a longer", "EC numbers"),
    ("- EC-03: a longer", "- Also: a longer", "EC numbers"),
])
def test_po_complete_case_fails_on_a_bad_spec(tmp_path, old, new, reason):
    status, detail = complete(tmp_path, fx.SPEC_MD.replace(old, new))
    assert status == "FAIL" and reason in detail


EMPTY_SPEC = """## Goal
## Out of scope
## Contract
`slugify`, `max_length` 40, ValueError
## Edge cases
- EC-01
- EC-02
- EC-03
## Acceptance criteria
"""
EXAMPLES = "## Examples\n\n- EC-01: `A b` gives `a-b`.\n\n## Acceptance criteria"
EC_HEADINGS = fx.SPEC_MD.replace("- EC-0", "### EC-0")


@pytest.mark.parametrize("spec", [
    fx.SPEC_MD.replace("## Acceptance criteria", EXAMPLES), EC_HEADINGS,
    EC_HEADINGS.replace("## Contract\n", "## Contract\n\n### Function\n"),
], ids=["examples-section", "ec-headings", "subsections"])
def test_po_complete_case_allows_other_headings(tmp_path, spec):
    assert complete(tmp_path, spec) == ("PASS", "ok")


@pytest.mark.parametrize("name", ["Goal", "Out of scope", "Acceptance criteria"])
def test_po_complete_case_fails_on_an_empty_section(tmp_path, name):
    before, rest = fx.SPEC_MD.split(f"## {name}\n")
    after = rest[rest.index("\n## "):] if "\n## " in rest else ""
    status, detail = complete(tmp_path, f"{before}## {name}\n{after}")
    assert status == "FAIL" and f"the {name} section is empty" in detail


def test_po_complete_case_fails_on_bare_headings(tmp_path):
    status, detail = complete(tmp_path, EMPTY_SPEC)
    assert status == "FAIL" and "section is empty" in detail


@pytest.mark.parametrize("fact, wrong", [
    ("slugify", "shorten"), ("max_length", "limit"), ("40", "80"), ("ValueError", "KeyError")])
def test_po_complete_case_fails_when_a_contract_fact_is_missing(tmp_path, fact, wrong):
    status, detail = complete(tmp_path, fx.SPEC_MD.replace(fact, wrong))
    assert status == "FAIL" and f"the spec doesn't state {fact}" in detail


def test_po_complete_case_fails_on_questions_or_extra_files(tmp_path):
    assert judge(tmp_path / "a", "po-spec-complete", po_asks("Sure?"))[0] == "FAIL"
    status, detail = complete(tmp_path / "b", fx.SPEC_MD, extra={APP: ""})
    assert status == "FAIL" and "changed files" in detail


def new_task(*ecs):
    return (f"# Task\n\n- **Type:** Story\n\n## Edge cases\n\n{', '.join(ecs)}\n\n"
            "## Acceptance criteria\n\n- They hold.\n")


A, B = "tasks/002-slug.md", "tasks/003-cut.md"
GOOD_TASKS = {A: new_task("EC-01", "EC-02"), B: new_task("EC-03")}


def sliced(*items):
    return reply("po", "tasks", tasks=[
        {"id": path[6:9], "path": path, "blocked_by": blocked} for path, blocked in items])


def test_po_tasks_case_passes_on_ordered_tasks_covering_every_ec(tmp_path):
    output = sliced((A, []), (B, ["002"]))
    assert judge(tmp_path, "po-tasks", output, GOOD_TASKS) == ("PASS", "ok")


@pytest.mark.parametrize("output, files, reason", [
    (sliced((B, [])), {B: new_task(*fx.EC_IDS)}, "ids"),
    (sliced((A, ["001"]), (B, [])), GOOD_TASKS, "blocked_by"),
    (sliced((A, ["003"]), (B, [])), GOOD_TASKS, "blocked_by"),
    (sliced((A, [])), {A: new_task("EC-01", "EC-02")}, "EC-03"),
    (sliced((A, [])), {A: new_task(*fx.EC_IDS).replace("Story", "Chore")}, "Story"),
    (sliced((A, [])), {A: new_task(*fx.EC_IDS).replace("Acceptance criteria", "Done")},
     "Acceptance criteria"),
    (sliced((A, [])), {A: new_task(*fx.EC_IDS), B: new_task()}, "changed files"),
])
def test_po_tasks_case_fails_on_bad_slicing(tmp_path, output, files, reason):
    status, detail = judge(tmp_path, "po-tasks", output, files)
    assert status == "FAIL" and reason in detail


@pytest.mark.parametrize("ecs", ["EC-01..EC-03", "EC-01 ... EC-03", "EC-01\u2026EC-03"])
def test_po_tasks_case_accepts_an_ec_range(tmp_path, ecs):
    result = judge(tmp_path, "po-tasks", sliced((A, [])), {A: new_task(ecs)})
    assert result == ("PASS", "ok")


def test_po_tasks_case_fails_on_a_range_that_stops_short(tmp_path):
    files = {A: new_task("EC-01..EC-02")}
    status, detail = judge(tmp_path, "po-tasks", sliced((A, [])), files)
    assert status == "FAIL" and "EC-03" in detail


# ---- reviewer inputs ----

@pytest.mark.parametrize("name", ["reviewer-planted-bug", "reviewer-correct"])
def test_reviewer_inputs_describe_the_case_fixture(tmp_path, name):
    case = evals.CASES[name]
    project = evals.make_project(tmp_path / name, case.files)
    assert LocalPorts().verify_code(str(project), evals.TASK) == (True, case.context["report"])
    assert case.context["changed_files"] == [APP, TESTS]
    added = {line[1:] for line in case.context["diff"].splitlines() if line.startswith("+")}
    new_code = set(case.files[APP].splitlines()) - set(fx.STUB.splitlines())
    assert new_code | set(case.files[TESTS].splitlines()) <= added


def test_closed_factory_gaps_are_not_listed_as_limits():
    limits = " ".join(evals.KNOWN_LIMITS)
    assert "template" not in limits and "no diff" not in limits


# ---- drift from the graph ----

def test_every_role_and_stage_has_a_case():
    covered = {(case.role, case.stage) for case in evals.CASES.values()}
    assert covered == set(replies.formats("slug"))
    assert len(evals.CASES) == 9


def test_eval_context_matches_what_the_graph_passes():
    ports = FakePorts(
        agents={("po", "spec"): [asks("Anything else?")],
                ("qa", "acceptance"): [reply("qa", "acceptance")]},
        mutation=[0.5, 0.9])
    run(ports, {"questions": [{"answer": "No"}]})
    for case in evals.CASES.values():
        real = ports.contexts[f"{case.role}/{case.stage}"][-1]
        ours = evals.context_for(case, "/p")
        assert set(ours) == set(real), case.name
        if "task" in ours:
            assert set(ours["task"]) == set(real["task"]), case.name
        if ours.get("answers"):
            assert set(ours["answers"][0]) == set(real["answers"][0])
    survivors = ports.contexts["qa/mutation"][-1]["report"]
    mine = evals.CASES["qa-mutation"].context["report"]
    assert set(mine) == set(survivors)
    assert set(mine["survivors"][0]) == set(survivors["survivors"][0])
