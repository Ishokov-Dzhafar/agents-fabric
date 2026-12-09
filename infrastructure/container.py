"""The only place that calls `docker`: runs tests in a locked-down container (e2-plan, stage 3)."""
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
import tomllib
import uuid
from pathlib import Path
from typing import NamedTuple

import defusedxml.ElementTree as ET
from defusedxml import DefusedXmlException

from application.ports import SandboxError
from infrastructure import process

PIDS_LIMIT = 256
INFRASTRUCTURE_EXIT_CODES = (125, 126, 127)  # docker run failed, or could not start the command
MAX_OUT_BYTES = 5 * 1024 * 1024
WORK_BYTES = 1024 ** 3  # the writable copy of the project that mutmut works in
MAX_CASES = 1000
MAX_TEXT = 300
USER = "65534:65534"  # nobody: never root inside the container
REPO_ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = REPO_ROOT / "docker" / "test.Dockerfile"
LABEL = "factory.deps-hash"
BUILD_TIMEOUT = 1800
BASE_IMAGE = re.compile(r"python:(\d+)\.(\d+)-slim@sha256:[0-9a-f]{64}")
PYTHON_MINIMUM = re.compile(r">=\s*(\d+)\.(\d+)")
# A plain requirement: no pip option, URL, path or marker can come through a project's pyproject.
REQUIREMENT = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9._, -]*\])?[<>=!~,A-Za-z0-9.* +-]*")


class ReportError(Exception):
    """A file in /out is missing, unsafe or corrupt. The code under test can write there, so this
    is a failed run, not an infrastructure error. Messages never repeat file contents."""


class Result(NamedTuple):
    returncode: int | None  # None when the run timed out
    timed_out: bool
    detail: str = ""  # first line of stderr: for the human's terminal only, never logged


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
            "--mount", f"type=tmpfs,destination=/work,tmpfs-size={WORK_BYTES}",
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
    line = (proc.stderr or "").strip().split("\n")[0][:200]
    return Result(proc.returncode, False, "".join(c for c in line if c.isprintable()))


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


class BuildPlan(NamedTuple):
    base: str
    python: tuple
    dependencies: list
    test_dependencies: list
    label: str


def read_requirements(project):
    """((major, minor) from `requires-python`, sorted `dependencies`, sorted requirements of the
    `test` dependency group that `dependencies` do not list) of the project's pyproject.toml.
    SandboxError unless every one is a plain requirement."""
    try:
        data = tomllib.loads((Path(project) / "pyproject.toml").read_text())
    except (OSError, ValueError):  # a TOML or UTF-8 error is a ValueError
        raise SandboxError("cannot read the project's pyproject.toml") from None
    section = data.get("project", {})
    match = PYTHON_MINIMUM.match(str(section.get("requires-python", "")))
    if not match:
        raise SandboxError("the project's requires-python must start with '>=X.Y'")
    dependencies = sorted(str(dep).strip() for dep in section.get("dependencies", []))
    group = data.get("dependency-groups", {}).get("test", [])
    tests = sorted({str(dep).strip() for dep in group} - set(dependencies))
    if not all(REQUIREMENT.fullmatch(dep) for dep in dependencies + tests):
        raise SandboxError("a dependency is not a plain requirement (no options, URLs, paths "
                           "or markers)")
    return (int(match[1]), int(match[2])), dependencies, tests


def base_image(dockerfile):
    """(image, (major, minor)) of the first FROM line, which must be pinned by digest."""
    for number, line in enumerate(Path(dockerfile).read_text().splitlines(), 1):
        if line.startswith("FROM "):
            image = line[5:].strip()
            match = BASE_IMAGE.fullmatch(image)
            if not match:
                raise SandboxError(f"{dockerfile}:{number}: the base image must be "
                                   "python:<version>-slim pinned by a real sha256 digest")
            return image, (int(match[1]), int(match[2]))
    raise SandboxError(f"{dockerfile}: no FROM line")


def image_label(project, dockerfile):
    """Hash of what is installed: the recipe, the Python minimum and the project's dependencies."""
    python, dependencies, tests = read_requirements(project)
    text = json.dumps({"dockerfile": Path(dockerfile).read_text(), "python": python,
                       "dependencies": dependencies, "tests": tests}, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def build_plan(project, dockerfile=DOCKERFILE):
    base, version = base_image(dockerfile)
    python, dependencies, tests = read_requirements(project)
    if version < python:
        raise SandboxError(f"the project needs Python {python[0]}.{python[1]} or newer, the "
                           f"image has {version[0]}.{version[1]}")
    return BuildPlan(base, python, dependencies, tests, image_label(project, dockerfile))


def image_name(project):
    """The tag of the test image of `project`, from its folder name (a valid Docker tag)."""
    tag = re.sub(r"[^A-Za-z0-9_.-]", "-", Path(project).resolve().name).lstrip(".-")[:100]
    return f"factory-test:{tag or 'project'}"


def build_command(project, image):
    """The command a human runs to build `image` for `project`."""
    script = REPO_ROOT / "scripts" / "build_image.py"
    return shlex.join([sys.executable, str(script), str(project), "--image", image])


def docker_ready():
    """Return if the docker client is installed and its daemon answers; otherwise SandboxError."""
    try:
        proc = process.run(["docker", "version", "--format", "{{.Server.Version}}"], check=False)
    except FileNotFoundError as exc:
        raise SandboxError("docker is not installed or not in PATH") from exc
    if proc.returncode:
        raise SandboxError("the docker daemon is not running: start Docker")


def image_ready(project, image, dockerfile=DOCKERFILE):
    """Return if `image` exists and carries the current label; otherwise SandboxError that says
    which command builds it. Nothing is built or pulled here."""
    docker_ready()
    label = image_label(project, dockerfile)
    argv = ["docker", "image", "inspect", "--format",
            '{{index .Config.Labels "' + LABEL + '"}}', image]
    try:
        proc = process.run(argv, check=False)
    except FileNotFoundError as exc:
        raise SandboxError("docker is not installed or not in PATH") from exc
    if proc.returncode or proc.stdout.strip() != label:
        state = "is missing" if proc.returncode else "is outdated"
        raise SandboxError(f"the test image {image} {state}; build it with: "
                           f"{build_command(project, image)}")


def build(project, image, dockerfile=DOCKERFILE):
    """`docker build` with only the recipe and the dependency list as the build context."""
    plan = build_plan(project, dockerfile)
    context = Path(tempfile.mkdtemp(prefix="factory-image-"))
    try:
        packages = plan.dependencies + plan.test_dependencies
        (context / "requirements.txt").write_text("".join(f"{dep}\n" for dep in packages))
        recipe = context / Path(dockerfile).name
        shutil.copyfile(dockerfile, recipe)
        argv = ["docker", "build", "--tag", image, "--label", f"{LABEL}={plan.label}",
                "--file", str(recipe), str(context)]
        try:
            proc = process.run(argv, check=False, timeout=BUILD_TIMEOUT)
        except FileNotFoundError as exc:
            raise SandboxError("docker is not installed or not in PATH") from exc
    finally:
        shutil.rmtree(context)
    if proc.returncode:
        lines = (proc.stderr or "").strip().split("\n")
        raise SandboxError(f"docker build failed with code {proc.returncode}: {lines[-1][:200]}")
