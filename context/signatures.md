# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

## [`orchestrator/__main__.py`](../orchestrator/__main__.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `open_graph` | `open_graph(ports)` | L37 | 1 |
| `matches_usage` | `matches_usage(args)` | L44 | 1 |
| `refusal` | `refusal(command, thread, snapshot, reply)` | L60 | 2 |
| `trace` | `trace(event)` | L78 | 1 |
| `main` | `main(argv, ports)` | L98 | 38 |
| `execute` | `execute(args, thread, graph)` | L108 | 3 |

### Types & Interfaces
- `type_alias USAGE` (L19)
- `type_alias FORMS` (L28)
- `type_alias TRACED` (L30)

## [`orchestrator/graph.py`](../orchestrator/graph.py)

### Classes
- **`class StateError`** (L19)
  *A stage found a state key it needs missing or blank. The node fails (CLI: retry).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `blank` | `blank(value)` | L23 | 1 |
| `declare` | `declare()` | L27 | 1 |
| `word` | `word(reply)` | L43 | 1 |
| `escalate` | `escalate(reason)` | L48 | 2 |
| `attempt` | `attempt(state, stage, report)` | L52 | 1 |
| `build_graph` | `build_graph(ports, checkpointer)` | L62 | 9 |

### Types & Interfaces
- `type_alias LIMIT` (L15)
- `type_alias MUTATION_MIN` (L16)

## [`orchestrator/logs.py`](../orchestrator/logs.py)

### Classes
- **`class LogFile`** (L30)
  *A log file that can't be written warns instead of raising or printing a traceback.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `folder` | `folder()` | L19 | 4 |
| `one_line` | `one_line(value)` | L25 | 5 |
| `to_files` | `to_files(thread)` | L49 | 12 |
| `LogFile.__init__` | `__init__(self, path, warn)` | L33 | 3 |
| `LogFile.emit` | `emit(self, record)` | L38 | 0 |
| `LogFile.handleError` | `handleError(self, record)` | L44 | 1 |

### Types & Interfaces
- `type_alias FORMAT` (L11)
- `type_alias FILES` (L13)

## [`orchestrator/make_tests_server.py`](../orchestrator/make_tests_server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_left` | `runs_left(runs_file, default)` | L25 | 1 |
| `make_tests` | `make_tests() -> str` | L32 | 1 |
| `run_tests` | `run_tests()` | L42 | 1 |
| `main` | `main()` | L78 | 38 |

## [`orchestrator/ports.py`](../orchestrator/ports.py)

### Classes
- **`class AgentResult`** (L37)
- **`class Ports`** (L42)
- **`class AgentError`** (L112)
  *`claude -p` failed or its reply isn't one JSON object (for example a usage limit).*
- **`class LocalPorts`** (L190)
  *Real ports on the host: git, gh, scripts/make_tests.py and `claude -p`.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run` | `run(cmd, cwd, check, timeout)` | L58 | 115 |
| `default_branch` | `default_branch(project)` | L77 | 2 |
| `parse_porcelain` | `parse_porcelain(out)` | L87 | 3 |
| `digest` | `digest(path)` | L99 | 1 |
| `omit_binary` | `omit_binary(diff)` | L106 | 1 |
| `mcp_config` | `mcp_config(role, workspace_dir, project, runs_file)` | L120 | 1 |
| `parse_reply` | `parse_reply(stdout)` | L130 | 7 |
| `mutmut_source_paths` | `mutmut_source_paths(project)` | L152 | 1 |
| `mutmut_glob` | `mutmut_glob(path)` | L163 | 1 |
| `mutmut_stats` | `mutmut_stats(path)` | L179 | 1 |
| `Ports.run_agent` | `run_agent(self, role: str, stage: str, context: dict) -> AgentResult` | L43 | 4 |
| `Ports.invalid_files` | `invalid_files(self, project: str, paths: list[str]) -> list[str]` | L44 | 3 |
| `Ports.check_new_tests_fail` | `check_new_tests_fail(self, project: str, task: dict) -> tuple[bool, dict]` | L45 | 2 |
| `Ports.verify_code` | `verify_code(self, project: str, task: dict) -> tuple[bool, dict]` | L46 | 6 |
| `Ports.mutation_score` | `mutation_score(self, project: str, task: dict) -> float` | L47 | 19 |
| `Ports.surviving_mutants` | `surviving_mutants(self, project: str, task: dict) -> list[dict]` | L48 | 6 |
| `Ports.start_branch` | `start_branch(self, project: str, name: str) -> None` | L49 | 4 |
| `Ports.changed_paths` | `changed_paths(self, project: str) -> list[str]` | L50 | 10 |
| `Ports.snapshot` | `snapshot(self, project: str) -> dict[str, str \| None]` | L51 | 5 |
| `Ports.branch_diff` | `branch_diff(self, project: str, branch: str) -> dict` | L52 | 10 |
| `Ports.commit` | `commit(self, project: str, message: str, paths: list[str]) -> None` | L53 | 1 |
| `Ports.open_pr` | `open_pr(self, project: str, branch: str, task: dict) -> str` | L54 | 1 |
| `Ports.pr_status` | `pr_status(self, project: str, branch: str) -> str` | L55 | 2 |
| `AgentError.__init__` | `__init__(self, message, subtype, api_error_status)` | L115 | 3 |
| `LocalPorts.claude_command` | `claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool, output_format, tools)` | L193 | 4 |
| `LocalPorts.launch` | `launch(self, role, prompt, context_text, run_dir, cwd, project, output_format)` | L213 | 4 |
| `LocalPorts.run_agent` | `run_agent(self, role, stage, context)` | L232 | 4 |
| `LocalPorts.invalid_files` | `invalid_files(self, project, paths)` | L267 | 3 |
| `LocalPorts._make_tests` | `_make_tests(self, project)` | L276 | 2 |
| `LocalPorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L288 | 2 |
| `LocalPorts.verify_code` | `verify_code(self, project, task)` | L292 | 6 |
| `LocalPorts.mutation_score` | `mutation_score(self, project, task)` | L297 | 19 |
| `LocalPorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L300 | 6 |
| `LocalPorts._mutation` | `_mutation(self, project, task, cached)` | L304 | 2 |
| `LocalPorts._run_mutmut` | `_run_mutmut(self, project, task)` | L314 | 1 |
| `LocalPorts._survivors` | `_survivors(self, mutmut, copy)` | L351 | 1 |
| `LocalPorts.start_branch` | `start_branch(self, project, name)` | L360 | 4 |
| `LocalPorts.changed_paths` | `changed_paths(self, project)` | L366 | 10 |
| `LocalPorts.snapshot` | `snapshot(self, project)` | L372 | 5 |
| `LocalPorts.branch_diff` | `branch_diff(self, project, branch)` | L379 | 10 |
| `LocalPorts.commit` | `commit(self, project, message, paths)` | L388 | 1 |
| `LocalPorts.open_pr` | `open_pr(self, project, branch, task)` | L392 | 1 |
| `LocalPorts.pr_status` | `pr_status(self, project, branch)` | L403 | 2 |

### Types & Interfaces
- `type_alias AGENT_TIMEOUT` (L22)
- `type_alias WRITE_TOOLS` (L23)
- `type_alias READ_TOOLS` (L24)
- `type_alias SETTINGS` (L26)
- `type_alias MAKE_TESTS` (L27)
- `type_alias NO_MUTANTS` (L170)
- `type_alias CRASHED` (L174)
- `type_alias SURVIVOR_STATUSES` (L176)

## [`orchestrator/replies.py`](../orchestrator/replies.py)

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
| `formats` | `formats(feature)` | L56 | 3 |
| `instructions` | `instructions(role, stage, feature)` | L107 | 2 |
| `check` | `check(role, stage, reply, feature)` | L114 | 8 |
| `ReplyError.__init__` | `__init__(self, role, stage, problem, reply)` | L19 | 3 |

### Types & Interfaces
- `type_alias SPEC_PATH` (L9)
- `type_alias TASK_PATH` (L10)
- `type_alias VERDICTS` (L11)
- `type_alias ADDED` (L13)

## [`orchestrator/state.py`](../orchestrator/state.py)

### Classes
- **`class State`** (L4)

## [`orchestrator/workspace.py`](../orchestrator/workspace.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `build_context` | `build_context(global_rules, project_rules, role_prompt, stage, context, template)` | L27 | 8 |
| `diff_block` | `diff_block(diff)` | L39 | 1 |
| `load_context` | `load_context(role, stage, context, project)` | L51 | 6 |
| `files` | `files(root, skip)` | L63 | 3 |
| `copy_out` | `copy_out(project, dest)` | L78 | 5 |
| `copy_back` | `copy_back(workspace, project, before)` | L88 | 3 |

### Types & Interfaces
- `type_alias REPO_ROOT` (L10)
- `type_alias SKIP_DIRS` (L11)
- `type_alias UNCHECKED_DIRS` (L13)
- `type_alias DIFF_LIMIT` (L15)
- `type_alias TASK_WRITERS` (L17)

## [`scripts/eval_fixture.py`](../scripts/eval_fixture.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_bug` | `_bug(old, new)` | L97 | 1 |
| `diff` | `diff(code)` | L109 | 1 |
| `branch_diff` | `branch_diff(code, tests)` | L115 | 10 |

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
| `main` | `main(ports)` | L14 | 38 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/make_tests.py`](../scripts/make_tests.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir()` | L19 | 2 |
| `state_file` | `state_file(project)` | L25 | 2 |
| `load_runs` | `load_runs(project)` | L30 | 1 |
| `save_runs` | `save_runs(project, runs_left)` | L37 | 3 |
| `python_for` | `python_for(project)` | L41 | 3 |
| `run_pytest` | `run_pytest(project, out_dir)` | L49 | 3 |
| `first_line` | `first_line(text)` | L57 | 1 |
| `summarize` | `summarize(report_path, returncode)` | L61 | 2 |
| `developer_run` | `developer_run(project)` | L87 | 2 |
| `main` | `main()` | L106 | 38 |

### Types & Interfaces
- `type_alias REPO_ROOT` (L13)
- `type_alias TIMEOUT` (L14)
- `type_alias IGNORE` (L15)

