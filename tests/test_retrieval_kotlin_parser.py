"""Qualify the real Kotlin parser API and record its declaration structure."""

import tree_sitter_kotlin
from tree_sitter import Language, Parser

MULTILINE_SOURCE = b'''@A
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
'''

COMPACT_SOURCE = b'''@A
class C(val x: Int) { constructor() : this(0)
  companion object { fun make() = C() } }
object O
fun String.ext(): Int { val s = "}"; return 0 }
'''


def test_multiline_kotlin_parser_declarations_and_positions():
    root = Parser(Language(tree_sitter_kotlin.language())).parse(MULTILINE_SOURCE).root_node
    assert root.type == "source_file"
    assert root.has_error is False
    cls, obj, extension = root.named_children
    assert [node.type for node in root.named_children] == [
        "class_declaration", "object_declaration", "function_declaration"]
    assert cls.child_by_field_name("name").text == b"C"
    assert obj.child_by_field_name("name").text == b"O"
    assert extension.child_by_field_name("name").text == b"ext"
    assert (cls.start_point.row + 1, cls.end_point.row + 1) == (1, 7)
    assert (obj.start_point.row + 1, obj.end_point.row + 1) == (8, 8)
    assert (extension.start_point.row + 1, extension.end_point.row + 1) == (9, 12)
    assert cls.named_children[0].type == "modifiers"
    assert cls.named_children[0].text == b"@A"
    assert cls.named_children[2].type == "primary_constructor"
    assert cls.named_children[2].text == b"(val x: Int)"
    body = cls.named_children[-1]
    assert body.type == "class_body"
    constructor, companion = body.named_children
    assert constructor.type == "secondary_constructor"
    assert (constructor.start_point.row + 1, constructor.end_point.row + 1) == (3, 3)
    assert companion.type == "companion_object"
    assert companion.child_by_field_name("name") is None
    assert (companion.start_point.row + 1, companion.end_point.row + 1) == (4, 6)
    companion_body, = companion.named_children
    assert companion_body.type == "class_body"
    make, = companion_body.named_children
    assert make.type == "function_declaration"
    assert make.child_by_field_name("name").text == b"make"
    assert (make.start_point.row + 1, make.end_point.row + 1) == (5, 5)
    receiver = extension.named_children[0]
    assert receiver.type == "user_type"
    assert receiver.text == b"String"


def test_compact_original_sample_records_known_grammar_limitation():
    # Kotlin grammar 1.1.0 rejects this compact layout. Keep its failure visible
    # alongside the approved multiline qualification fixture.
    root = Parser(Language(tree_sitter_kotlin.language())).parse(COMPACT_SOURCE).root_node
    assert root.has_error is True
    assert root.named_children[0].type == "ERROR"
