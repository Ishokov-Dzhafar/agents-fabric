import pytest
from test_orchestrator_graph import FakePorts, count, run

from application.graph import SANDBOX_STAGES
from application.ports import SandboxError
from infrastructure import local_ports as ports
from infrastructure import logs
from infrastructure.local_ports import LocalPorts

REPORT = {"passed": 41, "failed": 1,
          "failures": [{"case": "test_zeta_kept", "message": "ZETA-7 expected 3"}]}
GREEN = {"passed": 7, "failed": 0, "failures": []}
REWORK = {"decision": "rework", "comment": "look again"}


class ReportPorts(FakePorts):
    """FakePorts with the planned acceptance_report port; records it among the calls."""

    def __init__(self, *args, reports=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.reports = list(reports)

    def acceptance_report(self, project):
        self.calls.append("acceptance_report")
        item = self.reports.pop(0) if self.reports else REPORT
        if isinstance(item, Exception):
            raise item
        return item


def test_acceptance_passes_the_port_report_to_qa_unchanged():
    fake = ReportPorts()
    run(fake)
    assert [c["report"] for c in fake.contexts["qa/acceptance"]] == [REPORT]
    assert fake.contexts["qa/acceptance"][0]["spec_path"]


def test_a_green_report_is_passed_as_is():
    fake = ReportPorts(reports=[GREEN])
    run(fake)
    assert fake.contexts["qa/acceptance"][0]["report"] == GREEN


def test_the_report_is_made_before_qa_on_every_entry():
    fake = ReportPorts(reports=[REPORT, GREEN])
    run(fake, replies={"acceptance": [REWORK]})
    assert count(fake, "qa/acceptance") == 2
    seen = [c for c in fake.calls if c in ("acceptance_report", "qa/acceptance")]
    assert seen == ["acceptance_report", "qa/acceptance"] * 2
    assert [c["report"] for c in fake.contexts["qa/acceptance"]] == [REPORT, GREEN]


def test_a_sandbox_error_of_the_report_stops_before_qa():
    fake = ReportPorts(reports=[SandboxError("no docker")])
    with pytest.raises(SandboxError):
        run(fake)
    assert "acceptance_report" in fake.calls
    assert "qa/acceptance" not in fake.calls


@pytest.mark.parametrize("pair", [("acceptance", None), ("gate_acceptance", "rework")])
def test_acceptance_stages_need_the_sandbox(pair):
    assert pair in SANDBOX_STAGES


def fake_make_tests(monkeypatch, report=None, error=None):
    seen = []

    def fake(self, project):
        seen.append(project)
        if error:
            raise error
        return report
    monkeypatch.setattr(LocalPorts, "_make_tests", fake)
    return seen


def test_local_report_cuts_long_messages_and_keeps_the_rest(monkeypatch):
    report = {"passed": 3, "failed": 2, "error": "boom",
              "failures": [{"case": "test_a", "message": "x" * 1000},
                           {"case": "test_b", "message": "short"}]}
    seen = fake_make_tests(monkeypatch, report)
    out = LocalPorts().acceptance_report("/proj")
    assert seen == ["/proj"]
    assert 0 < len(out["failures"][0]["message"]) <= 300
    assert out["failures"][0]["case"] == "test_a"
    assert out["failures"][1] == {"case": "test_b", "message": "short"}
    assert (out["passed"], out["failed"], out["error"]) == (3, 2, "boom")


def test_local_report_of_a_green_run_is_unchanged(monkeypatch):
    fake_make_tests(monkeypatch, dict(GREEN))
    assert LocalPorts().acceptance_report("/p") == GREEN


def test_local_report_propagates_a_sandbox_error(monkeypatch):
    fake_make_tests(monkeypatch, error=SandboxError("no image"))
    with pytest.raises(SandboxError):
        LocalPorts().acceptance_report("/p")


def test_local_report_keys_are_only_the_summary_keys(monkeypatch):
    report = {"passed": 0, "failed": 1,
              "failures": [{"case": "test_login", "message": "app/login.py:3 boom"}]}
    fake_make_tests(monkeypatch, report)
    assert set(LocalPorts().acceptance_report("/p")) <= {"passed", "failed", "failures", "error"}


def test_local_report_logs_only_the_numbers(monkeypatch, logs_dir):
    monkeypatch.setattr(ports.make_tests, "run_checked", lambda *a: ("junit",))
    monkeypatch.setattr(ports.make_tests, "summarize", lambda *a: {
        "passed": 5, "failed": 1,
        "failures": [{"case": "test_secret_case", "message": "SECRET-FAILURE-TEXT"}]})
    with logs.to_files():
        out = LocalPorts().acceptance_report("/p")
    assert out["failed"] == 1
    text = (logs_dir / "debug.log").read_text(encoding="utf-8")
    assert "make_tests_done passed=5 failed=1" in text
    assert "SECRET-FAILURE-TEXT" not in text and "test_secret_case" not in text
