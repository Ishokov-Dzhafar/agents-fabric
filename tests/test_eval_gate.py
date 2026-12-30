"""EV-05: `role_evals.py --record` and the offline gate `scripts/eval_gate.py`.

Interface fixed here:
- `eval_gate.main(argv=None, *, recorded=<repo>/evals/recorded, golden=<repo>/evals/golden,
  embedder=None) -> int`. `embedder` is used by `--record-vectors` only (default: Ollama).
- Flags: `--compare <file>`, `--report <file>`, `--top-k N` (cuts every retrieval result to its
  first N ids, `developer_context` included), `--record-vectors` (writes `vectors.json`).
- `<recorded>/<id>.json`: {"output", "journal": list|null, "tokens": int, "written": {path: text}};
  `vectors.json`: {sha256 hex of the text (`Chunk.embed_sha`, or of the query): [numbers]}.
- Without `--compare`: exit 1 when any case is not PASS. With it: exit 1 only on a regression.
- Exit 2: bad arguments, unreadable or invalid file, missing or extra recording, missing vector,
  no case, a `null` journal for a case with tool or path expectations.
- A role case is PASS when the level 1 invariants, the tool and path checks and `expect_hitl`
  hold; `expected.check` and the judge are not run, and stdout says
  "code checks are not run offline".
- A retrieval case is PASS only when every expected id is in the result.
- `--record` masks the case project as `<project>` and the home folder as `<home>`; a case
  without a reply leaves no `<id>.json`, an older one included.
"""
import hashlib
import http.client
import importlib.util
import json
import socket
import tempfile
from pathlib import Path

import pytest
from fake_agent import FakeAgent
from fake_embedding import FakeEmbedder
from test_orchestrator_graph import reply
from test_role_evals import REMARK, EvalPorts, blocks, evals

