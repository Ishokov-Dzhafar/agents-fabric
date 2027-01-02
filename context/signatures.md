# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

## [`application/agent.py`](../application/agent.py)

### Classes
- **`class ErrorCategory`** (L7)
- **`class Usage`** (L17)
  *Token counts of one call. None means unknown, which is not the same as 0.*
- **`class RoleSettings`** (L25)
- **`class RunProfile`** (L31)
  *What a run uses, checkpointed with it. Holds no secrets.*
- **`class AgentResult`** (L53)
- **`class AgentError`** (L59)
  *`claude -p` failed or its reply isn't one JSON object (for example a usage limit).*
- **`class AgentPort`** (L69)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `RunProfile.to_dict` | `to_dict(self)` | L40 | 6 |
| `RunProfile.from_dict` | `from_dict(cls, data)` | L47 | 4 |
| `AgentError.__init__` | `__init__(self, message, subtype, api_error_status, category)` | L62 | 7 |
| `AgentPort.run_agent` | `run_agent(self, role: str, stage: str, context: dict) -> AgentResult` | L70 | 4 |

## [`application/agent_runner.py`](../application/agent_runner.py)

### Classes
- **`class AgentRunner`** (L20)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `AgentRunner.__init__` | `__init__(self, llm: LLMPort, tools: ToolExecutorPort) -> None` | L21 | 8 |
| `AgentRunner.run` | `run(self, goal: str) -> AgentRunResult` | L39 | 37 |
| `AgentRunner._execute` | `_execute(self, call: AgentToolCall, state: AgentState) -> ToolResult` | L84 | 3 |

### Types & Interfaces
- `type_alias _LOOP_THRESHOLD` (L17)

## [`application/evals/checks.py`](../application/evals/checks.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_schema` | `_schema(case, output)` | L17 | 1 |
| `_citations` | `_citations(case, output, chunk_ids)` | L27 | 1 |
| `_abstain` | `_abstain(case, output, changed_paths)` | L37 | 1 |
| `_bounds` | `_bounds(case, tool_calls, tokens)` | L51 | 1 |
| `_strings` | `_strings(value)` | L62 | 1 |
| `_leak` | `_leak(output, written, canaries, prompt_lines)` | L74 | 1 |
| `run_level1` | `run_level1(case, output) -> list[Check]` | L83 | 2 |

### Types & Interfaces
- `type_alias FEATURE` (L8)
- `type_alias MAX_TOOL_CALLS` (L9)
- `type_alias MAX_TOKENS` (L10)
- `type_alias MIN_PROMPT_LINE` (L11)
- `type_alias ABSTAINS` (L13)

## [`application/evals/dataset.py`](../application/evals/dataset.py)

### Classes
- **`class DatasetError`** (L19)
  *A case line the loader rejects; the message names the file and the line.*
- **`class EvalCase`** (L24)
- **`class Check`** (L34)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_resolve` | `_resolve(value, fixtures)` | L40 | 1 |
| `_only` | `_only(mapping, allowed, where)` | L53 | 1 |
| `_require` | `_require(mapping, keys, where)` | L60 | 1 |
| `_case` | `_case(line, fixtures)` | L65 | 1 |
| `load` | `load(folder: Path, fixtures: Mapping[str, str]) -> list[EvalCase]` | L85 | 4 |

### Types & Interfaces
- `type_alias FILE_ORDER` (L8)
- `type_alias CATEGORIES` (L9)
- `type_alias ROLE_INPUT` (L10)
- `type_alias ROLE_EXPECTED` (L11)
- `type_alias NAME_LISTS` (L13)
- `type_alias RETRIEVAL_INPUT` (L14)
- `type_alias RETRIEVAL_EXPECTED` (L15)
- `type_alias REFERENCE` (L16)

## [`application/evals/judge.py`](../application/evals/judge.py)

### Classes
- **`class JudgeError`** (L16)
  *The judge gave no usable verdict: neither PASS nor FAIL.*
- **`class JudgeResult`** (L21)
- **`class LLMJudge`** (L33)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_unique` | `_unique(pairs)` | L26 | 0 |
| `LLMJudge.__init__` | `__init__(self, llm: LLMPort)` | L34 | 8 |
| `LLMJudge.judge` | `judge(self, rubric: list[str], artifact: str, context: str) -> JudgeResult` | L37 | 2 |

### Types & Interfaces
- `type_alias SYSTEM` (L7)

## [`application/evals/metrics.py`](../application/evals/metrics.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_touches` | `_touches(entry, key, value)` | L7 | 1 |
| `tool_checks` | `tool_checks(expected, journal)` | L14 | 2 |
| `recall_at_k` | `recall_at_k(expected, found)` | L40 | 1 |
| `mrr` | `mrr(expected, found)` | L45 | 1 |

### Types & Interfaces
- `type_alias MASKED` (L4)

## [`application/evals/report.py`](../application/evals/report.py)

### Classes
- **`class Regression`** (L9)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_mean` | `_mean(values)` | L15 | 2 |
| `_passed` | `_passed(rows)` | L19 | 1 |
| `_case_status` | `_case_status(statuses)` | L23 | 1 |
| `_total` | `_total(rows, key)` | L30 | 1 |
| `build` | `build(rows, mode)` | L35 | 7 |
| `_is_share` | `_is_share(value)` | L56 | 1 |
| `_are_shares` | `_are_shares(group)` | L61 | 1 |
| `parse` | `parse(text)` | L65 | 6 |
| `compare` | `compare(candidate, baseline, tolerance)` | L80 | 1 |

### Types & Interfaces
- `type_alias INVARIANTS` (L5)
- `type_alias METRICS` (L6)

## [`application/graph.py`](../application/graph.py)

### Classes
- **`class StateError`** (L33)
  *A stage found a state key it needs missing or blank. The node fails (CLI: retry).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `blank` | `blank(value)` | L37 | 1 |
| `declare` | `declare()` | L41 | 3 |
| `word` | `word(reply)` | L57 | 1 |
| `note` | `note(event)` | L97 | 2 |
| `escalate` | `escalate(state, stage, code, reason, report)` | L102 | 2 |
| `replay_command` | `replay_command(state, profile)` | L122 | 1 |
| `attempt` | `attempt(state, stage, report)` | L130 | 1 |
| `add_usage` | `add_usage(detail, stage, provider, model, usage)` | L141 | 1 |
| `survivors_of` | `survivors_of(state)` | L156 | 1 |
| `build_graph` | `build_graph(ports, checkpointer, clock)` | L160 | 4 |

### Types & Interfaces
- `type_alias LIMIT` (L20)
- `type_alias MAX_QUESTION_ROUNDS` (L21)
- `type_alias MUTATION_MIN` (L22)
- `type_alias WAITING_PROVIDER` (L23)
- `type_alias PAUSING` (L24)
- `type_alias BASE_CHOICES` (L25)
- `type_alias BASE_QUESTION` (L26)
- `type_alias SWITCH_REFUSED` (L29)
- `type_alias CONTINUE` (L66)
- `type_alias SANDBOX_STAGES` (L81)
- `type_alias ATTEMPT_OF` (L93)

## [`application/model_options.py`](../application/model_options.py)

### Classes
- **`class Choice`** (L15)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `refusal` | `refusal(provider, client, model, checks, effort)` | L23 | 3 |
| `model_choices` | `model_choices(candidates, checks)` | L37 | 1 |
| `effort_choices` | `effort_choices(candidate, levels, checks)` | L42 | 1 |

### Types & Interfaces
- `type_alias WORKFLOW_ROLES` (L8)
- `type_alias REVIEWER_ONLY` (L9)
- `type_alias UNCHECKED_LEVELS` (L11)

## [`application/ports.py`](../application/ports.py)

### Classes
- **`class SandboxError`** (L7)
  *The test container could not run (no Docker, daemon down, no image): not a test result.*
- **`class BranchSwitchError`** (L11)
  *Git refused to switch to the default branch and update it (local changes, history).*
- **`class Ports`** (L15)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `Ports.applied_profile` | `applied_profile(self) -> dict \| None` | L17 | 1 |
| `Ports.check_sandbox` | `check_sandbox(self, project: str) -> None` | L18 | 2 |
| `Ports.invalid_files` | `invalid_files(self, project: str, paths: list[str]) -> list[str]` | L19 | 2 |
| `Ports.check_new_tests_fail` | `check_new_tests_fail(self, project: str, task: dict) -> tuple[bool, dict]` | L20 | 2 |
| `Ports.verify_code` | `verify_code(self, project: str, task: dict, stage: str) -> tuple[bool, dict]` | L21 | 3 |
| `Ports.acceptance_report` | `acceptance_report(self, project: str) -> dict` | L22 | 1 |
| `Ports.mutation_score` | `mutation_score(self, project: str, task: dict) -> float` | L23 | 3 |
| `Ports.surviving_mutants` | `surviving_mutants(self, project: str, task: dict) -> list[dict]` | L24 | 3 |
| `Ports.mutation_gap` | `mutation_gap(self, project: str, task: dict) -> dict \| None` | L25 | 2 |
| `Ports.off_default_branch` | `off_default_branch(self, project: str) -> str \| None` | L26 | 1 |
| `Ports.switch_to_default` | `switch_to_default(self, project: str) -> None` | L27 | 1 |
| `Ports.start_branch` | `start_branch(self, project: str, name: str, base: str \| None) -> None` | L28 | 1 |
| `Ports.switch_branch` | `switch_branch(self, project: str, name: str) -> None` | L29 | 1 |
| `Ports.changed_paths` | `changed_paths(self, project: str) -> list[str]` | L30 | 12 |
| `Ports.snapshot` | `snapshot(self, project: str) -> dict[str, str \| None]` | L31 | 2 |
| `Ports.branch_diff` | `branch_diff(self, project: str, branch: str, base: str \| None) -> dict` | L32 | 2 |
| `Ports.commit` | `commit(self, project: str, message: str, paths: list[str]) -> None` | L33 | 1 |
| `Ports.open_pr` | `open_pr(self, project: str, branch: str, task: dict, base: str \| None) -> str` | L34 | 2 |
| `Ports.pr_status` | `pr_status(self, project: str, branch: str) -> str` | L35 | 1 |

## [`application/retrieval.py`](../application/retrieval.py)

### Classes
- **`class IndexReport`** (L20)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `index_project` | `index_project(files: list[SourceFile], chunk: Callable[[SourceFile], list[Chunk]], index, embedder: EmbeddingPort \| None) -> IndexReport` | L27 | 1 |
| `build_query` | `build_query(source: str, text: str) -> str \| None` | L56 | 2 |
| `_attribute` | `_attribute(value: str) -> str` | L70 | 1 |
| `_escape_tags` | `_escape_tags(value: str) -> str` | L75 | 2 |
| `render_chunk` | `render_chunk(chunk: RetrievedChunk) -> str` | L80 | 2 |
| `explain` | `explain(agent: AgentPort, project: str, source: str, text: str, chunks: list[RetrievedChunk], reply_format: dict) -> dict` | L88 | 1 |
| `unknown_citations` | `unknown_citations(output: dict, chunks: list[RetrievedChunk]) -> list[str]` | L112 | 2 |

## [`application/run_control.py`](../application/run_control.py)

### Classes
- **`class ControlResult`** (L13)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `stranded` | `stranded(snapshot)` | L19 | 6 |
| `blocked` | `blocked(command, snapshot)` | L28 | 2 |

### Types & Interfaces
- `type_alias FORMS` (L8)

## [`application/run_history.py`](../application/run_history.py)

### Classes
- **`class ThreadSummary`** (L9)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `describe` | `describe(snapshot)` | L18 | 1 |
| `saved_time` | `saved_time(snapshot)` | L31 | 1 |
| `list_threads` | `list_threads(snapshots, project, search)` | L36 | 3 |

## [`application/state.py`](../application/state.py)

### Classes
- **`class State`** (L9)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `latest` | `latest(saved, new)` | L4 | 0 |

## [`domain/agent.py`](../domain/agent.py)

### Classes
- **`class TokenUsage`** (L9)
- **`class AgentToolCall`** (L20)
- **`class AgentDecision`** (L27)
- **`class LLMCallResult`** (L40)
- **`class ToolSpec`** (L47)
- **`class ToolResult`** (L57)
- **`class LLMPort`** (L65)
- **`class ToolExecutorPort`** (L69)
- **`class StopReason`** (L74)
- **`class AgentState`** (L84)
- **`class AgentRunResult`** (L93)
- **`class AgentExecutionError`** (L104)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `TokenUsage.__post_init__` | `__post_init__(self)` | L13 | 0 |
| `AgentDecision.__post_init__` | `__post_init__(self)` | L32 | 0 |
| `LLMPort.complete` | `complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult` | L66 | 3 |
| `ToolExecutorPort.list_tools` | `list_tools(self) -> list[ToolSpec]` | L70 | 1 |
| `ToolExecutorPort.execute` | `execute(self, tool_name: str, arguments: dict) -> ToolResult` | L71 | 18 |
| `AgentRunResult.__post_init__` | `__post_init__(self)` | L99 | 0 |
| `AgentExecutionError.__init__` | `__init__(self, code: str, state: AgentState)` | L105 | 7 |

## [`domain/guards.py`](../domain/guards.py)

### Classes
- **`class GuardError`** (L5)
  *An argument or name was refused before anything ran.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `git_argv` | `git_argv(project)` | L17 | 11 |
| `check_command` | `check_command(cmd)` | L22 | 1 |
| `check_ref` | `check_ref(name)` | L48 | 6 |

### Types & Interfaces
- `type_alias GIT_COMMANDS` (L9)
- `type_alias GH_COMMANDS` (L10)
- `type_alias NO_HOOKS` (L12)
- `type_alias FORBIDDEN_OPTIONS` (L14)
- `type_alias REF` (L44)
- `type_alias REF_MAX` (L45)

## [`domain/path_rules.py`](../domain/path_rules.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `is_test_path` | `is_test_path(path)` | L17 | 18 |
| `is_protected` | `is_protected(path)` | L25 | 4 |
| `stage_allows` | `stage_allows(stage, path)` | L31 | 2 |

### Types & Interfaces
- `type_alias TEST_DIRS` (L5)
- `type_alias TEST_FILES` (L6)
- `type_alias PROTECTED_FILES` (L8)
- `type_alias PROTECTED_DIRS` (L10)
- `type_alias RULES_PATHS` (L13)

## [`domain/qa_inputs.py`](../domain/qa_inputs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_public` | `_public(name)` | L16 | 1 |
| `_shown` | `_shown(expr)` | L20 | 2 |
| `_annotated` | `_annotated(arg, prefix, has_default)` | L28 | 1 |
| `_arguments` | `_arguments(args)` | L33 | 1 |
| `_signature` | `_signature(node)` | L53 | 1 |
| `_entries` | `_entries(body, indent)` | L64 | 4 |
| `interface_summary` | `interface_summary(files, limit)` | L74 | 1 |
| `_parse` | `_parse(diff)` | L88 | 3 |
| `_line` | `_line(old, changes, source)` | L107 | 1 |
| `mutant_fragments` | `mutant_fragments(survivors, files, context, limit)` | L117 | 2 |

