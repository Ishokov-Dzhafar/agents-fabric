"""infrastructure.retrieval.files.project_files: the only way into the index."""
import hashlib
import os

import pytest

from infrastructure.retrieval.files import MAX_FILE_BYTES, SUFFIXES, project_files

ALLOWED = ["AGENTS.md", "App.kt", "README.md", "app/a.py", "b.kts", "docs/adr/1.md"]


def write(root, path, data=b"x = 1\n"):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    return root


def paths(root):
    return [source.path for source in project_files(root)]


def test_limits():
    assert SUFFIXES == (".py", ".kt", ".kts", ".md")
    assert MAX_FILE_BYTES == 256 * 1024


def test_returns_allowed_files_sorted_by_path(project):
    for path in reversed(ALLOWED):
        write(project, path)
    assert paths(project) == ALLOWED


def test_source_file_carries_text_and_sha_of_raw_bytes(project):
    data = "# тест\r\n".encode()
    write(project, "app/a.py", data)
    [source] = project_files(project)
    assert source.path == "app/a.py"
    assert source.text == "# тест\r\n"
    assert source.file_sha == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("path", [
    "tests/test_a.py", "app/conftest.py", "x_test.py", ".env", ".env.md", "key.pem",
    "node_modules/x.py", ".claude/x.md", ".github/x.md", ".ruff_cache/x.py",
    "logs/x.md", ".runs/x.md", "tasks/001-a.md", "docs/factory/f/spec.md", "data.json",
    "LOGS/x.md", ".GitHub/x.md", "Tasks/a.md", "Docs/Factory/s.md", "venv/x.py",
    ".venv/x.py", ".tox/x.py", ".mypy_cache/x.py", "__pycache__/x.py",
])
def test_excluded_file_is_not_returned(project, path):
    write(project, path)
    write(project, "keep.py")
    assert paths(project) == ["keep.py"]


def test_logs_is_skipped_only_at_the_root_and_gitignore_is_ignored(project):
    write(project, "app/logs/x.md")
    write(project, ".gitignore", b"ignored.py\n")
    write(project, "ignored.py")
    assert paths(project) == ["app/logs/x.md", "ignored.py"]


def test_links_yield_no_files(tmp_path, project):
    outside = write(tmp_path, "outside/secret.py")
    (project / "link.py").symlink_to(outside)
    (project / "linked_dir").symlink_to(outside.parent, target_is_directory=True)
    os.link(write(project, ".env", b"FAKE=1\n"), project / "h.py")
    assert paths(project) == []


def test_file_at_the_size_limit_is_returned(project):
    write(project, "big.py", b"a" * MAX_FILE_BYTES)
    assert paths(project) == ["big.py"]


@pytest.mark.parametrize("data", [
    b"a" * (MAX_FILE_BYTES + 1), b"a\0b", b"\xff",
], ids=["too_big", "nul", "not_utf8"])
def test_oversized_or_binary_file_is_not_returned(project, data):
    write(project, "bad.py", data)
    assert paths(project) == []


@pytest.fixture
def lock():
    """chmod for the test, restored afterwards so tmp_path can be removed."""
    if os.geteuid() == 0:
        pytest.skip("root reads everything")
    locked = []

    def apply(directory, mode=0):
        locked.append(directory)
        directory.chmod(mode)

    yield apply
    for directory in locked:
        directory.chmod(0o755)


def test_missing_root_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        project_files(tmp_path / "missing")


def test_root_that_is_a_file_is_an_error(tmp_path):
    with pytest.raises(NotADirectoryError):
        project_files(write(tmp_path, "a.py"))


def test_unreadable_root_is_an_error(project, lock):
    lock(project)
    with pytest.raises(PermissionError):
        project_files(project)


def test_root_that_cannot_be_entered_is_an_error(project, lock):
    write(project, "a.py")
    lock(project, 0o400)
    with pytest.raises(PermissionError):
        project_files(project)


def test_unreadable_subdirectory_is_skipped(project, lock):
    write(project, "keep.py")
    lock(write(project, "closed/a.py").parent)
    assert paths(project) == ["keep.py"]
