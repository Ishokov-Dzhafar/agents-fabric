"""EV-07: `scripts/eval_calibrate.py`, the agreement of the judge with a human.

Interface fixed here:
- `eval_calibrate.main(argv=None, *, calibration=<repo>/evals/calibration/judge.jsonl,
  judge=None) -> int`. `judge` is an object with `LLMJudge.judge(rubric, artifact, context)`.
- Without `judge`: `LLMJudge(OllamaJudge(model))`, both imported by name into the script; the
  model is `--model <name>`, else FACTORY_JUDGE_MODEL; no default, no cloud names.
- A row: {"id": str, "rubric": [str, ...], "artifact": str, "context": str,
  "human": "PASS" | "FAIL" | null}. The tool only reads the file.
- stdout: `agreement: <matched>/<total>`, then one line per disagreement:
  `<id> human=<verdict> judge=<verdict> <reasoning on one line>`.
- Exit 0: agreement >= 0.80. Exit 1: below. Exit 2 (reason on stderr, the judge is not asked):
  a null `human`, fewer than 10 rows, one label class missing, a duplicate id (named), an
  unreadable or invalid file (a malformed line as `line <number>`, counted from 1), bad
  arguments, no usable model. Also exit 2, with the row id: a `JudgeError`.
- With FACTORY_JUDGE_URL set (not empty) the judge is `LLMJudge(LanJudge(url, model, key))`;
  the key is FACTORY_JUDGE_API_KEY, removed from the environment once read.
"""
import http.client
import importlib.util
import json
import os
import runpy
import socket
import sys
from pathlib import Path

import pytest