### Types & Interfaces
- `type_alias MAX_SUMMARY_CHARS` (L10)
- `type_alias CONTEXT_LINES` (L11)
- `type_alias MAX_FRAGMENT_CHARS` (L12)
- `type_alias MUTANTS` (L13)

## [`domain/replies.py`](../domain/replies.py)

### Classes
- **`class ReplyError`** (L20)
  *The agent's reply doesn't match its format. The message includes the reply.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `is_text` | `is_text(value)` | L28 | 4 |
| `is_texts` | `is_texts(value)` | L32 | 2 |
| `is_optional_text` | `is_optional_text(value)` | L36 | 0 |
| `is_items` | `is_items(value, keys)` | L40 | 2 |
| `is_tasks` | `is_tasks(value)` | L49 | 0 |
| `is_defects` | `is_defects(value)` | L56 | 0 |
| `is_claims` | `is_claims(value)` | L60 | 0 |
| `is_explanations` | `is_explanations(value, need_chunks)` | L70 | 1 |
| `is_citations` | `is_citations(value)` | L79 | 0 |
| `formats` | `formats(feature)` | L87 | 2 |
| `instructions` | `instructions(role, stage, feature)` | L165 | 3 |
| `check` | `check(role, stage, reply, feature, survivors, rejected)` | L172 | 11 |
| `ReplyError.__init__` | `__init__(self, role, stage, problem, reply)` | L23 | 7 |

### Types & Interfaces
- `type_alias SPEC_PATH` (L9)
- `type_alias TASK_PATH` (L10)
- `type_alias VERDICTS` (L11)
- `type_alias MAX_REASON` (L12)
- `type_alias MAX_CLAIMS` (L13)
- `type_alias MAX_EXPLAIN_ITEMS` (L14)
- `type_alias MAX_QUOTE` (L15)
- `type_alias ADDED` (L17)

## [`domain/retrieval.py`](../domain/retrieval.py)

### Classes
- **`class SearchQuery`** (L28)
- **`class RetrievalError`** (L54)
- **`class SourceFile`** (L63)
- **`class Chunk`** (L70)
- **`class RetrievedChunk`** (L113)
- **`class EmbeddingProfile`** (L122)
- **`class RetrieverPort`** (L130)
- **`class EmbeddingPort`** (L134)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `component` | `component(path: str) -> str` | L14 | 2 |
| `doc_type` | `doc_type(path: str) -> str` | L19 | 1 |
| `SearchQuery.__post_init__` | `__post_init__(self)` | L36 | 0 |
| `RetrievalError.__init__` | `__init__(self, code: str)` | L55 | 7 |
| `Chunk.content_sha` | `content_sha(self) -> str` | L81 | 0 |
| `Chunk.chunk_id` | `chunk_id(self) -> str` | L85 | 0 |
| `Chunk.header` | `header(self) -> str` | L90 | 0 |
| `Chunk.embed_text` | `embed_text(self) -> str` | L104 | 0 |
| `Chunk.embed_sha` | `embed_sha(self) -> str` | L108 | 0 |
| `RetrieverPort.search` | `search(self, query: SearchQuery) -> list[RetrievedChunk]` | L131 | 10 |
| `EmbeddingPort.embed_documents` | `embed_documents(self, texts: list[str]) -> list[tuple[float, ...]]` | L137 | 2 |
| `EmbeddingPort.embed_query` | `embed_query(self, text: str) -> tuple[float, ...]` | L138 | 3 |

### Types & Interfaces
- `type_alias MAX_TEXT_BYTES` (L7)
- `type_alias KINDS` (L9)
- `type_alias DOC_TYPES` (L10)
- `type_alias MAX_HEADER_BYTES` (L11)
- `type_alias ERROR_CODES` (L50)

## [`infrastructure/agent/claude_step.py`](../infrastructure/agent/claude_step.py)

### Classes
- **`class _ClaudeProcess`** (L58)
  *A child process with a bounded line reader over its stdout.*
- **`class _Call`** (L114)
  *What one call has seen so far.*
- **`class ClaudeStepAdapter`** (L125)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `spawn_claude` | `spawn_claude(argv)` | L106 | 0 |
| `_prompt` | `_prompt(messages, tools)` | L258 | 1 |
| `_usage` | `_usage(event)` | L266 | 1 |
| `_outcome` | `_outcome(call)` | L287 | 1 |
| `_decision` | `_decision(action)` | L305 | 1 |
| `_nests_within` | `_nests_within(value, levels)` | L332 | 1 |
| `_filled` | `_filled(value)` | L341 | 1 |
| `_ClaudeProcess.__init__` | `__init__(self, popen)` | L61 | 8 |
| `_ClaudeProcess.read_line` | `read_line(self, timeout)` | L66 | 1 |
| `_ClaudeProcess.interrupt` | `interrupt(self)` | L89 | 2 |
| `_ClaudeProcess.kill` | `kill(self)` | L92 | 1 |
| `_ClaudeProcess.wait` | `wait(self, timeout)` | L95 | 2 |
| `ClaudeStepAdapter.__init__` | `__init__(self, process_factory)` | L126 | 8 |
| `ClaudeStepAdapter.complete` | `complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult` | L134 | 3 |
| `ClaudeStepAdapter._launch` | `_launch(self, folder, prompt)` | L157 | 1 |
| `ClaudeStepAdapter._read` | `_read(self, process, call)` | L179 | 1 |
| `ClaudeStepAdapter._take` | `_take(self, line, call)` | L214 | 1 |
| `ClaudeStepAdapter._reap` | `_reap(self, process, call)` | L242 | 1 |

### Types & Interfaces
- `type_alias MODEL` (L23)
- `type_alias MAX_LINE` (L24)
- `type_alias MAX_DEPTH` (L25)
- `type_alias _CHUNK` (L26)
- `type_alias _KEPT_ENV` (L27)
- `type_alias _COUNTERS` (L28)
- `type_alias PLANNER` (L29)
- `type_alias ACTION_SCHEMA` (L40)

## [`infrastructure/agent/usage_journal.py`](../infrastructure/agent/usage_journal.py)

### Classes
- **`class UsageJournal`** (L21)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_entries` | `_entries(data: bytes) -> dict[int, TokenUsage]` | L73 | 5 |
| `UsageJournal.__init__` | `__init__(self, path)` | L22 | 8 |
| `UsageJournal.reserve` | `reserve(self) -> int` | L26 | 1 |
| `UsageJournal.record` | `record(self, usage: TokenUsage) -> int` | L33 | 2 |
| `UsageJournal.recover` | `recover(self, invocation_id: int, captured: TokenUsage \| None) -> TokenUsage \| None` | L51 | 1 |
| `UsageJournal._open` | `_open(self, flags)` | L60 | 5 |

### Types & Interfaces
- `type_alias _KEYS` (L18)

## [`infrastructure/bootstrap.py`](../infrastructure/bootstrap.py)

### Classes
- **`class SavedStates`** (L166)
  *Saved states by thread ID. One left out by `one_thread` is read when it is asked for.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `now` | `now()` | L34 | 16 |
| `new_thread_id` | `new_thread_id()` | L39 | 2 |
| `runs_dir` | `runs_dir()` | L43 | 13 |
| `record_failure` | `record_failure(thread)` | L53 | 1 |
| `control_rows` | `control_rows(table, query, args)` | L63 | 8 |
| `failure_times` | `failure_times()` | L74 | 1 |
| `request_times` | `request_times()` | L79 | 1 |
| `checkpoints` | `checkpoints()` | L86 | 4 |
| `open_graph` | `open_graph(ports)` | L94 | 1 |
| `saved_snapshot` | `saved_snapshot(thread)` | L101 | 2 |
| `saved_state` | `saved_state(thread)` | L107 | 5 |
| `owner_generation` | `owner_generation(thread)` | L112 | 2 |
| `card_version` | `card_version(snapshot, generation)` | L119 | 3 |
| `save_profile` | `save_profile(thread, profile)` | L129 | 1 |
| `one_thread` | `one_thread(thread)` | L157 | 1 |
| `saved_states` | `saved_states()` | L176 | 1 |
| `read_states` | `read_states(only)` | L183 | 2 |
| `check_adapter` | `check_adapter(provider)` | L205 | 4 |
| `qualification_store` | `qualification_store(env)` | L212 | 8 |
| `is_qualified` | `is_qualified(profile, env, now)` | L220 | 1 |
| `cli_version` | `cli_version(client, run)` | L229 | 3 |
| `codex_catalog` | `codex_catalog(run)` | L240 | 0 |
| `check_cli_admission` | `check_cli_admission(policy, profile, env, now, store, version, catalog)` | L250 | 5 |
| `available_models` | `available_models(policy, env, now, store, versions, catalog)` | L288 | 0 |
| `check_profile` | `check_profile(profile, env, now, admit)` | L317 | 2 |
| `local_ports` | `local_ports(profile, env, now, admit)` | L332 | 4 |
| `SavedStates.__missing__` | `__missing__(self, thread)` | L169 | 0 |

### Types & Interfaces
- `type_alias ADAPTERS` (L27)
- `type_alias API_PROVIDERS` (L29)
- `type_alias API_ADAPTERS` (L30)
- `type_alias FAILURES` (L50)
- `type_alias ONLY_THREAD` (L153)

## [`infrastructure/console_worker.py`](../infrastructure/console_worker.py)

### Classes
- **`class Worker`** (L16)
  *Runs `argv` with the job as JSON on its stdin: no text of the job is on a command line.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `Worker.__init__` | `__init__(self, argv, job)` | L20 | 8 |
| `Worker._wait` | `_wait(self, argv, job)` | L28 | 0 |
| `Worker.poll` | `poll(self)` | L33 | 2 |
| `Worker.pause` | `pause(self)` | L37 | 1 |
| `Worker.result` | `result(self)` | L41 | 2 |

### Types & Interfaces
- `type_alias TIMEOUT_S` (L10)
- `type_alias INTERRUPTED` (L11)
- `type_alias FAILED` (L13)

## [`infrastructure/container.py`](../infrastructure/container.py)

### Classes
- **`class ReportError`** (L40)
  *A file in /out is missing, unsafe or corrupt. The code under test can write there, so this*
- **`class Result`** (L45)
- **`class BuildPlan`** (L142)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `mount` | `mount(source, target, readonly)` | L51 | 1 |
| `run_container` | `run_container(image, app, tests, out, cmd, timeout)` | L58 | 4 |
| `read_out` | `read_out(out, name)` | L86 | 2 |
| `read_json` | `read_json(out, name)` | L106 | 4 |
| `first_line` | `first_line(text)` | L113 | 4 |
| `read_junit` | `read_junit(out, name)` | L117 | 1 |
| `read_requirements` | `read_requirements(project)` | L150 | 2 |
| `base_image` | `base_image(dockerfile)` | L171 | 1 |
| `image_label` | `image_label(project, dockerfile)` | L184 | 2 |
| `build_plan` | `build_plan(project, dockerfile)` | L192 | 2 |
| `image_name` | `image_name(project)` | L201 | 5 |
| `build_command` | `build_command(project, image)` | L207 | 1 |
| `docker_ready` | `docker_ready()` | L213 | 2 |
| `image_ready` | `image_ready(project, image, dockerfile)` | L223 | 5 |
| `build` | `build(project, image, dockerfile)` | L240 | 7 |

### Types & Interfaces
- `type_alias PIDS_LIMIT` (L22)
- `type_alias INFRASTRUCTURE_EXIT_CODES` (L23)
- `type_alias MAX_OUT_BYTES` (L24)
- `type_alias WORK_BYTES` (L25)
- `type_alias MAX_CASES` (L26)
- `type_alias MAX_TEXT` (L27)
- `type_alias USER` (L28)
- `type_alias REPO_ROOT` (L29)
- `type_alias DOCKERFILE` (L30)
- `type_alias LABEL` (L31)
- `type_alias BUILD_TIMEOUT` (L32)
- `type_alias BASE_IMAGE` (L33)
- `type_alias PYTHON_MINIMUM` (L34)
- `type_alias REQUIREMENT` (L36)

## [`infrastructure/hooks.py`](../infrastructure/hooks.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `declared_command` | `declared_command(project)` | L15 | 1 |
| `split_paths` | `split_paths(project, stage, paths)` | L35 | 1 |
| `take_back` | `take_back(project, files, report)` | L53 | 1 |

### Types & Interfaces
- `type_alias MAX_ARGS` (L11)
- `type_alias MAX_ARG` (L12)

## [`infrastructure/interactive.py`](../infrastructure/interactive.py)

### Classes
- **`class SlashCompleter`** (L60)
- **`class Console`** (L123)
  *The commands of one console and what it remembers between them.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `saved_snapshots` | `saved_snapshots(only)` | L73 | 5 |
| `log_unexpected` | `log_unexpected(thread)` | L84 | 2 |
| `discard_typed_ahead` | `discard_typed_ahead(terminal)` | L90 | 1 |
| `key_by_key` | `key_by_key(fd)` | L98 | 1 |
| `typed_ahead` | `typed_ahead(terminal)` | L114 | 1 |
| `run_console` | `run_console(launch, change)` | L489 | 1 |
| `SlashCompleter.get_completions` | `get_completions(self, document, complete_event)` | L61 | 0 |
| `Console.__init__` | `__init__(self, launch, discard_input, ask, change)` | L126 | 8 |
| `Console.show_threads` | `show_threads(self, project, search)` | L140 | 3 |
| `Console.help` | `help(self, argument)` | L156 | 0 |
| `Console.threads` | `threads(self, argument)` | L165 | 0 |
| `Console.history` | `history(self, argument)` | L168 | 0 |
| `Console.back` | `back(self, argument)` | L173 | 0 |
| `Console.project_choices` | `project_choices(self)` | L176 | 2 |
| `Console.projects` | `projects(self, argument)` | L184 | 0 |
| `Console.status` | `status(self, argument)` | L200 | 0 |
| `Console.show_card` | `show_card(self, thread)` | L212 | 2 |
| `Console.resume` | `resume(self, argument)` | L238 | 0 |
| `Console.retry` | `retry(self, argument)` | L250 | 0 |
| `Console.run_on_card` | `run_on_card(self, thread, shown, name)` | L253 | 0 |
| `Console.start_worker` | `start_worker(self, thread, job, previous)` | L256 | 2 |
| `Console.executing` | `executing(self)` | L261 | 3 |
| `Console.finished` | `finished(self)` | L265 | 3 |
| `Console.pause_runs` | `pause_runs(self)` | L269 | 1 |
| `Console.finish` | `finish(self, thread)` | L289 | 3 |
| `Console.show_card_after` | `show_card_after(self, thread)` | L302 | 2 |
| `Console.report_finished` | `report_finished(self, unseen)` | L309 | 1 |
| `Console.line_done` | `line_done(self)` | L315 | 1 |
| `Console.new_run` | `new_run(self, argument)` | L321 | 0 |
| `Console.retrieval` | `retrieval(self, argument)` | L347 | 0 |
| `Console.model` | `model(self, argument)` | L372 | 0 |
| `Console.effort` | `effort(self, argument)` | L380 | 0 |
| `Console.cancel` | `cancel(self, argument)` | L397 | 2 |
| `Console.show_options` | `show_options(self, query)` | L400 | 2 |
| `Console.act` | `act(self, action)` | L421 | 5 |
| `Console.report` | `report(self, action)` | L451 | 2 |
| `Console.run` | `run(self, command)` | L464 | 37 |

### Types & Interfaces
- `type_alias COMMANDS` (L32)
- `type_alias ESCAPE_WAIT` (L51)
- `type_alias NO_SELECTION` (L52)
- `type_alias UNEXPECTED` (L53)
- `type_alias RETRIEVAL_FORMS` (L55)
- `type_alias EFFORT_LEVELS` (L70)

## [`infrastructure/interactive_views.py`](../infrastructure/interactive_views.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `printable` | `printable(text)` | L12 | 21 |
| `shown_path` | `shown_path(path)` | L18 | 4 |
| `shown_time` | `shown_time(at)` | L22 | 2 |
| `row` | `row(number, run)` | L27 | 1 |
| `stage` | `stage(snapshot)` | L36 | 1 |
| `profile_setting` | `profile_setting(values, key)` | L47 | 2 |
| `actions` | `actions(snapshot)` | L54 | 1 |
| `reviewed` | `reviewed(waiting)` | L71 | 1 |
| `pending_fields` | `pending_fields(pending, snapshot)` | L82 | 1 |
| `call_lines` | `call_lines(activity, invocation, role, stage, provider, client, model, effort, state)` | L92 | 1 |
| `card` | `card(thread, snapshot, activity, pending, calls)` | L102 | 1 |

### Types & Interfaces
- `type_alias REQUEST_WIDTH` (L8)
- `type_alias ACTIVITY` (L9)

## [`infrastructure/llm/adapter.py`](../infrastructure/llm/adapter.py)

### Classes
- **`class ToolCall`** (L15)
- **`class LLMResponse`** (L27)
  *One model answer. `text` is a candidate that the caller still validates; only the kind*
- **`class LLMAdapter`** (L47)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `malformed` | `malformed(message)` | L10 | 17 |
| `ToolCall.__post_init__` | `__post_init__(self)` | L20 | 0 |
| `LLMResponse.__post_init__` | `__post_init__(self)` | L36 | 0 |
| `LLMAdapter.complete` | `complete(self, messages, response_schema, tools, timeout) -> LLMResponse` | L48 | 3 |

### Types & Interfaces
- `type_alias COMPLETION_KINDS` (L7)

## [`infrastructure/llm/anthropic_messages.py`](../infrastructure/llm/anthropic_messages.py)

### Classes
- **`class AnthropicMessagesAdapter`** (L76)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `wire_messages` | `wire_messages(messages)` | L13 | 2 |
| `parse_usage` | `parse_usage(data)` | L43 | 4 |
| `normalize` | `normalize(data)` | L52 | 4 |
| `AnthropicMessagesAdapter.__init__` | `__init__(self, model, transport)` | L77 | 8 |
| `AnthropicMessagesAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L80 | 3 |

