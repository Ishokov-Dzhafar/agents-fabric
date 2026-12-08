"""infrastructure/container.py against a fake `docker` first in PATH that records its argv."""
import json
import os
import stat
import sys

import pytest

from application.ports import SandboxError
from infrastructure import container

FAKE_DOCKER = f"""#!{sys.executable}
import json, os, sys, time
with open(os.environ["FAKE_DOCKER_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] == "run":
    time.sleep(float(os.environ.get("FAKE_DOCKER_SLEEP", "0")))
    sys.stderr.write(os.environ.get("FAKE_DOCKER_STDERR", ""))
    sys.exit(int(os.environ.get("FAKE_DOCKER_EXIT", "0")))
sys.exit(int(os.environ.get("FAKE_DOCKER_KILL_EXIT", "0")))
"""


class Docker:
    def __init__(self, folder):
        self.folder = folder
        self.log = folder / "calls.jsonl"

    @property
    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    @property
    def run_argv(self):
        return next(call for call in self.calls if call[0] == "run")


@pytest.fixture
def docker(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "docker"
    script.write_text(FAKE_DOCKER)
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    fake = Docker(tmp_path)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_DOCKER_LOG", str(fake.log))
    return fake


@pytest.fixture
def dirs(tmp_path):
    made = {name: tmp_path / name for name in ("app", "tests", "out")}
    for path in made.values():
        path.mkdir()
    return made


def run(dirs, cmd=("pytest", "-q"), timeout=30):
    return container.run_container("factory-test:abc", dirs["app"], dirs["tests"], dirs["out"],
                                   list(cmd), timeout)


def pairs(argv, flag):
    return [argv[i + 1] for i, arg in enumerate(argv) if arg == flag]


def test_run_starts_a_locked_down_container(docker, dirs):
    run(dirs)
    argv = docker.run_argv
    assert argv[0] == "run"
    for flag in ("--rm", "--read-only"):
        assert flag in argv
    assert pairs(argv, "--network") == ["none"]
    assert pairs(argv, "--pull") == ["never"]
    assert pairs(argv, "--cpus") == ["2"]
    assert pairs(argv, "--memory") == ["4g"]
    assert pairs(argv, "--memory-swap") == ["4g"]
    assert pairs(argv, "--pids-limit") == [str(container.PIDS_LIMIT)]
    assert pairs(argv, "--cap-drop") == ["ALL"]
    assert pairs(argv, "--security-opt") == ["no-new-privileges"]
    assert "type=tmpfs,destination=/tmp" in pairs(argv, "--mount")  # same as `--tmpfs /tmp`
    assert argv[-3:] == ["factory-test:abc", "pytest", "-q"]


def test_runs_as_a_non_root_user(docker, dirs):
    run(dirs)
    user = pairs(docker.run_argv, "--user")[0]
    assert user.split(":")[0] not in ("", "0", "root")


def test_app_and_tests_are_read_only_and_out_is_the_only_writable_mount(docker, dirs):
    run(dirs)
    mounts = [dict(part.split("=", 1) if "=" in part else (part, True)
                   for part in value.split(",")) for value in pairs(docker.run_argv, "--mount")
              if "tmpfs" not in value]
    assert {m["target"]: (m["source"], m.get("readonly", False)) for m in mounts} == {
        "/app": (str(dirs["app"]), True), "/tests": (str(dirs["tests"]), True),
        "/out": (str(dirs["out"]), False)}
    assert all(m["type"] == "bind" for m in mounts)
    assert "-v" not in docker.run_argv and "--volume" not in docker.run_argv


def test_no_host_environment_and_no_docker_socket(docker, dirs, monkeypatch):
    monkeypatch.setenv("SECRET_TOKEN", "hunter2")
    run(dirs)
    text = json.dumps(docker.run_argv)
    assert "hunter2" not in text and "docker.sock" not in text
    forbidden = {"-e", "--env", "--env-file", "--privileged", "--volumes-from"}
    assert not forbidden & set(docker.run_argv)


def test_every_run_has_its_own_name(docker, dirs):
    run(dirs)
    run(dirs)
    first, second = (pairs(call, "--name")[0] for call in docker.calls)
    assert first != second and first.startswith("factory-")


def test_a_path_that_could_add_mount_options_is_refused(docker, dirs, tmp_path):
    evil = tmp_path / "a,readonly=false"
    evil.mkdir()
    with pytest.raises(SandboxError):
        container.run_container("img", dirs["app"], dirs["tests"], evil, ["x"], 5)
    assert not docker.log.exists()


def test_a_failing_test_run_is_a_result_not_an_error(docker, dirs, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_EXIT", "1")
    result = run(dirs)
    assert (result.returncode, result.timed_out) == (1, False)
    monkeypatch.setenv("FAKE_DOCKER_EXIT", "137")  # killed by the memory limit: the tests' result
    assert run(dirs).returncode == 137


@pytest.mark.parametrize("code", [125, 126, 127])
def test_docker_and_image_failures_raise_sandbox_error(docker, dirs, monkeypatch, code):
    monkeypatch.setenv("FAKE_DOCKER_EXIT", str(code))
    monkeypatch.setenv("FAKE_DOCKER_STDERR", "Unable to find image 'x' locally")
    with pytest.raises(SandboxError) as error:
        run(dirs)
    assert str(code) in str(error.value)
    assert [call[0] for call in docker.calls] == ["run"]  # no fallback anywhere


def test_a_missing_docker_binary_raises_sandbox_error(dirs, monkeypatch, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    with pytest.raises(SandboxError, match="docker"):
        run(dirs)


def test_a_timeout_kills_the_container_by_name(docker, dirs, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_SLEEP", "10")
    result = run(dirs, timeout=1)
    assert result.timed_out and result.returncode is None
    assert docker.calls[-1] == ["kill", pairs(docker.run_argv, "--name")[0]]


def test_a_container_that_cannot_be_killed_is_an_infrastructure_error(docker, dirs, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_SLEEP", "10")
    monkeypatch.setenv("FAKE_DOCKER_KILL_EXIT", "1")
    with pytest.raises(SandboxError, match="did not stop"):
        run(dirs, timeout=1)


# --- reading /out, which the code under test can write to ---

def test_read_json_reads_a_regular_file(tmp_path):
    (tmp_path / "score.json").write_text('{"score": 0.9}')
    assert container.read_json(tmp_path, "score.json") == {"score": 0.9}


def test_a_missing_report_is_an_error(tmp_path):
    with pytest.raises(container.ReportError):
        container.read_json(tmp_path, "score.json")


def test_a_symlink_is_not_followed(tmp_path):
    secret = tmp_path / "secret.json"
    secret.write_text('{"token": "hunter2"}')
    out = tmp_path / "out"
    out.mkdir()
    (out / "score.json").symlink_to(secret)
    with pytest.raises(container.ReportError) as error:
        container.read_json(out, "score.json")
    assert "hunter2" not in str(error.value)


def test_a_file_that_is_not_regular_is_not_opened(tmp_path):
    os.mkfifo(tmp_path / "score.json")  # opening it for reading would block forever
    with pytest.raises(container.ReportError):
        container.read_json(tmp_path, "score.json")
    (tmp_path / "dir.json").mkdir()
    with pytest.raises(container.ReportError):
        container.read_json(tmp_path, "dir.json")


def test_a_file_over_the_limit_is_not_read(tmp_path):
    (tmp_path / "score.json").write_text('"' + "a" * container.MAX_OUT_BYTES + '"')
    with pytest.raises(container.ReportError, match="too large"):
        container.read_json(tmp_path, "score.json")


@pytest.mark.parametrize("name", ["../x.json", "a/b.json", "", ".", ".."])
def test_a_name_that_is_not_a_plain_file_name_is_refused(tmp_path, name):
    with pytest.raises(container.ReportError):
        container.read_json(tmp_path, name)


def test_a_corrupt_json_report_is_an_error(tmp_path):
    (tmp_path / "score.json").write_bytes(b'{"score": \xff')
    with pytest.raises(container.ReportError):
        container.read_json(tmp_path, "score.json")


JUNIT = """<testsuites><testsuite>
<testcase name="test_ok"/>
<testcase name="test_bad"><failure message="assert 1 == 2&#10;second line"/></testcase>
<testcase name="test_boom"><error message="ImportError"/></testcase>
<testcase name="test_skip"><skipped/></testcase>
</testsuite></testsuites>"""


def test_read_junit_lists_cases_with_their_outcome(tmp_path):
    (tmp_path / "report.xml").write_text(JUNIT)
    assert container.read_junit(tmp_path, "report.xml") == [
        {"name": "test_ok", "outcome": "passed", "message": ""},
        {"name": "test_bad", "outcome": "failed", "message": "assert 1 == 2"},
        {"name": "test_boom", "outcome": "error", "message": "ImportError"},
        {"name": "test_skip", "outcome": "skipped", "message": ""}]


def test_junit_names_messages_and_case_count_are_bounded(tmp_path):
    cases = "".join(f'<testcase name="{"n" * 1000}"><failure message="{"m" * 1000}"/></testcase>'
                    for _ in range(container.MAX_CASES + 5))
    (tmp_path / "report.xml").write_text(f"<testsuite>{cases}</testsuite>")
    result = container.read_junit(tmp_path, "report.xml")
    assert len(result) == container.MAX_CASES
    assert len(result[0]["name"]) <= container.MAX_TEXT
    assert len(result[0]["message"]) <= container.MAX_TEXT


@pytest.mark.parametrize("text", [
    "<testsuite><testcase",  # corrupt
    "<html/>",  # not a report
    '<!DOCTYPE t [<!ENTITY e "x">]><testsuite><testcase name="&e;"/></testsuite>',  # entities
    "",
])
def test_a_corrupt_or_hostile_junit_report_is_an_error(tmp_path, text):
    (tmp_path / "report.xml").write_text(text)
    with pytest.raises(container.ReportError) as error:
        container.read_junit(tmp_path, "report.xml")
    assert str(error.value) == "the report is not valid JUnit XML"


def test_a_case_without_a_name_gets_an_empty_name(tmp_path):
    (tmp_path / "report.xml").write_text("<testsuite><testcase/></testsuite>")
    assert container.read_junit(tmp_path, "report.xml")[0]["name"] == ""


@pytest.mark.parametrize("name", ["", ".", "..", "a/b.json", "a\0b"])
def test_each_kind_of_bad_name_is_refused_with_its_own_message(tmp_path, name):
    with pytest.raises(container.ReportError) as error:
        container.read_out(tmp_path, name)
    assert str(error.value) == "not a plain file name"


def test_error_messages_say_what_is_wrong(tmp_path):
    (tmp_path / "bad.json").write_text("{")
    (tmp_path / "dir").mkdir()
    messages = {}
    for name in ("bad.json", "dir", "missing"):
        with pytest.raises(container.ReportError) as error:
            container.read_json(tmp_path, name)
        messages[name] = str(error.value)
    assert messages == {"bad.json": "the report is not valid JSON",
                        "dir": "the report is not a regular file",
                        "missing": "cannot open the report (No such file or directory)"}


def test_a_file_of_exactly_the_limit_is_read_and_one_byte_more_is_not(tmp_path):
    (tmp_path / "exact").write_bytes(b"x" * container.MAX_OUT_BYTES)
    assert len(container.read_out(tmp_path, "exact")) == container.MAX_OUT_BYTES
    (tmp_path / "over").write_bytes(b"x" * (container.MAX_OUT_BYTES + 1))
    with pytest.raises(container.ReportError) as error:
        container.read_out(tmp_path, "over")
    assert str(error.value) == "the report is too large"


def test_the_docker_error_text_is_the_first_line_cut_to_200_characters(docker, dirs, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_EXIT", "125")
    monkeypatch.setenv("FAKE_DOCKER_STDERR", "e" * 300 + "\nsecond line")
    with pytest.raises(SandboxError) as error:
        run(dirs)
    assert str(error.value) == "docker exited with code 125: " + "e" * 200