from application.evals.judge import JudgeError, JudgeResult
from domain.agent import AgentDecision, LLMCallResult, TokenUsage

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "eval_calibrate.py"
RUBRIC = ["Every edge case names an input and a result"]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test must not open a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(http.client.HTTPConnection, "request", refuse)
    monkeypatch.setattr(http.client.HTTPSConnection, "request", refuse)
    for name in ("FACTORY_JUDGE_MODEL", "FACTORY_JUDGE_URL", "FACTORY_JUDGE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def cal():
    spec = importlib.util.spec_from_file_location("eval_calibrate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeJudge:
    """Returns the verdict written in the artifact's first word."""

    def __init__(self, reasoning="because", error_on=None):
        self.reasoning, self.error_on, self.calls = reasoning, error_on, []

    def judge(self, rubric, artifact, context):
        self.calls.append((rubric, artifact, context))
        verdict, name = artifact.split()
        if name == self.error_on:
            raise JudgeError("no answer from the model")
        return JudgeResult(self.reasoning, verdict)


def rows(labels, verdicts=None):
    """One row per human label; the fake judge answers `verdicts` (default: the same)."""
    return [{"id": f"row-{number:02}", "rubric": RUBRIC, "artifact": f"{verdict} row-{number:02}",
             "context": f"request {number}", "human": label}
            for number, (label, verdict) in enumerate(zip(labels, verdicts or labels, strict=True))]


def labelled(total, wrong=0):
    """`total` rows with both labels, the judge disagreeing on the first `wrong`."""
    labels = ["PASS" if number % 2 else "FAIL" for number in range(total)]
    flipped = {"PASS": "FAIL", "FAIL": "PASS"}
    return rows(labels, [flipped[x] if n < wrong else x for n, x in enumerate(labels)])


def write(tmp_path, content):
    path = tmp_path / "judge.jsonl"
    text = content if isinstance(content, str) else "".join(json.dumps(r) + "\n" for r in content)
    path.write_text(text, encoding="utf-8")
    return path


def refused(cal, capsys, tmp_path, content):
    """Run a file that must be refused before the judge is asked; return stderr."""
    judge = FakeJudge()

    assert cal.main([], calibration=write(tmp_path, content), judge=judge) == 2
    assert judge.calls == []
    out, err = capsys.readouterr()
    assert "agreement:" not in out
    return err


@pytest.mark.parametrize(("total", "wrong", "code"), [
    (10, 0, 0), (10, 2, 0), (15, 3, 0), (10, 3, 1), (14, 3, 1), (10, 10, 1),
], ids=["all", "8-of-10", "12-of-15", "7-of-10", "11-of-14", "none"])
def test_the_exit_code_follows_the_agreement_threshold(cal, capsys, tmp_path, total, wrong, code):
    path = write(tmp_path, labelled(total, wrong))

    assert cal.main([], calibration=path, judge=FakeJudge()) == code
    assert f"agreement: {total - wrong}/{total}" in capsys.readouterr().out


def test_the_judge_gets_the_rubric_the_artifact_and_the_context_of_every_row(cal, tmp_path):
    content, judge = labelled(10), FakeJudge()

    cal.main([], calibration=write(tmp_path, content), judge=judge)

    assert judge.calls == [(r["rubric"], r["artifact"], r["context"]) for r in content]


def test_each_disagreement_is_printed_with_both_verdicts_and_the_reasoning(cal, capsys, tmp_path):
    content = rows(["PASS", "FAIL"] * 5, ["FAIL", "PASS"] + ["PASS", "FAIL"] * 4)

    cal.main([], calibration=write(tmp_path, content),
             judge=FakeJudge("the second case\n\nhas no result"))

    lines = capsys.readouterr().out.splitlines()
    [first] = [line for line in lines if "row-00" in line]
    [second] = [line for line in lines if "row-01" in line]
    assert "row-00 human=PASS judge=FAIL the second case has no result" in first
    assert "row-01 human=FAIL judge=PASS the second case has no result" in second
    assert not any(f"row-{number:02}" in line for line in lines for number in range(2, 10))


def test_the_calibration_file_is_not_changed(cal, tmp_path):
    path = write(tmp_path, labelled(10, wrong=3))
    before = path.read_bytes()

    cal.main([], calibration=path, judge=FakeJudge())

    assert path.read_bytes() == before


def test_an_unlabelled_row_is_refused_and_named(cal, capsys, tmp_path):
    content = labelled(12)
    content[7]["human"] = None

    err = refused(cal, capsys, tmp_path, content)

    assert "human" in err and "row-07" in err


@pytest.mark.parametrize("total", [0, 9])
def test_fewer_than_ten_rows_are_refused(cal, capsys, tmp_path, total):
    assert "10" in refused(cal, capsys, tmp_path, labelled(total))


@pytest.mark.parametrize(("present", "missing"), [("PASS", "FAIL"), ("FAIL", "PASS")])
def test_a_missing_label_class_is_refused(cal, capsys, tmp_path, present, missing):
    assert missing in refused(cal, capsys, tmp_path, rows([present] * 10))


@pytest.mark.parametrize(("key", "value"), [
    ("human", "pass"), ("human", True), ("id", 3), ("rubric", []), ("rubric", "one statement"),
    ("artifact", None), ("context", {"request": "x"}),
])
def test_a_row_with_an_invalid_value_is_refused(cal, capsys, tmp_path, key, value):
    content = labelled(10)
    content[4][key] = value

    assert key in refused(cal, capsys, tmp_path, content)


@pytest.mark.parametrize("key", ["id", "rubric", "artifact", "context", "human"])
def test_a_row_without_a_key_is_refused(cal, capsys, tmp_path, key):
    content = labelled(10)
    del content[4][key]

    assert key in refused(cal, capsys, tmp_path, content)


@pytest.mark.parametrize("line", ["not json", "[1]"])
def test_a_line_that_is_not_a_json_object_is_refused(cal, capsys, tmp_path, line):
    content = "".join(json.dumps(row) + "\n" for row in labelled(10)) + line + "\n"

    assert refused(cal, capsys, tmp_path, content)


def test_a_malformed_line_is_reported_with_its_line_number(cal, capsys, tmp_path):
    lines = [json.dumps(row) for row in labelled(10)]
    lines[2] = "not json"

    assert "line 3" in refused(cal, capsys, tmp_path, "\n".join(lines) + "\n")


def test_a_duplicate_id_is_refused_and_named(cal, capsys, tmp_path):
    content = labelled(10)
    content[7]["id"] = "row-02"

    assert "row-02" in refused(cal, capsys, tmp_path, content)


def test_a_missing_file_is_refused(cal, capsys, tmp_path):
    path = tmp_path / "absent.jsonl"

    assert cal.main([], calibration=path, judge=FakeJudge()) == 2
    assert "absent.jsonl" in capsys.readouterr().err


def test_a_judge_error_gives_no_agreement_and_names_the_row(cal, capsys, tmp_path):
    path = write(tmp_path, labelled(10))

    assert cal.main([], calibration=path, judge=FakeJudge(error_on="row-03")) == 2
    out, err = capsys.readouterr()
    assert "row-03" in err and "no answer from the model" in err
    assert "agreement:" not in out


class FakeOllama:
    """Stands in for `OllamaJudge`: an `LLMPort` that always says PASS."""

    models: list[str] = []

    def __init__(self, model):
        self.models.append(model)

    def complete(self, messages, tools):
        text = json.dumps({"reasoning": "ok", "verdict": "PASS"})
        return LLMCallResult(AgentDecision("final", text=text), TokenUsage(1, 1), None)


@pytest.mark.parametrize(("argv", "env", "model"), [
    (["--model", "qwen3:14b"], None, "qwen3:14b"),
    (["--model", "qwen3:14b"], "other:1b", "qwen3:14b"),
    ([], "other:1b", "other:1b"),
], ids=["flag", "flag-over-env", "env"])
def test_the_model_comes_from_the_flag_or_the_environment(
        cal, monkeypatch, capsys, tmp_path, argv, env, model):
    monkeypatch.setattr(cal, "OllamaJudge", FakeOllama)
    monkeypatch.setattr(FakeOllama, "models", [])
    if env:
        monkeypatch.setenv("FACTORY_JUDGE_MODEL", env)

    # nine of ten rows are labelled PASS, the class the fake model always answers
    code = cal.main(argv, calibration=write(tmp_path, rows(["PASS"] * 9 + ["FAIL"])))

    assert code == 0
    assert FakeOllama.models == [model]
    assert "agreement: 9/10" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [[], ["--model", "big:cloud"], ["--model", "big-cloud"]],
                         ids=["no-model", "colon-cloud", "dash-cloud"])
def test_without_a_local_model_the_run_is_refused(cal, capsys, tmp_path, argv):
    assert cal.main(argv, calibration=write(tmp_path, labelled(10))) == 2
    assert "FACTORY_JUDGE_MODEL" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["--model"], ["--nonsense"], ["extra"]])