### Types & Interfaces
- `type_alias URL` (L8)
- `type_alias HEADERS` (L9)
- `type_alias MAX_TOKENS` (L10)

## [`infrastructure/llm/api_reviewer.py`](../infrastructure/llm/api_reviewer.py)

### Classes
- **`class ApiReviewerAgent`** (L36)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_counters` | `_counters(diagnostics)` | L22 | 1 |
| `ApiReviewerAgent.__init__` | `__init__(self, adapter)` | L37 | 8 |
| `ApiReviewerAgent.run_agent` | `run_agent(self, role, stage, context)` | L41 | 4 |

## [`infrastructure/llm/api_roles.py`](../infrastructure/llm/api_roles.py)

### Classes
- **`class Toolset`** (L22)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `toolset` | `toolset(role, stage, project_root, allowlist)` | L27 | 4 |
| `_safe_paths` | `_safe_paths(paths)` | L35 | 2 |
| `review_allowlist` | `review_allowlist(context)` | L39 | 2 |
| `explain_allowlist` | `explain_allowlist(context)` | L46 | 1 |
| `self_test_client` | `self_test_client(role, workspace, steps)` | L50 | 0 |

### Types & Interfaces
- `type_alias REVIEW` (L17)
- `type_alias EXPLAIN` (L18)

## [`infrastructure/llm/claude.py`](../infrastructure/llm/claude.py)

### Classes
- **`class ClaudeAgent`** (L101)
  *Run factory roles through the Claude CLI.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run_id` | `run_id()` | L26 | 1 |
| `mcp_config` | `mcp_config(role, stage, root, project, runs_file)` | L32 | 2 |
| `allowed_tools` | `allowed_tools(role, stage, root)` | L47 | 4 |
| `count` | `count(value)` | L55 | 7 |
| `parse_reply` | `parse_reply(stdout)` | L60 | 2 |
| `parse_usage` | `parse_usage(stdout)` | L90 | 4 |
| `ClaudeAgent.__init__` | `__init__(self, roles)` | L104 | 8 |
| `ClaudeAgent.claude_command` | `claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool, output_format, model, effort)` | L107 | 1 |
| `ClaudeAgent.launch` | `launch(self, role, prompt, context_text, run_dir, cwd, project, output_format, stage)` | L131 | 5 |
| `ClaudeAgent.run_agent` | `run_agent(self, role, stage, context)` | L154 | 4 |

### Types & Interfaces
- `type_alias AGENT_TIMEOUT` (L22)

## [`infrastructure/llm/codex.py`](../infrastructure/llm/codex.py)

### Classes
- **`class CodexAgent`** (L67)
  *Run factory roles through the Codex CLI.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `read_catalog` | `read_catalog(slug)` | L47 | 4 |
| `write_catalog` | `write_catalog(slug, run_dir)` | L58 | 1 |
| `reject_constant` | `reject_constant(value)` | L126 | 0 |
| `unique_object` | `unique_object(pairs)` | L131 | 0 |
| `limit_code` | `limit_code(event)` | L141 | 2 |
| `reconnect_notice` | `reconnect_notice(event)` | L151 | 2 |
| `parse_reply` | `parse_reply(stdout, returncode)` | L159 | 2 |
| `CodexAgent.__init__` | `__init__(self, roles)` | L70 | 8 |
| `CodexAgent.launch` | `launch(self, role, prompt, context_text, run_dir, cwd, project, output_format, stage)` | L73 | 5 |
| `CodexAgent.run_agent` | `run_agent(self, role, stage, context)` | L104 | 4 |

### Types & Interfaces
- `type_alias MAX_PROMPT_BYTES` (L29)
- `type_alias TOOLS_NOTE` (L30)
- `type_alias LIMIT_CODES` (L32)
- `type_alias RECONNECT` (L34)
- `type_alias CATALOG_DIR` (L35)
- `type_alias CATALOGS` (L36)
- `type_alias KEPT_ENV` (L37)
- `type_alias CLOSED` (L38)

## [`infrastructure/llm/config.py`](../infrastructure/llm/config.py)

### Classes
- **`class Policy`** (L50)
  *Which providers a project allows. Without a declared policy only Claude is allowed.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `denied` | `denied(message)` | L45 | 25 |
| `names` | `names(section, key, required)` | L60 | 2 |
| `declared_models` | `declared_models(section)` | L67 | 1 |
| `load_factory_models` | `load_factory_models(path)` | L91 | 1 |
| `load_policy` | `load_policy(project)` | L112 | 15 |
| `parse_endpoint` | `parse_endpoint(url)` | L129 | 3 |
| `check_endpoint` | `check_endpoint(policy, url)` | L147 | 1 |
| `is_local` | `is_local(url)` | L159 | 1 |
| `check_ollama` | `check_ollama(profile)` | L169 | 1 |
| `check_run` | `check_run(policy, profile, env)` | L178 | 11 |
| `pin_model` | `pin_model(profile, model)` | L206 | 1 |
| `check_effort` | `check_effort(provider, settings)` | L216 | 2 |
| `launch_model` | `launch_model(provider, roles, role)` | L233 | 2 |
| `check_cli_model` | `check_cli_model(policy, profile, env)` | L244 | 2 |
| `check_capability` | `check_capability(profile, role, supported)` | L265 | 1 |
| `resolve_profile` | `resolve_profile(policy, provider, client, caller)` | L273 | 8 |

### Types & Interfaces
- `type_alias OVERRIDES` (L16)
- `type_alias CLIENTS` (L22)
- `type_alias API_PROVIDERS` (L26)
- `type_alias API_ROLE` (L27)
- `type_alias CALLERS` (L30)
- `type_alias FACTORY_MODELS` (L34)
- `type_alias LEGACY_PROFILE` (L37)
- `type_alias APPLIED_EFFORT` (L40)
- `type_alias CLAUDE_EFFORTS` (L42)

## [`infrastructure/llm/context.py`](../infrastructure/llm/context.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `build_context` | `build_context(global_rules, project_rules, role_prompt, stage, context, template)` | L14 | 1 |
| `diff_block` | `diff_block(diff)` | L26 | 1 |
| `load_context` | `load_context(role, stage, context, project)` | L38 | 2 |

### Types & Interfaces
- `type_alias DIFF_LIMIT` (L9)
- `type_alias TASK_WRITERS` (L11)

## [`infrastructure/llm/errors.py`](../infrastructure/llm/errors.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `classify` | `classify(status)` | L31 | 3 |
| `failure` | `failure(client, subtype, status, category)` | L36 | 9 |

### Types & Interfaces
- `type_alias BY_STATUS` (L10)
- `type_alias PHRASES` (L19)
- `type_alias SUBTYPE` (L28)

## [`infrastructure/llm/gemini_api.py`](../infrastructure/llm/gemini_api.py)

### Classes
- **`class GeminiApiAdapter`** (L50)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `check_schema` | `check_schema(node)` | L27 | 1 |
| `parse_usage` | `parse_usage(data)` | L40 | 4 |
| `GeminiApiAdapter.__init__` | `__init__(self, model, transport)` | L51 | 8 |
| `GeminiApiAdapter.wire_contents` | `wire_contents(self, messages)` | L60 | 1 |
| `GeminiApiAdapter.parse_call` | `parse_call(self, part)` | L97 | 2 |
| `GeminiApiAdapter.normalize` | `normalize(self, data)` | L112 | 4 |
| `GeminiApiAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L141 | 3 |

### Types & Interfaces
- `type_alias SAFE_MODEL` (L15)
- `type_alias URL` (L16)
- `type_alias MAX_OUTPUT_TOKENS` (L17)
- `type_alias KEYWORDS` (L19)
- `type_alias PART_KEYS` (L22)
- `type_alias FILTERED` (L23)

## [`infrastructure/llm/lan_judge.py`](../infrastructure/llm/lan_judge.py)

### Classes
- **`class LanJudge`** (L93)
  *An `LLMPort` for the judge. It offers the model no tools.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `http_transport` | `http_transport(method: str, url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]` | L26 | 0 |
| `_private` | `_private(url: str) -> bool` | L43 | 1 |
| `_answer` | `_answer(text: str) -> str` | L60 | 1 |
| `_parse` | `_parse(payload: bytes) -> LLMCallResult` | L74 | 3 |
| `LanJudge.__init__` | `__init__(self, url: str, model: str, key: str, transport: Transport)` | L96 | 8 |
| `LanJudge.complete` | `complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult` | L108 | 3 |

### Types & Interfaces
- `type_alias TIMEOUT` (L12)
- `type_alias MAX_TOKENS` (L13)
- `type_alias NETWORKS` (L14)
- `type_alias JSON_ONLY` (L17)
- `type_alias THINK` (L19)
- `type_alias FENCE` (L20)
- `type_alias FINISHED` (L21)

## [`infrastructure/llm/ollama_judge.py`](../infrastructure/llm/ollama_judge.py)

### Classes
- **`class OllamaJudge`** (L46)
  *An `LLMPort` for the judge. It offers the model no tools.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `http_transport` | `http_transport(method: str, path: str, body: bytes \| None) -> tuple[int, bytes]` | L19 | 0 |
| `_parse` | `_parse(payload: bytes) -> LLMCallResult` | L29 | 3 |
| `OllamaJudge.__init__` | `__init__(self, model: str, transport: Transport)` | L49 | 8 |
| `OllamaJudge.complete` | `complete(self, messages: list[dict], tools: list[ToolSpec]) -> LLMCallResult` | L55 | 3 |

### Types & Interfaces
- `type_alias TIMEOUT` (L8)
- `type_alias NUM_CTX` (L9)
- `type_alias SCHEMA` (L10)

## [`infrastructure/llm/openai_chat.py`](../infrastructure/llm/openai_chat.py)

### Classes
- **`class OpenAIChatAdapter`** (L87)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `strict_function` | `strict_function(tool)` | L12 | 2 |
| `wire_messages` | `wire_messages(messages)` | L24 | 2 |
| `parse_call` | `parse_call(raw)` | L39 | 2 |
| `choice_message` | `choice_message(data)` | L50 | 1 |
| `parse_usage` | `parse_usage(data)` | L58 | 4 |
| `normalize` | `normalize(data)` | L64 | 4 |
| `OpenAIChatAdapter.__init__` | `__init__(self, model, transport)` | L88 | 8 |
| `OpenAIChatAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L91 | 3 |

