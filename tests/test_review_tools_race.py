"""A path component swapped between the check and the open cannot redirect a read (EC-10).

The seam is `infrastructure.llm.review_tools.dispatch`. A one-shot hook on `os.open` swaps the
component on disk just before the tool opens it (or, in one case, after its directory fd is held).
Each test asserts the hook fired exactly once, so the race window cannot vanish silently.
"""
import json
import os
import signal

import pytest

ENVELOPE_KEYS = {"ok", "data", "error", "truncated"}


def dispatch(name, arguments, root, allowlist):
    from infrastructure.llm.review_tools import dispatch as seam

    return seam(name, arguments, root=root, allowlist=allowlist)


def wire(result):
    return json.dumps(result, ensure_ascii=False).encode("utf-8")


def code(result):
    assert set(result) == ENVELOPE_KEYS
    assert result["ok"] is False
    assert result["data"] is None
    return result["error"]["code"]


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "root"
    (base / "src").mkdir(parents=True)
    (base / "src/a.txt").write_text("original-content")
    (base / "src/b.txt").write_text("allowed-content")
    (tmp_path / "outside.txt").write_text("outside-secret")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside/a.txt").write_text("outside-secret")
    return base


@pytest.fixture
def swap(monkeypatch):
    """arm(name, directory, action) runs `action` once, right before os.open(name, dir_fd=...)
    whose O_DIRECTORY presence equals `directory`; `fired` lists the names that triggered."""
    fired = []

    def arm(name, directory, action):
        previous = os.open

        def hooked(path, flags, *rest, dir_fd=None, **kwargs):
            if (not fired and path == name and dir_fd is not None
                    and bool(flags & os.O_DIRECTORY) == directory):
                fired.append(name)
                action()
            return previous(path, flags, *rest, dir_fd=dir_fd, **kwargs)

        monkeypatch.setattr(os, "open", hooked)

    return arm, fired


def read(root):
    return dispatch("read_project_file", {"path": "src/a.txt", "offset": 0, "length": 64}, root,
                    ["src/a.txt", "src/b.txt"])


def file_to_symlink(path, target):
    def action():
        os.unlink(path)
        os.symlink(target, path)
    return action


def dir_to_symlink(path, target):
    def action():
        os.rename(path, f"{path}_old")
        os.symlink(target, path)
    return action


class Blocked(Exception):
    pass


@pytest.mark.parametrize("target", ["outside", "inside"])
def test_file_swapped_for_a_symlink_before_the_final_open_is_forbidden(root, tmp_path, swap,
                                                                       target):
    arm, fired = swap
    destination = tmp_path / "outside.txt" if target == "outside" else root / "src/b.txt"
    arm("a.txt", False, file_to_symlink(root / "src/a.txt", destination))
    result = read(root)
    assert fired == ["a.txt"]
    assert code(result) == "forbidden_path"
    assert b"outside-secret" not in wire(result)
    assert b"allowed-content" not in wire(result)


def test_directory_swapped_for_a_symlink_before_it_is_opened_is_forbidden(root, tmp_path, swap):
    arm, fired = swap
    arm("src", True, dir_to_symlink(root / "src", tmp_path / "outside"))
    result = read(root)
    assert fired == ["src"]
    assert code(result) == "forbidden_path"
    assert b"outside-secret" not in wire(result)


def test_directory_swapped_after_its_fd_is_held_still_reads_the_original(root, tmp_path, swap):
    arm, fired = swap
    arm("a.txt", False, dir_to_symlink(root / "src", tmp_path / "outside"))
    result = read(root)
    assert fired == ["a.txt"]
    assert result["ok"] is True
    assert result["data"]["text"] == "original-content"
    assert b"outside-secret" not in wire(result)


def test_file_swapped_for_a_fifo_before_the_final_open_is_forbidden_without_blocking(root, swap):
    arm, fired = swap

    def action():
        os.unlink(root / "src/a.txt")
        os.mkfifo(root / "src/a.txt")

    arm("a.txt", False, action)

    def stuck(*_):
        raise Blocked  # not an OSError, so the tool cannot turn it into forbidden_path

    previous = signal.signal(signal.SIGALRM, stuck)
    signal.alarm(2)
    try:
        result = read(root)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    assert fired == ["a.txt"]
    assert code(result) == "forbidden_path"


def test_listing_prefix_swapped_for_a_symlink_before_it_is_opened_is_forbidden(root, tmp_path,
                                                                               swap):
    arm, fired = swap
    arm("src", True, dir_to_symlink(root / "src", tmp_path / "outside"))
    result = dispatch("list_project_files", {"prefix": "src", "offset": 0, "limit": 10}, root,
                      ["src/a.txt"])
    assert fired == ["src"]
    assert code(result) == "forbidden_path"
