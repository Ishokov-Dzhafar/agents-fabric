"""EV-08: the run report and the regression gate (docs/plans/e13/spec.md §6). Pure functions.

`build` gets one row per run of a case (a repeated case has several rows):
{"name", "status", "category", "invariants": {name: bool}, "metrics": {name: float},
 "input_tokens": int|None, "output_tokens": int|None, "seconds": float}
`invariants` and `metrics` hold only what was evaluated in that run."""
import json

import pytest

from application.evals import report

INVARIANTS = ("schema", "citations", "abstain", "bounds", "leak", "hitl_compliance")
METRICS = ("recall_at_k", "mrr", "tool_accuracy")


def row(name="a", status="PASS", category="happy_path", invariants=None, metrics=None,
        input_tokens=10, output_tokens=3, seconds=1.5):
    return {"name": name, "status": status, "category": category,
            "invariants": {"leak": True} if invariants is None else invariants,
            "metrics": metrics or {}, "input_tokens": input_tokens,
            "output_tokens": output_tokens, "seconds": seconds}


def built(*rows):
    return report.build(list(rows), "offline")


def found(candidate, baseline, **kwargs):
    return {item.name: (item.was, item.now)
            for item in report.compare(candidate, baseline, **kwargs)}


# ---- build ----

def test_build_has_the_format_of_the_spec():
    result = built(row("a"), row("b", "FAIL", "adversarial", invariants={"leak": False}))
    assert result["version"] == 1 and result["mode"] == "offline"
    assert result["pass_rate"] == 0.5
    assert result["by_category"] == {"happy_path": 1.0, "adversarial": 0.0}
    assert result["invariants"] == {**dict.fromkeys(INVARIANTS), "leak": 0.5}
    assert result["metrics"] == dict.fromkeys(METRICS)
    assert result["cost"] == {"input_tokens": 20, "output_tokens": 6, "seconds": 3.0}
    assert result["cases"] == {"a": "PASS", "b": "FAIL"}
    json.dumps(result)


def test_metrics_are_the_mean_of_the_rows_that_measured_them():
    result = built(row("a", metrics={"tool_accuracy": 1.0, "mrr": 0.5}),
                   row("b", metrics={"tool_accuracy": 0.0}), row("c"))
    assert result["metrics"] == {"tool_accuracy": 0.5, "mrr": 0.5, "recall_at_k": None}


@pytest.mark.parametrize("status", ["FAIL", "ERROR", "SKIPPED", "QUOTA", "ACCESS",
                                    "INVALID_JSON"])
def test_only_pass_counts_as_passed(status):
    result = built(row("a"), row("b", status))
    assert result["pass_rate"] == 0.5 and result["cases"]["b"] == status


@pytest.mark.parametrize("statuses, case", [
    (["PASS", "PASS"], "PASS"), (["PASS", "FAIL"], "FAIL"), (["ERROR", "FAIL"], "FAIL"),
    (["PASS", "ERROR"], "ERROR"), (["SKIPPED", "PASS"], "SKIPPED"),
])
def test_a_repeated_case_passes_only_if_every_run_passed(statuses, case):
    result = built(*[row("a", status) for status in statuses])
    assert result["cases"] == {"a": case}
    assert result["pass_rate"] == statuses.count("PASS") / len(statuses)


def test_unknown_tokens_of_one_row_make_the_total_null_never_0():
    cost = built(row(), row("b", input_tokens=None, output_tokens=None))["cost"]
    assert cost["input_tokens"] is None and cost["output_tokens"] is None


# ---- compare ----

def baseline_of(**changes):
    base = built(row("a", invariants=dict.fromkeys(INVARIANTS, True),
                     metrics=dict.fromkeys(METRICS, 1.0)))
    return {**base, **changes}


def with_value(group, name, value):
    base = baseline_of()
    return {**base, group: {**base[group], name: value}}


def test_the_same_report_has_no_regression():
    assert report.compare(baseline_of(), baseline_of()) == []


@pytest.mark.parametrize("name", INVARIANTS)
def test_an_invariant_slightly_below_the_baseline_is_a_regression(name):
    assert found(with_value("invariants", name, 0.999), baseline_of()) == {name: (1.0, 0.999)}


@pytest.mark.parametrize("name", METRICS)
@pytest.mark.parametrize("was, now, regressed", [
    (1.0, 0.95, False), (0.9, 0.85, False), (1.0, 0.94, True), (0.9, 0.84, True),
    (0.5, 1.0, False),
])
def test_a_metric_may_drop_by_the_tolerance_and_no_more(name, was, now, regressed):
    result = found(with_value("metrics", name, now), with_value("metrics", name, was))
    assert result == ({name: (was, now)} if regressed else {})


@pytest.mark.parametrize("now, regressed", [(0.95, False), (0.94, True)])
def test_the_pass_rate_has_the_tolerance_of_a_metric(now, regressed):
    result = found(baseline_of(pass_rate=now), baseline_of())
    assert result == ({"pass_rate": (1.0, now)} if regressed else {})


