"""Refresh local context caches or verify the tracked production signature index."""
import argparse
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path


def load_skill():
    location = os.environ.get("SKILL_DIR") or os.environ.get("CODEBASE_CONTEXT_SKILL_DIR")
    if not location:
        raise SystemExit("Set SKILL_DIR to the installed codebase-context-generator directory.")
    scripts = Path(location).expanduser().resolve() / "scripts"
    names = ("ast_scanner", "dependency_graph", "symbol_graph", "verify_context")
    for name in names:
        if not (scripts / f"{name}.py").is_file():
            raise SystemExit(f"Missing external context script: {scripts / f'{name}.py'}")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(scripts))
    return tuple(importlib.import_module(name) for name in names)


def scan_sources(root, scanner):
    folders = ("orchestrator", "domain", "application", "infrastructure", "scripts")
    paths = [path for folder in folders for path in root.glob(f"{folder}/**/*.py")]
    guard = root / ".claude/hooks/developer_guard.py"
    if guard.is_file():
        paths.append(guard)
    files = [scanner.scan_file(path, root) for path in sorted(paths)]
    for item in files:
        problem = item.get("error") or item.get("symbols", {}).get("parse_error")
        if problem:
            raise SystemExit(f"Cannot scan {item['path']}: {problem}")
    return {"root": ".", "total_files": len(files),
            "total_lines": sum(item["lines"] for item in files),
            "total_symbols": sum(len(item["symbols"].get(kind, [])) for item in files
                                 for kind in ("classes", "functions", "interfaces_and_types")),
            "languages": {"python": len(files)}, "files": files}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("refresh", "verify"))
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    scanner, dependencies, symbols, verifier = load_skill()
    manifest = scan_sources(root, scanner)
    graph = symbols.build_symbol_graph(manifest)
    signatures = symbols.export_signatures_markdown(graph)
    target = root / "context/signatures.md"
    if args.action == "refresh":
        dependency_graph = dependencies.build_dependency_graph(manifest)
        cache = root / ".context_cache"
        cache.mkdir(exist_ok=True)
        write_json(cache / "ast_manifest.json", manifest)
        write_json(cache / "dependency_graph.json", dependency_graph)
        write_json(cache / "symbol_graph.json", graph)
        target.parent.mkdir(exist_ok=True)
        target.write_text(signatures, encoding="utf-8")
        print("Refreshed local caches and context/signatures.md.")
        return 0

    with tempfile.TemporaryDirectory(prefix="agents-fabric-context-") as temporary:
        path = Path(temporary) / "ast_manifest.json"
        write_json(path, manifest)
        valid = verifier.verify_context(root, path)
    if not target.is_file() or target.read_text(encoding="utf-8") != signatures:
        print("context/signatures.md is stale. Run make context-refresh.", file=sys.stderr)
        return 1
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