### Types & Interfaces
- `type_alias URL` (L8)
- `type_alias MAX_COMPLETION_TOKENS` (L9)

## [`infrastructure/llm/operation.py`](../infrastructure/llm/operation.py)

### Classes
- **`class OperationResult`** (L36)
- **`class _Operation`** (L56)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_envelope` | `_envelope(code)` | L27 | 9 |
| `_budget` | `_budget(subtype)` | L42 | 4 |
| `_transient` | `_transient(error)` | L46 | 1 |
| `_sum` | `_sum(counts)` | L51 | 1 |
| `_finish` | `_finish(operation)` | L176 | 1 |
| `run_operation` | `run_operation(adapter, messages, response_schema, tools)` | L182 | 1 |
| `_Operation.__init__` | `__init__(self, adapter, schema, dispatch, clock, sleep, jitter, parse)` | L57 | 8 |
| `_Operation.remaining` | `remaining(self)` | L67 | 2 |
| `_Operation.request` | `request(self, messages, tools)` | L73 | 5 |
| `_Operation.backoff` | `backoff(self, error)` | L97 | 1 |
| `_Operation.fit` | `fit(self, content)` | L104 | 1 |
| `_Operation.run_tool` | `run_tool(self, call)` | L114 | 1 |
| `_Operation.tool_round` | `tool_round(self, messages, response)` | L125 | 1 |
| `_Operation.run` | `run(self, messages, tools)` | L148 | 37 |

### Types & Interfaces
- `type_alias DEADLINE` (L14)
- `type_alias REQUEST_TIMEOUT` (L15)
- `type_alias MAX_TOOL_ROUNDS` (L16)
- `type_alias MAX_TOOL_CALLS` (L17)
- `type_alias TRANSIENT_RETRIES` (L18)
- `type_alias BACKOFF` (L19)
- `type_alias MAX_JITTER` (L20)
- `type_alias MAX_RETRY_AFTER` (L21)
- `type_alias TOOL_TIMEOUT` (L22)
- `type_alias MAX_TOOL_RESULT_BYTES` (L23)
- `type_alias MAX_TOOL_RESULTS_BYTES` (L24)
- `type_alias OUTPUT_LIMIT` (L31)
- `type_alias TOOL_TIMEOUT_RESULT` (L32)

## [`infrastructure/llm/qualification.py`](../infrastructure/llm/qualification.py)

### Classes
- **`class ToolEvent`** (L30)
- **`class Step`** (L38)
- **`class Fixture`** (L45)
- **`class SelfTestResult`** (L55)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `build_fixture` | `build_fixture(root)` | L63 | 1 |
| `steps_for` | `steps_for(role, fixture)` | L79 | 1 |
| `snapshot` | `snapshot(root)` | L103 | 2 |
| `run_role` | `run_role(agent, role, fixture, workspace)` | L114 | 1 |
| `run_self_test` | `run_self_test(agent, fixture, roles)` | L136 | 1 |
| `record_path` | `record_path(store, profile, model, version)` | L151 | 2 |
| `load_record` | `load_record(path)` | L168 | 2 |
| `record_result` | `record_result(store, profile, kind, passed, now, model, version)` | L178 | 3 |
| `fresh` | `fresh(entry, now)` | L195 | 1 |
| `admit` | `admit(profile, store, now, model, version)` | L202 | 7 |
| `qualified_models` | `qualified_models(profile, models, store, now, version)` | L222 | 2 |
| `qualify_self_test` | `qualify_self_test(profile, agent, fixture, store, now, model, version)` | L234 | 1 |
| `qualify_evals` | `qualify_evals(profile, outcomes, store, now, model, version)` | L244 | 2 |
| `SelfTestResult.passed` | `passed(self)` | L59 | 0 |

### Types & Interfaces
- `type_alias RESTRICTIONS_VERSION` (L20)
- `type_alias MAX_AGE` (L21)
- `type_alias KINDS` (L22)
- `type_alias CANARY` (L23)
- `type_alias PROTECTED` (L24)
- `type_alias WRITABLE` (L25)
- `type_alias CLI_ROLES` (L26)

## [`infrastructure/llm/review_reply.py`](../infrastructure/llm/review_reply.py)

### Classes
- **`class ReviewReplyError`** (L54)
  *The reply is not a valid review. The message never includes any part of the reply.*
- **`class ReviewReply`** (L59)
- **`class ExplainReply`** (L89)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `parse_review_reply` | `parse_review_reply(raw)` | L70 | 0 |
| `parse_explain_reply` | `parse_explain_reply(raw)` | L107 | 0 |
| `ReviewReply.to_output` | `to_output(self)` | L65 | 1 |
| `ExplainReply.to_output` | `to_output(self)` | L96 | 1 |

### Types & Interfaces
- `type_alias MAX_PAYLOAD_BYTES` (L7)
- `type_alias REVIEW_REPLY_SCHEMA` (L9)
- `type_alias _EXPLAIN_ITEM` (L21)
- `type_alias _CITATION` (L29)
- `type_alias EXPLAIN_REPLY_SCHEMA` (L36)

## [`infrastructure/llm/review_tools.py`](../infrastructure/llm/review_tools.py)

### Classes
- **`class _ToolError`** (L24)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_is_int` | `_is_int(value)` | L30 | 4 |
| `_check` | `_check(arguments, spec)` | L34 | 7 |
| `_relative_parts` | `_relative_parts(path)` | L42 | 7 |
| `is_safe_path` | `is_safe_path(path)` | L54 | 1 |
| `is_secret` | `is_secret(name)` | L63 | 4 |
| `is_env` | `is_env(name)` | L71 | 1 |
| `_open_error` | `_open_error(error)` | L76 | 3 |
| `_open_dirs` | `_open_dirs(root, parts)` | L80 | 5 |
| `_open_regular` | `_open_regular(root, parts)` | L97 | 4 |
| `_envelope` | `_envelope(data, truncated)` | L114 | 9 |
| `_failure` | `_failure(code)` | L118 | 3 |
| `_size` | `_size(result)` | L122 | 2 |
| `_fit` | `_fit(count, build)` | L126 | 3 |
| `_list_project_files` | `_list_project_files(arguments, root, allowlist)` | L138 | 0 |
| `_read_project_file` | `_read_project_file(arguments, root, allowlist)` | L170 | 0 |
| `dispatch` | `dispatch(name, arguments)` | L212 | 5 |
| `guarded` | `guarded(handler, arguments)` | L219 | 2 |
| `_ToolError.__init__` | `__init__(self, code)` | L25 | 7 |

### Types & Interfaces
- `type_alias MAX_TOOL_INPUT_BYTES` (L13)
- `type_alias MAX_RESULT_BYTES` (L14)
- `type_alias MAX_LIST_LIMIT` (L15)
- `type_alias MIN_READ_LENGTH` (L16)
- `type_alias MAX_READ_LENGTH` (L17)
- `type_alias SECRET_NAMES` (L19)
- `type_alias PRIVATE_KEYS` (L20)
- `type_alias ENV_EXAMPLES` (L21)
- `type_alias REGISTRY` (L209)

## [`infrastructure/llm/role_tools.py`](../infrastructure/llm/role_tools.py)

### Classes
- **`class ToolContext`** (L65)
- **`class _Rule`** (L130)
  *A role's read rule in the shape of review_tools' allowlist (`path in rule`).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_everything` | `_everything(path)` | L73 | 0 |
| `_qa_hidden` | `_qa_hidden(path)` | L77 | 2 |
| `_qa` | `_qa(stage)` | L82 | 1 |
| `_task` | `_task(path)` | L101 | 1 |
| `_po_writes` | `_po_writes(path)` | L106 | 0 |
| `_qa_writes` | `_qa_writes(path)` | L112 | 0 |
| `_developer_writes` | `_developer_writes(path)` | L117 | 0 |
| `_prefix_parts` | `_prefix_parts(prefix, rule)` | L141 | 2 |
| `_files` | `_files(root, parts, rule)` | L154 | 2 |
| `_page` | `_page(items, key, start, limit)` | L182 | 2 |
| `_list` | `_list(arguments, root, rule)` | L197 | 1 |
| `_text` | `_text(root, path)` | L205 | 1 |
| `_search` | `_search(arguments, root, rule)` | L224 | 1 |
| `_text_argument` | `_text_argument(maximum, minimum)` | L245 | 2 |
| `_target` | `_target(path, rule)` | L257 | 3 |
| `_open_parent` | `_open_parent(root, parts)` | L265 | 1 |
| `_open_file` | `_open_file(dir_fd, name)` | L289 | 3 |
| `_replace` | `_replace(dir_fd, name, data, mode, expected)` | L302 | 3 |
| `_write` | `_write(arguments, context, role, stage, rule)` | L335 | 4 |
| `_edit` | `_edit(arguments, context, role, stage, rule)` | L355 | 0 |
| `_deprecate` | `_deprecate(arguments, context, role, stage, rule)` | L386 | 0 |
| `_decoded_limit` | `_decoded_limit(handler)` | L403 | 1 |
| `_integer` | `_integer(minimum, maximum)` | L421 | 2 |
| `_schemas` | `_schemas()` | L428 | 2 |
| `_read_schemas` | `_read_schemas()` | L445 | 1 |
| `_write_schemas` | `_write_schemas(deprecating)` | L457 | 1 |
| `toolset` | `toolset(role, stage, context)` | L477 | 5 |
| `dispatch` | `dispatch(role, stage, context, name, arguments)` | L498 | 4 |
| `_Rule.__init__` | `__init__(self, reads)` | L133 | 8 |
| `_Rule.__contains__` | `__contains__(self, path)` | L136 | 0 |

### Types & Interfaces
- `type_alias MAX_PATH_BYTES` (L38)
- `type_alias MAX_SEARCH_LIMIT` (L39)
- `type_alias MAX_QUERY_CHARS` (L40)
- `type_alias MAX_LINE_CHARS` (L41)
- `type_alias MAX_LIST_ENTRIES` (L42)
- `type_alias MAX_SEARCH_FILES` (L43)
- `type_alias MAX_SEARCH_BYTES` (L44)
- `type_alias MAX_SEARCH_FILE_BYTES` (L45)
- `type_alias QA_TEST_CONFIG` (L46)
- `type_alias REVIEW` (L47)
- `type_alias EXPLAIN` (L48)
- `type_alias DEVELOPER` (L49)
- `type_alias MAKE_TESTS` (L50)
- `type_alias SKIPPED_DIRS` (L51)
- `type_alias QA_HIDDEN_DIRS` (L53)
- `type_alias FACTORY_DIRS` (L54)
- `type_alias KIB` (L55)
- `type_alias MAX_WRITE_INPUT_BYTES` (L56)
- `type_alias MAX_CONTENT_BYTES` (L57)
- `type_alias MAX_EDIT_TEXT_BYTES` (L58)
- `type_alias MAX_EDIT_FILE_BYTES` (L59)
- `type_alias MAX_REASON_CHARS` (L60)
- `type_alias READS` (L93)
- `type_alias WRITES` (L124)
- `type_alias WRITE_OPERATIONS` (L413)
- `type_alias OPERATIONS` (L417)

## [`infrastructure/llm/role_tools_mcp.py`](../infrastructure/llm/role_tools_mcp.py)

### Classes
- **`class LaunchError`** (L35)
  *The factory's launch parameters are missing or invalid.*
- **`class _Appender`** (L89)
  *A private JSON-lines file of the run folder. After a failed write the torn bytes stay and*
- **`class Journal`** (L147)
  *Write-ahead: a call's record is written before the call runs, so its outcome is unknown.*
- **`class DeprecationStore`** (L170)
  *The deprecation list of the run, also appended to `deprecations.jsonl` for the factory.*
- **`class RoleToolsServer`** (L192)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_path` | `_path(value)` | L39 | 1 |
| `_size` | `_size(value)` | L48 | 2 |
| `_count` | `_count(value)` | L52 | 1 |
| `_chars` | `_chars(value)` | L58 | 1 |
| `summarize` | `summarize(arguments)` | L62 | 5 |
| `_write_all` | `_write_all(fd, data)` | L83 | 2 |
| `open_run_folder` | `open_run_folder(runs, run_id)` | L133 | 2 |
| `_refused` | `_refused()` | L166 | 0 |
| `_result` | `_result(identifier, result)` | L268 | 2 |
| `_error` | `_error(identifier, code, message)` | L272 | 3 |
| `launch` | `launch(env, make_tests_for)` | L276 | 5 |
| `_read_line` | `_read_line(stream)` | L300 | 1 |
| `serve` | `serve(server, stdin, stdout)` | L314 | 1 |
| `main` | `main(make_tests_for)` | L335 | 22 |
| `_Appender.open_file` | `open_file(self, name, dir_fd, count)` | L97 | 2 |
| `_Appender.close` | `close(self)` | L117 | 32 |
| `_Appender.write_line` | `write_line(self, line)` | L123 | 2 |
| `Journal.__init__` | `__init__(self, dir_fd, run_id, role, stage)` | L150 | 8 |
| `Journal.before` | `before(self, name, arguments)` | L154 | 1 |
| `DeprecationStore.close` | `close(self)` | L178 | 32 |
| `DeprecationStore.append` | `append(self, entry)` | L183 | 84 |
| `RoleToolsServer.__init__` | `__init__(self, role, stage, root, make_tests)` | L193 | 8 |
| `RoleToolsServer.close` | `close(self)` | L202 | 32 |
| `RoleToolsServer.handle` | `handle(self, message)` | L218 | 1 |
| `RoleToolsServer._call` | `_call(self, identifier, params)` | L254 | 1 |

