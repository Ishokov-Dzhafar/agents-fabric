# System Architecture

This document describes the Agents-Fabric system architecture, following the layered design pattern with LangGraph as the orchestration engine.

## Overview

Agents-Fabric is a Python 3.12+ LangGraph-based factory system that coordinates AI agent stages (Product Owner, QA, Developer, Reviewer) through a resumable CLI interface. The system manages concurrent development work using multiple threads, each checkpointed in SQLite for resume capability.

### Core Architecture Principles

1. **Layered Separation** — Domain logic, business orchestration, and infrastructure concerns are strictly separated
2. **Port Pattern** — Interfaces define communication contracts between layers; implementations live in infrastructure
3. **Resumable Execution** — All state is checkpointed; failure points enable seamless recovery
4. **Fail-Closed Security** — Guardrails validate all external interactions before allowing execution

## Layered Architecture

```mermaid
flowchart LR
    subgraph "Presentation Layer (CLI)"
        CLI["python -m orchestrator<br/>start|resume|retry|status"] -->|initiate| ENTRY[Entry Point]
    end
    
    subgraph "Orchestrator Layer"
        ENTRY --> GRAPH[LangGraph Graph Instance]
        GRAPH -.-> PORTS[Ports Interface Layer]
        GRAPH -.-> STATE[State Management]
    end
    
    subgraph "Infrastructure Layer"
        PORTS -->|implementations| BOOTSTRAP[bootstrap.py<br/>Wiring & Configuration]
        BOOTSTRAP --> LLM[LLM Adapters:<br/>- Claude<br/>- Codex (Anthropic)<br/>- OpenAI-based]
        BOOTSTRAP --> LOCAL_PORTS[Local Ports<br/>File/Container Ops]
        BOOTSTRAP --> PROCESS[Process Manager<br/>Timeouts & Signals]
    end
    
    subgraph "Application Layer"
        GRAPH -.->|business logic| AGENT[Agent Stage Logic<br/>PO/QA/Developer/Reviewer]
        GRAPH -.->|define contract| PORTS["Ports Protocol"]
        GRAPH -.->|state schema| STATE["State Schema"]
    end
    
    subgraph "Domain Layer"
        STATE -.->|path rules| PATH_RULES[path_rules.py<br/>File system guards]
        STATE -.->|guard checks| GUARDS[guards.py<br/>Git/GH command validation]
    end
    
    CLI --> ENTRY
    GRAPH --> PORTS
    PORTS --> BOOTSTRAP
    BOTSTRAP --> LLM
```

## Stage Orchestration Model

### LangGraph Graph Structure

The core orchestration logic lives in `application/graph.py`. The graph is a StateGraph that manages agent interactions through state transitions.

#### Key Concepts

- **Nodes** — Individual processing stages (e.g., `po_spec`, `developer`, `reviewer`)
- **Edges** — Directed flow between nodes determining execution order
- **State** — Shared context across the entire graph run
- **Gate** — Interactive checkpoint requiring human decision before proceeding

### State Schema (`application/state.py`)

```mermaid
flowchart LR
    subgraph "Initial State Keys"
        A[project] -->|file path| B[project dir]
        C[feature] --> D[feature slug]
        E[request] --> F[initial text]
    end
    
    subgraph "Orchestration State"
        G[attempts] --> H[num retry attempts per stage]
        I[next] --> J[current stage pending]
        K[status] --> L[running/paused/failed/merged]
    end
    
    subgraph "Agent Interaction State"
        M[reply_format] --> N[instruction format for agent]
        O[comment] --> P[reviewer comments]
        Q[reject_comment] --> R[suppression message]
    end
    
    subgraph "Mutation Tracking"
        S[equivalent] --> T[mutants covered by tests]
        U[equivalent_mutants] --> V[failing mutants]
        W[mutation_score] --> X[covariance metric]
    end
    
    subgraph "Checkpoint State"
        Y[snapshot_po_spec] --> Z[PO state before spec writing]
        AA[snapshot_po_tasks] --> AB[PO state after task planning]
        AC[snapshot_reviewer] --> AD[Reviewer state snapshot]
    end
    
    GRAPH_STATE --> A & C & G & I & K & M & O & Q & S & T & U & W & Y & AA & AC & AD

    B -.-> E
    D -.-> F
    Z -.-> J
    T -.-> V
```

