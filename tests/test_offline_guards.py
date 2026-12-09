"""Offline guards (task 009, EC-17): the suite fails on a live model or network call.

Seam (new TEST-SUPPORT module `tests/offline_guard.py` plus one autouse fixture in
`tests/conftest.py`; no production code):

- `offline_guard.OfflineViolation(AssertionError)`: what a blocked call raises. A violation is
  also RECORDED in `offline_guard.VIOLATIONS` (a list of short closed strings, never an argv or a
  path), so a test that swallows the exception (`except Exception`, `except OSError`) still fails:
  the autouse fixture `offline_guard`, in `tests/conftest.py`, calls `offline_guard.install(
  monkeypatch)` for every test, deletes the model credential variables `offline_guard.
  KEY_VARIABLES` from the environment, and at teardown fails the test if `VIOLATIONS` is not
  empty. `offline_guard.take_violations()` returns the list and clears it (a test that blocks a
  call on purpose takes it, so that teardown passes).
- Pure checks, each raising and recording one violation (and returning None when allowed):
  `check_argv(argv)` (a list, or a str for shell=True), `check_path(path)`, `check_address(addr)`.
- `install` patches, with monkeypatch: `subprocess.Popen.__init__`, `os.system`,
  `os.posix_spawn`, `socket.socket.connect`, `socket.socket.connect_ex`, `socket.getaddrinfo`,
  `builtins.open`, `io.open` and `os.open` to call those checks first.
- Programs: `BLOCKED_PROGRAMS == {"claude", "codex", "gemini", "security"}` by the basename of
  argv[0] (also its real path). A str command (shell=True) is blocked when ANY of its words has a
  blocked basename (pipelines included). For a list, the shell wrappers `sh bash zsh env nohup
  xargs timeout command exec` are blocked when any later token, or any word of a `-c` string,
  has a blocked basename.
  Everything else (sys.executable, git, a fake docker script) is allowed; a blocked name that is
  only an ARGUMENT of an ordinary program (`git log --grep claude`) is allowed.
- Credential stores (`offline_guard.HOME` is the real home, taken once at import): `~/.claude.json`,
  `~/.claude/.credentials.json`, `~/.codex/auth.json`, `~/.config/openai*`, `~/.config/
  anthropic*`, `~/.openai*`, `~/.anthropic*` and `~/Library/Keychains`, found through
  `os.path.realpath` (a symlink to one is blocked), also when the file does not exist. The same
  names under a test's own tmp dir are allowed.
- Network: only loopback (`127.0.0.1`, `::1`, `localhost`) and AF_UNIX paths; any other address
  or name, in `connect`, `connect_ex` or `getaddrinfo` (DNS is a leak too), is blocked.
"""
import os
import socket
import stat
import subprocess
import sys
import textwrap
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import offline_guard
import pytest
from llm_conformance import VALID_REPLY
from offline_guard import OfflineViolation
from test_api_bootstrap import api, project_dir, qualify
from test_provider_qualification import ReviewerClient

from application.agent import AgentError, ErrorCategory
from infrastructure import bootstrap
from infrastructure.llm import qualification
from infrastructure.llm.api_reviewer import ApiReviewerAgent

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
TESTS = Path(__file__).resolve().parent
PYTHONPATH = os.pathsep.join([str(TESTS), str(TESTS.parent)])


def blocked(call, *args, **kwargs):
    """The call is refused as a violation, which is recorded once and taken (so teardown passes)."""
    with pytest.raises(OfflineViolation):
        call(*args, **kwargs)
    assert len(offline_guard.take_violations()) == 1


def allowed(call, *args, **kwargs):
    result = call(*args, **kwargs)
    assert offline_guard.take_violations() == []
    return result


def fake_program(directory, name, marker):
    """An executable `name` that writes `marker` when it really runs: a safe canary."""
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / name
    script.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script


# ---- the guard is on for every test -----------------------------------------------------------

def test_the_guard_is_installed_for_every_test_without_asking(tmp_path, monkeypatch):
    marker = tmp_path / "ran"
    fake_program(tmp_path / "bin", "claude", marker)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    blocked(subprocess.run, ["claude", "-p", "hi"], check=False)

    assert not marker.exists()


