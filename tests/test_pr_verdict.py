"""The Reviewer verdicts are posted as a PR comment by `infrastructure.pr_verdict`.

`render(task)` turns task["reviews"] (the Reviewer replies, oldest first) into Markdown or None.
The reviewer text is untrusted, so summary and remarks sit in code spans.
Leak protection: `test_material(project)` collects the project's test material (opaque value) and
`redact(text, material) -> str` replaces test paths, basenames and test identifiers by
"[redacted]" and a text holding a verbatim test line of >= 30 non-space characters entirely.
`VerdictPorts(inner)` redacts, then posts the comment after `open_pr` through `gh`, once, and never
fails the stage; a failed post leaves one fixed warning line on stderr. `choose_ports` wraps the
ports it builds, never the injected ones."""
import json
import logging
import os
import re
import threading
import unicodedata
from types import SimpleNamespace

import pytest

from domain.replies import VERDICTS
from infrastructure import logs, pr_verdict
from infrastructure.pr_verdict import MAX_REMARK, MAX_REMARKS, MAX_SUMMARY, VerdictPorts, render
from infrastructure.process import CalledProcessError
from orchestrator.__main__ import choose_ports

URL = "https://github.com/x/y/pull/7"
BASE_TASK = {"id": "001", "path": "tasks/001-shorten.md"}


def review_of(summary="all good", verdict="approve", blocking=(), non_blocking=(), **extra):
    return {"summary": summary, "verdict": verdict, "blocking": list(blocking),
            "non_blocking": list(non_blocking), **extra}


def task_of(*reviews, **extra):
    return {**BASE_TASK, "reviews": list(reviews), **extra}


def task_with(summary="all good", verdict="approve", blocking=(), non_blocking=(), **extra):
    """A task with one review round."""
    return task_of(review_of(summary, verdict, blocking, non_blocking, **extra))


def code_span(text):
    return f"`{text}`"


# ---- render: what is a comment -------------------------------------------------------------

def test_the_limits_are_fixed():
    assert (MAX_SUMMARY, MAX_REMARK, MAX_REMARKS) == (600, 300, 10)
    assert pr_verdict.MAX_ROUNDS == 5


@pytest.mark.parametrize("verdict", VERDICTS)
def test_the_heading_names_the_verdict_and_the_stage_line_the_task(verdict):
    body = render(task_with(verdict=verdict))
    first = body.splitlines()[0]
    assert first.startswith("#") and first.endswith(f"Reviewer verdict: {verdict}")
    (stage_line,) = [line for line in body.splitlines() if "tasks/001-shorten.md" in line]
    assert "review" in stage_line and "001" in stage_line


def test_the_summary_and_remarks_are_listed_each_in_a_code_span():
    body = render(task_with("fine overall", "changes_requested",
                            blocking=["no EC-2"], non_blocking=["rename x", "typo"]))
    assert code_span("fine overall") in body
    lines = body.splitlines()
    assert "- `no EC-2`" in lines
    assert "- `rename x`" in lines and "- `typo`" in lines
    assert body.index("Blocking") < body.index("no EC-2")
    assert body.index("no EC-2") < body.index("Non-blocking") < body.index("rename x")


def test_an_empty_list_is_omitted():
    body = render(task_with(non_blocking=["only this"]))
    assert "Non-blocking" in body and "Blocking" not in body
    body = render(task_with("x", "changes_requested", blocking=["only this"]))
    assert "Non-blocking" not in body and "Blocking" in body
    assert "Blocking" not in render(task_with())


def test_text_outside_the_reviews_and_the_task_identity_never_reaches_the_comment():
    task = {**task_with(diff="SECRET_EXTRA_KEY"), "diff": "+SECRET_DIFF", "tests": "SECRET_TEST",
            "equivalent_mutants": [{"id": "m_1", "reason": "SECRET_REASON"}]}
    assert "SECRET" not in render(task)


# ---- render: the history of rounds ---------------------------------------------------------

def numbered(n, **kwargs):
    return [review_of(f"summary-{i}", "approve" if i == n else "changes_requested",
                      blocking=[] if i == n else [f"block-{i}"], **kwargs) for i in range(1, n + 1)]


