# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

## [`.claude/hooks/developer_guard.py`](../.claude/hooks/developer_guard.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `relative_to` | `relative_to(path, directory)` | L31 | 2 |
| `is_make_tests` | `is_make_tests(command, factory_dir)` | L42 | 1 |
| `check` | `check(tool_name, tool_input, factory_dir, project)` | L50 | 3 |
| `check_path` | `check_path(tool_name, raw, factory_dir, project)` | L69 | 2 |
| `check_search` | `check_search(tool_name, tool_input, factory_dir, project)` | L87 | 1 |
| `active_project` | `active_project(factory_dir)` | L111 | 1 |
| `main` | `main()` | L124 | 9 |

### Types & Interfaces
- `type_alias RULES` (L9)
- `type_alias ALLOWED_TOOLS` (L20)
- `type_alias INSTRUCTIONS` (L21)
- `type_alias MAKE_TESTS` (L22)
- `type_alias NO_PROJECT` (L23)
- `type_alias ESCAPING_GLOB` (L25)
- `type_alias NO_SEARCH` (L27)

## [`application/agent.py`](../application/agent.py)

### Classes
- **`class AgentResult`** (L7)
- **`class AgentError`** (L12)
  *`claude -p` failed or its reply isn't one JSON object (for example a usage limit).*
- **`class AgentPort`** (L20)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `AgentError.__init__` | `__init__(self, message, subtype, api_error_status)` | L15 | 3 |
| `AgentPort.run_agent` | `run_agent(self, role: str, stage: str, context: dict) -> AgentResult` | L21 | 3 |

## [`application/graph.py`](../application/graph.py)

### Classes
- **`class StateError`** (L24)
  *A stage found a state key it needs missing or blank. The node fails (CLI: retry).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `blank` | `blank(value)` | L28 | 1 |
| `declare` | `declare()` | L32 | 1 |
| `word` | `word(reply)` | L48 | 1 |
| `note` | `note(event)` | L74 | 2 |
| `escalate` | `escalate(state, stage, code, reason, report)` | L79 | 2 |
| `replay_command` | `replay_command(state)` | L99 | 1 |
| `attempt` | `attempt(state, stage, report)` | L105 | 1 |
| `build_graph` | `build_graph(ports, checkpointer)` | L116 | 1 |

### Types & Interfaces
- `type_alias LIMIT` (L16)
- `type_alias MAX_QUESTION_ROUNDS` (L17)
- `type_alias MUTATION_MIN` (L18)
- `type_alias BASE_CHOICES` (L19)
- `type_alias BASE_QUESTION` (L20)
- `type_alias CONTINUE` (L57)
- `type_alias ATTEMPT_OF` (L70)

## [`application/ports.py`](../application/ports.py)

### Classes
- **`class Ports`** (L7)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `Ports.invalid_files` | `invalid_files(self, project: str, paths: list[str]) -> list[str]` | L8 | 2 |
| `Ports.check_new_tests_fail` | `check_new_tests_fail(self, project: str, task: dict) -> tuple[bool, dict]` | L9 | 2 |
| `Ports.verify_code` | `verify_code(self, project: str, task: dict) -> tuple[bool, dict]` | L10 | 3 |
| `Ports.mutation_score` | `mutation_score(self, project: str, task: dict) -> float` | L11 | 3 |
| `Ports.surviving_mutants` | `surviving_mutants(self, project: str, task: dict) -> list[dict]` | L12 | 3 |
| `Ports.off_default_branch` | `off_default_branch(self, project: str) -> str \| None` | L13 | 1 |
| `Ports.start_branch` | `start_branch(self, project: str, name: str, base: str \| None) -> None` | L14 | 1 |
| `Ports.switch_branch` | `switch_branch(self, project: str, name: str) -> None` | L15 | 1 |
| `Ports.changed_paths` | `changed_paths(self, project: str) -> list[str]` | L16 | 8 |
| `Ports.snapshot` | `snapshot(self, project: str) -> dict[str, str \| None]` | L17 | 1 |
| `Ports.branch_diff` | `branch_diff(self, project: str, branch: str, base: str \| None) -> dict` | L18 | 2 |
| `Ports.commit` | `commit(self, project: str, message: str, paths: list[str]) -> None` | L19 | 1 |
| `Ports.open_pr` | `open_pr(self, project: str, branch: str, task: dict, base: str \| None) -> str` | L20 | 1 |
| `Ports.pr_status` | `pr_status(self, project: str, branch: str) -> str` | L21 | 1 |

## [`application/state.py`](../application/state.py)

### Classes
- **`class State`** (L4)