@pytest.mark.parametrize("name", ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                                  "CLAUDE_CODE_OAUTH_TOKEN", "GEMINI_API_KEY"])
def test_model_credential_variables_are_removed_from_the_environment(name):
    assert name in offline_guard.KEY_VARIABLES
    assert name not in os.environ


def test_the_fixture_fails_a_test_that_swallows_the_violation(tmp_path):
    """Run in a child pytest with this suite's conftest as a plugin: `except BaseException`
    around a blocked call must not make the test pass."""
    bin_dir = tmp_path / "bin"
    marker = tmp_path / "ran"
    fake_program(bin_dir, "claude", marker)
    case = tmp_path / "case"
    case.mkdir()
    (case / "test_swallow.py").write_text(textwrap.dedent("""
        import socket
        import subprocess

        def test_swallowed_process():
            try:
                subprocess.run(["claude", "-p", "hi"], check=False)
            except BaseException:
                pass

        def test_swallowed_network():
            try:
                socket.create_connection(("api.openai.com", 443), timeout=1)
            except BaseException:
                pass

        def test_swallowed_credentials():
            try:
                open(__import__("os").path.expanduser("~/.claude/.credentials.json"))
            except BaseException:
                pass
    """))
    env = {"PATH": str(bin_dir), "PYTHONPATH": PYTHONPATH, "HOME": os.environ.get("HOME", "")}

    done = subprocess.run([sys.executable, "-m", "pytest", "-p", "conftest", "-p",
                           "no:cacheprovider", "-q", "--no-header", str(case)], cwd=case, env=env,
                          capture_output=True, text=True, timeout=120, check=False)

    assert done.returncode != 0
    assert "3 errors" in done.stdout or "3 failed" in done.stdout
    assert not marker.exists()


def test_the_fixture_lets_a_clean_test_with_controlled_subprocess_and_loopback_pass(tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    (case / "test_clean.py").write_text(textwrap.dedent("""
        import socket
        import subprocess
        import sys

        def test_clean(tmp_path):
            out = subprocess.run([sys.executable, "-c", "print(1)"], capture_output=True,
                                 text=True, check=True).stdout
            assert out.strip() == "1"
            server = socket.socket()
            server.bind(("127.0.0.1", 0))
            server.listen()
            client = socket.create_connection(server.getsockname(), timeout=2)
            client.close()
            server.close()
    """))
    env = {"PATH": str(tmp_path), "PYTHONPATH": PYTHONPATH, "HOME": os.environ.get("HOME", "")}

    done = subprocess.run([sys.executable, "-m", "pytest", "-p", "conftest", "-p",
                           "no:cacheprovider", "-q", "--no-header", str(case)], cwd=case, env=env,
                          capture_output=True, text=True, timeout=120, check=False)

    assert done.returncode == 0, done.stdout
    assert "1 passed" in done.stdout


# ---- programs ---------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [
    ["claude"], ["claude", "-p", "prompt"], ["/usr/local/bin/claude", "--version"],
    ["/Users/x/.local/bin/claude", "-p"], ["codex", "exec", "x"], ["gemini", "-p", "x"],
    ["security", "find-generic-password", "-s", "Claude Code-credentials"],
    ["/usr/bin/security", "dump-keychain"],
    ["sh", "-c", "claude -p hi"], ["bash", "-lc", "cd /tmp && security find-generic-password"],
    ["env", "FOO=1", "claude", "-p"], ["nohup", "claude"], ["timeout", "5", "claude"],
    ["xargs", "claude"], "claude -p hi", "echo x | security dump-keychain"])
def test_a_real_model_cli_or_keychain_process_is_blocked(argv):
    blocked(offline_guard.check_argv, argv)


@pytest.mark.parametrize("argv", [
    [sys.executable, "-c", "print(1)"], ["git", "init", "-q", "repo"],
    ["git", "log", "--grep", "claude"], ["git", "commit", "-m", "security fix"],
    ["docker", "run", "image"], ["echo", "claude"], ["sh", "-c", "echo hi"],
    ["env", "FOO=1", sys.executable], ["make", "check"], "git status"])
def test_controlled_programs_and_git_are_allowed(argv):
    allowed(offline_guard.check_argv, argv)