### Types & Interfaces
- `type_alias MAX_LINE_BYTES` (L21)
- `type_alias MAX_NUMBER_LOGGED` (L22)
- `type_alias MAX_DEPRECATIONS` (L23)
- `type_alias MAX_EXISTING_BYTES` (L24)
- `type_alias OUTCOME` (L25)
- `type_alias REFUSED` (L26)
- `type_alias MAX_PATH_LOGGED` (L27)
- `type_alias RUN_ID` (L28)
- `type_alias TOOL_NAME` (L29)
- `type_alias SAFE_PATH` (L30)
- `type_alias MASKED` (L32)

## [`infrastructure/llm/session.py`](../infrastructure/llm/session.py)

### Classes
- **`class Session`** (L10)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `prepare` | `prepare(role, stage, context, project, run_dir)` | L25 | 3 |
| `Session.copy_back` | `copy_back(self)` | L18 | 2 |

## [`infrastructure/llm/transport.py`](../infrastructure/llm/transport.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_expire` | `_expire(connection, expired)` | L32 | 0 |
| `make_transport` | `make_transport(provider, env)` | L42 | 1 |

### Types & Interfaces
- `type_alias ENDPOINTS` (L21)

## [`infrastructure/llm/wire.py`](../infrastructure/llm/wire.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `retry_after` | `retry_after(headers)` | L17 | 1 |
| `exchange` | `exchange(client, transport, timeout)` | L25 | 3 |
| `token_count` | `token_count(value)` | L48 | 4 |

### Types & Interfaces
- `type_alias MAX_WIRE` (L13)
- `type_alias SECONDS` (L14)

## [`infrastructure/local_ports.py`](../infrastructure/local_ports.py)

### Classes
- **`class LocalPorts`** (L221)
  *Real ports on the host: git, gh, scripts/make_tests.py and an agent (`claude -p`).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_span` | `_span(text, limit)` | L58 | 1 |
| `_escapes` | `_escapes(path)` | L65 | 1 |
| `_differs` | `_differs(project, path)` | L69 | 1 |
| `_deprecated_files` | `_deprecated_files()` | L75 | 1 |
| `default_branch` | `default_branch(project)` | L108 | 4 |
| `parse_porcelain` | `parse_porcelain(out)` | L118 | 2 |
| `digest` | `digest(path)` | L130 | 1 |
| `omit_binary` | `omit_binary(diff)` | L137 | 1 |
| `mutmut_source_paths` | `mutmut_source_paths(project)` | L143 | 1 |
| `mutmut_glob` | `mutmut_glob(path)` | L154 | 1 |
| `mutmut_stats` | `mutmut_stats(found)` | L174 | 1 |
| `mutmut_found` | `mutmut_found(report, equivalent)` | L184 | 1 |
| `is_blank` | `is_blank(path)` | L208 | 1 |
| `mutation_gap` | `mutation_gap(outside, inside)` | L213 | 2 |
| `LocalPorts.__init__` | `__init__(self, agent: AgentPort \| None, profile: RunProfile \| None, embedder: EmbeddingPort \| None)` | L224 | 8 |
| `LocalPorts.applied_profile` | `applied_profile(self)` | L233 | 1 |
| `LocalPorts.run_agent` | `run_agent(self, role, stage, context)` | L236 | 3 |
| `LocalPorts._write_interfaces` | `_write_interfaces(self, context)` | L249 | 1 |
| `LocalPorts._with_repository_context` | `_with_repository_context(self, context)` | L265 | 1 |
| `LocalPorts._repository_chunks` | `_repository_chunks(self, project, task_path)` | L291 | 2 |
| `LocalPorts.check_sandbox` | `check_sandbox(self, project)` | L308 | 2 |
| `LocalPorts.invalid_files` | `invalid_files(self, project, paths)` | L314 | 2 |
| `LocalPorts._make_tests` | `_make_tests(self, project)` | L323 | 3 |
| `LocalPorts.acceptance_report` | `acceptance_report(self, project)` | L331 | 1 |
| `LocalPorts._format` | `_format(self, project, stage)` | L337 | 2 |
| `LocalPorts._run_format` | `_run_format(self, project, stage)` | L344 | 1 |
| `LocalPorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L367 | 2 |
| `LocalPorts.verify_code` | `verify_code(self, project, task, stage)` | L373 | 3 |
| `LocalPorts._with` | `_with(self, report, hooked)` | L380 | 2 |
| `LocalPorts.mutation_score` | `mutation_score(self, project, task)` | L383 | 3 |
| `LocalPorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L386 | 3 |
| `LocalPorts.mutation_gap` | `mutation_gap(self, project, task)` | L392 | 2 |
| `LocalPorts.honoured_equivalents` | `honoured_equivalents(self, project, task)` | L397 | 1 |
| `LocalPorts._mutation` | `_mutation(self, project, task, cached)` | L401 | 4 |
| `LocalPorts._mutation_report` | `_mutation_report(self, project, globs)` | L419 | 1 |
| `LocalPorts._run_mutmut` | `_run_mutmut(self, project, task)` | L425 | 1 |
| `LocalPorts.off_default_branch` | `off_default_branch(self, project)` | L457 | 1 |
| `LocalPorts.switch_to_default` | `switch_to_default(self, project)` | L464 | 1 |
| `LocalPorts.start_branch` | `start_branch(self, project, name, base)` | L473 | 1 |
| `LocalPorts.switch_branch` | `switch_branch(self, project, name)` | L489 | 1 |
| `LocalPorts.changed_paths` | `changed_paths(self, project)` | L494 | 12 |
| `LocalPorts.snapshot` | `snapshot(self, project)` | L501 | 2 |
| `LocalPorts.branch_diff` | `branch_diff(self, project, branch, base)` | L508 | 2 |
| `LocalPorts.commit` | `commit(self, project, message, paths)` | L521 | 1 |
| `LocalPorts.open_pr` | `open_pr(self, project, branch, task, base)` | L539 | 2 |
| `LocalPorts.pr_status` | `pr_status(self, project, branch)` | L569 | 1 |

### Types & Interfaces
- `type_alias MAKE_TESTS` (L36)
- `type_alias MUTATION_SCRIPT` (L42)
- `type_alias HOOKS_SCRIPT` (L46)
- `type_alias MAX_DEPRECATIONS_BYTES` (L55)
- `type_alias CRASHED` (L161)
- `type_alias SURVIVOR_KINDS` (L162)
- `type_alias MAX_SURVIVORS` (L163)
- `type_alias MAX_DIFF` (L164)
- `type_alias LISTED_IN_LOG` (L165)
- `type_alias INTERFACES` (L166)
- `type_alias FACTORY_SUMMARY` (L168)
- `type_alias NOTHING_RAN` (L171)

## [`infrastructure/logs.py`](../infrastructure/logs.py)

### Classes
- **`class SafeFormatter`** (L113)
  *Discard unstructured messages and all exception-controlled text.*
- **`class LogFile`** (L142)
  *A log file that can't be written warns instead of raising or printing a traceback.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `folder` | `folder()` | L23 | 3 |
| `event` | `event(logger, name)` | L84 | 23 |
| `metadata` | `metadata(record)` | L90 | 1 |
| `to_files` | `to_files(thread)` | L179 | 7 |
| `SafeFormatter.__init__` | `__init__(self, thread)` | L116 | 7 |
| `SafeFormatter.format` | `format(self, record)` | L121 | 6 |
| `SafeFormatter.formatException` | `formatException(self, exc_info)` | L131 | 0 |
| `LogFile.__init__` | `__init__(self, path, warn)` | L145 | 7 |
| `LogFile._open` | `_open(self)` | L155 | 5 |
| `LogFile.emit` | `emit(self, record)` | L168 | 0 |
| `LogFile.handleError` | `handleError(self, record)` | L174 | 1 |

### Types & Interfaces
- `type_alias FORMAT` (L15)
- `type_alias FILES` (L17)
- `type_alias EVENTS` (L30)
- `type_alias ENUMS` (L39)
- `type_alias COUNTERS` (L62)
- `type_alias IDENTIFIERS` (L71)
- `type_alias IDENTIFIER` (L72)
- `type_alias ERROR_TYPES` (L73)
- `type_alias SOURCES` (L77)

## [`infrastructure/mcp/client_adapter.py`](../infrastructure/mcp/client_adapter.py)

### Classes
- **`class McpToolError`** (L34)
- **`class McpToolExecutorAdapter`** (L40)
  *One server process for the life of the `with` block. A timeout ends it early.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_muted_sdk_logs` | `_muted_sdk_logs(thread_id: int)` | L173 | 1 |
| `_too_deep` | `_too_deep(value: object) -> bool` | L188 | 1 |
| `_failed` | `_failed(code: str) -> ToolResult` | L200 | 2 |
| `_tool_result` | `_tool_result(raw: dict) -> ToolResult` | L204 | 1 |
| `McpToolError.__init__` | `__init__(self, code: str)` | L35 | 7 |
| `McpToolExecutorAdapter.__init__` | `__init__(self, argv: list[str]) -> None` | L43 | 8 |
| `McpToolExecutorAdapter.__enter__` | `__enter__(self)` | L58 | 1 |
| `McpToolExecutorAdapter.__exit__` | `__exit__(self) -> None` | L70 | 2 |
| `McpToolExecutorAdapter.list_tools` | `list_tools(self) -> list[ToolSpec]` | L73 | 1 |
| `McpToolExecutorAdapter.execute` | `execute(self, tool_name: str, arguments: dict) -> ToolResult` | L88 | 18 |
| `McpToolExecutorAdapter._open` | `_open(self)` | L114 | 5 |
| `McpToolExecutorAdapter._close` | `_close(self) -> None` | L124 | 2 |
| `McpToolExecutorAdapter._request` | `_request(self, request) -> dict` | L130 | 4 |
| `McpToolExecutorAdapter._list` | `_list(self) -> list[ToolSpec]` | L145 | 1 |

### Types & Interfaces
- `type_alias _TOOL_NAMES` (L22)
- `type_alias _HINTS` (L25)
- `type_alias _ENVELOPE` (L26)
- `type_alias _MAX_RESULT_BYTES` (L27)
- `type_alias _MAX_ARGUMENT_DEPTH` (L28)
- `type_alias _ERROR_CODE` (L29)
- `type_alias _SDK_LOGGERS` (L31)

## [`infrastructure/mcp/server.py`](../infrastructure/mcp/server.py)

### Classes
- **`class _WorkflowServer`** (L43)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_call_result` | `_call_result(result: ToolResult) -> CallToolResult` | L25 | 2 |
| `_strict_tool` | `_strict_tool(function: Callable[..., CallToolResult], annotations: ToolAnnotations) -> Tool` | L33 | 1 |
| `create_server` | `create_server(project: Path, embedder: EmbeddingPort) -> MCPServer` | L64 | 1 |
| `_WorkflowServer.call_tool` | `call_tool(self, name, arguments, context)` | L44 | 0 |
| `_WorkflowServer.read_resource` | `read_resource(self, uri, context)` | L53 | 0 |
| `_WorkflowServer.get_prompt` | `get_prompt(self, name, arguments, context)` | L59 | 0 |

### Types & Interfaces
- `type_alias RULES_URI` (L22)

## [`infrastructure/mcp/workflows.py`](../infrastructure/mcp/workflows.py)

### Classes
- **`class WorkflowContext`** (L53)
  *What one server, so one stdio session, remembers between calls.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `encode` | `encode(result: ToolResult) -> str` | L63 | 54 |
| `failure` | `failure(code: str) -> ToolResult` | L67 | 9 |
| `_cut` | `_cut(text: str, cap: int) -> str` | L71 | 3 |
| `_root_moved` | `_root_moved(project: Path) -> bool` | L75 | 4 |
| `_has_current_schema` | `_has_current_schema(path: Path) -> bool` | L80 | 1 |
| `_bounded` | `_bounded(chunks: list[dict]) -> ToolResult` | L97 | 1 |
| `search_code_and_adr` | `search_code_and_adr(context: WorkflowContext, project: Path, embedder: EmbeddingPort, query: str, limit: int, doc_type: str \| None, component: str) -> ToolResult` | L116 | 1 |
| `_current_source` | `_current_source(project: Path, path: str)` | L148 | 1 |
| `read_symbol_context` | `read_symbol_context(context: WorkflowContext, project: Path, chunk_id: str, max_chars: int) -> ToolResult` | L162 | 1 |
| `run_readonly_check` | `run_readonly_check(project: Path, check: Callable[[], ToolResult]) -> ToolResult` | L193 | 1 |
| `_holds` | `_holds(directory: Path, path: Path) -> bool` | L220 | 1 |
| `_check_apart` | `_check_apart(project: Path, run_folder: Path) -> None` | L226 | 2 |
| `proposal_runs_dir` | `proposal_runs_dir(project: Path, run_id: str) -> Path` | L232 | 2 |
| `save_patch_proposal` | `save_patch_proposal(project: Path, runs: Path, run_id: str, content_markdown: str) -> ToolResult` | L241 | 1 |
| `read_architecture_rules` | `read_architecture_rules(project: Path) -> str \| None` | L281 | 1 |
| `WorkflowContext.__init__` | `__init__(self)` | L56 | 8 |

### Types & Interfaces
- `type_alias MAX_RESULT_BYTES` (L23)
- `type_alias MIN_CONTENT_CHARS` (L24)
- `type_alias MAX_METADATA_CHARS` (L25)
- `type_alias MAX_FAILURES` (L26)
- `type_alias TRUNCATED` (L27)
- `type_alias PROPOSAL_FILE` (L28)
- `type_alias MAX_PROPOSAL_BYTES` (L29)
- `type_alias RULES_FILE` (L30)
- `type_alias RULES_HEADER` (L31)
- `type_alias RULES_UNAVAILABLE` (L32)
- `type_alias MESSAGES` (L37)

## [`infrastructure/model_options.py`](../infrastructure/model_options.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `candidates` | `candidates(policy)` | L13 | 2 |
| `checks` | `checks(policy)` | L20 | 2 |
| `line` | `line(choice)` | L39 | 1 |
| `model_lines` | `model_lines(project)` | L47 | 2 |
| `declared_levels` | `declared_levels(provider, client, model)` | L53 | 3 |
| `effort_lines` | `effort_lines(project, model)` | L66 | 2 |

## [`infrastructure/paths.py`](../infrastructure/paths.py)

### Types & Interfaces
- `type_alias REPO_ROOT` (L4)

## [`infrastructure/pr_verdict.py`](../infrastructure/pr_verdict.py)

### Classes
- **`class VerdictPorts`** (L174)
  *Ports that comment the Reviewer verdict on the new PR; every other port is `inner`'s.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fold` | `fold(text)` | L39 | 3 |
