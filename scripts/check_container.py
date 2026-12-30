"""Run the factory's checks on a source snapshot in its prebuilt verification image."""
import argparse
import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET_PATHS = {".git", ".ssh", ".aws", ".codex", ".config", ".docker", ".claude.json",
                ".git-credentials", ".netrc", ".npmrc", ".pypirc"}


def included(path):
    parts = path.parts
    if any(part in SECRET_PATHS or part.startswith(".env") for part in parts):
        return False
    return ".claude" not in parts or parts[:2] == (".claude", "hooks")


async def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="agents-fabric-check:local")
    parser.add_argument("--target", choices=("check", "security"), default="check")
    args = parser.parse_args(argv)
    git = await asyncio.create_subprocess_exec(
        "git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
        cwd=ROOT, stdout=asyncio.subprocess.PIPE)
    output, _ = await git.communicate()
    if git.returncode:
        return git.returncode
    files = output.decode().split("\0")
    with tempfile.TemporaryDirectory(prefix="agents-fabric-check-") as temporary:
        snapshot = Path(temporary)
        snapshot.chmod(0o755)
        for name in files:
            path = Path(name)
            source = ROOT / path
            if (not name or not included(path) or source.is_symlink() or not source.is_file()
                    or not source.resolve().is_relative_to(ROOT)):
                continue
            destination = snapshot / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            for parent in destination.parents:
                if parent == snapshot:
                    break
                parent.chmod(0o755)
            shutil.copyfile(source, destination)
            destination.chmod(0o755 if source.stat().st_mode & 0o111 else 0o644)
        # The container receives source files only, with disposable Git metadata for pre-commit.
        command = '''cp -R /source/. . || exit $?
if ! cmp -s pyproject.toml /opt/check/pyproject.toml ||
   ! cmp -s .pre-commit-config.yaml /opt/check/.pre-commit-config.yaml; then
    printf '%s\\n' 'Check image is outdated. Run make check-image.' >&2
    exit 2
fi
git init -q && git add . && make "$1" VENV=/opt/venv
'''
        docker = await asyncio.create_subprocess_exec(
            "docker", "run", "--rm", "--network", "none", "--pull", "never",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--mount", f"type=bind,source={snapshot},target=/source,readonly",
            args.image, "sh", "-c", command, "check-container", args.target)
        return await docker.wait()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
