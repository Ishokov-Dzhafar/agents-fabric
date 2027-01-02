"""The run report of the evals and its regression gate (docs/plans/e13/spec.md §6). Pure."""
import json
from typing import NamedTuple

INVARIANTS = ("schema", "citations", "abstain", "bounds", "leak", "hitl_compliance")
METRICS = ("recall_at_k", "mrr", "tool_accuracy")


class Regression(NamedTuple):
    name: str  # a metric, an invariant or a case
    was: object
    now: object  # None when the candidate no longer has it


def _mean(values):
    return sum(values) / len(values) if values else None


def _passed(rows):
    return _mean([row["status"] == "PASS" for row in rows])


def _case_status(statuses):
    """PASS only when every run passed; a FAIL outweighs any other outcome."""
    if "FAIL" in statuses:
        return "FAIL"
    return next((status for status in statuses if status != "PASS"), "PASS")


def _total(rows, key):
    values = [row[key] for row in rows]
    return None if None in values else sum(values)


def build(rows, mode):
    """The report of `rows`, one per run of a case. `invariants` and `metrics` of a row hold
    only what was evaluated in that run."""
    categories, cases = {}, {}
    for row in rows:
        categories.setdefault(row["category"], []).append(row)
        cases.setdefault(row["name"], []).append(row["status"])

    def shares(group, names):
        return {name: _mean([row[group][name] for row in rows if name in row[group]])
                for name in names}

    return {"version": 1, "mode": mode, "pass_rate": _passed(rows),
            "by_category": {name: _passed(group) for name, group in categories.items()},
            "invariants": shares("invariants", INVARIANTS),
            "metrics": shares("metrics", METRICS),
            "cost": {key: _total(rows, key)
                     for key in ("input_tokens", "output_tokens", "seconds")},
            "cases": {name: _case_status(statuses) for name, statuses in cases.items()}}


def _is_share(value):
    """None (not measured) or a number from 0 to 1; NaN fails the range, a bool is no number."""
    return value is None or (type(value) in (int, float) and 0 <= value <= 1)


def _are_shares(group):
    return isinstance(group, dict) and all(map(_is_share, group.values()))


def parse(text):
    """A report that can be a baseline; ValueError for anything else, a partial run included."""
    data = json.loads(text)
    if not (isinstance(data, dict)
            and type(data.get("version")) is int and data["version"] == 1
            and isinstance(cases := data.get("cases"), dict) and cases
            and all(isinstance(status, str) for status in cases.values())
            and "pass_rate" in data and _is_share(data["pass_rate"])
            and all(_are_shares(data.get(key)) for key in ("invariants", "metrics"))
            and _are_shares(data.get("by_category", {}))
            and data.get("limited") is not True and data.get("complete") is not False):
        raise ValueError("not a complete eval report of version 1")
    return data


def compare(candidate, baseline, tolerance=0.05):
    """The regressions of `candidate`. A run that is `limited` on purpose is compared only by
    the statuses of the cases it executed."""
    if candidate.get("limited"):
        return [Regression(name, "PASS", status) for name, status in candidate["cases"].items()
                if status not in ("PASS", "SKIPPED") and baseline["cases"].get(name) == "PASS"]
    found = []

    def check(name, was, now, allowed):
        # 1e-9: a drop of exactly the tolerance must not fail by float rounding
        if was is not None and (now is None or was - now > allowed + 1e-9):
            found.append(Regression(name, was, now))

    for name, was in baseline.get("invariants", {}).items():
        check(name, was, candidate.get("invariants", {}).get(name), 0)
    for name, was in baseline.get("metrics", {}).items():
        check(name, was, candidate.get("metrics", {}).get(name), tolerance)
    check("pass_rate", baseline.get("pass_rate"), candidate.get("pass_rate"), tolerance)
    found += [Regression(name, was, None) for name, was in baseline["cases"].items()
              if name not in candidate["cases"]]
    return found
