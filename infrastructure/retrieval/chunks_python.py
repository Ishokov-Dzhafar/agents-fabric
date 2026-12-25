"""Split Python source by definitions without executing it."""

import ast

from domain.retrieval import Chunk, SourceFile
from infrastructure.retrieval.split import make_chunks


def python_chunks(source: SourceFile) -> list[Chunk]:
    text = source.text.replace("\r\n", "\n").replace("\r", "\n")
    # A trailing newline makes split() produce a phantom empty last element.
    end_line = len(text.split("\n")) - text.endswith("\n")
    try:
        module = ast.parse(text)
    except (SyntaxError, ValueError):
        return make_chunks(source, 1, end_line, "", "module")
    chunks = []

    def collect(body, start, end, symbol, kind):
        cursor = start
        for node in body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            chunks.extend(make_chunks(source, cursor, first - 1, symbol, kind))
            name = f"{symbol}.{node.name}" if symbol else node.name
            if isinstance(node, ast.ClassDef):
                collect(node.body, first, node.end_lineno, name, "class")
            else:
                chunks.extend(make_chunks(source, first, node.end_lineno, name, "function"))
            cursor = node.end_lineno + 1
        chunks.extend(make_chunks(source, cursor, end, symbol, kind))

    collect(module.body, 1, end_line, "", "module")
    return sorted(chunks, key=lambda chunk: (chunk.start_line, chunk.part))
