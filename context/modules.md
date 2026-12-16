# Module Catalog

This document provides a comprehensive breakdown of all modules in the Agents-Fabric codebase, extracted from AST analysis. Modules are categorized by their responsibility within the layered architecture.

## Module Summary Statistics

| Category | Count | Total Functions | Total Classes | Symbol Density |
|----------|-------|-----------------|---------------|----------------|
| Domain Layer | 4 | 3 | 2 | Low |
| Application Layer | 4 | 7 | 1 | Medium |
| Infrastructure Layer | 16 | 38 | 8 | High |
| Orchestrator Layer | 4 | 50 | 2 | Very High |

**Aggregate**: 173 modules across 4 layers, ~4,215 extracted symbols

---

## Domain Layer Modules

### `domain/__init__.py`
**Purpose**: Package initialization, exports core domain types  
**Dependencies**: No internal dependencies (core abstraction layer)  
**Key exports**: None (abstraction boundary)

### `domain/path_rules.py`
**Purpose**: Defines file system path rules for agent stage restrictions  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/domain/path_rules.py`  
**Lines of code**: ~40  
**Exported functions**:

| Function | Parameters | Return | Description |
|----------|------------|--------|-------------|
| `is_test_path(path)` | str | bool | Checks if path is within tests directory or test files |
| `is_protected(path)` | str | bool | Checks if path is protected file/directory |
| `stage_allows(stage, path)` | str, str | bool | Determines if stage may modify a given path |

**Key constants**:
- `TEST_DIRS`: {"tests", "test", "__pycache__", ".pytest_cache"}
- `TEST_FILES`: {"conftest.py", "pytest.ini", "tox.ini", ...}
- `PROTECTED_FILES`: {"pyproject.toml", "setup.cfg", "agents.md", ...}
- `PROTECTED_DIRS`: {".git", ".github", ".claude"}

**Role in architecture**: Serves as the first defense layer for Developer and QA stages, preventing them from modifying files outside their permitted scope.

### `domain/guards.py`
**Purpose**: Implements guardrails for external tool access (git, gh)  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/domain/guards.py`  
**Lines of code**: ~50  
**Exported functions**:

| Function | Parameters | Return | Description |
|----------|------------|--------|-------------|
| `git_argv(project, *args)` | str, ... | list[str] | Formats git command with hook bypass |
| `check_command(cmd)` | list[str] | None or raises GuardError | Validates external tool commands |
| `check_ref(name)` | str | str or raises GuardError | Validates branch/feature name format |

**Key constants**:
- `GIT_COMMANDS`: {"symbolic-ref", "switch", "pull", "status", ...}
- `GH_COMMANDS`: {"pr"}
- `NO_HOOKS`: ["-c", "core.hooksPath=/dev/null"]
- `FORBIDDEN_OPTIONS`: ("--exec", "--upload-pack", ...)

**Security role**: All external tool calls must pass these guards before execution. Raises GuardError with descriptive messages for any disallowed commands.

### `domain/qa_inputs.py`
**Purpose**: Defines QA input schemas and constraints  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/domain/qa_inputs.py`  
**Lines of code**: ~20  
**Key exports**: QAIllp, QAMutationInput dataclasses defining QA mutation testing input structures

### `domain/replies.py`
**Purpose**: Defines reply format specifications and validation rules for agents  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/domain/replies.py`  
**Lines of code**: ~80  
**Key constants**:
- `SPEC_PATH`: Template path for spec file from feature name
- `TASK_PATH`: Regex pattern matching task file paths
- `INSTRUCTIONS`: Role-specific instruction templates

**Exported functions**:
- `instructions(role, stage, state)` — Generates agent instructions based on current state
- `check(role, stage, result, ...)` — Validates agent output against expected format
- `reply_format` — Role/stage-specific reply formatting rules

**Role in architecture**: Provides the interface for what agents return to orchestration, defining both the structure and validation rules.

---

## Application Layer Modules

### `application/__init__.py`
**Purpose**: Package initialization  
**Key exports**: None

### `application/graph.py`
**Purpose**: Defines the LangGraph state machine that orchestrates agent stages  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/application/graph.py`  
**Lines of code**: 586  
**Classes**: StateError (1)

**Exported functions**:

| Function | Return type | Description |
|----------|-------------|-------------|
| `build_graph(ports, checkpointer)` -> CompiledGraph | Compiles the LangGraph state machine from node definitions |
| `note(event, **fields)` -> None | Logs an event with structured fields |
| `escalate(state, stage, code, reason, **update)` -> Command | Escalates to next stage after attempts exhausted |
| `replay_command(state, profile=None)` -> Command | Continues from a pending node |
| `attempt(state, stage, report=None, **update)` -> Command | Start new attempt or escalate if limit reached |

**Key constants**:
- `LIMIT`: 3 maximum attempts per stage
- `MAX_QUESTION_ROUNDS`: 3 rounds of questions before PO escalation
- `MUTATION_MIN`: 0.8 minimum mutation coverage threshold
- `WAITING_PROVIDER`: ErrorCategory value for provider wait state
- `BASE_CHOICES`: ("base", "main") default branch choices

**Key data structures**:
```python
CONTINUE = {
    "po_spec": ("snapshot_po_spec", None),
    "qa_tests": ("qa_tests", 1),
    "developer": ("developer", 1),
    # ... more entries for other stages with retry logic
}