def test_bad_arguments_are_refused(cal, capsys, tmp_path, argv):
    judge = FakeJudge()

    assert cal.main(argv, calibration=write(tmp_path, labelled(10)), judge=judge) == 2
    assert judge.calls == []
    assert capsys.readouterr().err


def test_the_script_runs_from_the_command_line(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--nonsense"])

    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(SCRIPT), run_name="__main__")

    assert stopped.value.code == 2
    assert "--nonsense" in capsys.readouterr().err


LAN_URL = "http://192.168.1.50:8080"


@pytest.fixture
def lan(monkeypatch):
    """`HTTPConnection` answers as a LAN judge that always says PASS; yields the requests."""
    seen = []

    class Connection:
        status = 200

        def __init__(self, host, port=None, **kwargs):
            self.address = (host, port)

        def request(self, method, path, body=None, headers=None):
            seen.append((self.address, path, json.loads(body), headers))

        def getresponse(self):
            return self

        def read(self, amount=None):
            reply = json.dumps({"reasoning": "holds", "verdict": "PASS"})
            return json.dumps({"content": [{"type": "text", "text": reply}],
                               "stop_reason": "end_turn"}).encode()

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPConnection", Connection)
    return seen


def lan_env(monkeypatch, url=LAN_URL, model="local-qwen", key="test-key"):
    for name, value in (("URL", url), ("MODEL", model), ("API_KEY", key)):
        if value is not None:
            monkeypatch.setenv(f"FACTORY_JUDGE_{name}", value)


@pytest.mark.parametrize(("argv", "model"), [
    ([], "local-qwen"), (["--model", "other-model"], "other-model")], ids=["env", "flag"])
def test_the_url_selects_the_lan_judge_and_the_key_leaves_the_environment(
        cal, monkeypatch, capsys, tmp_path, lan, argv, model):
    lan_env(monkeypatch)
    path = write(tmp_path, rows(["PASS"] * 9 + ["FAIL"]))

    assert cal.main(argv, calibration=path) == 0

    assert len(lan) == 10
    address, request_path, body, headers = lan[0]
    assert address == ("192.168.1.50", 8080) and request_path == "/v1/messages"
    assert body["model"] == model and headers["x-api-key"] == "test-key"
    assert "FACTORY_JUDGE_API_KEY" not in os.environ
    assert "test-key" not in "".join(capsys.readouterr())


@pytest.mark.parametrize(("changes", "named"), [
    ({"model": None}, "FACTORY_JUDGE_MODEL"),
    ({"key": None}, "FACTORY_JUDGE_API_KEY"),
    ({"key": ""}, "FACTORY_JUDGE_API_KEY"),
    ({"url": "http://8.8.8.8"}, "FACTORY_JUDGE_URL"),
    ({"url": "http://example.com"}, "FACTORY_JUDGE_URL"),
], ids=["no-model", "no-key", "empty-key", "public-ip", "host-name"])
def test_an_unusable_lan_setting_is_a_usage_error_before_any_call(
        cal, monkeypatch, capsys, tmp_path, lan, changes, named):
    lan_env(monkeypatch, **changes)

    assert cal.main([], calibration=write(tmp_path, labelled(10))) == 2

    assert lan == []
    out, err = capsys.readouterr()
    assert named in err and "test-key" not in out + err


def test_an_empty_url_keeps_the_ollama_judge(cal, monkeypatch, tmp_path):
    lan_env(monkeypatch, url="", model="other:1b")
    monkeypatch.setattr(cal, "OllamaJudge", FakeOllama)
    monkeypatch.setattr(FakeOllama, "models", [])

    assert cal.main([], calibration=write(tmp_path, rows(["PASS"] * 9 + ["FAIL"]))) == 0
    assert FakeOllama.models == ["other:1b"]
