"""The shared check command sends a source snapshot to an offline Docker image."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def project(tmp_path):
    root = tmp_path / "project with spaces"
    (root / "scripts").mkdir(parents=True)
    runner = REPO / "scripts" / "check_container.py"
    if runner.exists():
        shutil.copy2(runner, root / "scripts" / runner.name)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "tracked.py").write_text("before = True\n")
    (root / ".gitignore").write_text("ignored.py\n.env\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    (root / "tracked.py").write_text("after = True\n")
    (root / "new_test.py").write_text("new = True\n")
    (root / "ignored.py").write_text("ignored = True\n")
    (root / ".env").write_text("FAKE_SECRET=hidden\n")
    (root / ".env.local").write_text("FAKE_SECRET=hidden\n")
    for name in (".claude.json", ".git-credentials", ".netrc", ".npmrc", ".pypirc"):
        (root / name).write_text("fake credentials\n")
    (root / ".ssh").mkdir()
    (root / ".ssh" / "id_fake").write_text("fake private key\n")
    (root / "outside-link").symlink_to(tmp_path)
    (root / "tracked-directory").mkdir()
    (root / "tracked-directory" / "outside.txt").write_text("safe source\n")
    subprocess.run(["git", "add", "tracked-directory"], cwd=root, check=True)
    (root / "tracked-directory" / "outside.txt").unlink()
    (root / "tracked-directory").rmdir()
    (tmp_path / "outside.txt").write_text("fake secret outside project\n")
    (root / "tracked-directory").symlink_to(tmp_path)
    tools = tmp_path / "tools"
    tools.mkdir()
    docker = tools / "docker"
    docker.write_text(
        f"#!{sys.executable}\n"
        "import json, os, pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "mount = args[args.index('--mount') + 1]\n"
        "source = pathlib.Path(mount.split('source=', 1)[1].split(',target=', 1)[0])\n"
        "files = {str(p.relative_to(source)): p.read_text() "
        "for p in source.rglob('*') if p.is_file()}\n"
        "directories = {str(p.relative_to(source)): p.stat().st_mode & 0o777 "
        "for p in source.rglob('*') if p.is_dir()}\n"
        "pathlib.Path(os.environ['DOCKER_CALL']).write_text("
        "json.dumps({'args': args, 'files': files, 'directories': directories, "
        "'root_mode': source.stat().st_mode & 0o777}))\n"
        "raise SystemExit(int(os.environ.get('DOCKER_EXIT', '0')))\n"
    )
    docker.chmod(0o755)
    call = tmp_path / "docker-call.json"
    environment = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}",
                   "DOCKER_CALL": str(call)}
    return root, call, environment


def test_check_command_uses_changed_and_untracked_sources_without_host_secrets(tmp_path):
    root, call, environment = project(tmp_path)
    result = subprocess.run([sys.executable, "scripts/check_container.py"], cwd=root,
                            env=environment, capture_output=True, text=True, umask=0o077)
    assert result.returncode == 0, result.stderr
    sent = json.loads(call.read_text())
    assert sent["files"]["tracked.py"] == "after = True\n"
    assert sent["files"]["new_test.py"] == "new = True\n"
    assert not {".env", ".env.local", ".ssh/id_fake", "ignored.py", "outside-link",
                "tracked-directory/outside.txt", ".claude.json", ".git-credentials",
                ".netrc", ".npmrc", ".pypirc"} & set(sent["files"])
    assert not any(path.startswith(".git/") for path in sent["files"])
    assert sent["root_mode"] == 0o755
    assert set(sent["directories"].values()) == {0o755}
    args = sent["args"]
    assert args[:2] == ["run", "--rm"]
    assert args[args.index("--network") + 1] == "none"
    assert args[args.index("--pull") + 1] == "never"
    assert "readonly" in args[args.index("--mount") + 1]
    assert "agents-fabric-check:local" in args
    assert args[-1] == "check"
    assert (root / "tracked.py").read_text() == "after = True\n"


@pytest.mark.parametrize("exit_code", [1, 125])
def test_check_command_preserves_docker_failure_and_supports_security(tmp_path, exit_code):
    root, call, environment = project(tmp_path)
    result = subprocess.run(
        [sys.executable, "scripts/check_container.py", "--image", "custom:check",
         "--target", "security"], cwd=root,
        env={**environment, "DOCKER_EXIT": str(exit_code)}, capture_output=True, text=True)
    assert result.returncode == exit_code
    sent = json.loads(call.read_text())
    assert "custom:check" in sent["args"]
    assert sent["args"][-1] == "security"


def test_make_exposes_image_build_and_offline_check_commands():
    build = subprocess.run(["make", "-n", "check-image"], cwd=REPO, check=False,
                           capture_output=True, text=True)
    assert build.returncode == 0, build.stderr
    assert "docker build" in build.stdout
    assert "docker/check.Dockerfile" in build.stdout
    check = subprocess.run(["make", "-n", "check-container", "CHECK_TARGET=security"],
                           cwd=REPO, check=False, capture_output=True, text=True)
    assert check.returncode == 0, check.stderr
    assert "scripts/check_container.py" in check.stdout
    assert "--target security" in check.stdout