def test_every_round_is_headed_with_its_index_the_total_and_its_verdict_oldest_first():
    body = render(task_of(*numbered(3)))
    lines = body.splitlines()
    heads = [line for line in lines if re.search(r"Round \d+ of \d+", line)]
    assert [re.search(r"Round (\d+) of (\d+)", h).groups() for h in heads] == [
        ("1", "3"), ("2", "3"), ("3", "3")]
    assert "changes_requested" in heads[0] and "changes_requested" in heads[1]
    assert "approve" in heads[2] and "changes_requested" not in heads[2]
    assert body.index("summary-1") < body.index("summary-2") < body.index("summary-3")
    assert lines[0].endswith("Reviewer verdict: approve")  # the last round is the headline
    assert "earlier round" not in body
    assert sum("tasks/001-shorten.md" in line for line in lines) == 1  # the task line only once


def test_the_headline_is_the_last_round_not_the_worst_one():
    body = render(task_of(review_of("a", "approve"),
                          review_of("b", "changes_requested", blocking=["x"])))
    assert body.splitlines()[0].endswith("Reviewer verdict: changes_requested")


def test_only_the_last_five_rounds_are_shown_with_a_line_for_the_earlier_ones():
    body = render(task_of(*numbered(8)))
    assert body.splitlines().count("- 3 earlier rounds not shown") == 1
    for i in (4, 5, 6, 7, 8):
        assert f"Round {i} of 8" in body and f"summary-{i}" in body
    for i in (1, 2, 3):
        assert f"Round {i} of 8" not in body and f"summary-{i}`" not in body
    assert body.index("earlier rounds not shown") < body.index("Round 4 of 8")


def test_exactly_five_rounds_are_all_shown():
    body = render(task_of(*numbered(5)))
    assert "Round 1 of 5" in body and "earlier round" not in body


def test_invalid_rounds_are_skipped_and_the_numbering_counts_the_valid_ones():
    body = render(task_of(review_of("first"), {"summary": 5}, "junk", None,
                          review_of("second", verdict="merge"), review_of("third")))
    assert "Round 1 of 2" in body and "Round 2 of 2" in body
    assert "first" in body and "third" in body and "second" not in body


def test_a_history_of_only_invalid_rounds_renders_nothing():
    assert render(task_of()) is None
    assert render(task_of({"summary": 5}, "junk", None)) is None


def test_the_body_stays_bounded_with_the_worst_case_input():
    huge = [f"remark-{i}" + "w" * 400 for i in range(10_000)]
    worst = review_of("s" * 5000, "changes_requested", blocking=huge, non_blocking=huge)
    body = render(task_of(*[worst] * 40))
    assert len(body) < 60000
    assert body.splitlines().count("- 35 earlier rounds not shown") == 1


# ---- render: malformed means no comment ----------------------------------------------------

GOOD = review_of()
MALFORMED = {
    "no-key": None,
    "none": "drop",
    "string": "approve",
    "dict-not-list": GOOD,
    "verdict-unknown": [{**GOOD, "verdict": "merge"}],
    "verdict-missing": [{k: v for k, v in GOOD.items() if k != "verdict"}],
    "verdict-not-str": [{**GOOD, "verdict": ["approve"]}],
    "summary-missing": [{k: v for k, v in GOOD.items() if k != "summary"}],
    "summary-int": [{**GOOD, "summary": 5}],
    "summary-none": [{**GOOD, "summary": None}],
    "blocking-missing": [{k: v for k, v in GOOD.items() if k != "blocking"}],
    "blocking-str": [{**GOOD, "blocking": "no EC-2"}],
    "blocking-none": [{**GOOD, "blocking": None}],
    "blocking-dict": [{**GOOD, "blocking": {"a": 1}}],
    "non-blocking-missing": [{k: v for k, v in GOOD.items() if k != "non_blocking"}],
    "non-blocking-str": [{**GOOD, "non_blocking": "x"}],
    "empty": [],
}


@pytest.mark.parametrize("name", MALFORMED)
def test_a_missing_or_malformed_history_renders_nothing_and_never_raises(name):
    task = dict(BASE_TASK)
    if name != "no-key":
        task["reviews"] = MALFORMED[name]
    assert render(task) is None


