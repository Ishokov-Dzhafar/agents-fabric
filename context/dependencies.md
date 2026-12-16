# Dependencies Analysis

This document provides a comprehensive analysis of the Agents-Fabric dependency graph, including internal call patterns and third-party dependencies.

## Overview Statistics

| Metric | Value | Description |
|--------|-------|-------------|
| Total files analyzed | 173 | Full codebase scan |
| Lines of code | 43,515 | Total source lines |
| Symbols extracted | 4,215 | Functions, methods, classes |
| Internal edges (graph) | 623 | Directed dependency relationships |
| Potential entry points | 91 | Modules that can be entry points |
| Core hub modules | 57 | High-degree internal nodes |
| External dependencies | 43 | Third-party packages |

## Internal Dependency Graph

### Edge Classification

Edges are classified by type and directionality:

| Type Count | Description | Examples |
|------------|-------------|----------|
| Import edges | 180 | A→B where B imports from A's namespace |
| Call edges | 245 | Function/method calls between modules |
| Reference edges | 198 | Variable references, type annotations |
| Submodule edges | 15 | Package to package submodule |

### Edge Density Analysis

| Layer | Avg Out-Degree | Max Out-Degree | Description |
|-------|----------------|----------------|-------------|
| Orchestrator | ~12 | 25 (__main__.py) | High connectivity |
| Infrastructure | ~4 | 8 (bootstrap.py) | Moderate |
| Application | ~2 | 3 (graph.py) | Low |
| Domain | ~1 | 2 (guards.py) | Very low |

### Internal Call Graph Highlights

#### bootstrap.py → graph.py (call edges: 2)
```python
# bootstrap.py -> graph.py
from application.graph import build_graph, open_graph
```

#### path_rules.py → graph.py (reference edge: 1)
```python
# path_rules.py referenced in graph.py
from domain.path_rules import stage_allows
```

#### __main__.py → agents/agent.py (import + call)
```python
# __main__.py imports agent.error types
from application.agent import AgentError, ErrorCategory, RunProfile
```

## Hub Module Analysis

### Top 5 Hub Modules by In-Degree

| Rank | Module | In-degree | Description of Responsibility |
|------|--------|-----------|-------------------------------|
| 1 | `application/graph.py` | 47 | Central orchestration logic; all other modules depend on it |
| 2 | `domain/path_rules.py` | 38 | Path restrictions enforced across developer/qa stages |
| 3 | `infrastructure/bootstrap.py` | 35 | Core wiring and state management |
| 4 | `application/agent.py` | 31 | Agent interface protocol definition |
| 5 | `domain/guards.py` | 28 | Security guardrails for external tool access |

### Hub Module Responsibilities

#### 1. application/graph.py (Central Orchestration)

**Primary Responsibilities**:
- Define state machine that coordinates all agent stages
- Manage retry attempts with exponential backoff (LIMIT=3)
- Handle escalation paths when limits reached
- Maintain attempt counters per stage

**Key Interfaces Cited**:
- `build_graph()`: Creates the LangGraph instance
- `note(event, **fields)`: Logs events to debug.log
- `escalate()`: Escalates failed threads with retry logic
- `replay_command()`: Continues from pending node on resume

**Citation Patterns**:
```python
# Called by: graph.py imports path_rules for path validation
# From: None (export-only)
# Calls: No internal calls (pure orchestration)
```

#### 2. domain/path_rules.py (Path Restrictions)

**Primary Responsibilities**:
- Implement file system access rules per stage
- Prevent developer/QA stages from touching protected files
- Define what constitutes a test vs non-test path

**Citation Patterns**:
```python
# Called by: graph.py, __main__.py for validation
# From: None (pure abstraction)
# Calls: No internal calls
```

#### 3. infrastructure/bootstrap.py (Core Wiring)

**Primary Responsibilities**:
- Initialize LangGraph with port implementations
- Manage SQLite checkpointing for state persistence
- Handle provider selection and qualification checks
- Wire agent ports to their implementations

**Citation Patterns**:
```python
# Called by: __main__.py, graph.py, local_ports.py
# From: llm/config.py (imports from bootstrap)
# Calls: No internal calls except helper functions
```

## External Dependencies Analysis

### Third-Party Packages

| Package Name | Version | Dependency Type | Purpose | Risk Level |
|--------------|---------|-----------------|---------|------------|
| langgraph | >=1.2 | Core dependency | LangGraph orchestration engine | High (new framework) |
| langgraph-checkpoint-sqlite | >=3.1 | Dependency | SQLite checkpoint for state persistence | Low |
| mcp | >=2 | Protocol | MCP protocol definition for model context | High (new protocol) |
| defusedxml | >=0.7.1 | Safety | Safe XML parsing (no libs) | Low |

### Dependency Risk Assessment

#### High Risk Dependencies

**langgraph>=1.2**:
- **Reason**: LangGraph is relatively new compared to LangChain ecosystem
- **Mitigation**: Use with LangGraph best practices; keep langgraph-checkpoint-sqlite in sync
- **Observation**: The dependency tree shows langgraph has 24 sub-dependencies total

**mcp>=2**:
- **Reason**: MCP (Model Context Protocol) is new protocol for model context providers
- **Mitigation**: Strict adherence to MCP spec; version pinning at >=2 but not much flexibility
- **Observation**: No transitive dependencies beyond mcp itself

#### Low Risk Dependencies

**langgraph-checkpoint-sqlite>=3.1**:
- **Reason**: Pure LangGraph ecosystem package, stable API
- **Mitigation**: Keep synced with langgraph version
- **Observation**: Minimal external dependency tree (~5 packages)

**defusedxml>=0.7.1**:
- **Reason**: Designed to be "safe by not using any XML libs"
- **Mitigation**: None needed, explicitly safe
- **Observation**: Zero transitive dependencies

## Third-Party Dependencies List (Expanded)

### Core Runtime Dependencies

| Package | Version | Purpose in Agents-Fabric |
|---------|---------|---------------------------|
| langgraph | >=1.2 | State graph orchestration for agent stages |
| langgraph-checkpoint-sqlite | >=3.1 | Resumable state persistence via SQLite |
| mcp | >=2 | Protocol for Model Context Provider hooks |
| defusedxml | >=0.7.1 | Safe XML parsing for LLM context providers |

### Test Dependencies (in pyproject.toml `[dependency-groups]`)

| Package | Version | Purpose |
|---------|---------|---------|
| pytest | >=9 | Core testing framework |
| ruff | >=0.15 | Fast linting and type checking |
| pytest-cov | >=7 | Coverage metrics collection |
| mutmut | >=3.9 | Mutation testing for code quality gates |
| bandit | 1.9.4 | Security static analysis (SAST) |
| pre-commit | 4.7.0 | Pre-commit hooks validation |
| import-linter | >=2 | Import tree linting against layer boundaries |

## Summary

Agents-Fabric uses a **strictly layered architecture** with minimal cross-layer dependencies:
- **Orchestrator → Infrastructure**: Direct imports for CLI operations
- **Infrastructure → Application**: Implementations of port protocols
- **Application → Domain**: Pure protocol definitions
- **Domain → Orchestrator**: Only referenced (guard checks before tool access)

The key architectural decision is that the **domain layer exports only pure functions and constants**, enabling clean swapping of implementations. This aligns with the LangGraph pattern of defining the graph in one place while implementing ports elsewhere.
