# Engineering Conventions

This document defines the code style, error handling requirements, and factory invariants that must be maintained for the Agents-Fabric codebase.

## Code Style Patterns

### Python Style (PEP 8 Compliance)

**Line Length**: Maximum 100 characters  
```python
# ✅ Acceptable (within limit)
value = some_function_call()

# ❌ Not acceptable
value = some_function_call_with_long_name_and_parameter_list()

# Fix: Break long lines at natural break points
from pathlib import Path

path = Path("something")
```

**Imports**: Organize alphabetically within 100 chars  
- Standard library first
- Third-party packages second (alphabetically)
- Local imports third

**Type Hints**: Required for all function signatures  
```python
def process_items(items: list[str]) -> list[int]:
    """Process items."""
    return [x * 2 for x in items]
```

### Docstring Conventions

All functions and classes require docstrings with this format (Google style):

```python
"""
Module or class description.

Parameters
----------
param_name : type
Description of param_value

Returns
-------
return_type: Description of return value

Raises
------
ExceptionType: When condition X occurs

Examples
--------
>>> example_usage()
>>> result = function_call(args)
"""
```

### Naming Conventions

| Pattern | Usage Example | Convention Type |
|---------|----------------|-----------------|
| `camelCase` | `reply_format` | Global variables, classes not in packages |
| `CamelCase` | `LangGraph` | Classes and exceptions from stdlib |
| `snake_case` | `stage_allows` | Functions and methods, except for exception names |
| `PascalCase` | `RunProfile` | Exception/exception-like classes |

### Import Statements

**Required order**:
1. Standard library
2. Third-party packages (alphabetically)
3. Local imports (alphabetically, same level first)

```python
import os  # stdlib
from collections import namedtuple  # stdlib

import boto3  # third-party
from langgraph import graph

import app.state  # local - same level first
from application.graph import build_graph  # local - deeper second
```

## Error Handling Patterns

### Error Categories (application/agent.py)

| Category | Description | When to Use |
|----------|-------------|--------------|
| `AgentError` | General runtime errors for CLI operations | User-facing CLI failures, config issues |
| `Limit` | Rate limit exceeded (provider-specific) | LLM quota exhausted |
| `Unavailable` | Provider or service unavailable | Outage of external service |
| `Policy` | Violation of project policy | Model not on allowed list |

```python
# ✅ Correct usage pattern
from application.agent import AgentError, ErrorCategory

try:
    # operation that may fail
    agent_result = ports.run_agent(role="developer", stage="code", context={})
except AgentError as exc:
    print(exc)  # Prints user-friendly message
```

### Required Error Handling by Layer

#### Orchestrator Layer (`orchestrator/__main__.py`)

**Must catch all exceptions**:
- `AgentError`: User-facing CLI failure (print to stderr, return exit code 2)
- Any other exception: Print "factory command failed; see diagnostic logs" and re-raise

```python
# Required pattern for CLI entry point
try:
    code = main()
except Exception:
    print("factory command failed; see diagnostic logs", file=sys.stderr)
    code = 1
sys.exit(code)
```

#### Infrastructure Layer (`infrastructure/`)

**Process execution must handle**:
- `CalledProcessError`: Process execution failure
- `TimeoutExpired`: Command exceeded timeout
- `OSError`: System call failure (for subprocess.run return values)

```python
from infrastructure.process import CalledProcessError, TimeoutExpired

try:
    version = run([client, "--version"], timeout=30).stdout.strip()
except (CalledProcessError, TimeoutExpired):
    raise denied("the client version cannot be determined") from None
```

#### Application Layer (`application/`)

**State machine handling**:
- `StateError`: Required fields missing in state before node execution
- Raise with descriptive message about which field is missing

```python
from application.graph import StateError

@declare("required_field", takes=("value",))
def node(state):
    required = [key for key in state["needs"] if blank(state.get(key))]
    raise StateError(f"missing or blank {required}")  # Must not use generic Exception
```

