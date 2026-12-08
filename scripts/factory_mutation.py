"""The factory's own mutation gates (make mutation, make mutation-llm).

The factory's code is trusted, and it has no test image, so mutmut runs here as in the container
but on the host: the script of the container, on a temporary copy, with the factory's own python.
A target project's code never runs this way (LocalPorts runs it in the container).
"""
import json
import shutil
import tempfile
from pathlib import Path

from infrastructure.local_ports import LocalPorts, make_tests, mutation_in_container


class FactoryMutation(LocalPorts):
    def _mutation_report(self, project, globs):
        ignore = shutil.ignore_patterns(*make_tests.SKIP, "mutants", ".context_cache")
        with tempfile.TemporaryDirectory() as tmp:
            out, tests = Path(tmp) / "out", Path(tmp) / "tests"
            out.mkdir()
            tests.mkdir()  # the repo copy holds its tests already
            mutation_in_container.main(out, globs, app=project, tests=tests,
                                       work=Path(tmp) / "work", ignore=ignore)
            return json.loads((out / "mutation.json").read_text()), None
