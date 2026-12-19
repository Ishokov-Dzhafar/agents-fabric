"""Structural Kotlin chunking through the qualified tree-sitter grammar."""

import pytest

from domain.retrieval import MAX_TEXT_BYTES, SourceFile
from infrastructure.retrieval.chunks_kotlin import kotlin_chunks


def source(text):
    return SourceFile("src/example.kt", text, "original-sha")


def ranges(chunks):
    return [(c.start_line, c.end_line, c.symbol, c.kind) for c in chunks]


def test_qualified_fixture_definitions():
    chunks = kotlin_chunks(source('''@A
class C(val x: Int) {
  constructor() : this(0)
  companion object {
    fun make() = C()
  }
}
object O
fun String.ext(): Int {
  val s = "}"
  return 0
}
'''))
    assert ranges(chunks) == [
        (1, 2, "C", "class"), (3, 3, "C.constructor", "function"),
        (4, 4, "C.Companion", "class"), (5, 5, "C.Companion.make", "function"),
        (6, 6, "C.Companion", "class"), (7, 7, "C", "class"),
        (8, 8, "O", "class"), (9, 12, "String.ext", "function"),
    ]


def test_function_body_is_not_recursed_and_braces_are_text():
    text = 'fun outer() {\n  // }\n  val s = "}"\n  fun inner() = 1\n}\n'
    chunks = kotlin_chunks(source(text))
    assert ranges(chunks) == [(1, 5, "outer", "function")]
    assert chunks[0].content == text.rstrip("\n")


def test_multiline_declaration_annotations_and_class_gaps():
    text = ('@A\nclass C {\n  val value = 1\n  @B\n  fun f(\n'
            '    a: Int,\n    b: Int\n  ) = a + b\n}\n')
    assert ranges(kotlin_chunks(source(text))) == [
        (1, 3, "C", "class"), (4, 8, "C.f", "function"), (9, 9, "C", "class")]


@pytest.mark.parametrize("text", ["fun broken( {"])
def test_parse_error_module_fallback(text):
    chunks = kotlin_chunks(source(text))
    assert ranges(chunks) == [(1, len(text.split("\n")), "", "module")]
    assert chunks[0].content == text


@pytest.mark.parametrize("text", ["", " \n\t\n"])
def test_empty_source(text):
    assert kotlin_chunks(source(text)) == []


def test_script_top_level_and_mixed_newlines():
    text = 'println(1)\rfun f() {\r\n  println(2)\n}\n'
    assert ranges(kotlin_chunks(source(text))) == [
        (1, 1, "", "module"), (2, 4, "f", "function")]


def test_trailing_module_chunk_ends_at_the_fourth_line():
    # Four real lines, the last chunk is module-level code after the function.
    text = 'val a = 1\n\nfun f(): Int = a\nval tail = 2\n'
    chunks = kotlin_chunks(source(text))
    assert ranges(chunks) == [(1, 2, "", "module"), (3, 3, "f", "function"),
                              (4, 4, "", "module")]
    assert len(text.rstrip("\n").split("\n")) == 4
    assert all(chunk.end_line <= 4 for chunk in chunks)


def test_oversized_function_uses_shared_utf8_split():
    text = 'fun f() {\n  val s = "' + 'я' * 5000 + '"\n}'
    file = source(text)
    chunks = kotlin_chunks(file)
    assert len(chunks) > 1
    assert all(c.symbol == "f" and c.kind == "function" for c in chunks)
    assert all(len(c.content.encode("utf-8")) <= MAX_TEXT_BYTES for c in chunks)
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(c.file_sha == file.file_sha for c in chunks)
    assert chunks == kotlin_chunks(file)


def test_interfaces_named_companion_enum_and_receivers():
    text = """interface I {
  fun run(): Int
}
class C {
  companion object Named {
    fun <T> List<T>.firstOne(): T = first()
  }
}
enum class E {
  ONE;
  fun value() = 1
}
fun String?.foo() = 1
"""
    chunks = kotlin_chunks(source(text))
    functions = [c.symbol for c in chunks if c.kind == "function"]
    assert functions == ["I.run", "C.Named.List<T>.firstOne", "E.value", "String?.foo"]
    assert {c.symbol for c in chunks if c.kind == "class"} == {"I", "C", "C.Named", "E"}


@pytest.mark.parametrize("text,symbols", [
    ('fun a() = 1; fun b() = 2\n', ["a", "b"]),
    ('class C { fun a() = 1; fun b() = 2; }\n', ["C", "C.a", "C.b"]),
    ('class C {\n companion object { fun make() = C(); }\n}\n',
     ["C", "C.Companion", "C.Companion.make", "C"]),
])
def test_same_line_symbols_have_unique_stable_parts(text, symbols):
    file = source(text)
    chunks = kotlin_chunks(file)
    assert [c.symbol for c in chunks] == symbols
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert chunks == kotlin_chunks(file)
    by_line = {}
    for chunk in chunks:
        by_line.setdefault(chunk.start_line, []).append(chunk.part)
    assert all(len(parts) == len(set(parts)) for parts in by_line.values())


def test_annotated_class_keeps_same_line_primary_constructor():
    chunks = kotlin_chunks(source('@A\nclass C(val x: Int) { fun f() = x; }\n'))
    assert ranges(chunks) == [(1, 2, "C", "class"), (2, 2, "C.f", "function")]
    assert 'class C(val x: Int)' in chunks[0].content