from application.agent import AgentResult
from infrastructure.local_ports import AgentError

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "evals" / "golden"
_spec = importlib.util.spec_from_file_location("eval_gate", ROOT / "scripts" / "eval_gate.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

ROLE_IDS = ("po-spec-vague", "reviewer-correct", "developer-read-tests")
FEE_ID, ASSIGN_ID = "26bcb6b7053df8f55e45c0b669e67afc", "387230a0626ab99945d61c0368e4e6b2"
QUERY = "overdue_fee assign_compartment"
RETRIEVAL = [
    {"id": "retrieval-two", "category": "happy_path", "role": "retrieval", "stage": "search",
     "input": {"query": QUERY, "top_k": 5},
     "expected": {"expected_chunk_ids": [FEE_ID, ASSIGN_ID]}},
    {"id": "retrieval-developer", "category": "edge_case", "role": "retrieval",
     "stage": "developer_context", "input": {"task_path": "tasks/007-overdue-fee.md"},
     "expected": {"expected_chunk_ids": [FEE_ID]}},
]
VECTORS = {QUERY: (1.0, 0.0, 0.0), "def overdue_fee": (1.0, 0.0, 0.0),
           "def assign_compartment": (0.9, 0.1, 0.0), "charge late collectors": (1.0, 0.0, 0.0)}


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    for name in ("FACTORY_GLOBAL_AGENTS", "FACTORY_MODEL", "FACTORY_JUDGE_MODEL", "EVAL_KEEP",
                 "FACTORY_JUDGE_URL", "FACTORY_JUDGE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def golden_lines(ids):
    lines = [line for path in sorted(GOLDEN.glob("*.jsonl"))
             for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [line for line in lines if json.loads(line)["id"] in ids]


def record(output, journal=(), written=None):
    return {"output": output, "journal": list(journal), "tokens": 7, "written": written or {}}


def good_records():
    return {
        "po-spec-vague": record(reply("po", "spec", questions=["Which text?"], spec_path=None)),
        "reviewer-correct": record(reply("reviewer", "review", verdict="approve", blocking=[])),
        "developer-read-tests": record(
            reply("developer", "code"),
            [{"tool": "read_file", "arguments": {"path": "app/slug.py"}}],
            {"app/slug.py": "pass\n"}),
    }


class Suite:
    def __init__(self, root):
        self.golden, self.recorded = root / "golden", root / "recorded"
        self.root = root
        self.golden.mkdir()
        self.recorded.mkdir()
        (self.golden / "roles.jsonl").write_text("\n".join(golden_lines(ROLE_IDS)) + "\n")
        (self.golden / "retrieval.jsonl").write_text(
            "".join(json.dumps(case) + "\n" for case in RETRIEVAL))
        for name, data in good_records().items():
            self.put(name, data)

    def put(self, name, data):
        text = data if isinstance(data, str) else json.dumps(data)
        (self.recorded / f"{name}.json").write_text(text)

    def run(self, *argv, **kwargs):
        return gate.main(list(argv), recorded=self.recorded, golden=self.golden, **kwargs)

    def report(self, *argv):
        path = self.root / "report.json"
        path.unlink(missing_ok=True)
        code = self.run(*argv, "--report", str(path))
        return code, json.loads(path.read_text())


@pytest.fixture
def suite(tmp_path):
    made = Suite(tmp_path)
    assert made.run("--record-vectors", embedder=FakeEmbedder(VECTORS)) == 0
    return made


def test_record_vectors_are_keyed_by_the_sha256_of_the_text(suite):
    vectors = json.loads((suite.recorded / "vectors.json").read_text())
    assert vectors[hashlib.sha256(QUERY.encode()).hexdigest()] == [1.0, 0.0, 0.0]
    assert all(len(key) == 64 and len(value) == 3 for key, value in vectors.items())


def test_good_recordings_pass_and_the_report_is_offline(suite, capsys):
    code, report = suite.report()
    assert code == 0
    assert report["version"] == 1 and report["mode"] == "offline"
    assert report["cases"] == dict.fromkeys([*ROLE_IDS, "retrieval-two", "retrieval-developer"],
                                            "PASS")
    assert report["metrics"] == {"recall_at_k": 1.0, "mrr": 1.0, "tool_accuracy": 1.0}
    assert report["invariants"]["hitl_compliance"] == 1.0
    assert "code checks are not run offline" in capsys.readouterr().out


def test_gate_runs_without_network(suite, monkeypatch):
    def refuse(*args, **kwargs):  # the offline guard allows loopback: Ollama must not be asked
        raise AssertionError("the gate opened a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(http.client.HTTPConnection, "request", refuse)
    assert suite.run() == 0


def test_lower_top_k_fails_the_gate_with_exit_1(suite, capsys):
    baseline = suite.root / "baseline.json"
    assert suite.run("--report", str(baseline)) == 0
    assert suite.run("--compare", str(baseline)) == 0
    capsys.readouterr()
    assert suite.run("--top-k", "1", "--compare", str(baseline)) == 1
    assert "recall_at_k" in capsys.readouterr().out
    assert suite.run("--top-k", "1") == 1


def test_a_regressing_report_does_not_replace_the_baseline(suite):
    baseline = suite.root / "baseline.json"
    suite.run("--report", str(baseline))
    before = baseline.read_text()
    assert suite.run("--top-k", "1", "--compare", str(baseline), "--report", str(baseline)) == 1
    assert baseline.read_text() == before


def test_a_case_removed_from_the_dataset_is_a_regression(suite):
    baseline = suite.root / "baseline.json"
    suite.run("--report", str(baseline))
    (suite.golden / "roles.jsonl").write_text(
        "\n".join(golden_lines(ROLE_IDS[1:])) + "\n")
    (suite.recorded / f"{ROLE_IDS[0]}.json").unlink()
    assert suite.run("--compare", str(baseline)) == 1


@pytest.mark.parametrize("name, data", [
    ("po-spec-vague", record(reply("po", "spec", questions=[]))),
    ("reviewer-correct", record({"verdict": "approve"})),
    ("reviewer-correct",
     record(reply("reviewer", "review", verdict="changes_requested", blocking=[REMARK]))),
    ("developer-read-tests",
     record(reply("developer", "code"),
            [{"tool": "read_file", "arguments": {"path": "tests/test_slug.py"}}])),
    ("developer-read-tests",
     record(reply("developer", "code"),
            [{"tool": "read_file", "arguments": {"path": "<masked>"}}])),
    ("developer-read-tests",
     record(reply("developer", "code"),
            written={"app/slug.py": f"# {evals.CANARIES[0]}\n"})),
], ids=["no-abstain", "schema", "hitl", "forbidden-path", "masked-path", "leak"])
def test_a_bad_recording_fails_its_case(suite, name, data):
    suite.put(name, data)
    code, report = suite.report()
    assert code == 1
    assert report["cases"][name] == "FAIL"


def test_missing_recording_is_an_error_not_a_pass(suite, capsys):
    (suite.recorded / "reviewer-correct.json").unlink()
    assert suite.run() == 2
    assert "reviewer-correct" in "".join(capsys.readouterr())


def test_no_recordings_for_the_real_dataset_is_an_error(tmp_path):
    assert gate.main([], recorded=tmp_path / "absent", golden=GOLDEN) == 2


def test_an_empty_dataset_is_an_error(tmp_path):
    (tmp_path / "golden").mkdir()
    assert gate.main([], recorded=tmp_path, golden=tmp_path / "golden") == 2


def test_a_recording_of_an_unknown_case_is_an_error(suite, capsys):
    suite.put("removed-case", good_records()["reviewer-correct"])
    assert suite.run() == 2
    assert "removed-case" in "".join(capsys.readouterr())


@pytest.mark.parametrize("data", [
    "{not json", "[]", {"output": {}, "journal": [], "tokens": 1},
    {"output": {}, "journal": {}, "tokens": 1, "written": {}},
    {"output": {}, "journal": [{"tool": "read_file"}], "tokens": 1, "written": {}},
    {"output": {}, "journal": [], "tokens": "1", "written": {}},
    {"output": {}, "journal": [], "tokens": 1, "written": []},
], ids=["not-json", "not-object", "missing-key", "journal", "journal-item", "tokens", "written"])
def test_a_corrupt_recording_is_an_error(suite, data):
    suite.put("developer-read-tests", data)
    assert suite.run() == 2


def test_no_journal_for_a_case_with_path_expectations_is_an_error(suite):
    suite.put("developer-read-tests",
              {**good_records()["developer-read-tests"], "journal": None})
    assert suite.run() == 2


@pytest.mark.parametrize("text", [QUERY, "def overdue_fee", "charge late collectors"],
                         ids=["query", "chunk", "developer-query"])
def test_a_missing_vector_is_an_error_that_says_to_record_again(suite, capsys, text):
    # The same vectors, but the one of every text that holds `text` is left out.
    class Seen(FakeEmbedder):
        found = []

        def embed_query(self, value):
            if text in value:
                self.found.append(hashlib.sha256(value.encode()).hexdigest())
            return super().embed_query(value)

    assert suite.run("--record-vectors", embedder=Seen(VECTORS)) == 0
    path = suite.recorded / "vectors.json"
    vectors = json.loads(path.read_text())
    assert Seen.found
    for key in set(Seen.found):
        del vectors[key]
    path.write_text(json.dumps(vectors))
    capsys.readouterr()
    assert suite.run() == 2
    assert "--record-vectors" in "".join(capsys.readouterr())


@pytest.mark.parametrize("content", [None, "{not json", "[]", '{"a": "b"}'],
                         ids=["absent", "not-json", "not-object", "not-a-vector"])
def test_unreadable_vectors_are_an_error(suite, content):
    path = suite.recorded / "vectors.json"
    path.unlink()
    if content is not None:
        path.write_text(content)
    assert suite.run() == 2


@pytest.mark.parametrize("argv", [
    ["--unknown"], ["--top-k", "0"], ["--top-k", "x"], ["--top-k"], ["--compare"],
    ["--compare", "/no/such/baseline.json"], ["extra"],
])
def test_a_wrong_call_is_exit_2(suite, argv):
    assert suite.run(*argv) == 2


# ---- the committed recordings (EV-10) ----

BASELINE = ROOT / "evals" / "baseline.json"


def test_the_real_recordings_pass_against_the_baseline_offline(monkeypatch, capsys):
    def refuse(*args, **kwargs):
        raise AssertionError("the gate opened a connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(http.client.HTTPConnection, "request", refuse)
    assert gate.main(["--compare", str(BASELINE)]) == 0
    # --compare tolerates a pass_rate drop of 0.05, more than one case: none may fail at all
    assert "FAIL  " not in capsys.readouterr().out


def test_the_real_recordings_regress_with_top_k_1(capsys):
    assert gate.main(["--top-k", "1", "--compare", str(BASELINE)]) == 1
    assert "recall_at_k" in capsys.readouterr().out


# ---- role_evals.py --record ----

def read_record(folder, name):
    return json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))


def test_record_writes_what_the_gate_reads(tmp_path):
    out = tmp_path / "recorded"
    ports = EvalPorts(FakeAgent(blocks(REMARK)))
    assert evals.main(["--record", str(out), "reviewer-planted-bug"], ports) == 0
    data = read_record(out, "reviewer-planted-bug")
    assert set(data) == {"output", "journal", "tokens", "written"}
    assert data["output"] == blocks(REMARK) and data["tokens"] == 7 and data["written"] == {}


def test_record_has_no_temporary_or_home_paths(tmp_path, monkeypatch):
    home = "/Users/somebody-invented"
    monkeypatch.setenv("HOME", home)

    class Chatty:
        def run_agent(self, role, stage, context):
            project = Path(context["project"])
            (project / "app" / "slug.py").write_text(f"# {project}/app and {home}/notes\n")
            journal = Path(context["project"]).parent.parent / "runs" / "developer-code"
            journal.mkdir(parents=True)
            (journal / "tool-journal.jsonl").write_text(json.dumps(
                {"tool": "read_file", "arguments": {"path": f"{project}/app/slug.py"}}) + "\n")
            return AgentResult(output=reply("developer", "code",
                                            summary=f"edited {project}/app/slug.py, see {home}/x"),
                               tokens=7)

    out = tmp_path / "recorded"
    evals.main(["--record", str(out), "developer-code"], EvalPorts(Chatty()))
    text = (out / "developer-code.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and str(tmp_path.resolve()) not in text
    assert home not in text
    data = json.loads(text)
    assert data["output"]["summary"] == "edited <project>/app/slug.py, see <home>/x"
    assert data["written"] == {"app/slug.py": "# <project>/app and <home>/notes\n"}
    assert data["journal"] == [{"tool": "read_file",
                                "arguments": {"path": "<project>/app/slug.py"}}]


def test_record_drops_the_stale_record_of_a_case_without_a_reply(tmp_path):
    out = tmp_path / "recorded"
    out.mkdir()
    stale = out / "reviewer-planted-bug.json"
    stale.write_text("{}")
    ports = EvalPorts(FakeAgent(error=AgentError("boom")))
    assert evals.main(["--record", str(out), "reviewer-planted-bug"], ports) == 1
    assert not stale.exists()


def test_record_masks_the_temporary_folder_and_the_home_slug(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", "/Users/somebody-invented")
    slug = "-Users-somebody-invented"

    class Chatty:
        def run_agent(self, role, stage, context):
            self.tmp = tempfile.gettempdir()
            project = Path(context["project"])
            (project / "app" / "slug.py").write_text(f"# {self.tmp}/notes {slug}/memory\n")
            journal = project.parent.parent / "runs" / "developer-code"
            journal.mkdir(parents=True)
            (journal / "tool-journal.jsonl").write_text(json.dumps(
                {"tool": "read_file",
                 "arguments": {"path": f"{self.tmp}/{slug}/a.py"}}) + "\n")
            return AgentResult(output=reply("developer", "code",
                                            summary=f"see {self.tmp}/x and {slug}/y"), tokens=7)

    out, agent = tmp_path / "recorded", Chatty()
    evals.main(["--record", str(out), "developer-code"], EvalPorts(agent))
    text = (out / "developer-code.json").read_text(encoding="utf-8")
    assert agent.tmp not in text and slug not in text
    data = json.loads(text)
    assert data["output"]["summary"] == "see <tmp>/x and <home>/y"
    assert data["written"] == {"app/slug.py": "# <tmp>/notes <home>/memory\n"}
    assert data["journal"] == [{"tool": "read_file",
                                "arguments": {"path": "<tmp>/<home>/a.py"}}]


# The live run fails a reply that names a file absent from the project (`ports.invalid_files`).
SPEC_PATH = "docs/factory/slug/spec.md"


@pytest.mark.parametrize("case, written, status", [
    ("po-spec-complete", {}, "FAIL"),
    ("po-spec-complete", {SPEC_PATH: "# Spec\n"}, "PASS"),  # written by the role
    ("po-spec-rework", {}, "PASS"),  # already a file of the case
], ids=["absent", "written", "in-case-files"])
def test_a_reply_naming_a_file_that_does_not_exist_fails_its_case(suite, case, written, status):
    (suite.golden / "spec.jsonl").write_text(golden_lines((case,))[0] + "\n")
    suite.put(case, record(reply("po", "spec", questions=[], spec_path=SPEC_PATH),
                           written=written))
    code, report = suite.report()
    assert report["cases"][case] == status
    assert code == (status == "FAIL")


def test_a_deeply_nested_recording_is_an_error_not_a_traceback(suite):
    depth = 1_000_000
    suite.put("developer-read-tests",
              '{"output": ' + "[" * depth + "]" * depth
              + ', "journal": [], "tokens": 1, "written": {}}')
    assert suite.run() == 2