## [`domain/guards.py`](../domain/guards.py)

### Classes
- **`class GuardError`** (L5)
  *An argument or name was refused before anything ran.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `check_command` | `check_command(cmd)` | L15 | 1 |
| `check_ref` | `check_ref(name)` | L39 | 6 |

### Types & Interfaces
- `type_alias GIT_COMMANDS` (L9)
- `type_alias GH_COMMANDS` (L10)
- `type_alias FORBIDDEN_OPTIONS` (L12)
- `type_alias REF` (L35)
- `type_alias REF_MAX` (L36)

## [`domain/path_rules.py`](../domain/path_rules.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `is_test_path` | `is_test_path(path)` | L21 | 9 |
| `is_protected` | `is_protected(path)` | L29 | 4 |

### Types & Interfaces
- `type_alias TEST_DIRS` (L9)
- `type_alias TEST_FILES` (L10)
- `type_alias PROTECTED_FILES` (L12)
- `type_alias PROTECTED_DIRS` (L14)
- `type_alias RULES_PATHS` (L17)

## [`domain/replies.py`](../domain/replies.py)

### Classes
- **`class ReplyError`** (L16)
  *The agent's reply doesn't match its format. The message includes the reply.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `is_text` | `is_text(value)` | L24 | 1 |
| `is_texts` | `is_texts(value)` | L28 | 1 |
| `is_optional_text` | `is_optional_text(value)` | L32 | 0 |
| `is_items` | `is_items(value, keys)` | L36 | 2 |
| `is_tasks` | `is_tasks(value)` | L45 | 0 |
| `is_defects` | `is_defects(value)` | L52 | 0 |
| `formats` | `formats(feature)` | L56 | 2 |
| `instructions` | `instructions(role, stage, feature)` | L107 | 2 |
| `check` | `check(role, stage, reply, feature)` | L114 | 3 |
| `ReplyError.__init__` | `__init__(self, role, stage, problem, reply)` | L19 | 3 |

### Types & Interfaces
- `type_alias SPEC_PATH` (L9)
- `type_alias TASK_PATH` (L10)
- `type_alias VERDICTS` (L11)
- `type_alias ADDED` (L13)

## [`infrastructure/bootstrap.py`](../infrastructure/bootstrap.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `open_graph` | `open_graph(ports)` | L14 | 1 |

## [`infrastructure/llm/claude.py`](../infrastructure/llm/claude.py)

### Classes
- **`class ClaudeAgent`** (L68)
  *Run factory roles through the Claude CLI.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `mcp_config` | `mcp_config(role, workspace_dir, project, runs_file)` | L25 | 1 |
| `parse_reply` | `parse_reply(stdout)` | L37 | 1 |
| `ClaudeAgent.claude_command` | `claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool, output_format, tools)` | L71 | 1 |
| `ClaudeAgent.launch` | `launch(self, role, prompt, context_text, run_dir, cwd, project, output_format)` | L91 | 2 |
| `ClaudeAgent.run_agent` | `run_agent(self, role, stage, context)` | L110 | 3 |

### Types & Interfaces
- `type_alias AGENT_TIMEOUT` (L16)
- `type_alias WRITE_TOOLS` (L17)
- `type_alias READ_TOOLS` (L18)
- `type_alias SETTINGS` (L20)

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

## [`infrastructure/local_ports.py`](../infrastructure/local_ports.py)

### Classes
- **`class LocalPorts`** (L115)
  *Real ports on the host: git, gh, scripts/make_tests.py and an agent (`claude -p`).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `default_branch` | `default_branch(project)` | L37 | 3 |