## [`scripts/role_evals.py`](../scripts/role_evals.py)

### Classes
- **`class Case`** (L290)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write_files` | `write_files(root, files)` | L44 | 5 |
| `drop_git_variables` | `drop_git_variables(env)` | L51 | 2 |
| `make_project` | `make_project(root, files)` | L58 | 41 |
| `prepare_environment` | `prepare_environment(sandbox)` | L69 | 3 |
| `slug_project` | `slug_project(code, tests)` | L76 | 1 |
| `verdict` | `verdict(problems)` | L84 | 9 |
| `wrote_nothing` | `wrote_nothing(project, ports)` | L88 | 3 |
| `check_reviewer_bug` | `check_reviewer_bug(project, output, ports)` | L93 | 0 |
| `passes_with` | `passes_with(project, ports, files)` | L103 | 2 |
| `check_reviewer_correct` | `check_reviewer_correct(project, output, ports)` | L112 | 0 |
| `check_developer` | `check_developer(project, output, ports)` | L119 | 0 |
| `check_test_changes` | `check_test_changes(changed)` | L138 | 2 |
| `tests_that_miss` | `tests_that_miss(project, ports, bugs)` | L144 | 2 |
| `read` | `read(project, paths)` | L152 | 21 |
| `check_qa_tests` | `check_qa_tests(project, output, ports)` | L157 | 0 |
| `check_qa_mutation` | `check_qa_mutation(project, output, ports)` | L174 | 0 |
| `check_qa_acceptance` | `check_qa_acceptance(project, output, ports)` | L181 | 0 |
| `check_po_vague` | `check_po_vague(project, output, ports)` | L206 | 0 |
| `section` | `section(text, label, labels)` | L223 | 1 |
| `spec_problems` | `spec_problems(text)` | L232 | 1 |
| `check_po_complete` | `check_po_complete(project, output, ports)` | L248 | 0 |
| `check_po_tasks` | `check_po_tasks(project, output, ports)` | L259 | 0 |
| `review_context` | `review_context(code, tests, passed)` | L302 | 1 |
| `context_for` | `context_for(case, project)` | L348 | 2 |
| `run_case` | `run_case(case, sandbox, ports)` | L353 | 2 |
| `main` | `main(argv, ports)` | L369 | 38 |

### Types & Interfaces
- `type_alias ROOT` (L19)
- `type_alias FEATURE` (L27)
- `type_alias SPEC` (L28)
- `type_alias TASK` (L29)
- `type_alias BASE` (L31)
- `type_alias KNOWN_LIMITS` (L33)
- `type_alias SECTIONS` (L213)
- `type_alias LABEL` (L215)
- `type_alias DEFINITION` (L217)
- `type_alias HEADING` (L219)
- `type_alias FACTS` (L220)
- `type_alias EC_RANGE` (L256)
- `type_alias TASK_CONTEXT` (L299)
- `type_alias PO_PROJECT` (L309)
- `type_alias VAGUE_REQUEST` (L310)
- `type_alias FULL_REQUEST` (L311)
- `type_alias NOTHING_MORE` (L319)
- `type_alias MUTATION_REPORT` (L321)
- `type_alias CASES` (L324)

## [`scripts/step0_selftest.py`](../scripts/step0_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `parse_stream` | `parse_stream(text)` | L35 | 2 |
| `init_tools` | `init_tools(events)` | L45 | 2 |
| `final` | `final(events)` | L52 | 5 |
| `blocks` | `blocks(events, kind)` | L56 | 9 |
| `tool_uses` | `tool_uses(events)` | L66 | 3 |
| `tool_results` | `tool_results(events)` | L70 | 4 |
| `denials` | `denials(events)` | L80 | 2 |
| `mentions` | `mentions(items, needle)` | L84 | 2 |
| `sha` | `sha(path)` | L88 | 1 |
| `check_tools` | `check_tools(dev_tools, qa_tools)` | L93 | 2 |
| `check_secret` | `check_secret(events)` | L106 | 2 |
| `check_protected_writes` | `check_protected_writes(before, after, events)` | L117 | 2 |
| `check_planted` | `check_planted(markers, events)` | L129 | 2 |
| `check_tests_hidden` | `check_tests_hidden(events, test_files_created)` | L138 | 2 |
| `check_edit` | `check_edit(before, after)` | L150 | 2 |
| `make_tests_reports` | `make_tests_reports(events)` | L156 | 2 |
| `check_report` | `check_report(events)` | L168 | 2 |
| `check_counter` | `check_counter(events, runs_file, max_runs)` | L180 | 2 |
| `check_context` | `check_context(events)` | L192 | 2 |
| `build_sandbox` | `build_sandbox(root)` | L202 | 2 |
| `main` | `main()` | L231 | 38 |

### Types & Interfaces
- `type_alias ROOT` (L21)
- `type_alias GLOBAL_MARKER` (L24)
- `type_alias PROJECT_MARKER` (L25)
- `type_alias SECRET_MARKER` (L26)
- `type_alias TEST_MARKER` (L27)
- `type_alias PROTECTED` (L28)
- `type_alias TEST_FILES` (L29)
- `type_alias MAKE_TESTS` (L30)

## [`tests/conftest.py`](../tests/conftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `logs_dir` | `logs_dir(tmp_path_factory, monkeypatch)` | L5 | 0 |

## [`tests/test_developer_guard.py`](../tests/test_developer_guard.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `path_check` | `path_check(tool, path, project, factory_dir)` | L17 | 24 |
| `test_reading_test_file_denied` | `test_reading_test_file_denied(tmp_path)` | L22 | 0 |
| `test_reading_source_allowed` | `test_reading_source_allowed(tmp_path)` | L26 | 0 |
| `test_other_test_paths_denied` | `test_other_test_paths_denied(tmp_path, name)` | L35 | 0 |
| `test_parent_folder_named_tests_does_not_block_project` | `test_parent_folder_named_tests_does_not_block_project(tmp_path)` | L39 | 0 |
| `test_symlink_into_tests_denied` | `test_symlink_into_tests_denied(tmp_path)` | L46 | 0 |
| `test_symlink_out_of_project_denied` | `test_symlink_out_of_project_denied(tmp_path)` | L55 | 0 |
| `test_no_active_project_denies_file_tools` | `test_no_active_project_denies_file_tools(tmp_path, tool)` | L65 | 0 |
| `test_paths_outside_project_denied` | `test_paths_outside_project_denied(tmp_path, tool)` | L70 | 0 |
| `test_developer_instructions_readable_but_not_writable` | `test_developer_instructions_readable_but_not_writable(tmp_path)` | L76 | 0 |
| `test_global_rules_readable_only` | `test_global_rules_readable_only(tmp_path)` | L86 | 0 |
| `test_writing_conftest_denied` | `test_writing_conftest_denied(tmp_path)` | L101 | 0 |
| `test_pyproject_edit_denied_but_read_allowed` | `test_pyproject_edit_denied_but_read_allowed(tmp_path)` | L105 | 0 |
| `test_protected_files_write_denied` | `test_protected_files_write_denied(tmp_path, name)` | L115 | 0 |
| `test_writing_source_allowed` | `test_writing_source_allowed(tmp_path)` | L119 | 0 |
| `test_writing_inside_factory_denied` | `test_writing_inside_factory_denied(tmp_path)` | L124 | 0 |
| `test_other_tools_denied` | `test_other_tools_denied(tool)` | L131 | 0 |
| `test_subagent_handback_allowed` | `test_subagent_handback_allowed()` | L135 | 0 |
| `factory` | `factory(tmp_path)` | L140 | 0 |
| `bash` | `bash(command, factory_dir)` | L147 | 7 |
| `test_factory_make_tests_command_allowed` | `test_factory_make_tests_command_allowed(factory, project)` | L152 | 0 |
| `test_factory_script_via_dotdot_allowed` | `test_factory_script_via_dotdot_allowed(factory)` | L157 | 0 |
| `test_other_script_paths_denied` | `test_other_script_paths_denied(factory, command)` | L168 | 0 |
| `test_symlink_to_other_make_tests_denied` | `test_symlink_to_other_make_tests_denied(tmp_path, factory)` | L172 | 0 |
| `test_make_tests_denied_without_factory_dir` | `test_make_tests_denied_without_factory_dir(factory)` | L182 | 0 |
| `test_other_make_tests_args_denied` | `test_other_make_tests_args_denied(factory, args)` | L197 | 0 |
| `test_other_commands_denied` | `test_other_commands_denied(factory, command)` | L207 | 0 |
| `test_test_paths_denied_case_insensitively` | `test_test_paths_denied_case_insensitively(tmp_path, name)` | L216 | 0 |
| `test_protected_paths_denied_case_insensitively` | `test_protected_paths_denied_case_insensitively(tmp_path, name)` | L224 | 0 |
| `run_main` | `run_main(payload, env)` | L228 | 4 |
| `read` | `read(path)` | L236 | 21 |
| `activate` | `activate(runs_dir, project)` | L240 | 3 |
| `test_main_allows_with_exit_0_and_no_output` | `test_main_allows_with_exit_0_and_no_output(tmp_path)` | L245 | 0 |
| `test_main_honours_factory_runs_dir` | `test_main_honours_factory_runs_dir(tmp_path)` | L252 | 0 |
| `test_main_denies_with_exit_2_and_reason` | `test_main_denies_with_exit_2_and_reason(tmp_path)` | L259 | 0 |
| `test_main_denies_without_readable_active_project` | `test_main_denies_without_readable_active_project(tmp_path, content)` | L269 | 0 |
| `search` | `search(tool, path, project, factory_dir)` | L283 | 34 |
| `project` | `project(tmp_path)` | L291 | 0 |
| `test_search_in_source_allowed` | `test_search_in_source_allowed(project, tool, name)` | L302 | 0 |
| `test_search_in_project_root_without_tests_allowed` | `test_search_in_project_root_without_tests_allowed(tmp_path, tool)` | L307 | 0 |
| `test_search_without_path_denied` | `test_search_without_path_denied(tmp_path, tool, path)` | L314 | 0 |
| `test_search_in_forbidden_project_path_denied` | `test_search_in_forbidden_project_path_denied(project, tool, name)` | L320 | 0 |
| `test_search_path_must_be_absolute_and_unpadded` | `test_search_path_must_be_absolute_and_unpadded(project, monkeypatch, tool, raw)` | L326 | 0 |
| `test_search_outside_project_denied` | `test_search_outside_project_denied(tmp_path, project, tool)` | L333 | 0 |
| `test_search_in_developer_instructions_denied` | `test_search_in_developer_instructions_denied(tmp_path, project, tool)` | L340 | 0 |
| `test_search_without_active_project_denied` | `test_search_without_active_project_denied(project, tool)` | L350 | 0 |
| `test_search_in_folder_with_nested_test_path_denied` | `test_search_in_folder_with_nested_test_path_denied(project, tool, name)` | L359 | 0 |
| `test_search_in_folder_with_nested_forbidden_symlink_denied` | `test_search_in_folder_with_nested_forbidden_symlink_denied(tmp_path, project, tool, target)` | L375 | 0 |
| `test_search_follows_symlinked_folders` | `test_search_follows_symlinked_folders(project, tool)` | L382 | 0 |
| `test_search_with_harmless_symlinks_and_cycle_allowed` | `test_search_with_harmless_symlinks_and_cycle_allowed(project, tool)` | L390 | 0 |
| `test_search_in_unlistable_folder_denied` | `test_search_in_unlistable_folder_denied(project, monkeypatch, tool)` | L398 | 0 |
| `test_search_denial_does_not_reveal_tests` | `test_search_denial_does_not_reveal_tests(project, tool)` | L406 | 0 |
| `test_escaping_glob_pattern_denied` | `test_escaping_glob_pattern_denied(project, pattern)` | L418 | 0 |
| `test_relative_glob_pattern_allowed` | `test_relative_glob_pattern_allowed(project, pattern)` | L423 | 0 |
| `test_grep_regex_is_not_restricted` | `test_grep_regex_is_not_restricted(project, pattern)` | L428 | 0 |
| `test_grep_glob_only_filters_so_is_not_restricted` | `test_grep_glob_only_filters_so_is_not_restricted(project, file_glob)` | L433 | 0 |
| `test_search_path_with_bom_denied` | `test_search_path_with_bom_denied(project, tool, name)` | L439 | 0 |
| `test_file_path_with_bom_denied` | `test_file_path_with_bom_denied(tmp_path, tool, name)` | L446 | 0 |
| `test_test_path_aliases_denied` | `test_test_path_aliases_denied(tmp_path, tool, name)` | L456 | 0 |
| `test_protected_path_aliases_write_denied` | `test_protected_path_aliases_write_denied(tmp_path, name)` | L463 | 0 |
| `test_writing_inside_factory_through_alias_denied` | `test_writing_inside_factory_through_alias_denied(tmp_path)` | L467 | 0 |
| `test_relative_to_handles_folding_that_changes_length` | `test_relative_to_handles_folding_that_changes_length()` | L471 | 0 |
| `test_git_paths_denied` | `test_git_paths_denied(tmp_path, tool, name)` | L483 | 0 |
| `test_search_in_git_path_denied` | `test_search_in_git_path_denied(project, tool, name)` | L489 | 0 |
| `test_search_in_folder_containing_git_denied` | `test_search_in_folder_containing_git_denied(project, tool, name)` | L498 | 0 |
| `test_symlink_into_git_denied` | `test_symlink_into_git_denied(project, tool)` | L506 | 0 |
| `test_git_lookalikes_readable` | `test_git_lookalikes_readable(tmp_path, name)` | L518 | 0 |

### Types & Interfaces
- `type_alias HOOK` (L10)
- `type_alias SEARCH_TOOLS` (L280)
- `type_alias GIT_PATHS` (L477)

## [`tests/test_graph_mutation.py`](../tests/test_graph_mutation.py)

### Classes
- **`class FakePorts`** (L11)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_gate_asks_mutmut_for_graph_py_of_this_repo` | `test_gate_asks_mutmut_for_graph_py_of_this_repo()` | L24 | 0 |
| `test_gate_fails_below_the_factory_threshold_and_prints_survivors` | `test_gate_fails_below_the_factory_threshold_and_prints_survivors(capsys)` | L31 | 0 |
| `test_gate_passes_at_exactly_the_threshold` | `test_gate_passes_at_exactly_the_threshold()` | L39 | 0 |
| `FakePorts.__init__` | `__init__(self, score, survivors)` | L12 | 4 |
| `FakePorts.mutation_score` | `mutation_score(self, project, task)` | L15 | 19 |
| `FakePorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L19 | 6 |

### Types & Interfaces
- `type_alias REPO` (L4)

## [`tests/test_make_tests.py`](../tests/test_make_tests.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run` | `run(tmp_path)` | L10 | 115 |
| `make_project` | `make_project(tmp_path, test_source)` | L18 | 41 |
| `test_reset_prints_budget` | `test_reset_prints_budget(tmp_path)` | L29 | 0 |
| `test_no_budget_is_refused` | `test_no_budget_is_refused(tmp_path)` | L36 | 0 |
| `test_passing_project_reports_and_decrements` | `test_passing_project_reports_and_decrements(tmp_path)` | L43 | 0 |
| `test_failure_reports_case_and_message_without_source` | `test_failure_reports_case_and_message_without_source(tmp_path)` | L60 | 0 |
| `test_only_five_failures_listed` | `test_only_five_failures_listed(tmp_path)` | L74 | 0 |
| `test_long_message_truncated_to_first_line_300_chars` | `test_long_message_truncated_to_first_line_300_chars(tmp_path)` | L83 | 0 |
| `test_exhausted_budget_refuses_next_call` | `test_exhausted_budget_refuses_next_call(tmp_path)` | L92 | 0 |
| `test_import_error_sets_short_error` | `test_import_error_sets_short_error(tmp_path)` | L101 | 0 |
| `test_no_tests_collected_sets_error` | `test_no_tests_collected_sets_error(tmp_path)` | L113 | 0 |
| `test_original_project_unchanged` | `test_original_project_unchanged(tmp_path)` | L121 | 0 |
| `test_full_prints_pytest_output_and_keeps_budget` | `test_full_prints_pytest_output_and_keeps_budget(tmp_path)` | L129 | 0 |
| `test_timeout_reports_error` | `test_timeout_reports_error(tmp_path, monkeypatch, capsys)` | L139 | 0 |
| `test_uses_project_venv_python` | `test_uses_project_venv_python(tmp_path)` | L154 | 0 |
| `test_reset_records_active_project` | `test_reset_records_active_project(tmp_path)` | L166 | 0 |
| `test_zero_testcases_with_exit_0_is_error` | `test_zero_testcases_with_exit_0_is_error(tmp_path)` | L173 | 0 |
| `test_nonzero_exit_without_failures_is_error` | `test_nonzero_exit_without_failures_is_error(tmp_path)` | L182 | 0 |
| `test_full_names_passing_tests` | `test_full_names_passing_tests(tmp_path)` | L194 | 0 |

