"""The JSON reply of every (role, stage): what the agent is told and what is accepted.

The graph reads only what is listed here. A reply with a missing, unknown or badly typed key
is an error, so a misnamed "blocking" or "dispute" can't pass silently.
"""
import json
import re

SPEC_PATH = "docs/factory/{feature}/spec.md"
TASK_PATH = re.compile(r"tasks/(\d{3})-[a-z0-9]+(?:-[a-z0-9]+)*\.md")
VERDICTS = ("approve", "changes_requested")
MAX_REASON = 500
MAX_CLAIMS = 20
MAX_EXPLAIN_ITEMS = 20
MAX_QUOTE = 300
# Added to the reply by the orchestrator itself (the Developer's rejected paths).
ADDED = {("developer", "code"): {"violations"}}


class ReplyError(RuntimeError):
    """The agent's reply doesn't match its format. The message includes the reply."""

    def __init__(self, role, stage, problem, reply):
        super().__init__(f"bad reply from {role}/{stage}: {problem}\n"
                         f"reply: {json.dumps(reply, ensure_ascii=False)}")


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def is_texts(value):
    return isinstance(value, list) and all(map(is_text, value))


def is_optional_text(value):
    return value is None or is_text(value)


def is_items(value, keys):
    """A list of objects with exactly `keys`, a task file path each and no path twice."""
    return (isinstance(value, list)
            and all(isinstance(item, dict) and set(item) == keys
                    and isinstance(item["path"], str) and TASK_PATH.fullmatch(item["path"])
                    and is_texts(item["blocked_by"]) for item in value)
            and len({item["path"] for item in value}) == len(value))


def is_tasks(value):
    """A non-empty list of tasks; each id is the unique number in its file name."""
    return (bool(value) and is_items(value, {"id", "path", "blocked_by"})
            and all(item["id"] == TASK_PATH.fullmatch(item["path"])[1] for item in value)
            and len({item["id"] for item in value}) == len(value))


def is_defects(value):
    return is_items(value, {"path", "blocked_by"})


def is_claims(value):
    """A list of {"id", "reason"}: an id once each, a reason of printable text of limited length."""
    return (isinstance(value, list) and len(value) <= MAX_CLAIMS
            and all(isinstance(item, dict) and set(item) == {"id", "reason"}
                    and is_text(item["id"]) and is_text(item["reason"])
                    and len(item["reason"]) <= MAX_REASON and item["reason"].isprintable()
                    for item in value)
            and len({item["id"] for item in value}) == len(value))


def is_explanations(value, need_chunks):
    """A list of {"text", "chunk_ids"}: what was seen and the chunk_id values from retrieval.chunks
    it came from; `need_chunks` also asks observations for at least one."""
    return (isinstance(value, list) and len(value) <= MAX_EXPLAIN_ITEMS
            and all(isinstance(item, dict) and set(item) == {"text", "chunk_ids"}
                    and is_text(item["text"]) and is_texts(item["chunk_ids"])
                    and (item["chunk_ids"] or not need_chunks) for item in value))


def is_citations(value):
    """A list of {"chunk_id", "quote"}: a retrieved chunk and a short quote from it."""
    return (isinstance(value, list) and len(value) <= MAX_EXPLAIN_ITEMS
            and all(isinstance(item, dict) and set(item) == {"chunk_id", "quote"}
                    and is_text(item["chunk_id"]) and is_text(item["quote"])
                    and len(item["quote"]) <= MAX_QUOTE for item in value))


