import tomllib

from scripts import llm_mutation


class FakePorts:
    def __init__(self, score, survivors=()):
        self.score, self.survivors, self.asked = score, list(survivors), []

    def mutation_score(self, project, task):
        self.asked.append((project, task))
        return self.score

    def surviving_mutants(self, project, task):
        self.asked.append((project, task))
        return self.survivors


def test_gate_mutates_the_llm_package_and_shared_process_runner():
    ports = FakePorts(1.0)
    assert llm_mutation.main(ports) == 0
    expected = {"id": "llm", "sources": ["application/agent.py",
                "infrastructure/llm/__init__.py",
                "infrastructure/llm/adapter.py",
                "infrastructure/llm/anthropic_messages.py",
                "infrastructure/llm/api_reviewer.py",
                "infrastructure/llm/api_roles.py",
                "infrastructure/llm/claude.py",
                "infrastructure/llm/codex.py",
                "infrastructure/llm/config.py",
                "infrastructure/llm/context.py",
                "infrastructure/llm/errors.py",
                "infrastructure/llm/gemini_api.py",
                "infrastructure/llm/openai_chat.py",
                "infrastructure/llm/operation.py",
                "infrastructure/llm/qualification.py",
                "infrastructure/llm/review_reply.py",
                "infrastructure/llm/review_tools.py",
                "infrastructure/llm/session.py",
                "infrastructure/llm/transport.py",
                "infrastructure/llm/wire.py",
                "infrastructure/process.py"]}
    assert ports.asked == [(str(llm_mutation.ROOT), expected)] * 2


def test_mutmut_selects_the_codex_protocol_tests():
    config = tomllib.loads((llm_mutation.ROOT / "pyproject.toml").read_text())
    selected = config["tool"]["mutmut"]["pytest_add_cli_args_test_selection"]
    assert "tests/test_codex_agent.py" in selected


def test_gate_fails_below_threshold_and_reports_survivors(capsys):
    survivor = {"name": "infrastructure.llm.claude.x_parse_reply__mutmut_1",
                "fragment": "- a\n+ b"}
    assert llm_mutation.main(FakePorts(0.799, [survivor])) == 1
    output = capsys.readouterr().out
    assert survivor["name"] in output and survivor["fragment"] in output
    assert "79.9%" in output and "minimum 80%" in output


def test_gate_passes_at_the_factory_threshold():
    assert llm_mutation.main(FakePorts(0.8)) == 0


def test_gate_runs_the_factorys_own_mutmut_not_the_container(monkeypatch):
    ports = FakePorts(1.0)
    monkeypatch.setattr(llm_mutation, "FactoryMutation", lambda: ports)
    assert llm_mutation.main() == 0 and ports.asked