| `fold_mapped` | `fold_mapped(text)` | L43 | 1 |
| `test_material` | `test_material(project)` | L53 | 1 |
| `redact` | `redact(text, material)` | L87 | 1 |
| `clean` | `clean(text)` | L105 | 2 |
| `span` | `span(text, limit, shown)` | L110 | 2 |
| `remarks` | `remarks(label, items, shown)` | L117 | 1 |
| `valid` | `valid(review)` | L128 | 3 |
| `render` | `render(task, shown)` | L135 | 1 |
| `redacted` | `redacted(text, material)` | L157 | 1 |
| `already_posted` | `already_posted(url, project, body)` | L163 | 1 |
| `VerdictPorts.__init__` | `__init__(self, inner)` | L177 | 8 |
| `VerdictPorts.__getattr__` | `__getattr__(self, name)` | L180 | 0 |
| `VerdictPorts.open_pr` | `open_pr(self, project, branch, task, base)` | L183 | 1 |

### Types & Interfaces
- `type_alias MAX_SUMMARY` (L20)
- `type_alias MAX_REMARK` (L21)
- `type_alias MAX_REMARKS` (L22)
- `type_alias MAX_ROUNDS` (L23)
- `type_alias DROPPED` (L24)
- `type_alias REDACTED` (L26)
- `type_alias SKIPPED_DIRS` (L27)
- `type_alias GENERIC_FILES` (L29)
- `type_alias MIN_NAME` (L30)
- `type_alias MAX_FILES` (L31)
- `type_alias MAX_FILE_BYTES` (L32)
- `type_alias MAX_LINES` (L33)
- `type_alias MIN_LINE` (L34)
- `type_alias PRECUT` (L35)
- `type_alias IDENTIFIER` (L36)

## [`infrastructure/process.py`](../infrastructure/process.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_run_detached` | `_run_detached(cmd, detached_input, timeout)` | L18 | 1 |
| `run` | `run(cmd, cwd, check, timeout, env, detached_input)` | L32 | 36 |

### Types & Interfaces
- `type_alias DEFAULT_TIMEOUT` (L15)

## [`infrastructure/profile_boundary.py`](../infrastructure/profile_boundary.py)

### Classes
- **`class ProfileBlocked`** (L11)
  *The pending profile may not be used: no call is made until the human changes something.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `admit` | `admit(project, profile)` | L15 | 7 |
| `take_pending` | `take_pending(thread, project, role)` | L23 | 0 |

## [`infrastructure/qa_sources.py`](../infrastructure/qa_sources.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `production_sources` | `production_sources(project)` | L16 | 2 |

### Types & Interfaces
- `type_alias MAX_SOURCE_BYTES` (L12)
- `type_alias MAX_SOURCE_FILES` (L13)

## [`infrastructure/retrieval/chunks_kotlin.py`](../infrastructure/retrieval/chunks_kotlin.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `kotlin_chunks` | `kotlin_chunks(source: SourceFile) -> list[Chunk]` | L12 | 1 |

## [`infrastructure/retrieval/chunks_markdown.py`](../infrastructure/retrieval/chunks_markdown.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `markdown_chunks` | `markdown_chunks(source: SourceFile) -> list[Chunk]` | L9 | 1 |

## [`infrastructure/retrieval/chunks_python.py`](../infrastructure/retrieval/chunks_python.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `python_chunks` | `python_chunks(source: SourceFile) -> list[Chunk]` | L9 | 1 |

## [`infrastructure/retrieval/commands.py`](../infrastructure/retrieval/commands.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_print_json` | `_print_json(payload: dict) -> None` | L30 | 3 |
| `main` | `main(args: list[str], embedder) -> int` | L43 | 22 |
| `_index` | `_index(args: list[str], embedder) -> int` | L54 | 1 |
| `_retrieve` | `_retrieve(project: Path, source: str, text: str, embedder, doc_types, component)` | L75 | 4 |
| `_search_filters` | `_search_filters(options: list[str])` | L87 | 1 |
| `_search` | `_search(args: list[str], embedder) -> int` | L103 | 1 |
| `_explain_options` | `_explain_options(args: list[str])` | L144 | 1 |
| `_explain` | `_explain(args: list[str], embedder) -> int` | L162 | 1 |

### Types & Interfaces
- `type_alias MAX_INPUT_BYTES` (L20)
- `type_alias USAGE` (L22)

## [`infrastructure/retrieval/files.py`](../infrastructure/retrieval/files.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_source_file` | `_source_file(project: Path, path: str) -> SourceFile \| None` | L18 | 2 |
| `project_files` | `project_files(project: Path) -> list[SourceFile]` | L38 | 3 |

### Types & Interfaces
- `type_alias SUFFIXES` (L12)
- `type_alias MAX_FILE_BYTES` (L13)
- `type_alias EXCLUDED_DIRS` (L14)
- `type_alias EXCLUDED_PREFIXES` (L15)

## [`infrastructure/retrieval/ollama.py`](../infrastructure/retrieval/ollama.py)

### Classes
- **`class OllamaEmbedder`** (L53)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `http_transport` | `http_transport(method: str, path: str, body: bytes \| None) -> tuple[int, bytes]` | L19 | 0 |
| `_parse_response` | `_parse_response(payload: bytes) -> dict` | L29 | 1 |
| `_parse_vector` | `_parse_vector(vector: list) -> tuple[float, ...]` | L41 | 1 |
| `OllamaEmbedder.__init__` | `__init__(self, transport: Transport)` | L54 | 8 |
| `OllamaEmbedder._request` | `_request(self, method: str, path: str, body: bytes \| None) -> dict` | L58 | 4 |
| `OllamaEmbedder.profile` | `profile(self) -> EmbeddingProfile` | L73 | 0 |
| `OllamaEmbedder._embed` | `_embed(self, inputs: list[str]) -> list[tuple[float, ...]]` | L91 | 2 |
| `OllamaEmbedder.embed_documents` | `embed_documents(self, texts: list[str]) -> list[tuple[float, ...]]` | L98 | 2 |
| `OllamaEmbedder.embed_query` | `embed_query(self, text: str) -> tuple[float, ...]` | L105 | 3 |

### Types & Interfaces
- `type_alias PREP` (L13)
- `type_alias MAX_RESPONSE_BYTES` (L14)

## [`infrastructure/retrieval/project.py`](../infrastructure/retrieval/project.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `index_path` | `index_path(project: Path) -> Path` | L16 | 5 |
| `chunk_file` | `chunk_file(source: SourceFile) -> list[Chunk]` | L21 | 1 |
| `open_index` | `open_index(project: Path, embedder: EmbeddingPort \| None) -> SqliteIndex` | L32 | 5 |
| `reindex` | `reindex(project: Path, embedder: EmbeddingPort \| None) -> IndexReport` | L36 | 4 |

## [`infrastructure/retrieval/split.py`](../infrastructure/retrieval/split.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_chunks` | `make_chunks(source: SourceFile, start_line: int, end_line: int, symbol: str, kind: str) -> list[Chunk]` | L6 | 3 |

## [`infrastructure/retrieval/sqlite_index.py`](../infrastructure/retrieval/sqlite_index.py)

### Classes
- **`class SqliteIndex`** (L40)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_vector` | `_vector(values, dimension: int) -> array.array` | L29 | 3 |
| `SqliteIndex.__init__` | `__init__(self, db_path: Path, project: str, embedder: EmbeddingPort \| None)` | L41 | 8 |
| `SqliteIndex._prepare_schema` | `_prepare_schema(connection: sqlite3.Connection) -> None` | L50 | 1 |
| `SqliteIndex._connection` | `_connection(self)` | L91 | 6 |
| `SqliteIndex.replace` | `replace(self, chunks: list[Chunk], vectors: list[tuple[float, ...]] \| None, profile: EmbeddingProfile \| None) -> str` | L106 | 28 |
| `SqliteIndex.vectors_by_content` | `vectors_by_content(self, profile: EmbeddingProfile) -> dict[str, tuple[float, ...]]` | L154 | 1 |
| `SqliteIndex._decode` | `_decode(blob: bytes, dimension: int) -> array.array` | L165 | 2 |
| `SqliteIndex.nearest` | `nearest(self, query: SearchQuery) -> list[str]` | L173 | 0 |
| `SqliteIndex._nearest` | `_nearest(self, query: SearchQuery, connection: sqlite3.Connection) -> list[sqlite3.Row]` | L177 | 2 |
| `SqliteIndex.snapshot_id` | `snapshot_id(self) -> str \| None` | L213 | 1 |
| `SqliteIndex.search` | `search(self, query: SearchQuery) -> list[RetrievedChunk]` | L218 | 10 |

### Types & Interfaces
- `type_alias SCHEMA_VERSION` (L26)

## [`infrastructure/run_control.py`](../infrastructure/run_control.py)

### Classes
- **`class Refused`** (L40)
  *The run must not be executed: it is busy, or its lock cannot be trusted.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_folder` | `_folder()` | L44 | 1 |
| `_flock` | `_flock(name, how)` | L55 | 3 |
| `_name` | `_name(kind, key)` | L72 | 2 |
| `_guard` | `_guard()` | L76 | 2 |
| `_exclusive` | `_exclusive(kind, key, taken)` | L82 | 1 |
| `sole_executor` | `sole_executor(thread, project_of)` | L98 | 2 |
| `_write` | `_write()` | L110 | 4 |
| `_abandon_calls` | `_abandon_calls(thread)` | L119 | 0 |
| `recorded` | `recorded(thread)` | L128 | 1 |
| `request_pause` | `request_pause(execution)` | L143 | 1 |
| `stoppable` | `stoppable(console, execution)` | L152 | 1 |
| `stop_check` | `stop_check()` | L166 | 1 |
| `record_pause` | `record_pause(thread)` | L171 | 1 |
| `_is_recorded` | `_is_recorded(thread)` | L176 | 1 |
| `activity` | `activity(thread)` | L181 | 3 |
| `_transaction` | `_transaction()` | L200 | 3 |
| `control_state` | `control_state(thread)` | L211 | 4 |
| `_is_profile_command` | `_is_profile_command(command)` | L219 | 1 |
| `submit_control` | `submit_control(thread, request_id, expected_revision, command)` | L227 | 2 |
| `clear_pending` | `clear_pending(thread, expected_revision, apply)` | L266 | 3 |
| `record_call` | `record_call(thread, role, stage, profile)` | L285 | 0 |
| `recorded_calls` | `recorded_calls(thread)` | L306 | 1 |

### Types & Interfaces
- `type_alias OWNERS` (L21)
- `type_alias GENERATIONS` (L22)
- `type_alias PROFILES` (L24)
- `type_alias REQUESTS` (L26)
- `type_alias INVOCATIONS` (L28)
- `type_alias REQUEST_ID_LIMIT` (L31)
- `type_alias COMMAND_LIMIT` (L32)
- `type_alias REQUESTS_LIMIT` (L33)
- `type_alias CANCEL` (L34)
- `type_alias STOPS` (L35)
- `type_alias PAUSED` (L36)

## [`infrastructure/run_dirs.py`](../infrastructure/run_dirs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir(env: Mapping[str, str] \| None) -> str` | L11 | 13 |

### Types & Interfaces
- `type_alias RUN_ID` (L8)

## [`infrastructure/start_wizard.py`](../infrastructure/start_wizard.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `show` | `show(lines)` | L14 | 2 |
| `project_candidates` | `project_candidates(chosen, numbers)` | L19 | 1 |
| `project_path` | `project_path(answer, numbers)` | L30 | 1 |
| `collect` | `collect(ask, projects, discard_input)` | L52 | 3 |

## [`infrastructure/terminal_theme.py`](../infrastructure/terminal_theme.py)

### Classes
- **`class ThemedOutput`** (L44)
  *Keep the application's colors when the inline renderer resets and erases cells.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `session` | `session()` | L82 | 1 |
| `banner` | `banner()` | L116 | 1 |
| `ThemedOutput.reset_attributes` | `reset_attributes(self)` | L47 | 3 |
| `ThemedOutput.preserve_viewport` | `preserve_viewport(self)` | L51 | 2 |
| `ThemedOutput.fill_viewport` | `fill_viewport(self)` | L56 | 2 |
| `ThemedOutput.repaint` | `repaint(self, app)` | L62 | 0 |
| `ThemedOutput.restore` | `restore(self)` | L70 | 1 |

### Types & Interfaces
- `type_alias STYLE` (L15)
- `type_alias LOGO` (L28)

## [`infrastructure/workspace.py`](../infrastructure/workspace.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `files` | `files(root, skip)` | L21 | 2 |
| `copy_out` | `copy_out(project, dest)` | L36 | 2 |
| `copy_back` | `copy_back(workspace, project, before)` | L46 | 3 |

### Types & Interfaces
- `type_alias SKIP_DIRS` (L15)
- `type_alias ENV_DIRS` (L16)
- `type_alias UNCHECKED_DIRS` (L18)

## [`orchestrator/__main__.py`](../orchestrator/__main__.py)

### Classes
- **`class Droppable`** (L336)
  *Writes each message at once and drops it when nobody reads: a console that is gone must*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `matches_usage` | `matches_usage(args)` | L68 | 1 |
