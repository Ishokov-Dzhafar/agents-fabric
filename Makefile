VENV := venv
BIN := $(VENV)/bin

.PHONY: install lint test check selftest

install:
	python3 -m venv $(VENV)
	$(BIN)/pip install --group dev "langgraph>=1.2" "langgraph-checkpoint-sqlite>=3.1" "mcp>=2"

lint:
	$(BIN)/ruff check .

test:
	$(BIN)/pytest

check: lint test

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
selftest:
	$(BIN)/python scripts/step0_selftest.py