def test_popen_is_patched_so_a_real_claude_never_starts(tmp_path, monkeypatch):
    marker = tmp_path / "ran"
    fake_program(tmp_path / "bin", "claude", marker)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")

    blocked(subprocess.Popen, ["claude", "-p", "x"])
    blocked(subprocess.run, "claude -p x", shell=True, check=False)
    blocked(os.system, "claude -p x")
    blocked(os.posix_spawn, str(tmp_path / "bin" / "claude"), ["claude"], {})

    assert not marker.exists()


def test_git_and_the_interpreter_still_run_for_real(tmp_path):
    repo = tmp_path / "repo"

    allowed(subprocess.run, ["git", "init", "-q", str(repo)], check=True)
    out = allowed(subprocess.run, [sys.executable, "-c", "print('ok')"], capture_output=True,
                  text=True, check=True)

    assert (repo / ".git").is_dir() and out.stdout == "ok\n"


# ---- credential stores ------------------------------------------------------------------------

HOME = offline_guard.HOME
STORES = [".claude.json", ".claude/.credentials.json", ".codex/auth.json",
          ".config/openai/credentials", ".config/anthropic/api_key", ".openai/config",
          ".anthropic/key", "Library/Keychains/login.keychain-db"]


@pytest.mark.parametrize("relative", STORES)
def test_reading_a_model_credential_store_is_blocked_even_when_the_file_is_missing(relative):
    path = HOME / relative

    blocked(offline_guard.check_path, path)
    blocked(offline_guard.check_path, str(path))
    blocked(open, path)
    blocked(open, str(path), "rb")
    blocked(Path(path).read_text)
    blocked(os.open, str(path), os.O_RDONLY)


def test_a_symlink_to_a_credential_store_is_blocked(tmp_path):
    link = tmp_path / "innocent.txt"
    link.symlink_to(HOME / ".claude" / ".credentials.json")

    blocked(offline_guard.check_path, link)
    blocked(Path(link).read_text)


@pytest.mark.parametrize("relative", [".claude.json", ".claude/.credentials.json",
                                      ".config/openai/credentials", ".codex/auth.json"])
def test_the_same_names_inside_a_tests_own_directory_are_allowed(tmp_path, relative):
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fake")

    assert allowed(path.read_text) == "fake"
    allowed(offline_guard.check_path, path)


def test_ordinary_files_stay_readable(tmp_path):
    plain = tmp_path / "a.txt"
    plain.write_text("x")

    assert allowed(plain.read_text) == "x"
    allowed(offline_guard.check_path, HOME / ".gitconfig")
    allowed(offline_guard.check_path, 7)  # a file descriptor is not a path


# ---- the network ------------------------------------------------------------------------------

@pytest.mark.parametrize("address", [
    ("api.openai.com", 443), ("api.anthropic.com", 443), ("93.184.216.34", 80),
    ("192.0.2.1", 443), ("::ffff:192.0.2.1", 443, 0, 0), ("example.com", 80)])
def test_an_outgoing_address_is_blocked(address):
    blocked(offline_guard.check_address, address)


@pytest.mark.parametrize("address", [
    ("127.0.0.1", 8080), ("::1", 8080, 0, 0), ("localhost", 8080), "/tmp/some.sock"])
def test_loopback_and_unix_sockets_are_allowed(address):
    allowed(offline_guard.check_address, address)


def test_connect_connect_ex_and_dns_are_patched():
    with socket.socket() as sock:
        blocked(sock.connect, ("192.0.2.1", 443))
        blocked(sock.connect_ex, ("192.0.2.1", 443))
    blocked(socket.getaddrinfo, "api.openai.com", 443)
    blocked(socket.create_connection, ("api.anthropic.com", 443), 0.1)


def test_http_client_and_urllib_cannot_reach_a_provider():
    import http.client

    connection = http.client.HTTPSConnection("api.openai.com", timeout=0.1)
    blocked(connection.request, "POST", "/v1/chat/completions", body=b"{}")
    blocked(urllib.request.urlopen, "https://api.anthropic.com/v1/messages", timeout=0.1)