### Required Error Handling by Stage

| Stage | Required Error Types | Behavior |
|-------|---------------------|----------|
| CLI (`__main__.py`) | `AgentError`, `Any` | Print to stderr, return appropriate exit code (1-2) |
| Developer | `StateError`, `AgentError` | Log escalation with attempt count; retry or escalate |
| QA | `SandboxError`, `AgentError` | Report failure details; mark test failed |

```python
# ✅ Example: Developer stage handling
from application.agent import AgentError

try:
    out, update = agent(state, "developer", "code", task_context(state))
except AgentError as exc:
    # Handle retry logic based on error category
    if exc.category not in PAUSING:  # Can retry
        return attempt(state, "developer", {"violations": out["violations"]}, **update)
```

## Invariants for Factory Pattern

### Core Invariants

#### 1. Layer Isolation

**Rule**: No imports from `application/graph.py` or lower into infrastructure modules  
**Verification**: Import-linter with `forbidden_modules` rule in pyproject.toml

```python
# ✅ Correct: Infrastructure does not import from application layers
from application.agent import AgentError

# ❌ Wrong: Imports from within same layer (should be pure protocol)
from domain.path_rules import stage_allows  # This is the interface, not implementation
```

#### 2. Port Protocol Compliance

**Rule**: Infrastructure implementations must expose all methods defined in `Ports` protocol  
**Verification**: Type checking of port implementations against protocol definition

| Port Method | Required Signature | Implementation Requirement |
|-------------|-------------------|---------------------------|
| `run_agent` | `(role, stage, context) -> AgentResult` | Must return dict with output/tokens fields |
| `check_sandbox` | `(project: str) -> None` | Raises `SandboxError` if container unavailable |
| `invalid_files` | `(project, paths: list[str]) -> list[str]` | List files outside allowed stage scope |

#### 3. Guard Before External Tool Access

**Rule**: All external tool calls (git, gh) must pass guardrails before execution  
**Verification**: Domain layer guards are imported and called before any subprocess operations

```python
# ✅ Correct: Check command against rules before execution
def execute_git_command(project, *args):
    # First verify it's allowed
    from domain.guards import check_command
    
    if not check_command(["git", "-C", project] + args):  # Must be a list of strings!
        raise GuardError(f"command {cmd} is not allowed")
    
    # Then execute
    run(git_argv(project, *args))
```

#### 4. State Snapshot for Resume

**Rule**: Before first node execution on resume, capture state snapshot  
**Implementation**: Use `graph.get_state()` to save baseline tree before mutations

```python
def build_graph(ports, checkpointer):
    # ... graph definition
    
    def node(state):
        # Capture snapshot immediately on entry for retry
        return Command(goto=f"gate_{stage}", update={"paths": ports.snapshot(state["project"])})
```

#### 5. Fail-Closed Security Defaults

**Rule**: Default behavior must be security-favoring (refuse execution if not allowed)  
**Verification**: All tool call guards have default `raise` or return `False`

```python
# ✅ Correct: Forbidden options raise GuardError
FORBIDDEN_OPTIONS = ("--exec", "--upload-pack", "--receive-pack", ...)

def check_command(cmd):
    for arg in args[1:]:
        if arg.startswith(FORBIDDEN_OPTIONS):
            raise GuardError(f"{arg} is not allowed")  # Always raises
```

### Testing Invariants

| Test Category | Required Files | Coverage Requirement |
|---------------|----------------|----------------------|
| Unit tests | `tests/test_*.py` | Per-module, ≥90% coverage via pytest-cov |
| Integration tests | `tests/test_orchestrator_graph.py`, etc. | Stage coordination flow verified |
| Security tests | Bandit SAST scan via pre-commit | No security issues (score 0) |
| Mutation tests | `tests/test_mutation_in_container.py`, `test_equivalent_mutants.py` | ≥80% mutant coverage before acceptance |