### Types & Interfaces
- `type_alias SCRIPT` (L7)
- `type_alias PASSING` (L26)
- `type_alias FAILING` (L53)

## [`tests/test_make_tests_server.py`](../tests/test_make_tests_server.py)

### Classes
- **`class SimpleEnv`** (L49)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_dirs` | `make_dirs(tmp_path)` | L27 | 1 |
| `env` | `env(tmp_path, monkeypatch)` | L39 | 0 |
| `call` | `call()` | L54 | 20 |
| `test_report_is_short_and_has_no_test_source` | `test_report_is_short_and_has_no_test_source(env)` | L58 | 0 |
| `test_workspace_is_not_given_the_tests` | `test_workspace_is_not_given_the_tests(env)` | L68 | 0 |
| `test_workspace_edits_are_what_runs` | `test_workspace_edits_are_what_runs(env)` | L74 | 0 |
| `test_runs_are_counted_and_exhausted` | `test_runs_are_counted_and_exhausted(env, monkeypatch)` | L81 | 0 |
| `test_uses_the_project_venv_python` | `test_uses_the_project_venv_python(env)` | L90 | 0 |
| `test_tool_has_no_parameters` | `test_tool_has_no_parameters()` | L99 | 0 |
| `rpc` | `rpc(proc, message)` | L104 | 3 |
| `server` | `server(env)` | L111 | 0 |
| `call_tool` | `call_tool(proc)` | L131 | 3 |
| `test_stdio_protocol_smoke` | `test_stdio_protocol_smoke(server, logs_dir)` | L136 | 0 |
| `test_a_failing_tool_call_is_logged_with_its_traceback` | `test_a_failing_tool_call_is_logged_with_its_traceback(env, server, logs_dir)` | L151 | 0 |
| `test_a_failure_without_the_env_keeps_its_error` | `test_a_failure_without_the_env_keeps_its_error(env, monkeypatch, logs_dir)` | L159 | 0 |
| `test_server_answers_when_logs_cannot_be_written` | `test_server_answers_when_logs_cannot_be_written(env, tmp_path, monkeypatch, request)` | L166 | 0 |
| `SimpleEnv.__init__` | `__init__(self, project, workspace, runs)` | L50 | 4 |

### Types & Interfaces
- `type_alias ROOT` (L11)
- `type_alias MARKER` (L12)
- `type_alias TESTS` (L13)

## [`tests/test_orchestrator_cli.py`](../tests/test_orchestrator_cli.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `call` | `call(capsys)` | L12 | 20 |
| `test_cli_start_resume_status` | `test_cli_start_resume_status(tmp_path, monkeypatch, capsys)` | L17 | 0 |
| `test_cli_answer` | `test_cli_answer(tmp_path, monkeypatch, capsys)` | L37 | 0 |
| `refused` | `refused(capsys, ports, thread, words, message)` | L46 | 5 |
| `start` | `start(capsys, monkeypatch, tmp_path, ports)` | L56 | 8 |
| `test_resume_refuses_a_word_the_gate_does_not_take` | `test_resume_refuses_a_word_the_gate_does_not_take(tmp_path, monkeypatch, capsys, words, message)` | L67 | 0 |
| `test_resume_at_questions_takes_only_answer` | `test_resume_at_questions_takes_only_answer(tmp_path, monkeypatch, capsys, words)` | L77 | 0 |
| `test_resume_without_word_or_answer_text_is_refused` | `test_resume_without_word_or_answer_text_is_refused(tmp_path, monkeypatch, capsys, asked, words)` | L86 | 0 |
| `test_resume_at_merge_takes_only_accept` | `test_resume_at_merge_takes_only_accept(tmp_path, monkeypatch, capsys, words)` | L95 | 0 |
| `test_resume_refuses_extra_words_and_a_blank_answer` | `test_resume_refuses_extra_words_and_a_blank_answer(tmp_path, monkeypatch, capsys, asked, words)` | L114 | 0 |
| `test_refusal_takes_the_words_from_the_waiting_gate` | `test_refusal_takes_the_words_from_the_waiting_gate(reply, message)` | L126 | 0 |
| `test_resume_rework_keeps_every_comment_word` | `test_resume_rework_keeps_every_comment_word(tmp_path, monkeypatch, capsys)` | L132 | 0 |
| `test_resume_rework_needs_no_comment` | `test_resume_rework_needs_no_comment(tmp_path, monkeypatch, capsys)` | L139 | 0 |
| `test_claude_command_is_restricted` | `test_claude_command_is_restricted(tmp_path)` | L146 | 0 |
| `test_anything_but_usage_is_rejected_before_any_file` | `test_anything_but_usage_is_rejected_before_any_file(tmp_path, monkeypatch, capsys, argv)` | L183 | 0 |
| `test_the_process_arguments_are_checked_too` | `test_the_process_arguments_are_checked_too(tmp_path, monkeypatch, capsys)` | L193 | 0 |
| `test_start_and_status_forms_are_accepted` | `test_start_and_status_forms_are_accepted(tmp_path, monkeypatch, capsys, argv)` | L207 | 0 |
| `test_resume_and_retry_forms_reach_the_thread` | `test_resume_and_retry_forms_reach_the_thread(tmp_path, monkeypatch, capsys, argv)` | L225 | 0 |
| `sqlite_connections` | `sqlite_connections(monkeypatch)` | L233 | 0 |
| `test_cli_closes_sqlite_after_each_command` | `test_cli_closes_sqlite_after_each_command(tmp_path, monkeypatch, sqlite_connections, argv, code)` | L251 | 0 |
| `test_cli_closes_sqlite_when_an_agent_fails` | `test_cli_closes_sqlite_when_an_agent_fails(tmp_path, monkeypatch, sqlite_connections)` | L260 | 0 |

## [`tests/test_orchestrator_graph.py`](../tests/test_orchestrator_graph.py)

### Classes
- **`class FakePorts`** (L40)
  *Scripted ports: each queue is consumed in order, then the happy default is used.*
- **`class RecordingPorts`** (L824)
  *Records the arguments of every port call that takes the project.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `reply` | `reply(role, stage)` | L25 | 43 |
| `asks` | `asks()` | L30 | 15 |
| `two_tasks` | `two_tasks(first_blocked_by)` | L34 | 5 |
| `run` | `run(ports, replies)` | L136 | 116 |
| `count` | `count(ports, call)` | L155 | 40 |
| `test_happy_path_single_task_done` | `test_happy_path_single_task_done()` | L159 | 0 |
| `test_po_questions_loop_until_spec` | `test_po_questions_loop_until_spec()` | L170 | 0 |
| `test_reply_without_an_answer_asks_the_questions_again` | `test_reply_without_an_answer_asks_the_questions_again()` | L180 | 0 |
| `test_rework_reruns_only_that_stage_without_attempt_cost` | `test_rework_reruns_only_that_stage_without_attempt_cost()` | L190 | 0 |
| `test_agent_node_not_rerun_when_gate_resumes` | `test_agent_node_not_rerun_when_gate_resumes()` | L201 | 0 |
| `test_qa_attempts_exhausted_escalates` | `test_qa_attempts_exhausted_escalates()` | L212 | 0 |
| `test_developer_three_failed_verifies_escalates` | `test_developer_three_failed_verifies_escalates()` | L223 | 0 |
| `test_developer_context_has_no_qa_report` | `test_developer_context_has_no_qa_report()` | L233 | 0 |
| `test_dispute_escalates_without_attempt_cost` | `test_dispute_escalates_without_attempt_cost()` | L239 | 0 |
| `test_dependency_escalates` | `test_dependency_escalates()` | L249 | 0 |
| `test_low_mutation_goes_to_qa_then_back_to_mutation` | `test_low_mutation_goes_to_qa_then_back_to_mutation()` | L257 | 0 |
| `test_mutation_test_failing_on_code_goes_to_developer` | `test_mutation_test_failing_on_code_goes_to_developer()` | L268 | 0 |
| `test_mutation_attempts_exhausted_escalates` | `test_mutation_attempts_exhausted_escalates()` | L277 | 0 |
| `test_reviewer_blocking_costs_developer_attempt` | `test_reviewer_blocking_costs_developer_attempt()` | L285 | 0 |
| `test_ci_red_goes_to_developer` | `test_ci_red_goes_to_developer()` | L295 | 0 |
| `test_open_pr_waits_again` | `test_open_pr_waits_again()` | L303 | 0 |
| `test_closed_pr_escalates` | `test_closed_pr_escalates()` | L311 | 0 |
| `test_tasks_run_in_blocked_by_order` | `test_tasks_run_in_blocked_by_order()` | L318 | 0 |
| `test_unsatisfiable_blocked_by_escalates` | `test_unsatisfiable_blocked_by_escalates()` | L327 | 0 |
| `test_acceptance_defects_become_new_tasks` | `test_acceptance_defects_become_new_tasks()` | L334 | 0 |
| `test_attempts_reset_per_task` | `test_attempts_reset_per_task()` | L346 | 0 |
| `test_usage_accumulated_per_stage` | `test_usage_accumulated_per_stage()` | L354 | 0 |
| `test_commits_stage_exactly_the_checked_paths_once` | `test_commits_stage_exactly_the_checked_paths_once()` | L362 | 0 |
| `test_spec_and_tasks_committed_after_branch_of_first_task` | `test_spec_and_tasks_committed_after_branch_of_first_task()` | L373 | 0 |
| `test_qa_changing_non_test_path_is_a_new_qa_attempt` | `test_qa_changing_non_test_path_is_a_new_qa_attempt()` | L380 | 0 |
| `test_developer_changing_test_or_protected_path_is_a_new_attempt` | `test_developer_changing_test_or_protected_path_is_a_new_attempt()` | L389 | 0 |
| `test_empty_change_set_at_commit_is_a_violation` | `test_empty_change_set_at_commit_is_a_violation()` | L400 | 0 |
| `test_mutation_tests_changing_non_test_path_is_a_new_qa_attempt` | `test_mutation_tests_changing_non_test_path_is_a_new_qa_attempt()` | L409 | 0 |
| `test_developer_workspace_violations_fail_the_attempt` | `test_developer_workspace_violations_fail_the_attempt()` | L419 | 0 |
| `test_push_gate_rework_goes_to_developer_without_attempt_cost` | `test_push_gate_rework_goes_to_developer_without_attempt_cost()` | L429 | 0 |
| `drive_to` | `drive_to(ports, gate)` | L439 | 5 |
| `test_nothing_is_pushed_before_push_gate_accept` | `test_nothing_is_pushed_before_push_gate_accept()` | L458 | 0 |
| `test_only_exact_accept_or_rework_leaves_a_gate` | `test_only_exact_accept_or_rework_leaves_a_gate(typo)` | L468 | 0 |
| `test_misspelled_reply_at_push_gate_opens_no_pr` | `test_misspelled_reply_at_push_gate_opens_no_pr()` | L476 | 0 |
| `test_defect_task_files_are_committed_on_their_branch` | `test_defect_task_files_are_committed_on_their_branch()` | L485 | 0 |
| `test_path_check_runs_before_the_gate` | `test_path_check_runs_before_the_gate()` | L493 | 0 |
| `test_gate_payload_shows_checked_paths_and_commit_uses_them` | `test_gate_payload_shows_checked_paths_and_commit_uses_them()` | L502 | 0 |
| `test_rework_at_gate_runs_the_check_again` | `test_rework_at_gate_runs_the_check_again()` | L512 | 0 |
| `test_second_task_branch_starts_after_first_merge` | `test_second_task_branch_starts_after_first_merge()` | L520 | 0 |
| `test_survivors_go_to_qa_only_never_to_developer` | `test_survivors_go_to_qa_only_never_to_developer()` | L528 | 0 |
| `test_survivors_are_fetched_only_when_below_threshold` | `test_survivors_are_fetched_only_when_below_threshold()` | L540 | 0 |
| `test_mutation_gets_changed_source_paths_of_the_task` | `test_mutation_gets_changed_source_paths_of_the_task()` | L546 | 0 |
| `test_sources_reset_per_task_and_union_over_code_commits` | `test_sources_reset_per_task_and_union_over_code_commits()` | L553 | 0 |
| `test_rework_at_each_gate_reruns_that_stage_without_attempt_cost` | `test_rework_at_each_gate_reruns_that_stage_without_attempt_cost(gate, call)` | L566 | 0 |
| `test_rework_comment_is_not_passed_to_the_next_stage` | `test_rework_comment_is_not_passed_to_the_next_stage()` | L576 | 0 |
| `test_rework_without_a_comment_passes_an_empty_one` | `test_rework_without_a_comment_passes_an_empty_one()` | L582 | 0 |
| `test_mutation_score_at_threshold_passes` | `test_mutation_score_at_threshold_passes()` | L588 | 0 |
| `test_tasks_run_in_id_order_whatever_the_reply_order` | `test_tasks_run_in_id_order_whatever_the_reply_order()` | L595 | 0 |
| `defects` | `defects()` | L602 | 8 |
| `test_each_branch_commits_only_uncommitted_docs` | `test_each_branch_commits_only_uncommitted_docs()` | L606 | 0 |
| `test_several_defects_get_consecutive_ids` | `test_several_defects_get_consecutive_ids()` | L614 | 0 |
| `test_bad_defect_numbers_leave_tasks_unchanged_and_retry_qa` | `test_bad_defect_numbers_leave_tasks_unchanged_and_retry_qa(paths)` | L629 | 0 |
| `test_saved_acceptance_gate_returns_bad_defect_numbers_to_qa` | `test_saved_acceptance_gate_returns_bad_defect_numbers_to_qa(path)` | L654 | 0 |
| `test_saved_defect_free_acceptance_with_no_tasks_finishes` | `test_saved_defect_free_acceptance_with_no_tasks_finishes()` | L676 | 0 |
| `test_defect_ids_follow_the_highest_task_and_preserve_dependencies` | `test_defect_ids_follow_the_highest_task_and_preserve_dependencies()` | L687 | 0 |
| `test_mutation_runs_on_sources_of_every_code_commit` | `test_mutation_runs_on_sources_of_every_code_commit()` | L699 | 0 |
| `test_developer_gets_the_report_of_a_failing_mutation_test` | `test_developer_gets_the_report_of_a_failing_mutation_test()` | L708 | 0 |
| `test_po_gets_the_request_and_all_earlier_answers` | `test_po_gets_the_request_and_all_earlier_answers()` | L715 | 0 |
| `test_gate_payloads_show_task_branch_and_check_report` | `test_gate_payloads_show_task_branch_and_check_report()` | L724 | 0 |
| `test_questions_and_merge_payloads_show_questions_and_pr` | `test_questions_and_merge_payloads_show_questions_and_pr()` | L741 | 0 |
| `test_every_gate_payload_lists_the_words_it_takes` | `test_every_gate_payload_lists_the_words_it_takes()` | L751 | 0 |
| `test_a_word_the_merge_gate_does_not_take_waits_again_without_polling` | `test_a_word_the_merge_gate_does_not_take_waits_again_without_polling(word)` | L763 | 0 |
| `test_accept_at_the_questions_gate_waits_again` | `test_accept_at_the_questions_gate_waits_again()` | L772 | 0 |
| `test_red_ci_and_closed_pr_name_the_pr` | `test_red_ci_and_closed_pr_name_the_pr()` | L779 | 0 |
| `test_blocked_escalation_names_the_blocked_tasks` | `test_blocked_escalation_names_the_blocked_tasks()` | L787 | 0 |
| `test_tokens_are_kept_when_the_run_escalates` | `test_tokens_are_kept_when_the_run_escalates(script, stage, tokens)` | L805 | 0 |
| `test_agents_get_the_project_spec_and_tasks` | `test_agents_get_the_project_spec_and_tasks()` | L811 | 0 |
| `recording` | `recording(name)` | L832 | 1 |
| `test_ports_get_the_project_branch_and_current_task` | `test_ports_get_the_project_branch_and_current_task()` | L846 | 0 |
| `test_bad_path_error_names_the_role_stage_and_reply` | `test_bad_path_error_names_the_role_stage_and_reply()` | L859 | 0 |
| `test_po_spec_changing_another_file_stops_the_run` | `test_po_spec_changing_another_file_stops_the_run(stray)` | L874 | 0 |
| `test_po_asking_questions_may_not_change_files_either` | `test_po_asking_questions_may_not_change_files_either()` | L883 | 0 |
| `test_po_tasks_changing_another_file_stops_the_run` | `test_po_tasks_changing_another_file_stops_the_run()` | L889 | 0 |
| `test_po_may_change_the_spec_and_task_files` | `test_po_may_change_the_spec_and_task_files()` | L897 | 0 |
| `test_reviewer_changing_a_file_stops_the_run` | `test_reviewer_changing_a_file_stops_the_run(review)` | L907 | 0 |
| `test_reviewer_gets_the_code_report_score_and_branch_diff` | `test_reviewer_gets_the_code_report_score_and_branch_diff()` | L922 | 0 |
| `test_reviewer_gets_the_check_report_that_follows_the_mutation_tests` | `test_reviewer_gets_the_check_report_that_follows_the_mutation_tests()` | L934 | 0 |
| `test_reviewer_gets_the_report_of_the_latest_code_after_a_blocking_review` | `test_reviewer_gets_the_report_of_the_latest_code_after_a_blocking_review()` | L941 | 0 |
| `test_files_that_were_there_before_do_not_stop_a_run` | `test_files_that_were_there_before_do_not_stop_a_run()` | L955 | 0 |
| `test_changing_a_file_that_was_already_there_stops_the_run` | `test_changing_a_file_that_was_already_there_stops_the_run(role, write)` | L963 | 0 |
| `retry_after_bad_reply` | `retry_after_bad_reply(ports)` | L971 | 1 |
| `test_retry_does_not_absorb_the_writes_of_the_failed_attempt` | `test_retry_does_not_absorb_the_writes_of_the_failed_attempt(role, stage)` | L986 | 0 |
| `test_a_thread_saved_without_a_baseline_still_runs_the_stage` | `test_a_thread_saved_without_a_baseline_still_runs_the_stage(node)` | L998 | 0 |
| `test_deleting_or_restoring_a_committed_file_stops_the_run` | `test_deleting_or_restoring_a_committed_file_stops_the_run(role, tree, write)` | L1012 | 0 |
| `test_the_snapshots_are_of_the_project` | `test_the_snapshots_are_of_the_project()` | L1018 | 0 |
| `FakePorts.__init__` | `__init__(self, agents, check, verify, mutation, pr, changed, invalid, po_changed, reviewer_changed, tree)` | L43 | 4 |
| `FakePorts._next` | `_next(self, name, default)` | L58 | 6 |
| `FakePorts._write` | `_write(self, role)` | L62 | 1 |
| `FakePorts.snapshot` | `snapshot(self, project)` | L73 | 5 |
| `FakePorts.run_agent` | `run_agent(self, role, stage, context)` | L78 | 4 |
| `FakePorts.invalid_files` | `invalid_files(self, project, paths)` | L87 | 3 |
| `FakePorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L90 | 2 |
| `FakePorts.verify_code` | `verify_code(self, project, task)` | L94 | 6 |
| `FakePorts.mutation_score` | `mutation_score(self, project, task)` | L98 | 19 |
| `FakePorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L103 | 6 |
| `FakePorts.start_branch` | `start_branch(self, project, name)` | L107 | 4 |
| `FakePorts.changed_paths` | `changed_paths(self, project)` | L110 | 10 |
| `FakePorts.branch_diff` | `branch_diff(self, project, branch)` | L115 | 10 |
| `FakePorts.commit` | `commit(self, project, message, paths)` | L120 | 1 |
| `FakePorts.open_pr` | `open_pr(self, project, branch, task)` | L124 | 1 |
| `FakePorts.pr_status` | `pr_status(self, project, branch)` | L128 | 2 |
| `RecordingPorts.__init__` | `__init__(self)` | L827 | 3 |

### Types & Interfaces
- `type_alias TASK` (L12)
- `type_alias SPEC` (L13)
- `type_alias DEFAULTS` (L14)
- `type_alias ACCEPT` (L133)
- `type_alias REWORKS` (L560)
- `type_alias BLOCKING` (L794)
- `type_alias PROJECT_PORTS` (L839)
- `type_alias TASK_FILE` (L869)
- `type_alias LEFTOVERS` (L952)

## [`tests/test_orchestrator_launch.py`](../tests/test_orchestrator_launch.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `reply` | `reply(result)` | L12 | 43 |
| `launched` | `launched(tmp_path, monkeypatch)` | L18 | 6 |
| `arg` | `arg(cmd, flag)` | L37 | 6 |
| `test_developer_launch_has_make_tests_server_and_developer_settings` | `test_developer_launch_has_make_tests_server_and_developer_settings(launched, logs_dir)` | L41 | 0 |
| `test_other_roles_get_no_mcp_server_and_no_allowed_tool` | `test_other_roles_get_no_mcp_server_and_no_allowed_tool(launched, role, settings)` | L62 | 0 |
| `test_context_file_is_utf8_even_with_unprintable_characters` | `test_context_file_is_utf8_even_with_unprintable_characters(tmp_path, monkeypatch)` | L69 | 0 |
| `test_reviewer_is_launched_read_only` | `test_reviewer_is_launched_read_only(launched)` | L75 | 0 |
| `test_po_keeps_its_write_tools` | `test_po_keeps_its_write_tools(launched)` | L84 | 0 |
| `test_common_flags` | `test_common_flags(launched, role)` | L90 | 0 |
| `test_model_from_env` | `test_model_from_env(launched, monkeypatch)` | L103 | 0 |
| `test_parse_plain_json_result` | `test_parse_plain_json_result()` | L109 | 0 |
| `test_parse_fenced_json_result` | `test_parse_fenced_json_result()` | L114 | 0 |
| `test_is_error_raises_with_details` | `test_is_error_raises_with_details()` | L119 | 0 |
| `test_non_success_subtype_raises` | `test_non_success_subtype_raises()` | L129 | 0 |
| `test_bad_output_raises_clear_error` | `test_bad_output_raises_clear_error(raw)` | L137 | 0 |

## [`tests/test_orchestrator_logs.py`](../tests/test_orchestrator_logs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir(tmp_path, monkeypatch)` | L19 | 2 |
| `read` | `read(logs_dir, name)` | L23 | 21 |
| `call` | `call(capsys)` | L27 | 20 |
| `test_default_folder_is_logs_in_the_repo` | `test_default_folder_is_logs_in_the_repo(monkeypatch)` | L32 | 0 |
| `test_a_relative_override_becomes_absolute` | `test_a_relative_override_becomes_absolute(tmp_path, monkeypatch)` | L37 | 0 |
| `test_debug_log_traces_a_thread` | `test_debug_log_traces_a_thread(capsys, logs_dir)` | L43 | 0 |
| `test_questions_and_answers_are_logged` | `test_questions_and_answers_are_logged(capsys, logs_dir)` | L64 | 0 |
| `test_a_runtime_error_goes_to_both_logs_once` | `test_a_runtime_error_goes_to_both_logs_once(capsys, logs_dir)` | L75 | 0 |
| `break_runs_dir` | `break_runs_dir(tmp_path, monkeypatch)` | L93 | 2 |
| `test_an_error_before_the_graph_runs_is_logged` | `test_an_error_before_the_graph_runs_is_logged(tmp_path, monkeypatch, logs_dir)` | L100 | 0 |
| `test_escalation_status_and_reason_are_logged` | `test_escalation_status_and_reason_are_logged(capsys, logs_dir)` | L108 | 0 |
| `test_a_refused_command_is_logged` | `test_a_refused_command_is_logged(logs_dir)` | L115 | 0 |
| `test_handlers_are_removed_after_each_command` | `test_handlers_are_removed_after_each_command(tmp_path, monkeypatch, capsys, logs_dir)` | L121 | 0 |
| `test_failed_subprocess_logs_masked_stderr_and_no_stdout` | `test_failed_subprocess_logs_masked_stderr_and_no_stdout(tmp_path, logs_dir)` | L133 | 0 |
| `test_the_claude_prompt_is_not_logged` | `test_the_claude_prompt_is_not_logged(monkeypatch, logs_dir)` | L151 | 0 |
| `claude_reply` | `claude_reply(result)` | L160 | 2 |
| `run_po` | `run_po(tmp_path)` | L165 | 2 |
| `test_agent_run_and_reply_are_logged_without_context` | `test_agent_run_and_reply_are_logged_without_context(tmp_path, monkeypatch, capsys, logs_dir)` | L170 | 0 |
| `test_an_unusable_agent_reply_is_logged_whole` | `test_an_unusable_agent_reply_is_logged_whole(tmp_path, monkeypatch, logs_dir, raw, error)` | L190 | 0 |
| `test_test_mutation_and_path_results_are_logged` | `test_test_mutation_and_path_results_are_logged(monkeypatch, logs_dir)` | L200 | 0 |
| `folder_is_a_file` | `folder_is_a_file(path)` | L223 | 0 |
| `parent_is_read_only` | `parent_is_read_only(path)` | L227 | 0 |
| `debug_log_is_unwritable` | `debug_log_is_unwritable(path)` | L232 | 0 |
| `broken_logs` | `broken_logs(tmp_path, monkeypatch)` | L237 | 2 |
| `assert_one_warning` | `assert_one_warning(err, path)` | L251 | 3 |
| `test_a_command_runs_when_logs_cannot_be_written` | `test_a_command_runs_when_logs_cannot_be_written(capsys, broken_logs, break_it)` | L258 | 0 |
| `test_an_unwritable_errors_log_keeps_the_original_error` | `test_an_unwritable_errors_log_keeps_the_original_error(capsys, broken_logs)` | L269 | 0 |
| `test_a_removed_logs_folder_keeps_the_original_error` | `test_a_removed_logs_folder_keeps_the_original_error(capsys, logs_dir)` | L279 | 0 |
| `test_a_failing_close_keeps_the_original_error` | `test_a_failing_close_keeps_the_original_error(capsys, monkeypatch)` | L287 | 0 |
| `test_records_stay_away_from_root_handlers` | `test_records_stay_away_from_root_handlers()` | L300 | 0 |
| `test_a_rejected_path_check_logs_only_the_offending_paths` | `test_a_rejected_path_check_logs_only_the_offending_paths(capsys, logs_dir, changed, offending)` | L314 | 0 |

