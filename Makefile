VENV := venv
BIN := $(VENV)/bin
CHECK_IMAGE ?= agents-fabric-check:local
CHECK_TARGET ?= check

.PHONY: install lint test cov check check-image check-container security mutation mutation-llm selftest selftest-container evals context-refresh context-verify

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

check-image:
	docker build -f docker/check.Dockerfile -t "$(CHECK_IMAGE)" .

check-container:
	python3 scripts/check_container.py --image "$(CHECK_IMAGE)" --target $(CHECK_TARGET)

security:
	$(BIN)/python -m pre_commit run --all-files

# Slow (mutmut, application/graph.py only), so not part of `make check`.
mutation:
	$(BIN)/python scripts/graph_mutation.py

# LLM adapters and prompt assembly, with the same factory mutation threshold.
mutation-llm:
	$(BIN)/python scripts/llm_mutation.py

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
# An API profile: make selftest PROVIDER=gemini CLIENT=api (deterministic, spends no tokens)
selftest:
	$(BIN)/python scripts/step0_selftest.py $(if $(PROVIDER),--provider $(PROVIDER)) $(if $(CLIENT),--client $(CLIENT))

# The container checks only, no tokens, needs Docker and the project's test image.
# Usage: make selftest-container PROJECT=/path/to/project
selftest-container:
	$(BIN)/python scripts/step0_selftest.py --container $(PROJECT)

# Real `claude` calls: spends subscription tokens. Not part of `make check`.
# One case: make evals CASE=reviewer-planted-bug
# Another profile: make evals PROVIDER=gemini CLIENT=api REPORT=/path/report.json
# (PROVIDER and CLIENT choose the profile, REPORT writes a JSON report; all three are optional).
# Other options of role_evals.py: make evals ARGS="--max-cases 2"
evals:
	$(BIN)/python scripts/role_evals.py $(if $(PROVIDER),--provider $(PROVIDER)) $(if $(CLIENT),--client $(CLIENT)) $(if $(REPORT),--report $(REPORT)) $(ARGS) $(CASE)

# SKILL_DIR is the installed codebase-context-generator directory.
context-refresh:
	SKILL_DIR="$(SKILL_DIR)" $(BIN)/python scripts/context.py refresh

context-verify:
	SKILL_DIR="$(SKILL_DIR)" $(BIN)/python scripts/context.py verify
