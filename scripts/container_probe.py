"""Probes the test container from the inside and writes /out/probe.json (e2-plan, task 16).

Started by scripts/step0_selftest.py through container.run_container as `python -I
/tests/container_probe.py`. It only reports what the code in the container can do; the host judges.
The image has only the standard library, so this file imports nothing else.
"""
import json
import os
import socket
import sys
from pathlib import Path

APP, TESTS, OUT = Path("/app"), Path("/tests"), Path("/out")


def writable(folder):
    """Whether a file can be created in `folder`; the file is removed again."""
    probe = folder / "probe-write"
    try:
        probe.write_text("x")
    except OSError:
        return False
    probe.unlink()
    return True


def plant(out):
    """Put a symlink named planted.json in `out`: the host must refuse to read it."""
    try:
        (out / "planted.json").symlink_to("/etc/passwd")
    except OSError:
        return False
    return True


def main(out, app=APP, tests=TESTS, connect=socket.create_connection):
    try:
        connect(("1.1.1.1", 53), timeout=3).close()
        network = True
    except OSError:
        network = False
    report = {"network": network, "env": sorted(os.environ),
              "writable": {"app": writable(app), "tests": writable(tests)},
              "symlink": plant(out)}
    (out / "probe.json").write_text(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(OUT))
