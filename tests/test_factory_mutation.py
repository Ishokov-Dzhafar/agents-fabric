"""scripts/factory_mutation.py: the factory's own mutation gates run mutmut of the factory's venv
in a temporary copy, with no container: the code is the factory's, not a project's. This one test
runs the real mutmut on a toy project and needs no Docker."""
import pytest

from scripts.factory_mutation import FactoryMutation

CALC = "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n"
TEST = "from app.calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n"
CONFIG = '[tool.mutmut]\nsource_paths = ["app/"]\npytest_add_cli_args_test_selection = ["tests/"]\n'


@pytest.fixture
def toy(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "__init__.py").write_text("")
    (tmp_path / "app" / "calc.py").write_text(CALC)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_calc.py").write_text(TEST)
    (tmp_path / "pyproject.toml").write_text(CONFIG)
    (tmp_path / "app" / "alias.py").symlink_to("calc.py")  # a repo has links, e.g. in tool caches
    (tmp_path / ".context_cache").mkdir()
    (tmp_path / ".context_cache" / "env").symlink_to(tmp_path / "nowhere")  # dangling
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "big.py").write_text("x = 1\n")
    return tmp_path


def test_the_real_mutmut_scores_a_toy_project_in_a_temporary_copy(toy):
    task = {"id": "toy", "sources": ["app/calc.py"]}
    ports = FactoryMutation()
    assert ports.mutation_score(str(toy), task) == pytest.approx(0.5)  # 1 killed, 1 untested
    assert [s["name"] for s in ports.surviving_mutants(str(toy), task)] == [
        "app.calc.x_sub__mutmut_1"]
    assert not (toy / "mutants").exists()
