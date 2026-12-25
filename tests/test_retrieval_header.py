"""Contextual chunk headers and path classification."""

import hashlib

from domain.retrieval import Chunk, component, doc_type


def make(path, symbol="", kind="function"):
    return Chunk(path, 1, 1, symbol, kind, "x", "s")


def test_header_of_root_file_with_symbol():
    assert make("a.py", "parse_config").header == "[Doc: a.py | Section: parse_config]"


def test_header_of_nested_file_has_component():
    assert make("src/pkg/m.py", "C.run").header == (
        "[Doc: src/pkg/m.py | Section: C.run | Component: src]")


def test_header_without_symbol_has_no_section():
    assert make("docs/adr/0001.md", kind="section").header == (
        "[Doc: docs/adr/0001.md | Component: docs]")


def test_header_of_root_file_without_symbol():
    assert make("README.md", kind="section").header == "[Doc: README.md]"


def test_long_header_does_not_split_a_character():
    header = make("d/" + "я" * 200).header
    assert header == "[Doc: d/" + "я" * 123 + "]"
    assert len(header.encode("utf-8")) == 255


def test_long_header_is_capped_and_closed():
    header = make("a" * 400).header
    assert len(header.encode("utf-8")) == 256
    assert header.startswith("[Doc: ")
    assert header.endswith("]")


def test_embed_text_prefixes_the_header():
    chunk = make("a.py", "parse_config")
    assert chunk.embed_text == "[Doc: a.py | Section: parse_config]\nx"
    assert chunk.embed_sha == hashlib.sha256(chunk.embed_text.encode()).hexdigest()


def test_header_does_not_change_content_identity():
    chunk = make("a.py", "parse_config")
    assert chunk.content_sha == hashlib.sha256(b"x").hexdigest()
    assert make("a.py", "other").chunk_id == chunk.chunk_id


def test_component_is_the_first_folder():
    assert component("a.py") == ""
    assert component("README.md") == ""
    assert component("src/pkg/m.py") == "src"


def test_doc_type_of_code():
    for path in ("a.py", "b/c.kt", "x.kts"):
        assert doc_type(path) == "code", path


def test_doc_type_of_document():
    for path in ("README.md", "docs/guide.md", "docs/adr.md"):
        assert doc_type(path) == "doc", path


def test_doc_type_of_adr():
    for path in ("docs/adr/0001-x.md", "adr/0002.md", "svc/api/adr/3.md", "docs/ADR/x.md"):
        assert doc_type(path) == "adr", path
