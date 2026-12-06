import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    (root / "orchestrator").mkdir(parents=True)
    (root / "orchestrator/main.py").write_text("def run(value):\n    return value\n")
    (root / "domain").mkdir()
    (root / "domain/rules.py").write_text("def rule(path):\n    return path\n")
    (root / "scripts").mkdir()
    (root / "scripts/tool.py").write_text("def tool():\n    return 1\n")
    (root / ".claude/hooks").mkdir(parents=True)
    (root / ".claude/hooks/developer_guard.py").write_text("def guard(path):\n    return path\n")
    (root / "tests").mkdir()
    (root / "tests/test_main.py").write_text("def test_run():\n    pass\n")
    (root / "context").mkdir()
    shutil.copyfile(REPO / "Makefile", root / "Makefile")
    shutil.copyfile(REPO / "scripts/context.py", root / "scripts/context.py")
    return root


@pytest.fixture
def skill(tmp_path):
    root = tmp_path / "external-skill"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "ast_scanner.py").write_text('''import ast

def scan_file(path, root):
    source = path.read_text()
    tree = ast.parse(source)
    functions = [{"name": node.name, "signature": ast.unparse(node.args)}
                 for node in tree.body if isinstance(node, ast.FunctionDef)]
    return {"path": path.relative_to(root).as_posix(), "language": "python",
            "lines": len(source.splitlines()), "symbols": {"functions": functions}}
''')
    (scripts / "dependency_graph.py").write_text('''def build_dependency_graph(manifest):
    return {"files": [item["path"] for item in manifest["files"]]}
''')
    (scripts / "symbol_graph.py").write_text('''import json

def build_symbol_graph(manifest):
    return {"files": manifest["files"]}

def export_signatures_markdown(graph):
    return json.dumps(graph, sort_keys=True)
''')
    (scripts / "verify_context.py").write_text('''def verify_context(root, manifest):
    assert manifest.is_file()
    print("EXTERNAL_VERIFY")
    return not (root / "BROKEN_LINK").exists()
''')
    return root


def context(root, skill, action, **environment):
    env = {**os.environ, "SKILL_DIR": str(skill), **environment}
    command = ["make", f"context-{action}", f"BIN={Path(sys.executable).parent}",
               f"SKILL_DIR={env['SKILL_DIR']}",
               f"CODEBASE_CONTEXT_SKILL_DIR={env.get('CODEBASE_CONTEXT_SKILL_DIR', '')}"]
    return subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)


def snapshot(root):
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


def test_refresh_generates_portable_production_context(project, skill, tmp_path):
    result = context(project, skill, "refresh")
    assert result.returncode == 0, result.stdout + result.stderr
    signatures = (project / "context/signatures.md").read_text()
    assert "orchestrator/main.py" in signatures
    assert "domain/rules.py" in signatures
    assert "scripts/tool.py" in signatures
    assert ".claude/hooks/developer_guard.py" in signatures
    assert "tests/test_main.py" not in signatures
    assert str(project) not in signatures
    assert (project / ".context_cache/ast_manifest.json").exists()
    assert (project / ".context_cache/dependency_graph.json").exists()
    assert (project / ".context_cache/symbol_graph.json").exists()

    copy = tmp_path / "other-checkout"
    shutil.copytree(project, copy)
    result = context(copy, skill, "refresh")
    assert result.returncode == 0, result.stdout + result.stderr
    assert (copy / "context/signatures.md").read_text() == signatures
    assert context(copy, skill, "refresh").returncode == 0
    assert (copy / "context/signatures.md").read_text() == signatures


def test_verify_works_without_cache_and_leaves_checkout_unchanged(project, skill):
    assert context(project, skill, "refresh").returncode == 0
    shutil.rmtree(project / ".context_cache")
    before = snapshot(project)
    result = context(project, skill, "verify")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "EXTERNAL_VERIFY" in result.stdout
    assert snapshot(project) == before
    assert not (project / ".context_cache").exists()


def test_verify_detects_changed_source_signature_without_rewriting(project, skill):
    assert context(project, skill, "refresh").returncode == 0
    (project / "orchestrator/main.py").write_text("def run(value, limit):\n    return value\n")
    before = snapshot(project)
    result = context(project, skill, "verify")
    assert result.returncode != 0
    assert "context/signatures.md is stale" in result.stdout + result.stderr
    assert snapshot(project) == before


def test_verify_preserves_external_verifier_failure(project, skill):
    assert context(project, skill, "refresh").returncode == 0
    (project / "BROKEN_LINK").touch()
    result = context(project, skill, "verify")
    assert result.returncode != 0
    assert "EXTERNAL_VERIFY" in result.stdout


@pytest.mark.parametrize("inherited_skill", [False, True])
def test_skill_directory_alias_and_missing_configuration(project, skill, inherited_skill):
    environment = ({"MAKEFLAGS": f" -- SKILL_DIR={project / 'missing-skill'}"}
                   if inherited_skill else {})
    assert context(project, skill, "refresh", SKILL_DIR="",
                   CODEBASE_CONTEXT_SKILL_DIR=str(skill), **environment).returncode == 0
    result = context(project, skill, "verify", SKILL_DIR="", CODEBASE_CONTEXT_SKILL_DIR="",
                     **environment)
    assert result.returncode != 0
    assert "Set SKILL_DIR" in result.stdout + result.stderr
