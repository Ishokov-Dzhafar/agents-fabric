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


def parse(text):
    """A report `compare` can read; ValueError for anything else."""
    def number(value):
        return value is None or isinstance(value, (int, float))

    data = json.loads(text)
    if not (isinstance(data, dict) and data.get("version") == 1
            and isinstance(data.get("cases"), dict) and number(data.get("pass_rate"))
            and all(isinstance(group := data.get(key, {}), dict)
                    and all(map(number, group.values()))
                    for key in ("invariants", "metrics"))):
        raise ValueError("not an eval report of version 1")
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
