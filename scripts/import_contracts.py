"""Own import-linter contract types. lint-imports loads them, see pyproject.toml."""
import sys
from pathlib import Path

from importlinter import Contract, ContractCheck, fields, output


class StdlibOnlyContract(Contract):
    """source_module and its submodules import only the standard library and each other.

    The built-in contracts only forbid listed modules, so a new dependency would pass them.
    Needs include_external_packages.
    """

    type_name = "stdlib_only"
    source_module = fields.ModuleField()

    def check(self, graph, verbose):
        root = self.source_module.name
        found = []
        for importer in sorted({root} | graph.find_descendants(root)):
            for imported in sorted(graph.find_modules_directly_imported_by(importer)):
                inside = imported == root or imported.startswith(root + ".")
                if inside or imported.split(".")[0] in sys.stdlib_module_names:
                    continue
                lines = [detail["line_number"]
                         for detail in graph.get_import_details(importer=importer,
                                                                imported=imported)]
                found.append((importer, imported, lines))
        return ContractCheck(kept=not found, metadata={"found": found})

    def render_broken_contract(self, check):
        for importer, imported, lines in check.metadata["found"]:
            output.print_error(f"{importer} -> {imported} (l.{', '.join(map(str, lines))})")


class ClosedPackagesContract(Contract):
    """The repository holds only `allowed` top-level packages and modules, and the
    `entry_package` only `entry_modules`.

    import-linter sees the packages listed in root_packages and no others, so a new top-level
    package would not be checked at all. Any top-level folder with Python files counts, with or
    without __init__.py, except hidden folders and `skipped`. The repository is the one this
    file is in, whatever the working directory is.
    """

    type_name = "closed_packages"
    allowed = fields.ListField(subfield=fields.StringField())
    skipped = fields.ListField(subfield=fields.StringField(), required=False)
    entry_package = fields.StringField()
    entry_modules = fields.ListField(subfield=fields.StringField())

    def check(self, graph, verbose):
        root = Path(__file__).resolve().parent.parent
        found = [name for name in self._members(root) if name not in self.allowed]
        found += [name for name in self._python_folders(root)
                  if name not in self.allowed and name not in found]
        found += [f"{self.entry_package}/{name}"
                  for name in self._members(root / self.entry_package)
                  if name not in self.entry_modules]
        return ContractCheck(kept=not found, metadata={"found": found})

    @staticmethod
    def _members(folder):
        """Names of the packages (folders with __init__.py) and modules directly in `folder`."""
        return sorted({item.name for item in folder.iterdir() if (item / "__init__.py").is_file()}
                      | {item.stem for item in folder.glob("*.py")})

    def _python_folders(self, root):
        """Top-level folders that hold a .py file at any depth."""
        return sorted(item.name for item in root.iterdir()
                      if item.is_dir() and not item.name.startswith(".")
                      and item.name not in (self.skipped or ())
                      and any(item.rglob("*.py")))

    def render_broken_contract(self, check):
        output.print_error("Not a layer or an entry point:")
        for name in check.metadata["found"]:
            output.print_error(f"- {name}", bold=False)
