"""The production sources the factory reads on the host for QA's inputs (decision Q1).

The result feeds `domain.qa_inputs`; QA itself never gets it.
"""
import os
from pathlib import Path

from domain.path_rules import is_test_path
from infrastructure.llm.review_tools import is_secret
from infrastructure.workspace import ENV_DIRS

MAX_SOURCE_BYTES = 1_000_000  # a larger file is skipped
MAX_SOURCE_FILES = 2000  # reading stops here


def production_sources(project):
    """{posix project path: text} of the regular `.py` files that are no tests and no secrets.
    Environment folders and folders with a secret name, `.git` among them, are not
    entered; symlinks are not read or followed. Files over MAX_SOURCE_BYTES are skipped, and
    reading stops after MAX_SOURCE_FILES files."""
    root, found = Path(project), {}
    for top, dirs, names in os.walk(root):  # os.walk does not enter linked folders
        dirs[:] = [d for d in dirs if d not in ENV_DIRS and not is_secret(d)]
        for name in names:
            path = Path(top) / name
            rel = path.relative_to(root)
            if (name.endswith(".py") and not is_test_path(str(rel))
                    and not any(is_secret(part) for part in rel.parts)
                    and not path.is_symlink() and path.is_file()
                    and path.stat().st_size <= MAX_SOURCE_BYTES):
                found[rel.as_posix()] = path.read_text(errors="replace")
                if len(found) >= MAX_SOURCE_FILES:
                    return found
    return found
