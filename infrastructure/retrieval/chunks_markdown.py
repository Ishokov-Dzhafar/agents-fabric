"""Markdown heading sections with line-aware byte-limited splitting."""

import re

from domain.retrieval import Chunk, SourceFile
from infrastructure.retrieval.split import make_chunks


def markdown_chunks(source: SourceFile) -> list[Chunk]:
    text = source.text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    # A trailing newline makes split() produce a phantom empty last element.
    end_line = len(lines) - text.endswith("\n")
    chunks = []
    headings = []
    start_line = 1
    symbol = ""
    fenced = False
    for number, line in enumerate(lines, 1):
        if line.lstrip(" ").startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading is None:
            continue
        chunks.extend(make_chunks(source, start_line, number - 1, symbol, "section"))
        level = len(heading.group(1))
        while headings and headings[-1][0] >= level:
            headings.pop()
        headings.append((level, heading.group(2)))
        symbol = " > ".join(title for _, title in headings)
        start_line = number
    chunks.extend(make_chunks(source, start_line, end_line, symbol, "section"))
    return chunks