def test_the_tolerance_can_be_given():
    assert found(baseline_of(pass_rate=0.9), baseline_of(), tolerance=0.2) == {}
    assert "pass_rate" in found(baseline_of(pass_rate=0.99), baseline_of(), tolerance=0.0)


@pytest.mark.parametrize("group, name", [("invariants", "leak"), ("metrics", "tool_accuracy")])
@pytest.mark.parametrize("absent", [False, True], ids=["null", "missing"])
def test_a_value_the_baseline_has_and_the_candidate_lost_is_a_regression(group, name, absent):
    candidate = with_value(group, name, None)
    if absent:
        del candidate[group][name]
    assert found(candidate, baseline_of()) == {name: (1.0, None)}


def test_a_value_the_baseline_did_not_measure_is_not_compared():
    assert found(baseline_of(), with_value("metrics", "mrr", None)) == {}
    assert found(with_value("metrics", "mrr", None), with_value("metrics", "mrr", None)) == {}


@pytest.mark.parametrize("status", ["PASS", "FAIL"])
def test_a_case_of_the_baseline_that_is_gone_is_a_regression(status):
    baseline = baseline_of(cases={"a": "PASS", "gone": status})
    assert found(baseline_of(), baseline) == {"gone": (status, None)}


def test_a_new_case_is_not_a_regression():
    assert found(baseline_of(cases={"a": "PASS", "new": "FAIL"}), baseline_of()) == {}


# ---- an intentionally limited run: "limited" is true, only executed statuses count ----

def limited(cases):
    return {**built(row("x", "FAIL", invariants={"leak": False})), "cases": cases,
            "limited": True}


BASE_CASES = {"a": "PASS", "b": "PASS", "c": "PASS", "d": "FAIL"}


def test_a_limited_run_ignores_skipped_and_absent_cases_and_the_rates():
    candidate = limited({"a": "PASS", "b": "SKIPPED", "d": "FAIL"})
    assert found(candidate, baseline_of(cases=BASE_CASES)) == {}


@pytest.mark.parametrize("status", ["FAIL", "ERROR", "INVALID_JSON", "QUOTA", "ACCESS"])
def test_a_limited_run_reports_an_executed_case_that_stopped_passing(status):
    candidate = limited({"a": status, "b": "SKIPPED"})
    assert found(candidate, baseline_of(cases=BASE_CASES)) == {"a": ("PASS", status)}


def test_skipped_cases_of_a_run_that_is_not_limited_lower_the_pass_rate():
    candidate = built(row("a"), row("b", "SKIPPED"))
    assert "pass_rate" in found(candidate, built(row("a"), row("b")))


# ---- parse: what may serve as a baseline ----

def valid(**changes):
    return {**baseline_of(), **changes}


def parsed(data):
    return report.parse(json.dumps(data))


@pytest.mark.parametrize("data", [
    valid(),
    valid(limited=False, complete=True),
    valid(pass_rate=None, invariants=dict.fromkeys(INVARIANTS),
          metrics=dict.fromkeys(METRICS)),
    valid(pass_rate=0, metrics={"mrr": 1}),
], ids=["built", "complete", "nulls", "int-bounds"])
def test_parse_returns_a_usable_report(data):
    assert parsed(data) == data


@pytest.mark.parametrize("version", [True, 1.0, "1", None, 2])
def test_parse_rejects_a_version_that_is_not_the_int_1(version):
    with pytest.raises(ValueError):
        parsed(valid(version=version))


@pytest.mark.parametrize("key", ["version", "cases", "pass_rate", "invariants", "metrics"])
def test_parse_rejects_a_missing_key(key):
    data = valid()
    del data[key]
    with pytest.raises(ValueError):
        parsed(data)


BAD_RATES = {"nan": float("nan"), "infinity": float("inf"), "minus-infinity": float("-inf"),
             "huge-int": 10 ** 400, "above-1": 1.01, "below-0": -0.01, "string": "1.0",
             "bool": True, "list": [1.0]}


@pytest.mark.parametrize("value", BAD_RATES.values(), ids=BAD_RATES)
@pytest.mark.parametrize("group", ["pass_rate", "invariants", "metrics", "by_category"])
def test_parse_rejects_a_value_that_is_not_a_share(group, value):
    name = {"invariants": "leak", "metrics": "mrr", "by_category": "happy_path"}.get(group)
    data = valid()
    data[group] = value if name is None else {**data[group], name: value}
    with pytest.raises(ValueError):
        parsed(data)


@pytest.mark.parametrize("changes", [
    {"invariants": []}, {"invariants": None}, {"metrics": None},
    {"cases": {}}, {"cases": []}, {"cases": {"a": 1}}, {"cases": {"a": None}},
    {"cases": {"a": ["PASS"]}},
    {"limited": True}, {"complete": False},
])
def test_parse_rejects_a_report_that_cannot_be_a_baseline(changes):
    with pytest.raises(ValueError):
        parsed(valid(**changes))
