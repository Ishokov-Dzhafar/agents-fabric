"""Shared line-aware chunk splitting within the embedding byte limit."""

from domain.retrieval import MAX_TEXT_BYTES, Chunk, SourceFile


def make_chunks(source: SourceFile, start_line: int, end_line: int,
                symbol: str, kind: str) -> list[Chunk]:
    text = source.text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")[start_line - 1:end_line]
    if not "\n".join(lines).strip():
        return []
    chunks = []

    def append(content, first, last, preserve_whitespace=False):
        if not preserve_whitespace and not content.strip():
            return
        chunks.append(Chunk(source.path, first, last, symbol, kind, content,
                            source.file_sha, len(chunks)))

    pending = []
    pending_bytes = 0
    first = start_line
    for number, line in enumerate(lines, start_line):
        size = len(line.encode("utf-8"))
        if pending and pending_bytes + 1 + size > MAX_TEXT_BYTES:
            append("\n".join(pending), first, number - 1)
            pending = []
            pending_bytes = 0
        if size > MAX_TEXT_BYTES:
            if not line.strip():
                continue
            piece = []
            piece_bytes = 0
            for char in line:
                char_bytes = len(char.encode("utf-8"))
                if piece_bytes + char_bytes > MAX_TEXT_BYTES:
                    append("".join(piece), number, number, preserve_whitespace=True)
                    piece = []
                    piece_bytes = 0
                piece.append(char)
                piece_bytes += char_bytes
            append("".join(piece), number, number, preserve_whitespace=True)
        else:
            if not pending:
                first = number
            pending_bytes += size + bool(pending)
            pending.append(line)
    if pending:
        append("\n".join(pending), first, start_line + len(lines) - 1)
    return chunks
