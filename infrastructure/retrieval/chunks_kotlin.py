"""Split Kotlin declarations using the qualified tree-sitter grammar."""

from dataclasses import replace

import tree_sitter_kotlin
from tree_sitter import Language, Parser

from domain.retrieval import Chunk, SourceFile
from infrastructure.retrieval.split import make_chunks


def kotlin_chunks(source: SourceFile) -> list[Chunk]:
    text = source.text.replace("\r\n", "\n").replace("\r", "\n")
    # A trailing newline makes split() produce a phantom empty last element.
    end_line = len(text.split("\n")) - text.endswith("\n")
    root = Parser(Language(tree_sitter_kotlin.language())).parse(text.encode("utf-8")).root_node
    if root.has_error:
        return make_chunks(source, 1, end_line, "", "module")
    chunks = []

    def collect(body, start, end, symbol, kind):
        cursor = start
        for node in body.named_children:
            if node.type not in {"function_declaration", "secondary_constructor",
                                 "class_declaration", "object_declaration", "companion_object"}:
                continue
            first, last = node.start_point.row + 1, node.end_point.row + 1
            gap_end = first - 1
            if kind == "class" and first == body.start_point.row + 1:
                gap_end = first
            chunks.extend(make_chunks(source, cursor, gap_end, symbol, kind))
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = name_node.text.decode("utf-8")
            elif node.type == "secondary_constructor":
                name = "constructor"
            else:
                name = "Companion"
            if node.type == "function_declaration":
                for index, child in enumerate(node.children):
                    if child.type == ".":
                        receiver = node.children[index - 1].text.decode("utf-8")
                        name = f"{receiver}.{name}"
                        break
            qualified = f"{symbol}.{name}" if symbol else name
            if node.type in {"function_declaration", "secondary_constructor"}:
                chunks.extend(make_chunks(source, first, last, qualified, "function"))
            else:
                class_body = next((child for child in node.named_children
                                   if child.type in {"class_body", "enum_class_body"}), None)
                if class_body is None:
                    chunks.extend(make_chunks(source, first, last, qualified, "class"))
                else:
                    collect(class_body, first, last, qualified, "class")
            cursor = last + 1
        chunks.extend(make_chunks(source, cursor, end, symbol, kind))

    collect(root, 1, end_line, "", "module")
    chunks.sort(key=lambda chunk: chunk.start_line)
    # Shared source lines retain every symbol, distinguished by their part.
    next_part = {}
    result = []
    for chunk in chunks:
        part = max(chunk.part, next_part.get(chunk.start_line, 0))
        result.append(replace(chunk, part=part))
        next_part[chunk.start_line] = part + 1
    return result