```python
# ✅ Required test structure
def test_function():
    """Test function name.
    
    Parameters
    ----------
    input_value: type
    
    Returns
    -------
    output_type
    
    Raises
    ------
    ExceptionType: When condition X occurs
    
    Examples
    --------
    >>> example_usage()
    """
    # Implementation
```

### Documentation Requirements

**Required for all new modules**:

1. **Function docstrings**: Google style with Parameters/Returns/Raises/Examples sections
2. **Module-level docstring**: Describe module purpose and imports from this module
3. **Class docstring**: If class has >5 methods, add comprehensive docstring; otherwise minimal description is sufficient

**Required for API interfaces**:

```python
# application/ports.py - Port protocol documentation

"""The aggregated port: the graph talks to the world only through Ports."""

class Ports(AgentPort, Protocol):
    """Protocol interface for infrastructure implementations.
    
    All side effects, persistence, and external interactions must be 
    implemented in infrastructure layers that conform to this protocol.
    """
    
    def check_sandbox(self, project: str) -> None: ...
```

## Factory-Specific Patterns

### Resumable State Management

**Invariant**: All state changes must have a snapshot point for resume capability  
**Pattern**: Use `graph.get_state(config)` before and after critical operations

```python
# Correct pattern for checkpointed state
def critical_operation(state):
    snapshot = graph.get_state({"configurable": {"thread_id": thread}})
    
    try:
        # ... do operation
        pass
    
    except SomeError as exc:
        raise  # Can be recovered from state by resuming at this node
```

### Attempt Limiting with Exponential Backoff

**Invariant**: Developer/other stages are limited to MAX_ATTEMPTS, each attempt is independent  
**Pattern**: Track attempts per stage in State; escalate when limit reached

```python
def attempt(state, stage, report=None, **update):
    # Increment attempt counter for this stage
    attempts = dict(state["attempts"])
    if attempts.get(stage, 0) >= LIMIT:
        return escalate(state, stage, "attempts_exhausted", f"{stage}: {LIMIT} attempts exhausted")
    
    attempts[stage] = attempts.get(stage, 0) + 1
    
    # Run the node again
    return Command(goto=stage, update={**update, "attempts": attempts})
```

### Escalation Handling

**Invariant**: Escalated threads resume at their previous stage; all intermediate state is preserved  
**Pattern**: Store `resume_at` in State as the target stage for continuation

```python
# Correct escalation pattern
def escalate(state, stage, code, reason=None, **update):
    # Resume will continue at this node when resumed
    return Command(goto=END, update={
        "status": "running", 
        "reason": None,
        "resume_at": stage,  # Will be set on retry to this node
        ...
    })
```

## Security Rules Summary

| Rule | Implementation Location | Enforcement Mechanism |
|------|------------------------|-----------------------|
| No secrets in code | All files | Static analysis (ruff security checks) |
| Fail-closed defaults | Domain layer guards (`domain/guards.py`) | `check_command()` before any tool call |
| Layer isolation | Application → Infrastructure imports | Import-linter with forbidden_modules rule |
| Port protocol compliance | Infrastructure implementations | Type hints against Protocol definition |

## Style Guide Quick Reference

| Aspect | Rule | Example |
|--------|------|---------|
| Line length | Max 100 characters | `value = func_call(arg)` ✅ vs long line ❌ |
| Docstrings | Google style with sections | Required for all functions |
| Imports | Stdlib → Third-party → Local | Alphabetically ordered within category |
| Error handling | Must use required error types | `AgentError`, `StateError` only |
| Guard before external call | `check_command()` before subprocess | Required pattern in infrastructure |

## Testing Strategy

```bash
# Full verification sequence
make lint         # ruff + import-linter (no style or import issues)
make test         # pytest with coverage target ≥90%
make security     # Bandit SAST scan, score 0
make mutation     # Mutation testing of graph.py and related files
```

**Success criteria**: All `make check` commands must pass. For mutation tests:
- Mutation score ≥80% (mutants covered by test suite)
- Equivalent mutants ≤10% (highly robust codebase)