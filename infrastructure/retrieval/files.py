"""The project files that may go into the retrieval index, and the only way into it."""
import hashlib
import os
from pathlib import Path

from domain.path_rules import PROTECTED_DIRS, is_test_path
from domain.retrieval import SourceFile
from infrastructure.llm.review_tools import _open_regular, _relative_parts, _ToolError
from infrastructure.llm.role_tools import FACTORY_DIRS, SKIPPED_DIRS
from infrastructure.workspace import UNCHECKED_DIRS

SUFFIXES = (".py", ".kt", ".kts", ".md")
MAX_FILE_BYTES = 256 * 1024
EXCLUDED_DIRS = SKIPPED_DIRS | UNCHECKED_DIRS | PROTECTED_DIRS
EXCLUDED_PREFIXES = ("tasks/", "docs/factory/")


def _source_file(project: Path, path: str) -> SourceFile | None:
    """The file at `path`, or None if it must not be indexed."""
    if (not path.endswith(SUFFIXES) or is_test_path(path)
            or path.casefold().startswith(EXCLUDED_PREFIXES)):
        return None
    try:
        fd = _open_regular(project, _relative_parts(path))
    except _ToolError:
        return None
    with open(fd, "rb") as file:
        data = file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES or b"\0" in data:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return SourceFile(path, text, hashlib.sha256(data).hexdigest())


def project_files(project: Path) -> list[SourceFile]:
    # os.walk ignores errors, so a root that cannot be listed or entered would look like an empty
    # project. The "." needs the right to enter; Path would drop it.
    os.scandir(os.path.join(project, ".")).close()
    found = []
    for folder, dirs, names in os.walk(project, followlinks=False):
        relative = Path(folder).relative_to(project)
        excluded = EXCLUDED_DIRS if relative.parts else EXCLUDED_DIRS | FACTORY_DIRS
        dirs[:] = [name for name in dirs if name.casefold() not in excluded]
        for name in names:
            source = _source_file(project, (relative / name).as_posix())
            if source:
                found.append(source)
    return sorted(found, key=lambda source: source.path)
