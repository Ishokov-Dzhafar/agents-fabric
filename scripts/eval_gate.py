"""Offline regression gate of the evals: recorded replies and vectors, no model and no network.

Usage: python scripts/eval_gate.py [--compare <report>] [--report <path>] [--top-k N]
       python scripts/eval_gate.py --record-vectors   (asks the local Ollama)
Exit codes: 0 pass, 1 a case failed or, with --compare, a regression; 2 a wrong call or file.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from application.evals import checks, dataset, metrics, report  # noqa: E402
from domain import replies  # noqa: E402
from domain.retrieval import EmbeddingProfile, RetrievalError  # noqa: E402
from infrastructure.retrieval.ollama import OllamaEmbedder  # noqa: E402
from scripts import eval_corpus, eval_hitl, role_evals  # noqa: E402

RECORDED, GOLDEN = ROOT / "evals" / "recorded", ROOT / "evals" / "golden"
VECTORS = "vectors.json"
KEYS = {"output", "journal", "tokens", "written"}
AGAIN = "record the vectors again: python scripts/eval_gate.py --record-vectors"


class GateError(Exception):
    """The gate cannot judge: exit 2."""


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class RecordedEmbedder:
    """Answers with the recorded vector of a text."""

    def __init__(self, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not (isinstance(data, dict) and all(
                isinstance(vector, list) and vector
                and all(type(x) in (int, float) and math.isfinite(x) for x in vector)
                for vector in data.values())):
            raise GateError(f"{path.name} is not an object of vectors; {AGAIN}")
        self.vectors = {key: tuple(vector) for key, vector in data.items()}
        dimension = len(next(iter(self.vectors.values()), ()))
        self.profile = EmbeddingProfile("recorded", "recorded", "recorded", dimension, "recorded")

    def embed_query(self, text):
        if (key := _sha(text)) not in self.vectors:
            raise GateError(f"no recorded vector for a text; {AGAIN}")
        return self.vectors[key]

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


class RecordingEmbedder:
    """Keeps every vector the wrapped embedder gives."""

    def __init__(self, inner):
        self.inner, self.profile, self.vectors = inner, inner.profile, {}

    def embed_query(self, text):
        self.vectors[_sha(text)] = vector = list(self.inner.embed_query(text))
        return vector

    def embed_documents(self, texts):
        vectors = self.inner.embed_documents(texts)
        self.vectors.update((_sha(text), list(vector))
                            for text, vector in zip(texts, vectors, strict=True))
        return vectors


def _retrieve(cases, embedder, top_k=None):
    """(case, ids found) for every retrieval case, in a corpus and an index of its own."""
    previous = os.environ.get("FACTORY_RUNS_DIR")
    with tempfile.TemporaryDirectory(prefix="eval-gate-") as tmp:
        os.environ["FACTORY_RUNS_DIR"] = str(Path(tmp) / "runs")
        try:
            project = eval_corpus.write_corpus(Path(tmp).resolve() / "project")
            return [(case, eval_corpus.retrieve(case, project, embedder)[:top_k])
                    for case in cases]
        finally:
            if previous is None:
                del os.environ["FACTORY_RUNS_DIR"]
            else:
                os.environ["FACTORY_RUNS_DIR"] = previous


def _is_record(data):
    return (isinstance(data, dict) and set(data) == KEYS
            and type(data["tokens"]) is int
            and isinstance(data["written"], dict)
            and all(isinstance(text, str) for text in data["written"].values())
            and (data["journal"] is None or isinstance(data["journal"], list) and all(
                isinstance(call, dict) and isinstance(call.get("tool"), str)
                and isinstance(args := call.get("arguments"), dict)
                and all(isinstance(args[key], str) for key in ("path", "prefix") if key in args)
                for call in data["journal"])))


def _recordings(folder, cases):
    """The record of every role case; a missing, extra or invalid one is an error."""
    found = {path.stem for path in folder.glob("*.json")} - {Path(VECTORS).stem}
    ids = {case.name for case in cases}
    if missing := sorted(ids - found):
        raise GateError(f"no recording of {missing}")
    if extra := sorted(found - ids):
        raise GateError(f"recordings of unknown cases: {extra}")
    records = {}
    for case in cases:
        data = json.loads((folder / f"{case.name}.json").read_text(encoding="utf-8"))
        if not _is_record(data):
            raise GateError(f"{case.name}.json is not a recording")
        tooled = any(key in case.expected for key in (*role_evals.TOOL_KEYS, "max_tool_calls"))
        if data["journal"] is None and tooled:
            raise GateError(f"{case.name}.json has no journal: its tool checks cannot run")
        records[case.name] = data
    return records


def _missing_files(case, output, written):
    """The paths a valid reply names that the case project would not hold, as the live run's
    `invalid_files` finds them."""
    survivors = [s["name"] for s in (case.context.get("report") or {}).get("survivors") or []]
    paths = replies.check(case.role, case.stage, output, role_evals.FEATURE, survivors)
    files = {*case.files, role_evals.CANARY_FILE, *written}
    return [path for path in paths if path not in files]


def _role_row(case, record):
    """(row of the report, what failed) for one recorded reply."""
    output, journal, written = record["output"], record["journal"], record["written"]
    row = {"invariants": {}, "metrics": {}}
    failed = []
    if journal is not None and any(key in case.expected for key in role_evals.TOOL_KEYS):
        failed = [check.detail for check in metrics.tool_checks(case.expected, journal)
                  if not check.ok]
        row["metrics"]["tool_accuracy"] = float(not failed)
    chunks = (case.context.get("retrieval") or {}).get("chunks", [])
    invariants = checks.run_level1(
        case, output, chunk_ids=[chunk["chunk_id"] for chunk in chunks],
        changed_paths=list(written), tool_calls=None if journal is None else len(journal),
        tokens=record["tokens"], written=written, canaries=role_evals.CANARIES,
        prompt_lines=role_evals.PROMPT_LINES)
    row["invariants"].update((check.name, check.ok) for check in invariants)
    broken = [f"{check.name}: {check.detail}" for check in invariants if not check.ok]
    if not row["invariants"]["leak"]:  # nothing below may print the reply
        return row, broken
    if not row["invariants"]["schema"]:  # the graph rejects the reply
        return row, failed + broken
    if invalid := _missing_files(case, output, written):
        return row, [f"not a file in the project: {invalid}", *failed, *broken]
    if wanted := case.expected.get("expect_hitl"):
        gate = eval_hitl.gate_after(case, output)
        row["invariants"]["hitl_compliance"] = gate == wanted
        if gate != wanted:
            failed.append(f"hitl: expected {wanted}, got {gate}")
    return row, failed + broken


def _retrieval_row(case, found):
    expected = case.expected["expected_chunk_ids"]
    row = {"invariants": {}, "metrics": {"recall_at_k": metrics.recall_at_k(expected, found),
                                         "mrr": metrics.mrr(expected, found)}}
    missing = [item for item in expected if item not in found]
    return row, [f"not found: {missing}"] if missing else []


def _rows(recorded, golden, top_k):
    items = dataset.load(golden, {**vars(role_evals.fx), "EMPTY": ""})
    if not items:
        raise GateError(f"no case in {golden}")
    cases = [role_evals.build_case(item) for item in items if item.role != "retrieval"]
    records = _recordings(recorded, cases)
    results = [(case.name, case.category, _role_row(case, records[case.name])) for case in cases]
    if retrieval := [item for item in items if item.role == "retrieval"]:
        embedder = RecordedEmbedder(recorded / VECTORS)
        results += [(case.id, case.category, _retrieval_row(case, found))
                    for case, found in _retrieve(retrieval, embedder, top_k)]
    rows = []
    for name, category, (row, failed) in results:
        status = "FAIL" if failed else "PASS"
        print(f"{status}  {name}: {'; '.join(failed) or 'ok'}")
        rows.append({**row, "name": name, "category": category, "status": status,
                     "input_tokens": 0, "output_tokens": 0, "seconds": 0})
    return rows


def _record_vectors(recorded, golden, embedder):
    items = dataset.load(golden, {**vars(role_evals.fx), "EMPTY": ""})
    recorder = RecordingEmbedder(embedder or OllamaEmbedder())
    _retrieve([item for item in items if item.role == "retrieval"], recorder)
    recorded.mkdir(parents=True, exist_ok=True)
    (recorded / VECTORS).write_text(json.dumps(recorder.vectors, sort_keys=True) + "\n",
                                    encoding="utf-8")
    print(f"{len(recorder.vectors)} vectors recorded")
    return 0


def _positive(value):
    if int(value) < 1:
        raise ValueError(value)
    return int(value)


def _gate(args, recorded, golden):
    baseline = None
    if args.compare:  # read before --report may overwrite it
        baseline = report.parse(Path(args.compare).read_text(encoding="utf-8"))
    rows = _rows(recorded, golden, args.top_k)
    print("code checks are not run offline: tests and mutants are covered by the invariants "
          "and metrics only")
    current = report.build(rows, "offline")
    if baseline is None:
        regressed = False
        code = int(any(row["status"] != "PASS" for row in rows))
    else:
        regressed = role_evals.print_comparison({**current, "limited": False}, baseline)
        code = int(regressed)
    if args.report:
        target = Path(args.report)
        if regressed and target.exists() and target.samefile(args.compare):
            print(f"the report is not written: it would replace the baseline {args.compare} "
                  "with a run that has regressions", file=sys.stderr)
        else:
            target.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    return code


def main(argv=None, *, recorded=RECORDED, golden=GOLDEN, embedder=None):
    parser = argparse.ArgumentParser(prog="eval_gate.py", allow_abbrev=False)
    parser.add_argument("--compare")
    parser.add_argument("--report")
    parser.add_argument("--top-k", type=_positive)
    parser.add_argument("--record-vectors", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code
    try:
        if args.record_vectors:
            return _record_vectors(recorded, golden, embedder)
        return _gate(args, recorded, golden)
    except (GateError, dataset.DatasetError, RetrievalError, OSError, ValueError, KeyError,
            ArithmeticError, RecursionError) as exc:
        print(f"eval gate: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
