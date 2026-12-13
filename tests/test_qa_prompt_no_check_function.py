"""The QA prompt must not require a factory check function: the factory has none."""
from pathlib import Path

QA = (Path(__file__).resolve().parent.parent / "agents" / "qa.md").read_text()


def test_qa_prompt_does_not_require_a_nonexistent_check_function():
    assert "check function" not in QA


def test_qa_prompt_asks_for_plain_asserts_with_a_message():
    assert "plain `assert`" in QA
