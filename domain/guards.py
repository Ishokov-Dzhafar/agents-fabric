"""Guardrails: what the factory lets reach git, gh and the file system."""
import re


class GuardError(ValueError):
    """An argument or name was refused before anything ran."""


GIT_COMMANDS = {"symbolic-ref", "switch", "pull", "status", "diff", "add", "commit", "push"}
GH_COMMANDS = {"pr"}
# The project's own hooks must not run in the orchestrator's git: this is the only `-c` allowed.
NO_HOOKS = ["-c", "core.hooksPath=/dev/null"]
# Options that run a program or write a file named by the caller.
FORBIDDEN_OPTIONS = ("--exec", "--upload-pack", "--receive-pack", "--output", "--config")


def git_argv(project, *args):
    """`git -C project` without the project's hooks, followed by `args`."""
    return ["git", "-C", project, *NO_HOOKS, *args]


def check_command(cmd):
    """Raise GuardError unless `cmd` may start: argv of text without NUL; git and gh only with
    the subcommands the factory uses and without options that run a program or write a file.
    Messages never repeat the offending value."""
    if not cmd or not all(isinstance(arg, str) and "\0" not in arg for arg in cmd):
        raise GuardError("command must be a non-empty list of text without NUL")
    tool, args = cmd[0].rsplit("/", 1)[-1], list(cmd[1:])
    if tool not in ("git", "gh"):
        return
    if tool == "git" and args[:1] == ["-C"]:
        args = args[2:]
        if args[:2] == NO_HOOKS:
            args = args[2:]
    if not args or args[0] not in (GIT_COMMANDS if tool == "git" else GH_COMMANDS):
        raise GuardError(f"{tool} subcommand is not allowed")
    for arg in args[1:]:
        if arg == "--":  # what follows are paths
            break
        if arg.startswith(FORBIDDEN_OPTIONS):
            raise GuardError(f"{tool} option is not allowed")


REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")
REF_MAX = 100


def check_ref(name):
    """The branch or feature name itself, or GuardError: plain characters, no leading `-` or `/`,
    no `..`, `//`, trailing `/` or `.lock`. The message never repeats the name."""
    if (not isinstance(name, str) or len(name) > REF_MAX or not REF.fullmatch(name)
            or ".." in name or "//" in name or name.endswith(("/", ".lock"))):
        raise GuardError("not a plain branch name: use letters, digits, `.`, `_`, `-` and `/`")
    return name
