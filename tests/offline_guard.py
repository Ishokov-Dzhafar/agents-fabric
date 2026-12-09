"""Offline guards for the whole suite (task 009): no live model CLI, credential store or network.

A blocked call raises `OfflineViolation` and is also recorded in `VIOLATIONS` (short closed strings,
never an argv or a path), so a test that swallows the exception still fails at teardown."""
import builtins
import io
import ipaddress
import os
import re
import shutil
import socket
import subprocess
from pathlib import Path

BLOCKED_PROGRAMS = {"claude", "codex", "gemini", "security"}
WRAPPERS = {"sh", "bash", "zsh", "env", "nohup", "xargs", "timeout", "command", "exec"}
KEY_VARIABLES = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                 "CLAUDE_CODE_OAUTH_TOKEN", "GEMINI_API_KEY")
HOME = Path.home()
VIOLATIONS: list[str] = []

_REAL_HOME = os.path.realpath(HOME)
_WORDS = re.compile(r"[\s|;&()<>`'\"]+")
_LOOPBACK_NAMES = {"localhost"}


class OfflineViolation(AssertionError):
    """A call that would reach a live model, a credential store or the network."""


def _violate(kind):
    VIOLATIONS.append(kind)
    raise OfflineViolation(kind)


def take_violations():
    taken = list(VIOLATIONS)
    VIOLATIONS.clear()
    return taken


def _blocked_name(token):
    name = os.path.basename(str(token))
    return name if name in BLOCKED_PROGRAMS else None


def _blocked_words(text):
    return next((n for w in _WORDS.split(text) if (n := _blocked_name(w))), None)


def check_argv(argv):
    """A list is an argv; a str is a shell command line (shell=True)."""
    if isinstance(argv, str):
        found = _blocked_words(argv)
    else:
        tokens = [os.fsdecode(t) for t in argv]
        found = None
        if tokens:
            head = tokens[0]
            resolved = shutil.which(head) or head
            found = _blocked_name(head) or _blocked_name(os.path.realpath(resolved))
            if found is None and os.path.basename(head) in WRAPPERS:
                found = next((n for t in tokens[1:] if (n := _blocked_words(t))), None)
    if found:
        _violate(f"program:{found}")


def _is_store(path):
    real = os.path.realpath(path)
    if real == _REAL_HOME or not real.startswith(_REAL_HOME + os.sep):
        return False
    parts = real[len(_REAL_HOME) + 1:].split(os.sep)
    first = parts[0]
    if first in (".claude.json", ".codex", ".claude") and len(parts) > 1:
        return "/".join(parts[:2]) in (".claude/.credentials.json", ".codex/auth.json")
    if first == ".claude.json":
        return True
    if first.startswith((".openai", ".anthropic")):
        return True
    if first == "Library":
        return len(parts) > 1 and parts[1] == "Keychains"
    return first == ".config" and len(parts) > 1 and parts[1].startswith(("openai", "anthropic"))


def check_path(path):
    if isinstance(path, int):
        return
    if _is_store(os.fsdecode(path)):
        _violate("credential-store")


def check_address(addr):
    if not isinstance(addr, tuple):
        return
    check_host(addr[0])


def check_host(host):
    if host is None or host == "":
        return
    host = host.decode() if isinstance(host, bytes) else host
    if host in _LOOPBACK_NAMES:
        return
    try:
        if ipaddress.ip_address(host.split("%")[0]).is_loopback:
            return
    except ValueError:
        pass
    _violate("network")


def install(monkeypatch):
    real_init = subprocess.Popen.__init__

    def popen_init(self, args, *rest, **kwargs):
        self._child_created = False  # Popen.__del__ needs it when __init__ is refused
        shell = kwargs.get("shell", rest[7] if len(rest) > 7 else False)
        if kwargs.get("executable"):
            check_argv([kwargs["executable"]])
        if isinstance(args, (str, bytes, os.PathLike)):
            command = os.fsdecode(args)
            check_argv(command if shell else [command])
        else:
            check_argv(" ".join(os.fsdecode(a) for a in args) if shell else list(args))
        real_init(self, args, *rest, **kwargs)

    real_system, real_spawn = os.system, os.posix_spawn

    def system(command):
        check_argv(os.fsdecode(command))
        return real_system(command)

    def posix_spawn(path, argv, *rest, **kwargs):
        check_argv([os.fsdecode(path)])
        check_argv(list(argv))
        return real_spawn(path, argv, *rest, **kwargs)

    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def connect(self, address):
        check_address(address)
        return real_connect(self, address)

    def connect_ex(self, address):
        check_address(address)
        return real_connect_ex(self, address)

    def getaddrinfo(host, *rest, **kwargs):
        check_host(host)
        return real_getaddrinfo(host, *rest, **kwargs)

    real_open, real_os_open = builtins.open, os.open

    def guarded_open(file, *rest, **kwargs):
        check_path(file)
        return real_open(file, *rest, **kwargs)

    def os_open(path, *rest, **kwargs):
        check_path(path)
        return real_os_open(path, *rest, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "__init__", popen_init)
    monkeypatch.setattr(os, "system", system)
    monkeypatch.setattr(os, "posix_spawn", posix_spawn)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(io, "open", guarded_open)
    monkeypatch.setattr(os, "open", os_open)
