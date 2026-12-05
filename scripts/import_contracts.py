"""Own import-linter contract types. lint-imports loads them, see pyproject.toml."""
import sys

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