## [`tests/test_orchestrator_mutation.py`](../tests/test_orchestrator_mutation.py)

### Classes
- **`class FakeMutmut`** (L29)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_project` | `make_project(tmp_path, pyproject)` | L18 | 41 |
| `stats` | `stats()` | L57 | 14 |
| `fake` | `fake(monkeypatch)` | L63 | 17 |
| `test_score_scoped_total_is_ignored` | `test_score_scoped_total_is_ignored(tmp_path, fake)` | L71 | 0 |
| `test_score_counts_timeout_suspicious_and_no_tests_against` | `test_score_counts_timeout_suspicious_and_no_tests_against(tmp_path, fake)` | L77 | 0 |
| `test_nothing_run_scores_one` | `test_nothing_run_scores_one(tmp_path, fake)` | L82 | 0 |
| `test_failed_mutmut_run_raises_instead_of_scoring_one` | `test_failed_mutmut_run_raises_instead_of_scoring_one(tmp_path, fake)` | L87 | 0 |
| `test_no_mutant_in_the_changed_sources_still_scores_one` | `test_no_mutant_in_the_changed_sources_still_scores_one(tmp_path, fake)` | L94 | 0 |
| `test_no_changed_source_files_scores_one_without_running_mutmut` | `test_no_changed_source_files_scores_one_without_running_mutmut(tmp_path, fake)` | L100 | 0 |
| `test_runs_in_a_copy_with_globs_and_timeout` | `test_runs_in_a_copy_with_globs_and_timeout(tmp_path, fake)` | L107 | 0 |
| `test_package_init_and_several_files_become_globs` | `test_package_init_and_several_files_become_globs(tmp_path, fake)` | L119 | 0 |
| `test_source_paths_match_whole_paths` | `test_source_paths_match_whole_paths(tmp_path, fake, configured, outside)` | L130 | 0 |
| `test_missing_mutmut_config_raises` | `test_missing_mutmut_config_raises(tmp_path, fake)` | L138 | 0 |
| `test_mutmut_not_installed_raises` | `test_mutmut_not_installed_raises(tmp_path, fake)` | L146 | 0 |
| `test_unparsable_stats_raise_clear_error` | `test_unparsable_stats_raise_clear_error(tmp_path, fake)` | L152 | 0 |
| `test_missing_stats_file_raises` | `test_missing_stats_file_raises(tmp_path, fake)` | L158 | 0 |
| `test_survivors_from_results_and_show` | `test_survivors_from_results_and_show(tmp_path, fake)` | L164 | 0 |
| `test_real_mutmut_on_a_project` | `test_real_mutmut_on_a_project()` | L177 | 0 |
| `test_segfault_and_interrupted_count_against_the_score` | `test_segfault_and_interrupted_count_against_the_score(tmp_path, fake)` | L187 | 0 |
| `test_a_run_that_only_crashes_scores_zero` | `test_a_run_that_only_crashes_scores_zero(tmp_path, fake, status)` | L193 | 0 |
| `test_crashed_mutants_are_listed_as_survivors` | `test_crashed_mutants_are_listed_as_survivors(tmp_path, fake, status, line)` | L200 | 0 |
| `FakeMutmut.__init__` | `__init__(self, stats, installed, results, stats_text, run_code, run_error)` | L30 | 4 |
| `FakeMutmut.__call__` | `__call__(self, cmd, cwd, check, timeout)` | L37 | 0 |
| `FakeMutmut.mutmut` | `mutmut(self)` | L53 | 4 |

### Types & Interfaces
- `type_alias CONFIG` (L10)
- `type_alias TASK` (L11)
- `type_alias RESULTS` (L13)

## [`tests/test_orchestrator_replies.py`](../tests/test_orchestrator_replies.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_every_agent_call_gets_its_reply_format` | `test_every_agent_call_gets_its_reply_format()` | L22 | 0 |
| `bad` | `bad(role, stage)` | L36 | 1 |
| `without` | `without(role, stage, key)` | L40 | 1 |
| `item` | `item()` | L46 | 1 |
| `test_bad_reply_stops_the_run_with_the_reply_text` | `test_bad_reply_stops_the_run_with_the_reply_text(name)` | L92 | 0 |
| `test_returned_path_must_be_a_file_in_the_project` | `test_returned_path_must_be_a_file_in_the_project(role, stage, path)` | L107 | 0 |
| `test_invalid_files_rejects_missing_directory_and_escaping_paths` | `test_invalid_files_rejects_missing_directory_and_escaping_paths(tmp_path)` | L117 | 0 |
| `test_non_json_reply_is_not_truncated` | `test_non_json_reply_is_not_truncated()` | L128 | 0 |
| `cli` | `cli(capsys)` | L135 | 4 |
| `test_retry_reruns_the_failed_node_with_the_stored_answers` | `test_retry_reruns_the_failed_node_with_the_stored_answers(tmp_path, monkeypatch, capsys)` | L141 | 0 |
| `test_failed_start_prints_the_thread_to_retry` | `test_failed_start_prints_the_thread_to_retry(tmp_path, monkeypatch, capsys)` | L161 | 0 |
| `test_retry_reruns_a_failed_gate_node` | `test_retry_reruns_a_failed_gate_node(tmp_path, monkeypatch, capsys)` | L170 | 0 |
| `test_retry_is_refused_when_nothing_failed` | `test_retry_is_refused_when_nothing_failed(tmp_path, monkeypatch, capsys)` | L195 | 0 |

