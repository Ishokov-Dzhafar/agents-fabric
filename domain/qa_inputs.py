"""What QA gets instead of production files (decision Q1): interface summary, mutant fragments.

Standard library only and no IO: the sources come in as {project path: text}.
"""
import ast
import os

from domain.path_rules import is_test_path

MAX_SUMMARY_CHARS = 20000
CONTEXT_LINES = 3
MAX_FRAGMENT_CHARS = 2000
MUTANTS = "mutants/"  # mutmut's copy of the project


def _public(name):
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def _shown(expr):
    """`expr` with every literal but None replaced by `...`: no value reaches QA."""
    for node in ast.walk(expr):
        if isinstance(node, ast.Constant) and node.value is not None:
            node.value = ...
    return ast.unparse(expr)


def _annotated(arg, prefix="", has_default=False):
    note = f": {_shown(arg.annotation)}" if arg.annotation else ""
    return f"{prefix}{arg.arg}{note}" + (" = ..." if has_default else "")


def _arguments(args):
    """The parameters with their annotations; a default is shown as `= ...`, never its value."""
    positional = args.posonlyargs + args.args
    bare = len(positional) - len(args.defaults)  # defaults belong to the last parameters
    shown = [_annotated(arg, has_default=i >= bare) for i, arg in enumerate(positional)]
    found = shown[:len(args.posonlyargs)]
    if args.posonlyargs:
        found.append("/")
    found += shown[len(args.posonlyargs):]
    if args.vararg:
        found.append(_annotated(args.vararg, "*"))
    elif args.kwonlyargs:
        found.append("*")
    found += [_annotated(arg, has_default=default is not None)
              for arg, default in zip(args.kwonlyargs, args.kw_defaults)]
    if args.kwarg:
        found.append(_annotated(args.kwarg, "**"))
    return ", ".join(found)


def _signature(node):
    if isinstance(node, ast.ClassDef):
        bases = [_shown(base) for base in node.bases]
        bases += [f"{kw.arg}={_shown(kw.value)}" if kw.arg else f"**{_shown(kw.value)}"
                  for kw in node.keywords]
        return f"class {node.name}" + (f"({', '.join(bases)})" if bases else "")
    kind = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {_shown(node.returns)}" if node.returns else ""
    return f"{kind} {node.name}({_arguments(node.args)}){returns}"


def _entries(body, indent=""):
    for node in body:
        if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and _public(node.name)):
            doc = (ast.get_docstring(node) or "").strip().splitlines()
            yield f"{indent}- `{_signature(node)}`" + (f": {doc[0]}" if doc else "")
            if isinstance(node, ast.ClassDef):
                yield from _entries(node.body, indent + "  ")


def interface_summary(files, limit=MAX_SUMMARY_CHARS):
    """Public classes, functions and methods of the production `.py` files, sorted by path."""
    parts = []
    for path in sorted(files):
        if not path.endswith(".py") or is_test_path(path.replace("/", os.sep)):
            continue
        try:  # a source that breaks the parser or unparser gives nothing of itself
            parts.append("\n".join([f"## {path}", *_entries(ast.parse(files[path]).body)])
                         + "\n")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
    return "\n".join(parts)[:limit]


def _parse(diff):
    """(header path, old-side lines before the first change, the first block of changes)."""
    path, old, changes, in_hunk = None, [], [], False
    for line in diff.splitlines():
        if not in_hunk and line.startswith("--- "):
            path = line[4:].split("\t")[0]
        elif not in_hunk and line.startswith("+++ "):
            continue
        elif line.startswith("@@"):
            in_hunk = True
        elif line.startswith(("-", "+")):
            changes.append(line)
        elif changes:
            break
        elif in_hunk and not line.startswith("\\"):
            old.append(line[1:])
    return path, old, changes


def _line(old, changes, source):
    """1-based line of the first change in `source`, or None if its function isn't there."""
    block = old + [line[1:] for line in changes if line.startswith("-")]
    lines = source.splitlines()
    for start in range(len(lines) - len(block) + 1):
        if lines[start:start + len(block)] == block:
            return start + len(old) + 1
    return None


def mutant_fragments(survivors, files, context=CONTEXT_LINES, limit=MAX_FRAGMENT_CHARS):
    """{name, path, line, fragment} per survivor: its changed lines and `context` source lines
    around them, instead of the whole mutated function."""
    items = []
    for survivor in survivors:
        path, old, changes = _parse(survivor["diff"])
        path = path.removeprefix(MUTANTS) if path else None
        source = files.get(path)
        line = _line(old, changes, source) if source is not None else None
        fragment = changes
        if line is not None:
            lines = source.splitlines()
            removed = sum(change.startswith("-") for change in changes)
            before = lines[max(line - 1 - context, 0):line - 1]
            after = lines[line - 1 + removed:line - 1 + removed + context]
            fragment = [f" {text}" for text in before] + changes + [f" {text}" for text in after]
        items.append({"name": survivor["name"], "path": path if line is not None else None,
                      "line": line, "fragment": "\n".join(fragment)[:limit]})
    return items