### Graph Nodes and States

#### Entry Points

- `check_branch` — Determines if project is on default branch; asks to switch if needed
- `gate_base` — Interactive gateway for branching decisions (base vs main)

#### Product Owner Stage

- `po_spec` — Asks clarifying questions; validates spec files
- `questions` — Handles round-of-question escalation
- `po_tasks` — Plans tasks from the specification
- `next_task` — Branches off and queues task tests

#### QA Stage

- `qa_tests` — Runs new tests on the current branch
- `mutation` — Mutation testing on developer's code changes
- `qa_mutation` — QA evaluation of mutation coverage results

#### Developer Stage

- `developer` — Executes code on current branch
- Escalation points: `dispute`, `dependency`, `attempts_exhausted`

#### Reviewer Stage

- `reviewer` — Reviews developer code with mutation score context
- `gate_equivalent` — Approves/rejects equivalent mutants (QA task)

#### Push and Merge

- `open_pr` — Creates the pull request with attached task info
- `wait_merge` — Waits for CI or user action on PR; handles failures/escalation
- `acceptance` / `after_acceptance` — Final acceptance gates with defect discovery

### Edge Routing Logic

```mermaid
flowchart TD
    START -->|check_branch| CBR[check_branch]
    CBR -->|on_default| PO_S[po_spec]
    CBR -->|not default| GATE_B[gate_base]
    
    PO_S -->|questions limit exceeded| ESC_1[escalate]
    PO_S -->|valid questions| QUES[questions]
    PO_S -->|spec complete| GATE_SPEC[gate_spec]
    QUES -->|answer accepted| PO_T[po_tasks]
    QUES -->|answer rejected| PO_S
    
    GATE_SPEC -->|accept| PO_T
    GATE_SPEC -->|rework| PO_S
    
    PO_T -->|tasks merged| NEXT[Tasks branch]
    PO_T -->|escalate| ESC_2[escalate]
    
    NEXT --> QASTESTS[qa_tests]
    QASTESTS -->|green tests| CHECK_CODE[check_code]
    QASTESTS -->|already green| ACCEPT[acceptance]
    QASTASTS -->|red tests| ATTEMPT_QA[attempts]
    
    ATTEMPT_QA --> QASTESTS
    
    GATE_SPEC -->|next_task| DEV[developer]
    DEV -->|attempts limit| ESC_3[escalate]
    DEV -->|first attempt| MUTATION[mutation]
    DEV -->|rework| DEV_RE2ND[developer retry]
    
    MUTATION --> QA_MUT_QA[qa_mutation]
    QA_MUT_QA -->|equiv. accepted| REV[reviewer]
    QA_MUT_QA -->|equiv. rejected| DEV
    
    DEV_RE2ND --> ATTEMPT_DEV[attempts]
    ATTEMPT_DEV --> QASTESTS
    
    REV --> GATE_REV[gate_review]
    GATE_REV -->|blocking issue| DEV
    GATE_REV --> ACCEPT
    
    ACCEPT --> GATE_ACCEPT[gate_acceptance]
    GATE_ACCEPT -->|accept| WAIT_PR[wait_merge]
    GATE_ACCEPT -->|defects found| NEXT_TASK[next_task]
    
    GATE_SPEC -->|rework| PO_S
```

## Request Lifecycle

### Start a New Thread

```mermaid
sequenceDiagram
    participant User as User
    participant CLI as orchestrator CLI
    participant Graph as LangGraph
    participant Port as Ports Layer
    
    User->&gt;CLI: python -m orchestrator start <project> <feature> "<request>"
    CLI-->>CLI: Validate args, check guardrails
    CLI-&gt;Graph: build_graph(ports, saver)
    Graph-->>CLI: Compiled graph with StateGraph
    CLI-&gt;Graph: execute(state={project, feature, request})
    Note over Graph: Agent stages process sequentially
    Note over Port: Agent calls implement via ports (LLM, file ops)
```

### Resume/Retry Flow

