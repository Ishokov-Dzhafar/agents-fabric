"""Markdown sections, heading ancestry and shared byte-limited chunks."""

import pytest

from domain.retrieval import MAX_TEXT_BYTES, SourceFile
from infrastructure.retrieval.chunks_markdown import markdown_chunks


def source(text):
    return SourceFile("docs/example.md", text, "original-sha")


def ranges(chunks):
    return [(c.start_line, c.end_line, c.symbol, c.kind) for c in chunks]


def test_intro_and_heading_sections():
    file = source("intro\n# A\nt\n## B\nu\n# C")
    chunks = markdown_chunks(file)
    assert ranges(chunks) == [(1, 1, "", "section"), (2, 3, "A", "section"),
                              (4, 5, "A > B", "section"), (6, 6, "C", "section")]
    assert [c.content for c in chunks] == ["intro", "# A\nt", "## B\nu", "# C"]
    assert all(c.path == file.path and c.file_sha == file.file_sha for c in chunks)
    assert chunks == markdown_chunks(file)


@pytest.mark.parametrize("opening,closing", [
    ("```python", "```"), ("~~~", "~~~"), ("  ```", "   ``` trailing"),
    ("   ~~~~info", "  ~~~"), ("```", "~~~"),
])
def test_fenced_headings_are_content(opening, closing):
    text = f"# A\n{opening}\n# x\n{closing}\n## B\nt"
    chunks = markdown_chunks(source(text))
    assert ranges(chunks) == [(1, 4, "A", "section"), (5, 6, "A > B", "section")]
    assert chunks[0].content == text.split("\n## B")[0]


def test_unclosed_fence_hides_remaining_headings():
    text = "intro\n```\n# A\n## B"
    chunks = markdown_chunks(source(text))
    assert ranges(chunks) == [(1, 4, "", "section")]
    assert chunks[0].content == text


def test_document_without_headings():
    text = "plain text\nsecond line"
    chunks = markdown_chunks(source(text))
    assert ranges(chunks) == [(1, 2, "", "section")]
    assert chunks[0].content == text


def test_single_line_document_ends_at_its_last_real_line():
    chunks = markdown_chunks(source("# A\n"))
    assert ranges(chunks) == [(1, 1, "A", "section")]
    assert chunks[0].end_line <= len("# A\n".rstrip("\n").split("\n"))


def test_repeated_heading_has_distinct_identity():
    chunks = markdown_chunks(source("## Notes\n## Notes"))
    assert ranges(chunks) == [(1, 1, "Notes", "section"), (2, 2, "Notes", "section")]
    assert chunks[0].content == chunks[1].content
    assert chunks[0].chunk_id != chunks[1].chunk_id


def test_large_utf8_section_splits_into_parts():
    text = "# A\n" + "я" * 4998
    assert len(text.encode("utf-8")) == 10000
    chunks = markdown_chunks(source(text))
    assert len(chunks) > 1
    assert all(len(c.content.encode("utf-8")) <= MAX_TEXT_BYTES for c in chunks)
    assert [c.part for c in chunks] == list(range(len(chunks)))
    assert all(c.symbol == "A" and c.kind == "section" for c in chunks)
    assert chunks[0].content == "# A"
    assert "".join(c.content for c in chunks[1:]) == "я" * 4998
    assert len({c.chunk_id for c in chunks}) == len(chunks)


@pytest.mark.parametrize("newline", ["\r\n", "\r", "\n"])
def test_normalized_newlines_keep_line_ranges(newline):
    chunks = markdown_chunks(source(newline.join(["intro", "# A", "text", "## B"])))
    assert ranges(chunks) == [(1, 1, "", "section"), (2, 3, "A", "section"),
                              (4, 4, "A > B", "section")]
    assert chunks[1].content == "# A\ntext"


def test_skipped_heading_levels_and_siblings():
    chunks = markdown_chunks(source("## A\n###### B\n### C\n## D\n# E"))
    assert [c.symbol for c in chunks] == ["A", "A > B", "A > C", "D", "E"]


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_empty_source(text):
    assert markdown_chunks(source(text)) == []


def test_only_contract_headings_start_sections():
    text = "#missing space\n####### Seven\n # Indented\n#\n##\tValid"
    chunks = markdown_chunks(source(text))
    assert ranges(chunks) == [(1, 4, "", "section"), (5, 5, "Valid", "section")]


def test_blank_intro_is_skipped_and_heading_text_is_literal():
    chunks = markdown_chunks(source(" \n\n# A ###\n## B  "))
    assert ranges(chunks) == [(3, 3, "A ###", "section"),
                              (4, 4, "A ### > B  ", "section")]