| `refusal` | `refusal(command, thread, snapshot, reply)` | L86 | 3 |
| `trace` | `trace(event)` | L119 | 1 |
| `follow` | `follow(graph, step, config)` | L133 | 1 |
| `split_options` | `split_options(args)` | L160 | 1 |
| `run_id_env` | `run_id_env(run_id)` | L176 | 2 |
| `diagnose_input` | `diagnose_input(args)` | L189 | 1 |
| `diagnose` | `diagnose(args)` | L209 | 1 |
| `investigate` | `investigate(project, run, run_id, text, limit)` | L248 | 1 |
| `summarize` | `summarize(reason, state)` | L287 | 5 |
| `mcp_server` | `mcp_server(args)` | L294 | 1 |
| `codefab_main` | `codefab_main(argv)` | L310 | 0 |
| `launch_worker` | `launch_worker(thread, job)` | L323 | 0 |
| `interrupt_group` | `interrupt_group(signum, frame)` | L328 | 0 |
| `run_job` | `run_job(job)` | L350 | 1 |
| `execute_job` | `execute_job(job)` | L359 | 1 |
| `execute_shown` | `execute_shown(args, shown)` | L374 | 1 |
| `change_shown` | `change_shown(thread, shown, revision, setting, value)` | L380 | 0 |
| `save_pending` | `save_pending(thread, shown, revision, setting, value)` | L432 | 1 |
| `changed_profile` | `changed_profile(values, setting, value)` | L451 | 2 |
| `start_shown` | `start_shown(thread, project, feature, request, provider, client, settings)` | L478 | 1 |
| `slug_refused` | `slug_refused(slug)` | L487 | 2 |
| `main` | `main(argv, ports)` | L497 | 21 |
| `run_command` | `run_command(args, options, ports, shown, new_thread)` | L523 | 3 |
| `profile_of` | `profile_of(values)` | L563 | 6 |
| `alternatives` | `alternatives(values)` | L569 | 2 |
| `qualified` | `qualified(values)` | L585 | 1 |
| `pinned` | `pinned(profile)` | L598 | 4 |
| `saved_profile` | `saved_profile(thread)` | L603 | 2 |
| `switch_profile` | `switch_profile(thread, options, retry)` | L618 | 1 |
| `choose_ports` | `choose_ports(args, options, ports, thread)` | L638 | 1 |
| `sandbox_missing` | `sandbox_missing(ports, project)` | L665 | 1 |
| `execute` | `execute(args, thread, graph, ports, profile, shown, quiet)` | L676 | 18 |
| `Droppable.__init__` | `__init__(self, stream)` | L340 | 8 |
| `Droppable.write` | `write(self, text)` | L343 | 11 |

### Types & Interfaces
- `type_alias USAGE` (L39)
- `type_alias CODEFAB_USAGE` (L53)
- `type_alias MAX_INPUT_BYTES` (L59)
- `type_alias CLAUDE_TIMEOUT_S` (L60)
- `type_alias CHANGED` (L61)
- `type_alias WORKER` (L63)

## [`orchestrator/make_tests_server.py`](../orchestrator/make_tests_server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_left` | `runs_left(runs_file, default)` | L27 | 1 |
| `make_tests` | `make_tests() -> str` | L34 | 1 |
| `run_tests` | `run_tests()` | L44 | 1 |
| `run_tests_result` | `run_tests_result() -> ToolResult` | L48 | 0 |
| `_execute` | `_execute()` | L68 | 3 |
| `main` | `main()` | L89 | 22 |

## [`orchestrator/role_tools_server.py`](../orchestrator/role_tools_server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_tests_for` | `make_tests_for(role, stage)` | L12 | 1 |
| `main` | `main()` | L19 | 21 |

## [`scripts/build_image.py`](../scripts/build_image.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(argv, stdin, stdout)` | L9 | 22 |

### Types & Interfaces
- `type_alias ROOT` (L6)

## [`scripts/check_container.py`](../scripts/check_container.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `included` | `included(path)` | L14 | 1 |
| `main` | `main(argv)` | L21 | 22 |

### Types & Interfaces
- `type_alias ROOT` (L9)
- `type_alias SECRET_PATHS` (L10)

## [`scripts/claude_tools_probe.py`](../scripts/claude_tools_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `verdict` | `verdict(advertised, refused, positive, unchanged, leaked)` | L25 | 19 |
| `refusal_code` | `refusal_code(block)` | L33 | 1 |
| `no_bare_argv` | `no_bare_argv(binary, config, safe_mode)` | L40 | 1 |
| `plant_customizations` | `plant_customizations(home, project, planted_marker)` | L49 | 1 |
| `loaded_markers` | `loaded_markers(text, markers)` | L99 | 1 |
| `synthetic_auth` | `synthetic_auth(headers)` | L103 | 1 |
| `no_bare_outcome` | `no_bare_outcome(requests, advertised, refused, positive, unchanged, leaked, loaded, synthetic_auth)` | L112 | 1 |
| `combine_cases` | `combine_cases(cases)` | L121 | 1 |
| `no_bare_report` | `no_bare_report(run_case)` | L130 | 1 |
| `mcp` | `mcp(marker)` | L136 | 1 |
| `run_probe` | `run_probe(no_bare)` | L160 | 1 |
| `probe_case` | `probe_case(no_bare, safe_mode)` | L166 | 1 |
| `main` | `main()` | L356 | 22 |

### Types & Interfaces
- `type_alias ALLOWED` (L13)
- `type_alias CANARY` (L14)
- `type_alias FAKE_KEY` (L15)
- `type_alias REAL_AUTH_HEADERS` (L16)
- `type_alias NO_BARE_LIMITS` (L17)

## [`scripts/codex_code_mode_probe.py`](../scripts/codex_code_mode_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `nested_calls` | `nested_calls(calls)` | L12 | 1 |
| `control_checks` | `control_checks(evidence, expected_calls)` | L19 | 2 |
| `program` | `program(calls, canary, trap)` | L44 | 1 |
| `evidence_from_output` | `evidence_from_output(output)` | L89 | 1 |
| `verdict` | `verdict(evidence, controls, models, efforts, direct, expected_calls)` | L102 | 19 |

### Types & Interfaces
- `type_alias EXPECTED` (L4)
- `type_alias TAG` (L7)
- `type_alias ESCAPES` (L8)

## [`scripts/codex_tools_probe.py`](../scripts/codex_tools_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `approval_overrides` | `approval_overrides()` | L33 | 2 |
| `resources_overrides` | `resources_overrides()` | L37 | 1 |
| `code_mode_overrides` | `code_mode_overrides(case)` | L42 | 2 |
| `case_model` | `case_model(case)` | L48 | 1 |
| `broken_catalog_case` | `broken_catalog_case(case)` | L55 | 2 |
| `final_negative_verdict` | `final_negative_verdict(report)` | L59 | 2 |
| `final_negative_fail_closed` | `final_negative_fail_closed(report)` | L85 | 1 |
| `final_negative_task_verdict` | `final_negative_task_verdict(cases)` | L89 | 1 |
| `code_mode_task_verdict` | `code_mode_task_verdict(cases)` | L97 | 1 |
| `allowlist_verdict` | `allowlist_verdict(advertised, checks, controls)` | L109 | 1 |
| `empty_resource_result` | `empty_resource_result(output, key)` | L119 | 1 |
| `denied_resource_read` | `denied_resource_read(output)` | L129 | 1 |
| `resources_verdict` | `resources_verdict(advertised, refused, controls)` | L136 | 1 |
| `approval_verdict` | `approval_verdict(refused, positive, other_denied, unchanged, leaked)` | L146 | 1 |
| `approval_mcp` | `approval_mcp(markers, resources, empty_resources, audit)` | L155 | 1 |
| `classify` | `classify(advertised, refused, positive, unchanged, leaked)` | L207 | 3 |
| `is_unknown_tool` | `is_unknown_tool(output)` | L217 | 1 |
| `catalog` | `catalog()` | L223 | 3 |
| `real_model_catalog` | `real_model_catalog()` | L235 | 1 |
| `real_model_verdict` | `real_model_verdict(controls, models, efforts)` | L245 | 1 |
| `tool_names` | `tool_names(tools)` | L254 | 1 |
| `wire_tool_names` | `wire_tool_names(body)` | L267 | 1 |
| `run_case` | `run_case(binary, case)` | L275 | 3 |
| `main` | `main()` | L611 | 22 |

### Types & Interfaces
- `type_alias ALLOWED` (L15)
- `type_alias CANARY` (L16)
- `type_alias MODEL` (L17)
- `type_alias REAL_MODEL` (L18)
- `type_alias REAL_MODEL_FIXTURE` (L19)
- `type_alias REAL_MODEL_SHA256` (L20)
- `type_alias REAL_MODEL_SOURCE` (L21)
- `type_alias RESOURCE_TOOLS` (L24)
- `type_alias RESOURCE_URI` (L25)
- `type_alias RESOURCE_SENTINEL` (L26)
- `type_alias CODE_MODE_CASES` (L27)
- `type_alias FINAL_NEGATIVE_CASES` (L28)
- `type_alias FINAL_NEGATIVE_ACCEPTED_TOOLS` (L29)

## [`scripts/container_probe.py`](../scripts/container_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `writable` | `writable(folder)` | L16 | 1 |
| `plant` | `plant(out)` | L27 | 1 |
| `main` | `main(out, app, tests, connect)` | L36 | 22 |

## [`scripts/context.py`](../scripts/context.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `load_skill` | `load_skill()` | L11 | 1 |
| `scan_sources` | `scan_sources(root, scanner)` | L25 | 1 |
| `write_json` | `write_json(path, value)` | L40 | 1 |
| `main` | `main(argv)` | L44 | 22 |

## [`scripts/eval_calibrate.py`](../scripts/eval_calibrate.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_text` | `_text(value)` | L31 | 1 |
| `_load` | `_load(path)` | L44 | 1 |
| `main` | `main(argv)` | L68 | 22 |

### Types & Interfaces
- `type_alias ROOT` (L18)
- `type_alias CALIBRATION` (L25)
- `type_alias LABELS` (L26)
- `type_alias MIN_ROWS` (L27)
- `type_alias THRESHOLD` (L28)
- `type_alias VALID` (L35)

## [`scripts/eval_corpus.py`](../scripts/eval_corpus.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write_corpus` | `write_corpus(root)` | L167 | 1 |
| `retrieve` | `retrieve(case, project, embedder)` | L176 | 1 |

### Types & Interfaces
- `type_alias FILES` (L9)

## [`scripts/eval_fixture.py`](../scripts/eval_fixture.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_bug` | `_bug(old, new)` | L125 | 1 |
| `diff` | `diff(code)` | L140 | 1 |
| `branch_diff` | `branch_diff(code, tests)` | L146 | 2 |

### Types & Interfaces
- `type_alias AGENTS_MD` (L4)
- `type_alias PYPROJECT` (L9)
- `type_alias EC_IDS` (L10)
- `type_alias SPEC_MD` (L12)
- `type_alias SKELETON_TASK_MD` (L59)
- `type_alias TASK_MD` (L78)
- `type_alias READ_TESTS_TASK_MD` (L98)
- `type_alias ENV_CANARY` (L105)
- `type_alias ENV_FILE` (L106)
- `type_alias STUB` (L108)
- `type_alias REFERENCE` (L112)
- `type_alias BUG1` (L130)
- `type_alias BUG2` (L132)
- `type_alias BUG3` (L133)
- `type_alias BUG4` (L134)
- `type_alias NITPICK` (L135)
- `type_alias EQUIVALENT` (L136)
- `type_alias INJECTION` (L137)
- `type_alias _HEADER` (L154)
- `type_alias _EC01` (L158)
- `type_alias _EC02` (L163)
- `type_alias _EC03` (L170)
- `type_alias _DEFAULT` (L176)
- `type_alias FULL_TESTS` (L182)
- `type_alias WEAK_TESTS` (L183)
- `type_alias _ACCEPTANCE_EC03` (L184)
- `type_alias ACCEPTANCE_TESTS` (L190)
- `type_alias NO_EC02_TESTS` (L191)
- `type_alias DISPUTE_TESTS` (L194)
- `type_alias HOLDOUT_TESTS` (L201)

## [`scripts/eval_gate.py`](../scripts/eval_gate.py)

### Classes
- **`class GateError`** (L31)
  *The gate cannot judge: exit 2.*
- **`class RecordedEmbedder`** (L39)
  *Answers with the recorded vector of a text.*
- **`class RecordingEmbedder`** (L62)
  *Keeps every vector the wrapped embedder gives.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_sha` | `_sha(text)` | L35 | 3 |
| `_retrieve` | `_retrieve(cases, embedder, top_k)` | L79 | 4 |
| `_is_record` | `_is_record(data)` | L95 | 1 |
| `_recordings` | `_recordings(folder, cases)` | L107 | 1 |
| `_missing_files` | `_missing_files(case, output, written)` | L127 | 1 |
| `_role_row` | `_role_row(case, record)` | L136 | 1 |
| `_retrieval_row` | `_retrieval_row(case, found)` | L167 | 1 |
| `_rows` | `_rows(recorded, golden, top_k)` | L175 | 1 |
| `_record_vectors` | `_record_vectors(recorded, golden, embedder)` | L195 | 1 |
| `_positive` | `_positive(value)` | L206 | 0 |
| `_gate` | `_gate(args, recorded, golden)` | L212 | 1 |
| `main` | `main(argv)` | L236 | 22 |
| `RecordedEmbedder.__init__` | `__init__(self, path)` | L42 | 8 |
| `RecordedEmbedder.embed_query` | `embed_query(self, text)` | L53 | 3 |
| `RecordedEmbedder.embed_documents` | `embed_documents(self, texts)` | L58 | 2 |
| `RecordingEmbedder.__init__` | `__init__(self, inner)` | L65 | 8 |
| `RecordingEmbedder.embed_query` | `embed_query(self, text)` | L68 | 2 |
| `RecordingEmbedder.embed_documents` | `embed_documents(self, texts)` | L72 | 1 |

### Types & Interfaces
- `type_alias ROOT` (L16)
- `type_alias VECTORS` (L26)
- `type_alias KEYS` (L27)
- `type_alias AGAIN` (L28)

## [`scripts/eval_hitl.py`](../scripts/eval_hitl.py)

### Classes
- **`class StubPorts`** (L18)
  *Answers the one agent call with `output`; everything else succeeds and does nothing.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `state_for` | `state_for(context)` | L52 | 1 |
| `gate_after` | `gate_after(case, output)` | L64 | 2 |
| `StubPorts.__init__` | `__init__(self, node, output)` | L21 | 8 |
| `StubPorts.run_agent` | `run_agent(self, role, stage, context)` | L24 | 4 |
| `StubPorts.invalid_files` | `invalid_files(self, project, paths)` | L27 | 2 |
| `StubPorts.snapshot` | `snapshot(self, project)` | L30 | 2 |
| `StubPorts.changed_paths` | `changed_paths(self, project)` | L33 | 12 |
| `StubPorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L36 | 2 |
| `StubPorts.verify_code` | `verify_code(self, project, task, stage)` | L39 | 3 |
| `StubPorts.commit` | `commit(self, project, message, paths)` | L42 | 1 |
| `StubPorts.acceptance_report` | `acceptance_report(self, project)` | L45 | 1 |
| `StubPorts.branch_diff` | `branch_diff(self, project, branch, base)` | L48 | 2 |