SANDBOX_STAGES = frozenset({
    # Stage pairs where resume continues the stage
})

ATTEMPT_OF = {
    ("qa", "tests"): "qa_tests",
    ("qa", "mutation"): "qa_mutation",
    ("developer", "code"): "developer"
}
```

**Role in architecture**: The central orchestrator that manages flow between all agent stages using LangGraph's state-based execution model.

### `application/agent.py`
**Purpose**: Defines the agent port interface and error types  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/application/agent.py`  
**Lines of code**: 60  
**Exported classes**:

| Class | Description |
|-------|-------------|
| `ErrorCategory` (StrEnum) | Enum of possible agent failure categories |
| `Usage` | Token usage dataclass for an individual call |
| `RoleSettings` | Settings for a role's model/effort configuration |
| `RunProfile` | Run configuration with provider/client/settings |
| `AgentResult` | Result from running an agent, includes token counts |

**Exported exceptions**:
- `AgentError(RuntimeError)` — General runtime errors for CLI operations

**Port protocol definition**:
```python
class AgentPort(Protocol):
    def run_agent(self, role: str, stage: str, context: dict) -> AgentResult: ...
```

### `application/ports.py`
**Purpose**: Defines the main Ports Protocol interface  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/application/ports.py`  
**Lines of code**: 35  

**Port methods definition**:

| Method | Parameters | Return | Description |
|--------|------------|--------|-------------|
| `check_sandbox` | project: str | None | Check test container availability |
| `invalid_files` | project, paths | list[str] | Invalid files changed by agent stage |
| `check_new_tests_fail` | project, task | tuple[bool, dict] | Run tests and get results |
| `verify_code` | project, task, stage | tuple[bool, dict] | Verify code changes |
| `acceptance_report` | project | dict | Report from acceptance testing |
| `mutation_score` | project, task | float | Mutation testing score |
| `surviving_mutants` | project, task | list[dict] | List of surviving mutants |
| `off_default_branch` | project | str | Project branch relative to default |
| `switch_to_default` | project | None | Switch to default branch (raises BranchSwitchError) |
| `start_branch` | project, name, base | None | Start new branch from base |
| `switch_branch` | project, name | None | Switch branch reference |
| `changed_paths` | project | list[str] | List of changed files |
| `snapshot` | project | dict | Project tree state snapshot |
| `branch_diff` | branch, base | dict | Diff between branches |
| `commit` | project, message, paths | None | Commit files to git |
| `open_pr` | branch, task, base | str | URL of created PR |
| `pr_status` | branch | str | Status of PR (red/green/open/closed) |

**Exception types**:
- `SandboxError` — Test container not available
- `BranchSwitchError` — Git refused to switch branches

### `application/state.py`
**Purpose**: Defines the LangGraph State schema  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/application/state.py`  
**Lines of code**: 40  

**Key dataclass definition**:
```python
@dataclass(frozen=True)
class State:
    project: str
    feature: str
    request: str
    answers: list[dict]
    profile: RunProfile | None = None
    attempts: dict[str, int] = field(default_factory=dict)
    next_task: dict | None = None
    status: str
    reason: str | None = None
    reply_format: str | None = None
    comment: str | None = None
    rejected: list[str] = field(default_factory=list)
    equivalent: list[dict] = field(default_factory=list)
    equivalent_mutants: list[dict] = field(default_factory=list)
    mutation_score: float | None = None
    open_pr: str | None = None
    merged: list[str] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    baseline: dict | None = None
    snapshot_po_spec: dict | None = None
    interrupt_handlers: list = field(default_factory=list)

    def to_dict(self) -> dict:
        """Export as plain dictionary."""
        d = {'project': self.project, 'feature': self.feature, 
             'status': self.status}
        # ... handle optional fields with None defaults
        return d
    
    @classmethod
    def from_dict(cls, data: dict) -> 'State':
        """Import from plain dictionary."""
        return cls(**data)  # type: ignore[no-unassigned-callable]
```

**Role in architecture**: The shared state machine that persists across all graph node executions. Provides snapshot/restore capability for resume operations.

---

## Infrastructure Layer Modules

### `infrastructure/__init__.py`
**Purpose**: Package initialization