def test_a_loopback_server_and_a_socketpair_still_work():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    client = allowed(socket.create_connection, server.getsockname(), 2)
    connected, _ = server.accept()
    client.sendall(b"ping")
    assert connected.recv(4) == b"ping"
    for sock in (client, connected, server):
        sock.close()
    left, right = socket.socketpair()
    left.close()
    right.close()
    allowed(socket.getaddrinfo, "localhost", 80)


# ---- the fake path needs no key, no login and no network --------------------------------------

@pytest.fixture
def wire(monkeypatch):
    """Replaces the transport factory of the bootstrap: records requests, returns a valid final."""
    import json

    state = type("State", (), {"made": [], "sent": []})()

    def make_transport(provider, env):
        state.made.append((provider, dict(env)))

        def transport(*, url, headers, body, timeout):
            state.sent.append(json.loads(body))
            if provider == "openai":
                answer = {"choices": [{"finish_reason": "stop", "message": {
                    "role": "assistant", "content": json.dumps(VALID_REPLY)}}],
                    "usage": {"prompt_tokens": 3, "completion_tokens": 4}}
            else:
                answer = {"type": "message", "stop_reason": "end_turn",
                          "content": [{"type": "text", "text": json.dumps(VALID_REPLY)}],
                          "usage": {"input_tokens": 3, "output_tokens": 4}}
            return 200, {}, json.dumps(answer).encode()

        return transport

    monkeypatch.setattr(bootstrap, "make_transport", make_transport)
    return state


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_self_test_profile_local_ports_and_the_api_loop_work_with_no_key_and_no_credentials(
        tmp_path, monkeypatch, wire, provider):
    for name in offline_guard.KEY_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)  # a developer machine may set it
    monkeypatch.setenv("HOME", str(tmp_path / "empty-home"))
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    project = project_dir(tmp_path)
    with (project / "pyproject.toml").open("a") as policy:
        policy.write('[tool.factory.llm.models.codex.api]\nreviewer = "model-1"\n')
    env = {"FACTORY_RUNS_DIR": str(tmp_path / "runs")}
    profile = api(provider)
    fixture = qualification.build_fixture(tmp_path / "sandbox")
    store = bootstrap.qualification_store(env)

    passed = qualification.qualify_self_test(profile, ReviewerClient(fixture), fixture, store, NOW)
    qualification.record_result(store, profile, "evals", True, NOW)
    ports = bootstrap.local_ports(profile, env, NOW)
    result = ports.run_agent("reviewer", "review", {
        "project": str(project), "spec_path": "specs/f.md", "task": {"path": "tasks/1.md"},
        "report": None, "mutation_score": None, "changed_files": ["app/core.py"],
        "diff": "+x\n"})

    assert passed.passed and isinstance(ports.agent, ApiReviewerAgent)
    assert result.output == VALID_REPLY and (result.tokens, len(wire.sent)) == (7, 1)
    assert offline_guard.take_violations() == []
    assert not [n for n in offline_guard.KEY_VARIABLES if n in os.environ]
    assert not (tmp_path / "empty-home").exists()  # nothing looked for a credential file there


def test_a_real_transport_without_a_key_fails_closed_before_any_connection(tmp_path):
    env = {"FACTORY_RUNS_DIR": str(tmp_path / "runs")}
    profile = api("claude")
    qualify(env, profile)

    with pytest.raises(AgentError) as missing:
        bootstrap.local_ports(profile, env, NOW)

    assert missing.value.category is ErrorCategory.AUTH
    assert offline_guard.take_violations() == []


def test_a_fake_adapter_through_the_real_agent_needs_nothing_from_the_machine(
        tmp_path, monkeypatch):
    from fake_llm import FakeLLMAdapter
    from test_api_reviewer import final

    monkeypatch.setenv("HOME", str(tmp_path / "empty-home"))
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    project = project_dir(tmp_path)
    adapter = FakeLLMAdapter([final()])

    result = ApiReviewerAgent(adapter).run_agent("reviewer", "review", {
        "project": str(project), "spec_path": "specs/f.md", "task": {"path": "tasks/1.md"},
        "report": None, "mutation_score": None, "changed_files": ["app/core.py"],
        "diff": "+x\n"})

    assert result.output == VALID_REPLY and len(adapter.requests) == 1
    assert offline_guard.take_violations() == []