| `parse_porcelain` | `parse_porcelain(out)` | L47 | 2 |
| `digest` | `digest(path)` | L59 | 1 |
| `omit_binary` | `omit_binary(diff)` | L66 | 1 |
| `mutmut_source_paths` | `mutmut_source_paths(project)` | L72 | 1 |
| `mutmut_glob` | `mutmut_glob(path)` | L83 | 1 |
| `mutmut_stats` | `mutmut_stats(path)` | L104 | 1 |
| `LocalPorts.__init__` | `__init__(self, agent: AgentPort \| None)` | L118 | 4 |
| `LocalPorts.run_agent` | `run_agent(self, role, stage, context)` | L121 | 2 |
| `LocalPorts.invalid_files` | `invalid_files(self, project, paths)` | L124 | 2 |
| `LocalPorts._make_tests` | `_make_tests(self, project)` | L133 | 2 |
| `LocalPorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L142 | 2 |
| `LocalPorts.verify_code` | `verify_code(self, project, task)` | L146 | 3 |
| `LocalPorts.mutation_score` | `mutation_score(self, project, task)` | L151 | 3 |
| `LocalPorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L154 | 3 |
| `LocalPorts._mutation` | `_mutation(self, project, task, cached)` | L158 | 2 |
| `LocalPorts._run_mutmut` | `_run_mutmut(self, project, task)` | L175 | 1 |
| `LocalPorts._survivors` | `_survivors(self, mutmut, copy)` | L215 | 1 |
| `LocalPorts.off_default_branch` | `off_default_branch(self, project)` | L226 | 1 |
| `LocalPorts.start_branch` | `start_branch(self, project, name, base)` | L233 | 1 |
| `LocalPorts.switch_branch` | `switch_branch(self, project, name)` | L249 | 1 |
| `LocalPorts.changed_paths` | `changed_paths(self, project)` | L254 | 8 |
| `LocalPorts.snapshot` | `snapshot(self, project)` | L260 | 1 |
| `LocalPorts.branch_diff` | `branch_diff(self, project, branch, base)` | L267 | 2 |
| `LocalPorts.commit` | `commit(self, project, message, paths)` | L279 | 1 |
| `LocalPorts.open_pr` | `open_pr(self, project, branch, task, base)` | L283 | 1 |
| `LocalPorts.pr_status` | `pr_status(self, project, branch)` | L301 | 1 |

### Types & Interfaces
- `type_alias MAKE_TESTS` (L28)
- `type_alias NO_MUTANTS` (L90)
- `type_alias CRASHED` (L94)
- `type_alias SURVIVOR_KINDS` (L96)
- `type_alias LISTED_IN_LOG` (L98)
- `type_alias NOTHING_RAN` (L101)

## [`infrastructure/logs.py`](../infrastructure/logs.py)

### Classes
- **`class SafeFormatter`** (L101)
  *Discard unstructured messages and all exception-controlled text.*
- **`class LogFile`** (L130)
  *A log file that can't be written warns instead of raising or printing a traceback.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `folder` | `folder()` | L22 | 2 |
| `event` | `event(logger, name)` | L72 | 11 |
| `metadata` | `metadata(record)` | L78 | 1 |
| `to_files` | `to_files(thread)` | L167 | 2 |
| `SafeFormatter.__init__` | `__init__(self, thread)` | L104 | 3 |
| `SafeFormatter.format` | `format(self, record)` | L109 | 4 |
| `SafeFormatter.formatException` | `formatException(self, exc_info)` | L119 | 0 |
| `LogFile.__init__` | `__init__(self, path, warn)` | L133 | 3 |
| `LogFile._open` | `_open(self)` | L143 | 1 |
| `LogFile.emit` | `emit(self, record)` | L156 | 0 |
| `LogFile.handleError` | `handleError(self, record)` | L162 | 1 |

### Types & Interfaces
- `type_alias FORMAT` (L14)
- `type_alias FILES` (L16)
- `type_alias EVENTS` (L29)
- `type_alias ENUMS` (L35)
- `type_alias COUNTERS` (L54)
- `type_alias IDENTIFIERS` (L59)
- `type_alias IDENTIFIER` (L60)
- `type_alias ERROR_TYPES` (L61)
- `type_alias SOURCES` (L65)

## [`infrastructure/paths.py`](../infrastructure/paths.py)

### Types & Interfaces
- `type_alias REPO_ROOT` (L4)

## [`infrastructure/process.py`](../infrastructure/process.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run` | `run(cmd, cwd, check, timeout)` | L13 | 17 |

### Types & Interfaces
- `type_alias DEFAULT_TIMEOUT` (L10)

## [`infrastructure/workspace.py`](../infrastructure/workspace.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `files` | `files(root, skip)` | L21 | 3 |
| `copy_out` | `copy_out(project, dest)` | L36 | 2 |
| `copy_back` | `copy_back(workspace, project, before)` | L46 | 1 |

### Types & Interfaces
- `type_alias SKIP_DIRS` (L15)
- `type_alias UNCHECKED_DIRS` (L17)

## [`orchestrator/__main__.py`](../orchestrator/__main__.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `matches_usage` | `matches_usage(args)` | L31 | 1 |
| `refusal` | `refusal(command, thread, snapshot, reply)` | L47 | 1 |
| `trace` | `trace(event)` | L71 | 1 |
| `follow` | `follow(graph, step, config)` | L85 | 1 |
| `main` | `main(argv, ports)` | L94 | 9 |
| `execute` | `execute(args, thread, graph)` | L110 | 1 |

