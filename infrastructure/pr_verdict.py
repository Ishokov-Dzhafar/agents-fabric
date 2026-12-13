"""Post the Reviewer verdict as a PR comment. The reviewer text is untrusted: it only appears
inside code spans, one line each, cleaned and cut. Its text is never logged."""
import json
import logging
import unicodedata

from domain.replies import VERDICTS
from infrastructure import logs
from infrastructure.process import CalledProcessError, TimeoutExpired, run

log = logging.getLogger("orchestrator.ports")

MAX_SUMMARY = 600
MAX_REMARK = 300
MAX_REMARKS = 10
DROPPED = ("Cc", "Cf", "Zl", "Zp")


def span(text, limit):
    """One line of code span: no backticks, no control or line-break characters, cut to `limit`."""
    text = "".join(c for c in text.replace("`", "'") if unicodedata.category(c) not in DROPPED)
    if len(text) > limit:
        text = text[:limit - 3] + "..."
    return f"`{text}`"


def remarks(label, items):
    texts = [item for item in items if isinstance(item, str)]
    if not texts:
        return []
    lines = ["", f"**{label}**", *(f"- {span(t, MAX_REMARK)}" for t in texts[:MAX_REMARKS])]
    if len(texts) > MAX_REMARKS:
        lines.append(f"- {len(texts) - MAX_REMARKS} more not shown")
    return lines


def render(task):
    """The comment for task["review"], or None when there is no well-formed review."""
    review = task.get("review")
    if not isinstance(review, dict):
        return None
    verdict, summary = review.get("verdict"), review.get("summary")
    blocking, non_blocking = review.get("blocking"), review.get("non_blocking")
    if (not isinstance(verdict, str) or verdict not in VERDICTS or not isinstance(summary, str)
            or not isinstance(blocking, list) or not isinstance(non_blocking, list)):
        return None
    lines = [f"## Reviewer verdict: {verdict}", "",
             f"Stage: review, task {task.get('id')} ({task.get('path')})", "",
             span(summary, MAX_SUMMARY),
             *remarks("Blocking", blocking), *remarks("Non-blocking", non_blocking)]
    return "\n".join(lines)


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
            try:
                if not already_posted(url, project, body):
                    run(["gh", "pr", "comment", url, "--body", body], cwd=project)
            except (CalledProcessError, TimeoutExpired, OSError):
                logs.event(log, "verdict_comment_failed", level=logging.WARNING)
        return url