def test_the_old_single_review_key_is_not_read():
    assert render({**BASE_TASK, "review": GOOD}) is None


# ---- render: the reviewer text is untrusted ------------------------------------------------

def test_backticks_become_apostrophes_so_the_code_span_cannot_be_closed():
    body = render(task_with("a`b``c", blocking=["`x`"], verdict="changes_requested"))
    assert code_span("a'b''c") in body
    assert "- `'x'`" in body.splitlines()


def test_line_breaks_and_control_characters_are_removed():
    nasty = "a\nb\rc\x00d\x1be\u2028f\u2029g\x85h\ti"
    body = render(task_with(nasty, blocking=[nasty], verdict="changes_requested"))
    assert code_span("abcdefghi") in body
    assert "- `abcdefghi`" in body.splitlines()


def test_markdown_and_mention_tricks_stay_inside_code_spans():
    hostile = "@someone [x](http://evil) <script>alert(1)</script> # heading\n- list\n> quote"
    body = render(task_with(hostile, blocking=[hostile], non_blocking=[hostile],
                            verdict="changes_requested"))
    flat = "@someone [x](http://evil) <script>alert(1)</script> # heading- list> quote"
    assert code_span(flat) in body.splitlines()
    assert body.splitlines().count(f"- `{flat}`") == 2


LAYOUT = re.compile(r"^(#+ .*|\**Round \d+ of \d+.*|\**(Non-)?[Bb]locking\**:?"
                    r"|- \d+ (more|earlier rounds?) not shown)$")
CODE_LINE = re.compile(r"^(- )?`[^`]*`$")


def every_line_is_known(body):
    for line in body.splitlines():
        if not line.strip() or LAYOUT.match(line) or CODE_LINE.match(line):
            continue
        if BASE_TASK["path"] in line:  # the stage line
            continue
        raise AssertionError(f"line outside the comment layout: {line!r}")


@pytest.mark.parametrize("text", [
    "```\n@everyone\n```",
    "`\n# Heading",
    "\n\n\n- [click](http://evil)\n",
    "<img src=x onerror=1>\r\n## h2",
    "x" * 5000,
    "\u202e\u200bzero width",
])
def test_no_reviewer_text_creates_a_line_of_its_own(text):
    one = review_of(text, "changes_requested", blocking=[text], non_blocking=[text, text])
    body = render(task_of(one, one))
    every_line_is_known(body)
    assert not any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in body.replace("\n", ""))


def test_a_summary_at_the_limit_is_whole_and_longer_is_cut_to_the_limit_with_dots():
    assert code_span("x" * MAX_SUMMARY) in render(task_with("x" * MAX_SUMMARY))
    body = render(task_with("x" * (MAX_SUMMARY + 1)))
    cut = "x" * (MAX_SUMMARY - 3) + "..."
    assert len(cut) == MAX_SUMMARY and code_span(cut) in body


def test_a_remark_is_cut_to_its_own_limit():
    body = render(task_with(blocking=["y" * 301, "z" * 300], verdict="changes_requested"))
    assert f"- `{'y' * 297}...`" in body.splitlines()
    assert f"- `{'z' * 300}`" in body.splitlines()


def test_the_text_is_cleaned_before_it_is_cut():
    assert code_span("a" * 400) in render(task_with("a\n" * 400))
    assert code_span("'" * 597 + "...") in render(task_with("`" * 601))


def test_ten_thousand_remarks_show_ten_and_count_the_rest():
    many = [f"remark-{i}" for i in range(10_000)]
    body = render(task_with(blocking=many, non_blocking=many, verdict="changes_requested"))
    assert body.count("remark-") == 2 * MAX_REMARKS
    assert "remark-9" in body and "remark-10`" not in body
    assert body.splitlines().count("- 9990 more not shown") == 2
    every_line_is_known(body)


def test_exactly_ten_remarks_are_all_shown_without_a_rest_line():
    body = render(task_with(blocking=[f"r{i}" for i in range(10)], verdict="changes_requested"))
    assert body.count("- `r") == 10 and "more not shown" not in body
    body = render(task_with(blocking=[f"r{i}" for i in range(11)], verdict="changes_requested"))
    assert body.count("- `r") == 10 and "- 1 more not shown" in body