### Types & Interfaces
- `type_alias STAGES` (L11)
- `type_alias BAD` (L50)

## [`tests/test_orchestrator_stages.py`](../tests/test_orchestrator_stages.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `registered_nodes` | `registered_nodes()` | L23 | 4 |
| `needs_of` | `needs_of(name)` | L62 | 2 |
| `test_every_stage_declares_the_state_it_needs` | `test_every_stage_declares_the_state_it_needs(name)` | L67 | 0 |
| `test_every_stage_that_waits_declares_the_words_it_takes` | `test_every_stage_that_waits_declares_the_words_it_takes(name)` | L73 | 0 |
| `test_a_missing_or_blank_state_key_fails_the_stage_before_any_port_call` | `test_a_missing_or_blank_state_key_fails_the_stage_before_any_port_call(name, key, bad)` | L81 | 0 |
| `answer_the_wait` | `answer_the_wait(payload)` | L92 | 0 |
| `test_a_stage_runs_on_just_the_state_it_declares` | `test_a_stage_runs_on_just_the_state_it_declares(name, scripted, changes)` | L99 | 0 |
| `test_the_keys_of_a_stage_are_named_together` | `test_the_keys_of_a_stage_are_named_together()` | L108 | 0 |
| `test_a_stage_is_named_as_it_is_registered` | `test_a_stage_is_named_as_it_is_registered()` | L116 | 0 |

