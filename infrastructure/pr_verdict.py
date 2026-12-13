"""Post the Reviewer verdicts as a PR comment. The reviewer text is untrusted: it is redacted of
the project's test material, then appears only inside code spans, one line each, cleaned and cut.
Its text is never logged."""
import json
import logging
import os
import re
import stat
import sys
import unicodedata

from domain.path_rules import is_test_path
from domain.replies import VERDICTS
from infrastructure import logs
from infrastructure.process import CalledProcessError, TimeoutExpired, run
from infrastructure.workspace import ENV_DIRS

log = logging.getLogger("orchestrator.ports")

MAX_SUMMARY = 600
MAX_REMARK = 300
MAX_REMARKS = 10
MAX_ROUNDS = 5
DROPPED = ("Cc", "Cf", "Zl", "Zp")

REDACTED = "[redacted]"
SKIPPED_DIRS = ENV_DIRS | {".git", ".runs", ".tox", "env", "site-packages", "__pycache__",
                           ".pytest_cache"}
GENERIC_FILES = {"__init__.py", "conftest.py", "test.py"}
MIN_NAME = 6  # shorter names would redact ordinary words
MAX_FILES = 2000  # test files read
MAX_FILE_BYTES = 1_000_000
MAX_LINES = 20_000
MIN_LINE = 30  # non-space characters of a test line that make a quote of it a leak
PRECUT = 5000  # characters of a reviewer text that are looked at
IDENTIFIER = re.compile(r"^\s*(?:async\s+)?(?:def (test_\w+)|class (Test\w+))", re.MULTILINE)


def fold(text):
    return unicodedata.normalize("NFKC", text).casefold()


def fold_mapped(text):
    """`fold(text)` and, for each of its characters, the index of the character it came from."""
    folded, origin = [], []
    for index, char in enumerate(text):
        piece = fold(char)
        folded.append(piece)
        origin.extend([index] * len(piece))
    return "".join(folded), origin


def test_material(project):
    """What the reviewer must not repeat: the folded names of the project's Python test files
    and tests (a pattern or None) and their longer lines. Never raises on a bad tree."""
    names, lines, files = set(), set(), 0
    for root, dirs, filenames in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIPPED_DIRS]
        for filename in filenames:
            path = os.path.join(root, filename)
            relative = os.path.relpath(path, project)
            if files >= MAX_FILES or not filename.endswith(".py") or not is_test_path(relative):
                continue
            try:
                status = os.lstat(path)  # a link or a FIFO is not opened
                if not stat.S_ISREG(status.st_mode):
                    continue
                files += 1
                if filename not in GENERIC_FILES:
                    names.update((fold(relative), fold(filename)))
                if status.st_size > MAX_FILE_BYTES:
                    continue
                with open(path, encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            except OSError:
                continue
            names.update(fold(name) for pair in IDENTIFIER.findall(text) for name in pair if name)
            for line in text.splitlines():
                flat = fold(" ".join(line.split()))
                if len(flat.replace(" ", "")) >= MIN_LINE and len(lines) < MAX_LINES:
                    lines.add(flat)
    names = sorted((n for n in names if len(n) >= MIN_NAME), key=len, reverse=True)
    pattern = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, names))})(?!\w)")
    return (pattern if names else None), lines


def redact(text, material):
    """`text` without the test paths, names and identifiers, however written (case, NFKC);
    wholly redacted when it quotes a test line."""
    pattern, lines = material
    if any(line in fold(" ".join(text.split())) for line in lines):
        return REDACTED
    if pattern is None:
        return text
    folded, origin = fold_mapped(text)
    parts, cursor = [], 0
    for found in pattern.finditer(folded):
        start, end = max(origin[found.start()], cursor), origin[found.end() - 1] + 1
        if end > start:
            parts += [text[cursor:start], REDACTED]
            cursor = end
    return "".join(parts) + text[cursor:]


def clean(text):
    """One line: no backticks, no control or line-break characters."""
    return "".join(c for c in text.replace("`", "'") if unicodedata.category(c) not in DROPPED)


def span(text, limit, shown):
    text = clean(shown(text))
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    return f"`{text}`"


def remarks(label, items, shown):
    texts = [item for item in items if isinstance(item, str)]
    if not texts:
        return []
    lines = ["", f"**{label}**",
             *(f"- {span(t, MAX_REMARK, shown)}" for t in texts[:MAX_REMARKS])]
    if len(texts) > MAX_REMARKS:
        lines.append(f"- {len(texts) - MAX_REMARKS} more not shown")
    return lines


def valid(review):
    return (isinstance(review, dict) and review.get("verdict") in VERDICTS
            and isinstance(review.get("summary"), str)
            and isinstance(review.get("blocking"), list)
            and isinstance(review.get("non_blocking"), list))


def render(task, shown=str):
    """The comment for task["reviews"], or None when there is no well-formed review round.
    `shown` is applied to each reviewer text that is rendered, and to no other."""
    reviews = task.get("reviews")
    rounds = [r for r in reviews if valid(r)] if isinstance(reviews, list) else []
    if not rounds:
        return None
    lines = [f"## Reviewer verdict: {rounds[-1]['verdict']}", "",
             f"Stage: review, task {task.get('id')} ({task.get('path')})"]
    earlier = len(rounds) - MAX_ROUNDS
    if earlier > 0:
        lines += ["", f"- {earlier} earlier {'round' if earlier == 1 else 'rounds'} not shown"]
    for index, review in enumerate(rounds, 1):
        if index <= earlier:
            continue
        lines += ["", f"**Round {index} of {len(rounds)}: {review['verdict']}**", "",
                  span(review["summary"], MAX_SUMMARY, shown),
                  *remarks("Blocking", review["blocking"], shown),
                  *remarks("Non-blocking", review["non_blocking"], shown)]
    return "\n".join(lines)


def redacted(text, material):
    """Redacted raw and again after the clean-up, so that inserted characters hide nothing."""
    text = redact(text[:PRECUT], material)
    return text if text == REDACTED else redact(clean(text), material)


def already_posted(url, project, body):
    proc = run(["gh", "pr", "view", url, "--json", "comments"], cwd=project, check=False)
    if proc.returncode:
        return False
    try:
        comments = json.loads(proc.stdout)["comments"]
        return any(body == c["body"].strip() for c in comments if isinstance(c.get("body"), str))
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


class VerdictPorts:
    """Ports that comment the Reviewer verdict on the new PR; every other port is `inner`'s."""

    def __init__(self, inner):
        self.inner = inner

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def open_pr(self, project, branch, task, base=None):
        url = self.inner.open_pr(project, branch, task, base=base)
        body = render(task)
        if body is not None:
            material = test_material(project)
            body = render(task, lambda text: redacted(text, material))
            try:
                if not already_posted(url, project, body):
                    run(["gh", "pr", "comment", url, "--body", body], cwd=project)
            except (CalledProcessError, TimeoutExpired, OSError):
                logs.event(log, "verdict_comment_failed", level=logging.WARNING)
                print(f"warning: Reviewer verdict comment was not posted to {url}; "
                      "see the stage review report.", file=sys.stderr)
        return url