def test_items_that_are_no_text_are_ignored():
    body = render(task_with(blocking=[1, None, {"a": 1}, ["x"], "real", 2.5, True],
                            verdict="changes_requested"))
    assert body.splitlines().count("- `real`") == 1
    assert body.count("- `") == 1
    assert "None" not in body and "{" not in body and "more not shown" not in body


# ---- redaction: the reviewer must not leak the hidden tests --------------------------------

LONG_LINE = 'assert shorten("https://example.com/very/long/path") == "abc123"'


@pytest.fixture
def project(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_shorten.py").write_text(
        "from app import shorten\n\n\n"
        "def test_shortens_long_urls():\n"
        f"    {LONG_LINE}\n"
        "    assert x == 1\n\n\n"
        "class TestShortener:\n"
        "    pass\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "shorten.py").write_text(
        "def shorten(url):\n    return hashlib.sha256(url.encode()).hexdigest()[:6]\n")
    for skipped in (".git", "venv", ".runs"):
        (tmp_path / skipped / "tests").mkdir(parents=True)
        (tmp_path / skipped / "tests" / "test_elsewhere.py").write_text(
            "def test_in_skipped_dir_only():\n    assert hidden_value_here == other_value_there\n")
    return tmp_path


@pytest.fixture
def material(project):
    return pr_verdict.test_material(str(project))  # not imported by name: pytest would collect it


@pytest.mark.parametrize("text, left", [
    ("see tests/test_shorten.py line 3", "test_shorten"),
    ("see test_shorten.py", "test_shorten"),
    ("test_shortens_long_urls fails", "test_shortens_long_urls"),
    ("TestShortener is incomplete", "TestShortener"),
])
def test_a_test_path_name_or_identifier_is_replaced_in_place(material, text, left):
    out = pr_verdict.redact(text, material)
    assert left not in out and "[redacted]" in out
    assert len(out) < len(text) + 20 and out != "[redacted]"


def test_a_verbatim_test_line_blanks_the_whole_text_whatever_the_spacing(material):
    assert pr_verdict.redact(f"fix: {LONG_LINE} please", material) == "[redacted]"
    spaced = "x " + " ".join(LONG_LINE.split(" ")) + "  y"
    assert pr_verdict.redact(spaced, material) == "[redacted]"


@pytest.mark.parametrize("text", [
    "needs better error handling", "assert x == 1 is weak", "shorten should hash the url",
    "return hashlib.sha256(url.encode()).hexdigest()[:6]", "test_in_skipped_dir_only",
    "assert hidden_value_here == other_value_there", "", "  ",
])
def test_ordinary_text_short_lines_non_test_files_and_skipped_dirs_stay(material, text):
    assert pr_verdict.redact(text, material) == text


def test_redaction_is_idempotent(material):
    once = pr_verdict.redact("see tests/test_shorten.py and TestShortener", material)
    assert pr_verdict.redact(once, material) == once


def test_no_tests_a_missing_project_or_an_unreadable_file_means_no_redaction(tmp_path):
    for where in (tmp_path / "nowhere", tmp_path):
        material = pr_verdict.test_material(str(where))
        assert pr_verdict.redact("test_x.py TestY test_z", material) == "test_x.py TestY test_z"
    locked = tmp_path / "test_locked.py"
    locked.write_text("def test_locked_one():\n    pass\n")
    locked.chmod(0)
    try:
        material = pr_verdict.test_material(str(tmp_path))
        assert isinstance(pr_verdict.redact("hello", material), str)
    finally:
        locked.chmod(0o600)


def test_a_huge_test_file_does_not_break_the_collection(project):
    (project / "tests" / "test_big.py").write_text("x = 1  # filler line\n" * 300_000)
    material = pr_verdict.test_material(str(project))
    assert pr_verdict.redact("fine", material) == "fine"


def posted(gh):
    (body,) = gh.comments
    return body