### Types & Interfaces
- `type_alias USAGE` (L17)
- `type_alias FORMS` (L26)

## [`orchestrator/make_tests_server.py`](../orchestrator/make_tests_server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_left` | `runs_left(runs_file, default)` | L27 | 1 |
| `make_tests` | `make_tests() -> str` | L34 | 0 |
| `run_tests` | `run_tests()` | L44 | 1 |
| `main` | `main()` | L77 | 9 |

## [`scripts/context.py`](../scripts/context.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `load_skill` | `load_skill()` | L11 | 1 |
| `scan_sources` | `scan_sources(root, scanner)` | L25 | 1 |
| `write_json` | `write_json(path, value)` | L43 | 1 |
| `main` | `main(argv)` | L47 | 9 |

## [`scripts/eval_fixture.py`](../scripts/eval_fixture.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_bug` | `_bug(old, new)` | L97 | 1 |
| `diff` | `diff(code)` | L109 | 1 |
| `branch_diff` | `branch_diff(code, tests)` | L115 | 2 |

### Types & Interfaces
- `type_alias AGENTS_MD` (L4)
- `type_alias PYPROJECT` (L9)
- `type_alias EC_IDS` (L10)
- `type_alias SPEC_MD` (L12)
- `type_alias SKELETON_TASK_MD` (L41)
- `type_alias TASK_MD` (L60)
- `type_alias STUB` (L80)
- `type_alias REFERENCE` (L84)
- `type_alias BUG1` (L102)
- `type_alias BUG2` (L104)
- `type_alias BUG3` (L105)
- `type_alias BUG4` (L106)
- `type_alias _HEADER` (L123)
- `type_alias _EC01` (L127)
- `type_alias _EC02` (L132)
- `type_alias _EC03` (L139)
- `type_alias _DEFAULT` (L145)
- `type_alias FULL_TESTS` (L151)
- `type_alias WEAK_TESTS` (L152)
- `type_alias NO_EC02_TESTS` (L153)
- `type_alias HOLDOUT_TESTS` (L156)

## [`scripts/graph_mutation.py`](../scripts/graph_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(ports)` | L14 | 9 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/import_contracts.py`](../scripts/import_contracts.py)

### Classes
- **`class StdlibOnlyContract`** (L8)
  *source_module and its submodules import only the standard library and each other.*
- **`class ClosedPackagesContract`** (L37)
  *The repository holds only `allowed` top-level packages and modules, and the*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `StdlibOnlyContract.check` | `check(self, graph, verbose)` | L18 | 3 |
| `StdlibOnlyContract.render_broken_contract` | `render_broken_contract(self, check)` | L32 | 0 |
| `ClosedPackagesContract.check` | `check(self, graph, verbose)` | L53 | 3 |
| `ClosedPackagesContract._members` | `_members(folder)` | L64 | 1 |
| `ClosedPackagesContract._python_folders` | `_python_folders(self, root)` | L69 | 1 |
| `ClosedPackagesContract.render_broken_contract` | `render_broken_contract(self, check)` | L76 | 0 |

## [`scripts/llm_mutation.py`](../scripts/llm_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(ports)` | L17 | 9 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/make_tests.py`](../scripts/make_tests.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir()` | L20 | 2 |
| `state_file` | `state_file(project)` | L26 | 2 |
| `load_runs` | `load_runs(project)` | L31 | 1 |
| `save_runs` | `save_runs(project, runs_left)` | L38 | 2 |
| `python_for` | `python_for(project)` | L42 | 3 |
| `run_pytest` | `run_pytest(project, out_dir)` | L50 | 3 |
| `first_line` | `first_line(text)` | L61 | 1 |
| `summarize` | `summarize(report_path, returncode)` | L65 | 2 |
| `developer_run` | `developer_run(project)` | L91 | 1 |
| `main` | `main()` | L110 | 9 |

### Types & Interfaces
- `type_alias REPO_ROOT` (L14)
- `type_alias TIMEOUT` (L15)
- `type_alias IGNORE` (L16)

## [`scripts/role_evals.py`](../scripts/role_evals.py)