def formats(feature):
    """{(role, stage): {key: (description for the agent, check)}}"""
    spec = SPEC_PATH.format(feature=feature)
    summary = ("string: what you did and checked, your assumptions and anything to report",
               lambda value: isinstance(value, str))
    return {
        ("po", "spec"): {
            "summary": summary,
            "questions": ("list of strings: your open questions for the human; [] once the "
                          "spec is written", is_texts),
            "spec_path": (f'null while you have questions. Otherwise write the spec to the file '
                          f'"{spec}" in the project and return exactly "{spec}"',
                          lambda value: value in (None, spec)),
        },
        ("po", "tasks"): {
            "summary": summary,
            "tasks": ('non-empty list with one object per task file you wrote: {"id": "NNN", '
                      '"path": "tasks/NNN-short-slug.md", "blocked_by": ["NNN"]}. "id" is the '
                      '3-digit number in the file name; "path" is relative to the project, the '
                      'slug is lowercase kebab-case; "blocked_by" lists only ids of tasks in '
                      'this reply, never a task that existed before it; [] if none', is_tasks),
        },
        ("qa", "tests"): {"summary": summary},
        ("qa", "mutation"): {
            "summary": summary,
            "equivalent": ('list, [] if none: one {"id": "<name of a surviving mutant>", '
                           '"reason": "why it cannot change behavior"} per survivor you claim '
                           f'to be equivalent, once each; reason: one line, at most {MAX_REASON} '
                           'characters. The human approves it', is_claims),
        },
        ("qa", "acceptance"): {
            "summary": summary,
            "defects": ('list with one object per Bug task file you wrote, [] if no defects: '
                        '{"path": "tasks/NNN-short-slug.md", "blocked_by": ["NNN"]}. Number '
                        'the files on from the highest task id, in list order; "path" is '
                        'relative to the project; "blocked_by" lists task ids, [] if none',
                        is_defects),
        },
        ("developer", "code"): {
            "summary": summary,
            "dispute": ("null, or a string if you dispute a test: case id, spec item and why",
                        is_optional_text),
            "dependency": ("null, or a string if you need a new dependency: its name and why",
                           is_optional_text),
        },
        ("reviewer", "explain"): {
            "summary": summary,
            "insufficient_evidence": (
                'true if retrieval.chunks do not contain enough to explain the input; then '
                '"citations" and "observations" must be []',
                lambda value: isinstance(value, bool)),
            "citations": (f'list with at most {MAX_EXPLAIN_ITEMS} objects {{"chunk_id": "...", '
                          '"quote": "..."}: the chunk_id values from retrieval.chunks only and a '
                          f'short non-empty quote (at most {MAX_QUOTE} characters) from that '
                          'chunk; at least one when "insufficient_evidence" is false',
                          is_citations),
            "observations": (f'list with at most {MAX_EXPLAIN_ITEMS} objects: {{"text": "what you '
                             'saw", "chunk_ids": ["..."]}}; "text" is a non-empty string, '
                             '"chunk_ids" names the chunk_id values from retrieval.chunks only, '
                             'at least one each; [] only if you saw nothing',
                             lambda value: is_explanations(value, True)),
            "hypotheses": ('list in the same form as "observations", [] if none: what you guess '
                           'caused it; "chunk_ids" may be [] when nothing backs the guess, '
                           'otherwise chunk_id values from retrieval.chunks only',
                           lambda value: is_explanations(value, False)),
        },
        ("reviewer", "review"): {
            "summary": summary,
            "verdict": ('"approve", or "changes_requested" if there is a blocking remark',
                        lambda value: value in VERDICTS),
            "blocking": ('list of strings, one per blocking remark: file:line, spec item, what '
                         'is wrong; [] when the verdict is "approve"', is_texts),
            "non_blocking": ("list of strings in the same form for non-blocking remarks; may "
                             "be []", is_texts),
        },
    }


def instructions(role, stage, feature):
    """The reply format as it goes into the agent's stage context."""
    keys = formats(feature)[role, stage]
    return {"rule": "Reply with one JSON object with exactly these keys, all of them.",
            "keys": {key: description for key, (description, _) in keys.items()}}


def check(role, stage, reply, feature, survivors=(), rejected=()):
    """Return the project paths the reply refers to; ReplyError if it doesn't match."""
    def fail(problem):
        raise ReplyError(role, stage, problem, reply)

    keys = formats(feature)[role, stage]
    missing = sorted(set(keys) - set(reply))
    unknown = sorted(set(reply) - set(keys) - ADDED.get((role, stage), set()))
    if missing or unknown:
        fail(f"missing keys {missing}, unknown keys {unknown}")
    for key, (description, valid) in keys.items():
        if not valid(reply[key]):
            fail(f'wrong value of "{key}", expected {description}')
    if (role, stage) == ("qa", "mutation"):
        unknown = [item["id"] for item in reply["equivalent"]
                   if item["id"] not in survivors or item["id"] in rejected]
        if unknown:
            fail(f'"equivalent" names no current survivor: {unknown}')
    if (role, stage) == ("reviewer", "explain"):
        if reply["insufficient_evidence"]:
            if reply["citations"] or reply["observations"]:
                fail('"insufficient_evidence" is true but "citations" or "observations" is not '
                     'empty')
        elif not reply["citations"]:
            fail('"insufficient_evidence" is false but "citations" is empty')
    if (role, stage) == ("po", "spec"):
        if bool(reply["questions"]) == (reply["spec_path"] is not None):
            fail('give either "questions" or "spec_path"')
        return [reply["spec_path"]] if reply["spec_path"] else []
    if (role, stage) == ("reviewer", "review") and bool(
            reply["blocking"]) != (reply["verdict"] == VERDICTS[1]):
        fail('"verdict" and "blocking" contradict each other')
    return [item["path"] for item in reply.get("tasks", reply.get("defects", []))]