def test_the_posted_comment_holds_no_hostile_test_material(project, gh):
    task = task_of(
        review_of(f"{LONG_LINE} is wrong in tests/test_shorten.py", "changes_requested",
                  blocking=["test_shortens_long_urls expects 6", "TestShortener is empty",
                            f"quote: {LONG_LINE}", "plain remark stays"],
                  non_blocking=["see test_shorten.py"]),
        review_of("second round, nothing special", "approve"))
    VerdictPorts(Inner()).open_pr(str(project), "b", task)
    body = posted(gh)
    for leak in ("test_shorten", "test_shortens_long_urls", "TestShortener", "very/long/path",
                 "abc123"):
        assert leak not in body
    assert code_span("[redacted]") in body.splitlines()
    assert "- `[redacted]`" in body.splitlines()
    assert "- `plain remark stays`" in body.splitlines()
    assert code_span("second round, nothing special") in body


def test_redaction_comes_before_the_cut(project, gh):
    task = task_with("a" * 595 + "test_shortens_long_urls")
    VerdictPorts(Inner()).open_pr(str(project), "b", task)
    assert "test_short" not in posted(gh)


# ---- redaction hardening -------------------------------------------------------------------

def fullwidth(text):
    """The fullwidth forms of the ASCII characters: NFKC folds them back."""
    return "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in text)


@pytest.mark.parametrize("text, left", [
    ("TEST_SHORTENS_LONG_URLS fails", "TEST_SHORTENS"),
    ("TESTSHORTENER is empty", "TESTSHORTENER"),
    ("Tests/Test_Shorten.PY line 3", "Test_Shorten"),
    (fullwidth("test_shortens_long_urls") + " fails", "ｔｅｓｔ"),
    (fullwidth("TestShortener") + " is empty", "Ｔｅｓｔ"),
    (fullwidth("tests/test_shorten.py"), "ｔｅｓｔ"),
])
def test_names_and_paths_match_without_case_and_in_nfkc_form(material, text, left):
    out = pr_verdict.redact(text, material)
    assert left not in out and "[redacted]" in out


@pytest.mark.parametrize("variant", [str.upper, fullwidth, lambda t: fullwidth(t.upper())])
def test_a_verbatim_test_line_matches_without_case_and_in_nfkc_form(material, variant):
    assert pr_verdict.redact(f"quote {variant(LONG_LINE)} here", material) == "[redacted]"