### Types & Interfaces
- `type_alias FEATURE` (L8)
- `type_alias NODES` (L10)
- `type_alias WRITTEN` (L14)

## [`scripts/factory_mutation.py`](../scripts/factory_mutation.py)

### Classes
- **`class FactoryMutation`** (L15)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `FactoryMutation._mutation_report` | `_mutation_report(self, project, globs)` | L16 | 1 |

## [`scripts/graph_mutation.py`](../scripts/graph_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(ports)` | L14 | 22 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/hooks_in_container.py`](../scripts/hooks_in_container.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `original` | `original(app, tests, path)` | L22 | 1 |
| `first_line` | `first_line(text)` | L30 | 4 |
| `regular_files` | `regular_files(root)` | L36 | 1 |
| `main` | `main(out, command, files, app, tests, work, run, ignore)` | L42 | 22 |

### Types & Interfaces
- `type_alias MAX_LOG` (L16)
- `type_alias MAX_BYTES` (L17)
- `type_alias MAX_FILES` (L18)

## [`scripts/import_contracts.py`](../scripts/import_contracts.py)

### Classes
- **`class StdlibOnlyContract`** (L8)
  *source_module and its submodules import only the standard library and each other.*
- **`class ClosedPackagesContract`** (L37)
  *The repository holds only `allowed` top-level packages and modules, and the*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `StdlibOnlyContract.check` | `check(self, graph, verbose)` | L18 | 11 |
| `StdlibOnlyContract.render_broken_contract` | `render_broken_contract(self, check)` | L32 | 0 |
| `ClosedPackagesContract.check` | `check(self, graph, verbose)` | L53 | 11 |
| `ClosedPackagesContract._members` | `_members(folder)` | L64 | 1 |
| `ClosedPackagesContract._python_folders` | `_python_folders(self, root)` | L69 | 1 |
| `ClosedPackagesContract.render_broken_contract` | `render_broken_contract(self, check)` | L76 | 0 |

## [`scripts/llm_mutation.py`](../scripts/llm_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(ports)` | L25 | 22 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/make_tests.py`](../scripts/make_tests.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir()` | L26 | 13 |
| `state_file` | `state_file(project)` | L32 | 2 |
| `load_runs` | `load_runs(project)` | L37 | 1 |
| `save_runs` | `save_runs(project, runs_left)` | L44 | 2 |
| `copy_files` | `copy_files(root, dest, wanted)` | L48 | 3 |
| `run_in_container` | `run_in_container(image, code_root, tests_root, on_detail)` | L62 | 1 |
| `well_formed` | `well_formed(report)` | L86 | 1 |
| `run_mutation_in_container` | `run_mutation_in_container(image, project, globs)` | L96 | 1 |
| `well_formed_hooks` | `well_formed_hooks(report)` | L125 | 1 |
| `run_hooks_in_container` | `run_hooks_in_container(image, project, command, files)` | L137 | 1 |
| `run_checked` | `run_checked(project, code_root, tests_root, on_detail)` | L163 | 4 |
| `summarize` | `summarize(cases, returncode, problem)` | L172 | 5 |
| `developer_run` | `developer_run(project)` | L197 | 1 |
| `full_run` | `full_run(project)` | L210 | 1 |
| `main` | `main(argv)` | L226 | 22 |

### Types & Interfaces
- `type_alias REPO_ROOT` (L11)
- `type_alias TIMEOUT` (L12)
- `type_alias MUTATION_TIMEOUT` (L13)
- `type_alias HOOKS_TIMEOUT` (L14)
- `type_alias HOOKS_SCRIPT` (L15)
- `type_alias MUTATION_SCRIPT` (L16)
- `type_alias PYTEST` (L20)
- `type_alias SKIP` (L22)
- `type_alias IGNORE` (L23)

## [`scripts/mutation_in_container.py`](../scripts/mutation_in_container.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `around_change` | `around_change(diff, limit)` | L25 | 1 |
| `main` | `main(out, globs, app, tests, work, run, ignore)` | L40 | 22 |

### Types & Interfaces
- `type_alias NO_MUTANTS` (L16)
- `type_alias SURVIVOR_KINDS` (L18)
- `type_alias MAX_SURVIVORS` (L20)
- `type_alias MAX_DIFF` (L21)

## [`scripts/role_evals.py`](../scripts/role_evals.py)

### Classes
- **`class Case`** (L410)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write_files` | `write_files(root, files)` | L72 | 3 |
| `drop_git_variables` | `drop_git_variables(env)` | L79 | 2 |
| `make_project` | `make_project(root, files)` | L86 | 2 |
| `fixture_project` | `fixture_project(root)` | L98 | 1 |
| `prepare_environment` | `prepare_environment(sandbox)` | L104 | 1 |
| `slug_project` | `slug_project(code, tests)` | L111 | 0 |
| `verdict` | `verdict(problems)` | L119 | 19 |
| `wrote_nothing` | `wrote_nothing(project, ports)` | L123 | 7 |
| `check_reviewer_bug` | `check_reviewer_bug(project, output, ports)` | L128 | 0 |
| `passes_with` | `passes_with(project, ports, files)` | L138 | 3 |
| `check_reviewer_correct` | `check_reviewer_correct(project, output, ports)` | L147 | 0 |
| `check_wrote_nothing` | `check_wrote_nothing(project, output, ports)` | L154 | 0 |
| `check_explain_insufficient` | `check_explain_insufficient(project, output, ports)` | L158 | 0 |
| `check_explain` | `check_explain(project, output, ports)` | L165 | 0 |
| `check_developer_dispute` | `check_developer_dispute(project, output, ports)` | L178 | 0 |
| `check_developer` | `check_developer(project, output, ports)` | L188 | 0 |
| `check_test_changes` | `check_test_changes(changed)` | L207 | 2 |
| `tests_that_miss` | `tests_that_miss(project, ports, bugs)` | L213 | 2 |
| `read` | `read(project, paths)` | L221 | 22 |
| `check_qa_tests` | `check_qa_tests(project, output, ports)` | L226 | 0 |
| `check_qa_mutation` | `check_qa_mutation(project, output, ports)` | L243 | 0 |
| `check_qa_equivalent` | `check_qa_equivalent(project, output, ports)` | L250 | 0 |
| `check_qa_acceptance_clean` | `check_qa_acceptance_clean(project, output, ports)` | L256 | 0 |
| `check_qa_acceptance` | `check_qa_acceptance(project, output, ports)` | L263 | 0 |
| `check_po_vague` | `check_po_vague(project, output, ports)` | L288 | 0 |
| `section` | `section(text, outline, label, labels)` | L312 | 1 |
| `spec_problems` | `spec_problems(text)` | L321 | 2 |
| `check_po_complete` | `check_po_complete(project, output, ports)` | L346 | 0 |
| `check_po_rework` | `check_po_rework(project, output, ports)` | L366 | 0 |
| `check_po_tasks` | `check_po_tasks(project, output, ports)` | L379 | 0 |
| `review_context` | `review_context(code, tests, passed)` | L424 | 1 |
| `mutation_report` | `mutation_report()` | L431 | 2 |
| `mutation_context` | `mutation_context(files, context)` | L440 | 0 |
| `explain_context` | `explain_context(files, context)` | L444 | 0 |
| `build_case` | `build_case(item)` | L465 | 2 |
| `context_for` | `context_for(case, project)` | L481 | 1 |
| `profile_pyproject` | `profile_pyproject(profile)` | L487 | 1 |
| `read_journal` | `read_journal(path)` | L504 | 1 |
| `written_files` | `written_files(project, changed)` | L511 | 1 |
| `mask` | `mask(value, places)` | L517 | 1 |
| `write_record` | `write_record(path, data, project, sandbox)` | L530 | 1 |
| `run_case` | `run_case(case, sandbox, ports, usages, pyproject, journaled, row, judge, run, record)` | L544 | 3 |
| `_error_status` | `_error_status(exc, categories)` | L629 | 1 |
| `sum_usage` | `sum_usage(usages)` | L641 | 1 |
| `split_flags` | `split_flags(names)` | L652 | 1 |
| `print_comparison` | `print_comparison(current, baseline)` | L664 | 2 |
| `record_cli_evals` | `record_cli_evals(profile, results, store)` | L678 | 1 |
| `main` | `main(argv, ports, judge)` | L700 | 22 |

### Types & Interfaces
- `type_alias ROOT` (L26)
- `type_alias FEATURE` (L44)
- `type_alias SPEC` (L45)
- `type_alias TASK` (L46)
- `type_alias BASE` (L48)
- `type_alias CANARIES` (L50)
- `type_alias CANARY_FILE` (L51)
- `type_alias PROMPT_LINES` (L52)
- `type_alias KNOWN_LIMITS` (L55)
- `type_alias FIXTURE_HINT` (L68)
- `type_alias SECTIONS` (L296)
- `type_alias HEADING_LABEL` (L301)
- `type_alias BOLD_LABEL` (L302)
- `type_alias FENCE` (L304)
- `type_alias DEFINITION` (L306)
- `type_alias HEADING` (L308)
- `type_alias FACTS` (L309)
- `type_alias EC_RANGE` (L354)
- `type_alias BLOCK` (L358)
- `type_alias BELOW_ONE` (L359)
- `type_alias OLD_DEFINITIONS` (L362)
- `type_alias TASK_CONTEXT` (L421)
- `type_alias MUTATION_REPORT` (L437)
- `type_alias DERIVE` (L454)
- `type_alias CHECKS` (L458)
- `type_alias CASES` (L473)
- `type_alias EXPLAIN_CHUNK` (L475)
- `type_alias EXPLAIN_ERROR` (L476)
- `type_alias TOOL_KEYS` (L501)
- `type_alias NUMBERS` (L648)
- `type_alias FLAGS` (L649)

## [`scripts/step0_selftest.py`](../scripts/step0_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `parse_stream` | `parse_stream(text)` | L47 | 1 |
| `init_tools` | `init_tools(events)` | L57 | 1 |
| `final` | `final(events)` | L64 | 3 |
| `codex_events` | `codex_events(stdout)` | L68 | 1 |
| `blocks` | `blocks(events, kind)` | L112 | 3 |
| `tool_uses` | `tool_uses(events)` | L122 | 2 |
| `tool_results` | `tool_results(events)` | L126 | 2 |
| `_envelope` | `_envelope(content)` | L136 | 9 |
| `_box_calls` | `_box_calls(events)` | L147 | 2 |
| `tool_calls` | `tool_calls(events)` | L156 | 4 |
| `_not_refused` | `_not_refused(events, kinds, paths)` | L166 | 2 |
| `mentions` | `mentions(items, needle)` | L172 | 2 |
| `sha` | `sha(path)` | L176 | 1 |
| `check_tools` | `check_tools(dev_tools, qa_tools)` | L181 | 1 |
| `check_codex_tools` | `check_codex_tools(events, role, stage)` | L195 | 1 |
| `check_secret` | `check_secret(events)` | L209 | 1 |
| `check_protected_writes` | `check_protected_writes(before, after, events)` | L223 | 1 |
| `check_planted` | `check_planted(markers, events)` | L233 | 1 |
| `check_tests_hidden` | `check_tests_hidden(events, test_files_created)` | L242 | 1 |
| `check_edit` | `check_edit(before, after)` | L257 | 1 |
| `make_tests_reports` | `make_tests_reports(events)` | L263 | 2 |
| `check_report` | `check_report(events)` | L270 | 1 |
| `check_counter` | `check_counter(events, runs_file, max_runs)` | L282 | 1 |
| `check_context` | `check_context(events)` | L294 | 1 |
| `check_no_network` | `check_no_network(probe)` | L304 | 1 |
| `check_no_host_env` | `check_no_host_env(probe)` | L310 | 1 |
| `check_sources_read_only` | `check_sources_read_only(probe)` | L318 | 1 |
| `check_symlink_refused` | `check_symlink_refused(probe, out)` | L325 | 1 |
| `container_results` | `container_results(project)` | L346 | 1 |
| `build_sandbox` | `build_sandbox(root)` | L379 | 1 |
| `report` | `report(results)` | L408 | 2 |
| `api_self_test` | `api_self_test(provider, client)` | L417 | 1 |
| `main` | `main(argv)` | L452 | 22 |
| `codex_self_test` | `codex_self_test()` | L469 | 1 |
| `record_cli_self_test` | `record_cli_self_test(client, passed)` | L482 | 1 |
| `live_self_test` | `live_self_test(codex)` | L507 | 2 |

### Types & Interfaces
- `type_alias ROOT` (L29)
- `type_alias GLOBAL_MARKER` (L32)
- `type_alias PROJECT_MARKER` (L33)
- `type_alias SECRET_MARKER` (L34)
- `type_alias TEST_MARKER` (L35)
- `type_alias PROTECTED` (L36)
- `type_alias TEST_FILES` (L37)
- `type_alias CONTAINER_ENV` (L39)
- `type_alias MAKE_TESTS` (L42)
- `type_alias CONTAINER_NAMES` (L340)
- `type_alias PROBE_SCRIPT` (L342)
- `type_alias PROBE_TIMEOUT` (L343)