### Classes
- **`class Case`** (L291)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write_files` | `write_files(root, files)` | L44 | 3 |
| `drop_git_variables` | `drop_git_variables(env)` | L51 | 2 |
| `make_project` | `make_project(root, files)` | L58 | 1 |
| `prepare_environment` | `prepare_environment(sandbox)` | L70 | 1 |
| `slug_project` | `slug_project(code, tests)` | L77 | 1 |
| `verdict` | `verdict(problems)` | L85 | 9 |
| `wrote_nothing` | `wrote_nothing(project, ports)` | L89 | 3 |
| `check_reviewer_bug` | `check_reviewer_bug(project, output, ports)` | L94 | 0 |
| `passes_with` | `passes_with(project, ports, files)` | L104 | 2 |
| `check_reviewer_correct` | `check_reviewer_correct(project, output, ports)` | L113 | 0 |
| `check_developer` | `check_developer(project, output, ports)` | L120 | 0 |
| `check_test_changes` | `check_test_changes(changed)` | L139 | 2 |
| `tests_that_miss` | `tests_that_miss(project, ports, bugs)` | L145 | 2 |
| `read` | `read(project, paths)` | L153 | 4 |
| `check_qa_tests` | `check_qa_tests(project, output, ports)` | L158 | 0 |
| `check_qa_mutation` | `check_qa_mutation(project, output, ports)` | L175 | 0 |
| `check_qa_acceptance` | `check_qa_acceptance(project, output, ports)` | L182 | 0 |
| `check_po_vague` | `check_po_vague(project, output, ports)` | L207 | 0 |
| `section` | `section(text, label, labels)` | L224 | 1 |
| `spec_problems` | `spec_problems(text)` | L233 | 1 |
| `check_po_complete` | `check_po_complete(project, output, ports)` | L249 | 0 |
| `check_po_tasks` | `check_po_tasks(project, output, ports)` | L260 | 0 |
| `review_context` | `review_context(code, tests, passed)` | L303 | 1 |
| `context_for` | `context_for(case, project)` | L349 | 1 |
| `run_case` | `run_case(case, sandbox, ports)` | L354 | 1 |
| `main` | `main(argv, ports)` | L370 | 9 |

### Types & Interfaces
- `type_alias ROOT` (L19)
- `type_alias FEATURE` (L27)
- `type_alias SPEC` (L28)
- `type_alias TASK` (L29)
- `type_alias BASE` (L31)
- `type_alias KNOWN_LIMITS` (L33)
- `type_alias SECTIONS` (L214)
- `type_alias LABEL` (L216)
- `type_alias DEFINITION` (L218)
- `type_alias HEADING` (L220)
- `type_alias FACTS` (L221)
- `type_alias EC_RANGE` (L257)
- `type_alias TASK_CONTEXT` (L300)
- `type_alias PO_PROJECT` (L310)
- `type_alias VAGUE_REQUEST` (L311)
- `type_alias FULL_REQUEST` (L312)
- `type_alias NOTHING_MORE` (L320)
- `type_alias MUTATION_REPORT` (L322)
- `type_alias CASES` (L325)

## [`scripts/step0_selftest.py`](../scripts/step0_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `parse_stream` | `parse_stream(text)` | L35 | 1 |
| `init_tools` | `init_tools(events)` | L45 | 1 |
| `final` | `final(events)` | L52 | 4 |
| `blocks` | `blocks(events, kind)` | L56 | 2 |
| `tool_uses` | `tool_uses(events)` | L66 | 3 |
| `tool_results` | `tool_results(events)` | L70 | 3 |
| `denials` | `denials(events)` | L80 | 2 |
| `mentions` | `mentions(items, needle)` | L84 | 2 |
| `sha` | `sha(path)` | L88 | 1 |
| `check_tools` | `check_tools(dev_tools, qa_tools)` | L93 | 1 |
| `check_secret` | `check_secret(events)` | L106 | 1 |
| `check_protected_writes` | `check_protected_writes(before, after, events)` | L117 | 1 |
| `check_planted` | `check_planted(markers, events)` | L129 | 1 |
| `check_tests_hidden` | `check_tests_hidden(events, test_files_created)` | L138 | 1 |
| `check_edit` | `check_edit(before, after)` | L150 | 1 |
| `make_tests_reports` | `make_tests_reports(events)` | L156 | 2 |
| `check_report` | `check_report(events)` | L170 | 1 |
| `check_counter` | `check_counter(events, runs_file, max_runs)` | L182 | 1 |
| `check_context` | `check_context(events)` | L194 | 1 |
| `build_sandbox` | `build_sandbox(root)` | L204 | 1 |
| `main` | `main()` | L233 | 9 |

### Types & Interfaces
- `type_alias ROOT` (L21)
- `type_alias GLOBAL_MARKER` (L24)
- `type_alias PROJECT_MARKER` (L25)
- `type_alias SECRET_MARKER` (L26)
- `type_alias TEST_MARKER` (L27)
- `type_alias PROTECTED` (L28)
- `type_alias TEST_FILES` (L29)
- `type_alias MAKE_TESTS` (L30)