@pytest.fixture
def named(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("__init__.py", "conftest.py", "test.py", "a.py", "tt.py"):
        (tests / name).write_text("VALUE = 1\n")
    (tests / "helpers.js").write_text("test('js only', () => {})\n")
    (tests / "helper.py").write_text("def test_x():\n    pass\n")
    (tests / "notes.txt").write_text("def test_in_notes():\n    pass\n")
    return pr_verdict.test_material(str(tmp_path))


@pytest.mark.parametrize("text", [
    "see __init__.py and conftest.py", "test.py is generic", "a.py and tt.py", "helpers.js",
    "notes.txt test_in_notes",
])
def test_generic_short_and_non_python_names_are_not_redacted(named, text):
    assert pr_verdict.redact(text, named) == text


@pytest.mark.parametrize("text", ["helper.py breaks", "src/helper.py:3", "tests/helper.py"])
def test_a_python_test_file_name_is_redacted(named, text):
    out = pr_verdict.redact(text, named)
    assert "helper" not in out and "[redacted]" in out


@pytest.mark.parametrize("text", ["myhelper.py", "helper.pyc", "helper_py", "x.helper.py_"])
def test_names_match_only_on_boundaries(named, text):
    assert pr_verdict.redact(text, named) == text


@pytest.mark.parametrize("text, expected", [
    ("test_x fails", "[redacted] fails"),
    ("`test_x()`", "`[redacted]()`"),
    ("test_xml_parser", "test_xml_parser"),
    ("my_test_x", "my_test_x"),
    ("test_x2 and test_x_", "test_x2 and test_x_"),
])
def test_identifiers_match_only_on_identifier_boundaries(named, text, expected):
    assert pr_verdict.redact(text, named) == expected


SKIPPED = (".git", ".runs", "venv", ".venv", ".tox", "env", "node_modules", "site-packages",
           "__pycache__", ".pytest_cache")


@pytest.mark.parametrize("skipped", SKIPPED)
def test_environment_and_cache_directories_are_not_walked(tmp_path, skipped):
    folder = tmp_path / skipped / "tests"
    folder.mkdir(parents=True)
    (folder / "test_vendored_thing.py").write_text("def test_vendored_identifier():\n    pass\n")
    material = pr_verdict.test_material(str(tmp_path))
    text = "test_vendored_thing.py test_vendored_identifier"
    assert pr_verdict.redact(text, material) == text


def test_skipped_directories_do_not_use_up_the_file_cap(tmp_path):
    junk = tmp_path / "node_modules" / "pkg" / "tests"
    junk.mkdir(parents=True)
    for i in range(getattr(pr_verdict, "MAX_FILES", 2000) + 50):
        (junk / f"test_junk_{i}.py").write_text("x = 1\n")
    real = tmp_path / "zzz" / "tests"
    real.mkdir(parents=True)
    (real / "test_real_one.py").write_text("def test_real_identifier():\n    pass\n")
    material = pr_verdict.test_material(str(tmp_path))
    assert "test_real_identifier" not in pr_verdict.redact("test_real_identifier", material)


def test_a_symlinked_test_file_is_not_followed(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret_impl.py").write_text("def test_outside_secret_name():\n    pass\n")
    inside = tmp_path / "proj" / "tests"
    inside.mkdir(parents=True)
    (inside / "test_linked.py").symlink_to(outside / "secret_impl.py")
    material = pr_verdict.test_material(str(tmp_path / "proj"))
    assert pr_verdict.redact("test_outside_secret_name", material) == "test_outside_secret_name"


def test_a_fifo_named_like_a_test_does_not_hang_the_collection(tmp_path):
    folder = tmp_path / "tests"
    folder.mkdir()
    fifo = folder / "test_fifo_named.py"
    os.mkfifo(fifo)
    done = []
    worker = threading.Thread(
        target=lambda: done.append(pr_verdict.test_material(str(tmp_path))), daemon=True)
    worker.start()
    worker.join(5)
    try:
        assert not worker.is_alive(), "test_material blocked on a FIFO"
    finally:
        if worker.is_alive():  # release a reader blocked in open()
            os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))


@pytest.fixture
def counting(monkeypatch):
    seen = SimpleNamespace(material=0, texts=[])
    real_material, real_redact = pr_verdict.test_material, pr_verdict.redact

    def material(project):
        seen.material += 1
        return real_material(project)

    def redact(text, material):
        seen.texts.append(text)
        return real_redact(text, material)

    monkeypatch.setattr(pr_verdict, "test_material", material)
    monkeypatch.setattr(pr_verdict, "redact", redact)
    return seen


@pytest.mark.parametrize("task", [dict(BASE_TASK), task_of(), task_of({"summary": 5}, "junk"),
                                  {**BASE_TASK, "reviews": "approve"}])
def test_the_test_material_is_not_collected_when_nothing_will_be_rendered(
        project, gh, counting, task):
    assert VerdictPorts(Inner()).open_pr(str(project), "b", task) == URL
    assert counting.material == 0 and gh.calls == []


def test_the_test_material_is_collected_once_when_something_is_rendered(project, gh, counting):
    VerdictPorts(Inner()).open_pr(str(project), "b", task_with())
    assert counting.material == 1


def test_only_the_rendered_rounds_and_remarks_are_redacted(project, gh, counting):
    rounds = [review_of(f"summary-{i}", "changes_requested",
                        blocking=[f"blocking-{j}" for j in range(MAX_REMARKS + 2)],
                        non_blocking=[f"nonblocking-{j}" for j in range(MAX_REMARKS + 2)])
              for i in range(1, 9)]
    VerdictPorts(Inner()).open_pr(str(project), "b", task_of(*rounds))
    seen = set(counting.texts)
    assert {f"summary-{i}" for i in range(4, 9)} <= seen
    assert not seen & {f"summary-{i}" for i in (1, 2, 3)}
    assert {f"blocking-{j}" for j in range(MAX_REMARKS)} <= seen
    assert not seen & {f"blocking-{j}" for j in (MAX_REMARKS, MAX_REMARKS + 1)}
    assert not seen & {f"nonblocking-{j}" for j in (MAX_REMARKS, MAX_REMARKS + 1)}


