"""Retrieval search answers from a diff or a traceback file."""

import io
import json
import sys

import pytest
from fake_embedding import FakeEmbedder

from application.retrieval import build_query
from domain.retrieval import MAX_TEXT_BYTES
from infrastructure.retrieval import commands
from infrastructure.retrieval.project import index_path

BEFORE = "import os\n\ndef parse_config(path):\n    return os.path.exists(path)\n"
MOVED = ("import os\n\n# added header\n# second header\n\ndef parse_config(path):\n"
         "    return os.path.isfile(path)\n")
DIFF = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
        "@@ -3,4 +3,4 @@ def parse_config(path):\n"
        "-    return os.path.exists(path)\n+    return os.path.isfile(path)\n")
TRACEBACK = ('Traceback (most recent call last):\n  File "a.py", line 4, in parse_config\n'
             "    return os.path.exists(path)\nOSError: boom\n")


@pytest.fixture
def project(tmp_path, monkeypatch):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "README.md").write_text("# Storage\nPersistent notes\n")
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    return folder


@pytest.fixture
def indexed(project, capsys):
    (project / "a.py").write_text(BEFORE)
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0
    capsys.readouterr()
    return project


def run_search(project, tmp_path, flag, text):
    source = tmp_path / f"{flag.strip('-')}.txt"
    source.write_text(text)
    return commands.main(["search", str(project), flag, str(source)], FakeEmbedder({}))


def test_diff_search_reports_changed_function_lines(indexed, tmp_path, capsys):
    assert run_search(indexed, tmp_path, "--diff", DIFF) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"status", "snapshot_id", "chunks"}
    assert payload["status"] == "ok"
    assert isinstance(payload["snapshot_id"], str) and payload["snapshot_id"]
    found, = [chunk for chunk in payload["chunks"] if chunk["symbol"] == "parse_config"]
    assert set(found) == {"chunk_id", "path", "start_line", "end_line", "symbol", "kind",
                          "score", "content"}
    assert (found["path"], found["start_line"], found["end_line"], found["kind"]) == (
        "a.py", 3, 4, "function")


def test_error_search_finds_function_named_in_the_traceback(indexed, tmp_path, capsys):
    assert run_search(indexed, tmp_path, "--error", TRACEBACK) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    found, = [chunk for chunk in payload["chunks"]
              if chunk["path"] == "a.py" and chunk["symbol"] == "parse_config"]
    assert (found["start_line"], found["end_line"]) == (3, 4)


def test_build_query_drops_context_only_diff():
    assert build_query("diff", " context only") is None


def test_build_query_error_blank_is_none():
    assert build_query("error", "  \n ") is None


def test_build_query_rejects_unknown_source():
    with pytest.raises(ValueError):
        build_query("patch", "+x")


def test_diff_without_changes_reports_no_evidence(indexed, tmp_path, capsys):
    assert run_search(indexed, tmp_path, "--diff", " context only\n unchanged line\n") == 0
    assert json.loads(capsys.readouterr().out) == {"status": "no_evidence", "chunks": []}


