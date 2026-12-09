"""infrastructure/container.py against a fake `docker` first in PATH that records its argv."""
import importlib.util
import io
import json
import os
import re
import stat
import sys
from pathlib import Path

import pytest

from application.ports import SandboxError
from infrastructure import container

FAKE_DOCKER = f"""#!{sys.executable}
import json, os, sys, time
with open(os.environ["FAKE_DOCKER_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1] == "image":
    sys.stdout.write(os.environ.get("FAKE_DOCKER_LABEL", ""))
    sys.exit(int(os.environ.get("FAKE_DOCKER_INSPECT_EXIT", "0")))
if sys.argv[1] == "version":
    sys.exit(int(os.environ.get("FAKE_DOCKER_VERSION_EXIT", "0")))
if sys.argv[1] == "build":
    context = sys.argv[-1]
    files = {{name: open(os.path.join(context, name)).read() for name in os.listdir(context)}}
    with open(os.environ["FAKE_DOCKER_LOG"] + ".context", "w") as handle:
        json.dump(files, handle)
    sys.stderr.write(os.environ.get("FAKE_DOCKER_STDERR", ""))
    sys.exit(int(os.environ.get("FAKE_DOCKER_BUILD_EXIT", "0")))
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
    def context(self):
        return json.loads(self.log.with_name("calls.jsonl.context").read_text())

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


def test_work_is_a_size_limited_tmpfs_for_the_copy_that_mutmut_writes(docker, dirs):
    run(dirs)
    mounts = pairs(docker.run_argv, "--mount")
    assert f"type=tmpfs,destination=/work,tmpfs-size={container.WORK_BYTES}" in mounts
    assert 0 < container.WORK_BYTES <= 1024 ** 3
    assert "--read-only" in docker.run_argv


def test_the_result_carries_the_first_stderr_line_cut_and_without_control_characters(
        docker, dirs, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_EXIT", "4")
    line = "ImportError: \x1b[31mno x\x07" + "y" * 300
    monkeypatch.setenv("FAKE_DOCKER_STDERR", line + "\nnext\n")
    detail = run(dirs).detail
    assert detail.startswith("ImportError: [31mno xy") and len(detail) <= 200
    assert not [c for c in detail if ord(c) < 32 or ord(c) == 127]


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


def test_docker_ready_asks_the_server_and_passes_when_it_answers(docker):
    container.docker_ready()
    assert docker.calls == [["version", "--format", "{{.Server.Version}}"]]


def test_docker_ready_says_when_the_daemon_is_down(docker, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_VERSION_EXIT", "1")
    with pytest.raises(SandboxError, match="daemon is not running"):
        container.docker_ready()


def test_docker_ready_without_docker_is_a_sandbox_error(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(SandboxError, match="not installed"):
        container.docker_ready()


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


# --- the test image: built by a human-approved command, never by a run ---

DIGEST = "a" * 64
ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_image", ROOT / "scripts" / "build_image.py")
build_image = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_image)


def dockerfile(tmp_path, base=f"python:3.12-slim@sha256:{DIGEST}"):
    path = tmp_path / "test.Dockerfile"
    path.write_text(f"# comment\nFROM {base}\nRUN true\n")
    return path


def project(tmp_path, deps=("requests>=2", "attrs"), python=">=3.12", extra=""):
    folder = tmp_path / "proj"
    folder.mkdir(exist_ok=True)
    listed = ", ".join(json.dumps(dep) for dep in deps)
    (folder / "pyproject.toml").write_text(
        f'[project]\nname = "p"\nrequires-python = "{python}"\ndependencies = [{listed}]\n{extra}')
    (folder / "app.py").write_text("SECRET_PROJECT_CODE = 1\n")
    return folder


def test_requirements_are_the_python_minimum_and_the_sorted_dependencies(tmp_path):
    assert container.read_requirements(project(tmp_path)) == ((3, 12), ["attrs", "requests>=2"], [])


def test_the_test_group_is_read_sorted_and_without_what_dependencies_already_list(tmp_path):
    extra = '[dependency-groups]\ntest = ["pytest==9.2.0", "attrs", "httpx==0.29.0"]\ndev = ["x"]\n'
    assert container.read_requirements(project(tmp_path, extra=extra)) == (
        (3, 12), ["attrs", "requests>=2"], ["httpx==0.29.0", "pytest==9.2.0"])


def test_a_project_without_a_readable_pyproject_is_a_sandbox_error(tmp_path):
    with pytest.raises(SandboxError, match="pyproject.toml"):
        container.read_requirements(tmp_path)
    (tmp_path / "pyproject.toml").write_text("not [ toml")
    with pytest.raises(SandboxError, match="pyproject.toml"):
        container.read_requirements(tmp_path)


def test_a_project_without_a_python_minimum_is_refused(tmp_path):
    folder = project(tmp_path, python="==3.12.*")
    with pytest.raises(SandboxError, match="requires-python"):
        container.read_requirements(folder)


@pytest.mark.parametrize("dep", ["--index-url=http://evil", "-r /etc/passwd", "x @ https://e/x.whl",
                                 "x\ny", "./local", 'x; python_version<"3"'])
def test_a_dependency_that_is_not_a_plain_requirement_is_refused(tmp_path, dep):
    with pytest.raises(SandboxError, match="dependency"):
        container.read_requirements(project(tmp_path, deps=(dep,)))


@pytest.mark.parametrize("entry", ['"--index-url=http://evil"', '"x @ https://e/x.whl"',
                                   '"x; python_version<\'3\'"', '{include-group = "dev"}'])
def test_a_test_group_entry_that_is_not_a_plain_requirement_is_refused(tmp_path, entry):
    extra = f"[dependency-groups]\ntest = [{entry}]\n"
    with pytest.raises(SandboxError, match="dependency"):
        container.read_requirements(project(tmp_path, extra=extra))


def test_the_label_depends_on_the_dependency_files_only(tmp_path):
    docker_file = dockerfile(tmp_path)
    label = container.image_label(project(tmp_path), docker_file)
    assert label == container.image_label(project(tmp_path, deps=("attrs", "requests>=2")),
                                          docker_file)  # order does not matter
    assert label == container.image_label(project(tmp_path, extra='version = "1"\n'), docker_file)
    assert len(label) == 64 and set(label) <= set("0123456789abcdef")
    assert label != container.image_label(project(tmp_path, deps=("attrs",)), docker_file)
    assert label != container.image_label(project(tmp_path, python=">=3.13"), docker_file)
    group = '[dependency-groups]\ntest = ["httpx==0.29.0"]\n'
    with_tests = container.image_label(project(tmp_path, extra=group), docker_file)
    assert label != with_tests
    group = '[dependency-groups]\ntest = ["httpx==0.30.0"]\n'
    assert with_tests != container.image_label(project(tmp_path, extra=group), docker_file)
    docker_file.write_text(docker_file.read_text() + "RUN true\n")  # the image recipe changed
    assert label != container.image_label(project(tmp_path), docker_file)


def test_the_repository_dockerfile_is_pinned_and_keeps_project_code_out():
    text = container.DOCKERFILE.read_text()
    assert re.search(r"^FROM python:\d+\.\d+-slim@sha256:(PLACEHOLDER\S*|[0-9a-f]{64})$", text,
                     re.M)
    assert "pytest" in text and "mutmut" in text
    copies = [line for line in text.splitlines() if line.startswith(("COPY", "ADD"))]
    assert copies == ["COPY requirements.txt /tmp/requirements.txt"]
    assert "pip install ." not in text and "-e ." not in text


def test_a_placeholder_digest_is_refused_with_the_file_and_line(docker, tmp_path):
    docker_file = dockerfile(tmp_path, "python:3.12-slim@sha256:PLACEHOLDER")
    with pytest.raises(SandboxError) as error:
        container.build_plan(project(tmp_path), docker_file)
    assert f"{docker_file}:2" in str(error.value) and "digest" in str(error.value)
    assert not docker.log.exists()


def test_a_base_image_without_a_digest_or_older_than_the_project_is_refused(tmp_path):
    with pytest.raises(SandboxError, match="digest"):
        container.build_plan(project(tmp_path), dockerfile(tmp_path, "python:3.12-slim"))
    with pytest.raises(SandboxError, match="Python 3.13"):
        container.build_plan(project(tmp_path, python=">=3.13"), dockerfile(tmp_path))
    (tmp_path / "empty").write_text("RUN true\n")
    with pytest.raises(SandboxError, match="FROM"):
        container.build_plan(project(tmp_path), tmp_path / "empty")


def test_the_plan_says_what_will_be_installed(tmp_path):
    docker_file = dockerfile(tmp_path)
    plan = container.build_plan(project(tmp_path), docker_file)
    assert plan.base == f"python:3.12-slim@sha256:{DIGEST}"
    assert plan.dependencies == ["attrs", "requests>=2"]
    assert plan.test_dependencies == []
    assert plan.label == container.image_label(project(tmp_path), docker_file)


def labelled(tmp_path, monkeypatch, label=None):
    label = label or container.image_label(project(tmp_path), dockerfile(tmp_path))
    monkeypatch.setenv("FAKE_DOCKER_LABEL", label)


def test_an_image_with_the_current_label_is_ready(docker, tmp_path, monkeypatch):
    labelled(tmp_path, monkeypatch)
    container.image_ready(project(tmp_path), "factory-test:x", dockerfile(tmp_path))
    argv = docker.calls[1]
    assert argv[:3] == ["image", "inspect", "--format"] and argv[-1] == "factory-test:x"
    assert container.LABEL in argv[3]
    assert [call[0] for call in docker.calls] == ["version", "image"]  # nothing built or pulled


@pytest.mark.parametrize("env", [{"FAKE_DOCKER_INSPECT_EXIT": "1"},  # no such image
                                 {"FAKE_DOCKER_LABEL": "old"}, {}])  # outdated, no label
def test_a_missing_or_outdated_image_says_how_to_build_it(docker, tmp_path, monkeypatch, env):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    folder = project(tmp_path)
    with pytest.raises(SandboxError) as error:
        container.image_ready(folder, "factory-test:x", dockerfile(tmp_path))
    command = container.build_command(folder, "factory-test:x")
    assert command in str(error.value)
    assert "build_image.py" in command and str(folder) in command and "factory-test:x" in command


def test_image_ready_with_a_stopped_daemon_says_so_not_that_the_image_is_missing(
        docker, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_VERSION_EXIT", "1")
    monkeypatch.setenv("FAKE_DOCKER_INSPECT_EXIT", "1")
    with pytest.raises(SandboxError, match="daemon") as error:
        container.image_ready(project(tmp_path), "factory-test:x", dockerfile(tmp_path))
    assert "missing" not in str(error.value)


def test_image_ready_without_docker_is_a_sandbox_error(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(SandboxError, match="docker"):
        container.image_ready(project(tmp_path), "x", dockerfile(tmp_path))


def test_build_sends_only_the_dependencies_and_the_recipe_to_docker(docker, tmp_path):
    folder, docker_file = project(tmp_path), dockerfile(tmp_path)
    container.build(folder, "factory-test:x", docker_file)
    argv = docker.calls[0]
    assert argv[0] == "build" and pairs(argv, "--tag") == ["factory-test:x"]
    label = container.image_label(folder, docker_file)
    assert pairs(argv, "--label") == [f"{container.LABEL}={label}"]
    assert docker.context == {"requirements.txt": "attrs\nrequests>=2\n",
                              "test.Dockerfile": docker_file.read_text()}
    assert pairs(argv, "--file")[0].endswith("test.Dockerfile")


def test_build_installs_the_test_group_too(docker, tmp_path):
    extra = '[dependency-groups]\ntest = ["pytest==9.2.0", "httpx==0.29.0"]\n'
    container.build(project(tmp_path, extra=extra), "factory-test:x", dockerfile(tmp_path))
    assert docker.context["requirements.txt"] == (
        "attrs\nrequests>=2\nhttpx==0.29.0\npytest==9.2.0\n")


def test_a_failed_build_is_a_sandbox_error(docker, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_DOCKER_BUILD_EXIT", "1")
    monkeypatch.setenv("FAKE_DOCKER_STDERR", "step\nERROR: no such package\n")
    with pytest.raises(SandboxError, match="code 1: ERROR: no such package"):
        container.build(project(tmp_path), "x", dockerfile(tmp_path))
    assert not (tmp_path / "x").exists()


def test_a_missing_docker_binary_stops_the_build(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(SandboxError, match="docker"):
        container.build(project(tmp_path), "x", dockerfile(tmp_path))


class Terminal(io.StringIO):
    def __init__(self, text="", tty=True):
        super().__init__(text)
        self.tty = tty

    def isatty(self):
        return self.tty


def build_cli(tmp_path, answer, tty=True):
    out = io.StringIO()
    code = build_image.main([str(project(tmp_path)), "--image", "factory-test:x",
                             "--dockerfile", str(dockerfile(tmp_path))],
                            stdin=Terminal(answer, tty), stdout=out)
    return code, out.getvalue()


def test_the_build_command_shows_the_plan_and_builds_after_a_yes(docker, tmp_path):
    code, shown = build_cli(tmp_path, "yes\n")
    assert code == 0
    for text in ("attrs", "requests>=2", f"python:3.12-slim@sha256:{DIGEST}",
                 container.image_label(project(tmp_path), dockerfile(tmp_path)), "download"):
        assert text in shown
    assert [call[0] for call in docker.calls] == ["build"]


def test_the_plan_lists_the_test_group_packages_separately(docker, tmp_path):
    extra = '[dependency-groups]\ntest = ["httpx==0.29.0"]\n'
    out = io.StringIO()
    build_image.main([str(project(tmp_path, extra=extra)), "--image", "factory-test:x",
                      "--dockerfile", str(dockerfile(tmp_path))], stdin=Terminal("no\n"),
                     stdout=out)
    lines = out.getvalue().splitlines()
    assert any(line.startswith("Test group packages") and "httpx==0.29.0" in line
               for line in lines)
    assert not any(line.startswith("Packages to install") and "httpx" in line for line in lines)


@pytest.mark.parametrize("answer", ["", "no\n", "y\n", "YES please\n"])
def test_anything_but_yes_builds_nothing(docker, tmp_path, answer):
    code, shown = build_cli(tmp_path, answer)
    assert code == 1 and "attrs" in shown
    assert not docker.log.exists()


def test_without_a_terminal_nothing_is_built_even_if_yes_is_piped(docker, tmp_path):
    code, shown = build_cli(tmp_path, "yes\n", tty=False)
    assert code == 1 and "terminal" in shown
    assert not docker.log.exists()


def test_a_placeholder_digest_stops_the_build_command_before_the_question(docker, tmp_path):
    out = io.StringIO()
    bad = dockerfile(tmp_path, "python:3.12-slim@sha256:PLACEHOLDER")
    code = build_image.main([str(project(tmp_path)), "--image", "x", "--dockerfile", str(bad)],
                            stdin=Terminal("yes\n"), stdout=out)
    assert code == 1 and f"{bad}:2" in out.getvalue()
    assert not docker.log.exists()


@pytest.mark.parametrize("folder, image", [
    ("shop", "factory-test:shop"),
    ("My Shop (v2)", "factory-test:My-Shop--v2-"),
    (".hidden", "factory-test:hidden"),
    ("...", "factory-test:project"),
    ("x" * 300, "factory-test:" + "x" * 100)])
def test_the_image_of_a_project_is_named_after_its_folder(tmp_path, folder, image):
    assert container.image_name(tmp_path / folder) == image