```mermaid
flowchart TB
    User -->|python -m orchestrator resume <thread>| CLI
    CLI --|get_state config| GRAPH
    GRAPH -.->|state values| STATE_VALS
    
    state --> WAITING_PROVIDER{Status?}
    WAITING_PROVIDER--|WAITING_PROVIDER | PORT_SELECT{Provider choice needed?}
    WAITING_PROVIDER--|not waiting | NEXT_STG{Stage reached?}
    
    PORT_SELECT --|yes, provider chosen| RESUME_AGENT
    PORT_SELECT --|no | USER_CHOICE
    
    NEXT_STG--|not yet reached | RESUME_NODE
    NEXT_STG--|reached but no interrupt | REPLAY_NODE
    
    RESUME_AGENT &gt;-> AGENT_RUN{Node execution}
    RESUME_NODE &gt;-> AGENT_RUN
    
    NOTE OVER AGENT_RUN: Execute pending node or replay
    AGENT_RUN --|successful complete| DONE[complete]
    AGENT_RUN -&gt; ESCALATE{Escalation?}
    ESCALATE--|yes, at limit | REPLAY_NODE
    ESCALATE--|no escalation issue | REPLAY_NODE
```

### Failure Escalation Path

```mermaid
flowchart TD
    NODE[node] -->|fails| LIMIT[check node's attempt count]
    LIMIT -->|attempts >= LIMIT | ESC[escalate to next stage]
    LIMIT -->|first failure or below | NODE_REPLAY[retry same node]
    
    ESC --> GATE_GATE[raise gate interrupt]
    NODE_REPLAY --> NODE_REPLAY
    
    NOTE over GATE_GATE: Human must choose accept/rework
    NOTE over ESCALATE: Thread continues at pending stage
```

## Request Flow Sequence

### Complete Development Cycle

```mermaid
flowchart TB
    subgraph "Initial Input"
        A[User provides request text] -->|file path + feature name| B
    end
    
    subgraph "PO Specification"
        B --> C[ask clarifying questions]
        C --> D{question limit?}
        D-->|yes| E[escalate]
        D-->|no| F[write spec file]
    end
    
    subgraph "Task Planning"
        F --> G[plan tasks from spec]
        G --> H{tasks complete?}
        H--|yes| I(branch off)
        H--|no| J[next task available?]
        I --> K[commit spec + tasks]
        J --> L[mutate code]
    end
    
    subgraph "QA Tests"
        L --> M[test new tests]
        M --> N{tests green?}
        N--|yes| O[start developer)
        N--|no, already green| K
        N--|red| P[mute mutation test]
    end
    
    subgraph "Code Development"
        K --> Q[developer writes code]
        Q --> R{verify?}
        R--|pass| S[start reviewer]
        R--|fail| T[mutate developer code]
    end
    
    subgraph "Mutation Testing"
        P --> U[test mutations)
        U --> V{equiv. accepted?)
        V--|yes| W[continue to mutation testing
        V--|no| S
        I --> Z[score &gt; threshold?}
        Z--|yes| X[next reviewer]
        Z-->T
        
    subgraph "Reviewer"
        W --> Y[review changes)
        Y --|blocking issue | T
        Y --|approve | AA[acceptance check]
    
    subgraph "Final Acceptance"
        X --> AA
        AA --> BB{passes all gates?}
        BB--|no defects found| DONE_ship[ship to main)
        BB--|defects found | I
        Z-->BB
    
    DONE_ship -- merge --> K
```

## Key Data Structures

### AgentState Schema

The LangGraph State holds all orchestration context:

```python
# application/state.py - State class definition
@dataclass(frozen=True)
class State:
    project: str  # Full path to the feature's directory
    feature: str  # Short feature slug for logging
    request: str  # Initial user request text
    answers: list[dict]  # User answers to PO questions
    profile: RunProfile | None  # Selected LLM provider/client config
    
    attempts: dict[str, int]  # Retry attempt count per stage
    next_task: dict | None  # Next task context for branching
    
    status: str  # Current state: running/paused/failed/successful
    reason: str | None  # Human-readable explanation of pause/failure
    
    reply_format: str  # Format instruction for current agent
    
    comment: str | None  # Reviewer comments to forward
    
    rejected: list[str]  # Previously rejected files (for gates)
    
    equivalent: list[dict]  # Equivalent mutants found in mutation testing
    equivalent_mutants: list[dict]  # Mutants deemed non-equivalent
    mutation_score: float | None  # Mutation testing coverage score
    
    open_pr: str | None  # URL of pending PR (for wait_merge)
    
    merged: list[str]  # IDs of tasks already successfully merged
    skipped: list[dict]  # QA-skipped tests/tasks
    
    baseline: dict | None  # Tree before first node attempt
    snapshot_po_spec: dict | None  # PO state snapshot for retry
    
    interrupt_handlers: list  # Handlers triggered on interrupt (reviewer, etc.)
    
    def to_dict(self) -> dict:
        """Export as plain dictionary."""
        d = {
            'project': self.project,
            'feature': self.feature,
            'request': self.request,
            'status': self.status,
        }
        for key in ('attempts', 'answers', 'equivalent', 'merged',
                    'next_task', 'open_pr', 'snapshot_po_spec',
                    'rejected', 'skipped', 'comment'):
            if key not in d:
                d[key] = None
        return d
    
    @classmethod
    def from_dict(cls, data: dict) -> 'State':
        """Import from plain dictionary."""
        return cls(**data)  # type: ignore[no-unassigned-callable]
```

## Guardrails Implementation

### Path Guards (`domain/path_rules.py`)

```python
def stage_allows(stage: str, path: str) -> bool:
    """Whether a stage may modify a path. Returns False for forbidden paths."""
    
    # Developer may only change non-test files
    if stage == "developer":
        return not is_test_path(path) and not is_protected(path)
    
    # QA can only touch test-related files
    if stage in ("qa_tests", "qa_mutation"):
        return is_test_path(path)
    
    raise ValueError(f"unknown stage: {stage}")
```

### Git Command Guards (`domain/guards.py`)

```python
def check_command(cmd: list[str]) -> None:
    """Validate git/gh commands before execution."""
    
    # Must be text without NUL characters
    if not cmd or not all(isinstance(arg, str) and "\0" not in arg for arg in cmd):
        raise GuardError("command must be non-empty string without NUL")
    
    tool = cmd[0].rsplit("/", 1)[-1]
    if tool == "git":
        args = cmd[2:]  # Skip git and -C project
    
    # Reject forbidden options (--exec, --upload-pack, etc.)
    for arg in args:
        if arg.startswith(FORBIDDEN_OPTIONS):
            raise GuardError(f"option {arg} is not allowed")
```

## Integration Points

### Port Implementations (`infrastructure/`)

| Port | Implementation | Description |
|------|---------------|-------------|
| `run_agent` | CodexAgent, OpenAIChatAdapter | Execute AI agent tasks; return results with token counts |
| `check_sandbox` | docker.run() check | Verify test container is available and configured |
| `open_pr` | gh pr create --body | Create a pull request with task details and reviewers |
| `pr_status` | gh status check run get-requests | Query CI status for a PR (red/green/open) |
| `mutation_score` | mutate-metrics compute | Calculate mutation coverage from test suite results |
| `branch_diff` | git diff HEAD --name-only -- /base  | Compute file differences between branches |

## Security Considerations

### Fail-Closed Defaults

- All external tool calls (git, gh, LLM APIs) are validated against guardrails first
- Command parsing checks for forbidden flags before execution
- No sensitive credentials stored in code; all from environment or CLI args
- Model lists enforced via qualification records; runtime enforcement by `check_cli_admission()`

### Log Confidentiality

```python
def logs.event(log: logging.Logger, event_name: str, **fields) -> None:
    """Append event to debug log with proper escaping."""
    # Never log sensitive environment variables or secret tokens
    fields = {k: v for k, v in fields.items() if k not in ('api_key', 'secret')}
```

## Performance Characteristics

- **Startup**: O(n) where n is the number of port instantiations
- **Checkpoint overhead**: Minimal; SQLite INSERT ~0.5ms per checkpoint
- **Mutation testing**: Worst case O(m·n) where m is mutants, n is test suite size