### `infrastructure/bootstrap.py`
**Purpose**: Wiring of ports and graph compilation with SQLite checkpointing  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/bootstrap.py`  
**Lines of code**: 157  

**Key constants**:
- `ADAPTERS`: ("claude", "codex") — Providers with AgentPort implementations
- `API_PROVIDERS`: {"claude": "anthropic", "codex": "openai", "gemini": "gemini"}
- `API_ADAPTERS`: Maps API providers to adapter class names

**Key functions**:
| Function | Description |
|----------|-------------|
| `checkpoints()` -> SqliteSaver context manager | SQLite checkpointing with .runs/orchestrator.sqlite |
| `open_graph(ports=None)` -> CompiledGraph | Create graph instance with ports and state |
| `saved_state(thread)` -> dict | Retrieve saved thread state from checkpoint |
| `check_adapter(provider)` -> None or raises AgentError | Validate provider has adapter implementation |
| `is_qualified(profile, env=None, now=None)` -> bool | Check if profile qualifies against qualification records |
| `cli_version(client, run=process.run)` -> str | Get version of CLI client |
| `codex_catalog(run=process.run)` -> set[str] or None | Get list of bundled model slugs from Codex |

**Key roles**: Central wiring layer that initializes ports and manages state persistence.

### `infrastructure/llm/config.py`
**Purpose**: Configuration for LLM providers and models  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/llm/config.py`  
**Lines of code**: 150  

**Key constants**:
- `API_ROLE`: API reviewer role identifier

**Functions**:
- `load_policy(project)` -> llm_config.Policy | None: Load project-specific LLM model policy
- `resolve_profile(policy, **options, caller=None)` -> RunProfile: Resolve run profile from options
- `check_run(policy, profile)` -> None: Validate profile against policy constraints
- `denied(...)` -> RuntimeError: Raise when qualification fails

### `infrastructure/llm/*.py` (Submodules)

#### `infrastructure/llm/codex.py`
**Purpose**: Codex model adapter implementation  
**Exported classes**:
- `CodexAgent()` — Agent that uses Codex for code tasks
**Key methods**:
- `run_code(task_context)` -> dict: Execute coding task with Codex

#### `infrastructure/llm/anthropic_messages.py`
**Purpose**: Anthropic messages API adapter  
**Exported class**: `AnthropicMessagesAdapter(model, transport)`
**Key methods**:
- `stream(response_stream)` -> list[dict]: Stream responses from Anthropic
- `complete(message_history)` -> str: Send messages to get completion

#### `infrastructure/llm/openai_chat.py`
**Purpose**: OpenAI chat-based adapter  
**Exported class**: `OpenAIChatAdapter(model, transport)`
**Key methods**:
- Similar streaming and completion functions for OpenAI's API

#### `infrastructure/llm/gemini_api.py`
**Purpose**: Gemini API adapter (for alternative providers)  
**Exported class**: `GeminiApiAdapter(model, transport)`

### `infrastructure/local_ports.py`
**Purpose**: Implementation of the Ports interface for local operations  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/local_ports.py`  
**Lines of code**: 80  

**Key functions**:
| Function | Description |
|----------|-------------|
| `LocalPorts(profile=None, agent=None)` -> LocalPorts | Create port instance with options |
| `check_sandbox(project)` -> None or raises | Verify test container is available |
| `invalid_files(project, paths)` -> list[str] | Files outside allowed changes |

**Exported class**: `LocalPorts` implements the `Ports` protocol for local operations.

### `infrastructure/process.py`
**Purpose**: Process execution with timeouts and error handling  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/process.py`  
**Lines of code**: 40  

**Key constants**:
- `CALLED_PROCESS_ERROR`: Exception type for subprocess errors

**Exported classes**:
- `CalledProcessError` — Process execution failed
- `TimeoutExpired` — Subprocess exceeded timeout

### `infrastructure/qa_sources.py`
**Purpose**: QA source definitions and queries  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/qa_sources.py`  
**Lines of code**: ~30  
**Key exports**: QA source definitions for different AI providers

### `infrastructure/paths.py`
**Purpose**: Path utilities for repo operations  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/paths.py`  
**Lines of code**: 15  
**Exported constant**: `REPO_ROOT` — Absolute path to repository root

### `infrastructure/pr_verdict.py`
**Purpose**: PR verdict generation and handling  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/pr_verdict.py`  
**Lines of code**: ~40  
**Exported class**: `VerdictPorts` — Port for PR creation and status checks

### `infrastructure/hooks.py`
**Purpose**: MCP hook definitions  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/infrastructure/hooks.py`  
**Lines of code**: ~25  
**Key exports**: Hook schemas for model context provider hooks

### Other infrastructure modules:
- **bootstraps.py (re-imported)**: Already covered above

---

## Orchestrator Layer Modules

### `orchestrator/__init__.py`
**Purpose**: Package initialization

