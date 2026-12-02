VENV := venv
BIN := $(VENV)/bin

.PHONY: install lint test cov check mutation selftest evals

install:
	python3 -m venv $(VENV)
	$(BIN)/pip install --group dev "langgraph>=1.2" "langgraph-checkpoint-sqlite>=3.1" "mcp>=2"

lint:
	$(BIN)/ruff check .

test:
	$(BIN)/pytest

# graph.py only: line and branch coverage must stay complete. Runs the whole test suite.
cov:
	$(BIN)/pytest --cov=orchestrator.graph --cov-branch --cov-report=term-missing \
		--cov-fail-under=100

check: lint cov

# Slow (mutmut, graph.py only), so not part of `make check`.
mutation:
	$(BIN)/python scripts/graph_mutation.py

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
selftest:
	$(BIN)/python scripts/step0_selftest.py

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
# One case: make evals CASE=reviewer-planted-bug
evals:
	$(BIN)/python scripts/role_evals.py $(CASE)
