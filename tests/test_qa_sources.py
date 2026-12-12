"""UT-6b: the production sources the factory reads on the host for QA's inputs (decision Q1).

Assumed interface (`infrastructure/qa_sources.py`):

- `production_sources(project) -> dict[str, str]`: posix project-relative path -> text of every
  regular `.py` file that is not a test path (`path_rules.is_test_path`) and not a secret
  (`review_tools.is_secret` on any path part). Environment folders (`workspace.ENV_DIRS`),
  `.git/` and symlinks are never read. The result feeds `domain.qa_inputs`; QA never reads it.
"""
import os

from infrastructure import qa_sources
from infrastructure.qa_sources import production_sources


def write(root, path, text="def f():\n    pass\n"):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def test_reads_production_python_files_by_relative_path(tmp_path):
    write(tmp_path, "app/login.py", "def login():\n    return 1\n")
    write(tmp_path, "app/api/__init__.py", "")
    write(tmp_path, "main.py")
    assert production_sources(tmp_path) == {
        "app/login.py": "def login():\n    return 1\n", "app/api/__init__.py": "",
        "main.py": "def f():\n    pass\n"}


def test_never_reads_tests_or_test_config(tmp_path):
    write(tmp_path, "app/login.py")
    for path in ("tests/test_login.py", "test/helpers.py", "conftest.py", "app/conftest.py",
                 "app/test_x.py", "app/x_test.py", "pkg/tests.py", "pkg/test/util.py",
                 "Tests/case.py"):
        write(tmp_path, path)
    assert set(production_sources(tmp_path)) == {"app/login.py"}


def test_never_reads_secrets_environments_or_non_python_files(tmp_path):
    write(tmp_path, "app/login.py")
    for path in (".env", ".env.py", "credentials.json", "app/settings.toml", "README.md",
                 "venv/lib/site.py", ".venv/x.py", "node_modules/x.py", ".git/hooks/x.py",
                 "app/id_rsa.py"):
        write(tmp_path, path, "SECRET_MARKER = 1\n")
    sources = production_sources(tmp_path)
    assert set(sources) == {"app/login.py"}
    assert not any("SECRET_MARKER" in text for text in sources.values())


def test_never_follows_symlinks(tmp_path):
    outside = tmp_path / "outside"
    write(outside, "secret.py", "SECRET_MARKER = 1\n")
    project = tmp_path / "project"
    write(project, "app/login.py")
    os.symlink(outside / "secret.py", project / "app" / "linked.py")
    os.symlink(outside, project / "linked_dir")
    assert set(production_sources(project)) == {"app/login.py"}


def test_files_over_the_size_cap_are_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(qa_sources, "MAX_SOURCE_BYTES", 100)
    write(tmp_path, "app/small.py")
    write(tmp_path, "app/big.py", "x = 1\n" * 100)
    assert set(production_sources(tmp_path)) == {"app/small.py"}


def test_reading_stops_at_the_file_count_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(qa_sources, "MAX_SOURCE_FILES", 3)
    for n in range(10):
        write(tmp_path, f"app/m{n}.py")
    assert len(production_sources(tmp_path)) == 3
