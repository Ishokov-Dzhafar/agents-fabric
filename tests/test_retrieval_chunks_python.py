"""Structural Python chunks and shared UTF-8 splitting."""

import pytest

from domain.retrieval import MAX_TEXT_BYTES, SourceFile
from infrastructure.retrieval.chunks_python import python_chunks
from infrastructure.retrieval.split import make_chunks


def source(text):
    return SourceFile("src/example.py", text, "original-sha")


def ranges(chunks):
    return [(c.start_line, c.end_line, c.symbol, c.kind) for c in chunks]


def test_module_decorators_and_async():
    chunks = python_chunks(source(
        "import os\n\n@dec\ndef f():\n    return 1\n\nasync def g():\n    pass"))
    assert ranges(chunks) == [(1, 2, "", "module"), (3, 5, "f", "function"),
                              (7, 8, "g", "function")]


def test_class_gaps_and_function_local_definition():
    chunks = python_chunks(source(
        "class A:\n    x = 1\n    def m(self):\n        def inner(): pass\n"
        "        return inner\n    y = 2"))
    assert ranges(chunks) == [(1, 2, "A", "class"), (3, 5, "A.m", "function"),
                              (6, 6, "A", "class")]


def test_nested_classes_and_decorators():
    chunks = python_chunks(source(
        "@deco\nclass A:\n    @deco\n    class B:\n        async def m(self):\n"
        "            pass\nx = 1"))
    assert ranges(chunks) == [(1, 2, "A", "class"), (3, 4, "A.B", "class"),
                              (5, 6, "A.B.m", "function"), (7, 7, "", "module")]


def test_trailing_module_chunk_ends_at_the_fourth_line():
    # Four real lines, the last chunk is module-level code after the function.
    text = "def f():\n    return 1\n\ny = 2\n"
    chunks = python_chunks(source(text))
    assert ranges(chunks) == [(1, 2, "f", "function"), (3, 4, "", "module")]
    assert len(text.rstrip("\n").split("\n")) == 4
    assert all(chunk.end_line <= 4 for chunk in chunks)


def test_large_function_splits_whole_lines():
    text = "def f():\n" + "\n".join('    x = "' + "a" * 30 + '"' for _ in range(300))
    chunks = python_chunks(source(text))
    assert len(chunks) > 1
    assert all(len(c.content.encode()) <= MAX_TEXT_BYTES for c in chunks)
    assert [c.part for c in chunks] == list(range(len(chunks)))
    assert chunks[0].start_line == 1
    assert chunks[-1].end_line == 301
    assert all(a.end_line + 1 == b.start_line for a, b in zip(chunks, chunks[1:]))
    assert "\n".join(c.content for c in chunks) == text
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_oversized_utf8_line():
    text = "я" * 5000
    chunks = make_chunks(source(text), 1, 1, "", "module")
    assert "".join(c.content for c in chunks) == text
    assert all(len(c.content.encode()) <= MAX_TEXT_BYTES for c in chunks)
    assert all((c.start_line, c.end_line) == (1, 1) for c in chunks)
    assert [c.part for c in chunks] == list(range(len(chunks)))


@pytest.mark.parametrize("text", ["def broken(:", "a\x00b"])
def test_parse_failure_falls_back(text):
    assert ranges(python_chunks(source(text))) == [(1, 1, "", "module")]


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_empty_source(text):
    assert python_chunks(source(text)) == []


def test_parse_does_not_execute_and_is_deterministic():
    file = source("raise SystemExit\ndef f(): pass")
    assert python_chunks(file) == python_chunks(file)
    assert all(c.file_sha == file.file_sha for c in python_chunks(file))


def test_mixed_newlines():
    chunks = python_chunks(source("x = 1\rdef f():\r\n    pass\n"))
    assert ranges(chunks) == [(1, 1, "", "module"), (2, 3, "f", "function")]
    assert chunks[1].content == "def f():\n    pass"


def test_split_selects_lines_and_exact_byte_boundary():
    text = "ignored\r" + "я" * 1500 + "\r\nlast"
    chunks = make_chunks(source(text), 2, 2, "f", "function")
    assert len(chunks) == 1
    assert chunks[0].content == "я" * 1500
    assert chunks[0].start_line == chunks[0].end_line == 2
    assert chunks[0].part == 0


def test_oversized_line_between_whole_lines():
    chunks = make_chunks(source("before\n" + "я" * 2000 + "\nafter"),
                         1, 3, "", "module")
    assert [c.start_line for c in chunks] == [1, 2, 2, 3]
    assert [c.end_line for c in chunks] == [1, 2, 2, 3]
    assert chunks[0].content == "before"
    assert chunks[-1].content == "after"
    assert "".join(c.content for c in chunks[1:3]) == "я" * 2000


def test_exact_limit_with_trailing_newline_has_no_empty_chunk():
    chunks = make_chunks(source("a" * MAX_TEXT_BYTES + "\n"), 1, 2, "", "module")
    assert len(chunks) == 1
    assert chunks[0].content == "a" * MAX_TEXT_BYTES
    assert chunks[0].part == 0


@pytest.mark.parametrize("blank_line", [" \t", " " * (MAX_TEXT_BYTES + 1)])
def test_whitespace_only_whole_line_ranges_are_skipped(blank_line):
    text = "a" * MAX_TEXT_BYTES + "\n" + blank_line + "\n" + "b" * MAX_TEXT_BYTES
    chunks = make_chunks(source(text), 1, len(text.split("\n")), "", "module")
    assert [chunk.content for chunk in chunks] == ["a" * MAX_TEXT_BYTES, "b" * MAX_TEXT_BYTES]
    assert [chunk.part for chunk in chunks] == list(range(len(chunks)))


@pytest.mark.parametrize("text", [
    " " * MAX_TEXT_BYTES + "a",
    "a" * MAX_TEXT_BYTES + " " * MAX_TEXT_BYTES + "b",
    'x = "' + " " * 9000 + '"',
])
def test_whitespace_fragments_inside_nonblank_oversized_line_are_preserved(text):
    chunks = make_chunks(source(text), 1, 1, "", "module")
    assert "".join(chunk.content for chunk in chunks) == text
    assert all(len(chunk.content.encode("utf-8")) <= MAX_TEXT_BYTES for chunk in chunks)
    assert [chunk.part for chunk in chunks] == list(range(len(chunks)))