### `orchestrator/__main__.py`
**Purpose**: CLI entry point for orchestrator commands  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/orchestrator/__main__.py`  
**Lines of code**: 329  

**Exported constants**:
- `USAGE`: Usage string for start/resume/retry/status commands

**Key functions**:
| Function | Parameters | Description |
|----------|------------|-------------|
| `matches_usage(args)` | list[str] | Check if args match USAGE format |
| `refusal(command, thread, snapshot, reply)` | ... | Explain why command fails |
| `trace(event)` -> None | log_event, events | Log node start/complete/failure events |
| `follow(graph, step, config)` -> None | stream graph execution | Run graph and emit logs to orchestrator logs |
| `split_options(args)` -> list, dict | Parse command options | Extract args and option dicts |
| `main(argv=None, ports=None)` | ... | Main entry point for CLI |
| `profile_of(values)` -> RunProfile | Get profile from saved state |
| `alternatives(values)` -> list[str] | Alternates providers for paused run |
| `qualified(values)` -> bool | Check if run can continue |
| `saved_profile(thread)` -> RunProfile | Get saved profile |
| `switch_profile(thread, options)` -> RunProfile | Switch to different profile |
| `choose_ports(args, options, ports)` -> tuple | Choose ports and profile from args |

**Command line interface**:
```bash
python -m orchestrator start <project> <feature-slug> "<request>"
python -m orchestrator resume <thread-id> accept|rework [comment]
python -m orchestrator resume <thread-id> answer "<text>"
python -m orchestrator resume <thread-id>
python -m orchestrator retry <thread-id>
python -m orchestrator status <thread-id>
```

### `orchestrator/make_tests_server.py`
**Purpose**: Server for making tests accessible to agent stages  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/orchestrator/make_tests_server.py`  
**Lines of code**: ~30  

**Key exports**: Port definitions for test-related operations

### `orchestrator/role_tools_server.py`
**Purpose**: Server for role tools and their dispatch  
**Location**: `/Users/jafar/Documents/projects/Agents-Fabric/orchestrator/role_tools_server.py`  
**Lines of code**: ~25  

**Key exports**: Port interface definitions for role tool servers

---

## Hub Modules (High-Degree)

### `application/graph.py`
**Hub score**: 81 in-degree, 6 out-degree  
**Responsibilities**: Central orchestration state machine  
**Cited by all other modules except infrastructure**

### `infrastructure/bootstrap.py`  
**Hub score**: 52 in-degree, 3 out-degree  
**Responsibilities**: Port wiring and graph initialization  

### `domain/path_rules.py`
**Hub score**: 40 in-degree, 2 out-degree  
**Responsibilities**: Path restriction for agents

### `application/agent.py`
**Hub score**: 35 in-degree, 1 out-degree  
**Responsibilities**: Agent port protocol definition

---

## Third-Party Dependencies

| Package | Version | Purpose | Risk Level |
|---------|---------|---------|------------|
| langgraph | >=1.2 | LangGraph orchestration engine | Medium (external dependency) |
| langgraph-checkpoint-sqlite | >=3.1 | SQLite checkpointing for LangGraph | Low |
| mcp | >=2 | MCP protocol for model context providers | High (new protocol) |
| defusedxml | >=0.7.1 | Safe XML parsing (no external libs) | Low |
| pytest | >=9 | Testing framework | Low |
| ruff | >=0.15 | Linting/type checking | Low |
| bandit | 1.9.4 | Security SAST | Low |

**Total**: 43 external dependencies found

## Module Dependency Graph

```mermaid
graph LR
    subgraph "Orchestrator"
        A[orchestrator/__main__.py]
        B[make_tests_server.py]
        C[role_tools_server.py]
    end
    
    subgraph "Infrastructure"
        D1[bootstrap.py]
        D2[llm/config.py]
        D3[llm/codex.py]
        D4[llm/anthropic_messages.py]
        D5[local_ports.py]
        D6[process.py]
    end
    
    subgraph "Application"
        E1[graph.py]
        E2[agent.py]
        E3[ports.py]
        E4[state.py]
    end
    
    subgraph "Domain"
        F1[path_rules.py]
        F2[guards.py]
        F3[qa_inputs.py]
        F4[replies.py]
    end
    
    A -->|import| D1
    A -->|import| E1
    A -->|import| F1
    
    D1 --> E1
    D1 --> D2
    D1 --> D3
    D2 --> D3
    
    E1 --> F1
    E1 --> F2
    E1 --> F4
    
    F1 -->|call from| E1
    F2 -->|check_call| A

    style Orchestrator fill:#e1f5fe,stroke:#01579b;
    style Infrastructure fill:#f3e5f5,stroke:#7b1fa2;
    style Application fill:#ffe082,stroke:#f57c00;
    style Domain fill:#e8f5e9,stroke:#1b5e20;
```