# ---- VerdictPorts --------------------------------------------------------------------------

class Inner:
    marker = "inner"

    def __init__(self):
        self.opened = []

    def open_pr(self, project, branch, task, base=None):
        self.opened.append((project, branch, task, base))
        return URL

    def pr_status(self, project, branch):
        return ("status", project, branch)


class Gh:
    """A fake `run`: `gh pr view` lists the comments posted so far, `gh pr comment` adds one."""

    def __init__(self, listing=None, fail_post=False, fail_view=False):
        self.calls = []
        self.comments = []
        self.listing = listing  # a raw stdout; None: the real list of comments
        self.fail_post = fail_post
        self.fail_view = fail_view

    def __call__(self, cmd, cwd=None, check=True, **kwargs):
        self.calls.append((cmd, cwd, check, kwargs))
        if cmd[:3] == ["gh", "pr", "view"]:
            if self.fail_view:
                return SimpleNamespace(returncode=1, stdout="")
            stdout = self.listing if self.listing is not None else json.dumps(
                {"comments": [{"body": body} for body in self.comments]})
            return SimpleNamespace(returncode=0, stdout=stdout)
        assert cmd[:3] == ["gh", "pr", "comment"], cmd
        if self.fail_post:
            raise CalledProcessError(1, cmd)
        self.comments.append(cmd[cmd.index("--body") + 1])
        return SimpleNamespace(returncode=0, stdout="")

    @property
    def posts(self):
        return [c for c in self.calls if c[0][:3] == ["gh", "pr", "comment"]]


@pytest.fixture
def gh(monkeypatch):
    fake = Gh()
    monkeypatch.setattr(pr_verdict, "run", fake)
    return fake


def test_every_other_port_is_delegated_to_the_inner_ports():
    inner = Inner()
    ports = VerdictPorts(inner)
    assert ports.marker == "inner"
    assert ports.pr_status("/p", "b") == ("status", "/p", "b")
    with pytest.raises(AttributeError):
        ports.no_such_port


@pytest.mark.parametrize("base", [None, "feature/x"])
def test_open_pr_gives_the_inner_ports_the_same_arguments_and_returns_its_url(gh, base):
    inner, task = Inner(), task_with()
    kwargs = {} if base is None else {"base": base}
    assert VerdictPorts(inner).open_pr("/p", "factory/short-001", task, **kwargs) == URL
    assert inner.opened == [("/p", "factory/short-001", task, base)]


def test_the_comment_is_posted_with_gh_after_listing_the_existing_ones(gh):
    task = task_with("looks good", non_blocking=["rename x"])
    VerdictPorts(Inner()).open_pr("/p", "factory/short-001", task)
    (view, post) = gh.calls
    assert view[0] == ["gh", "pr", "view", URL, "--json", "comments"]
    assert view[1] == "/p" and view[2] is False
    assert post[0] == ["gh", "pr", "comment", URL, "--body", render(task)]
    assert post[1] == "/p" and post[2] is True
    assert all(isinstance(a, str) for cmd, *_ in gh.calls for a in cmd)


@pytest.mark.parametrize("bad", ["", "not json", "{}", "[]", "null", '{"comments": "x"}',
                                 '{"comments": [1, null, {"body": 5}]}'])
def test_an_unparsable_listing_still_posts(monkeypatch, bad):
    fake = Gh(listing=bad)
    monkeypatch.setattr(pr_verdict, "run", fake)
    assert VerdictPorts(Inner()).open_pr("/p", "b", task_with()) == URL
    assert len(fake.posts) == 1


def test_a_failed_listing_command_still_posts(monkeypatch):
    fake = Gh(fail_view=True)
    monkeypatch.setattr(pr_verdict, "run", fake)
    assert VerdictPorts(Inner()).open_pr("/p", "b", task_with()) == URL
    assert len(fake.posts) == 1


def test_a_comment_with_the_same_body_is_not_posted_again(gh):
    ports, task = VerdictPorts(Inner()), task_with("same")
    assert ports.open_pr("/p", "b", task) == URL
    assert ports.open_pr("/p", "b", task) == URL  # a retry or resume replays open_pr
    assert len(gh.posts) == 1


