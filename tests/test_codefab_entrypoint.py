import os
import pty
import select
import shutil
import subprocess
import sys
import sysconfig
import time
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def installed_codefab(tmp_path_factory):
    temporary = tmp_path_factory.mktemp("installed-codefab")
    source = temporary / "source"
    source.mkdir()
    root = Path(__file__).resolve().parents[1]
    for package in ("application", "domain", "infrastructure", "orchestrator", "scripts"):
        shutil.copytree(root / package, source / package,
                        ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(root / "pyproject.toml", source / "pyproject.toml")
    environment = temporary / "environment"
    subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", "--without-pip",
                    str(environment)], check=True, capture_output=True, timeout=30)
    packages = environment / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}"
    (packages / "site-packages" / "check-dependencies.pth").write_text(
        sysconfig.get_path("purelib") + "\n")
    python = environment / "bin" / "python"
    installation = subprocess.run(
        [str(python), "-m", "pip", "install", "--no-index", "--no-deps",
         "--no-build-isolation", str(source)], capture_output=True, text=True, timeout=60)
    assert installation.returncode == 0, installation.stdout + installation.stderr
    return environment / "bin" / "codefab"


def console_session(executable, directory, inputs):
    assert executable.is_file(), "installed package must provide the codefab executable"
    master, slave = pty.openpty()
    try:
        with subprocess.Popen([str(executable)], stdin=slave, stdout=slave, stderr=slave,
                              cwd=directory, env=os.environ | {"TERM": "xterm-256color",
                                                              "PYTHONPATH": ""}) as process:
            try:
                transcript = b""
                for keys in inputs:
                    output = b""
                    deadline = time.monotonic() + 15
                    while b"codefab>" not in output and time.monotonic() < deadline:
                        if select.select([master], [], [], 0.1)[0]:
                            output += os.read(master, 65536)
                        assert process.poll() is None, output.decode(errors="replace")
                    assert b"codefab>" in output, output.decode(errors="replace")
                    transcript += output
                    os.write(master, keys)
                assert process.wait(timeout=15) == 0
                return transcript.decode(errors="replace")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    finally:
        os.close(master)
        os.close(slave)


def test_installed_codefab_opens_console_and_quits(installed_codefab, tmp_path):
    output = console_session(installed_codefab, tmp_path, (b"/quit\r",))
    assert "Codefab" in output


def test_installed_codefab_prints_help_without_a_terminal(installed_codefab, tmp_path):
    result = subprocess.run([str(installed_codefab)], input="", capture_output=True, text=True,
                            cwd=tmp_path, timeout=15)
    assert result.returncode == 0
    assert "usage: codefab" in result.stdout
    assert "codefab>" not in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("argument", ["start", "ui", "--unknown"])
def test_installed_codefab_refuses_shell_arguments(installed_codefab, tmp_path, argument):
    result = subprocess.run([str(installed_codefab), argument], input="", capture_output=True,
                            text=True, cwd=tmp_path, timeout=15)
    assert result.returncode == 2
    assert result.stdout == ""
    assert "usage: codefab" in result.stderr


def test_installed_codefab_exits_on_end_of_input(installed_codefab, tmp_path):
    console_session(installed_codefab, tmp_path, (b"\x04",))


def test_installed_codefab_cancels_input_and_keeps_console_open(installed_codefab, tmp_path):
    output = console_session(installed_codefab, tmp_path, (b"unfinished\x03", b"/quit\r"))
    assert output.count("codefab>") >= 2


def test_installed_codefab_keeps_prompt_after_an_empty_line(installed_codefab, tmp_path):
    console_session(installed_codefab, tmp_path, (b"\r", b"/quit\r"))


def test_installed_codefab_prints_help_when_output_is_redirected(installed_codefab, tmp_path):
    master, slave = pty.openpty()
    try:
        result = subprocess.run([str(installed_codefab)], stdin=slave, capture_output=True,
                                text=True, cwd=tmp_path, timeout=15)
    finally:
        os.close(master)
        os.close(slave)
    assert result.returncode == 0
    assert "usage: codefab" in result.stdout
    assert result.stderr == ""


def test_codefab_help_does_not_wait_for_terminal_input(monkeypatch, capsys):
    from orchestrator.__main__ import codefab_main

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert codefab_main(["--help"]) == 0
    output = capsys.readouterr()
    assert "usage: codefab" in output.out
    assert output.err == ""
