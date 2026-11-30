VENV := venv
BIN := $(VENV)/bin

.PHONY: install lint test check

install:
	python3 -m venv $(VENV)
	$(BIN)/pip install --group dev "langgraph>=1.2" "langgraph-checkpoint-sqlite>=3.1"

lint:
	$(BIN)/ruff check .

test:
	$(BIN)/pytest

check: lint test
