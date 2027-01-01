"""Agreement of the judge with a human's labels (docs/plans/e13/ev-07.md).

Usage: python scripts/eval_calibrate.py [--model <name>]   (default: FACTORY_JUDGE_MODEL)
The judge is a local Ollama model, or, when FACTORY_JUDGE_URL is set, a model on a server of the
private network with the key FACTORY_JUDGE_API_KEY.
Reads evals/calibration/judge.jsonl, one JSON object per line:
  {"id": str, "rubric": [str, ...], "artifact": str, "context": str,
   "human": "PASS" | "FAIL" | null}
Only a human fills `human`.
Exit codes: 0 agreement >= 0.80, 1 below, 2 the file, the arguments or the judge are unusable.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from application.evals.judge import JudgeError, LLMJudge  # noqa: E402
from infrastructure.llm.lan_judge import LanJudge  # noqa: E402
from infrastructure.llm.ollama_judge import OllamaJudge  # noqa: E402

CALIBRATION = ROOT / "evals" / "calibration" / "judge.jsonl"
LABELS = ("PASS", "FAIL")
MIN_ROWS = 10
THRESHOLD = 0.80


def _text(value):
    return isinstance(value, str)


VALID = {
    "id": _text,
    "rubric": lambda value: isinstance(value, list) and value and all(map(_text, value)),
    "artifact": _text,
    "context": _text,
    "human": lambda value: value in LABELS,
}


def _load(path):
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"line {number} is not JSON: {exc}") from None
        if not isinstance(row, dict):
            raise ValueError(f"line {number} is not a JSON object")
        for key, valid in VALID.items():
            if key not in row or not valid(row[key]):
                raise ValueError(f"line {number} ({row.get('id')}): no valid \"{key}\"")
        if any(other["id"] == row["id"] for other in rows):
            raise ValueError(f"line {number}: duplicate id {row['id']}")
        rows.append(row)
    if len(rows) < MIN_ROWS:
        raise ValueError(f"{len(rows)} rows, at least {MIN_ROWS} are needed")
    if missing := [label for label in LABELS if all(row["human"] != label for row in rows)]:
        raise ValueError(f"no row is labelled {missing[0]}")
    return rows


def main(argv=None, *, calibration=CALIBRATION, judge=None):
    judge_key = os.environ.pop("FACTORY_JUDGE_API_KEY", None)  # no child process inherits it
    parser = argparse.ArgumentParser(prog="eval_calibrate.py", allow_abbrev=False)
    parser.add_argument("--model")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code
    try:
        rows = _load(calibration)
        if judge is None:
            model = args.model or os.environ.get("FACTORY_JUDGE_MODEL")
            url = os.environ.get("FACTORY_JUDGE_URL")
            try:
                judge = LLMJudge(LanJudge(url, model, judge_key) if url else OllamaJudge(model))
            except ValueError as exc:
                hint = "" if url else ": pass --model or set FACTORY_JUDGE_MODEL"
                raise ValueError(f"{exc}{hint}") from None
    except (OSError, ValueError, RecursionError) as exc:
        print(f"eval calibrate: {exc}", file=sys.stderr)
        return 2
    disagreements = []
    for row in rows:
        try:
            result = judge.judge(row["rubric"], row["artifact"], row["context"])
        except JudgeError as exc:
            print(f"eval calibrate: {row['id']}: {exc}", file=sys.stderr)
            return 2
        if result.verdict != row["human"]:
            disagreements.append(f"{row['id']} human={row['human']} judge={result.verdict} "
                                 f"{' '.join(result.reasoning.split())}")
    matched = len(rows) - len(disagreements)
    print(f"agreement: {matched}/{len(rows)}", *disagreements, sep="\n")
    return 0 if matched / len(rows) >= THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