def test_another_body_is_posted_next_to_the_old_comment(gh):
    ports = VerdictPorts(Inner())
    ports.open_pr("/p", "b", task_with("first"))
    ports.open_pr("/p", "b", task_with("second", "changes_requested", blocking=["no EC-2"]))
    assert len(gh.posts) == 2
    assert gh.comments[0].splitlines()[0].endswith("approve")
    assert gh.comments[1].splitlines()[0].endswith("changes_requested")


@pytest.mark.parametrize("task", [dict(BASE_TASK), {**BASE_TASK, "reviews": "approve"},
                                  task_of({**GOOD, "verdict": "merge"}), task_of()])
def test_without_a_valid_review_no_command_runs(gh, task):
    assert VerdictPorts(Inner()).open_pr("/p", "b", task) == URL
    assert gh.calls == []


WARNING = (f"warning: Reviewer verdict comment was not posted to {URL}; "
           "see the stage review report.\n")


def test_a_failed_post_leaves_one_fixed_line_on_stderr_without_reviewer_text(monkeypatch, capsys):
    monkeypatch.setattr(pr_verdict, "run", Gh(fail_post=True))
    task = task_with("SECRET-STDERR-TEXT", "changes_requested", blocking=["SECRET-STDERR-TEXT"])
    assert VerdictPorts(Inner()).open_pr("/p", "b", task) == URL
    assert capsys.readouterr() == ("", WARNING)


def test_nothing_is_written_when_the_comment_is_posted_skipped_or_a_duplicate(gh, capsys):
    ports = VerdictPorts(Inner())
    ports.open_pr("/p", "b", task_with())
    ports.open_pr("/p", "b", task_with())  # the duplicate
    ports.open_pr("/p", "b", dict(BASE_TASK))  # no reviews
    assert capsys.readouterr() == ("", "")


def test_a_failed_post_does_not_fail_the_stage_and_logs_only_the_event(monkeypatch, caplog):
    secret = "SECRET-REVIEWER-TEXT-@someone"
    fake = Gh(fail_post=True)
    monkeypatch.setattr(pr_verdict, "run", fake)
    task = task_with(secret, "changes_requested", blocking=[secret], non_blocking=[secret])
    with caplog.at_level(logging.DEBUG):
        assert VerdictPorts(Inner()).open_pr("/p", "b", task) == URL
    assert [r.factory_event for r in caplog.records
            if getattr(r, "factory_event", None) == "verdict_comment_failed"] == [
                "verdict_comment_failed"]
    dump = caplog.text + " ".join(repr(vars(r)) for r in caplog.records)
    assert "SECRET" not in dump and "someone" not in dump


def test_the_comment_text_is_never_logged_on_success(gh, caplog):
    with caplog.at_level(logging.DEBUG):
        VerdictPorts(Inner()).open_pr("/p", "b", task_with("SECRET-OK-TEXT"))
    dump = caplog.text + " ".join(repr(vars(r)) for r in caplog.records)
    assert "SECRET-OK-TEXT" not in dump


def test_the_failure_event_is_part_of_the_log_vocabulary():
    assert "verdict_comment_failed" in logs.EVENTS


# ---- wiring --------------------------------------------------------------------------------

def test_choose_ports_wraps_the_ports_it_builds(monkeypatch):
    built = Inner()
    seen = []
    monkeypatch.setattr("orchestrator.__main__.bootstrap.local_ports",
                        lambda profile=None, *a, **kw: seen.append(profile) or built)
    ports, profile = choose_ports(["status", "thread"], {}, None)
    assert isinstance(ports, VerdictPorts) and profile is None and seen == [None]
    assert ports.marker == "inner"  # still the built ports behind it


def test_choose_ports_never_wraps_injected_ports(monkeypatch):
    def not_built(*args, **kwargs):
        raise AssertionError("real ports built although ports were injected")

    monkeypatch.setattr("orchestrator.__main__.bootstrap.local_ports", not_built)
    injected = Inner()
    ports, _ = choose_ports(["status", "thread"], {}, injected)
    assert ports is injected and not isinstance(ports, VerdictPorts)