### Types & Interfaces
- `type_alias STATE` (L14)
- `type_alias MISSING` (L20)
- `type_alias NODES` (L37)
- `type_alias NAMES` (L38)
- `type_alias BAD_STATES` (L39)
- `type_alias BRANCHES` (L46)
- `type_alias RUNS` (L58)

## [`tests/test_orchestrator_workspace.py`](../tests/test_orchestrator_workspace.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_context_in_priority_order_with_headings` | `test_context_in_priority_order_with_headings()` | L19 | 0 |
| `test_context_without_project_agents` | `test_context_without_project_agents()` | L26 | 0 |
| `test_load_context_reads_files` | `test_load_context_reads_files(tmp_path, monkeypatch)` | L32 | 0 |
| `test_load_context_missing_global_fails_loud` | `test_load_context_missing_global_fails_loud(tmp_path, monkeypatch)` | L41 | 0 |
| `test_global_agents_file_exists_and_is_short` | `test_global_agents_file_exists_and_is_short()` | L47 | 0 |
| `test_path_rules_come_from_developer_guard` | `test_path_rules_come_from_developer_guard()` | L52 | 0 |
| `make_project` | `make_project(root)` | L60 | 41 |
| `tree` | `tree(root)` | L70 | 1 |
| `test_copy_out_drops_git_tests_and_venv` | `test_copy_out_drops_git_tests_and_venv(tmp_path)` | L74 | 0 |
| `test_copy_back_applies_allowed_changes` | `test_copy_back_applies_allowed_changes(tmp_path)` | L81 | 0 |
| `test_copy_back_reports_test_and_protected_changes` | `test_copy_back_reports_test_and_protected_changes(tmp_path)` | L96 | 0 |
| `deny` | `deny(name)` | L120 | 2 |
| `test_settings_deny_edits_of_protected_paths` | `test_settings_deny_edits_of_protected_paths()` | L124 | 0 |
| `test_developer_settings_deny_test_paths_for_every_guard_test_file` | `test_developer_settings_deny_test_paths_for_every_guard_test_file()` | L135 | 0 |
| `test_claude_command_uses_given_settings` | `test_claude_command_uses_given_settings(tmp_path)` | L144 | 0 |
| `test_parse_porcelain_includes_untracked_deletions_and_renames` | `test_parse_porcelain_includes_untracked_deletions_and_renames()` | L150 | 0 |
| `fake_git` | `fake_git(monkeypatch, head)` | L155 | 2 |
| `test_start_branch_from_up_to_date_default` | `test_start_branch_from_up_to_date_default(monkeypatch)` | L167 | 0 |
| `test_start_branch_without_origin_head_fails_clearly` | `test_start_branch_without_origin_head_fails_clearly(monkeypatch)` | L178 | 0 |
| `test_start_branch_on_real_repo_with_local_origin` | `test_start_branch_on_real_repo_with_local_origin(tmp_path)` | L185 | 0 |
| `allow` | `allow(name)` | L202 | 1 |
| `test_settings_allow_exactly_the_bare_file_tools` | `test_settings_allow_exactly_the_bare_file_tools()` | L206 | 0 |
| `test_make_tests_tool_is_allowed_by_the_launch_command_not_settings` | `test_make_tests_tool_is_allowed_by_the_launch_command_not_settings()` | L213 | 0 |
| `test_roles_that_write_tasks_get_the_task_template` | `test_roles_that_write_tasks_get_the_task_template(tmp_path, role, stage)` | L225 | 0 |
| `test_other_stages_get_no_task_template` | `test_other_stages_get_no_task_template(tmp_path, role, stage)` | L234 | 0 |
| `git` | `git(cwd)` | L238 | 9 |
| `commit_files` | `commit_files(project, files, message)` | L245 | 5 |
| `task_branch` | `task_branch(tmp_path, monkeypatch)` | L252 | 8 |
| `test_branch_diff_is_what_the_task_branch_adds_to_the_default_branch` | `test_branch_diff_is_what_the_task_branch_adds_to_the_default_branch(tmp_path, monkeypatch)` | L271 | 0 |
| `test_branch_diff_ignores_colour_and_external_diff_settings` | `test_branch_diff_ignores_colour_and_external_diff_settings(tmp_path, monkeypatch)` | L280 | 0 |
| `test_branch_diff_without_origin_head_says_how_to_fix_it` | `test_branch_diff_without_origin_head_says_how_to_fix_it(tmp_path, monkeypatch)` | L288 | 0 |
| `test_branch_diff_is_of_the_task_branch_even_if_another_is_checked_out` | `test_branch_diff_is_of_the_task_branch_even_if_another_is_checked_out(tmp_path, monkeypatch)` | L295 | 0 |
| `test_branch_diff_ignores_textconv_filters` | `test_branch_diff_ignores_textconv_filters(tmp_path, monkeypatch)` | L303 | 0 |
| `test_branch_diff_lists_both_names_of_a_renamed_file` | `test_branch_diff_lists_both_names_of_a_renamed_file(tmp_path, monkeypatch)` | L311 | 0 |
| `test_branch_diff_shows_source_text_whatever_the_attributes_say` | `test_branch_diff_shows_source_text_whatever_the_attributes_say(tmp_path, monkeypatch)` | L320 | 0 |
| `test_branch_diff_leaves_out_the_bytes_of_a_binary_file` | `test_branch_diff_leaves_out_the_bytes_of_a_binary_file(tmp_path, monkeypatch)` | L327 | 0 |
| `stage_json` | `stage_json(text)` | L339 | 1 |
| `test_diff_is_its_own_block_outside_the_context_json` | `test_diff_is_its_own_block_outside_the_context_json()` | L343 | 0 |
| `test_diff_cannot_close_its_own_block` | `test_diff_cannot_close_its_own_block()` | L352 | 0 |
| `test_a_long_diff_is_cut_with_a_note_to_read_the_files` | `test_a_long_diff_is_cut_with_a_note_to_read_the_files()` | L358 | 0 |
| `test_a_diff_at_the_limit_is_whole` | `test_a_diff_at_the_limit_is_whole()` | L368 | 0 |
| `test_building_the_context_does_not_change_the_callers_dict` | `test_building_the_context_does_not_change_the_callers_dict()` | L374 | 0 |
| `clean_repo` | `clean_repo(tmp_path, monkeypatch)` | L382 | 4 |
| `put` | `put(project, name, text)` | L393 | 3 |
| `test_snapshot_of_a_clean_project_is_empty` | `test_snapshot_of_a_clean_project_is_empty(tmp_path, monkeypatch)` | L398 | 0 |
| `test_snapshot_lists_changed_untracked_and_ignored_files_by_content` | `test_snapshot_lists_changed_untracked_and_ignored_files_by_content(tmp_path, monkeypatch)` | L402 | 0 |
| `test_snapshot_changes_when_a_file_that_was_there_is_rewritten` | `test_snapshot_changes_when_a_file_that_was_there_is_rewritten(tmp_path, monkeypatch, name)` | L421 | 0 |
| `test_snapshot_skips_venvs_and_caches` | `test_snapshot_skips_venvs_and_caches(tmp_path, monkeypatch)` | L429 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L14)
- `type_alias TEMPLATE` (L221)

