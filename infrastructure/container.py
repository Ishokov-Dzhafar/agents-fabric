"""The only place that calls `docker`: runs tests in a locked-down container (e2-plan, stage 3)."""
import json
import os
import stat
import uuid
from typing import NamedTuple

import defusedxml.ElementTree as ET
from defusedxml import DefusedXmlException

from application.ports import SandboxError
from infrastructure import process

PIDS_LIMIT = 256
INFRASTRUCTURE_EXIT_CODES = (125, 126, 127)  # docker run failed, or could not start the command
MAX_OUT_BYTES = 5 * 1024 * 1024
MAX_CASES = 1000
MAX_TEXT = 300
USER = "65534:65534"  # nobody: never root inside the container


class ReportError(Exception):
    """A file in /out is missing, unsafe or corrupt. The code under test can write there, so this
    is a failed run, not an infrastructure error. Messages never repeat file contents."""


class Result(NamedTuple):
    returncode: int | None  # None when the run timed out
    timed_out: bool


def mount(source, target, readonly):
    if "," in str(source):  # a comma would add mount options
        raise SandboxError("a mounted folder name holds a comma")
    options = f"type=bind,source={source},target={target}"
    return ["--mount", options + (",readonly" if readonly else "")]


def run_container(image, app, tests, out, cmd, timeout):
    """Run `cmd` in `image`; the container name is unique."""
    name = f"factory-test-{uuid.uuid4().hex[:12]}"
    argv = ["docker", "run", "--rm", "--name", name, "--network", "none", "--pull", "never",
            "--cpus", "2", "--memory", "4g", "--memory-swap", "4g",
            "--pids-limit", str(PIDS_LIMIT), "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", USER, "--read-only",
            # The same as `--tmpfs /tmp`; Bandit B108 takes that literal for a host temp file.
            "--mount", "type=tmpfs,destination=/tmp",
            *mount(app, "/app", True), *mount(tests, "/tests", True), *mount(out, "/out", False),
            image, *cmd]
    try:
        proc = process.run(argv, check=False, timeout=timeout)
    except FileNotFoundError as exc:
        raise SandboxError("docker is not installed or not in PATH") from exc
    except process.TimeoutExpired:
        # Stopping the `docker run` process does not stop the container.
        if process.run(["docker", "kill", name], check=False).returncode:
            raise SandboxError("the container did not stop after the timeout") from None
        return Result(None, True)
    if proc.returncode in INFRASTRUCTURE_EXIT_CODES:
        detail = (proc.stderr or "").strip().split("\n")[0][:200]
        raise SandboxError(f"docker exited with code {proc.returncode}: {detail}")
    return Result(proc.returncode, False)


def read_out(out, name):
    """Bytes of the plain file `name` in `out`, or ReportError: a symlink, a file that is not
    regular or one over MAX_OUT_BYTES is not read."""
    if name in ("", ".", "..") or "/" in name or "\0" in name:
        raise ReportError("not a plain file name")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK  # a FIFO must not block the open
    try:
        fd = os.open(os.path.join(out, name), flags)
    except OSError as exc:
        raise ReportError(f"cannot open the report ({exc.strerror})") from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ReportError("the report is not a regular file")
    with os.fdopen(fd, "rb") as handle:  # read() loops over short reads
        data = handle.read(MAX_OUT_BYTES + 1)
    if len(data) > MAX_OUT_BYTES:
        raise ReportError("the report is too large")
    return data


def read_json(out, name):
    try:
        return json.loads(read_out(out, name))
    except ValueError:  # JSONDecodeError and UnicodeDecodeError
        raise ReportError("the report is not valid JSON") from None


def first_line(text):
    return (text or "").strip().split("\n")[0][:MAX_TEXT]


def read_junit(out, name):
    """Cases of a JUnit report as {name, outcome, message}: at most MAX_CASES, texts cut to
    MAX_TEXT. ReportError unless it is a well-formed `testsuite` or `testsuites` document; XML
    entities are refused."""
    try:
        root = ET.fromstring(read_out(out, name))
    except (ET.ParseError, DefusedXmlException):
        raise ReportError("the report is not valid JUnit XML") from None
    if root.tag not in ("testsuite", "testsuites"):
        raise ReportError("the report is not valid JUnit XML")
    cases = []
    for case in root.iter("testcase"):
        outcome, message = "passed", ""
        for tag, label in (("error", "error"), ("failure", "failed"), ("skipped", "skipped")):
            found = case.find(tag)
            if found is not None:
                outcome, message = label, first_line(found.get("message"))
                break
        cases.append({"name": (case.get("name") or "")[:MAX_TEXT], "outcome": outcome,
                      "message": message})
        if len(cases) == MAX_CASES:
            break
    return cases