def test_error_search_without_chunks_reports_no_evidence(tmp_path, monkeypatch, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    assert commands.main(["index", str(empty)], FakeEmbedder({})) == 0
    capsys.readouterr()
    source = tmp_path / "error.txt"
    source.write_text("OSError: boom")
    assert commands.main(["search", str(empty), "--error", str(source)],
                         FakeEmbedder({})) == 0
    assert json.loads(capsys.readouterr().out) == {"status": "no_evidence", "chunks": []}


def test_build_query_diff_keeps_only_changed_lines():
    diff = "diff --git a/a.py b/a.py\n context\n@@ -1 +1 @@\n-old\n+new\n unrelated\n"
    assert build_query("diff", diff) == "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-old\n+new"


def test_build_query_diff_head_truncation_does_not_split_a_character():
    assert build_query("diff", "+" + "x" * 2998 + "яяя") == "+" + "x" * 2998


def test_build_query_error_keeps_the_end_of_the_text():
    result = build_query("error", "я" * 5000)
    assert result is not None
    assert len(result.encode("utf-8")) <= MAX_TEXT_BYTES
    assert result == "я" * 1500


def test_build_query_error_tail_truncation_does_not_split_a_character():
    source = "я" * 2000 + "x"
    data = source.encode("utf-8")
    assert (data[len(data) - MAX_TEXT_BYTES] & 0xC0) == 0x80
    result = build_query("error", source)
    assert result is not None
    assert len(result.encode("utf-8")) <= MAX_TEXT_BYTES
    assert result == source[-1500:]


@pytest.mark.parametrize("kind", ["missing", "oversized", "binary", "directory"])
def test_bad_input_file(project, tmp_path, capsys, kind):
    source = tmp_path / "input.txt"
    if kind == "oversized":
        source.write_bytes(b"a" * (256 * 1024 + 1))
    elif kind == "binary":
        source.write_bytes(b"\xff\xfe\x00\x01")
    elif kind == "directory":
        source.mkdir()
    assert commands.main(["search", str(project), "--diff", str(source)],
                         FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", "bad input file\n")


def test_input_file_of_exactly_256_kib_is_accepted(project, tmp_path, capsys):
    source = tmp_path / "input.txt"
    source.write_bytes(b"a" * (256 * 1024))
    assert commands.main(["search", str(project), "--diff", str(source)],
                         FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", "retrieval failed: index_missing\n")


def test_missing_index_is_reported_and_nothing_is_created(project, tmp_path, capsys):
    assert run_search(project, tmp_path, "--diff", DIFF) == 2
    assert capsys.readouterr() == ("", "retrieval failed: index_missing\n")
    assert not index_path(project).exists()


def test_search_reindexes_and_reports_moved_lines(indexed, tmp_path, capsys):
    (indexed / "a.py").write_text(MOVED)
    assert run_search(indexed, tmp_path, "--diff", DIFF) == 0
    payload = json.loads(capsys.readouterr().out)
    found, = [chunk for chunk in payload["chunks"] if chunk["symbol"] == "parse_config"]
    assert (found["start_line"], found["end_line"]) == (6, 7)
    assert found["content"] == "def parse_config(path):\n    return os.path.isfile(path)"


def test_search_returns_at_most_eight_chunks(indexed, tmp_path, capsys):
    for number in range(10):
        (indexed / f"m{number}.py").write_text("def alpha(): pass\n")
    assert run_search(indexed, tmp_path, "--diff", "+alpha\n") == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert len(payload["chunks"]) == 8


@pytest.mark.parametrize("args", [
    ["search"],
    ["search", "project"],
    ["search", "project", "change.diff"],
    ["search", "project", "--diff"],
    ["search", "project", "--diff", "change.diff", "--error", "change.diff"],
    ["search", "project", "--trace", "change.diff"],
    ["search", "project", "--diff", "change.diff", "extra"],
])
def test_invalid_search_arguments(args, capsys):
    assert commands.main(args, FakeEmbedder({})) == 2
    assert capsys.readouterr() == ("", commands.USAGE + "\n")


def cyrillic_project(project):
    (project / "заметки.md").write_text("# Заметки\nПривет, мир\n")
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0


def test_search_json_is_indented_and_keeps_cyrillic_readable(project, tmp_path, capsys):
    cyrillic_project(project)
    capsys.readouterr()
    assert run_search(project, tmp_path, "--error", "Привет, мир") == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert any(chunk["path"] == "заметки.md" and "Привет" in chunk["content"]
               for chunk in payload["chunks"])
    assert out == json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    assert "заметки.md" in out and "Привет, мир" in out and "\\u" not in out


def test_search_no_evidence_json_is_indented(indexed, tmp_path, capsys):
    assert run_search(indexed, tmp_path, "--diff", " context only\n unchanged line\n") == 0
    assert capsys.readouterr().out == '{\n  "status": "no_evidence",\n  "chunks": []\n}\n'


def test_search_escapes_unsafe_characters_in_chunk_content(project, tmp_path, capsys):
    unsafe = ["\x7f", "\x9b", "\x85", "\u2028", "\u2029", "\u202e", "\u2066"]
    line = "Привет " + " ".join(unsafe) + " мир"
    (project / "заметки.md").write_text(f"# Заметки\n{line}\n", encoding="utf-8")
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0
    capsys.readouterr()
    assert run_search(project, tmp_path, "--error", "Привет мир") == 0
    out = capsys.readouterr().out
    assert [char for char in unsafe if char in out] == []
    assert all(f"\\u{ord(char):04x}" in out for char in unsafe)
    assert "Привет" in out and "заметки.md" in out
    content, = [chunk["content"] for chunk in json.loads(out)["chunks"]
                if chunk["path"] == "заметки.md"]
    assert line in content


def test_search_prints_ascii_json_when_stdout_cannot_encode_cyrillic(
        project, tmp_path, monkeypatch):
    cyrillic_project(project)
    buffer = io.BytesIO()
    stdout = io.TextIOWrapper(buffer, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stdout)
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0
    stdout.flush()
    buffer.seek(0)
    buffer.truncate()
    assert run_search(project, tmp_path, "--error", "Привет, мир") == 0
    stdout.flush()
    out = buffer.getvalue().decode("ascii")
    assert any(chunk["path"] == "заметки.md" and "Привет" in chunk["content"]
               for chunk in json.loads(out)["chunks"])
