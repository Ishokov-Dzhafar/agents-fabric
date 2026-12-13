"""The Reviewer verdict is posted as a PR comment by `infrastructure.pr_verdict`.

`render(task)` turns task["review"] (the Reviewer reply) into Markdown or None. The reviewer text
is untrusted, so summary and remarks sit in code spans. `VerdictPorts(inner)` posts the comment
after `open_pr` through `gh`, once, and never fails the stage. `choose_ports` wraps the ports it
builds, never the injected ones."""
import json
import logging
import re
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


def task_with(summary="all good", verdict="approve", blocking=(), non_blocking=(), **extra):
    review = {"summary": summary, "verdict": verdict, "blocking": list(blocking),
              "non_blocking": list(non_blocking), **extra}
    return {**BASE_TASK, "review": review}


def code_span(text):
    return f"`{text}`"


# ---- render: what is a comment -------------------------------------------------------------

def test_the_limits_are_fixed():
    assert (MAX_SUMMARY, MAX_REMARK, MAX_REMARKS) == (600, 300, 10)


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
    assert "Non-blocking" in body and "Blocking" not in body.replace("Non-blocking", "")
    body = render(task_with("x", "changes_requested", blocking=["only this"]))
    assert "Non-blocking" not in body and "Blocking" in body
    body = render(task_with())
    assert "Blocking" not in body


def test_text_outside_the_review_and_the_task_identity_never_reaches_the_comment():
    task = {**task_with(), "diff": "+SECRET_DIFF", "tests": "SECRET_TEST", "equivalent_mutants": [
        {"id": "m_1", "reason": "SECRET_REASON"}]}
    task["review"]["diff"] = "SECRET_EXTRA_KEY"
    body = render(task)
    assert "SECRET" not in body


# ---- render: malformed means no comment ----------------------------------------------------

GOOD = task_with()["review"]
MALFORMED = {
    "no-key": None,
    "none": "drop",
    "string": "approve",
    "list": [GOOD],
    "verdict-unknown": {**GOOD, "verdict": "merge"},
    "verdict-missing": {k: v for k, v in GOOD.items() if k != "verdict"},
    "verdict-not-str": {**GOOD, "verdict": ["approve"]},
    "summary-missing": {k: v for k, v in GOOD.items() if k != "summary"},
    "summary-int": {**GOOD, "summary": 5},
    "summary-none": {**GOOD, "summary": None},
    "blocking-missing": {k: v for k, v in GOOD.items() if k != "blocking"},
    "blocking-str": {**GOOD, "blocking": "no EC-2"},
    "blocking-none": {**GOOD, "blocking": None},
    "blocking-dict": {**GOOD, "blocking": {"a": 1}},
    "non-blocking-missing": {k: v for k, v in GOOD.items() if k != "non_blocking"},
    "non-blocking-str": {**GOOD, "non_blocking": "x"},
}


@pytest.mark.parametrize("name", MALFORMED)
def test_a_missing_or_malformed_review_renders_nothing_and_never_raises(name):
    task = dict(BASE_TASK)
    if name != "no-key":
        task["review"] = MALFORMED[name]
    assert render(task) is None


# ---- render: the reviewer text is untrusted ------------------------------------------------

def test_backticks_become_apostrophes_so_the_code_span_cannot_be_closed():
    body = render(task_with("a`b``c", blocking=["`x`"], verdict="changes_requested"))
    assert code_span("a'b''c") in body
    assert "- `'x'`" in body.splitlines()


def test_line_breaks_and_control_characters_are_removed():
    nasty = "a\nb\rc\x00d\x1be f g\x85h\ti"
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


HEADING_OR_LABEL = re.compile(r"^(#+ .*|\**(Non-)?[Bb]locking\**:?|- \d+ more not shown)$")
CODE_LINE = re.compile(r"^(- )?`[^`]*`$")


def every_line_is_known(body, review_lines_allowed=None):
    for line in body.splitlines():
        if not line.strip():
            continue
        if HEADING_OR_LABEL.match(line) or CODE_LINE.match(line):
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
    "‮​zero width",
])
def test_no_reviewer_text_creates_a_line_of_its_own(text):
    body = render(task_with(text, blocking=[text], non_blocking=[text, text],
                            verdict="changes_requested"))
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
    body = render(task_with("a\n" * 400))  # 800 characters, 400 after the clean-up
    assert code_span("a" * 400) in body
    body = render(task_with("`" * 601))
    assert code_span("'" * 597 + "...") in body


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


@pytest.mark.parametrize("task", [dict(BASE_TASK), {**BASE_TASK, "review": "approve"},
                                  {**BASE_TASK, "review": {**GOOD, "verdict": "merge"}}])
def test_without_a_valid_review_no_command_runs(gh, task):
    assert VerdictPorts(Inner()).open_pr("/p", "b", task) == URL
    assert gh.calls == []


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