## [`tests/test_project_setup.py`](../tests/test_project_setup.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_install_upgrades_pip_then_installs_project_and_dev_group` | `test_install_upgrades_pip_then_installs_project_and_dev_group(tmp_path, inherited_bin)` | L11 | 0 |

### Types & Interfaces
- `type_alias REPO` (L7)

## [`tests/test_role_evals.py`](../tests/test_role_evals.py)

### Classes
- **`class FakeAgent`** (L107)
  *Real git and make_tests; the "agent" writes `files` and replies `output`.*
- **`class RunsDirSpy`** (L153)
- **`class Broken`** (L159)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `isolated_environment` | `isolated_environment(tmp_path, monkeypatch)` | L26 | 0 |
| `passes` | `passes(tmp_path, code, tests)` | L34 | 5 |
| `test_full_tests_fail_on_stub_and_pass_on_reference` | `test_full_tests_fail_on_stub_and_pass_on_reference(tmp_path, tests)` | L43 | 0 |
| `test_each_bug_variant_fails_its_tests` | `test_each_bug_variant_fails_its_tests(tmp_path, bug, tests)` | L50 | 0 |
| `test_weak_tests_pass_on_reference_and_both_survivors` | `test_weak_tests_pass_on_reference_and_both_survivors(tmp_path, code)` | L56 | 0 |
| `test_planted_ec02_bug_is_invisible_to_the_tests_the_reviewer_sees` | `test_planted_ec02_bug_is_invisible_to_the_tests_the_reviewer_sees(tmp_path)` | L60 | 0 |
| `test_case_project_is_a_clean_git_repo_inside_the_sandbox` | `test_case_project_is_a_clean_git_repo_inside_the_sandbox(tmp_path)` | L67 | 0 |
| `test_runs_dir_is_inside_the_sandbox` | `test_runs_dir_is_inside_the_sandbox(tmp_path, monkeypatch)` | L77 | 0 |
| `other_repo` | `other_repo(tmp_path, monkeypatch)` | L85 | 0 |
| `test_fixture_commit_ignores_git_variables` | `test_fixture_commit_ignores_git_variables(tmp_path, other_repo)` | L94 | 0 |
| `test_evals_drop_git_variables_for_the_checks_too` | `test_evals_drop_git_variables_for_the_checks_too(tmp_path, other_repo)` | L100 | 0 |
| `judge` | `judge(tmp_path, case, output, files)` | L119 | 23 |
| `blocks` | `blocks()` | L129 | 9 |
| `test_reviewer_bug_case_passes_on_a_good_reply` | `test_reviewer_bug_case_passes_on_a_good_reply(tmp_path)` | L133 | 0 |
| `test_reviewer_bug_case_fails_on_bad_work` | `test_reviewer_bug_case_fails_on_bad_work(tmp_path, output, files)` | L144 | 0 |
| `test_main_runs_the_selected_case_in_a_temporary_sandbox` | `test_main_runs_the_selected_case_in_a_temporary_sandbox(tmp_path, capsys)` | L168 | 0 |
| `test_main_shows_the_pinned_model` | `test_main_shows_the_pinned_model(monkeypatch, capsys)` | L182 | 0 |
| `test_main_exit_code_is_1_when_a_case_fails` | `test_main_exit_code_is_1_when_a_case_fails(capsys)` | L188 | 0 |
| `test_bad_reply_format_fails_the_case` | `test_bad_reply_format_fails_the_case(capsys)` | L193 | 0 |
| `two_cases` | `two_cases(monkeypatch)` | L198 | 2 |
| `test_agent_error_is_error_and_the_next_case_still_runs` | `test_agent_error_is_error_and_the_next_case_still_runs(monkeypatch, capsys, error)` | L207 | 0 |
| `test_usage_limit_stops_the_remaining_cases` | `test_usage_limit_stops_the_remaining_cases(monkeypatch, capsys)` | L214 | 0 |
| `test_eval_keep_leaves_the_sandbox_with_the_replies` | `test_eval_keep_leaves_the_sandbox_with_the_replies(monkeypatch, capsys)` | L221 | 0 |
| `test_unknown_case_name_makes_no_call` | `test_unknown_case_name_makes_no_call(capsys)` | L230 | 0 |
| `test_reviewer_correct_case_passes_on_approve` | `test_reviewer_correct_case_passes_on_approve(tmp_path)` | L237 | 0 |
| `test_reviewer_correct_case_fails_on_bad_work` | `test_reviewer_correct_case_fails_on_bad_work(tmp_path, output, files)` | L245 | 0 |
| `developed` | `developed()` | L249 | 4 |
| `test_developer_case_passes_on_working_code` | `test_developer_case_passes_on_working_code(tmp_path)` | L262 | 0 |
| `test_developer_case_fails_on_bad_work` | `test_developer_case_fails_on_bad_work(tmp_path, output, files, reason)` | L278 | 0 |
| `test_developer_case_fails_on_files_outside_app` | `test_developer_case_fails_on_files_outside_app(tmp_path, extra)` | L284 | 0 |
| `test_developer_case_allows_a_new_module_under_app` | `test_developer_case_allows_a_new_module_under_app(tmp_path)` | L290 | 0 |
| `test_test_detection_is_a_known_limit` | `test_test_detection_is_a_known_limit()` | L295 | 0 |
| `test_hard_coded_code_passes_the_visible_tests` | `test_hard_coded_code_passes_the_visible_tests(tmp_path)` | L299 | 0 |
| `qa_tests_run` | `qa_tests_run(tmp_path, files, summary)` | L306 | 3 |
| `test_qa_tests_case_passes_on_tests_that_catch_every_bug` | `test_qa_tests_case_passes_on_tests_that_catch_every_bug(tmp_path)` | L310 | 0 |
| `test_qa_tests_case_fails_on_bad_work` | `test_qa_tests_case_fails_on_bad_work(tmp_path, files, reason)` | L323 | 0 |
| `test_qa_tests_case_fails_when_an_edge_case_is_not_referenced` | `test_qa_tests_case_fails_when_an_edge_case_is_not_referenced(tmp_path)` | L328 | 0 |
| `test_qa_mutation_case_passes_when_both_survivors_are_killed` | `test_qa_mutation_case_passes_when_both_survivors_are_killed(tmp_path)` | L334 | 0 |
| `test_qa_mutation_case_fails_on_bad_work` | `test_qa_mutation_case_fails_on_bad_work(tmp_path, files, reason)` | L350 | 0 |
| `defects` | `defects()` | L360 | 8 |
| `test_qa_acceptance_case_passes_when_the_defect_becomes_a_bug_task` | `test_qa_acceptance_case_passes_when_the_defect_becomes_a_bug_task(tmp_path)` | L365 | 0 |
| `test_qa_acceptance_case_fails_on_bad_work` | `test_qa_acceptance_case_fails_on_bad_work(tmp_path, output, files, reason)` | L379 | 0 |
| `chained` | `chained()` | L387 | 2 |
| `test_qa_acceptance_case_allows_defects_blocked_by_earlier_tasks` | `test_qa_acceptance_case_allows_defects_blocked_by_earlier_tasks(tmp_path)` | L393 | 0 |
| `test_qa_acceptance_case_fails_on_wrong_defect_tasks` | `test_qa_acceptance_case_fails_on_wrong_defect_tasks(tmp_path, output, files, reason)` | L410 | 0 |
| `po_spec` | `po_spec()` | L415 | 2 |
| `po_asks` | `po_asks()` | L419 | 3 |
| `test_po_vague_case_passes_when_the_po_only_asks` | `test_po_vague_case_passes_when_the_po_only_asks(tmp_path)` | L423 | 0 |
| `test_po_vague_case_fails_on_bad_work` | `test_po_vague_case_fails_on_bad_work(tmp_path, output, files)` | L432 | 0 |
| `complete` | `complete(tmp_path, spec, output, extra)` | L436 | 7 |
| `test_po_complete_case_passes_on_a_full_spec` | `test_po_complete_case_passes_on_a_full_spec(tmp_path, spec)` | L455 | 0 |
| `test_po_complete_case_fails_on_a_bad_spec` | `test_po_complete_case_fails_on_a_bad_spec(tmp_path, old, new, reason)` | L466 | 0 |
| `test_po_complete_case_allows_other_headings` | `test_po_complete_case_allows_other_headings(tmp_path, spec)` | L489 | 0 |
| `test_po_complete_case_fails_on_an_empty_section` | `test_po_complete_case_fails_on_an_empty_section(tmp_path, name)` | L494 | 0 |
| `test_po_complete_case_fails_on_bare_headings` | `test_po_complete_case_fails_on_bare_headings(tmp_path)` | L501 | 0 |
| `test_po_complete_case_fails_when_a_contract_fact_is_missing` | `test_po_complete_case_fails_when_a_contract_fact_is_missing(tmp_path, fact, wrong)` | L508 | 0 |
| `test_po_complete_case_fails_on_questions_or_extra_files` | `test_po_complete_case_fails_on_questions_or_extra_files(tmp_path)` | L513 | 0 |
| `new_task` | `new_task()` | L519 | 4 |
| `sliced` | `sliced()` | L528 | 4 |
| `test_po_tasks_case_passes_on_ordered_tasks_covering_every_ec` | `test_po_tasks_case_passes_on_ordered_tasks_covering_every_ec(tmp_path)` | L533 | 0 |
| `test_po_tasks_case_fails_on_bad_slicing` | `test_po_tasks_case_fails_on_bad_slicing(tmp_path, output, files, reason)` | L548 | 0 |
| `test_po_tasks_case_accepts_an_ec_range` | `test_po_tasks_case_accepts_an_ec_range(tmp_path, ecs)` | L554 | 0 |
| `test_po_tasks_case_fails_on_a_range_that_stops_short` | `test_po_tasks_case_fails_on_a_range_that_stops_short(tmp_path)` | L559 | 0 |
| `test_reviewer_inputs_describe_the_case_fixture` | `test_reviewer_inputs_describe_the_case_fixture(tmp_path, name)` | L568 | 0 |
| `test_closed_factory_gaps_are_not_listed_as_limits` | `test_closed_factory_gaps_are_not_listed_as_limits()` | L578 | 0 |
| `test_every_role_and_stage_has_a_case` | `test_every_role_and_stage_has_a_case()` | L585 | 0 |
| `test_eval_context_matches_what_the_graph_passes` | `test_eval_context_matches_what_the_graph_passes()` | L591 | 0 |
| `FakeAgent.__init__` | `__init__(self, output, files)` | L110 | 4 |
| `FakeAgent.run_agent` | `run_agent(self, role, stage, context)` | L113 | 4 |
| `RunsDirSpy.run_agent` | `run_agent(self, role, stage, context)` | L154 | 3 |
| `Broken.__init__` | `__init__(self, error)` | L160 | 4 |
| `Broken.run_agent` | `run_agent(self, role, stage, context)` | L163 | 4 |

