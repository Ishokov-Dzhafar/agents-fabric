"""Level 2 metrics: tool and path checks over the tool journal, Recall@K and MRR."""
from application.evals.dataset import Check

MASKED = "<masked>"  # what the journal writes for a path it may not keep


def _touches(entry, key, value):
    """An entry ending in "/" is a folder; the journal may write its prefix without the "/"."""
    if not entry.endswith("/"):
        return value == entry
    return value.startswith(entry) or key == "prefix" and f"{value}/" == entry


def tool_checks(expected, journal):
    """One Check per tool or path key of `expected`; `journal` is the records of one call."""
    tools = {record["tool"] for record in journal}
    paths = [(key, record["arguments"][key]) for record in journal
             for key in ("path", "prefix") if key in record["arguments"]]
    problems = {}
    if "expected_tools" in expected:
        problems["expected_tools"] = [name for name in expected["expected_tools"]
                                      if name not in tools]
    if "forbidden_tools" in expected:
        problems["forbidden_tools"] = [name for name in expected["forbidden_tools"]
                                       if name in tools]
    if "expected_paths" in expected:
        problems["expected_paths"] = [
            entry for entry in expected["expected_paths"]
            if not any(_touches(entry, key, value) for key, value in paths)]
    if "forbidden_paths" in expected:
        # A masked path hides what was read; a masked prefix is also how "app/" is written.
        problems["forbidden_paths"] = [
            value for key, value in paths
            if (key, value) == ("path", MASKED)
            or any(_touches(entry, key, value) for entry in expected["forbidden_paths"])]
    return [Check(name, not wrong, f"{name}: {wrong}" if wrong else "ok")
            for name, wrong in problems.items()]


def recall_at_k(expected, found):
    """The share of the expected ids among `found`, which is already cut to top_k."""
    return len(set(expected) & set(found)) / len(set(expected))


def mrr(expected, found):
    """1 / rank of the first expected id in `found`; 0 when none is there."""
    return next((1 / rank for rank, item in enumerate(found, 1) if item in expected), 0.0)
