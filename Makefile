VENV := venv
BIN := $(VENV)/bin

.PHONY: install lint test cov check security mutation mutation-llm selftest evals context-refresh context-verify

install:
	python3 -m venv $(VENV)
	$(BIN)/pip install -U pip
	$(BIN)/pip install -e . --group dev

lint:
	$(BIN)/ruff check .
	$(BIN)/lint-imports --no-cache

test:
	$(BIN)/pytest

# application/graph.py only: line and branch coverage must stay complete. Runs the whole test suite.
cov:
	$(BIN)/pytest --cov=application.graph --cov-branch --cov-report=term-missing \
		--cov-fail-under=100

check: lint cov security

security:
	$(BIN)/python -m pre_commit run --all-files

# Slow (mutmut, application/graph.py only), so not part of `make check`.
mutation:
	$(BIN)/python scripts/graph_mutation.py

# LLM adapters and prompt assembly, with the same factory mutation threshold.
mutation-llm:
	$(BIN)/python scripts/llm_mutation.py

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
selftest:
	$(BIN)/python scripts/step0_selftest.py

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
# One case: make evals CASE=reviewer-planted-bug
evals:
	$(BIN)/python scripts/role_evals.py $(CASE)

# SKILL_DIR is the installed codebase-context-generator directory.
context-refresh:
	SKILL_DIR="$(SKILL_DIR)" $(BIN)/python scripts/context.py refresh

context-verify:
	SKILL_DIR="$(SKILL_DIR)" $(BIN)/python scripts/context.py verify
