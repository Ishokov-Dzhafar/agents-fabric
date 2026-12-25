"""The project's formatter: its declaration, and which of its changes the host takes back
(e2-plan, task 14a). Nothing here runs a project command: that happens in the test container."""
import tomllib
from pathlib import Path

from application.ports import SandboxError
from domain.path_rules import stage_allows
from infrastructure.llm.review_tools import is_env
from infrastructure.workspace import ENV_DIRS

MAX_ARGS = 20
MAX_ARG = 200


def declared_command(project):
    """`[tool.factory] format` of the project's pyproject.toml as an argv list, or None when the
    project declares none. SandboxError unless it is a short list of plain strings."""
    try:
        data = tomllib.loads((Path(project) / "pyproject.toml").read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):  # a TOML or UTF-8 error is a ValueError
        raise SandboxError("cannot read the project's pyproject.toml") from None
    command = data.get("tool", {}).get("factory", {}).get("format")
    if command is None:
        return None
    if not (isinstance(command, list) and 0 < len(command) <= MAX_ARGS
            and all(isinstance(arg, str) and 0 < len(arg) <= MAX_ARG and "\0" not in arg
                    for arg in command) and not command[0].startswith("-")):
        raise SandboxError("[tool.factory] format in pyproject.toml must be a list of up to "
                           f"{MAX_ARGS} non-empty strings that starts with a command")
    return command


def split_paths(project, stage, paths):
    """(files, rejected) of the agent's changed `paths`: the formatter may touch and the host may
    take back only an existing plain file inside the project that `stage` may change, reached
    without a symlink, outside the environment and run folders, not an .env file (the container gets
    no copy of runs or .env files), and not named like an option."""
    root = Path(project).resolve()

    def plain(path):
        parts = Path(path).parts
        full = root / path
        return (not Path(path).is_absolute() and ".." not in parts and not path.startswith("-")
                and not ENV_DIRS & set(parts) and ".runs" not in parts
                and not any(map(is_env, parts)) and full.resolve() == root.joinpath(*parts)
                and full.is_file())
    files = [path for path in paths if plain(path) and stage_allows(stage, path)]
    return files, [path for path in paths if path not in files]


def take_back(project, files, report):
    """(taken, rejected): the contents the formatter changed in `files` (already checked by
    split_paths) are written into the project; every other change it made is only named."""
    taken = [path for path in files if path in report["changed"]]
    for path in taken:
        (Path(project) / path).write_bytes(report["changed"][path].encode())
    rejected = [*(path for path in report["changed"] if path not in taken),
                *report["removed"], *report["others"]]
    return taken, rejected