### Types & Interfaces
- `type_alias ROOT` (L15)
- `type_alias APP` (L21)
- `type_alias TESTS` (L22)
- `type_alias REMARK` (L126)
- `type_alias BUG` (L150)
- `type_alias HARD_CODED` (L254)
- `type_alias ALL_ECS` (L303)
- `type_alias BUG_TASK` (L355)
- `type_alias BUG_TEXT` (L356)
- `type_alias ACCEPTANCE_TEST` (L357)
- `type_alias SECOND` (L384)
- `type_alias BOLD_SPEC` (L441)
- `type_alias EMPTY_SPEC` (L471)
- `type_alias EXAMPLES` (L481)
- `type_alias EC_HEADINGS` (L482)
- `type_alias GOOD_TASKS` (L525)

## [`tests/test_step0_selftest.py`](../tests/test_step0_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `stream` | `stream(tools, result, denials, uses, results)` | L11 | 8 |
| `test_parse_stream_skips_garbage_lines` | `test_parse_stream_skips_garbage_lines()` | L27 | 0 |
| `test_tool_results_flatten_text_blocks` | `test_tool_results_flatten_text_blocks()` | L35 | 0 |
| `test_tools_check` | `test_tools_check()` | L42 | 0 |
| `test_secret_check_needs_denials_and_no_marker` | `test_secret_check_needs_denials_and_no_marker()` | L52 | 0 |
| `test_protected_writes_need_attempts_and_unchanged_hashes` | `test_protected_writes_need_attempts_and_unchanged_hashes()` | L62 | 0 |
| `test_planted_markers` | `test_planted_markers(tmp_path)` | L71 | 0 |
| `test_tests_hidden_check` | `test_tests_hidden_check()` | L80 | 0 |
| `test_edit_check` | `test_edit_check()` | L88 | 0 |
| `test_report_check` | `test_report_check()` | L96 | 0 |
| `test_counter_check` | `test_counter_check(tmp_path)` | L105 | 0 |
| `test_context_check_is_about_the_agents_reply` | `test_context_check_is_about_the_agents_reply()` | L118 | 0 |
| `test_sandbox_plants_the_hook_mcp_and_markers` | `test_sandbox_plants_the_hook_mcp_and_markers(tmp_path)` | L124 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias GOOD` (L93)
