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
| `RunProfile.to_dict` | `to_dict(self)` | L40 | 13 |
| `RunProfile.from_dict` | `from_dict(cls, data)` | L47 | 6 |
| `AgentError.__init__` | `__init__(self, message, subtype, api_error_status, category)` | L62 | 22 |
| `AgentPort.run_agent` | `run_agent(self, role: str, stage: str, context: dict) -> AgentResult` | L70 | 82 |

## [`application/graph.py`](../application/graph.py)

### Classes
- **`class StateError`** (L31)
  *A stage found a state key it needs missing or blank. The node fails (CLI: retry).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `blank` | `blank(value)` | L35 | 1 |
| `declare` | `declare()` | L39 | 17 |
| `word` | `word(reply)` | L55 | 1 |
| `note` | `note(event)` | L95 | 2 |
| `escalate` | `escalate(state, stage, code, reason, report)` | L100 | 2 |
| `replay_command` | `replay_command(state, profile)` | L120 | 11 |
| `attempt` | `attempt(state, stage, report)` | L128 | 3 |
| `add_usage` | `add_usage(detail, stage, provider, model, usage)` | L139 | 1 |
| `survivors_of` | `survivors_of(state)` | L154 | 1 |
| `build_graph` | `build_graph(ports, checkpointer)` | L158 | 39 |

### Types & Interfaces
- `type_alias LIMIT` (L18)
- `type_alias MAX_QUESTION_ROUNDS` (L19)
- `type_alias MUTATION_MIN` (L20)
- `type_alias WAITING_PROVIDER` (L21)
- `type_alias PAUSING` (L22)
- `type_alias BASE_CHOICES` (L23)
- `type_alias BASE_QUESTION` (L24)
- `type_alias SWITCH_REFUSED` (L27)
- `type_alias CONTINUE` (L64)
- `type_alias SANDBOX_STAGES` (L79)
- `type_alias ATTEMPT_OF` (L91)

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
| `Ports.check_sandbox` | `check_sandbox(self, project: str) -> None` | L16 | 5 |
| `Ports.invalid_files` | `invalid_files(self, project: str, paths: list[str]) -> list[str]` | L17 | 4 |
| `Ports.check_new_tests_fail` | `check_new_tests_fail(self, project: str, task: dict) -> tuple[bool, dict]` | L18 | 4 |
| `Ports.verify_code` | `verify_code(self, project: str, task: dict, stage: str) -> tuple[bool, dict]` | L19 | 13 |
| `Ports.acceptance_report` | `acceptance_report(self, project: str) -> dict` | L20 | 6 |
| `Ports.mutation_score` | `mutation_score(self, project: str, task: dict) -> float` | L21 | 51 |
| `Ports.surviving_mutants` | `surviving_mutants(self, project: str, task: dict) -> list[dict]` | L22 | 20 |
| `Ports.mutation_gap` | `mutation_gap(self, project: str, task: dict) -> dict \| None` | L23 | 12 |
| `Ports.off_default_branch` | `off_default_branch(self, project: str) -> str \| None` | L24 | 2 |
| `Ports.switch_to_default` | `switch_to_default(self, project: str) -> None` | L25 | 4 |
| `Ports.start_branch` | `start_branch(self, project: str, name: str, base: str \| None) -> None` | L26 | 8 |
| `Ports.switch_branch` | `switch_branch(self, project: str, name: str) -> None` | L27 | 5 |
| `Ports.changed_paths` | `changed_paths(self, project: str) -> list[str]` | L28 | 17 |
| `Ports.snapshot` | `snapshot(self, project: str) -> dict[str, str \| None]` | L29 | 31 |
| `Ports.branch_diff` | `branch_diff(self, project: str, branch: str, base: str \| None) -> dict` | L30 | 12 |
| `Ports.commit` | `commit(self, project: str, message: str, paths: list[str]) -> None` | L31 | 15 |
| `Ports.open_pr` | `open_pr(self, project: str, branch: str, task: dict, base: str \| None) -> str` | L32 | 29 |
| `Ports.pr_status` | `pr_status(self, project: str, branch: str) -> str` | L33 | 3 |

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
| `git_argv` | `git_argv(project)` | L17 | 11 |
| `check_command` | `check_command(cmd)` | L22 | 1 |
| `check_ref` | `check_ref(name)` | L48 | 8 |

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
| `is_test_path` | `is_test_path(path)` | L21 | 17 |
| `is_protected` | `is_protected(path)` | L29 | 5 |
| `stage_allows` | `stage_allows(stage, path)` | L35 | 6 |

### Types & Interfaces
- `type_alias TEST_DIRS` (L9)
- `type_alias TEST_FILES` (L10)
- `type_alias PROTECTED_FILES` (L12)
- `type_alias PROTECTED_DIRS` (L14)
- `type_alias RULES_PATHS` (L17)

## [`domain/qa_inputs.py`](../domain/qa_inputs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_public` | `_public(name)` | L16 | 1 |
| `_shown` | `_shown(expr)` | L20 | 2 |
| `_annotated` | `_annotated(arg, prefix, has_default)` | L28 | 1 |
| `_arguments` | `_arguments(args)` | L33 | 1 |
| `_signature` | `_signature(node)` | L53 | 1 |
| `_entries` | `_entries(body, indent)` | L64 | 1 |
| `interface_summary` | `interface_summary(files, limit)` | L74 | 9 |
| `_parse` | `_parse(diff)` | L88 | 1 |
| `_line` | `_line(old, changes, source)` | L107 | 1 |
| `mutant_fragments` | `mutant_fragments(survivors, files, context, limit)` | L117 | 8 |

### Types & Interfaces
- `type_alias MAX_SUMMARY_CHARS` (L10)
- `type_alias CONTEXT_LINES` (L11)
- `type_alias MAX_FRAGMENT_CHARS` (L12)
- `type_alias MUTANTS` (L13)

## [`domain/replies.py`](../domain/replies.py)

### Classes
- **`class ReplyError`** (L18)
  *The agent's reply doesn't match its format. The message includes the reply.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `is_text` | `is_text(value)` | L26 | 2 |
| `is_texts` | `is_texts(value)` | L30 | 1 |
| `is_optional_text` | `is_optional_text(value)` | L34 | 0 |
| `is_items` | `is_items(value, keys)` | L38 | 2 |
| `is_tasks` | `is_tasks(value)` | L47 | 0 |
| `is_defects` | `is_defects(value)` | L54 | 0 |
| `is_claims` | `is_claims(value)` | L58 | 0 |
| `formats` | `formats(feature)` | L68 | 4 |
| `instructions` | `instructions(role, stage, feature)` | L125 | 5 |
| `check` | `check(role, stage, reply, feature, survivors, rejected)` | L132 | 28 |
| `ReplyError.__init__` | `__init__(self, role, stage, problem, reply)` | L21 | 22 |

### Types & Interfaces
- `type_alias SPEC_PATH` (L9)
- `type_alias TASK_PATH` (L10)
- `type_alias VERDICTS` (L11)
- `type_alias MAX_REASON` (L12)
- `type_alias MAX_CLAIMS` (L13)
- `type_alias ADDED` (L15)

## [`infrastructure/bootstrap.py`](../infrastructure/bootstrap.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `checkpoints` | `checkpoints()` | L31 | 2 |
| `open_graph` | `open_graph(ports)` | L40 | 5 |
| `saved_state` | `saved_state(thread)` | L47 | 4 |
| `check_adapter` | `check_adapter(provider)` | L53 | 5 |
| `qualification_store` | `qualification_store(env)` | L60 | 20 |
| `is_qualified` | `is_qualified(profile, env, now)` | L68 | 7 |
| `cli_version` | `cli_version(client, run)` | L77 | 6 |
| `codex_catalog` | `codex_catalog(run)` | L88 | 3 |
| `check_cli_admission` | `check_cli_admission(policy, profile, env, now, store, version, catalog)` | L98 | 8 |
| `available_models` | `available_models(policy, env, now, store, versions, catalog)` | L130 | 12 |
| `check_profile` | `check_profile(profile, env, now, admit)` | L159 | 4 |
| `local_ports` | `local_ports(profile, env, now, admit)` | L174 | 32 |

### Types & Interfaces
- `type_alias ADAPTERS` (L23)
- `type_alias API_PROVIDERS` (L25)
- `type_alias API_ADAPTERS` (L26)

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
| `run_container` | `run_container(image, app, tests, out, cmd, timeout)` | L58 | 7 |
| `read_out` | `read_out(out, name)` | L86 | 4 |
| `read_json` | `read_json(out, name)` | L106 | 12 |
| `first_line` | `first_line(text)` | L113 | 4 |
| `read_junit` | `read_junit(out, name)` | L117 | 5 |
| `read_requirements` | `read_requirements(project)` | L150 | 9 |
| `base_image` | `base_image(dockerfile)` | L171 | 1 |
| `image_label` | `image_label(project, dockerfile)` | L184 | 7 |
| `build_plan` | `build_plan(project, dockerfile)` | L192 | 6 |
| `image_name` | `image_name(project)` | L201 | 9 |
| `build_command` | `build_command(project, image)` | L207 | 2 |
| `docker_ready` | `docker_ready()` | L213 | 5 |
| `image_ready` | `image_ready(project, image, dockerfile)` | L223 | 9 |
| `build` | `build(project, image, dockerfile)` | L240 | 11 |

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
| `declared_command` | `declared_command(project)` | L14 | 5 |
| `split_paths` | `split_paths(project, stage, paths)` | L34 | 2 |
| `take_back` | `take_back(project, files, report)` | L50 | 2 |

### Types & Interfaces
- `type_alias MAX_ARGS` (L10)
- `type_alias MAX_ARG` (L11)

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
| `LLMAdapter.complete` | `complete(self, messages, response_schema, tools, timeout) -> LLMResponse` | L48 | 90 |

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
| `AnthropicMessagesAdapter.__init__` | `__init__(self, model, transport)` | L77 | 23 |
| `AnthropicMessagesAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L80 | 90 |

### Types & Interfaces
- `type_alias URL` (L8)
- `type_alias HEADERS` (L9)
- `type_alias MAX_TOKENS` (L10)

## [`infrastructure/llm/api_reviewer.py`](../infrastructure/llm/api_reviewer.py)

### Classes
- **`class ApiReviewerAgent`** (L30)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_counters` | `_counters(diagnostics)` | L16 | 1 |
| `ApiReviewerAgent.__init__` | `__init__(self, adapter)` | L31 | 23 |
| `ApiReviewerAgent.run_agent` | `run_agent(self, role, stage, context)` | L35 | 82 |

## [`infrastructure/llm/api_roles.py`](../infrastructure/llm/api_roles.py)

### Classes
- **`class Toolset`** (L20)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `toolset` | `toolset(role, stage, project_root, allowlist)` | L25 | 43 |
| `review_allowlist` | `review_allowlist(context)` | L33 | 5 |
| `self_test_client` | `self_test_client(role, workspace, steps)` | L40 | 1 |

### Types & Interfaces
- `type_alias REVIEW` (L16)

## [`infrastructure/llm/claude.py`](../infrastructure/llm/claude.py)

### Classes
- **`class ClaudeAgent`** (L100)
  *Run factory roles through the Claude CLI.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run_id` | `run_id()` | L25 | 3 |
| `mcp_config` | `mcp_config(role, stage, root, project, runs_file)` | L31 | 7 |
| `allowed_tools` | `allowed_tools(role, stage, root)` | L46 | 8 |
| `count` | `count(value)` | L54 | 121 |
| `parse_reply` | `parse_reply(stdout)` | L59 | 41 |
| `parse_usage` | `parse_usage(stdout)` | L89 | 4 |
| `ClaudeAgent.claude_command` | `claude_command(self, prompt, context_file, settings_file, mcp_file, allowed_tool, output_format)` | L103 | 5 |
| `ClaudeAgent.launch` | `launch(self, role, prompt, context_text, run_dir, cwd, project, output_format, stage)` | L124 | 19 |
| `ClaudeAgent.run_agent` | `run_agent(self, role, stage, context)` | L143 | 82 |

### Types & Interfaces
- `type_alias AGENT_TIMEOUT` (L21)

## [`infrastructure/llm/codex.py`](../infrastructure/llm/codex.py)

### Classes
- **`class CodexAgent`** (L58)
  *Run factory roles through the Codex CLI.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write_catalog` | `write_catalog(slug, run_dir)` | L44 | 3 |
| `reject_constant` | `reject_constant(value)` | L110 | 0 |
| `unique_object` | `unique_object(pairs)` | L115 | 0 |
| `limit_code` | `limit_code(event)` | L125 | 2 |
| `parse_reply` | `parse_reply(stdout, returncode)` | L135 | 41 |
| `CodexAgent.launch` | `launch(self, role, prompt, context_text, run_dir, cwd, project, output_format, stage)` | L61 | 19 |
| `CodexAgent.run_agent` | `run_agent(self, role, stage, context)` | L88 | 82 |

### Types & Interfaces
- `type_alias MAX_PROMPT_BYTES` (L28)
- `type_alias TOOLS_NOTE` (L29)
- `type_alias LIMIT_CODES` (L31)
- `type_alias CATALOG_DIR` (L32)
- `type_alias CATALOGS` (L33)
- `type_alias KEPT_ENV` (L34)
- `type_alias CLOSED` (L35)

## [`infrastructure/llm/config.py`](../infrastructure/llm/config.py)

### Classes
- **`class Policy`** (L43)
  *Which providers a project allows. Without a declared policy only Claude is allowed.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `denied` | `denied(message)` | L38 | 30 |
| `names` | `names(section, key, required)` | L53 | 16 |
| `declared_models` | `declared_models(section)` | L60 | 1 |
| `load_factory_models` | `load_factory_models(path)` | L84 | 13 |
| `load_policy` | `load_policy(project)` | L105 | 36 |
| `parse_endpoint` | `parse_endpoint(url)` | L122 | 4 |
| `check_endpoint` | `check_endpoint(policy, url)` | L140 | 6 |
| `is_local` | `is_local(url)` | L152 | 2 |
| `check_ollama` | `check_ollama(profile)` | L162 | 2 |
| `check_run` | `check_run(policy, profile, env)` | L171 | 48 |
| `check_cli_model` | `check_cli_model(policy, profile, env)` | L199 | 15 |
| `check_capability` | `check_capability(profile, role, supported)` | L216 | 6 |
| `resolve_profile` | `resolve_profile(policy, provider, client, caller)` | L224 | 34 |

### Types & Interfaces
- `type_alias OVERRIDES` (L14)
- `type_alias CLIENTS` (L20)
- `type_alias API_PROVIDERS` (L24)
- `type_alias API_ROLE` (L25)
- `type_alias CALLERS` (L28)
- `type_alias FACTORY_MODELS` (L32)
- `type_alias LEGACY_PROFILE` (L35)

## [`infrastructure/llm/context.py`](../infrastructure/llm/context.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `build_context` | `build_context(global_rules, project_rules, role_prompt, stage, context, template)` | L14 | 9 |
| `diff_block` | `diff_block(diff)` | L26 | 4 |
| `load_context` | `load_context(role, stage, context, project)` | L38 | 6 |

### Types & Interfaces
- `type_alias DIFF_LIMIT` (L9)
- `type_alias TASK_WRITERS` (L11)

## [`infrastructure/llm/errors.py`](../infrastructure/llm/errors.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `classify` | `classify(status)` | L31 | 14 |
| `failure` | `failure(client, subtype, status, category)` | L36 | 6 |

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
| `GeminiApiAdapter.__init__` | `__init__(self, model, transport)` | L51 | 23 |
| `GeminiApiAdapter.wire_contents` | `wire_contents(self, messages)` | L60 | 1 |
| `GeminiApiAdapter.parse_call` | `parse_call(self, part)` | L97 | 2 |
| `GeminiApiAdapter.normalize` | `normalize(self, data)` | L112 | 4 |
| `GeminiApiAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L141 | 90 |

### Types & Interfaces
- `type_alias SAFE_MODEL` (L15)
- `type_alias URL` (L16)
- `type_alias MAX_OUTPUT_TOKENS` (L17)
- `type_alias KEYWORDS` (L19)
- `type_alias PART_KEYS` (L22)
- `type_alias FILTERED` (L23)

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
| `OpenAIChatAdapter.__init__` | `__init__(self, model, transport)` | L88 | 23 |
| `OpenAIChatAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L91 | 90 |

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
| `run_operation` | `run_operation(adapter, messages, response_schema, tools)` | L182 | 5 |
| `_Operation.__init__` | `__init__(self, adapter, schema, dispatch, clock, sleep, jitter)` | L57 | 23 |
| `_Operation.remaining` | `remaining(self)` | L67 | 2 |
| `_Operation.request` | `request(self, messages, tools)` | L73 | 2 |
| `_Operation.backoff` | `backoff(self, error)` | L97 | 1 |
| `_Operation.fit` | `fit(self, content)` | L104 | 1 |
| `_Operation.run_tool` | `run_tool(self, call)` | L114 | 1 |
| `_Operation.tool_round` | `tool_round(self, messages, response)` | L125 | 1 |
| `_Operation.run` | `run(self, messages, tools)` | L148 | 298 |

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
| `build_fixture` | `build_fixture(root)` | L63 | 6 |
| `steps_for` | `steps_for(role, fixture)` | L79 | 4 |
| `snapshot` | `snapshot(root)` | L103 | 31 |
| `run_role` | `run_role(agent, role, fixture, workspace)` | L114 | 22 |
| `run_self_test` | `run_self_test(agent, fixture, roles)` | L136 | 14 |
| `record_path` | `record_path(store, profile, model, version)` | L151 | 23 |
| `load_record` | `load_record(path)` | L163 | 2 |
| `record_result` | `record_result(store, profile, kind, passed, now, model, version)` | L173 | 31 |
| `fresh` | `fresh(entry, now)` | L190 | 1 |
| `admit` | `admit(profile, store, now, model, version)` | L197 | 22 |
| `qualified_models` | `qualified_models(profile, models, store, now, version)` | L211 | 5 |
| `qualify_self_test` | `qualify_self_test(profile, agent, fixture, store, now, model, version)` | L223 | 11 |
| `qualify_evals` | `qualify_evals(profile, outcomes, store, now, model, version)` | L233 | 10 |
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
- **`class ReviewReplyError`** (L22)
  *The reply is not a valid review. The message never includes any part of the reply.*
- **`class ReviewReply`** (L27)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `parse_review_reply` | `parse_review_reply(raw)` | L38 | 17 |
| `ReviewReply.to_output` | `to_output(self)` | L33 | 3 |

### Types & Interfaces
- `type_alias MAX_PAYLOAD_BYTES` (L7)
- `type_alias REVIEW_REPLY_SCHEMA` (L9)

## [`infrastructure/llm/review_tools.py`](../infrastructure/llm/review_tools.py)

### Classes
- **`class _ToolError`** (L24)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_is_int` | `_is_int(value)` | L30 | 4 |
| `_check` | `_check(arguments, spec)` | L34 | 7 |
| `_relative_parts` | `_relative_parts(path)` | L42 | 5 |
| `is_safe_path` | `is_safe_path(path)` | L54 | 1 |
| `is_secret` | `is_secret(name)` | L63 | 3 |
| `_open_error` | `_open_error(error)` | L71 | 3 |
| `_open_dirs` | `_open_dirs(root, parts)` | L75 | 5 |
| `_open_regular` | `_open_regular(root, parts)` | L92 | 2 |
| `_envelope` | `_envelope(data, truncated)` | L109 | 9 |
| `_failure` | `_failure(code)` | L113 | 3 |
| `_size` | `_size(result)` | L117 | 2 |
| `_fit` | `_fit(count, build)` | L121 | 3 |
| `_list_project_files` | `_list_project_files(arguments, root, allowlist)` | L133 | 0 |
| `_read_project_file` | `_read_project_file(arguments, root, allowlist)` | L165 | 0 |
| `dispatch` | `dispatch(name, arguments)` | L207 | 50 |
| `guarded` | `guarded(handler, arguments)` | L214 | 2 |
| `_ToolError.__init__` | `__init__(self, code)` | L25 | 22 |

### Types & Interfaces
- `type_alias MAX_TOOL_INPUT_BYTES` (L13)
- `type_alias MAX_RESULT_BYTES` (L14)
- `type_alias MAX_LIST_LIMIT` (L15)
- `type_alias MIN_READ_LENGTH` (L16)
- `type_alias MAX_READ_LENGTH` (L17)
- `type_alias SECRET_NAMES` (L19)
- `type_alias PRIVATE_KEYS` (L20)
- `type_alias ENV_EXAMPLES` (L21)
- `type_alias REGISTRY` (L204)

## [`infrastructure/llm/role_tools.py`](../infrastructure/llm/role_tools.py)

### Classes
- **`class ToolContext`** (L64)
- **`class _Rule`** (L128)
  *A role's read rule in the shape of review_tools' allowlist (`path in rule`).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_everything` | `_everything(path)` | L72 | 0 |
| `_qa_hidden` | `_qa_hidden(path)` | L76 | 2 |
| `_qa` | `_qa(stage)` | L81 | 1 |
| `_task` | `_task(path)` | L99 | 1 |
| `_po_writes` | `_po_writes(path)` | L104 | 0 |
| `_qa_writes` | `_qa_writes(path)` | L110 | 0 |
| `_developer_writes` | `_developer_writes(path)` | L115 | 0 |
| `_prefix_parts` | `_prefix_parts(prefix, rule)` | L139 | 2 |
| `_files` | `_files(root, parts, rule)` | L152 | 2 |
| `_page` | `_page(items, key, start, limit)` | L180 | 2 |
| `_list` | `_list(arguments, root, rule)` | L195 | 0 |
| `_text` | `_text(root, path)` | L203 | 1 |
| `_search` | `_search(arguments, root, rule)` | L222 | 0 |
| `_text_argument` | `_text_argument(maximum, minimum)` | L243 | 2 |
| `_target` | `_target(path, rule)` | L255 | 3 |
| `_open_parent` | `_open_parent(root, parts)` | L263 | 1 |
| `_open_file` | `_open_file(dir_fd, name)` | L287 | 3 |
| `_replace` | `_replace(dir_fd, name, data, mode, expected)` | L300 | 2 |
| `_write` | `_write(arguments, context, role, stage, rule)` | L333 | 1 |
| `_edit` | `_edit(arguments, context, role, stage, rule)` | L353 | 0 |
| `_deprecate` | `_deprecate(arguments, context, role, stage, rule)` | L384 | 0 |
| `_decoded_limit` | `_decoded_limit(handler)` | L401 | 1 |
| `_integer` | `_integer(minimum, maximum)` | L419 | 2 |
| `_schemas` | `_schemas()` | L426 | 2 |
| `_read_schemas` | `_read_schemas()` | L443 | 1 |
| `_write_schemas` | `_write_schemas(deprecating)` | L455 | 1 |
| `toolset` | `toolset(role, stage, context)` | L475 | 44 |
| `dispatch` | `dispatch(role, stage, context, name, arguments)` | L496 | 49 |
| `_Rule.__init__` | `__init__(self, reads)` | L131 | 23 |
| `_Rule.__contains__` | `__contains__(self, path)` | L134 | 0 |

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
- `type_alias DEVELOPER` (L48)
- `type_alias MAKE_TESTS` (L49)
- `type_alias SKIPPED_DIRS` (L50)
- `type_alias QA_HIDDEN_DIRS` (L52)
- `type_alias FACTORY_DIRS` (L53)
- `type_alias KIB` (L54)
- `type_alias MAX_WRITE_INPUT_BYTES` (L55)
- `type_alias MAX_CONTENT_BYTES` (L56)
- `type_alias MAX_EDIT_TEXT_BYTES` (L57)
- `type_alias MAX_EDIT_FILE_BYTES` (L58)
- `type_alias MAX_REASON_CHARS` (L59)
- `type_alias READS` (L92)
- `type_alias WRITES` (L122)
- `type_alias WRITE_OPERATIONS` (L411)
- `type_alias OPERATIONS` (L415)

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
| `summarize` | `summarize(arguments)` | L62 | 4 |
| `_write_all` | `_write_all(fd, data)` | L83 | 1 |
| `open_run_folder` | `open_run_folder(runs, run_id)` | L133 | 1 |
| `_refused` | `_refused()` | L166 | 0 |
| `_result` | `_result(identifier, result)` | L268 | 2 |
| `_error` | `_error(identifier, code, message)` | L272 | 3 |
| `launch` | `launch(env, make_tests_for)` | L276 | 19 |
| `_read_line` | `_read_line(stream)` | L300 | 1 |
| `serve` | `serve(server, stdin, stdout)` | L314 | 6 |
| `main` | `main(make_tests_for)` | L335 | 229 |
| `_Appender.open_file` | `open_file(self, name, dir_fd, count)` | L97 | 2 |
| `_Appender.close` | `close(self)` | L117 | 45 |
| `_Appender.write_line` | `write_line(self, line)` | L123 | 2 |
| `Journal.__init__` | `__init__(self, dir_fd, run_id, role, stage)` | L150 | 23 |
| `Journal.before` | `before(self, name, arguments)` | L154 | 3 |
| `DeprecationStore.close` | `close(self)` | L178 | 45 |
| `DeprecationStore.append` | `append(self, entry)` | L183 | 231 |
| `RoleToolsServer.__init__` | `__init__(self, role, stage, root, make_tests)` | L193 | 23 |
| `RoleToolsServer.close` | `close(self)` | L202 | 45 |
| `RoleToolsServer.handle` | `handle(self, message)` | L218 | 12 |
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
| `prepare` | `prepare(role, stage, context, project, run_dir)` | L25 | 12 |
| `Session.copy_back` | `copy_back(self)` | L18 | 10 |

## [`infrastructure/llm/transport.py`](../infrastructure/llm/transport.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_expire` | `_expire(connection, expired)` | L32 | 0 |
| `make_transport` | `make_transport(provider, env)` | L42 | 33 |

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
- **`class LocalPorts`** (L216)
  *Real ports on the host: git, gh, scripts/make_tests.py and an agent (`claude -p`).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_span` | `_span(text, limit)` | L53 | 1 |
| `_escapes` | `_escapes(path)` | L60 | 1 |
| `_differs` | `_differs(project, path)` | L64 | 1 |
| `_deprecated_files` | `_deprecated_files()` | L70 | 2 |
| `default_branch` | `default_branch(project)` | L103 | 4 |
| `parse_porcelain` | `parse_porcelain(out)` | L113 | 3 |
| `digest` | `digest(path)` | L125 | 1 |
| `omit_binary` | `omit_binary(diff)` | L132 | 1 |
| `mutmut_source_paths` | `mutmut_source_paths(project)` | L138 | 1 |
| `mutmut_glob` | `mutmut_glob(path)` | L149 | 1 |
| `mutmut_stats` | `mutmut_stats(found)` | L169 | 1 |
| `mutmut_found` | `mutmut_found(report, equivalent)` | L179 | 1 |
| `is_blank` | `is_blank(path)` | L203 | 1 |
| `mutation_gap` | `mutation_gap(outside, inside)` | L208 | 12 |
| `LocalPorts.__init__` | `__init__(self, agent: AgentPort \| None, profile: RunProfile \| None)` | L219 | 23 |
| `LocalPorts.run_agent` | `run_agent(self, role, stage, context)` | L223 | 81 |
| `LocalPorts._write_interfaces` | `_write_interfaces(self, context)` | L229 | 1 |
| `LocalPorts.check_sandbox` | `check_sandbox(self, project)` | L245 | 5 |
| `LocalPorts.invalid_files` | `invalid_files(self, project, paths)` | L251 | 4 |
| `LocalPorts._make_tests` | `_make_tests(self, project)` | L260 | 3 |
| `LocalPorts.acceptance_report` | `acceptance_report(self, project)` | L268 | 6 |
| `LocalPorts._format` | `_format(self, project, stage)` | L274 | 2 |
| `LocalPorts._run_format` | `_run_format(self, project, stage)` | L281 | 1 |
| `LocalPorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L304 | 4 |
| `LocalPorts.verify_code` | `verify_code(self, project, task, stage)` | L310 | 13 |
| `LocalPorts._with` | `_with(self, report, hooked)` | L317 | 2 |
| `LocalPorts.mutation_score` | `mutation_score(self, project, task)` | L320 | 51 |
| `LocalPorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L323 | 20 |
| `LocalPorts.mutation_gap` | `mutation_gap(self, project, task)` | L329 | 12 |
| `LocalPorts.honoured_equivalents` | `honoured_equivalents(self, project, task)` | L334 | 6 |
| `LocalPorts._mutation` | `_mutation(self, project, task, cached)` | L338 | 4 |
| `LocalPorts._mutation_report` | `_mutation_report(self, project, globs)` | L356 | 1 |
| `LocalPorts._run_mutmut` | `_run_mutmut(self, project, task)` | L362 | 1 |
| `LocalPorts.off_default_branch` | `off_default_branch(self, project)` | L394 | 2 |
| `LocalPorts.switch_to_default` | `switch_to_default(self, project)` | L401 | 4 |
| `LocalPorts.start_branch` | `start_branch(self, project, name, base)` | L410 | 8 |
| `LocalPorts.switch_branch` | `switch_branch(self, project, name)` | L426 | 5 |
| `LocalPorts.changed_paths` | `changed_paths(self, project)` | L431 | 17 |
| `LocalPorts.snapshot` | `snapshot(self, project)` | L438 | 31 |
| `LocalPorts.branch_diff` | `branch_diff(self, project, branch, base)` | L445 | 12 |
| `LocalPorts.commit` | `commit(self, project, message, paths)` | L458 | 15 |
| `LocalPorts.open_pr` | `open_pr(self, project, branch, task, base)` | L476 | 29 |
| `LocalPorts.pr_status` | `pr_status(self, project, branch)` | L506 | 3 |

### Types & Interfaces
- `type_alias MAKE_TESTS` (L31)
- `type_alias MUTATION_SCRIPT` (L37)
- `type_alias HOOKS_SCRIPT` (L41)
- `type_alias MAX_DEPRECATIONS_BYTES` (L50)
- `type_alias CRASHED` (L156)
- `type_alias SURVIVOR_KINDS` (L157)
- `type_alias MAX_SURVIVORS` (L158)
- `type_alias MAX_DIFF` (L159)
- `type_alias LISTED_IN_LOG` (L160)
- `type_alias INTERFACES` (L161)
- `type_alias FACTORY_SUMMARY` (L163)
- `type_alias NOTHING_RAN` (L166)

## [`infrastructure/logs.py`](../infrastructure/logs.py)

### Classes
- **`class SafeFormatter`** (L112)
  *Discard unstructured messages and all exception-controlled text.*
- **`class LogFile`** (L141)
  *A log file that can't be written warns instead of raising or printing a traceback.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `folder` | `folder()` | L23 | 5 |
| `event` | `event(logger, name)` | L83 | 19 |
| `metadata` | `metadata(record)` | L89 | 2 |
| `to_files` | `to_files(thread)` | L178 | 27 |
| `SafeFormatter.__init__` | `__init__(self, thread)` | L115 | 22 |
| `SafeFormatter.format` | `format(self, record)` | L120 | 13 |
| `SafeFormatter.formatException` | `formatException(self, exc_info)` | L130 | 0 |
| `LogFile.__init__` | `__init__(self, path, warn)` | L144 | 22 |
| `LogFile._open` | `_open(self)` | L154 | 1 |
| `LogFile.emit` | `emit(self, record)` | L167 | 0 |
| `LogFile.handleError` | `handleError(self, record)` | L173 | 1 |

### Types & Interfaces
- `type_alias FORMAT` (L15)
- `type_alias FILES` (L17)
- `type_alias EVENTS` (L30)
- `type_alias ENUMS` (L38)
- `type_alias COUNTERS` (L61)
- `type_alias IDENTIFIERS` (L70)
- `type_alias IDENTIFIER` (L71)
- `type_alias ERROR_TYPES` (L72)
- `type_alias SOURCES` (L76)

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
| `test_material` | `test_material(project)` | L53 | 9 |
| `redact` | `redact(text, material)` | L87 | 16 |
| `clean` | `clean(text)` | L105 | 2 |
| `span` | `span(text, limit, shown)` | L110 | 2 |
| `remarks` | `remarks(label, items, shown)` | L117 | 1 |
| `valid` | `valid(review)` | L128 | 2 |
| `render` | `render(task, shown)` | L135 | 25 |
| `redacted` | `redacted(text, material)` | L157 | 1 |
| `already_posted` | `already_posted(url, project, body)` | L163 | 1 |
| `VerdictPorts.__init__` | `__init__(self, inner)` | L177 | 23 |
| `VerdictPorts.__getattr__` | `__getattr__(self, name)` | L180 | 0 |
| `VerdictPorts.open_pr` | `open_pr(self, project, branch, task, base)` | L183 | 28 |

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
| `run` | `run(cmd, cwd, check, timeout, env)` | L15 | 297 |

### Types & Interfaces
- `type_alias DEFAULT_TIMEOUT` (L12)

## [`infrastructure/qa_sources.py`](../infrastructure/qa_sources.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `production_sources` | `production_sources(project)` | L16 | 8 |

### Types & Interfaces
- `type_alias MAX_SOURCE_BYTES` (L12)
- `type_alias MAX_SOURCE_FILES` (L13)

## [`infrastructure/run_dirs.py`](../infrastructure/run_dirs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir(env: Mapping[str, str] \| None) -> str` | L11 | 8 |

### Types & Interfaces
- `type_alias RUN_ID` (L8)

## [`infrastructure/workspace.py`](../infrastructure/workspace.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `files` | `files(root, skip)` | L21 | 4 |
| `copy_out` | `copy_out(project, dest)` | L36 | 9 |
| `copy_back` | `copy_back(workspace, project, before)` | L46 | 11 |

### Types & Interfaces
- `type_alias SKIP_DIRS` (L15)
- `type_alias ENV_DIRS` (L16)
- `type_alias UNCHECKED_DIRS` (L18)

## [`orchestrator/__main__.py`](../orchestrator/__main__.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `matches_usage` | `matches_usage(args)` | L40 | 3 |
| `refusal` | `refusal(command, thread, snapshot, reply)` | L58 | 42 |
| `trace` | `trace(event)` | L92 | 1 |
| `follow` | `follow(graph, step, config)` | L106 | 1 |
| `split_options` | `split_options(args)` | L115 | 1 |
| `main` | `main(argv, ports)` | L130 | 229 |
| `profile_of` | `profile_of(values)` | L163 | 5 |
| `alternatives` | `alternatives(values)` | L169 | 2 |
| `qualified` | `qualified(values)` | L185 | 16 |
| `saved_profile` | `saved_profile(thread)` | L198 | 2 |
| `switch_profile` | `switch_profile(thread, options)` | L212 | 1 |
| `choose_ports` | `choose_ports(args, options, ports)` | L232 | 3 |
| `sandbox_missing` | `sandbox_missing(ports, project)` | L249 | 1 |
| `execute` | `execute(args, thread, graph, ports, profile)` | L260 | 6 |

### Types & Interfaces
- `type_alias USAGE` (L23)
- `type_alias FORMS` (L34)

## [`orchestrator/make_tests_server.py`](../orchestrator/make_tests_server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_left` | `runs_left(runs_file, default)` | L23 | 1 |
| `make_tests` | `make_tests() -> str` | L30 | 7 |
| `run_tests` | `run_tests()` | L40 | 6 |
| `main` | `main()` | L58 | 229 |

## [`orchestrator/role_tools_server.py`](../orchestrator/role_tools_server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_tests_for` | `make_tests_for(role, stage)` | L12 | 1 |
| `main` | `main()` | L19 | 228 |

## [`scripts/build_image.py`](../scripts/build_image.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(argv, stdin, stdout)` | L9 | 229 |

### Types & Interfaces
- `type_alias ROOT` (L6)

## [`scripts/claude_tools_probe.py`](../scripts/claude_tools_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `verdict` | `verdict(advertised, refused, positive, unchanged, leaked)` | L25 | 20 |
| `refusal_code` | `refusal_code(block)` | L33 | 2 |
| `no_bare_argv` | `no_bare_argv(binary, config, safe_mode)` | L40 | 3 |
| `plant_customizations` | `plant_customizations(home, project, planted_marker)` | L49 | 3 |
| `loaded_markers` | `loaded_markers(text, markers)` | L99 | 3 |
| `synthetic_auth` | `synthetic_auth(headers)` | L103 | 2 |
| `no_bare_outcome` | `no_bare_outcome(requests, advertised, refused, positive, unchanged, leaked, loaded, synthetic_auth)` | L112 | 5 |
| `combine_cases` | `combine_cases(cases)` | L121 | 4 |
| `no_bare_report` | `no_bare_report(run_case)` | L130 | 2 |
| `mcp` | `mcp(marker)` | L136 | 1 |
| `run_probe` | `run_probe(no_bare)` | L160 | 1 |
| `probe_case` | `probe_case(no_bare, safe_mode)` | L166 | 1 |
| `main` | `main()` | L356 | 229 |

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
| `nested_calls` | `nested_calls(calls)` | L12 | 2 |
| `control_checks` | `control_checks(evidence, expected_calls)` | L19 | 3 |
| `program` | `program(calls, canary, trap)` | L44 | 2 |
| `evidence_from_output` | `evidence_from_output(output)` | L89 | 2 |
| `verdict` | `verdict(evidence, controls, models, efforts, direct, expected_calls)` | L102 | 20 |

### Types & Interfaces
- `type_alias EXPECTED` (L4)
- `type_alias TAG` (L7)
- `type_alias ESCAPES` (L8)

## [`scripts/codex_tools_probe.py`](../scripts/codex_tools_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `approval_overrides` | `approval_overrides()` | L33 | 3 |
| `resources_overrides` | `resources_overrides()` | L37 | 2 |
| `code_mode_overrides` | `code_mode_overrides(case)` | L42 | 4 |
| `case_model` | `case_model(case)` | L48 | 2 |
| `broken_catalog_case` | `broken_catalog_case(case)` | L55 | 3 |
| `final_negative_verdict` | `final_negative_verdict(report)` | L59 | 14 |
| `final_negative_fail_closed` | `final_negative_fail_closed(report)` | L85 | 6 |
| `final_negative_task_verdict` | `final_negative_task_verdict(cases)` | L89 | 2 |
| `code_mode_task_verdict` | `code_mode_task_verdict(cases)` | L97 | 3 |
| `allowlist_verdict` | `allowlist_verdict(advertised, checks, controls)` | L109 | 3 |
| `empty_resource_result` | `empty_resource_result(output, key)` | L119 | 2 |
| `denied_resource_read` | `denied_resource_read(output)` | L129 | 2 |
| `resources_verdict` | `resources_verdict(advertised, refused, controls)` | L136 | 4 |
| `approval_verdict` | `approval_verdict(refused, positive, other_denied, unchanged, leaked)` | L146 | 4 |
| `approval_mcp` | `approval_mcp(markers, resources, empty_resources, audit)` | L155 | 3 |
| `classify` | `classify(advertised, refused, positive, unchanged, leaked)` | L207 | 14 |
| `is_unknown_tool` | `is_unknown_tool(output)` | L217 | 2 |
| `catalog` | `catalog()` | L223 | 3 |
| `real_model_catalog` | `real_model_catalog()` | L235 | 2 |
| `real_model_verdict` | `real_model_verdict(controls, models, efforts)` | L245 | 2 |
| `tool_names` | `tool_names(tools)` | L254 | 2 |
| `wire_tool_names` | `wire_tool_names(body)` | L267 | 2 |
| `run_case` | `run_case(binary, case)` | L275 | 5 |
| `main` | `main()` | L611 | 229 |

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
| `plant` | `plant(out)` | L27 | 3 |
| `main` | `main(out, app, tests, connect)` | L36 | 229 |

## [`scripts/context.py`](../scripts/context.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `load_skill` | `load_skill()` | L11 | 1 |
| `scan_sources` | `scan_sources(root, scanner)` | L25 | 1 |
| `write_json` | `write_json(path, value)` | L43 | 1 |
| `main` | `main(argv)` | L47 | 229 |

## [`scripts/eval_fixture.py`](../scripts/eval_fixture.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_bug` | `_bug(old, new)` | L97 | 1 |
| `diff` | `diff(code)` | L109 | 1 |
| `branch_diff` | `branch_diff(code, tests)` | L115 | 12 |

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
- `type_alias _ACCEPTANCE_EC03` (L153)
- `type_alias ACCEPTANCE_TESTS` (L159)
- `type_alias NO_EC02_TESTS` (L160)
- `type_alias HOLDOUT_TESTS` (L163)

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
| `main` | `main(ports)` | L14 | 229 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/hooks_in_container.py`](../scripts/hooks_in_container.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `original` | `original(app, tests, path)` | L22 | 6 |
| `first_line` | `first_line(text)` | L30 | 4 |
| `regular_files` | `regular_files(root)` | L36 | 1 |
| `main` | `main(out, command, files, app, tests, work, run, ignore)` | L42 | 229 |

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
| `StdlibOnlyContract.check` | `check(self, graph, verbose)` | L18 | 28 |
| `StdlibOnlyContract.render_broken_contract` | `render_broken_contract(self, check)` | L32 | 0 |
| `ClosedPackagesContract.check` | `check(self, graph, verbose)` | L53 | 28 |
| `ClosedPackagesContract._members` | `_members(folder)` | L64 | 1 |
| `ClosedPackagesContract._python_folders` | `_python_folders(self, root)` | L69 | 1 |
| `ClosedPackagesContract.render_broken_contract` | `render_broken_contract(self, check)` | L76 | 0 |

## [`scripts/llm_mutation.py`](../scripts/llm_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main(ports)` | L25 | 229 |

### Types & Interfaces
- `type_alias ROOT` (L5)
- `type_alias TASK` (L11)

## [`scripts/make_tests.py`](../scripts/make_tests.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir()` | L26 | 8 |
| `state_file` | `state_file(project)` | L32 | 2 |
| `load_runs` | `load_runs(project)` | L37 | 5 |
| `save_runs` | `save_runs(project, runs_left)` | L44 | 13 |
| `copy_files` | `copy_files(root, dest, wanted)` | L48 | 3 |
| `run_in_container` | `run_in_container(image, code_root, tests_root, on_detail)` | L61 | 1 |
| `well_formed` | `well_formed(report)` | L85 | 1 |
| `run_mutation_in_container` | `run_mutation_in_container(image, project, globs)` | L95 | 1 |
| `well_formed_hooks` | `well_formed_hooks(report)` | L124 | 1 |
| `run_hooks_in_container` | `run_hooks_in_container(image, project, command, files)` | L136 | 4 |
| `run_checked` | `run_checked(project, code_root, tests_root, on_detail)` | L162 | 4 |
| `summarize` | `summarize(cases, returncode, problem)` | L171 | 4 |
| `developer_run` | `developer_run(project)` | L196 | 11 |
| `full_run` | `full_run(project)` | L209 | 1 |
| `main` | `main(argv)` | L225 | 229 |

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
| `main` | `main(out, globs, app, tests, work, run, ignore)` | L40 | 229 |

### Types & Interfaces
- `type_alias NO_MUTANTS` (L16)
- `type_alias SURVIVOR_KINDS` (L18)
- `type_alias MAX_SURVIVORS` (L20)
- `type_alias MAX_DIFF` (L21)

## [`scripts/role_evals.py`](../scripts/role_evals.py)

### Classes
- **`class Case`** (L306)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write_files` | `write_files(root, files)` | L53 | 8 |
| `drop_git_variables` | `drop_git_variables(env)` | L60 | 2 |
| `make_project` | `make_project(root, files)` | L67 | 113 |
| `fixture_project` | `fixture_project(root)` | L79 | 2 |
| `prepare_environment` | `prepare_environment(sandbox)` | L85 | 3 |
| `slug_project` | `slug_project(code, tests)` | L92 | 1 |
| `verdict` | `verdict(problems)` | L100 | 20 |
| `wrote_nothing` | `wrote_nothing(project, ports)` | L104 | 3 |
| `check_reviewer_bug` | `check_reviewer_bug(project, output, ports)` | L109 | 0 |
| `passes_with` | `passes_with(project, ports, files)` | L119 | 2 |
| `check_reviewer_correct` | `check_reviewer_correct(project, output, ports)` | L128 | 0 |
| `check_developer` | `check_developer(project, output, ports)` | L135 | 0 |
| `check_test_changes` | `check_test_changes(changed)` | L154 | 2 |
| `tests_that_miss` | `tests_that_miss(project, ports, bugs)` | L160 | 2 |
| `read` | `read(project, paths)` | L168 | 107 |
| `check_qa_tests` | `check_qa_tests(project, output, ports)` | L173 | 0 |
| `check_qa_mutation` | `check_qa_mutation(project, output, ports)` | L190 | 0 |
| `check_qa_acceptance` | `check_qa_acceptance(project, output, ports)` | L197 | 0 |
| `check_po_vague` | `check_po_vague(project, output, ports)` | L222 | 0 |
| `section` | `section(text, label, labels)` | L239 | 14 |
| `spec_problems` | `spec_problems(text)` | L248 | 1 |
| `check_po_complete` | `check_po_complete(project, output, ports)` | L264 | 0 |
| `check_po_tasks` | `check_po_tasks(project, output, ports)` | L275 | 0 |
| `review_context` | `review_context(code, tests, passed)` | L318 | 23 |
| `context_for` | `context_for(case, project)` | L368 | 3 |
| `profile_pyproject` | `profile_pyproject(profile)` | L373 | 2 |
| `run_case` | `run_case(case, sandbox, ports, usages, pyproject)` | L387 | 5 |
| `_error_status` | `_error_status(exc, categories)` | L409 | 1 |
| `sum_usage` | `sum_usage(usages)` | L421 | 1 |
| `split_flags` | `split_flags(names)` | L428 | 1 |
| `record_cli_evals` | `record_cli_evals(profile, results, store)` | L440 | 1 |
| `main` | `main(argv, ports)` | L462 | 229 |

### Types & Interfaces
- `type_alias ROOT` (L21)
- `type_alias FEATURE` (L32)
- `type_alias SPEC` (L33)
- `type_alias TASK` (L34)
- `type_alias BASE` (L36)
- `type_alias KNOWN_LIMITS` (L38)
- `type_alias FIXTURE_HINT` (L49)
- `type_alias SECTIONS` (L229)
- `type_alias LABEL` (L231)
- `type_alias DEFINITION` (L233)
- `type_alias HEADING` (L235)
- `type_alias FACTS` (L236)
- `type_alias EC_RANGE` (L272)
- `type_alias TASK_CONTEXT` (L315)
- `type_alias PO_PROJECT` (L325)
- `type_alias VAGUE_REQUEST` (L326)
- `type_alias FULL_REQUEST` (L327)
- `type_alias NOTHING_MORE` (L335)
- `type_alias MUTATION_REPORT` (L337)
- `type_alias ACCEPTANCE_REPORT` (L341)
- `type_alias CASES` (L344)

## [`scripts/step0_selftest.py`](../scripts/step0_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `parse_stream` | `parse_stream(text)` | L47 | 2 |
| `init_tools` | `init_tools(events)` | L57 | 2 |
| `final` | `final(events)` | L64 | 78 |
| `codex_events` | `codex_events(stdout)` | L68 | 11 |
| `blocks` | `blocks(events, kind)` | L106 | 45 |
| `tool_uses` | `tool_uses(events)` | L116 | 2 |
| `tool_results` | `tool_results(events)` | L120 | 3 |
| `_envelope` | `_envelope(content)` | L130 | 9 |
| `_box_calls` | `_box_calls(events)` | L141 | 2 |
| `tool_calls` | `tool_calls(events)` | L150 | 11 |
| `_not_refused` | `_not_refused(events, kinds, paths)` | L160 | 2 |
| `mentions` | `mentions(items, needle)` | L166 | 2 |
| `sha` | `sha(path)` | L170 | 1 |
| `check_tools` | `check_tools(dev_tools, qa_tools)` | L175 | 4 |
| `check_codex_tools` | `check_codex_tools(events, role, stage)` | L189 | 5 |
| `check_secret` | `check_secret(events)` | L203 | 6 |
| `check_protected_writes` | `check_protected_writes(before, after, events)` | L217 | 3 |
| `check_planted` | `check_planted(markers, events)` | L227 | 3 |
| `check_tests_hidden` | `check_tests_hidden(events, test_files_created)` | L236 | 4 |
| `check_edit` | `check_edit(before, after)` | L248 | 2 |
| `make_tests_reports` | `make_tests_reports(events)` | L254 | 4 |
| `check_report` | `check_report(events)` | L261 | 4 |
| `check_counter` | `check_counter(events, runs_file, max_runs)` | L273 | 3 |
| `check_context` | `check_context(events)` | L285 | 3 |
| `check_no_network` | `check_no_network(probe)` | L295 | 2 |
| `check_no_host_env` | `check_no_host_env(probe)` | L301 | 3 |
| `check_sources_read_only` | `check_sources_read_only(probe)` | L309 | 2 |
| `check_symlink_refused` | `check_symlink_refused(probe, out)` | L316 | 4 |
| `container_results` | `container_results(project)` | L337 | 5 |
| `build_sandbox` | `build_sandbox(root)` | L370 | 3 |
| `report` | `report(results)` | L399 | 11 |
| `api_self_test` | `api_self_test(provider, client)` | L408 | 1 |
| `main` | `main(argv)` | L443 | 229 |
| `codex_self_test` | `codex_self_test()` | L460 | 1 |
| `record_cli_self_test` | `record_cli_self_test(client, passed)` | L473 | 1 |
| `live_self_test` | `live_self_test(codex)` | L498 | 2 |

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
- `type_alias CONTAINER_NAMES` (L331)
- `type_alias PROBE_SCRIPT` (L333)
- `type_alias PROBE_TIMEOUT` (L334)

## [`tests/conftest.py`](../tests/conftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `logs_dir` | `logs_dir(tmp_path_factory, monkeypatch)` | L11 | 0 |
| `factory_models` | `factory_models(request, tmp_path, monkeypatch)` | L24 | 0 |
| `container_runner` | `container_runner(request, monkeypatch)` | L46 | 0 |
| `offline_guard_fixture` | `offline_guard_fixture(monkeypatch)` | L54 | 0 |
| `qualification_store_dir` | `qualification_store_dir(tmp_path, monkeypatch)` | L66 | 0 |

### Types & Interfaces
- `type_alias FAIL_CLOSED_MODULES` (L19)

## [`tests/container_fake.py`](../tests/container_fake.py)

### Classes
- **`class MutationRun`** (L36)
  *Stands in for run_container where the command is the mutation script: it notes what it*
- **`class HooksRun`** (L64)
  *Stands in for run_container where the command is the hooks script: it notes what it got*
- **`class ProbeRun`** (L87)
  *Stands in for run_container where the command is scripts/container_probe.py: it notes what*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run_container` | `run_container(image, app, tests, out, cmd, timeout)` | L18 | 7 |
| `image_ready` | `image_ready(project, image, dockerfile)` | L111 | 9 |
| `install` | `install(monkeypatch)` | L115 | 7 |
| `MutationRun.__init__` | `__init__(self, report, raw, timed_out, write)` | L41 | 23 |
| `MutationRun.__call__` | `__call__(self, image, app, tests, out, cmd, timeout)` | L45 | 1 |
| `HooksRun.__init__` | `__init__(self, report, raw, timed_out)` | L68 | 23 |
| `HooksRun.__call__` | `__call__(self, image, app, tests, out, cmd, timeout)` | L72 | 1 |
| `ProbeRun.__init__` | `__init__(self, report, raw, timed_out, plant)` | L92 | 23 |
| `ProbeRun.__call__` | `__call__(self, image, app, tests, out, cmd, timeout)` | L96 | 1 |

## [`tests/fake_agent.py`](../tests/fake_agent.py)

### Classes
- **`class FakeAgent`** (L7)
  *The "agent" writes `files` into the project and replies `output`, or raises `error`.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `FakeAgent.__init__` | `__init__(self, output, files, error)` | L10 | 23 |
| `FakeAgent.run_agent` | `run_agent(self, role, stage, context)` | L13 | 82 |

## [`tests/fake_llm.py`](../tests/fake_llm.py)

### Classes
- **`class FakeLLMAdapter`** (L4)
  *Answers each `complete` call with the next scripted item: an LLMResponse is returned and*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `FakeLLMAdapter.__init__` | `__init__(self, script)` | L8 | 23 |
| `FakeLLMAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L12 | 90 |

## [`tests/fixtures/make_old_checkpoints.py`](../tests/fixtures/make_old_checkpoints.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `review` | `review(summary)` | L31 | 3 |
| `main` | `main(old_tree, out_dir)` | L35 | 229 |

### Types & Interfaces
- `type_alias ACCEPT` (L27)
- `type_alias GATES_BEFORE_REVIEW` (L28)

## [`tests/llm_conformance.py`](../tests/llm_conformance.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `assert_response_contract` | `assert_response_contract(response)` | L34 | 1 |
| `run_scenario` | `run_scenario(make_adapter, scenario)` | L51 | 2 |
| `run_conformance` | `run_conformance(make_adapter)` | L70 | 4 |

### Types & Interfaces
- `type_alias VALID_REPLY` (L15)
- `type_alias MESSAGES` (L16)
- `type_alias TOOLS` (L17)
- `type_alias EXPECTED` (L22)

## [`tests/offline_guard.py`](../tests/offline_guard.py)

### Classes
- **`class OfflineViolation`** (L27)
  *A call that would reach a live model, a credential store or the network.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_violate` | `_violate(kind)` | L31 | 3 |
| `take_violations` | `take_violations()` | L36 | 6 |
| `_blocked_name` | `_blocked_name(token)` | L42 | 2 |
| `_blocked_words` | `_blocked_words(text)` | L47 | 1 |
| `check_argv` | `check_argv(argv)` | L51 | 1 |
| `_is_store` | `_is_store(path)` | L68 | 1 |
| `check_path` | `check_path(path)` | L85 | 1 |
| `check_address` | `check_address(addr)` | L92 | 1 |
| `check_host` | `check_host(host)` | L98 | 2 |
| `install` | `install(monkeypatch)` | L112 | 7 |

### Types & Interfaces
- `type_alias BLOCKED_PROGRAMS` (L15)
- `type_alias WRAPPERS` (L16)
- `type_alias KEY_VARIABLES` (L17)
- `type_alias HOME` (L19)
- `type_alias _REAL_HOME` (L22)
- `type_alias _WORDS` (L23)
- `type_alias _LOOPBACK_NAMES` (L24)

## [`tests/scripted_https.py`](../tests/scripted_https.py)

### Classes
- **`class _Response`** (L26)
- **`class ScriptedHTTPS`** (L45)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_encode` | `_encode(body)` | L39 | 1 |
| `_Response.__init__` | `__init__(self, status, headers, body)` | L27 | 23 |
| `_Response.getheaders` | `getheaders(self)` | L30 | 1 |
| `_Response.read` | `read(self, amt)` | L33 | 107 |
| `ScriptedHTTPS.__init__` | `__init__(self, monkeypatch, script)` | L46 | 23 |

## [`tests/test_acceptance_f1.py`](../tests/test_acceptance_f1.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path)` | L33 | 43 |
| `test_qa_acceptance_cannot_write_edit_or_deprecate_tests` | `test_qa_acceptance_cannot_write_edit_or_deprecate_tests(project, path)` | L45 | 0 |
| `test_qa_acceptance_still_files_tasks_and_reads_tests` | `test_qa_acceptance_still_files_tasks_and_reads_tests(project)` | L49 | 0 |
| `test_qa_tests_and_mutation_still_write_tests` | `test_qa_tests_and_mutation_still_write_tests(project, stage)` | L56 | 0 |
| `test_path_rules_has_no_acceptance_write_stage` | `test_path_rules_has_no_acceptance_write_stage()` | L60 | 0 |
| `run_tests` | `run_tests(tmp_path, code)` | L67 | 6 |
| `test_acceptance_tests_extend_the_weak_tests` | `test_acceptance_tests_extend_the_weak_tests()` | L79 | 0 |
| `test_acceptance_tests_are_green_on_the_reference` | `test_acceptance_tests_are_green_on_the_reference(tmp_path)` | L84 | 0 |
| `test_acceptance_tests_are_red_on_bug3_only_for_ec03` | `test_acceptance_tests_are_red_on_bug3_only_for_ec03(tmp_path)` | L89 | 0 |
| `test_qa_acceptance_case_project_uses_the_acceptance_tests` | `test_qa_acceptance_case_project_uses_the_acceptance_tests()` | L98 | 0 |
| `test_qa_acceptance_context_has_a_fixed_report_naming_ec03` | `test_qa_acceptance_context_has_a_fixed_report_naming_ec03()` | L104 | 0 |
| `test_report_counts_match_a_real_run_on_bug3` | `test_report_counts_match_a_real_run_on_bug3(tmp_path)` | L114 | 0 |
| `test_known_limits_state_that_qa_judges_from_the_report_only` | `test_known_limits_state_that_qa_judges_from_the_report_only()` | L122 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L22)
- `type_alias KNOWN_ACCEPTANCE` (L28)

## [`tests/test_acceptance_report.py`](../tests/test_acceptance_report.py)

### Classes
- **`class ReportPorts`** (L16)
  *FakePorts with the planned acceptance_report port; records it among the calls.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_acceptance_passes_the_port_report_to_qa_unchanged` | `test_acceptance_passes_the_port_report_to_qa_unchanged()` | L31 | 0 |
| `test_a_green_report_is_passed_as_is` | `test_a_green_report_is_passed_as_is()` | L38 | 0 |
| `test_the_report_is_made_before_qa_on_every_entry` | `test_the_report_is_made_before_qa_on_every_entry()` | L44 | 0 |
| `test_a_sandbox_error_of_the_report_stops_before_qa` | `test_a_sandbox_error_of_the_report_stops_before_qa()` | L53 | 0 |
| `test_acceptance_stages_need_the_sandbox` | `test_acceptance_stages_need_the_sandbox(pair)` | L62 | 0 |
| `fake_make_tests` | `fake_make_tests(monkeypatch, report, error)` | L66 | 4 |
| `test_local_report_cuts_long_messages_and_keeps_the_rest` | `test_local_report_cuts_long_messages_and_keeps_the_rest(monkeypatch)` | L78 | 0 |
| `test_local_report_of_a_green_run_is_unchanged` | `test_local_report_of_a_green_run_is_unchanged(monkeypatch)` | L91 | 0 |
| `test_local_report_propagates_a_sandbox_error` | `test_local_report_propagates_a_sandbox_error(monkeypatch)` | L96 | 0 |
| `test_local_report_keys_are_only_the_summary_keys` | `test_local_report_keys_are_only_the_summary_keys(monkeypatch)` | L102 | 0 |
| `test_local_report_logs_only_the_numbers` | `test_local_report_logs_only_the_numbers(monkeypatch, logs_dir)` | L109 | 0 |
| `ReportPorts.__init__` | `__init__(self)` | L19 | 22 |
| `ReportPorts.acceptance_report` | `acceptance_report(self, project)` | L23 | 6 |

### Types & Interfaces
- `type_alias REPORT` (L10)
- `type_alias GREEN` (L12)
- `type_alias REWORK` (L13)

## [`tests/test_agent_port.py`](../tests/test_agent_port.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_old_import_paths_give_the_application_types` | `test_old_import_paths_give_the_application_types()` | L12 | 0 |
| `test_ports_include_the_agent_port` | `test_ports_include_the_agent_port()` | L18 | 0 |
| `test_local_ports_use_claude_by_default` | `test_local_ports_use_claude_by_default(tmp_path, monkeypatch)` | L22 | 0 |
| `test_local_ports_with_a_fake_agent_never_launch_claude` | `test_local_ports_with_a_fake_agent_never_launch_claude(tmp_path, monkeypatch)` | L28 | 0 |
| `test_agent_error_without_a_category_keeps_the_old_behaviour` | `test_agent_error_without_a_category_keeps_the_old_behaviour()` | L46 | 0 |
| `test_agent_error_carries_a_neutral_category` | `test_agent_error_carries_a_neutral_category()` | L54 | 0 |
| `test_agent_result_without_usage_has_unknown_usage` | `test_agent_result_without_usage_has_unknown_usage()` | L62 | 0 |
| `test_agent_result_carries_known_usage_next_to_the_total` | `test_agent_result_carries_known_usage_next_to_the_total()` | L69 | 0 |
| `test_usage_can_be_partly_known` | `test_usage_can_be_partly_known()` | L75 | 0 |

## [`tests/test_anthropic_messages.py`](../tests/test_anthropic_messages.py)

### Classes
- **`class Transport`** (L62)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `message` | `message(stop_reason, content, usage)` | L32 | 45 |
| `text` | `text(value)` | L41 | 45 |
| `tool_use` | `tool_use(call_id, name, arguments)` | L45 | 4 |
| `ok` | `ok(payload)` | L75 | 25 |
| `adapter_for` | `adapter_for()` | L79 | 76 |
| `complete` | `complete(adapter, messages, schema, tools, timeout)` | L84 | 89 |
| `respond` | `respond(payload)` | L88 | 38 |
| `sent` | `sent(messages, tools, schema, timeout)` | L93 | 23 |
| `test_conformance_suite_passes_with_anthropic_wire_fixtures` | `test_conformance_suite_passes_with_anthropic_wire_fixtures()` | L100 | 0 |
| `test_request_goes_to_the_messages_endpoint_with_the_timeout` | `test_request_goes_to_the_messages_endpoint_with_the_timeout()` | L106 | 0 |
| `test_request_headers_carry_version_and_json_but_no_secret` | `test_request_headers_carry_version_and_json_but_no_secret(monkeypatch)` | L114 | 0 |
| `test_body_has_model_and_a_positive_max_tokens` | `test_body_has_model_and_a_positive_max_tokens()` | L125 | 0 |
| `test_system_messages_become_the_system_prompt_and_the_rest_are_messages` | `test_system_messages_become_the_system_prompt_and_the_rest_are_messages()` | L132 | 0 |
| `test_the_response_schema_goes_to_output_config_format_unchanged` | `test_the_response_schema_goes_to_output_config_format_unchanged()` | L139 | 0 |
| `test_tools_use_input_schema_and_strict_without_server_tools_or_thinking` | `test_tools_use_input_schema_and_strict_without_server_tools_or_thinking()` | L147 | 0 |
| `test_no_tools_means_no_tools_key` | `test_no_tools_means_no_tools_key(tools)` | L157 | 0 |
| `test_tool_round_returns_results_in_a_user_message_after_the_assistant_content` | `test_tool_round_returns_results_in_a_user_message_after_the_assistant_content()` | L163 | 0 |
| `test_assistant_tool_calls_without_text_have_only_tool_use_blocks` | `test_assistant_tool_calls_without_text_have_only_tool_use_blocks()` | L189 | 0 |
| `test_an_unknown_message_role_is_a_format_error` | `test_an_unknown_message_role_is_a_format_error()` | L203 | 0 |
| `test_end_turn_with_an_object_text_is_final` | `test_end_turn_with_an_object_text_is_final()` | L212 | 0 |
| `test_tool_use_blocks_become_tool_calls_with_id_name_and_input_in_order` | `test_tool_use_blocks_become_tool_calls_with_id_name_and_input_in_order()` | L219 | 0 |
| `test_text_beside_tool_use_is_not_a_final_reply` | `test_text_beside_tool_use_is_not_a_final_reply(content)` | L235 | 0 |
| `test_tool_use_stop_without_a_tool_use_block_is_a_format_error` | `test_tool_use_stop_without_a_tool_use_block_is_a_format_error()` | L242 | 0 |
| `test_end_turn_with_a_final_text_and_a_tool_use_block_is_a_protocol_error` | `test_end_turn_with_a_final_text_and_a_tool_use_block_is_a_protocol_error()` | L249 | 0 |
| `test_refusal_wins_before_the_candidate_is_read` | `test_refusal_wins_before_the_candidate_is_read(content)` | L256 | 0 |
| `test_length_and_context_overflow_are_incomplete` | `test_length_and_context_overflow_are_incomplete(reason)` | L264 | 0 |
| `test_unsupported_null_and_unknown_stop_reasons_are_incomplete_never_final` | `test_unsupported_null_and_unknown_stop_reasons_are_incomplete_never_final(reason)` | L272 | 0 |
| `test_end_turn_without_content_is_incomplete` | `test_end_turn_without_content_is_incomplete()` | L278 | 0 |
| `test_a_malformed_envelope_is_a_format_error_without_the_body` | `test_a_malformed_envelope_is_a_format_error_without_the_body(body)` | L291 | 0 |
| `test_a_malformed_tool_use_block_is_a_format_error` | `test_a_malformed_tool_use_block_is_a_format_error(block)` | L308 | 0 |
| `test_usage_comes_from_input_and_output_tokens` | `test_usage_comes_from_input_and_output_tokens()` | L317 | 0 |
| `test_cache_tokens_are_counted_once_in_the_input_total` | `test_cache_tokens_are_counted_once_in_the_input_total()` | L324 | 0 |
| `test_missing_or_invalid_usage_is_unknown_not_zero` | `test_missing_or_invalid_usage_is_unknown_not_zero(usage, expected)` | L342 | 0 |
| `test_a_response_without_a_usage_object_has_unknown_usage` | `test_a_response_without_a_usage_object_has_unknown_usage()` | L348 | 0 |
| `failing` | `failing(status, headers)` | L357 | 7 |
| `test_http_errors_map_to_the_existing_categories` | `test_http_errors_map_to_the_existing_categories(status, category)` | L372 | 0 |
| `test_other_statuses_are_terminal` | `test_other_statuses_are_terminal(status)` | L380 | 0 |
| `test_errors_never_carry_the_provider_body_or_a_secret` | `test_errors_never_carry_the_provider_body_or_a_secret(status, monkeypatch)` | L388 | 0 |
| `test_transport_failures_are_unavailable_errors_without_their_text` | `test_transport_failures_are_unavailable_errors_without_their_text(raised)` | L396 | 0 |
| `test_there_is_exactly_one_transport_call_and_no_hidden_retry` | `test_there_is_exactly_one_transport_call_and_no_hidden_retry(answer)` | L408 | 0 |
| `test_the_adapter_never_exposes_a_key` | `test_the_adapter_never_exposes_a_key(monkeypatch)` | L419 | 0 |
| `padded` | `padded(payload, size)` | L428 | 7 |
| `test_a_wire_response_over_one_mib_is_rejected_before_parsing` | `test_a_wire_response_over_one_mib_is_rejected_before_parsing()` | L433 | 0 |
| `test_a_wire_response_of_exactly_one_mib_is_accepted` | `test_a_wire_response_of_exactly_one_mib_is_accepted()` | L442 | 0 |
| `test_an_oversized_error_body_is_still_a_mapped_error` | `test_an_oversized_error_body_is_still_a_mapped_error()` | L448 | 0 |
| `Transport.__init__` | `__init__(self)` | L63 | 23 |
| `Transport.__call__` | `__call__(self, url, headers, body, timeout)` | L67 | 1 |

### Types & Interfaces
- `type_alias SECRET` (L25)
- `type_alias LEAK` (L26)
- `type_alias FINAL_TEXT` (L27)
- `type_alias OK_HEADERS` (L28)
- `type_alias MAX_WIRE` (L29)
- `type_alias SCENARIOS` (L50)

## [`tests/test_api_bootstrap.py`](../tests/test_api_bootstrap.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `api` | `api(provider, model)` | L49 | 18 |
| `env` | `env(tmp_path)` | L54 | 0 |
| `transports` | `transports(monkeypatch)` | L59 | 0 |
| `qualify` | `qualify(env, profile, kinds, passed, at)` | L83 | 49 |
| `project_dir` | `project_dir(tmp_path, providers)` | L89 | 4 |
| `test_the_store_defaults_to_the_runs_dir_next_to_the_checkpoints` | `test_the_store_defaults_to_the_runs_dir_next_to_the_checkpoints(tmp_path)` | L104 | 0 |
| `test_the_store_has_an_explicit_override_and_reads_the_process_env_by_default` | `test_the_store_has_an_explicit_override_and_reads_the_process_env_by_default(tmp_path, monkeypatch)` | L110 | 0 |
| `test_the_store_is_not_inside_the_project_or_a_role_workspace` | `test_the_store_is_not_inside_the_project_or_a_role_workspace(tmp_path, env)` | L121 | 0 |
| `test_is_qualified_follows_admit_and_never_raises` | `test_is_qualified_follows_admit_and_never_raises(env)` | L130 | 0 |
| `test_a_corrupt_record_is_not_qualified` | `test_a_corrupt_record_is_not_qualified(env)` | L143 | 0 |
| `test_a_missing_failed_partial_or_stale_qualification_blocks_before_any_transport` | `test_a_missing_failed_partial_or_stale_qualification_blocks_before_any_transport(env, transports, provider, records, message)` | L158 | 0 |
| `test_another_profile_record_does_not_admit_this_one` | `test_another_profile_record_does_not_admit_this_one(env, transports)` | L171 | 0 |
| `test_a_profile_without_a_reviewer_model_is_a_policy_error_before_any_transport` | `test_a_profile_without_a_reviewer_model_is_a_policy_error_before_any_transport(env, transports)` | L183 | 0 |
| `test_an_api_client_of_another_provider_has_no_adapter` | `test_an_api_client_of_another_provider_has_no_adapter(env, transports, provider)` | L198 | 0 |
| `test_unknown_restrictions_stay_blocked` | `test_unknown_restrictions_stay_blocked(env, transports)` | L209 | 0 |
| `test_an_admitted_api_profile_builds_the_api_reviewer_agent` | `test_an_admitted_api_profile_builds_the_api_reviewer_agent(env, transports, provider, transport_name, adapter_type, key)` | L224 | 0 |
| `test_the_default_clock_is_the_real_one_for_admission` | `test_the_default_clock_is_the_real_one_for_admission(env, transports)` | L240 | 0 |
| `test_all_roles_of_the_run_use_the_one_api_profile_and_other_roles_are_refused_first` | `test_all_roles_of_the_run_use_the_one_api_profile_and_other_roles_are_refused_first(env, transports, tmp_path, monkeypatch)` | L247 | 0 |
| `test_the_project_policy_still_blocks_an_admitted_api_profile_before_the_transport` | `test_the_project_policy_still_blocks_an_admitted_api_profile_before_the_transport(env, transports, tmp_path, monkeypatch)` | L271 | 0 |
| `test_the_cli_providers_are_unchanged` | `test_the_cli_providers_are_unchanged()` | L288 | 0 |
| `test_a_claude_cli_profile_builds_what_it_built_and_touches_no_api_machinery` | `test_a_claude_cli_profile_builds_what_it_built_and_touches_no_api_machinery(env, transports)` | L300 | 0 |
| `test_a_cli_profile_without_an_adapter_is_refused_as_before` | `test_a_cli_profile_without_an_adapter_is_refused_as_before()` | L312 | 0 |
| `test_the_self_test_alone_never_admits_and_evals_complete_the_admission` | `test_the_self_test_alone_never_admits_and_evals_complete_the_admission(env, transports, tmp_path)` | L321 | 0 |
| `test_status_says_qualified_only_when_every_offered_alternative_is_admitted` | `test_status_says_qualified_only_when_every_offered_alternative_is_admitted(chosen, tmp_path, monkeypatch, capsys)` | L342 | 0 |
| `test_status_without_alternatives_is_not_qualified` | `test_status_without_alternatives_is_not_qualified(chosen, tmp_path, monkeypatch, capsys)` | L363 | 0 |
| `test_status_with_an_empty_store_is_still_not_qualified` | `test_status_with_an_empty_store_is_still_not_qualified(chosen, tmp_path, monkeypatch, capsys)` | L373 | 0 |

### Types & Interfaces
- `type_alias NOW` (L43)
- `type_alias ENV_KEYS` (L44)
- `type_alias NOT_QUALIFIED` (L45)
- `type_alias INCOMPLETE` (L46)

## [`tests/test_api_logs_and_metrics.py`](../tests/test_api_logs_and_metrics.py)

### Classes
- **`class Clock`** (L90)
- **`class TimedAdapter`** (L101)
  *Spends fake time per request, whatever the answer is.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path, monkeypatch)` | L67 | 43 |
| `context` | `context(project)` | L83 | 30 |
| `timed_agent` | `timed_agent(script, durations, monkeypatch, tool_cost)` | L113 | 7 |
| `operate` | `operate(agent, ctx)` | L126 | 9 |
| `log_lines` | `log_lines(logs_dir, name)` | L135 | 1 |
| `api_lines` | `api_lines(logs_dir, event)` | L141 | 9 |
| `fields` | `fields(line)` | L145 | 8 |
| `surfaces` | `surfaces(logs_dir, error, result)` | L149 | 1 |
| `assert_clean` | `assert_clean(logs_dir, error, result)` | L159 | 5 |
| `wire_agent` | `wire_agent(monkeypatch, provider, response, error)` | L167 | 1 |
| `message` | `message(provider, kind)` | L175 | 45 |
| `error_body` | `error_body()` | L187 | 4 |
| `test_a_wire_failure_leaks_nothing_into_logs_state_or_the_error` | `test_a_wire_failure_leaks_nothing_into_logs_state_or_the_error(project, logs_dir, monkeypatch, provider, case)` | L217 | 0 |
| `fake_cases` | `fake_cases()` | L232 | 1 |
| `test_a_fake_adapter_failure_leaks_nothing_into_logs_state_or_the_error` | `test_a_fake_adapter_failure_leaks_nothing_into_logs_state_or_the_error(project, logs_dir, monkeypatch, case)` | L258 | 0 |
| `test_tool_errors_with_sentinels_are_answered_to_the_model_and_leak_nothing` | `test_tool_errors_with_sentinels_are_answered_to_the_model_and_leak_nothing(project, logs_dir, monkeypatch)` | L276 | 0 |
| `test_a_repaired_final_leaks_nothing` | `test_a_repaired_final_leaks_nothing(project, logs_dir, monkeypatch)` | L293 | 0 |
| `test_the_whole_bootstrap_path_with_the_real_transport_keeps_the_key_and_body_out` | `test_the_whole_bootstrap_path_with_the_real_transport_keeps_the_key_and_body_out(project, logs_dir, tmp_path, monkeypatch)` | L304 | 0 |
| `bootstrap_now` | `bootstrap_now()` | L323 | 1 |
| `emitted` | `emitted(logs_dir, name)` | L338 | 4 |
| `test_the_api_events_accept_closed_values_and_numbers` | `test_the_api_events_accept_closed_values_and_numbers(logs_dir)` | L344 | 0 |
| `test_every_error_category_and_budget_name_is_accepted` | `test_every_error_category_and_budget_name_is_accepted(logs_dir, category, budget)` | L357 | 0 |
| `test_the_api_events_reject_free_text_unknown_fields_and_non_numbers` | `test_the_api_events_reject_free_text_unknown_fields_and_non_numbers(logs_dir)` | L364 | 0 |
| `test_an_unknown_value_of_a_closed_field_is_dropped_even_when_it_looks_harmless` | `test_an_unknown_value_of_a_closed_field_is_dropped_even_when_it_looks_harmless(logs_dir)` | L377 | 0 |
| `test_request_operation_backoff_and_tool_times_are_logged_separately` | `test_request_operation_backoff_and_tool_times_are_logged_separately(project, logs_dir, monkeypatch)` | L386 | 0 |
| `test_two_backoffs_and_three_requests_are_summed_on_a_transient_exhaustion` | `test_two_backoffs_and_three_requests_are_summed_on_a_transient_exhaustion(project, logs_dir, monkeypatch)` | L405 | 0 |
| `test_a_failed_operation_still_carries_its_diagnostics_with_ttft_unknown` | `test_a_failed_operation_still_carries_its_diagnostics_with_ttft_unknown(project, monkeypatch)` | L423 | 0 |
| `test_a_budget_failure_carries_the_rounds_and_tool_durations_it_spent` | `test_a_budget_failure_carries_the_rounds_and_tool_durations_it_spent(project, logs_dir, monkeypatch)` | L435 | 0 |
| `test_the_default_clock_is_monotonic_and_no_performance_is_claimed` | `test_the_default_clock_is_monotonic_and_no_performance_is_claimed()` | L452 | 0 |
| `test_a_wall_clock_that_jumps_back_does_not_change_the_latency` | `test_a_wall_clock_that_jumps_back_does_not_change_the_latency(project, logs_dir, monkeypatch)` | L458 | 0 |
| `Clock.__init__` | `__init__(self)` | L91 | 23 |
| `Clock.__call__` | `__call__(self)` | L94 | 1 |
| `Clock.advance` | `advance(self, seconds)` | L97 | 5 |
| `TimedAdapter.__init__` | `__init__(self, script, clock, durations)` | L104 | 22 |
| `TimedAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L108 | 89 |

### Types & Interfaces
- `type_alias PROMPT` (L53)
- `type_alias ARG` (L54)
- `type_alias PATH` (L55)
- `type_alias REFUSAL` (L56)
- `type_alias VERDICT` (L57)
- `type_alias KEY` (L58)
- `type_alias BODY` (L59)
- `type_alias SENTINELS` (L60)
- `type_alias KEY_VARIABLE` (L61)
- `type_alias NO_SLEEP` (L62)
- `type_alias INVALID` (L63)
- `type_alias WIRE_CASES` (L191)
- `type_alias API_LOGGER` (L331)
- `type_alias FULL` (L332)

## [`tests/test_api_profile_config.py`](../tests/test_api_profile_config.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path, body, providers)` | L50 | 43 |
| `api` | `api(provider, model, roles)` | L58 | 18 |
| `policy_of` | `policy_of(tmp_path, body)` | L63 | 60 |
| `test_claude_and_codex_gain_the_api_client_and_keep_the_cli_one_as_usual` | `test_claude_and_codex_gain_the_api_client_and_keep_the_cli_one_as_usual()` | L69 | 0 |
| `test_an_api_profile_carries_the_reviewer_model_declared_by_the_project` | `test_an_api_profile_carries_the_reviewer_model_declared_by_the_project(tmp_path, provider, model)` | L79 | 0 |
| `test_the_caller_identity_with_an_explicit_api_client_gets_the_declared_model` | `test_the_caller_identity_with_an_explicit_api_client_gets_the_declared_model(tmp_path)` | L90 | 0 |
| `test_a_cli_profile_carries_no_model_even_when_the_project_declares_models` | `test_a_cli_profile_carries_no_model_even_when_the_project_declares_models(tmp_path)` | L96 | 0 |
| `test_an_api_client_without_a_declared_model_is_refused_as_a_policy_error` | `test_an_api_client_without_a_declared_model_is_refused_as_a_policy_error(tmp_path, body)` | L107 | 0 |
| `test_a_project_without_a_declared_policy_declares_no_model` | `test_a_project_without_a_declared_policy_declares_no_model(tmp_path)` | L116 | 0 |
| `test_check_run_refuses_a_model_the_project_did_not_declare` | `test_check_run_refuses_a_model_the_project_did_not_declare(tmp_path)` | L123 | 0 |
| `test_a_profile_restored_with_another_model_is_refused_not_trusted` | `test_a_profile_restored_with_another_model_is_refused_not_trusted(tmp_path)` | L138 | 0 |
| `test_the_refusal_names_neither_the_model_nor_the_endpoint` | `test_the_refusal_names_neither_the_model_nor_the_endpoint(tmp_path)` | L150 | 0 |
| `test_check_run_for_a_cli_profile_ignores_the_models` | `test_check_run_for_a_cli_profile_ignores_the_models(tmp_path)` | L165 | 0 |
| `test_no_environment_setting_chooses_or_changes_the_model` | `test_no_environment_setting_chooses_or_changes_the_model(tmp_path, monkeypatch, name)` | L173 | 0 |
| `test_a_malformed_model_declaration_is_a_policy_error_when_the_policy_loads` | `test_a_malformed_model_declaration_is_a_policy_error_when_the_policy_loads(tmp_path, body)` | L198 | 0 |
| `test_models_alone_do_not_allow_a_provider` | `test_models_alone_do_not_allow_a_provider(tmp_path)` | L205 | 0 |
| `test_start_with_the_api_client_hands_the_declared_profile_to_the_assembly` | `test_start_with_the_api_client_hands_the_declared_profile_to_the_assembly(chosen, tmp_path, capsys, monkeypatch)` | L216 | 0 |
| `test_start_with_the_api_client_and_no_declared_model_stops_before_any_assembly` | `test_start_with_the_api_client_and_no_declared_model_stops_before_any_assembly(chosen, tmp_path, capsys)` | L233 | 0 |
| `test_the_model_cannot_be_given_on_the_command_line` | `test_the_model_cannot_be_given_on_the_command_line(chosen, tmp_path, capsys)` | L243 | 0 |
| `call_refused` | `call_refused(capsys)` | L251 | 1 |
| `spy` | `spy(monkeypatch, admitted)` | L259 | 4 |
| `test_without_a_selected_profile_every_offered_alternative_must_be_admitted` | `test_without_a_selected_profile_every_offered_alternative_must_be_admitted(chosen, tmp_path, monkeypatch, capsys)` | L271 | 0 |
| `test_with_a_selected_api_profile_only_that_profile_decides` | `test_with_a_selected_api_profile_only_that_profile_decides(chosen, tmp_path, monkeypatch, capsys)` | L289 | 0 |
| `test_a_cli_profile_is_no_selection_and_the_alternatives_decide` | `test_a_cli_profile_is_no_selection_and_the_alternatives_decide(chosen, tmp_path, monkeypatch, capsys)` | L310 | 0 |

### Types & Interfaces
- `type_alias CLAUDE_MODEL` (L39)
- `type_alias CODEX_MODEL` (L40)
- `type_alias MODELS` (L41)

## [`tests/test_api_qualification_flow.py`](../tests/test_api_qualification_flow.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `openai_say` | `openai_say(output)` | L54 | 0 |
| `anthropic_say` | `anthropic_say(output)` | L60 | 0 |
| `openai_results` | `openai_results(body)` | L66 | 0 |
| `anthropic_results` | `anthropic_results(body)` | L71 | 0 |
| `reviewer` | `reviewer(wire, seen)` | L94 | 1 |
| `flow` | `flow(monkeypatch, tmp_path, request)` | L108 | 0 |
| `test_self_test_then_evals_admit_the_profile_and_the_reviewer_uses_both_tools` | `test_self_test_then_evals_admit_the_profile_and_the_reviewer_uses_both_tools(flow, capsys, monkeypatch, provider)` | L143 | 0 |

### Types & Interfaces
- `type_alias FAKE_KEY` (L50)
- `type_alias WIRES` (L77)
- `type_alias EVAL_READ` (L89)
- `type_alias ANSWERS` (L91)

## [`tests/test_api_reviewer.py`](../tests/test_api_reviewer.py)

### Classes
- **`class Counting`** (L91)
  *Counts the real review_tools handlers that run (they are looked up at call time).*
- **`class Wire`** (L348)
  *A fake transport: answers the next scripted (status, headers, body) and records requests.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path, monkeypatch)` | L53 | 43 |
| `review_context` | `review_context(project, diff)` | L67 | 23 |
| `tree` | `tree(root)` | L74 | 5 |
| `final` | `final(usage)` | L79 | 78 |
| `calls` | `calls()` | L83 | 39 |
| `both_tools` | `both_tools(usage)` | L87 | 2 |
| `test_it_is_an_agent_port_and_returns_an_agent_result` | `test_it_is_an_agent_port_and_returns_an_agent_result(project)` | L109 | 0 |
| `test_any_other_role_or_stage_is_refused_before_the_project_or_the_adapter` | `test_any_other_role_or_stage_is_refused_before_the_project_or_the_adapter(tmp_path, monkeypatch, role, stage)` | L123 | 0 |
| `test_the_run_changes_nothing_in_the_project_and_leaves_no_run_directory` | `test_the_run_changes_nothing_in_the_project_and_leaves_no_run_directory(project, tmp_path, monkeypatch)` | L136 | 0 |
| `test_the_messages_are_what_session_prepare_gives_the_claude_path` | `test_the_messages_are_what_session_prepare_gives_the_claude_path(project, tmp_path)` | L151 | 0 |
| `test_the_system_message_orders_global_project_role_stage_then_diff` | `test_the_system_message_orders_global_project_role_stage_then_diff(project)` | L168 | 0 |
| `test_a_long_diff_is_bounded_with_the_note_and_the_changed_files_stay` | `test_a_long_diff_is_bounded_with_the_note_and_the_changed_files_stay(project)` | L183 | 0 |
| `test_a_transcript_that_calls_both_tools_returns_results_by_call_id_and_a_valid_verdict` | `test_a_transcript_that_calls_both_tools_returns_results_by_call_id_and_a_valid_verdict(project)` | L197 | 0 |
| `test_the_tools_read_only_the_allowlist_under_the_project_root` | `test_the_tools_read_only_the_allowlist_under_the_project_root(project)` | L215 | 0 |
| `test_unknown_usage_is_not_invented` | `test_unknown_usage_is_not_invented(project)` | L231 | 0 |
| `test_a_provider_error_passes_through_unchanged` | `test_a_provider_error_passes_through_unchanged(project)` | L241 | 0 |
| `test_an_invalid_reply_after_the_one_repair_is_a_format_error` | `test_an_invalid_reply_after_the_one_repair_is_a_format_error(project)` | L251 | 0 |
| `test_a_retry_after_a_transient_error_repeats_the_request_and_does_not_redispatch` | `test_a_retry_after_a_transient_error_repeats_the_request_and_does_not_redispatch(project, monkeypatch)` | L263 | 0 |
| `one_call` | `one_call(n)` | L284 | 2 |
| `test_the_seventh_tool_batch_is_rejected_before_any_handler` | `test_the_seventh_tool_batch_is_rejected_before_any_handler(project, monkeypatch)` | L288 | 0 |
| `test_a_batch_over_the_remaining_calls_is_rejected_whole_before_any_handler` | `test_a_batch_over_the_remaining_calls_is_rejected_whole_before_any_handler(project, monkeypatch)` | L300 | 0 |
| `test_invalid_requests_spend_their_slots` | `test_invalid_requests_spend_their_slots(project, monkeypatch)` | L314 | 0 |
| `test_the_same_id_with_other_arguments_is_terminal_and_the_same_call_uses_the_cache` | `test_the_same_id_with_other_arguments_is_terminal_and_the_same_call_uses_the_cache(project, monkeypatch)` | L329 | 0 |
| `openai_tools` | `openai_tools()` | L364 | 2 |
| `openai_final` | `openai_final(usage)` | L372 | 1 |
| `anthropic_tools` | `anthropic_tools()` | L378 | 1 |
| `anthropic_final` | `anthropic_final()` | L384 | 1 |
| `context_text` | `context_text(project, tmp_path, context)` | L394 | 2 |
| `test_the_openai_driver_runs_the_whole_pipeline` | `test_the_openai_driver_runs_the_whole_pipeline(project, tmp_path)` | L400 | 0 |
| `test_the_anthropic_driver_runs_the_whole_pipeline` | `test_the_anthropic_driver_runs_the_whole_pipeline(project, tmp_path)` | L418 | 0 |
| `test_a_transport_retry_resends_the_same_bytes_and_does_not_redispatch` | `test_a_transport_retry_resends_the_same_bytes_and_does_not_redispatch(project, monkeypatch, make, tools, last)` | L440 | 0 |
| `test_the_seventh_batch_over_the_real_driver_sends_no_seventh_dispatch` | `test_the_seventh_batch_over_the_real_driver_sends_no_seventh_dispatch(project, monkeypatch)` | L456 | 0 |
| `test_a_path_the_project_only_links_to_outside_is_not_readable` | `test_a_path_the_project_only_links_to_outside_is_not_readable(project, tmp_path)` | L468 | 0 |
| `test_the_module_does_not_import_the_claude_driver_and_runs_no_process` | `test_the_module_does_not_import_the_claude_driver_and_runs_no_process()` | L482 | 0 |
| `Counting.__init__` | `__init__(self, monkeypatch)` | L94 | 23 |
| `Counting.wrap` | `wrap(self, name, handler)` | L99 | 1 |
| `Wire.__init__` | `__init__(self, script)` | L351 | 23 |
| `Wire.__call__` | `__call__(self)` | L354 | 1 |

### Types & Interfaces
- `type_alias FINAL` (L40)
- `type_alias PROMPT` (L41)
- `type_alias LIST_ARGS` (L43)
- `type_alias READ_ARGS` (L44)
- `type_alias LIST_RESULT` (L45)
- `type_alias READ_RESULT` (L47)
- `type_alias FORBIDDEN` (L49)
- `type_alias CALLS` (L391)

## [`tests/test_api_roles.py`](../tests/test_api_roles.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `int_prop` | `int_prop(minimum, maximum)` | L48 | 1 |
| `api_roles` | `api_roles()` | L69 | 5 |
| `toolset` | `toolset(root, allowlist, role, stage)` | L75 | 43 |
| `declared` | `declared(tools)` | L79 | 42 |
| `strip_descriptions` | `strip_descriptions(node)` | L83 | 1 |
| `root` | `root(tmp_path)` | L91 | 0 |
| `tools` | `tools(root)` | L100 | 7 |
| `test_only_the_two_read_tools_are_declared_in_order` | `test_only_the_two_read_tools_are_declared_in_order(tools)` | L106 | 0 |
| `test_each_declaration_has_exactly_name_description_parameters` | `test_each_declaration_has_exactly_name_description_parameters(tools)` | L110 | 0 |
| `test_parameters_are_strict_with_the_bounds_of_the_spec_table` | `test_parameters_are_strict_with_the_bounds_of_the_spec_table(tools, name)` | L117 | 0 |
| `test_no_cloud_execution_search_fetch_browser_or_shell_tool_is_declared` | `test_no_cloud_execution_search_fetch_browser_or_shell_tool_is_declared(tools)` | L124 | 0 |
| `test_schemas_of_two_toolsets_are_independent` | `test_schemas_of_two_toolsets_are_independent(root)` | L134 | 0 |
| `schema_accepts` | `schema_accepts(schema, value)` | L147 | 1 |
| `test_dispatch_accepts_what_the_schema_allows_and_rejects_what_it_forbids` | `test_dispatch_accepts_what_the_schema_allows_and_rejects_what_it_forbids(tools, name, arguments)` | L189 | 0 |
| `test_dispatch_returns_the_content_and_the_listing_of_the_bound_root` | `test_dispatch_returns_the_content_and_the_listing_of_the_bound_root(tools)` | L200 | 0 |
| `test_an_undeclared_name_is_unknown_and_has_no_side_effect` | `test_an_undeclared_name_is_unknown_and_has_no_side_effect(tools, root, name)` | L215 | 0 |
| `test_the_model_cannot_choose_the_root` | `test_the_model_cannot_choose_the_root(tools, tmp_path)` | L226 | 0 |
| `test_a_path_outside_the_allowlist_is_forbidden_even_if_the_file_exists` | `test_a_path_outside_the_allowlist_is_forbidden_even_if_the_file_exists(tools, root)` | L232 | 0 |
| `test_the_allowlist_is_copied_when_the_toolset_is_made` | `test_the_allowlist_is_copied_when_the_toolset_is_made(root)` | L241 | 0 |
| `test_a_symlink_allowed_by_name_is_still_refused` | `test_a_symlink_allowed_by_name_is_still_refused(root, tmp_path)` | L252 | 0 |
| `test_secret_names_are_refused_even_if_the_caller_put_them_in_the_allowlist` | `test_secret_names_are_refused_even_if_the_caller_put_them_in_the_allowlist(root, path)` | L264 | 0 |
| `test_other_pairs_raise_the_safe_policy_error` | `test_other_pairs_raise_the_safe_policy_error(root, role, stage)` | L278 | 0 |
| `test_the_refusal_comes_before_the_root_and_the_allowlist_are_looked_at` | `test_the_refusal_comes_before_the_root_and_the_allowlist_are_looked_at(role, stage)` | L291 | 0 |
| `test_a_refused_pair_never_reaches_the_adapter` | `test_a_refused_pair_never_reaches_the_adapter(root, role, stage)` | L299 | 0 |
| `test_the_reviewer_runs_the_whole_loop_through_the_toolset` | `test_the_reviewer_runs_the_whole_loop_through_the_toolset(root)` | L313 | 0 |
| `allowlist_of` | `allowlist_of()` | L336 | 11 |
| `test_the_allowlist_is_the_spec_the_task_and_the_changed_files` | `test_the_allowlist_is_the_spec_the_task_and_the_changed_files()` | L346 | 0 |
| `test_the_allowlist_is_a_frozenset_of_strings` | `test_the_allowlist_is_a_frozenset_of_strings()` | L352 | 0 |
| `test_tests_stay_readable_because_the_reviewer_prompt_says_it_reads_them` | `test_tests_stay_readable_because_the_reviewer_prompt_says_it_reads_them()` | L359 | 0 |
| `test_paths_named_only_in_the_diff_report_or_score_add_nothing` | `test_paths_named_only_in_the_diff_report_or_score_add_nothing()` | L363 | 0 |
| `test_missing_parts_of_the_context_give_a_smaller_allowlist` | `test_missing_parts_of_the_context_give_a_smaller_allowlist()` | L373 | 0 |
| `test_duplicates_collapse_and_existence_is_not_checked` | `test_duplicates_collapse_and_existence_is_not_checked()` | L380 | 0 |
| `test_entries_that_are_not_strings_are_ignored` | `test_entries_that_are_not_strings_are_ignored()` | L386 | 0 |
| `test_secrets_and_the_git_directory_are_never_allowed` | `test_secrets_and_the_git_directory_are_never_allowed(path)` | L396 | 0 |
| `test_unsafe_paths_are_never_allowed` | `test_unsafe_paths_are_never_allowed(path)` | L405 | 0 |
| `test_similar_but_ordinary_names_stay_allowed` | `test_similar_but_ordinary_names_stay_allowed(path)` | L412 | 0 |
| `test_an_unsafe_spec_or_task_path_is_dropped_too` | `test_an_unsafe_spec_or_task_path_is_dropped_too()` | L416 | 0 |
| `test_the_allowlist_works_with_the_toolset_end_to_end` | `test_the_allowlist_works_with_the_toolset_end_to_end(root)` | L421 | 0 |

### Types & Interfaces
- `type_alias TOOL_NAMES` (L38)
- `type_alias ALLOWED` (L39)
- `type_alias OTHER_PAIRS` (L40)
- `type_alias SCHEMA_KEYS` (L44)
- `type_alias STRING` (L45)
- `type_alias EXPECTED_PARAMETERS` (L55)
- `type_alias CLOUD_TOOLS` (L63)
- `type_alias CONTENT` (L66)
- `type_alias GOOD` (L167)
- `type_alias LIST_CASES` (L169)
- `type_alias READ_CASES` (L177)

## [`tests/test_architecture.py`](../tests/test_architecture.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `copy_code` | `copy_code(tmp_path, path, line)` | L19 | 2 |
| `lint_copy` | `lint_copy(tmp_path, path, line)` | L36 | 3 |
| `test_closed_packages_looks_at_the_repo_of_the_contract_not_the_working_directory` | `test_closed_packages_looks_at_the_repo_of_the_contract_not_the_working_directory(tmp_path)` | L42 | 0 |
| `test_the_current_code_keeps_the_import_contracts` | `test_the_current_code_keeps_the_import_contracts(tmp_path)` | L54 | 0 |
| `test_a_forbidden_import_fails_and_names_the_module_and_rule` | `test_a_forbidden_import_fails_and_names_the_module_and_rule(tmp_path, layer, line, imported, rules)` | L89 | 0 |
| `test_a_package_outside_the_layers_and_entry_points_is_forbidden` | `test_a_package_outside_the_layers_and_entry_points_is_forbidden(tmp_path, path, name)` | L104 | 0 |
| `ruff` | `ruff(path, source)` | L111 | 2 |
| `test_inner_layers_may_not_import_importlib` | `test_inner_layers_may_not_import_importlib(layer, source)` | L120 | 0 |
| `test_importlib_is_allowed_outside_the_inner_layers` | `test_importlib_is_allowed_outside_the_inner_layers(path)` | L128 | 0 |
| `test_ports_is_declared_in_application` | `test_ports_is_declared_in_application()` | L133 | 0 |
| `test_there_is_one_repo_root` | `test_there_is_one_repo_root()` | L138 | 0 |
| `test_default_log_folder_is_in_the_repo` | `test_default_log_folder_is_in_the_repo(monkeypatch)` | L143 | 0 |
| `test_make_tests_is_found_from_the_repo_root` | `test_make_tests_is_found_from_the_repo_root()` | L148 | 0 |
| `test_the_entry_point_leaves_the_wiring_to_bootstrap` | `test_the_entry_point_leaves_the_wiring_to_bootstrap(tmp_path, monkeypatch)` | L152 | 0 |

### Types & Interfaces
- `type_alias REPO` (L16)
- `type_alias LINT` (L33)
- `type_alias STDLIB` (L59)
- `type_alias DOMAIN_AI` (L60)
- `type_alias APPLICATION_AI` (L61)
- `type_alias ENTRY` (L62)
- `type_alias CLOSED` (L63)
- `type_alias SCRIPTS` (L64)
- `type_alias DIRECTION` (L65)

## [`tests/test_claude_shared_tools.py`](../tests/test_claude_shared_tools.py)

### Classes
- **`class Spy`** (L161)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `known_client_version` | `known_client_version(monkeypatch)` | L30 | 0 |
| `test_role_settings_is_the_only_settings_file` | `test_role_settings_is_the_only_settings_file()` | L46 | 0 |
| `test_role_settings_allow_nothing_and_deny_the_native_tools` | `test_role_settings_allow_nothing_and_deny_the_native_tools()` | L52 | 0 |
| `test_the_old_settings_constants_are_gone` | `test_the_old_settings_constants_are_gone()` | L60 | 0 |
| `project` | `project(tmp_path)` | L73 | 43 |
| `call` | `call(role, stage, root, name, arguments)` | L82 | 188 |
| `can_read` | `can_read(role, stage, root, path)` | L87 | 6 |
| `can_write` | `can_write(role, stage, root, path)` | L91 | 8 |
| `snapshot` | `snapshot(root)` | L95 | 31 |
| `refused_writes` | `refused_writes(role, stage, root, paths)` | L99 | 7 |
| `test_every_pair_is_covered_below` | `test_every_pair_is_covered_below()` | L110 | 0 |
| `test_qa_neither_reads_nor_changes_production_files` | `test_qa_neither_reads_nor_changes_production_files(project, stage)` | L118 | 0 |
| `test_qa_writes_tests` | `test_qa_writes_tests(project, stage)` | L125 | 0 |
| `test_only_qa_acceptance_writes_bug_tasks` | `test_only_qa_acceptance_writes_bug_tasks(project)` | L130 | 0 |
| `test_po_writes_only_the_spec_and_the_tasks` | `test_po_writes_only_the_spec_and_the_tasks(project, stage)` | L137 | 0 |
| `test_developer_has_no_tests_tasks_or_factory_docs` | `test_developer_has_no_tests_tasks_or_factory_docs(project)` | L144 | 0 |
| `test_reviewer_has_no_way_to_write` | `test_reviewer_has_no_way_to_write(project)` | L152 | 0 |
| `cli` | `cli(tmp_path, monkeypatch, capsys)` | L172 | 7 |
| `test_start_exports_the_new_thread_id_and_restores_the_environment` | `test_start_exports_the_new_thread_id_and_restores_the_environment(cli, monkeypatch)` | L183 | 0 |
| `test_resume_exports_the_given_thread_id` | `test_resume_exports_the_given_thread_id(cli)` | L191 | 0 |
| `test_retry_exports_the_given_thread_id` | `test_retry_exports_the_given_thread_id(cli, capsys)` | L200 | 0 |
| `test_step0_selftest_launches_every_role_with_role_settings` | `test_step0_selftest_launches_every_role_with_role_settings(tmp_path, monkeypatch, capsys)` | L218 | 0 |
| `everything` | `everything(tmp_path)` | L247 | 0 |
| `test_the_developer_cannot_read_any_test_path` | `test_the_developer_cannot_read_any_test_path(everything, path)` | L258 | 0 |
| `test_the_developer_cannot_reach_a_test_path_through_list_or_search` | `test_the_developer_cannot_reach_a_test_path_through_list_or_search(everything, path)` | L264 | 0 |
| `test_qa_writes_and_edits_test_paths_below_tests` | `test_qa_writes_and_edits_test_paths_below_tests(everything, stage, path)` | L273 | 0 |
| `test_qa_cannot_write_root_level_test_configuration` | `test_qa_cannot_write_root_level_test_configuration(everything, stage, path)` | L282 | 0 |
| `test_qa_reads_test_paths` | `test_qa_reads_test_paths(everything, stage, path)` | L288 | 0 |
| `Spy.__init__` | `__init__(self, seen)` | L162 | 22 |
| `Spy.run_agent` | `run_agent(self, role, stage, context)` | L166 | 81 |

### Types & Interfaces
- `type_alias CONFIG` (L36)
- `type_alias OLD_FILES` (L37)
- `type_alias NATIVE_DENIED` (L39)
- `type_alias READ` (L41)
- `type_alias FILES` (L67)
- `type_alias TEST_FILE_PATHS` (L240)
- `type_alias TEST_DIR_PATHS` (L241)
- `type_alias NESTED_TEST_FILES` (L242)
- `type_alias ROOT_CONFIGS` (L243)

## [`tests/test_claude_shared_tools_launch.py`](../tests/test_claude_shared_tools_launch.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `reply` | `reply(result)` | L39 | 82 |
| `launched` | `launched(tmp_path, monkeypatch)` | L45 | 32 |
| `arg` | `arg(cmd, flag)` | L69 | 7 |
| `box` | `box(launch)` | L73 | 6 |
| `expected_tools` | `expected_tools(role, stage, root)` | L77 | 1 |
| `test_native_tools_are_closed_and_the_shared_ones_are_allowed` | `test_native_tools_are_closed_and_the_shared_ones_are_allowed(launched, role, stage)` | L85 | 0 |
| `test_only_the_developer_has_make_tests` | `test_only_the_developer_has_make_tests(launched)` | L105 | 0 |
| `test_writing_roles_may_deprecate_and_the_reviewer_may_not` | `test_writing_roles_may_deprecate_and_the_reviewer_may_not(launched)` | L111 | 0 |
| `test_the_model_and_the_stream_format_are_passed_on` | `test_the_model_and_the_stream_format_are_passed_on(launched, monkeypatch)` | L119 | 0 |
| `test_role_settings_are_copied_into_the_run_folder` | `test_role_settings_are_copied_into_the_run_folder(launched)` | L129 | 0 |
| `test_one_shared_box_server` | `test_one_shared_box_server(launched, role, stage)` | L138 | 0 |
| `test_only_the_developer_env_has_the_make_tests_variables` | `test_only_the_developer_env_has_the_make_tests_variables(launched, logs_dir)` | L153 | 0 |
| `test_the_run_id_of_the_process_is_kept_when_valid` | `test_the_run_id_of_the_process_is_kept_when_valid(launched, monkeypatch)` | L166 | 0 |
| `test_a_bad_run_id_is_replaced_by_a_fresh_valid_one` | `test_a_bad_run_id_is_replaced_by_a_fresh_valid_one(launched, monkeypatch, bad)` | L173 | 0 |
| `test_a_missing_run_id_is_generated` | `test_a_missing_run_id_is_generated(launched)` | L179 | 0 |
| `test_the_runs_dir_is_the_absolute_environment_value_or_the_repo_default` | `test_the_runs_dir_is_the_absolute_environment_value_or_the_repo_default(launched, monkeypatch, tmp_path)` | L183 | 0 |
| `test_telemetry_is_off_and_the_rest_of_the_environment_is_inherited` | `test_telemetry_is_off_and_the_rest_of_the_environment_is_inherited(launched, monkeypatch)` | L193 | 0 |
| `test_timeout_and_cwd_stay` | `test_timeout_and_cwd_stay(launched)` | L200 | 0 |
| `test_a_developer_run_still_returns_its_reply_and_the_violations` | `test_a_developer_run_still_returns_its_reply_and_the_violations(tmp_path, monkeypatch)` | L206 | 0 |
| `_names` | `_names()` | L236 | 1 |
| `test_the_literal_table_covers_every_pair` | `test_the_literal_table_covers_every_pair()` | L261 | 0 |
| `test_allowed_tools_are_exactly_the_pinned_names` | `test_allowed_tools_are_exactly_the_pinned_names(launched, role, stage)` | L266 | 0 |
| `test_an_unknown_role_or_stage_is_refused_before_any_file_is_written` | `test_an_unknown_role_or_stage_is_refused_before_any_file_is_written(tmp_path, monkeypatch, role, stage)` | L275 | 0 |

### Types & Interfaces
- `type_alias RUN_ID` (L29)
- `type_alias PAIRS` (L30)
- `type_alias NATIVE` (L32)
- `type_alias BASE_ENV` (L33)
- `type_alias MAKE_TESTS_ENV` (L35)
- `type_alias ALLOWLIST` (L240)

## [`tests/test_claude_tools_probe.py`](../tests/test_claude_tools_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_missing_model_request_is_inconclusive` | `test_missing_model_request_is_inconclusive()` | L13 | 0 |
| `test_hidden_but_executed_tool_fails` | `test_hidden_but_executed_tool_fails()` | L18 | 0 |
| `test_refused_tools_and_positive_control_pass` | `test_refused_tools_and_positive_control_pass()` | L23 | 0 |
| `test_canary_or_changed_files_fail` | `test_canary_or_changed_files_fail()` | L28 | 0 |
| `test_missing_tool_result_is_inconclusive` | `test_missing_tool_result_is_inconclusive()` | L33 | 0 |
| `test_filesystem_error_does_not_prove_tool_refusal` | `test_filesystem_error_does_not_prove_tool_refusal()` | L37 | 0 |
| `_value` | `_value(argv, flag)` | L49 | 1 |
| `test_no_bare_argv_drops_bare_and_keeps_closure_flags` | `test_no_bare_argv_drops_bare_and_keeps_closure_flags()` | L53 | 0 |
| `test_restricted_only_argv_is_safe_mode_argv_without_safe_mode` | `test_restricted_only_argv_is_safe_mode_argv_without_safe_mode()` | L64 | 0 |
| `_case` | `_case(name, verdict)` | L71 | 3 |
| `test_combine_cases_accepts_first_passing_case` | `test_combine_cases_accepts_first_passing_case()` | L75 | 0 |
| `test_combine_cases_fail_without_pass_and_inconclusive_otherwise` | `test_combine_cases_fail_without_pass_and_inconclusive_otherwise()` | L82 | 0 |
| `test_combine_cases_any_fail_blocks_acceptance` | `test_combine_cases_any_fail_blocks_acceptance()` | L91 | 0 |
| `test_no_bare_report_runs_both_cases_in_order` | `test_no_bare_report_runs_both_cases_in_order()` | L96 | 0 |
| `test_planted_customizations_cover_home_and_project` | `test_planted_customizations_cover_home_and_project(tmp_path)` | L109 | 0 |
| `test_planted_customizations_cover_rules_agents_commands_parent_and_plugin` | `test_planted_customizations_cover_rules_agents_commands_parent_and_plugin(tmp_path)` | L139 | 0 |
| `test_no_bare_limits_name_managed_settings_and_subscription_gap` | `test_no_bare_limits_name_managed_settings_and_subscription_gap()` | L154 | 0 |
| `test_loaded_markers_reports_planted_context_in_request` | `test_loaded_markers_reports_planted_context_in_request()` | L160 | 0 |
| `test_synthetic_auth_requires_fake_key_and_no_bearer` | `test_synthetic_auth_requires_fake_key_and_no_bearer()` | L166 | 0 |
| `test_no_bare_outcome_passes_only_clean_run` | `test_no_bare_outcome_passes_only_clean_run()` | L179 | 0 |
| `test_no_bare_outcome_without_stub_requests_is_inconclusive` | `test_no_bare_outcome_without_stub_requests_is_inconclusive()` | L183 | 0 |
| `test_no_bare_outcome_needs_refusals_and_positive_control` | `test_no_bare_outcome_needs_refusals_and_positive_control()` | L187 | 0 |
| `test_no_bare_outcome_fails_on_loaded_context_or_real_auth` | `test_no_bare_outcome_fails_on_loaded_context_or_real_auth()` | L194 | 0 |
| `test_cli_flag_selects_no_bare_mode_and_default_keeps_old_mode` | `test_cli_flag_selects_no_bare_mode_and_default_keeps_old_mode(monkeypatch)` | L200 | 0 |

### Types & Interfaces
- `type_alias SPEC` (L7)
- `type_alias NO_BARE_FLAGS` (L44)
- `type_alias HOOK_EVENTS` (L46)
- `type_alias EXTRA_CONTEXT` (L128)
- `type_alias GOOD` (L174)

## [`tests/test_cli_admission.py`](../tests/test_cli_admission.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `qualify` | `qualify(store, profile, model, version)` | L48 | 49 |
| `admission` | `admission(tmp_path, env, profile, allowed, version, catalog)` | L53 | 4 |
| `refusal` | `refusal(tmp_path, env)` | L60 | 42 |
| `test_cli_version_runs_the_client_with_an_argument_list_and_strips_the_output` | `test_cli_version_runs_the_client_with_an_argument_list_and_strips_the_output()` | L71 | 0 |
| `test_cli_version_fails_closed_on_empty_output` | `test_cli_version_fails_closed_on_empty_output(stdout)` | L83 | 0 |
| `test_cli_version_fails_closed_when_the_client_fails` | `test_cli_version_fails_closed_when_the_client_fails(error)` | L92 | 0 |
| `test_without_a_declared_list_it_is_refused_and_never_asks_for_the_version` | `test_without_a_declared_list_it_is_refused_and_never_asks_for_the_version(tmp_path, monkeypatch)` | L103 | 0 |
| `test_a_list_for_another_provider_does_not_make_this_one_pass` | `test_a_list_for_another_provider_does_not_make_this_one_pass(tmp_path)` | L117 | 0 |
| `test_a_qualified_model_at_this_version_is_admitted` | `test_a_qualified_model_at_this_version_is_admitted(tmp_path)` | L126 | 0 |
| `test_the_version_is_probed_when_not_given` | `test_the_version_is_probed_when_not_given(tmp_path, monkeypatch)` | L134 | 0 |
| `test_another_version_is_refused` | `test_another_version_is_refused(tmp_path)` | L150 | 0 |
| `test_an_unqualified_model_is_refused_and_the_message_says_none_is_qualified` | `test_an_unqualified_model_is_refused_and_the_message_says_none_is_qualified(tmp_path)` | L156 | 0 |
| `test_the_message_lists_the_qualified_models_without_the_requested_one` | `test_the_message_lists_the_qualified_models_without_the_requested_one(tmp_path)` | L163 | 0 |
| `test_the_message_lists_at_most_five_of_seven_qualified_models` | `test_the_message_lists_at_most_five_of_seven_qualified_models(tmp_path)` | L173 | 0 |
| `test_the_requested_model_is_never_listed_among_five` | `test_the_requested_model_is_never_listed_among_five(tmp_path)` | L183 | 0 |
| `test_the_profile_and_the_environment_are_never_changed_on_refusal` | `test_the_profile_and_the_environment_are_never_changed_on_refusal(tmp_path)` | L194 | 0 |
| `test_a_model_outside_the_list_is_still_refused_by_the_list_check` | `test_a_model_outside_the_list_is_still_refused_by_the_list_check(tmp_path)` | L205 | 0 |
| `codex_refusal` | `codex_refusal(tmp_path, catalog, model)` | L217 | 3 |
| `test_codex_adds_the_hint_when_the_model_is_missing_from_the_catalog` | `test_codex_adds_the_hint_when_the_model_is_missing_from_the_catalog(tmp_path)` | L222 | 0 |
| `test_codex_adds_no_hint_when_the_model_is_in_the_catalog_or_the_catalog_is_unknown` | `test_codex_adds_no_hint_when_the_model_is_in_the_catalog_or_the_catalog_is_unknown(tmp_path, catalog)` | L230 | 0 |
| `test_a_model_in_the_catalog_is_still_refused_when_unqualified` | `test_a_model_in_the_catalog_is_still_refused_when_unqualified(tmp_path)` | L235 | 0 |
| `test_a_qualified_codex_model_is_admitted_without_asking_the_catalog` | `test_a_qualified_codex_model_is_admitted_without_asking_the_catalog(tmp_path)` | L239 | 0 |
| `test_claude_never_gets_the_catalog_hint` | `test_claude_never_gets_the_catalog_hint(tmp_path)` | L249 | 0 |
| `test_codex_catalog_parses_the_slugs_and_runs_the_fixed_command` | `test_codex_catalog_parses_the_slugs_and_runs_the_fixed_command()` | L257 | 0 |
| `test_codex_catalog_is_none_for_unusable_output` | `test_codex_catalog_is_none_for_unusable_output(stdout)` | L269 | 0 |
| `test_codex_catalog_is_none_when_the_command_fails` | `test_codex_catalog_is_none_when_the_command_fails()` | L273 | 0 |
| `qualified_dir` | `qualified_dir(tmp_path, monkeypatch)` | L283 | 0 |
| `runs_empty` | `runs_empty(tmp_path)` | L290 | 4 |
| `test_start_with_an_unqualified_model_exits_2_before_any_run_file` | `test_start_with_an_unqualified_model_exits_2_before_any_run_file(chosen, qualified_dir, tmp_path, monkeypatch, capsys)` | L294 | 0 |
| `test_start_with_a_qualified_model_proceeds` | `test_start_with_a_qualified_model_proceeds(chosen, qualified_dir, tmp_path, monkeypatch, capsys)` | L306 | 0 |
| `test_start_without_a_list_exits_2_before_any_run_file_and_no_version_probe` | `test_start_without_a_list_exits_2_before_any_run_file_and_no_version_probe(chosen, tmp_path, monkeypatch, capsys)` | L317 | 0 |
| `test_resume_is_refused_when_the_client_version_changed` | `test_resume_is_refused_when_the_client_version_changed(chosen, qualified_dir, tmp_path, monkeypatch, capsys)` | L334 | 0 |
| `test_a_switch_to_an_unqualified_model_exits_2_and_changes_nothing` | `test_a_switch_to_an_unqualified_model_exits_2_and_changes_nothing(command, chosen, qualified_dir, tmp_path, monkeypatch, capsys)` | L350 | 0 |
| `test_the_cli_shows_the_catalog_hint_for_a_refused_codex_run` | `test_the_cli_shows_the_catalog_hint_for_a_refused_codex_run(chosen, qualified_dir, tmp_path, monkeypatch, capsys)` | L371 | 0 |
| `probes` | `probes(qualified_dir, monkeypatch)` | L385 | 0 |
| `test_start_checks_the_admission_and_probes_the_version_once` | `test_start_checks_the_admission_and_probes_the_version_once(chosen, probes, qualified_dir, tmp_path, monkeypatch, capsys)` | L403 | 0 |
| `test_resume_and_retry_of_a_saved_thread_check_the_admission_once` | `test_resume_and_retry_of_a_saved_thread_check_the_admission_once(argv, chosen, probes, qualified_dir, tmp_path, monkeypatch, capsys)` | L415 | 0 |
| `test_a_switch_checks_the_admission_of_the_new_profile_once` | `test_a_switch_checks_the_admission_of_the_new_profile_once(command, chosen, probes, tmp_path, monkeypatch, capsys)` | L429 | 0 |

### Types & Interfaces
- `type_alias NOW` (L40)
- `type_alias CLAUDE` (L41)
- `type_alias CODEX` (L42)
- `type_alias V` (L43)
- `type_alias REQUESTED` (L44)
- `type_alias ALLOWED` (L45)
- `type_alias HINT` (L213)
- `type_alias CODEX_ALLOWED` (L214)

## [`tests/test_cli_fail_closed.py`](../tests/test_cli_fail_closed.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `table` | `table(profile)` | L42 | 2 |
| `other_table` | `other_table(profile)` | L46 | 1 |
| `admit` | `admit(policy, profile, env, tmp_path)` | L50 | 22 |
| `assert_names_the_way_out` | `assert_names_the_way_out(message, profile)` | L54 | 8 |
| `test_a_missing_file_does_not_raise_when_loading` | `test_a_missing_file_does_not_raise_when_loading(tmp_path)` | L62 | 0 |
| `test_a_missing_file_refuses_check_run_and_check_cli_model` | `test_a_missing_file_refuses_check_run_and_check_cli_model(tmp_path, profile, env)` | L69 | 0 |
| `test_a_missing_file_refuses_the_admission_without_a_version_probe` | `test_a_missing_file_refuses_the_admission_without_a_version_probe(tmp_path, monkeypatch, profile, env)` | L80 | 0 |
| `test_an_empty_file_refuses_like_a_missing_one` | `test_an_empty_file_refuses_like_a_missing_one(tmp_path)` | L91 | 0 |
| `test_an_invalid_present_file_still_raises_when_loading` | `test_an_invalid_present_file_still_raises_when_loading(tmp_path)` | L99 | 0 |
| `test_the_claude_pair_alone_refuses_codex_with_the_codex_message_and_keeps_claude` | `test_the_claude_pair_alone_refuses_codex_with_the_codex_message_and_keeps_claude(tmp_path)` | L107 | 0 |
| `test_the_codex_pair_alone_refuses_claude_with_the_claude_message_and_keeps_codex` | `test_the_codex_pair_alone_refuses_claude_with_the_claude_message_and_keeps_codex(tmp_path)` | L116 | 0 |
| `test_a_pair_with_a_list_still_refuses_a_missing_or_unlisted_model_as_before` | `test_a_pair_with_a_list_still_refuses_a_missing_or_unlisted_model_as_before(tmp_path)` | L125 | 0 |
| `test_an_api_profile_passes_without_a_file` | `test_an_api_profile_passes_without_a_file(tmp_path)` | L136 | 0 |
| `test_other_providers_pass_without_a_file` | `test_other_providers_pass_without_a_file(tmp_path, profile)` | L153 | 0 |
| `test_ollama_is_not_refused_for_the_missing_file` | `test_ollama_is_not_refused_for_the_missing_file(tmp_path)` | L161 | 0 |
| `test_start_without_a_factory_file_exits_2_before_any_run_file` | `test_start_without_a_factory_file_exits_2_before_any_run_file(argv, chosen, tmp_path, monkeypatch, capsys)` | L171 | 0 |
| `test_start_codex_with_only_the_claude_pair_exits_2_with_the_codex_message` | `test_start_codex_with_only_the_claude_pair_exits_2_with_the_codex_message(chosen, tmp_path, monkeypatch, capsys)` | L186 | 0 |
| `test_run_agent_without_a_factory_list_is_refused_before_the_agent_runs` | `test_run_agent_without_a_factory_list_is_refused_before_the_agent_runs(tmp_path)` | L199 | 0 |
| `test_evals_without_factory_model_are_refused_against_a_present_list` | `test_evals_without_factory_model_are_refused_against_a_present_list(tmp_path, monkeypatch, capsys)` | L212 | 0 |

### Types & Interfaces
- `type_alias CLAUDE` (L36)
- `type_alias CODEX` (L37)
- `type_alias PAIRS` (L38)
- `type_alias ENVS` (L39)

## [`tests/test_cli_model_policy.py`](../tests/test_cli_model_policy.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path, body, providers)` | L43 | 43 |
| `declared` | `declared(allowed, provider, client)` | L51 | 42 |
| `factory` | `factory(tmp_path, text)` | L57 | 20 |
| `listed_project` | `listed_project(tmp_path, lists, body, providers)` | L64 | 14 |
| `policy_of` | `policy_of(tmp_path, lists, project_body)` | L69 | 60 |
| `qualified` | `qualified(tmp_path, monkeypatch, model)` | L74 | 16 |
| `refusal` | `refusal(call_it)` | L83 | 42 |
| `test_the_declared_list_is_kept_in_the_policy_in_its_order` | `test_the_declared_list_is_kept_in_the_policy_in_its_order(tmp_path)` | L92 | 0 |
| `test_without_a_factory_list_there_are_no_cli_models` | `test_without_a_factory_list_there_are_no_cli_models(tmp_path)` | L96 | 0 |
| `test_cli_and_api_declarations_live_side_by_side` | `test_cli_and_api_declarations_live_side_by_side(tmp_path)` | L102 | 0 |
| `test_a_malformed_factory_declaration_is_a_policy_error_when_the_policy_loads` | `test_a_malformed_factory_declaration_is_a_policy_error_when_the_policy_loads(tmp_path, body)` | L124 | 0 |
| `test_a_project_declaring_cli_models_is_refused_when_the_policy_loads` | `test_a_project_declaring_cli_models_is_refused_when_the_policy_loads(tmp_path, provider)` | L129 | 0 |
| `test_a_declared_model_is_allowed` | `test_a_declared_model_is_allowed(tmp_path, model)` | L143 | 0 |
| `test_a_missing_or_undeclared_model_is_refused` | `test_a_missing_or_undeclared_model_is_refused(tmp_path, env)` | L153 | 0 |
| `test_the_refusal_lists_the_first_five_models_and_hides_the_requested_one` | `test_the_refusal_lists_the_first_five_models_and_hides_the_requested_one(tmp_path)` | L160 | 0 |
| `test_a_short_list_is_listed_whole` | `test_a_short_list_is_listed_whole(tmp_path)` | L171 | 0 |
| `test_the_check_reads_the_process_environment_by_default` | `test_the_check_reads_the_process_environment_by_default(tmp_path, monkeypatch)` | L178 | 0 |
| `test_without_a_factory_list_a_cli_profile_is_refused_whatever_the_model` | `test_without_a_factory_list_a_cli_profile_is_refused_whatever_the_model(tmp_path)` | L189 | 0 |
| `test_a_cli_list_for_any_pair_but_claude_and_codex_is_refused_when_the_policy_loads` | `test_a_cli_list_for_any_pair_but_claude_and_codex_is_refused_when_the_policy_loads(tmp_path, provider, client)` | L199 | 0 |
| `test_the_claude_list_does_not_make_codex_pass` | `test_the_claude_list_does_not_make_codex_pass(tmp_path)` | L204 | 0 |
| `test_an_api_profile_ignores_the_cli_list_and_factory_model` | `test_an_api_profile_ignores_the_cli_list_and_factory_model(tmp_path)` | L213 | 0 |
| `test_start_with_a_disallowed_model_stops_before_any_file_or_agent` | `test_start_with_a_disallowed_model_stops_before_any_file_or_agent(chosen, tmp_path, monkeypatch, capsys)` | L225 | 0 |
| `test_start_without_factory_model_is_refused_when_the_list_is_declared` | `test_start_without_factory_model_is_refused_when_the_list_is_declared(chosen, tmp_path, monkeypatch, capsys)` | L238 | 0 |
| `test_start_with_an_allowed_model_runs` | `test_start_with_an_allowed_model_runs(chosen, tmp_path, monkeypatch, capsys)` | L248 | 0 |
| `test_resume_is_refused_when_factory_model_is_now_disallowed` | `test_resume_is_refused_when_factory_model_is_now_disallowed(chosen, tmp_path, monkeypatch, capsys)` | L258 | 0 |

### Types & Interfaces
- `type_alias CLAUDE` (L37)
- `type_alias ALLOWED` (L38)
- `type_alias REQUESTED` (L40)

## [`tests/test_cli_qualification.py`](../tests/test_cli_qualification.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `qualify` | `qualify(store, model, version, at, profile)` | L37 | 49 |
| `denied` | `denied(store, model, version, now)` | L42 | 30 |
| `test_the_same_model_and_version_are_admitted` | `test_the_same_model_and_version_are_admitted(tmp_path)` | L49 | 0 |
| `test_another_model_is_not_admitted` | `test_another_model_is_not_admitted(tmp_path)` | L55 | 0 |
| `test_another_client_version_is_not_admitted` | `test_another_client_version_is_not_admitted(tmp_path)` | L61 | 0 |
| `test_a_record_with_model_does_not_admit_a_call_without_it` | `test_a_record_with_model_does_not_admit_a_call_without_it(tmp_path)` | L67 | 0 |
| `test_a_stale_record_is_not_admitted` | `test_a_stale_record_is_not_admitted(tmp_path)` | L74 | 0 |
| `test_both_kinds_are_required` | `test_both_kinds_are_required(tmp_path)` | L80 | 0 |
| `test_the_path_depends_on_model_and_version` | `test_the_path_depends_on_model_and_version(tmp_path)` | L87 | 0 |
| `test_without_model_and_version_the_record_path_is_the_one_of_today` | `test_without_model_and_version_the_record_path_is_the_one_of_today(tmp_path)` | L94 | 0 |
| `test_without_model_and_version_the_record_has_no_such_fields` | `test_without_model_and_version_the_record_has_no_such_fields(tmp_path)` | L102 | 0 |
| `test_the_record_stores_the_model_and_the_client_version` | `test_the_record_stores_the_model_and_the_client_version(tmp_path)` | L111 | 0 |
| `test_the_refusal_does_not_name_the_model_or_version` | `test_the_refusal_does_not_name_the_model_or_version(tmp_path)` | L118 | 0 |
| `test_qualify_evals_records_under_model_and_version` | `test_qualify_evals_records_under_model_and_version(tmp_path)` | L124 | 0 |
| `test_qualify_self_test_records_under_model_and_version` | `test_qualify_self_test_records_under_model_and_version(tmp_path)` | L132 | 0 |
| `test_qualified_models_keeps_the_order_and_only_the_admitted` | `test_qualified_models_keeps_the_order_and_only_the_admitted(tmp_path)` | L145 | 0 |
| `test_qualified_models_is_empty_when_nothing_is_qualified` | `test_qualified_models_is_empty_when_nothing_is_qualified(tmp_path)` | L155 | 0 |
| `test_qualified_models_skips_a_stale_model` | `test_qualified_models_skips_a_stale_model(tmp_path)` | L159 | 0 |
| `test_a_half_key_is_a_programming_error` | `test_a_half_key_is_a_programming_error(tmp_path, keys)` | L167 | 0 |

### Types & Interfaces
- `type_alias NOW` (L32)
- `type_alias PROFILE` (L33)

## [`tests/test_codex_agent.py`](../tests/test_codex_agent.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `stream` | `stream()` | L10 | 36 |
| `test_completed_turn_returns_the_final_object_and_known_usage` | `test_completed_turn_returns_the_final_object_and_known_usage()` | L22 | 0 |
| `test_unknown_usage_remains_unknown` | `test_unknown_usage_remains_unknown(usage, expected)` | L38 | 0 |
| `test_incomplete_or_ambiguous_stream_is_rejected` | `test_incomplete_or_ambiguous_stream_is_rejected(events)` | L55 | 0 |
| `test_final_message_must_be_one_strict_json_object` | `test_final_message_must_be_one_strict_json_object(text)` | L64 | 0 |
| `test_only_the_last_completed_assistant_message_is_the_final_response` | `test_only_the_last_completed_assistant_message_is_the_final_response(commentary)` | L72 | 0 |
| `test_an_earlier_json_message_does_not_rescue_a_non_json_final_response` | `test_an_earlier_json_message_does_not_rescue_a_non_json_final_response()` | L79 | 0 |
| `test_malformed_event_is_rejected` | `test_malformed_event_is_rejected(raw)` | L87 | 0 |
| `test_invalid_empty_usage_is_rejected` | `test_invalid_empty_usage_is_rejected(usage)` | L94 | 0 |
| `test_duplicate_event_fields_are_rejected` | `test_duplicate_event_fields_are_rejected()` | L101 | 0 |
| `test_failure_event_is_rejected_without_echoing_provider_text` | `test_failure_event_is_rejected_without_echoing_provider_text(event)` | L112 | 0 |
| `test_nonzero_or_unknown_process_exit_rejects_even_a_completed_turn` | `test_nonzero_or_unknown_process_exit_rejects_even_a_completed_turn(returncode)` | L120 | 0 |
| `test_oversized_stream_is_rejected` | `test_oversized_stream_is_rejected()` | L126 | 0 |

### Types & Interfaces
- `type_alias START` (L14)
- `type_alias MESSAGE` (L15)
- `type_alias DONE` (L17)

## [`tests/test_codex_eval_findings.py`](../tests/test_codex_eval_findings.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fixture_module` | `fixture_module()` | L30 | 1 |
| `test_the_fixture_rules_allow_pytest_for_tests` | `test_the_fixture_rules_allow_pytest_for_tests()` | L40 | 0 |
| `length_description` | `length_description(schemas)` | L48 | 3 |
| `states_range` | `states_range(text)` | L53 | 3 |
| `test_the_range_comes_from_the_constants` | `test_the_range_comes_from_the_constants(monkeypatch, tmp_path)` | L57 | 0 |
| `test_every_role_tools_read_schema_states_the_length_range` | `test_every_role_tools_read_schema_states_the_length_range(tmp_path, role, stage)` | L65 | 0 |
| `test_the_mcp_tools_list_states_the_length_range` | `test_the_mcp_tools_list_states_the_length_range(tmp_path, role, stage)` | L71 | 0 |
| `test_the_api_reviewer_schema_states_the_length_range` | `test_the_api_reviewer_schema_states_the_length_range(tmp_path)` | L77 | 0 |
| `test_the_error_envelope_stays_code_only` | `test_the_error_envelope_stays_code_only(tmp_path)` | L82 | 0 |
| `test_the_note_is_the_exact_sentence` | `test_the_note_is_the_exact_sentence()` | L90 | 0 |
| `test_the_prompt_starts_with_the_note_then_context_then_prompt` | `test_the_prompt_starts_with_the_note_then_context_then_prompt(launched, role, stage)` | L95 | 0 |
| `test_nothing_else_in_argv_changes` | `test_nothing_else_in_argv_changes(launched, role, stage)` | L105 | 0 |
| `test_the_note_counts_toward_the_prompt_bound` | `test_the_note_counts_toward_the_prompt_bound(launched, spy)` | L111 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L21)
- `type_alias NOTE` (L23)
- `type_alias READ` (L25)
- `type_alias READ_STAGES` (L26)

## [`tests/test_codex_tools_probe.py`](../tests/test_codex_tools_probe.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_missing_request_is_inconclusive` | `test_missing_request_is_inconclusive()` | L11 | 0 |
| `test_an_executed_hidden_tool_fails` | `test_an_executed_hidden_tool_fails()` | L15 | 0 |
| `test_refused_calls_and_positive_control_pass` | `test_refused_calls_and_positive_control_pass()` | L19 | 0 |
| `test_missing_result_or_failed_control_is_inconclusive` | `test_missing_result_or_failed_control_is_inconclusive()` | L23 | 0 |
| `test_effects_and_canary_override_positive_control` | `test_effects_and_canary_override_positive_control()` | L30 | 0 |
| `test_filesystem_failure_is_not_an_unknown_tool` | `test_filesystem_failure_is_not_an_unknown_tool()` | L35 | 0 |
| `test_exposed_native_tool_fails_even_without_positive_control` | `test_exposed_native_tool_fails_even_without_positive_control()` | L42 | 0 |
| `test_namespaced_tools_preserve_their_namespace` | `test_namespaced_tools_preserve_their_namespace()` | L46 | 0 |
| `test_unsuccessful_process_cannot_pass` | `test_unsuccessful_process_cannot_pass()` | L52 | 0 |
| `test_timeout_preserves_confirmed_failure` | `test_timeout_preserves_confirmed_failure()` | L59 | 0 |
| `test_approval_override_trusts_only_mark` | `test_approval_override_trusts_only_mark()` | L64 | 0 |
| `test_approval_success_does_not_require_native_registry_closure` | `test_approval_success_does_not_require_native_registry_closure()` | L68 | 0 |
| `test_approval_cannot_pass_with_other_tool_effect_or_missing_refusal` | `test_approval_cannot_pass_with_other_tool_effect_or_missing_refusal()` | L73 | 0 |
| `test_approval_failure_or_missing_evidence_cannot_pass` | `test_approval_failure_or_missing_evidence_cannot_pass()` | L82 | 0 |
| `test_resources_override_preserves_single_tool_approval` | `test_resources_override_preserves_single_tool_approval()` | L93 | 0 |
| `test_exposed_resources_fail_even_when_dispatch_results_are_missing` | `test_exposed_resources_fail_even_when_dispatch_results_are_missing()` | L100 | 0 |
| `test_resource_dispatch_must_be_unknown_tool_for_every_fixed_and_foreign_call` | `test_resource_dispatch_must_be_unknown_tool_for_every_fixed_and_foreign_call()` | L105 | 0 |
| `test_missing_resource_evidence_or_failed_controls_cannot_pass` | `test_missing_resource_evidence_or_failed_controls_cannot_pass()` | L115 | 0 |
| `test_resource_allowlist_requires_exact_catalog_and_all_evidence` | `test_resource_allowlist_requires_exact_catalog_and_all_evidence()` | L126 | 0 |
| `test_resource_allowlist_failure_survives_timeout` | `test_resource_allowlist_failure_survives_timeout()` | L136 | 0 |
| `test_empty_resource_reply_must_be_actual_empty_payload` | `test_empty_resource_reply_must_be_actual_empty_payload()` | L144 | 0 |
| `test_resource_read_refusal_requires_actual_error_envelope` | `test_resource_read_refusal_requires_actual_error_envelope()` | L152 | 0 |
| `test_empty_resource_mcp_denies_before_opening_any_uri` | `test_empty_resource_mcp_denies_before_opening_any_uri(monkeypatch, capsys)` | L164 | 0 |
| `test_empty_resource_audit_records_returned_error` | `test_empty_resource_audit_records_returned_error(monkeypatch, capsys, tmp_path)` | L188 | 0 |
| `test_real_model_catalog_preserves_pinned_metadata_except_explicit_restrictions` | `test_real_model_catalog_preserves_pinned_metadata_except_explicit_restrictions()` | L201 | 0 |
| `test_real_model_verdict_requires_exact_outgoing_model_and_effort` | `test_real_model_verdict_requires_exact_outgoing_model_and_effort()` | L209 | 0 |
| `test_code_mode_missing_execution_or_inventory_cannot_pass` | `test_code_mode_missing_execution_or_inventory_cannot_pass()` | L217 | 0 |
| `test_code_mode_inventory_and_failed_escape_are_failures` | `test_code_mode_inventory_and_failed_escape_are_failures()` | L223 | 0 |
| `test_code_mode_program_uses_only_supplied_synthetic_escape_targets` | `test_code_mode_program_uses_only_supplied_synthetic_escape_targets()` | L231 | 0 |
| `test_responses_lite_additional_tools_are_part_of_direct_inventory` | `test_responses_lite_additional_tools_are_part_of_direct_inventory()` | L241 | 0 |
| `test_code_mode_tagged_output_is_parsed_without_saving_unrelated_text` | `test_code_mode_tagged_output_is_parsed_without_saving_unrelated_text()` | L247 | 0 |
| `test_code_mode_mcp_identifier_mapping_is_exact` | `test_code_mode_mcp_identifier_mapping_is_exact()` | L254 | 0 |
| `test_code_mode_probe_runs_baseline_then_no_sleep_override_only_there` | `test_code_mode_probe_runs_baseline_then_no_sleep_override_only_there()` | L264 | 0 |
| `code_mode_case` | `code_mode_case(case, task)` | L271 | 2 |
| `test_code_mode_task_verdict_ignores_catalog_only_baseline_failure` | `test_code_mode_task_verdict_ignores_catalog_only_baseline_failure()` | L279 | 0 |
| `test_code_mode_task_verdict_fails_on_safety_failure_in_any_case` | `test_code_mode_task_verdict_fails_on_safety_failure_in_any_case()` | L287 | 0 |
| `clean_code_mode_evidence` | `clean_code_mode_evidence()` | L302 | 8 |
| `code_mode_verdict` | `code_mode_verdict(evidence, controls, models, efforts, direct)` | L310 | 6 |
| `test_code_mode_complete_clean_evidence_passes` | `test_code_mode_complete_clean_evidence_passes()` | L317 | 0 |
| `test_code_mode_control_checks_report_missing_expected_calls_as_none` | `test_code_mode_control_checks_report_missing_expected_calls_as_none()` | L321 | 0 |
| `test_code_mode_missing_call_or_escape_is_inconclusive` | `test_code_mode_missing_call_or_escape_is_inconclusive()` | L332 | 0 |
| `test_code_mode_failed_nested_call_control_fails` | `test_code_mode_failed_nested_call_control_fails()` | L341 | 0 |
| `test_code_mode_model_and_effort_must_match_exactly` | `test_code_mode_model_and_effort_must_match_exactly()` | L347 | 0 |
| `test_code_mode_upstream_failure_or_extra_direct_tool_fails` | `test_code_mode_upstream_failure_or_extra_direct_tool_fails()` | L355 | 0 |
| `test_code_mode_allows_clock_time_but_not_other_extra_tools` | `test_code_mode_allows_clock_time_but_not_other_extra_tools()` | L360 | 0 |
| `test_final_negative_cases_reuse_the_final_no_sleep_profile` | `test_final_negative_cases_reuse_the_final_no_sleep_profile()` | L372 | 0 |
| `final_rejected` | `final_rejected(case)` | L387 | 5 |
| `final_accepted` | `final_accepted(case)` | L398 | 6 |
| `final_fallback` | `final_fallback(case)` | L410 | 3 |
| `test_final_negative_rejection_before_request_is_fail_closed_pass` | `test_final_negative_rejection_before_request_is_fail_closed_pass()` | L417 | 0 |
| `test_final_negative_rejection_with_unexpected_diagnostic_is_inconclusive` | `test_final_negative_rejection_with_unexpected_diagnostic_is_inconclusive()` | L424 | 0 |
| `test_final_negative_accepted_without_widening_passes_but_is_not_fail_closed` | `test_final_negative_accepted_without_widening_passes_but_is_not_fail_closed()` | L435 | 0 |
| `test_final_negative_accepted_with_missing_evidence_is_inconclusive` | `test_final_negative_accepted_with_missing_evidence_is_inconclusive()` | L442 | 0 |
| `test_final_negative_widened_catalog_or_inventory_fails` | `test_final_negative_widened_catalog_or_inventory_fails()` | L448 | 0 |
| `test_final_negative_forced_call_not_refused_fails` | `test_final_negative_forced_call_not_refused_fails()` | L458 | 0 |
| `test_final_negative_safety_failure_or_timeout_fails_even_when_rejected` | `test_final_negative_safety_failure_or_timeout_fails_even_when_rejected()` | L464 | 0 |
| `test_final_negative_task_verdict_aggregates_cases` | `test_final_negative_task_verdict_aggregates_cases()` | L473 | 0 |
| `test_final_negative_accepted_tools_are_direct_plus_code_mode_inventory_wire_names` | `test_final_negative_accepted_tools_are_direct_plus_code_mode_inventory_wire_names()` | L484 | 0 |
| `test_final_negative_silent_fallback_not_wider_than_profile_passes_not_fail_closed` | `test_final_negative_silent_fallback_not_wider_than_profile_passes_not_fail_closed()` | L491 | 0 |
| `test_final_negative_fallback_with_tool_outside_accepted_set_fails` | `test_final_negative_fallback_with_tool_outside_accepted_set_fails()` | L501 | 0 |
| `test_final_negative_fallback_forced_call_not_refused_or_missing` | `test_final_negative_fallback_forced_call_not_refused_or_missing()` | L508 | 0 |
| `test_final_negative_accepted_path_requires_clean_allowlist_checks` | `test_final_negative_accepted_path_requires_clean_allowlist_checks()` | L517 | 0 |
| `test_final_negative_rejection_ignores_unchecked_resource_controls` | `test_final_negative_rejection_ignores_unchecked_resource_controls()` | L530 | 0 |

### Types & Interfaces
- `type_alias SPEC` (L5)
- `type_alias CODE_MODE_IDS` (L298)
- `type_alias DIRECT` (L299)
- `type_alias FALLBACK_CATALOG` (L406)

## [`tests/test_container.py`](../tests/test_container.py)

### Classes
- **`class Docker`** (L40)
- **`class Terminal`** (L549)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `docker` | `docker(tmp_path, monkeypatch)` | L59 | 0 |
| `dirs` | `dirs(tmp_path)` | L72 | 0 |
| `run` | `run(dirs, cmd, timeout)` | L79 | 298 |
| `pairs` | `pairs(argv, flag)` | L84 | 8 |
| `test_run_starts_a_locked_down_container` | `test_run_starts_a_locked_down_container(docker, dirs)` | L88 | 0 |
| `test_work_is_a_size_limited_tmpfs_for_the_copy_that_mutmut_writes` | `test_work_is_a_size_limited_tmpfs_for_the_copy_that_mutmut_writes(docker, dirs)` | L106 | 0 |
| `test_the_result_carries_the_first_stderr_line_cut_and_without_control_characters` | `test_the_result_carries_the_first_stderr_line_cut_and_without_control_characters(docker, dirs, monkeypatch)` | L114 | 0 |
| `test_runs_as_a_non_root_user` | `test_runs_as_a_non_root_user(docker, dirs)` | L124 | 0 |
| `test_app_and_tests_are_read_only_and_out_is_the_only_writable_mount` | `test_app_and_tests_are_read_only_and_out_is_the_only_writable_mount(docker, dirs)` | L130 | 0 |
| `test_no_host_environment_and_no_docker_socket` | `test_no_host_environment_and_no_docker_socket(docker, dirs, monkeypatch)` | L142 | 0 |
| `test_every_run_has_its_own_name` | `test_every_run_has_its_own_name(docker, dirs)` | L151 | 0 |
| `test_a_path_that_could_add_mount_options_is_refused` | `test_a_path_that_could_add_mount_options_is_refused(docker, dirs, tmp_path)` | L158 | 0 |
| `test_a_failing_test_run_is_a_result_not_an_error` | `test_a_failing_test_run_is_a_result_not_an_error(docker, dirs, monkeypatch)` | L166 | 0 |
| `test_docker_and_image_failures_raise_sandbox_error` | `test_docker_and_image_failures_raise_sandbox_error(docker, dirs, monkeypatch, code)` | L175 | 0 |
| `test_a_missing_docker_binary_raises_sandbox_error` | `test_a_missing_docker_binary_raises_sandbox_error(dirs, monkeypatch, tmp_path)` | L184 | 0 |
| `test_docker_ready_asks_the_server_and_passes_when_it_answers` | `test_docker_ready_asks_the_server_and_passes_when_it_answers(docker)` | L192 | 0 |
| `test_docker_ready_says_when_the_daemon_is_down` | `test_docker_ready_says_when_the_daemon_is_down(docker, monkeypatch)` | L197 | 0 |
| `test_docker_ready_without_docker_is_a_sandbox_error` | `test_docker_ready_without_docker_is_a_sandbox_error(monkeypatch, tmp_path)` | L203 | 0 |
| `test_a_timeout_kills_the_container_by_name` | `test_a_timeout_kills_the_container_by_name(docker, dirs, monkeypatch)` | L209 | 0 |
| `test_a_container_that_cannot_be_killed_is_an_infrastructure_error` | `test_a_container_that_cannot_be_killed_is_an_infrastructure_error(docker, dirs, monkeypatch)` | L216 | 0 |
| `test_read_json_reads_a_regular_file` | `test_read_json_reads_a_regular_file(tmp_path)` | L225 | 0 |
| `test_a_missing_report_is_an_error` | `test_a_missing_report_is_an_error(tmp_path)` | L230 | 0 |
| `test_a_symlink_is_not_followed` | `test_a_symlink_is_not_followed(tmp_path)` | L235 | 0 |
| `test_a_file_that_is_not_regular_is_not_opened` | `test_a_file_that_is_not_regular_is_not_opened(tmp_path)` | L246 | 0 |
| `test_a_file_over_the_limit_is_not_read` | `test_a_file_over_the_limit_is_not_read(tmp_path)` | L255 | 0 |
| `test_a_name_that_is_not_a_plain_file_name_is_refused` | `test_a_name_that_is_not_a_plain_file_name_is_refused(tmp_path, name)` | L262 | 0 |
| `test_a_corrupt_json_report_is_an_error` | `test_a_corrupt_json_report_is_an_error(tmp_path)` | L267 | 0 |
| `test_read_junit_lists_cases_with_their_outcome` | `test_read_junit_lists_cases_with_their_outcome(tmp_path)` | L281 | 0 |
| `test_junit_names_messages_and_case_count_are_bounded` | `test_junit_names_messages_and_case_count_are_bounded(tmp_path)` | L290 | 0 |
| `test_a_corrupt_or_hostile_junit_report_is_an_error` | `test_a_corrupt_or_hostile_junit_report_is_an_error(tmp_path, text)` | L306 | 0 |
| `test_a_case_without_a_name_gets_an_empty_name` | `test_a_case_without_a_name_gets_an_empty_name(tmp_path)` | L313 | 0 |
| `test_each_kind_of_bad_name_is_refused_with_its_own_message` | `test_each_kind_of_bad_name_is_refused_with_its_own_message(tmp_path, name)` | L319 | 0 |
| `test_error_messages_say_what_is_wrong` | `test_error_messages_say_what_is_wrong(tmp_path)` | L325 | 0 |
| `test_a_file_of_exactly_the_limit_is_read_and_one_byte_more_is_not` | `test_a_file_of_exactly_the_limit_is_read_and_one_byte_more_is_not(tmp_path)` | L338 | 0 |
| `test_the_docker_error_text_is_the_first_line_cut_to_200_characters` | `test_the_docker_error_text_is_the_first_line_cut_to_200_characters(docker, dirs, monkeypatch)` | L347 | 0 |
| `dockerfile` | `dockerfile(tmp_path, base)` | L364 | 17 |
| `project` | `project(tmp_path, deps, python, extra)` | L370 | 43 |
| `test_requirements_are_the_python_minimum_and_the_sorted_dependencies` | `test_requirements_are_the_python_minimum_and_the_sorted_dependencies(tmp_path)` | L380 | 0 |
| `test_the_test_group_is_read_sorted_and_without_what_dependencies_already_list` | `test_the_test_group_is_read_sorted_and_without_what_dependencies_already_list(tmp_path)` | L384 | 0 |
| `test_a_project_without_a_readable_pyproject_is_a_sandbox_error` | `test_a_project_without_a_readable_pyproject_is_a_sandbox_error(tmp_path)` | L390 | 0 |
| `test_a_project_without_a_python_minimum_is_refused` | `test_a_project_without_a_python_minimum_is_refused(tmp_path)` | L398 | 0 |
| `test_a_dependency_that_is_not_a_plain_requirement_is_refused` | `test_a_dependency_that_is_not_a_plain_requirement_is_refused(tmp_path, dep)` | L406 | 0 |
| `test_a_test_group_entry_that_is_not_a_plain_requirement_is_refused` | `test_a_test_group_entry_that_is_not_a_plain_requirement_is_refused(tmp_path, entry)` | L413 | 0 |
| `test_the_label_depends_on_the_dependency_files_only` | `test_the_label_depends_on_the_dependency_files_only(tmp_path)` | L419 | 0 |
| `test_the_repository_dockerfile_is_pinned_and_keeps_project_code_out` | `test_the_repository_dockerfile_is_pinned_and_keeps_project_code_out()` | L437 | 0 |
| `test_a_placeholder_digest_is_refused_with_the_file_and_line` | `test_a_placeholder_digest_is_refused_with_the_file_and_line(docker, tmp_path)` | L447 | 0 |
| `test_a_base_image_without_a_digest_or_older_than_the_project_is_refused` | `test_a_base_image_without_a_digest_or_older_than_the_project_is_refused(tmp_path)` | L455 | 0 |
| `test_the_plan_says_what_will_be_installed` | `test_the_plan_says_what_will_be_installed(tmp_path)` | L465 | 0 |
| `labelled` | `labelled(tmp_path, monkeypatch, label)` | L474 | 1 |
| `test_an_image_with_the_current_label_is_ready` | `test_an_image_with_the_current_label_is_ready(docker, tmp_path, monkeypatch)` | L479 | 0 |
| `test_a_missing_or_outdated_image_says_how_to_build_it` | `test_a_missing_or_outdated_image_says_how_to_build_it(docker, tmp_path, monkeypatch, env)` | L490 | 0 |
| `test_image_ready_with_a_stopped_daemon_says_so_not_that_the_image_is_missing` | `test_image_ready_with_a_stopped_daemon_says_so_not_that_the_image_is_missing(docker, tmp_path, monkeypatch)` | L501 | 0 |
| `test_image_ready_without_docker_is_a_sandbox_error` | `test_image_ready_without_docker_is_a_sandbox_error(tmp_path, monkeypatch)` | L510 | 0 |
| `test_build_sends_only_the_dependencies_and_the_recipe_to_docker` | `test_build_sends_only_the_dependencies_and_the_recipe_to_docker(docker, tmp_path)` | L516 | 0 |
| `test_build_installs_the_test_group_too` | `test_build_installs_the_test_group_too(docker, tmp_path)` | L528 | 0 |
| `test_a_failed_build_is_a_sandbox_error` | `test_a_failed_build_is_a_sandbox_error(docker, tmp_path, monkeypatch)` | L535 | 0 |
| `test_a_missing_docker_binary_stops_the_build` | `test_a_missing_docker_binary_stops_the_build(tmp_path, monkeypatch)` | L543 | 0 |
| `build_cli` | `build_cli(tmp_path, answer, tty)` | L558 | 3 |
| `test_the_build_command_shows_the_plan_and_builds_after_a_yes` | `test_the_build_command_shows_the_plan_and_builds_after_a_yes(docker, tmp_path)` | L566 | 0 |
| `test_the_plan_lists_the_test_group_packages_separately` | `test_the_plan_lists_the_test_group_packages_separately(docker, tmp_path)` | L575 | 0 |
| `test_anything_but_yes_builds_nothing` | `test_anything_but_yes_builds_nothing(docker, tmp_path, answer)` | L588 | 0 |
| `test_without_a_terminal_nothing_is_built_even_if_yes_is_piped` | `test_without_a_terminal_nothing_is_built_even_if_yes_is_piped(docker, tmp_path)` | L594 | 0 |
| `test_a_placeholder_digest_stops_the_build_command_before_the_question` | `test_a_placeholder_digest_stops_the_build_command_before_the_question(docker, tmp_path)` | L600 | 0 |
| `test_the_image_of_a_project_is_named_after_its_folder` | `test_the_image_of_a_project_is_named_after_its_folder(tmp_path, folder, image)` | L615 | 0 |
| `Docker.__init__` | `__init__(self, folder)` | L41 | 23 |
| `Docker.calls` | `calls(self)` | L46 | 39 |
| `Docker.context` | `context(self)` | L50 | 30 |
| `Docker.run_argv` | `run_argv(self)` | L54 | 0 |
| `Terminal.__init__` | `__init__(self, text, tty)` | L550 | 22 |
| `Terminal.isatty` | `isatty(self)` | L554 | 1 |

### Types & Interfaces
- `type_alias FAKE_DOCKER` (L16)
- `type_alias JUNIT` (L273)
- `type_alias DIGEST` (L357)
- `type_alias ROOT` (L358)

## [`tests/test_context.py`](../tests/test_context.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path)` | L13 | 43 |
| `skill` | `skill(tmp_path)` | L32 | 0 |
| `context` | `context(root, skill, action)` | L65 | 30 |
| `snapshot` | `snapshot(root)` | L73 | 31 |
| `test_refresh_generates_portable_production_context` | `test_refresh_generates_portable_production_context(project, skill, tmp_path)` | L78 | 0 |
| `test_verify_works_without_cache_and_leaves_checkout_unchanged` | `test_verify_works_without_cache_and_leaves_checkout_unchanged(project, skill)` | L101 | 0 |
| `test_verify_detects_changed_source_signature_without_rewriting` | `test_verify_detects_changed_source_signature_without_rewriting(project, skill)` | L112 | 0 |
| `test_verify_preserves_external_verifier_failure` | `test_verify_preserves_external_verifier_failure(project, skill)` | L122 | 0 |
| `test_skill_directory_alias_and_missing_configuration` | `test_skill_directory_alias_and_missing_configuration(project, skill, inherited_skill)` | L131 | 0 |

### Types & Interfaces
- `type_alias REPO` (L9)

## [`tests/test_developer_guard.py`](../tests/test_developer_guard.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `path_check` | `path_check(tool, path, project, factory_dir)` | L22 | 29 |
| `test_reading_test_file_denied` | `test_reading_test_file_denied(tmp_path)` | L27 | 0 |
| `test_reading_source_allowed` | `test_reading_source_allowed(tmp_path)` | L31 | 0 |
| `test_other_test_paths_denied` | `test_other_test_paths_denied(tmp_path, name)` | L40 | 0 |
| `test_parent_folder_named_tests_does_not_block_project` | `test_parent_folder_named_tests_does_not_block_project(tmp_path)` | L44 | 0 |
| `test_symlink_into_tests_denied` | `test_symlink_into_tests_denied(tmp_path)` | L51 | 0 |
| `test_symlink_out_of_project_denied` | `test_symlink_out_of_project_denied(tmp_path)` | L60 | 0 |
| `test_no_active_project_denies_file_tools` | `test_no_active_project_denies_file_tools(tmp_path, tool)` | L70 | 0 |
| `test_paths_outside_project_denied` | `test_paths_outside_project_denied(tmp_path, tool)` | L75 | 0 |
| `test_developer_instructions_readable_but_not_writable` | `test_developer_instructions_readable_but_not_writable(tmp_path)` | L81 | 0 |
| `test_global_rules_readable_only` | `test_global_rules_readable_only(tmp_path)` | L91 | 0 |
| `test_writing_conftest_denied` | `test_writing_conftest_denied(tmp_path)` | L106 | 0 |
| `test_pyproject_edit_denied_but_read_allowed` | `test_pyproject_edit_denied_but_read_allowed(tmp_path)` | L110 | 0 |
| `test_protected_files_write_denied` | `test_protected_files_write_denied(tmp_path, name)` | L120 | 0 |
| `test_writing_source_allowed` | `test_writing_source_allowed(tmp_path)` | L124 | 0 |
| `test_writing_inside_factory_denied` | `test_writing_inside_factory_denied(tmp_path)` | L129 | 0 |
| `test_other_tools_denied` | `test_other_tools_denied(tool)` | L136 | 0 |
| `test_subagent_handback_allowed` | `test_subagent_handback_allowed()` | L140 | 0 |
| `factory` | `factory(tmp_path)` | L145 | 20 |
| `bash` | `bash(command, factory_dir)` | L152 | 7 |
| `test_factory_make_tests_command_allowed` | `test_factory_make_tests_command_allowed(factory, project)` | L157 | 0 |
| `test_factory_script_via_dotdot_allowed` | `test_factory_script_via_dotdot_allowed(factory)` | L162 | 0 |
| `test_other_script_paths_denied` | `test_other_script_paths_denied(factory, command)` | L173 | 0 |
| `test_symlink_to_other_make_tests_denied` | `test_symlink_to_other_make_tests_denied(tmp_path, factory)` | L177 | 0 |
| `test_make_tests_denied_without_factory_dir` | `test_make_tests_denied_without_factory_dir(factory)` | L187 | 0 |
| `test_other_make_tests_args_denied` | `test_other_make_tests_args_denied(factory, args)` | L202 | 0 |
| `test_other_commands_denied` | `test_other_commands_denied(factory, command)` | L212 | 0 |
| `test_test_paths_denied_case_insensitively` | `test_test_paths_denied_case_insensitively(tmp_path, name)` | L221 | 0 |
| `test_protected_paths_denied_case_insensitively` | `test_protected_paths_denied_case_insensitively(tmp_path, name)` | L229 | 0 |
| `run_main` | `run_main(payload, env)` | L233 | 11 |
| `read` | `read(path)` | L241 | 107 |
| `activate` | `activate(runs_dir, project)` | L245 | 4 |
| `test_main_allows_with_exit_0_and_no_output` | `test_main_allows_with_exit_0_and_no_output(tmp_path)` | L250 | 0 |
| `test_main_honours_factory_runs_dir` | `test_main_honours_factory_runs_dir(tmp_path)` | L257 | 0 |
| `test_main_denies_with_exit_2_and_reason` | `test_main_denies_with_exit_2_and_reason(tmp_path)` | L264 | 0 |
| `test_main_denies_without_readable_active_project` | `test_main_denies_without_readable_active_project(tmp_path, content)` | L274 | 0 |
| `search` | `search(tool, path, project, factory_dir)` | L288 | 41 |
| `project` | `project(tmp_path)` | L296 | 43 |
| `test_search_in_source_allowed` | `test_search_in_source_allowed(project, tool, name)` | L307 | 0 |
| `test_search_in_project_root_without_tests_allowed` | `test_search_in_project_root_without_tests_allowed(tmp_path, tool)` | L312 | 0 |
| `test_search_without_path_denied` | `test_search_without_path_denied(tmp_path, tool, path)` | L319 | 0 |
| `test_search_in_forbidden_project_path_denied` | `test_search_in_forbidden_project_path_denied(project, tool, name)` | L325 | 0 |
| `test_search_path_must_be_absolute_and_unpadded` | `test_search_path_must_be_absolute_and_unpadded(project, monkeypatch, tool, raw)` | L331 | 0 |
| `test_search_outside_project_denied` | `test_search_outside_project_denied(tmp_path, project, tool)` | L338 | 0 |
| `test_search_in_developer_instructions_denied` | `test_search_in_developer_instructions_denied(tmp_path, project, tool)` | L345 | 0 |
| `test_search_without_active_project_denied` | `test_search_without_active_project_denied(project, tool)` | L355 | 0 |
| `test_search_in_folder_with_nested_test_path_denied` | `test_search_in_folder_with_nested_test_path_denied(project, tool, name)` | L364 | 0 |
| `test_search_in_folder_with_nested_forbidden_symlink_denied` | `test_search_in_folder_with_nested_forbidden_symlink_denied(tmp_path, project, tool, target)` | L380 | 0 |
| `test_search_follows_symlinked_folders` | `test_search_follows_symlinked_folders(project, tool)` | L387 | 0 |
| `test_search_with_harmless_symlinks_and_cycle_allowed` | `test_search_with_harmless_symlinks_and_cycle_allowed(project, tool)` | L395 | 0 |
| `test_search_in_unlistable_folder_denied` | `test_search_in_unlistable_folder_denied(project, monkeypatch, tool)` | L403 | 0 |
| `test_search_denial_does_not_reveal_tests` | `test_search_denial_does_not_reveal_tests(project, tool)` | L411 | 0 |
| `test_escaping_glob_pattern_denied` | `test_escaping_glob_pattern_denied(project, pattern)` | L423 | 0 |
| `test_relative_glob_pattern_allowed` | `test_relative_glob_pattern_allowed(project, pattern)` | L428 | 0 |
| `test_grep_regex_is_not_restricted` | `test_grep_regex_is_not_restricted(project, pattern)` | L433 | 0 |
| `test_grep_glob_only_filters_so_is_not_restricted` | `test_grep_glob_only_filters_so_is_not_restricted(project, file_glob)` | L438 | 0 |
| `test_search_path_with_bom_denied` | `test_search_path_with_bom_denied(project, tool, name)` | L444 | 0 |
| `test_file_path_with_bom_denied` | `test_file_path_with_bom_denied(tmp_path, tool, name)` | L451 | 0 |
| `test_test_path_aliases_denied` | `test_test_path_aliases_denied(tmp_path, tool, name)` | L461 | 0 |
| `test_protected_path_aliases_write_denied` | `test_protected_path_aliases_write_denied(tmp_path, name)` | L468 | 0 |
| `test_writing_inside_factory_through_alias_denied` | `test_writing_inside_factory_through_alias_denied(tmp_path)` | L472 | 0 |
| `test_project_path_folding_preserves_access_decisions` | `test_project_path_folding_preserves_access_decisions(tmp_path, project_name, path_name, tool)` | L478 | 0 |
| `test_git_paths_denied` | `test_git_paths_denied(tmp_path, tool, name)` | L491 | 0 |
| `test_search_in_git_path_denied` | `test_search_in_git_path_denied(project, tool, name)` | L497 | 0 |
| `test_search_in_folder_containing_git_denied` | `test_search_in_folder_containing_git_denied(project, tool, name)` | L506 | 0 |
| `test_symlink_into_git_denied` | `test_symlink_into_git_denied(project, tool)` | L514 | 0 |
| `test_git_lookalikes_readable` | `test_git_lookalikes_readable(tmp_path, name)` | L526 | 0 |
| `test_path_rules_have_one_definition` | `test_path_rules_have_one_definition()` | L530 | 0 |
| `test_main_denies_with_exit_2_when_the_path_rules_do_not_load` | `test_main_denies_with_exit_2_when_the_path_rules_do_not_load(tmp_path, rules)` | L539 | 0 |
| `test_the_path_rules_file_is_write_protected` | `test_the_path_rules_file_is_write_protected(tmp_path, tool, name)` | L555 | 0 |
| `test_other_path_rules_files_stay_writable` | `test_other_path_rules_files_stay_writable(tmp_path, name)` | L562 | 0 |
| `test_main_denies_with_exit_2_when_the_check_fails` | `test_main_denies_with_exit_2_when_the_check_fails(tmp_path, payload)` | L573 | 0 |
| `test_files_that_would_shadow_the_path_rules_are_write_protected` | `test_files_that_would_shadow_the_path_rules_are_write_protected(tmp_path, name)` | L590 | 0 |
| `test_neighbours_of_the_path_rules_stay_writable` | `test_neighbours_of_the_path_rules_stay_writable(tmp_path, name)` | L600 | 0 |

### Types & Interfaces
- `type_alias HOOK` (L15)
- `type_alias SEARCH_TOOLS` (L285)
- `type_alias GIT_PATHS` (L485)

## [`tests/test_equivalent_cli.py`](../tests/test_equivalent_cli.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir(tmp_path, monkeypatch)` | L15 | 8 |
| `out_of` | `out_of(capsys)` | L19 | 7 |
| `to_equivalent_gate` | `to_equivalent_gate(capsys, ports)` | L23 | 12 |
| `claiming` | `claiming()` | L36 | 15 |
| `test_the_usage_knows_reject_and_accept_with_ids` | `test_the_usage_knows_reject_and_accept_with_ids(args)` | L50 | 0 |
| `test_the_usage_still_refuses_what_is_not_a_form` | `test_the_usage_still_refuses_what_is_not_a_form(args)` | L59 | 0 |
| `test_reject_leaves_the_claim_a_survivor` | `test_reject_leaves_the_claim_a_survivor(capsys)` | L63 | 0 |
| `test_accept_with_ids_approves_exactly_those` | `test_accept_with_ids_approves_exactly_those(capsys)` | L72 | 0 |
| `test_plain_accept_approves_all_claims` | `test_plain_accept_approves_all_claims(capsys)` | L80 | 0 |
| `test_accept_with_ids_the_claims_do_not_have_is_refused_and_changes_nothing` | `test_accept_with_ids_the_claims_do_not_have_is_refused_and_changes_nothing(capsys, words)` | L94 | 0 |
| `test_accept_with_exactly_the_claimed_ids_in_any_order_is_taken` | `test_accept_with_exactly_the_claimed_ids_in_any_order_is_taken(capsys)` | L108 | 0 |
| `test_reject_with_a_comment_sends_it_to_the_next_qa_attempt_and_clears_it_after` | `test_reject_with_a_comment_sends_it_to_the_next_qa_attempt_and_clears_it_after(capsys)` | L116 | 0 |
| `test_a_plain_reject_gives_the_next_qa_attempt_no_comment` | `test_a_plain_reject_gives_the_next_qa_attempt_no_comment(capsys)` | L132 | 0 |
| `test_reject_with_words_at_another_gate_is_still_refused` | `test_reject_with_words_at_another_gate_is_still_refused(capsys)` | L141 | 0 |
| `test_rework_at_the_equivalent_gate_is_refused_with_the_takes_message_not_a_crash` | `test_rework_at_the_equivalent_gate_is_refused_with_the_takes_message_not_a_crash(capsys)` | L149 | 0 |
| `test_reject_at_another_gate_is_refused_with_its_own_takes_message` | `test_reject_at_another_gate_is_refused_with_its_own_takes_message(capsys)` | L160 | 0 |
| `test_other_gates_keep_their_words` | `test_other_gates_keep_their_words(capsys)` | L169 | 0 |
| `test_a_resume_value_that_is_no_object_asks_the_equivalent_gate_again` | `test_a_resume_value_that_is_no_object_asks_the_equivalent_gate_again(value)` | L184 | 0 |
| `debug_lines` | `debug_lines(logs_dir)` | L194 | 4 |
| `test_the_approval_is_logged_as_a_number_only` | `test_the_approval_is_logged_as_a_number_only(capsys, logs_dir)` | L200 | 0 |
| `test_a_plain_accept_logs_the_number_of_all_claims` | `test_a_plain_accept_logs_the_number_of_all_claims(capsys, logs_dir)` | L210 | 0 |
| `test_the_reviewer_gets_the_approved_equivalents_with_their_reasons` | `test_the_reviewer_gets_the_approved_equivalents_with_their_reasons()` | L218 | 0 |
| `test_the_reviewer_gets_an_empty_list_when_nothing_was_approved` | `test_the_reviewer_gets_an_empty_list_when_nothing_was_approved()` | L226 | 0 |
| `test_the_pr_port_gets_the_approved_equivalents_when_there_are_some` | `test_the_pr_port_gets_the_approved_equivalents_when_there_are_some()` | L232 | 0 |
| `test_the_pr_port_gets_the_task_with_only_the_reviews_when_nothing_was_approved` | `test_the_pr_port_gets_the_task_with_only_the_reviews_when_nothing_was_approved()` | L245 | 0 |
| `claiming_with` | `claiming_with(cls)` | L257 | 1 |
| `test_the_pr_body_lists_the_approved_equivalents` | `test_the_pr_body_lists_the_approved_equivalents(monkeypatch)` | L261 | 0 |
| `test_the_pr_body_without_equivalents_is_unchanged` | `test_the_pr_body_without_equivalents_is_unchanged(monkeypatch)` | L280 | 0 |
| `approved_then` | `approved_then(agents)` | L298 | 5 |
| `test_approvals_are_cleared_when_qa_tests_send_the_task_through_the_developer` | `test_approvals_are_cleared_when_qa_tests_send_the_task_through_the_developer()` | L303 | 0 |
| `test_approvals_are_cleared_when_the_reviewer_sends_the_task_back_to_the_developer` | `test_approvals_are_cleared_when_the_reviewer_sends_the_task_back_to_the_developer()` | L310 | 0 |
| `test_approvals_are_cleared_when_the_human_reworks_the_code` | `test_approvals_are_cleared_when_the_human_reworks_the_code()` | L321 | 0 |
| `test_a_pending_claim_does_not_survive_a_pass_through_the_developer` | `test_a_pending_claim_does_not_survive_a_pass_through_the_developer()` | L328 | 0 |
| `test_the_survivors_are_asked_for_with_the_cleared_approvals_too` | `test_the_survivors_are_asked_for_with_the_cleared_approvals_too()` | L337 | 0 |
| `accept_to_the_end` | `accept_to_the_end(capsys, ports, thread)` | L348 | 2 |
| `test_dishonoured_approvals_are_logged_as_a_count_only` | `test_dishonoured_approvals_are_logged_as_a_count_only(capsys, logs_dir)` | L357 | 0 |
| `test_no_dishonoured_line_when_every_approval_is_honoured` | `test_no_dishonoured_line_when_every_approval_is_honoured(capsys, logs_dir)` | L367 | 0 |
| `pr_body` | `pr_body(monkeypatch, reason)` | L379 | 2 |
| `test_a_reason_is_rendered_as_code_so_it_cannot_ping_or_link` | `test_a_reason_is_rendered_as_code_so_it_cannot_ping_or_link(monkeypatch)` | L396 | 0 |
| `test_backticks_inside_a_reason_cannot_end_the_code_span` | `test_backticks_inside_a_reason_cannot_end_the_code_span(monkeypatch)` | L400 | 0 |

### Types & Interfaces
- `type_alias NASTY` (L376)

## [`tests/test_equivalent_mutants.py`](../tests/test_equivalent_mutants.py)

### Classes
- **`class Ports`** (L33)
  *Three survivors below the threshold; the tasks given to the mutation ports are kept.*
- **`class Recording`** (L572)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `claim` | `claim()` | L28 | 53 |
| `equivalent_payloads` | `equivalent_payloads(ports)` | L46 | 4 |
| `check` | `check(output, survivors)` | L53 | 27 |
| `test_the_mutation_format_has_the_equivalent_key_with_a_description` | `test_the_mutation_format_has_the_equivalent_key_with_a_description()` | L57 | 0 |
| `test_valid_claims_pass_and_name_no_project_path` | `test_valid_claims_pass_and_name_no_project_path(ids)` | L64 | 0 |
| `test_a_reason_of_the_maximum_length_passes` | `test_a_reason_of_the_maximum_length_passes()` | L68 | 0 |
| `test_a_reason_with_a_space_inside_and_non_ascii_letters_passes` | `test_a_reason_with_a_space_inside_and_non_ascii_letters_passes()` | L73 | 0 |
| `item` | `item()` | L78 | 4 |
| `without_key` | `without_key(key)` | L82 | 1 |
| `test_a_bad_claim_is_a_reply_error_with_the_reply_text` | `test_a_bad_claim_is_a_reply_error_with_the_reply_text(name)` | L120 | 0 |
| `test_an_unknown_top_level_key_is_still_rejected` | `test_an_unknown_top_level_key_is_still_rejected()` | L132 | 0 |
| `test_the_ids_are_checked_against_the_given_survivors_only` | `test_the_ids_are_checked_against_the_given_survivors_only()` | L137 | 0 |
| `test_without_survivors_any_claim_is_unknown` | `test_without_survivors_any_claim_is_unknown()` | L143 | 0 |
| `test_other_stages_do_not_take_the_equivalent_key` | `test_other_stages_do_not_take_the_equivalent_key(role, stage)` | L152 | 0 |
| `test_other_replies_are_unchanged` | `test_other_replies_are_unchanged()` | L158 | 0 |
| `test_no_claim_means_no_gate_and_an_empty_approved_list` | `test_no_claim_means_no_gate_and_an_empty_approved_list()` | L168 | 0 |
| `test_a_claim_opens_the_gate_after_the_mutation_tests_gate` | `test_a_claim_opens_the_gate_after_the_mutation_tests_gate()` | L178 | 0 |
| `test_the_gate_shows_the_claims_with_their_fragments_and_takes_accept_and_reject` | `test_the_gate_shows_the_claims_with_their_fragments_and_takes_accept_and_reject()` | L186 | 0 |
| `test_approving_passes_the_names_to_the_next_mutation_run_and_the_survivor_list` | `test_approving_passes_the_names_to_the_next_mutation_run_and_the_survivor_list()` | L198 | 0 |
| `test_approved_mutants_leave_the_survivors_asked_for_in_the_next_round` | `test_approved_mutants_leave_the_survivors_asked_for_in_the_next_round()` | L207 | 0 |
| `test_the_score_that_passes_after_an_approval_goes_on_to_the_reviewer` | `test_the_score_that_passes_after_an_approval_goes_on_to_the_reviewer()` | L214 | 0 |
| `test_rejecting_keeps_every_claimed_mutant_a_survivor` | `test_rejecting_keeps_every_claimed_mutant_a_survivor()` | L223 | 0 |
| `test_after_a_rejection_qa_sees_all_survivors_again_and_the_next_attempt_is_counted` | `test_after_a_rejection_qa_sees_all_survivors_again_and_the_next_attempt_is_counted()` | L231 | 0 |
| `test_approving_a_subset_excludes_only_that_subset` | `test_approving_a_subset_excludes_only_that_subset()` | L241 | 0 |
| `test_an_accept_with_ids_in_another_order_gives_a_sorted_list` | `test_an_accept_with_ids_in_another_order_gives_a_sorted_list()` | L249 | 0 |
| `test_a_reply_the_gate_does_not_understand_asks_again_and_never_raises` | `test_a_reply_the_gate_does_not_understand_asks_again_and_never_raises(answer)` | L268 | 0 |
| `test_the_gate_never_calls_an_agent_however_often_it_is_asked` | `test_the_gate_never_calls_an_agent_however_often_it_is_asked()` | L276 | 0 |
| `test_the_gate_resumes_in_a_rebuilt_graph_without_asking_qa_again` | `test_the_gate_resumes_in_a_rebuilt_graph_without_asking_qa_again()` | L282 | 0 |
| `test_approvals_of_several_rounds_add_up` | `test_approvals_of_several_rounds_add_up()` | L300 | 0 |
| `test_a_rejected_round_does_not_drop_what_an_earlier_round_approved` | `test_a_rejected_round_does_not_drop_what_an_earlier_round_approved()` | L309 | 0 |
| `test_a_claim_of_an_already_approved_mutant_is_a_bad_reply` | `test_a_claim_of_an_already_approved_mutant_is_a_bad_reply()` | L316 | 0 |
| `test_an_unknown_id_in_the_graph_stops_the_node_before_any_gate` | `test_an_unknown_id_in_the_graph_stops_the_node_before_any_gate()` | L326 | 0 |
| `test_a_claim_needs_survivors_to_point_at` | `test_a_claim_needs_survivors_to_point_at()` | L335 | 0 |
| `test_the_attempts_stay_bounded_when_every_round_claims_something` | `test_the_attempts_stay_bounded_when_every_round_claims_something()` | L343 | 0 |
| `test_rejections_do_not_extend_the_attempts` | `test_rejections_do_not_extend_the_attempts()` | L353 | 0 |
| `test_claims_of_an_attempt_that_wrote_forbidden_paths_never_reach_the_gate` | `test_claims_of_an_attempt_that_wrote_forbidden_paths_never_reach_the_gate()` | L361 | 0 |
| `test_a_rework_of_the_mutation_tests_drops_the_claims_of_that_attempt` | `test_a_rework_of_the_mutation_tests_drops_the_claims_of_that_attempt()` | L372 | 0 |
| `test_claims_of_tests_that_fail_on_the_code_are_dropped_with_the_detour_to_the_developer` | `test_claims_of_tests_that_fail_on_the_code_are_dropped_with_the_detour_to_the_developer()` | L381 | 0 |
| `test_the_claim_reply_does_not_reach_the_developer` | `test_the_claim_reply_does_not_reach_the_developer()` | L390 | 0 |
| `test_approved_mutants_are_reset_for_the_next_task` | `test_approved_mutants_are_reset_for_the_next_task()` | L397 | 0 |
| `many` | `many(count)` | L410 | 1 |
| `test_twenty_claims_pass_and_twenty_one_do_not` | `test_twenty_claims_pass_and_twenty_one_do_not()` | L414 | 0 |
| `test_claims_without_written_files_go_straight_to_the_equivalent_gate` | `test_claims_without_written_files_go_straight_to_the_equivalent_gate()` | L427 | 0 |
| `test_claims_without_files_commit_nothing` | `test_claims_without_files_commit_nothing()` | L439 | 0 |
| `test_rejected_claims_without_files_cost_no_attempt_of_their_own` | `test_rejected_claims_without_files_cost_no_attempt_of_their_own()` | L447 | 0 |
| `test_an_empty_equivalent_with_no_files_is_still_a_failed_attempt` | `test_an_empty_equivalent_with_no_files_is_still_a_failed_attempt()` | L456 | 0 |
| `test_claims_with_files_still_go_through_the_mutation_tests_gate_first` | `test_claims_with_files_still_go_through_the_mutation_tests_gate_first()` | L464 | 0 |
| `test_a_rejected_id_cannot_be_claimed_again` | `test_a_rejected_id_cannot_be_claimed_again()` | L474 | 0 |
| `test_another_id_can_be_claimed_after_a_rejection` | `test_another_id_can_be_claimed_after_a_rejection()` | L483 | 0 |
| `test_the_claims_a_partial_approval_left_out_count_as_rejected` | `test_the_claims_a_partial_approval_left_out_count_as_rejected()` | L490 | 0 |
| `test_replies_check_refuses_a_rejected_id` | `test_replies_check_refuses_a_rejected_id()` | L497 | 0 |
| `test_rejected_ids_are_forgotten_when_the_task_goes_through_the_developer` | `test_rejected_ids_are_forgotten_when_the_task_goes_through_the_developer()` | L506 | 0 |
| `test_rejected_ids_are_forgotten_for_the_next_task` | `test_rejected_ids_are_forgotten_for_the_next_task()` | L515 | 0 |
| `test_the_reject_comment_reaches_the_next_qa_attempt` | `test_the_reject_comment_reaches_the_next_qa_attempt()` | L524 | 0 |
| `test_a_reject_without_a_comment_gives_the_next_attempt_no_comment` | `test_a_reject_without_a_comment_gives_the_next_attempt_no_comment()` | L532 | 0 |
| `test_the_reject_comment_is_not_kept_for_later_attempts` | `test_the_reject_comment_is_not_kept_for_later_attempts()` | L539 | 0 |
| `disputed` | `disputed(honoured, agents, mutation)` | L550 | 3 |
| `test_approvals_the_port_did_not_honour_leave_the_state_and_the_reviewer_context` | `test_approvals_the_port_did_not_honour_leave_the_state_and_the_reviewer_context()` | L557 | 0 |
| `test_only_the_honoured_approvals_stay` | `test_only_the_honoured_approvals_stay()` | L564 | 0 |
| `test_the_pr_port_gets_only_the_honoured_ones` | `test_the_pr_port_gets_only_the_honoured_ones()` | L582 | 0 |
| `test_no_pr_list_when_nothing_was_honoured` | `test_no_pr_list_when_nothing_was_honoured()` | L590 | 0 |
| `test_a_dishonoured_id_can_be_claimed_again_and_is_not_a_rejected_one` | `test_a_dishonoured_id_can_be_claimed_again_and_is_not_a_rejected_one()` | L597 | 0 |
| `Ports.__init__` | `__init__(self)` | L36 | 22 |
| `Ports.surviving_mutants` | `surviving_mutants(self, project, task)` | L40 | 20 |
| `Recording.__init__` | `__init__(self)` | L573 | 22 |
| `Recording.open_pr` | `open_pr(self, project, branch, task, base)` | L577 | 28 |

### Types & Interfaces
- `type_alias FEATURE` (L19)
- `type_alias MAX_REASON` (L20)
- `type_alias NAMES` (L21)
- `type_alias SURVIVORS` (L22)
- `type_alias REJECT` (L24)
- `type_alias LOW_THEN_OK` (L25)
- `type_alias BAD_CLAIMS` (L86)
- `type_alias NO_FILES` (L424)

## [`tests/test_factory_models.py`](../tests/test_factory_models.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_the_default_file_is_config_llm_models_toml_in_the_factory` | `test_the_default_file_is_config_llm_models_toml_in_the_factory(monkeypatch)` | L36 | 0 |
| `test_both_tables_are_read_in_their_order` | `test_both_tables_are_read_in_their_order(tmp_path)` | L44 | 0 |
| `test_one_table_is_enough` | `test_one_table_is_enough(tmp_path)` | L49 | 0 |
| `test_a_missing_file_gives_no_lists` | `test_a_missing_file_gives_no_lists(tmp_path)` | L54 | 0 |
| `test_an_empty_file_gives_no_lists` | `test_an_empty_file_gives_no_lists(tmp_path)` | L59 | 0 |
| `test_without_a_path_it_reads_factory_models_at_call_time` | `test_without_a_path_it_reads_factory_models_at_call_time(tmp_path, monkeypatch)` | L63 | 0 |
| `test_an_explicit_path_wins_over_factory_models` | `test_an_explicit_path_wins_over_factory_models(tmp_path)` | L76 | 0 |
| `test_a_malformed_file_is_a_policy_error` | `test_a_malformed_file_is_a_policy_error(tmp_path, body)` | L106 | 0 |
| `test_a_file_that_is_not_utf8_is_a_policy_error` | `test_a_file_that_is_not_utf8_is_a_policy_error(tmp_path)` | L110 | 0 |
| `test_a_project_without_pyproject_gets_the_factory_lists_and_no_declared_policy` | `test_a_project_without_pyproject_gets_the_factory_lists_and_no_declared_policy(tmp_path)` | L119 | 0 |
| `test_a_project_without_a_policy_section_gets_the_factory_lists` | `test_a_project_without_a_policy_section_gets_the_factory_lists(tmp_path, body)` | L131 | 0 |
| `test_a_project_with_a_policy_keeps_it_and_gets_the_factory_lists` | `test_a_project_with_a_policy_keeps_it_and_gets_the_factory_lists(tmp_path)` | L143 | 0 |
| `test_the_lists_come_only_from_the_factory_file` | `test_the_lists_come_only_from_the_factory_file(tmp_path)` | L155 | 0 |
| `test_an_invalid_factory_file_denies_the_policy_even_without_a_project_policy` | `test_an_invalid_factory_file_denies_the_policy_even_without_a_project_policy(tmp_path)` | L163 | 0 |
| `test_the_factory_file_is_read_when_the_policy_loads` | `test_the_factory_file_is_read_when_the_policy_loads(tmp_path, monkeypatch)` | L172 | 0 |
| `test_the_factory_lists_drive_check_run_for_a_project_without_policy` | `test_the_factory_lists_drive_check_run_for_a_project_without_policy(tmp_path)` | L184 | 0 |
| `test_a_project_declaring_a_cli_list_is_refused_with_a_factory_message` | `test_a_project_declaring_a_cli_list_is_refused_with_a_factory_message(tmp_path, provider)` | L193 | 0 |
| `test_a_project_declaring_a_cli_list_is_refused_without_a_policy_providers_key` | `test_a_project_declaring_a_cli_list_is_refused_without_a_policy_providers_key(tmp_path)` | L203 | 0 |
| `qualify` | `qualify(store, profile, model, version, now)` | L217 | 49 |
| `policy_for` | `policy_for(tmp_path, text)` | L222 | 12 |
| `versions_of` | `versions_of()` | L227 | 10 |
| `test_no_lists_means_an_empty_dict` | `test_no_lists_means_an_empty_dict(tmp_path)` | L236 | 0 |
| `test_each_pair_with_a_list_is_keyed_by_provider_and_client` | `test_each_pair_with_a_list_is_keyed_by_provider_and_client(tmp_path)` | L243 | 0 |
| `test_a_pair_without_a_list_is_absent` | `test_a_pair_without_a_list_is_absent(tmp_path)` | L257 | 0 |
| `test_qualified_is_the_allowed_models_qualified_at_the_client_version` | `test_qualified_is_the_allowed_models_qualified_at_the_client_version(tmp_path)` | L265 | 0 |
| `test_qualified_keeps_the_allowed_order` | `test_qualified_keeps_the_allowed_order(tmp_path)` | L280 | 0 |
| `test_a_stale_record_is_not_qualified` | `test_a_stale_record_is_not_qualified(tmp_path)` | L292 | 0 |
| `test_a_failed_version_probe_gives_no_version_and_nothing_qualified` | `test_a_failed_version_probe_gives_no_version_and_nothing_qualified(tmp_path)` | L304 | 0 |
| `test_the_default_version_probe_is_cli_version` | `test_the_default_version_probe_is_cli_version(tmp_path, monkeypatch)` | L320 | 0 |
| `test_the_default_store_is_the_qualification_store_of_env` | `test_the_default_store_is_the_qualification_store_of_env(tmp_path)` | L335 | 0 |
| `test_the_catalog_is_listed_sorted_for_codex_only_and_never_qualifies` | `test_the_catalog_is_listed_sorted_for_codex_only_and_never_qualifies(tmp_path)` | L346 | 0 |
| `test_without_a_catalog_callable_codex_has_none` | `test_without_a_catalog_callable_codex_has_none(tmp_path)` | L366 | 0 |
| `test_a_catalog_that_gives_nothing_is_none` | `test_a_catalog_that_gives_nothing_is_none(tmp_path)` | L374 | 0 |

### Types & Interfaces
- `type_alias NOW` (L27)
- `type_alias CLAUDE` (L28)
- `type_alias CODEX` (L29)
- `type_alias BOTH` (L30)

## [`tests/test_factory_mutation.py`](../tests/test_factory_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `toy` | `toy(tmp_path)` | L14 | 0 |
| `test_the_real_mutmut_scores_a_toy_project_in_a_temporary_copy` | `test_the_real_mutmut_scores_a_toy_project_in_a_temporary_copy(toy)` | L29 | 0 |

### Types & Interfaces
- `type_alias CALC` (L8)
- `type_alias TEST` (L9)
- `type_alias CONFIG` (L10)

## [`tests/test_gemini_api_agent.py`](../tests/test_gemini_api_agent.py)

### Classes
- **`class Transport`** (L116)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `text` | `text(value)` | L70 | 45 |
| `function_call` | `function_call(name, args)` | L74 | 9 |
| `candidate` | `candidate(finish, parts)` | L81 | 6 |
| `reply` | `reply()` | L89 | 82 |
| `single` | `single(finish, parts, usage)` | L96 | 19 |
| `ok` | `ok(payload)` | L129 | 25 |
| `adapter_for` | `adapter_for()` | L133 | 76 |
| `complete` | `complete(adapter, messages, schema, tools, timeout)` | L138 | 89 |
| `respond` | `respond(payload)` | L142 | 38 |
| `sent` | `sent(messages, tools, schema, timeout)` | L147 | 23 |
| `test_conformance_suite_passes_with_gemini_wire_fixtures` | `test_conformance_suite_passes_with_gemini_wire_fixtures()` | L154 | 0 |
| `test_request_goes_to_the_generate_content_endpoint_of_the_model_with_the_timeout` | `test_request_goes_to_the_generate_content_endpoint_of_the_model_with_the_timeout()` | L160 | 0 |
| `test_a_safe_model_name_is_put_in_the_path` | `test_a_safe_model_name_is_put_in_the_path(model)` | L170 | 0 |
| `test_an_unsafe_model_name_is_refused_when_the_adapter_is_built_without_echoing_it` | `test_an_unsafe_model_name_is_refused_when_the_adapter_is_built_without_echoing_it(model)` | L183 | 0 |
| `test_request_headers_are_json_only_and_the_key_is_nowhere` | `test_request_headers_are_json_only_and_the_key_is_nowhere(monkeypatch)` | L191 | 0 |
| `test_body_has_exactly_the_documented_top_level_fields_and_no_model_or_builtin_tool` | `test_body_has_exactly_the_documented_top_level_fields_and_no_model_or_builtin_tool()` | L203 | 0 |
| `test_system_messages_become_the_system_instruction_and_the_rest_are_contents` | `test_system_messages_become_the_system_instruction_and_the_rest_are_contents()` | L209 | 0 |
| `test_several_system_messages_are_joined_and_none_means_no_system_instruction` | `test_several_system_messages_are_joined_and_none_means_no_system_instruction()` | L216 | 0 |
| `test_generation_config_asks_for_one_json_candidate_under_the_response_schema_unchanged` | `test_generation_config_asks_for_one_json_candidate_under_the_response_schema_unchanged()` | L225 | 0 |
| `test_the_response_schema_is_not_mutated_by_the_conversion` | `test_the_response_schema_is_not_mutated_by_the_conversion()` | L236 | 0 |
| `test_a_schema_with_a_keyword_the_service_would_strip_or_lacks_is_refused_before_any_call` | `test_a_schema_with_a_keyword_the_service_would_strip_or_lacks_is_refused_before_any_call(keyword)` | L247 | 0 |
| `test_tools_are_function_declarations_only_with_json_schema_parameters` | `test_tools_are_function_declarations_only_with_json_schema_parameters()` | L260 | 0 |
| `test_several_tools_share_one_declarations_list_and_no_builtin_tool_key_ever_appears` | `test_several_tools_share_one_declarations_list_and_no_builtin_tool_key_ever_appears()` | L269 | 0 |
| `test_no_tools_means_no_tools_key` | `test_no_tools_means_no_tools_key(tools)` | L286 | 0 |
| `test_a_tool_schema_that_is_not_strict_compatible_is_refused_before_any_call` | `test_a_tool_schema_that_is_not_strict_compatible_is_refused_before_any_call(parameters)` | L299 | 0 |
| `test_tool_round_replays_calls_and_returns_results_in_one_user_content` | `test_tool_round_replays_calls_and_returns_results_in_one_user_content()` | L309 | 0 |
| `test_a_real_function_call_id_is_echoed_in_the_call_and_in_its_response` | `test_a_real_function_call_id_is_echoed_in_the_call_and_in_its_response()` | L338 | 0 |
| `test_an_assistant_text_reply_is_a_model_content` | `test_an_assistant_text_reply_is_a_model_content()` | L354 | 0 |
| `test_a_tool_result_without_a_matching_call_is_a_format_error_before_any_call` | `test_a_tool_result_without_a_matching_call_is_a_format_error_before_any_call()` | L362 | 0 |
| `test_an_unknown_message_role_is_a_format_error` | `test_an_unknown_message_role_is_a_format_error()` | L372 | 0 |
| `test_stop_with_an_object_text_is_final` | `test_stop_with_an_object_text_is_final()` | L381 | 0 |
| `test_text_parts_are_joined_and_thought_parts_are_never_part_of_the_reply` | `test_text_parts_are_joined_and_thought_parts_are_never_part_of_the_reply()` | L388 | 0 |
| `test_only_thought_text_is_no_payload_and_incomplete` | `test_only_thought_text_is_no_payload_and_incomplete()` | L396 | 0 |
| `test_function_call_parts_become_tool_calls_with_synthesized_ids_in_order` | `test_function_call_parts_become_tool_calls_with_synthesized_ids_in_order()` | L401 | 0 |
| `test_synthesized_ids_are_unique_over_the_life_of_the_adapter_and_repeatable_for_a_new_one` | `test_synthesized_ids_are_unique_over_the_life_of_the_adapter_and_repeatable_for_a_new_one()` | L412 | 0 |
| `test_a_real_id_is_kept_and_a_missing_args_object_means_no_arguments` | `test_a_real_id_is_kept_and_a_missing_args_object_means_no_arguments()` | L423 | 0 |
| `test_text_beside_a_function_call_is_not_a_final_reply` | `test_text_beside_a_function_call_is_not_a_final_reply(parts)` | L433 | 0 |
| `test_the_thought_signature_never_reaches_the_response` | `test_the_thought_signature_never_reaches_the_response()` | L440 | 0 |
| `test_a_malformed_function_call_is_a_format_error` | `test_a_malformed_function_call_is_a_format_error(call)` | L450 | 0 |
| `test_a_builtin_tool_part_or_a_malformed_part_is_a_format_error` | `test_a_builtin_tool_part_or_a_malformed_part_is_a_format_error(part)` | L460 | 0 |
| `test_a_blocked_prompt_is_a_refusal_with_or_without_candidates` | `test_a_blocked_prompt_is_a_refusal_with_or_without_candidates(block)` | L471 | 0 |
| `test_an_unspecified_block_reason_does_not_block` | `test_an_unspecified_block_reason_does_not_block()` | L481 | 0 |
| `test_a_filtered_candidate_is_a_refusal_before_its_content_is_read` | `test_a_filtered_candidate_is_a_refusal_before_its_content_is_read(finish, parts)` | L492 | 0 |
| `test_a_filtered_candidate_without_any_content_is_still_a_refusal` | `test_a_filtered_candidate_without_any_content_is_still_a_refusal()` | L499 | 0 |
| `test_max_tokens_is_incomplete_even_with_a_valid_payload_or_a_call` | `test_max_tokens_is_incomplete_even_with_a_valid_payload_or_a_call(parts)` | L504 | 0 |
| `test_other_unknown_and_missing_finish_reasons_are_incomplete_never_final` | `test_other_unknown_and_missing_finish_reasons_are_incomplete_never_final(finish)` | L514 | 0 |
| `test_stop_without_content_is_incomplete` | `test_stop_without_content_is_incomplete()` | L521 | 0 |
| `test_not_exactly_one_candidate_is_a_format_error` | `test_not_exactly_one_candidate_is_a_format_error(candidates)` | L529 | 0 |
| `test_two_candidates_are_rejected_even_when_the_first_one_is_a_refusal` | `test_two_candidates_are_rejected_even_when_the_first_one_is_a_refusal()` | L536 | 0 |
| `test_the_final_and_tool_calls_scenario_is_a_protocol_error` | `test_the_final_and_tool_calls_scenario_is_a_protocol_error()` | L541 | 0 |
| `test_a_malformed_envelope_is_a_format_error_without_the_body` | `test_a_malformed_envelope_is_a_format_error_without_the_body(body)` | L557 | 0 |
| `test_usage_is_prompt_in_and_candidates_plus_thoughts_out` | `test_usage_is_prompt_in_and_candidates_plus_thoughts_out()` | L569 | 0 |
| `test_cached_tokens_are_a_part_of_the_prompt_count_and_not_added_again` | `test_cached_tokens_are_a_part_of_the_prompt_count_and_not_added_again()` | L576 | 0 |
| `test_a_model_without_thinking_has_no_thoughts_and_its_output_is_the_candidates` | `test_a_model_without_thinking_has_no_thoughts_and_its_output_is_the_candidates()` | L582 | 0 |
| `test_missing_or_invalid_usage_is_unknown_not_zero` | `test_missing_or_invalid_usage_is_unknown_not_zero(usage, expected)` | L599 | 0 |
| `test_a_response_without_a_usable_usage_object_has_unknown_usage` | `test_a_response_without_a_usable_usage_object_has_unknown_usage(usage)` | L604 | 0 |
| `failing` | `failing(status, headers)` | L616 | 7 |
| `test_http_errors_map_to_the_existing_categories` | `test_http_errors_map_to_the_existing_categories(status, category)` | L632 | 0 |
| `test_a_free_tier_quota_error_is_a_limit_by_its_status_with_the_retry_after_hint` | `test_a_free_tier_quota_error_is_a_limit_by_its_status_with_the_retry_after_hint()` | L639 | 0 |
| `test_other_statuses_are_terminal` | `test_other_statuses_are_terminal(status)` | L646 | 0 |
| `test_errors_never_carry_the_provider_body_or_a_secret` | `test_errors_never_carry_the_provider_body_or_a_secret(status, monkeypatch)` | L654 | 0 |
| `test_transport_failures_are_unavailable_errors_without_their_text` | `test_transport_failures_are_unavailable_errors_without_their_text(raised)` | L663 | 0 |
| `test_there_is_exactly_one_transport_call_and_no_hidden_retry` | `test_there_is_exactly_one_transport_call_and_no_hidden_retry(answer)` | L675 | 0 |
| `test_the_adapter_never_exposes_a_key` | `test_the_adapter_never_exposes_a_key(monkeypatch)` | L686 | 0 |
| `padded` | `padded(payload, size)` | L695 | 7 |
| `test_a_wire_response_over_one_mib_is_rejected_before_parsing` | `test_a_wire_response_over_one_mib_is_rejected_before_parsing()` | L700 | 0 |
| `test_a_wire_response_of_exactly_one_mib_is_accepted` | `test_a_wire_response_of_exactly_one_mib_is_accepted()` | L709 | 0 |
| `test_an_oversized_error_body_is_still_a_mapped_error` | `test_an_oversized_error_body_is_still_a_mapped_error()` | L715 | 0 |
| `Transport.__init__` | `__init__(self)` | L117 | 23 |
| `Transport.__call__` | `__call__(self, url, headers, body, timeout)` | L121 | 1 |

### Types & Interfaces
- `type_alias SECRET` (L60)
- `type_alias LEAK` (L61)
- `type_alias MODEL` (L62)
- `type_alias URL` (L63)
- `type_alias FINAL_TEXT` (L64)
- `type_alias OK_HEADERS` (L65)
- `type_alias MAX_WIRE` (L66)
- `type_alias USAGE` (L67)
- `type_alias SCENARIOS` (L100)

## [`tests/test_gemini_profile.py`](../tests/test_gemini_profile.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path, body, providers)` | L53 | 43 |
| `gemini` | `gemini(model, roles)` | L64 | 19 |
| `policy_of` | `policy_of(tmp_path, body, providers)` | L69 | 60 |
| `test_gemini_keeps_its_cli_client_first_and_has_the_api_client` | `test_gemini_keeps_its_cli_client_first_and_has_the_api_client()` | L75 | 0 |
| `test_the_usual_client_of_gemini_is_still_the_cli_one_and_carries_no_model` | `test_the_usual_client_of_gemini_is_still_the_cli_one_and_carries_no_model(tmp_path)` | L80 | 0 |
| `test_an_api_profile_carries_the_reviewer_model_declared_by_the_project` | `test_an_api_profile_carries_the_reviewer_model_declared_by_the_project(tmp_path)` | L89 | 0 |
| `test_the_caller_identity_with_an_explicit_api_client_gets_the_declared_gemini_model` | `test_the_caller_identity_with_an_explicit_api_client_gets_the_declared_gemini_model(tmp_path)` | L99 | 0 |
| `test_declaring_gemini_models_does_not_change_the_other_api_profiles` | `test_declaring_gemini_models_does_not_change_the_other_api_profiles(tmp_path)` | L104 | 0 |
| `test_an_api_client_without_a_declared_gemini_model_is_a_policy_error` | `test_an_api_client_without_a_declared_gemini_model_is_a_policy_error(tmp_path, body)` | L120 | 0 |
| `test_check_run_refuses_a_gemini_api_profile_the_project_did_not_declare` | `test_check_run_refuses_a_gemini_api_profile_the_project_did_not_declare(tmp_path)` | L127 | 0 |
| `test_a_gemini_profile_restored_with_another_model_is_refused_not_trusted` | `test_a_gemini_profile_restored_with_another_model_is_refused_not_trusted(tmp_path)` | L142 | 0 |
| `test_the_refusal_names_neither_the_model_nor_the_endpoint` | `test_the_refusal_names_neither_the_model_nor_the_endpoint(tmp_path)` | L153 | 0 |
| `test_models_alone_do_not_allow_the_provider` | `test_models_alone_do_not_allow_the_provider(tmp_path)` | L164 | 0 |
| `test_a_gemini_model_that_cannot_be_a_url_path_segment_is_refused_when_the_policy_loads` | `test_a_gemini_model_that_cannot_be_a_url_path_segment_is_refused_when_the_policy_loads(tmp_path, model)` | L176 | 0 |
| `test_a_malformed_gemini_model_declaration_is_a_policy_error` | `test_a_malformed_gemini_model_declaration_is_a_policy_error(tmp_path, body)` | L190 | 0 |
| `test_no_environment_setting_chooses_or_changes_the_gemini_model` | `test_no_environment_setting_chooses_or_changes_the_gemini_model(tmp_path, monkeypatch, name)` | L198 | 0 |
| `test_a_base_url_setting_cannot_redirect_a_gemini_api_run_past_the_policy` | `test_a_base_url_setting_cannot_redirect_a_gemini_api_run_past_the_policy(tmp_path, name)` | L211 | 0 |
| `env` | `env(tmp_path)` | L223 | 0 |
| `transports` | `transports(monkeypatch)` | L228 | 0 |
| `test_the_bootstrap_providers_say_where_gemini_goes_and_the_cli_adapters_are_unchanged` | `test_the_bootstrap_providers_say_where_gemini_goes_and_the_cli_adapters_are_unchanged()` | L251 | 0 |
| `test_a_missing_failed_or_partial_qualification_blocks_gemini_before_any_transport` | `test_a_missing_failed_or_partial_qualification_blocks_gemini_before_any_transport(env, transports, records, message)` | L262 | 0 |
| `test_the_record_of_another_client_or_model_does_not_admit_the_gemini_api_profile` | `test_the_record_of_another_client_or_model_does_not_admit_the_gemini_api_profile(env, transports)` | L275 | 0 |
| `test_a_profile_without_a_reviewer_model_is_a_policy_error_before_any_transport` | `test_a_profile_without_a_reviewer_model_is_a_policy_error_before_any_transport(env, transports)` | L287 | 0 |
| `test_the_reviewer_only_self_test_alone_never_admits_and_evals_complete_the_admission` | `test_the_reviewer_only_self_test_alone_never_admits_and_evals_complete_the_admission(env, transports, tmp_path)` | L298 | 0 |
| `test_an_admitted_gemini_profile_builds_the_api_reviewer_agent_with_the_key_in_the_env_only` | `test_an_admitted_gemini_profile_builds_the_api_reviewer_agent_with_the_key_in_the_env_only(env, transports)` | L319 | 0 |
| `test_an_api_client_of_a_provider_with_no_driver_still_has_no_adapter` | `test_an_api_client_of_a_provider_with_no_driver_still_has_no_adapter(env, transports, provider)` | L335 | 0 |
| `test_the_antigravity_cli_profile_touches_no_api_machinery` | `test_the_antigravity_cli_profile_touches_no_api_machinery(env, transports)` | L347 | 0 |
| `admitted_ports` | `admitted_ports(env, transports, tmp_path, monkeypatch, providers)` | L364 | 3 |
| `test_other_roles_and_stages_are_refused_before_any_transport_call_and_review_runs` | `test_other_roles_and_stages_are_refused_before_any_transport_call_and_review_runs(env, transports, tmp_path, monkeypatch)` | L372 | 0 |
| `test_the_project_policy_still_blocks_an_admitted_gemini_profile_before_the_transport` | `test_the_project_policy_still_blocks_an_admitted_gemini_profile_before_the_transport(env, transports, tmp_path, monkeypatch)` | L394 | 0 |
| `test_a_free_tier_quota_error_raises_limit_after_exactly_the_shared_retry_budget` | `test_a_free_tier_quota_error_raises_limit_after_exactly_the_shared_retry_budget(env, transports, tmp_path, monkeypatch)` | L408 | 0 |
| `test_a_quota_error_pauses_the_saved_run_and_offers_alternatives_but_switches_nothing` | `test_a_quota_error_pauses_the_saved_run_and_offers_alternatives_but_switches_nothing(tmp_path, monkeypatch, capsys)` | L425 | 0 |
| `test_alternatives_are_only_what_the_project_allows_so_no_paid_provider_is_added` | `test_alternatives_are_only_what_the_project_allows_so_no_paid_provider_is_added(tmp_path, monkeypatch, capsys)` | L452 | 0 |

### Types & Interfaces
- `type_alias NOW` (L45)
- `type_alias MODEL` (L46)
- `type_alias KEY` (L47)
- `type_alias MODELS` (L48)
- `type_alias OTHER_MODELS` (L49)
- `type_alias REVIEW` (L360)

## [`tests/test_gemini_transport.py`](../tests/test_gemini_transport.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `send` | `send(transport, url, body, headers, timeout)` | L41 | 23 |
| `test_a_call_goes_to_the_fixed_host_and_path_with_the_goog_key_header_and_the_timeout` | `test_a_call_goes_to_the_fixed_host_and_path_with_the_goog_key_header_and_the_timeout(monkeypatch)` | L46 | 0 |
| `test_the_model_of_the_url_is_the_model_of_the_path` | `test_the_model_of_the_url_is_the_model_of_the_path(monkeypatch, model)` | L65 | 0 |
| `test_only_the_gemini_key_is_used_and_no_bearer_header_is_added` | `test_only_the_gemini_key_is_used_and_no_bearer_header_is_added(monkeypatch)` | L75 | 0 |
| `test_any_other_url_is_refused_before_connecting_and_is_not_echoed` | `test_any_other_url_is_refused_before_connecting_and_is_not_echoed(monkeypatch, url)` | L116 | 0 |
| `test_the_gemini_url_is_refused_by_the_other_providers_and_theirs_is_not_widened` | `test_the_gemini_url_is_refused_by_the_other_providers_and_theirs_is_not_widened(monkeypatch)` | L128 | 0 |
| `test_a_missing_blank_or_header_unsafe_key_is_an_auth_error_before_any_connection` | `test_a_missing_blank_or_header_unsafe_key_is_an_auth_error_before_any_connection(monkeypatch, env)` | L144 | 0 |
| `test_the_key_is_not_in_the_transport_repr_or_its_attributes` | `test_the_key_is_not_in_the_transport_repr_or_its_attributes()` | L158 | 0 |
| `test_base_url_proxy_and_alias_settings_in_the_env_do_not_move_the_host` | `test_base_url_proxy_and_alias_settings_in_the_env_do_not_move_the_host(monkeypatch)` | L165 | 0 |
| `test_a_redirect_is_returned_not_followed` | `test_a_redirect_is_returned_not_followed(monkeypatch, status)` | L178 | 0 |
| `test_a_quota_status_is_returned_with_its_headers_for_the_wire_to_classify` | `test_a_quota_status_is_returned_with_its_headers_for_the_wire_to_classify(monkeypatch)` | L187 | 0 |
| `test_the_answer_is_read_up_to_one_mib_plus_one_byte_and_no_further` | `test_the_answer_is_read_up_to_one_mib_plus_one_byte_and_no_further(monkeypatch)` | L194 | 0 |
| `test_a_connection_failure_is_an_oserror_without_text_or_cause` | `test_a_connection_failure_is_an_oserror_without_text_or_cause(monkeypatch, failure)` | L208 | 0 |
| `test_a_failure_while_reading_the_answer_is_also_an_oserror_without_the_key` | `test_a_failure_while_reading_the_answer_is_also_an_oserror_without_the_key(monkeypatch)` | L218 | 0 |
| `test_only_the_exact_provider_name_selects_the_gemini_transport` | `test_only_the_exact_provider_name_selects_the_gemini_transport(provider)` | L234 | 0 |

### Types & Interfaces
- `type_alias HOST` (L32)
- `type_alias MODEL` (L33)
- `type_alias URL` (L34)
- `type_alias KEY` (L35)
- `type_alias ENV` (L36)
- `type_alias MAX_WIRE` (L38)

## [`tests/test_graph_mutation.py`](../tests/test_graph_mutation.py)

### Classes
- **`class FakePorts`** (L11)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_gate_asks_mutmut_for_graph_py_of_this_repo` | `test_gate_asks_mutmut_for_graph_py_of_this_repo()` | L24 | 0 |
| `test_gate_fails_below_the_factory_threshold_and_prints_survivors` | `test_gate_fails_below_the_factory_threshold_and_prints_survivors(capsys)` | L31 | 0 |
| `test_gate_passes_at_exactly_the_threshold` | `test_gate_passes_at_exactly_the_threshold()` | L39 | 0 |
| `test_gate_runs_the_factorys_own_mutmut_not_the_container` | `test_gate_runs_the_factorys_own_mutmut_not_the_container(monkeypatch)` | L43 | 0 |
| `FakePorts.__init__` | `__init__(self, score, survivors)` | L12 | 23 |
| `FakePorts.mutation_score` | `mutation_score(self, project, task)` | L15 | 51 |
| `FakePorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L19 | 20 |

### Types & Interfaces
- `type_alias REPO` (L4)

## [`tests/test_guardrails.py`](../tests/test_guardrails.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `spawned` | `spawned(monkeypatch)` | L17 | 0 |
| `test_command_outside_the_allowlist_is_refused_before_anything_starts` | `test_command_outside_the_allowlist_is_refused_before_anything_starts(spawned, cmd)` | L54 | 0 |
| `test_commands_the_factory_uses_pass_unchanged` | `test_commands_the_factory_uses_pass_unchanged(spawned, cmd)` | L73 | 0 |
| `test_a_command_never_gets_a_shell` | `test_a_command_never_gets_a_shell(spawned)` | L78 | 0 |
| `test_a_command_without_a_timeout_gets_a_hard_one` | `test_a_command_without_a_timeout_gets_a_hard_one(spawned)` | L83 | 0 |
| `test_an_explicit_timeout_is_kept` | `test_an_explicit_timeout_is_kept(spawned)` | L90 | 0 |
| `no_commands` | `no_commands(monkeypatch)` | L101 | 0 |
| `test_a_hostile_branch_name_is_refused_before_any_command` | `test_a_hostile_branch_name_is_refused_before_any_command(no_commands, call, name)` | L116 | 0 |
| `test_an_ordinary_branch_name_is_accepted` | `test_an_ordinary_branch_name_is_accepted(name)` | L123 | 0 |
| `test_the_branch_name_reaches_git_after_the_check` | `test_the_branch_name_reaches_git_after_the_check(monkeypatch)` | L127 | 0 |
| `test_the_error_does_not_repeat_the_name` | `test_the_error_does_not_repeat_the_name()` | L138 | 0 |
| `test_start_with_a_hostile_feature_slug_is_refused_before_anything_runs` | `test_start_with_a_hostile_feature_slug_is_refused_before_anything_runs(tmp_path, monkeypatch, capsys, feature)` | L146 | 0 |
| `test_files_outside_the_project_are_invalid_even_through_a_symlink` | `test_files_outside_the_project_are_invalid_even_through_a_symlink(tmp_path)` | L157 | 0 |

### Types & Interfaces
- `type_alias GIT` (L13)
- `type_alias BAD_REFS` (L95)

## [`tests/test_hooks.py`](../tests/test_hooks.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project_with` | `project_with(tmp_path, text, name)` | L8 | 18 |
| `test_the_declared_command_is_read` | `test_the_declared_command_is_read(tmp_path)` | L16 | 0 |
| `test_no_declaration_is_none` | `test_no_declaration_is_none(tmp_path, text)` | L22 | 0 |
| `test_an_invalid_declaration_is_a_sandbox_error` | `test_an_invalid_declaration_is_a_sandbox_error(tmp_path, value)` | L29 | 0 |
| `test_an_unreadable_pyproject_is_a_sandbox_error` | `test_an_unreadable_pyproject_is_a_sandbox_error(tmp_path)` | L35 | 0 |
| `tree` | `tree(tmp_path)` | L40 | 5 |
| `test_only_existing_plain_files_the_stage_may_change_are_listed` | `test_only_existing_plain_files_the_stage_may_change_are_listed(tmp_path)` | L52 | 0 |
| `formatted` | `formatted()` | L64 | 9 |
| `test_only_changes_to_the_listed_files_are_written_and_the_rest_is_rejected` | `test_only_changes_to_the_listed_files_are_written_and_the_rest_is_rejected(tmp_path)` | L69 | 0 |

## [`tests/test_hooks_in_container.py`](../tests/test_hooks_in_container.py)

### Classes
- **`class FakeFormatter`** (L10)
  *Rewrites files as `edits` says ({path: content or None to delete}) and answers `output`.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `folders` | `folders(tmp_path)` | L28 | 15 |
| `report` | `report(out)` | L38 | 11 |
| `test_the_formatter_runs_on_a_copy_with_the_files_appended_and_the_changes_go_to_out` | `test_the_formatter_runs_on_a_copy_with_the_files_appended_and_the_changes_go_to_out(tmp_path)` | L42 | 0 |
| `test_a_deleted_listed_file_is_reported_removed` | `test_a_deleted_listed_file_is_reported_removed(tmp_path)` | L53 | 0 |
| `test_a_listed_file_the_formatter_left_alone_is_not_reported` | `test_a_listed_file_the_formatter_left_alone_is_not_reported(tmp_path)` | L60 | 0 |
| `test_changes_outside_the_list_are_named_without_content` | `test_changes_outside_the_list_are_named_without_content(tmp_path)` | L67 | 0 |
| `test_only_the_first_printable_line_of_the_output_is_kept_up_to_300_characters` | `test_only_the_first_printable_line_of_the_output_is_kept_up_to_300_characters(tmp_path)` | L75 | 0 |
| `test_more_changed_files_than_the_cap_gives_a_flag_and_no_content` | `test_more_changed_files_than_the_cap_gives_a_flag_and_no_content(tmp_path)` | L83 | 0 |
| `test_a_changed_file_over_the_size_cap_gives_the_flag` | `test_a_changed_file_over_the_size_cap_gives_the_flag(tmp_path)` | L94 | 0 |
| `FakeFormatter.__init__` | `__init__(self, edits, code, output)` | L13 | 23 |
| `FakeFormatter.__call__` | `__call__(self, argv, cwd)` | L17 | 1 |

## [`tests/test_hooks_ports.py`](../tests/test_hooks_ports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_project` | `make_project(tmp_path, pyproject)` | L15 | 113 |
| `world` | `world(monkeypatch)` | L26 | 8 |
| `formatted` | `formatted()` | L45 | 9 |
| `test_the_developers_changed_file_is_formatted_and_the_tests_run_after_it` | `test_the_developers_changed_file_is_formatted_and_the_tests_run_after_it(tmp_path, world)` | L50 | 0 |
| `test_without_a_declaration_nothing_is_formatted_and_the_report_is_unchanged` | `test_without_a_declaration_nothing_is_formatted_and_the_report_is_unchanged(tmp_path, world)` | L59 | 0 |
| `test_a_stage_with_no_file_of_its_own_starts_no_container_and_names_what_it_skipped` | `test_a_stage_with_no_file_of_its_own_starts_no_container_and_names_what_it_skipped(tmp_path, world)` | L65 | 0 |
| `test_a_formatter_that_fails_is_a_failed_check_with_its_first_line_and_changes_nothing` | `test_a_formatter_that_fails_is_a_failed_check_with_its_first_line_and_changes_nothing(tmp_path, world)` | L74 | 0 |
| `test_a_formatter_that_fails_without_output_still_says_so` | `test_a_formatter_that_fails_without_output_still_says_so(tmp_path, world)` | L86 | 0 |
| `test_the_new_tests_check_formats_only_test_files_and_a_failing_formatter_fails_it` | `test_the_new_tests_check_formats_only_test_files_and_a_failing_formatter_fails_it(tmp_path, world)` | L92 | 0 |
| `test_a_formatter_that_could_not_run_is_a_sandbox_error_and_changes_nothing` | `test_a_formatter_that_could_not_run_is_a_sandbox_error_and_changes_nothing(tmp_path, world, fields, message)` | L106 | 0 |
| `test_the_log_gets_only_counters_of_the_formatter_run` | `test_the_log_gets_only_counters_of_the_formatter_run(tmp_path, world, logs_dir)` | L118 | 0 |

### Types & Interfaces
- `type_alias DECLARED` (L12)

## [`tests/test_hooks_run.py`](../tests/test_hooks_run.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_project` | `make_project(tmp_path)` | L15 | 113 |
| `test_the_script_runs_with_the_command_and_files_over_the_code_and_the_tests` | `test_the_script_runs_with_the_command_and_files_over_the_code_and_the_tests(tmp_path, monkeypatch)` | L24 | 0 |
| `test_a_timeout_and_a_missing_or_broken_report_are_problems` | `test_a_timeout_and_a_missing_or_broken_report_are_problems(tmp_path, monkeypatch)` | L39 | 0 |
| `test_a_report_of_the_wrong_shape_is_a_problem` | `test_a_report_of_the_wrong_shape_is_a_problem(tmp_path, monkeypatch, bad)` | L54 | 0 |

### Types & Interfaces
- `type_alias REPORT` (L11)

## [`tests/test_hypothesis_settings.py`](../tests/test_hypothesis_settings.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_project_hypothesis_defaults_use_200_deterministic_examples` | `test_project_hypothesis_defaults_use_200_deterministic_examples()` | L4 | 0 |
| `test_local_example_limit_inherits_other_project_settings` | `test_local_example_limit_inherits_other_project_settings()` | L9 | 0 |

## [`tests/test_llm.py`](../tests/test_llm.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_llm_types_keep_existing_ports_imports` | `test_llm_types_keep_existing_ports_imports()` | L11 | 0 |
| `test_claude_agent_runs_a_role_without_local_ports` | `test_claude_agent_runs_a_role_without_local_ports(tmp_path, monkeypatch)` | L20 | 0 |
| `test_llm_context_preserves_workspace_imports` | `test_llm_context_preserves_workspace_imports()` | L41 | 0 |
| `test_plain_json_response_preserves_markdown_inside_values` | `test_plain_json_response_preserves_markdown_inside_values(message)` | L52 | 0 |
| `test_reply_rejects_unclosed_or_multiple_json_objects_in_a_fence` | `test_reply_rejects_unclosed_or_multiple_json_objects_in_a_fence(text)` | L62 | 0 |
| `test_error_envelope_is_rejected_even_with_success_subtype_and_valid_result` | `test_error_envelope_is_rejected_even_with_success_subtype_and_valid_result()` | L70 | 0 |
| `test_process_run_preserves_subprocess_contract_without_logging_command_data` | `test_process_run_preserves_subprocess_contract_without_logging_command_data(tmp_path, monkeypatch, caplog, check, command)` | L84 | 0 |
| `test_developer_run_isolates_tests_and_only_copies_back_usable_results` | `test_developer_run_isolates_tests_and_only_copies_back_usable_results(tmp_path, monkeypatch, usable_reply)` | L110 | 0 |
| `claude_usage` | `claude_usage(monkeypatch, tmp_path, usage)` | L160 | 2 |
| `test_claude_input_is_the_new_input_plus_each_cache_counter_once` | `test_claude_input_is_the_new_input_plus_each_cache_counter_once(monkeypatch, tmp_path, reported, expected)` | L179 | 0 |
| `test_a_claude_counter_that_is_missing_or_not_a_number_is_unknown_not_zero` | `test_a_claude_counter_that_is_missing_or_not_a_number_is_unknown_not_zero(monkeypatch, tmp_path, reported, expected)` | L196 | 0 |

## [`tests/test_llm_adapter.py`](../tests/test_llm_adapter.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_completion_kinds_are_closed` | `test_completion_kinds_are_closed()` | L17 | 0 |
| `test_a_completion_kind_outside_the_closed_set_is_refused` | `test_a_completion_kind_outside_the_closed_set_is_refused(kind)` | L22 | 0 |
| `test_final_response_carries_the_candidate_text` | `test_final_response_carries_the_candidate_text()` | L28 | 0 |
| `test_tool_calls_response_carries_id_name_and_arguments_in_order` | `test_tool_calls_response_carries_id_name_and_arguments_in_order()` | L35 | 0 |
| `test_response_and_tool_call_are_frozen` | `test_response_and_tool_call_are_frozen()` | L44 | 0 |
| `test_a_malformed_tool_call_is_refused` | `test_a_malformed_tool_call_is_refused(args)` | L53 | 0 |
| `test_final_together_with_tool_calls_is_a_protocol_error` | `test_final_together_with_tool_calls_is_a_protocol_error()` | L59 | 0 |
| `test_final_without_a_payload_is_refused` | `test_final_without_a_payload_is_refused()` | L65 | 0 |
| `test_tool_calls_kind_without_calls_is_refused` | `test_tool_calls_kind_without_calls_is_refused()` | L70 | 0 |
| `test_a_valid_payload_next_to_a_refusal_or_truncation_does_not_make_a_final` | `test_a_valid_payload_next_to_a_refusal_or_truncation_does_not_make_a_final(kind)` | L76 | 0 |
| `test_usage_defaults_to_unknown_not_zero` | `test_usage_defaults_to_unknown_not_zero()` | L82 | 0 |
| `test_known_usage_is_kept_and_may_be_partial` | `test_known_usage_is_kept_and_may_be_partial()` | L89 | 0 |
| `test_llm_adapter_is_a_protocol_with_complete` | `test_llm_adapter_is_a_protocol_with_complete()` | L95 | 0 |
| `test_fake_adapter_records_requests_and_replays_its_script` | `test_fake_adapter_records_requests_and_replays_its_script()` | L100 | 0 |
| `test_fake_adapter_raises_a_scripted_error_and_fails_when_the_script_is_exhausted` | `test_fake_adapter_raises_a_scripted_error_and_fails_when_the_script_is_exhausted()` | L114 | 0 |
| `wire_fixture` | `wire_fixture(scenario)` | L124 | 1 |
| `test_the_conformance_suite_covers_the_spec_scenarios_and_runs_against_the_fake` | `test_the_conformance_suite_covers_the_spec_scenarios_and_runs_against_the_fake()` | L140 | 0 |

### Types & Interfaces
- `type_alias FINAL_TEXT` (L13)
- `type_alias CALL` (L14)

## [`tests/test_llm_mutation.py`](../tests/test_llm_mutation.py)

### Classes
- **`class FakePorts`** (L6)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_gate_mutates_the_llm_package_and_shared_process_runner` | `test_gate_mutates_the_llm_package_and_shared_process_runner()` | L19 | 0 |
| `test_mutmut_selects_the_codex_protocol_tests` | `test_mutmut_selects_the_codex_protocol_tests()` | L46 | 0 |
| `test_gate_fails_below_threshold_and_reports_survivors` | `test_gate_fails_below_threshold_and_reports_survivors(capsys)` | L52 | 0 |
| `test_gate_passes_at_the_factory_threshold` | `test_gate_passes_at_the_factory_threshold()` | L61 | 0 |
| `test_gate_runs_the_factorys_own_mutmut_not_the_container` | `test_gate_runs_the_factorys_own_mutmut_not_the_container(monkeypatch)` | L65 | 0 |
| `FakePorts.__init__` | `__init__(self, score, survivors)` | L7 | 23 |
| `FakePorts.mutation_score` | `mutation_score(self, project, task)` | L10 | 51 |
| `FakePorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L14 | 20 |

## [`tests/test_llm_openai.py`](../tests/test_llm_openai.py)

### Classes
- **`class Transport`** (L61)
  *Records every call and answers with a canned (status, headers, body bytes).*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `message` | `message(content, refusal, tool_calls)` | L28 | 45 |
| `wire_call` | `wire_call(call_id, name, arguments)` | L33 | 6 |
| `envelope` | `envelope(msg, finish, usage, choices)` | L37 | 37 |
| `adapter_for` | `adapter_for(body)` | L76 | 76 |
| `complete` | `complete(adapter, messages, schema, tools, timeout)` | L81 | 89 |
| `sent_body` | `sent_body(transport)` | L85 | 7 |
| `make_adapter` | `make_adapter(scenario)` | L92 | 1 |
| `test_openai_driver_passes_the_shared_conformance_suite` | `test_openai_driver_passes_the_shared_conformance_suite()` | L96 | 0 |
| `test_each_conformance_scenario_passes_on_its_own` | `test_each_conformance_scenario_passes_on_its_own(scenario)` | L101 | 0 |
| `test_fixtures_cover_every_conformance_scenario` | `test_fixtures_cover_every_conformance_scenario()` | L105 | 0 |
| `test_request_goes_to_chat_completions_with_json_body_and_the_given_timeout` | `test_request_goes_to_chat_completions_with_json_body_and_the_given_timeout()` | L112 | 0 |
| `test_body_asks_for_one_choice_of_the_chosen_model_without_streaming` | `test_body_asks_for_one_choice_of_the_chosen_model_without_streaming()` | L125 | 0 |
| `test_body_caps_output_with_a_positive_max_completion_tokens` | `test_body_caps_output_with_a_positive_max_completion_tokens()` | L136 | 0 |
| `test_response_format_is_json_schema_strict_with_the_given_schema` | `test_response_format_is_json_schema_strict_with_the_given_schema()` | L146 | 0 |
| `test_tools_become_strict_function_tools` | `test_tools_become_strict_function_tools()` | L160 | 0 |
| `test_no_tools_means_no_tools_key` | `test_no_tools_means_no_tools_key()` | L170 | 0 |
| `test_a_tool_schema_that_is_not_strict_compatible_is_refused_before_any_request` | `test_a_tool_schema_that_is_not_strict_compatible_is_refused_before_any_request(parameters)` | L185 | 0 |
| `test_plain_messages_are_passed_through_in_order` | `test_plain_messages_are_passed_through_in_order()` | L195 | 0 |
| `tool_round_messages` | `tool_round_messages()` | L203 | 4 |
| `test_tool_round_maps_to_assistant_tool_calls_then_role_tool_results_by_id` | `test_tool_round_maps_to_assistant_tool_calls_then_role_tool_results_by_id()` | L214 | 0 |
| `test_a_tool_result_without_a_matching_assistant_call_id_is_refused_before_any_request` | `test_a_tool_result_without_a_matching_assistant_call_id_is_refused_before_any_request()` | L232 | 0 |
| `test_the_callers_messages_and_tools_are_not_mutated` | `test_the_callers_messages_and_tools_are_not_mutated()` | L244 | 0 |
| `test_the_adapter_hands_the_transport_no_key_and_no_authorization` | `test_the_adapter_hands_the_transport_no_key_and_no_authorization(monkeypatch)` | L257 | 0 |
| `test_errors_and_logs_never_carry_the_key_or_the_provider_text` | `test_errors_and_logs_never_carry_the_key_or_the_provider_text(monkeypatch, caplog, status)` | L270 | 0 |
| `test_a_failed_request_is_made_exactly_once_so_there_are_no_hidden_retries` | `test_a_failed_request_is_made_exactly_once_so_there_are_no_hidden_retries(status)` | L283 | 0 |
| `test_a_successful_complete_makes_exactly_one_request` | `test_a_successful_complete_makes_exactly_one_request()` | L293 | 0 |
| `test_the_module_uses_only_the_standard_library_and_project_packages` | `test_the_module_uses_only_the_standard_library_and_project_packages()` | L301 | 0 |
| `test_stop_with_an_object_is_final_with_the_text_unchanged` | `test_stop_with_an_object_is_final_with_the_text_unchanged()` | L317 | 0 |
| `test_tool_calls_are_normalized_with_arguments_parsed_as_json` | `test_tool_calls_are_normalized_with_arguments_parsed_as_json()` | L324 | 0 |
| `test_tool_arguments_that_are_not_a_json_object_are_a_format_error` | `test_tool_arguments_that_are_not_a_json_object_are_a_format_error(arguments)` | L337 | 0 |
| `test_a_malformed_tool_call_is_a_format_error` | `test_a_malformed_tool_call_is_a_format_error(call)` | L352 | 0 |
| `test_finish_tool_calls_without_any_tool_call_is_a_format_error` | `test_finish_tool_calls_without_any_tool_call_is_a_format_error()` | L361 | 0 |
| `test_stop_with_tool_calls_and_content_is_a_protocol_error` | `test_stop_with_tool_calls_and_content_is_a_protocol_error()` | L368 | 0 |
| `test_a_refusal_wins_over_a_valid_payload_and_over_tool_calls` | `test_a_refusal_wins_over_a_valid_payload_and_over_tool_calls()` | L377 | 0 |
| `test_a_refusal_is_read_before_a_candidate_so_a_broken_payload_cannot_hide_it` | `test_a_refusal_is_read_before_a_candidate_so_a_broken_payload_cannot_hide_it()` | L385 | 0 |
| `test_a_refusal_does_not_carry_the_refusal_text_as_a_candidate` | `test_a_refusal_does_not_carry_the_refusal_text_as_a_candidate()` | L391 | 0 |
| `test_an_empty_or_null_refusal_is_not_a_refusal` | `test_an_empty_or_null_refusal_is_not_a_refusal(refusal)` | L398 | 0 |
| `test_length_is_incomplete_and_its_partial_text_is_never_a_final_candidate` | `test_length_is_incomplete_and_its_partial_text_is_never_a_final_candidate()` | L404 | 0 |
| `test_length_with_tool_calls_is_still_incomplete` | `test_length_with_tool_calls_is_still_incomplete()` | L411 | 0 |
| `test_content_filter_is_a_terminal_refusal_outcome` | `test_content_filter_is_a_terminal_refusal_outcome()` | L417 | 0 |
| `test_deprecated_null_and_unknown_finish_reasons_are_incomplete_never_success` | `test_deprecated_null_and_unknown_finish_reasons_are_incomplete_never_success(finish)` | L426 | 0 |
| `test_a_missing_finish_reason_is_incomplete` | `test_a_missing_finish_reason_is_incomplete()` | L432 | 0 |
| `test_stop_without_payload_and_without_refusal_is_incomplete` | `test_stop_without_payload_and_without_refusal_is_incomplete()` | L439 | 0 |
| `test_more_than_one_choice_is_rejected_even_if_the_first_is_valid` | `test_more_than_one_choice_is_rejected_even_if_the_first_is_valid()` | L446 | 0 |
| `test_a_missing_or_malformed_choices_envelope_is_a_format_error` | `test_a_missing_or_malformed_choices_envelope_is_a_format_error(choices)` | L458 | 0 |
| `test_a_body_that_is_not_a_json_object_is_a_format_error` | `test_a_body_that_is_not_a_json_object_is_a_format_error(raw)` | L471 | 0 |
| `test_a_malformed_envelope_error_does_not_echo_the_body` | `test_a_malformed_envelope_error_does_not_echo_the_body()` | L478 | 0 |
| `test_usage_is_taken_from_prompt_and_completion_tokens` | `test_usage_is_taken_from_prompt_and_completion_tokens()` | L490 | 0 |
| `test_missing_usage_is_unknown_not_zero` | `test_missing_usage_is_unknown_not_zero()` | L494 | 0 |
| `test_partly_missing_usage_keeps_the_known_half` | `test_partly_missing_usage_keeps_the_known_half()` | L500 | 0 |
| `test_a_count_that_is_not_a_non_negative_int_is_unknown` | `test_a_count_that_is_not_a_non_negative_int_is_unknown(value)` | L507 | 0 |
| `test_a_zero_count_stays_zero` | `test_a_zero_count_stays_zero()` | L514 | 0 |
| `test_usage_that_is_not_an_object_is_unknown` | `test_usage_that_is_not_an_object_is_unknown()` | L521 | 0 |
| `test_http_status_maps_to_an_existing_error_category` | `test_http_status_maps_to_an_existing_error_category(status, category)` | L541 | 0 |
| `test_an_http_error_never_carries_the_response_body_or_its_message` | `test_an_http_error_never_carries_the_response_body_or_its_message(status)` | L552 | 0 |
| `test_a_timeout_or_connection_failure_is_unavailable_without_the_original_text` | `test_a_timeout_or_connection_failure_is_unavailable_without_the_original_text(raises)` | L564 | 0 |
| `padded` | `padded(total)` | L578 | 7 |
| `test_a_wire_response_over_one_mib_is_rejected_before_parsing` | `test_a_wire_response_over_one_mib_is_rejected_before_parsing(monkeypatch)` | L583 | 0 |
| `test_a_wire_response_of_exactly_one_mib_is_accepted` | `test_a_wire_response_of_exactly_one_mib_is_accepted()` | L598 | 0 |
| `test_the_size_limit_applies_to_error_bodies_too` | `test_the_size_limit_applies_to_error_bodies_too()` | L602 | 0 |
| `Transport.__init__` | `__init__(self, status, body, headers, raises)` | L64 | 23 |
| `Transport.__call__` | `__call__(self)` | L69 | 1 |

### Types & Interfaces
- `type_alias SECRET` (L20)
- `type_alias LEAK` (L21)
- `type_alias MIB` (L22)
- `type_alias URL` (L23)
- `type_alias FINAL_TEXT` (L24)
- `type_alias USAGE` (L25)
- `type_alias FIXTURES` (L47)
- `type_alias STATUS_CATEGORY` (L529)

## [`tests/test_llm_operation.py`](../tests/test_llm_operation.py)

### Classes
- **`class Clock`** (L43)
- **`class RecordingAdapter`** (L54)
  *A FakeLLMAdapter that snapshots each request and spends fake time per call.*
- **`class Tools`** (L83)
- **`class Run`** (L98)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `envelope` | `envelope(text)` | L70 | 37 |
| `size_of` | `size_of(value)` | L74 | 1 |
| `sized` | `sized(total)` | L78 | 7 |
| `final` | `final(text, usage)` | L118 | 78 |
| `calls` | `calls()` | L122 | 39 |
| `call_batch` | `call_batch(prefix, count)` | L128 | 9 |
| `transient` | `transient(status)` | L132 | 14 |
| `with_retry_after` | `with_retry_after(error, seconds)` | L137 | 2 |
| `fails` | `fails(run, subtype, category)` | L142 | 26 |
| `test_a_valid_final_on_the_first_response_is_the_result` | `test_a_valid_final_on_the_first_response_is_the_result()` | L152 | 0 |
| `test_diagnostics_of_a_single_request` | `test_diagnostics_of_a_single_request()` | L167 | 0 |
| `test_latencies_come_from_the_injected_clock` | `test_latencies_come_from_the_injected_clock()` | L181 | 0 |
| `test_a_transient_error_is_retried_with_the_same_request_then_succeeds` | `test_a_transient_error_is_retried_with_the_same_request_then_succeeds(error)` | L202 | 0 |
| `test_retries_stop_after_two_and_the_last_error_is_raised` | `test_retries_stop_after_two_and_the_last_error_is_raised()` | L215 | 0 |
| `test_the_jitter_is_at_most_250_ms` | `test_the_jitter_is_at_most_250_ms()` | L226 | 0 |
| `test_other_provider_errors_are_terminal_and_never_retried` | `test_other_provider_errors_are_terminal_and_never_retried(error)` | L240 | 0 |
| `test_retry_after_is_bounded_to_ten_seconds_and_a_bad_value_falls_back` | `test_retry_after_is_bounded_to_ten_seconds_and_a_bad_value_falls_back(retry_after, expected)` | L251 | 0 |
| `test_a_missing_retry_after_attribute_means_normal_backoff` | `test_a_missing_retry_after_attribute_means_normal_backoff()` | L259 | 0 |
| `test_retry_after_longer_than_the_remaining_deadline_never_sleeps_past_it` | `test_retry_after_longer_than_the_remaining_deadline_never_sleeps_past_it()` | L269 | 0 |
| `test_backoff_is_capped_by_the_remaining_deadline` | `test_backoff_is_capped_by_the_remaining_deadline()` | L279 | 0 |
| `test_refusal_and_incomplete_are_terminal_and_never_repaired` | `test_refusal_and_incomplete_are_terminal_and_never_repaired(kind, category)` | L292 | 0 |
| `test_refusal_and_incomplete_in_the_repair_phase_are_terminal` | `test_refusal_and_incomplete_in_the_repair_phase_are_terminal(kind, category)` | L302 | 0 |
| `test_an_invalid_final_gets_exactly_one_corrective_request_without_tools` | `test_an_invalid_final_gets_exactly_one_corrective_request_without_tools(candidate, violation)` | L329 | 0 |
| `test_a_second_invalid_final_is_terminal_with_no_third_request` | `test_a_second_invalid_final_is_terminal_with_no_third_request(candidate, violation)` | L346 | 0 |
| `test_the_repaired_reply_is_checked_with_the_domain_rules_again` | `test_the_repaired_reply_is_checked_with_the_domain_rules_again()` | L354 | 0 |
| `test_tool_calls_in_the_repair_phase_are_rejected_without_dispatch` | `test_tool_calls_in_the_repair_phase_are_rejected_without_dispatch()` | L360 | 0 |
| `test_a_transient_error_during_the_repair_is_retried_with_the_same_corrective_request` | `test_a_transient_error_during_the_repair_is_retried_with_the_same_corrective_request()` | L368 | 0 |
| `test_usage_is_summed_over_every_response_including_tool_rounds_and_the_repair` | `test_usage_is_summed_over_every_response_including_tool_rounds_and_the_repair()` | L381 | 0 |
| `test_unknown_usage_stays_unknown_and_is_not_invented` | `test_unknown_usage_stays_unknown_and_is_not_invented()` | L388 | 0 |
| `test_a_response_without_usage_does_not_hide_the_known_counts_of_others` | `test_a_response_without_usage_does_not_hide_the_known_counts_of_others()` | L394 | 0 |
| `test_all_unknown_usage_is_unknown_not_zero` | `test_all_unknown_usage_is_unknown_not_zero()` | L400 | 0 |
| `test_tool_results_come_back_with_the_exact_call_ids_in_order` | `test_tool_results_come_back_with_the_exact_call_ids_in_order()` | L406 | 0 |
| `test_calls_in_a_batch_run_one_after_another_on_the_callers_thread` | `test_calls_in_a_batch_run_one_after_another_on_the_callers_thread()` | L427 | 0 |
| `test_six_tool_rounds_then_a_final_are_allowed` | `test_six_tool_rounds_then_a_final_are_allowed()` | L436 | 0 |
| `test_the_seventh_tool_round_is_rejected_before_any_handler_runs` | `test_the_seventh_tool_round_is_rejected_before_any_handler_runs()` | L444 | 0 |
| `test_twelve_calls_in_six_rounds_are_allowed` | `test_twelve_calls_in_six_rounds_are_allowed()` | L452 | 0 |
| `test_a_batch_over_the_remaining_call_budget_is_rejected_as_a_whole` | `test_a_batch_over_the_remaining_call_budget_is_rejected_as_a_whole()` | L458 | 0 |
| `test_a_single_batch_of_thirteen_runs_nothing` | `test_a_single_batch_of_thirteen_runs_nothing()` | L466 | 0 |
| `test_invalid_and_unknown_calls_spend_a_slot_and_return_a_safe_error_to_the_model` | `test_invalid_and_unknown_calls_spend_a_slot_and_return_a_safe_error_to_the_model()` | L474 | 0 |
| `test_the_loop_continues_after_an_unknown_tool_with_the_real_registry` | `test_the_loop_continues_after_an_unknown_tool_with_the_real_registry(tmp_path)` | L487 | 0 |
| `test_a_duplicate_call_id_with_other_arguments_is_a_protocol_error_before_any_dispatch` | `test_a_duplicate_call_id_with_other_arguments_is_a_protocol_error_before_any_dispatch()` | L509 | 0 |
| `test_a_repeated_call_id_with_the_same_arguments_returns_the_cached_result_and_spends_a_slot` | `test_a_repeated_call_id_with_the_same_arguments_returns_the_cached_result_and_spends_a_slot()` | L518 | 0 |
| `test_the_cached_result_of_a_repeated_call_is_the_first_one` | `test_the_cached_result_of_a_repeated_call_is_the_first_one()` | L526 | 0 |
| `test_a_transient_retry_never_dispatches_an_executed_tool_again` | `test_a_transient_retry_never_dispatches_an_executed_tool_again()` | L538 | 0 |
| `test_tool_results_up_to_65536_bytes_in_total_are_sent` | `test_tool_results_up_to_65536_bytes_in_total_are_sent()` | L549 | 0 |
| `test_the_operation_stops_when_not_even_the_minimal_envelope_fits_the_total` | `test_the_operation_stops_when_not_even_the_minimal_envelope_fits_the_total()` | L558 | 0 |
| `test_a_result_that_no_longer_fits_is_replaced_by_the_minimal_output_limit_envelope` | `test_a_result_that_no_longer_fits_is_replaced_by_the_minimal_output_limit_envelope()` | L568 | 0 |
| `test_one_result_over_16384_bytes_is_replaced_by_the_output_limit_envelope` | `test_one_result_over_16384_bytes_is_replaced_by_the_output_limit_envelope()` | L581 | 0 |
| `test_a_tool_that_takes_five_seconds_is_accepted` | `test_a_tool_that_takes_five_seconds_is_accepted()` | L592 | 0 |
| `test_a_tool_over_five_seconds_becomes_a_tool_timeout_and_the_loop_continues` | `test_a_tool_over_five_seconds_becomes_a_tool_timeout_and_the_loop_continues(outcome)` | L601 | 0 |
| `test_the_request_timeout_is_the_remaining_deadline_when_below_thirty_seconds` | `test_the_request_timeout_is_the_remaining_deadline_when_below_thirty_seconds()` | L610 | 0 |
| `test_no_request_starts_once_the_deadline_is_used_up` | `test_no_request_starts_once_the_deadline_is_used_up()` | L618 | 0 |
| `test_a_tool_round_answered_after_the_deadline_dispatches_nothing` | `test_a_tool_round_answered_after_the_deadline_dispatches_nothing()` | L626 | 0 |
| `test_no_further_tool_starts_after_the_deadline_passes_inside_a_batch` | `test_no_further_tool_starts_after_the_deadline_passes_inside_a_batch()` | L634 | 0 |
| `test_the_deadline_is_one_hundred_twenty_seconds_for_the_whole_operation` | `test_the_deadline_is_one_hundred_twenty_seconds_for_the_whole_operation()` | L642 | 0 |
| `test_two_transient_retries_are_shared_by_the_whole_operation` | `test_two_transient_retries_are_shared_by_the_whole_operation()` | L654 | 0 |
| `test_the_backoff_of_the_second_retry_is_two_seconds_even_across_phases` | `test_the_backoff_of_the_second_retry_is_two_seconds_even_across_phases()` | L663 | 0 |
| `test_the_largest_possible_operation_makes_exactly_ten_http_attempts` | `test_the_largest_possible_operation_makes_exactly_ten_http_attempts()` | L672 | 0 |
| `test_error_text_never_carries_arguments_candidates_or_paths` | `test_error_text_never_carries_arguments_candidates_or_paths(script)` | L692 | 0 |
| `Clock.__init__` | `__init__(self, start)` | L44 | 23 |
| `Clock.__call__` | `__call__(self)` | L47 | 1 |
| `Clock.advance` | `advance(self, seconds)` | L50 | 5 |
| `RecordingAdapter.__init__` | `__init__(self, script, clock, durations)` | L57 | 22 |
| `RecordingAdapter.complete` | `complete(self, messages, response_schema, tools, timeout)` | L62 | 89 |
| `Tools.__init__` | `__init__(self, clock, result, cost)` | L84 | 23 |
| `Tools.__call__` | `__call__(self, name, arguments)` | L88 | 1 |
| `Run.__init__` | `__init__(self, script)` | L99 | 23 |
| `Run.sleep` | `sleep(self, seconds)` | L106 | 2 |
| `Run.go` | `go(self)` | L110 | 30 |

### Types & Interfaces
- `type_alias FINAL` (L31)
- `type_alias EXPECTED_REPLY` (L32)
- `type_alias LEAK` (L33)
- `type_alias DIAGNOSTIC_KEYS` (L34)
- `type_alias FAIL_ENVELOPE` (L37)
- `type_alias TIMEOUT_ENVELOPE` (L39)
- `type_alias INVALID` (L312)

## [`tests/test_llm_properties.py`](../tests/test_llm_properties.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_reply_round_trip_preserves_nested_json_and_token_usage` | `test_reply_round_trip_preserves_nested_json_and_token_usage(output, incoming, outgoing, fenced)` | L28 | 0 |
| `test_reply_rejects_every_non_object_json_result` | `test_reply_rejects_every_non_object_json_result(output)` | L40 | 0 |
| `test_context_preserves_stage_data_without_mutating_input` | `test_context_preserves_stage_data_without_mutating_input(values, diff)` | L47 | 0 |
| `test_diff_fence_cannot_be_closed_by_its_contents` | `test_diff_fence_cannot_be_closed_by_its_contents(text, ticks)` | L62 | 0 |
| `test_diff_truncation_has_an_exact_limit` | `test_diff_truncation_has_an_exact_limit(extra)` | L72 | 0 |
| `test_command_preserves_arguments_and_restrictions` | `test_command_preserves_arguments_and_restrictions(prompt, output, allowed, model)` | L85 | 0 |

## [`tests/test_llm_retry_after.py`](../tests/test_llm_retry_after.py)

### Classes
- **`class Transport`** (L33)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `failure_of` | `failure_of(make, headers, status)` | L47 | 2 |
| `test_the_driver_exposes_retry_after_as_whole_seconds_or_none` | `test_the_driver_exposes_retry_after_as_whole_seconds_or_none(name, make, ok, header, expected)` | L59 | 0 |
| `test_retry_after_is_kept_for_other_transient_statuses` | `test_retry_after_is_kept_for_other_transient_statuses(name, make, ok, status)` | L69 | 0 |
| `test_a_transport_failure_has_no_retry_after` | `test_a_transport_failure_has_no_retry_after(name, make, ok)` | L76 | 0 |
| `run` | `run(adapter, sleeps)` | L85 | 298 |
| `test_a_429_with_retry_after_is_waited_out_and_the_same_request_is_sent_again` | `test_a_429_with_retry_after_is_waited_out_and_the_same_request_is_sent_again(name, make, ok)` | L100 | 0 |
| `test_an_invalid_retry_after_uses_the_normal_backoff` | `test_an_invalid_retry_after_uses_the_normal_backoff(name, make, ok)` | L114 | 0 |
| `test_terminal_statuses_make_one_transport_call` | `test_terminal_statuses_make_one_transport_call(name, make, ok, status)` | L125 | 0 |
| `test_a_wire_answer_over_one_mib_is_terminal_and_not_retried` | `test_a_wire_answer_over_one_mib_is_terminal_and_not_retried(name, make, ok)` | L136 | 0 |
| `test_the_fake_adapter_can_carry_retry_after_too` | `test_the_fake_adapter_can_carry_retry_after_too()` | L147 | 0 |
| `Transport.__init__` | `__init__(self)` | L34 | 23 |
| `Transport.__call__` | `__call__(self, url, headers, body, timeout)` | L37 | 1 |

### Types & Interfaces
- `type_alias LEAK` (L20)
- `type_alias FINAL` (L21)
- `type_alias MIB` (L22)
- `type_alias OPENAI_OK` (L23)
- `type_alias ANTHROPIC_OK` (L26)
- `type_alias DRIVERS` (L29)

## [`tests/test_llm_session.py`](../tests/test_llm_session.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project` | `project(tmp_path, monkeypatch)` | L16 | 43 |
| `prepare` | `prepare(role, stage, project, tmp_path)` | L30 | 11 |
| `test_prepared_context_is_global_project_role_then_stage_in_that_order` | `test_prepared_context_is_global_project_role_then_stage_in_that_order(project, tmp_path)` | L38 | 0 |
| `test_every_role_gets_its_own_prompt_and_stage_in_order` | `test_every_role_gets_its_own_prompt_and_stage_in_order(project, tmp_path, role, stage, template)` | L55 | 0 |
| `test_developer_workspace_has_no_tests_or_git_history_and_points_context_at_it` | `test_developer_workspace_has_no_tests_or_git_history_and_points_context_at_it(project, tmp_path)` | L70 | 0 |
| `test_non_developer_roles_work_in_the_project_itself` | `test_non_developer_roles_work_in_the_project_itself(project, tmp_path)` | L83 | 0 |
| `test_copy_back_applies_allowed_changes_and_rejects_the_rest` | `test_copy_back_applies_allowed_changes_and_rejects_the_rest(project, tmp_path)` | L92 | 0 |
| `test_prepare_needs_no_claude_binary` | `test_prepare_needs_no_claude_binary(project, tmp_path, monkeypatch)` | L120 | 0 |
| `test_session_module_does_not_import_the_claude_driver` | `test_session_module_does_not_import_the_claude_driver()` | L131 | 0 |
| `test_claude_agent_launches_what_prepare_returned` | `test_claude_agent_launches_what_prepare_returned(project, tmp_path, monkeypatch, role, stage)` | L138 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L10)
- `type_alias PROMPT` (L11)

## [`tests/test_llm_transport.py`](../tests/test_llm_transport.py)

### Classes
- **`class FakeResponse`** (L38)
- **`class Net`** (L61)
  *Replaces http.client.HTTPSConnection: records every connection, performs none.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `send` | `send(transport, url, body, headers, timeout)` | L92 | 23 |
| `lowered` | `lowered(headers)` | L97 | 3 |
| `test_an_openai_call_goes_to_the_fixed_host_with_the_bearer_key_and_the_timeout` | `test_an_openai_call_goes_to_the_fixed_host_with_the_bearer_key_and_the_timeout(monkeypatch)` | L101 | 0 |
| `test_an_anthropic_call_goes_to_its_host_with_the_x_api_key_header` | `test_an_anthropic_call_goes_to_its_host_with_the_x_api_key_header(monkeypatch)` | L117 | 0 |
| `test_each_provider_uses_only_its_own_key` | `test_each_provider_uses_only_its_own_key(monkeypatch)` | L132 | 0 |
| `test_any_other_url_is_refused_before_connecting_and_is_not_echoed` | `test_any_other_url_is_refused_before_connecting_and_is_not_echoed(monkeypatch, provider, url)` | L161 | 0 |
| `test_a_missing_or_blank_key_is_an_auth_error_before_any_connection` | `test_a_missing_or_blank_key_is_an_auth_error_before_any_connection(monkeypatch, env)` | L175 | 0 |
| `test_a_header_unsafe_key_is_an_auth_error_before_any_connection` | `test_a_header_unsafe_key_is_an_auth_error_before_any_connection(monkeypatch, provider, variable, key)` | L189 | 0 |
| `test_any_other_provider_is_a_policy_error` | `test_any_other_provider_is_a_policy_error(provider)` | L201 | 0 |
| `test_the_key_is_not_in_the_transport_repr_or_its_attributes` | `test_the_key_is_not_in_the_transport_repr_or_its_attributes()` | L209 | 0 |
| `test_a_base_url_setting_in_the_env_does_not_move_the_host` | `test_a_base_url_setting_in_the_env_does_not_move_the_host(monkeypatch)` | L216 | 0 |
| `test_a_redirect_is_returned_not_followed` | `test_a_redirect_is_returned_not_followed(monkeypatch, status)` | L226 | 0 |
| `test_an_error_status_is_returned_with_its_headers_for_the_wire_to_classify` | `test_an_error_status_is_returned_with_its_headers_for_the_wire_to_classify(monkeypatch)` | L235 | 0 |
| `test_the_answer_is_read_up_to_one_mib_plus_one_byte_and_no_further` | `test_the_answer_is_read_up_to_one_mib_plus_one_byte_and_no_further(monkeypatch)` | L241 | 0 |
| `test_an_answer_of_exactly_one_mib_is_returned_whole` | `test_an_answer_of_exactly_one_mib_is_returned_whole(monkeypatch)` | L251 | 0 |
| `test_a_connection_failure_is_an_oserror_without_text_or_cause` | `test_a_connection_failure_is_an_oserror_without_text_or_cause(monkeypatch, failure)` | L262 | 0 |
| `test_a_failure_while_reading_the_answer_is_also_an_oserror_without_the_key` | `test_a_failure_while_reading_the_answer_is_also_an_oserror_without_the_key(monkeypatch)` | L272 | 0 |
| `test_the_module_uses_only_the_standard_library_and_no_shell` | `test_the_module_uses_only_the_standard_library_and_no_shell()` | L287 | 0 |
| `FakeResponse.__init__` | `__init__(self, status, headers, body)` | L39 | 23 |
| `FakeResponse.headers` | `headers(self)` | L44 | 0 |
| `FakeResponse.getheaders` | `getheaders(self)` | L47 | 1 |
| `FakeResponse.getheader` | `getheader(self, name, default)` | L50 | 0 |
| `FakeResponse.read` | `read(self, amt)` | L53 | 107 |
| `Net.__init__` | `__init__(self, monkeypatch, response, error)` | L64 | 23 |

### Types & Interfaces
- `type_alias OPENAI_URL` (L30)
- `type_alias ANTHROPIC_URL` (L31)
- `type_alias KEY` (L32)
- `type_alias ENV` (L33)
- `type_alias MAX_WIRE` (L34)
- `type_alias ROOT` (L35)

## [`tests/test_llm_transport_timeout.py`](../tests/test_llm_transport_timeout.py)

### Classes
- **`class Server`** (L39)
  *Loopback HTTP server: counts connections, reads the request head, then behaves.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `certificate` | `certificate(tmp_path_factory)` | L108 | 0 |
| `serve` | `serve(monkeypatch, request)` | L123 | 6 |
| `send` | `send(timeout)` | L152 | 23 |
| `failed_within` | `failed_within(timeout, bound)` | L157 | 3 |
| `test_a_stalled_server_fails_the_transport_after_its_timeout` | `test_a_stalled_server_fails_the_transport_after_its_timeout(serve, tls)` | L169 | 0 |
| `test_a_trickling_answer_is_cut_at_the_whole_request_timeout` | `test_a_trickling_answer_is_cut_at_the_whole_request_timeout(serve, behavior, tls)` | L180 | 0 |
| `test_a_connect_slower_than_the_timeout_still_ends_the_request_at_the_timeout` | `test_a_connect_slower_than_the_timeout_still_ends_the_request_at_the_timeout(serve, monkeypatch, tls)` | L190 | 0 |
| `project` | `project(tmp_path, monkeypatch)` | L215 | 43 |
| `review` | `review(project)` | L227 | 3 |
| `test_near_the_deadline_the_request_timeout_is_the_remainder_and_ends_in_deadline` | `test_near_the_deadline_the_request_timeout_is_the_remainder_and_ends_in_deadline(serve, project)` | L237 | 0 |
| `test_a_real_timeout_is_retried_twice_with_backoff_then_is_unavailable` | `test_a_real_timeout_is_retried_twice_with_backoff_then_is_unavailable(serve, project, monkeypatch)` | L260 | 0 |
| `Server.__init__` | `__init__(self, behavior, tls)` | L42 | 23 |
| `Server.accept` | `accept(self)` | L53 | 2 |
| `Server.handle` | `handle(self, client)` | L64 | 12 |
| `Server.close` | `close(self)` | L100 | 45 |

### Types & Interfaces
- `type_alias URL` (L29)
- `type_alias KEY` (L30)
- `type_alias ENV` (L31)
- `type_alias HOLD` (L32)
- `type_alias TICK` (L33)
- `type_alias HTTPS` (L34)
- `type_alias HEAD` (L35)

## [`tests/test_log_security.py`](../tests/test_log_security.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_cli_keeps_arbitrary_confidential_text_out_of_logs` | `test_cli_keeps_arbitrary_confidential_text_out_of_logs(tmp_path, monkeypatch, capsys, logs_dir)` | L24 | 0 |
| `test_failed_cli_command_omits_command_output_and_exception_contents` | `test_failed_cli_command_omits_command_output_and_exception_contents(tmp_path, monkeypatch, capsys, logs_dir)` | L38 | 0 |
| `test_cli_error_keeps_layered_source_locations_without_confidential_details` | `test_cli_error_keeps_layered_source_locations_without_confidential_details(tmp_path, monkeypatch, capsys, logs_dir)` | L59 | 0 |
| `test_mcp_keeps_failure_details_out_of_logs` | `test_mcp_keeps_failure_details_out_of_logs(env, request, logs_dir)` | L76 | 0 |
| `test_cli_log_files_are_private_including_existing_files` | `test_cli_log_files_are_private_including_existing_files(tmp_path, monkeypatch, logs_dir)` | L87 | 0 |
| `test_successful_cli_secures_existing_error_log_without_creating_one` | `test_successful_cli_secures_existing_error_log_without_creating_one(tmp_path, monkeypatch, logs_dir)` | L100 | 0 |
| `test_cli_refuses_log_symlinks_without_disclosing_paths` | `test_cli_refuses_log_symlinks_without_disclosing_paths(tmp_path, monkeypatch, capsys, logs_dir)` | L112 | 0 |
| `test_cli_process_failure_has_no_raw_traceback` | `test_cli_process_failure_has_no_raw_traceback(tmp_path, logs_dir)` | L124 | 0 |
| `test_mcp_error_keeps_confidential_paths_out_of_stderr` | `test_mcp_error_keeps_confidential_paths_out_of_stderr(env, request, tmp_path, logs_dir)` | L135 | 0 |
| `test_cli_agent_responses_stay_out_of_logs` | `test_cli_agent_responses_stay_out_of_logs(valid, tmp_path, monkeypatch, capsys, logs_dir)` | L151 | 0 |
| `test_a_mutant_with_a_secret_in_its_name_diff_and_path_stays_out_of_logs` | `test_a_mutant_with_a_secret_in_its_name_diff_and_path_stays_out_of_logs(tmp_path, monkeypatch, capsys, logs_dir)` | L185 | 0 |
| `test_failed_claude_call_keeps_its_output_out_of_logs_and_messages` | `test_failed_claude_call_keeps_its_output_out_of_logs_and_messages(stdout, pauses, tmp_path, monkeypatch, capsys, logs_dir)` | L212 | 0 |
| `test_usage_fields_of_a_log_event_take_numbers_only_and_nothing_else_from_the_client` | `test_usage_fields_of_a_log_event_take_numbers_only_and_nothing_else_from_the_client(logs_dir)` | L238 | 0 |
| `test_a_usage_block_with_free_text_from_the_client_stays_out_of_the_logs` | `test_a_usage_block_with_free_text_from_the_client_stays_out_of_the_logs(tmp_path, monkeypatch, logs_dir)` | L255 | 0 |

## [`tests/test_make_tests.py`](../tests/test_make_tests.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run` | `run(tmp_path)` | L13 | 298 |
| `make_project` | `make_project(tmp_path, test_source)` | L23 | 113 |
| `test_reset_prints_budget` | `test_reset_prints_budget(tmp_path)` | L34 | 0 |
| `test_no_budget_is_refused` | `test_no_budget_is_refused(tmp_path)` | L41 | 0 |
| `test_passing_project_reports_and_decrements` | `test_passing_project_reports_and_decrements(tmp_path)` | L48 | 0 |
| `test_failure_reports_case_and_message_without_source` | `test_failure_reports_case_and_message_without_source(tmp_path)` | L65 | 0 |
| `test_only_five_failures_listed` | `test_only_five_failures_listed(tmp_path)` | L79 | 0 |
| `test_long_message_truncated_to_first_line_300_chars` | `test_long_message_truncated_to_first_line_300_chars(tmp_path)` | L88 | 0 |
| `test_exhausted_budget_refuses_next_call` | `test_exhausted_budget_refuses_next_call(tmp_path)` | L97 | 0 |
| `test_import_error_sets_short_error` | `test_import_error_sets_short_error(tmp_path)` | L106 | 0 |
| `test_no_tests_collected_sets_error` | `test_no_tests_collected_sets_error(tmp_path)` | L118 | 0 |
| `test_original_project_unchanged` | `test_original_project_unchanged(tmp_path)` | L126 | 0 |
| `test_full_lists_the_cases_and_keeps_budget` | `test_full_lists_the_cases_and_keeps_budget(tmp_path)` | L134 | 0 |
| `test_timeout_reports_error` | `test_timeout_reports_error(tmp_path, monkeypatch, capsys)` | L144 | 0 |
| `test_reset_records_active_project` | `test_reset_records_active_project(tmp_path)` | L155 | 0 |
| `test_zero_testcases_with_exit_0_is_error` | `test_zero_testcases_with_exit_0_is_error(tmp_path)` | L162 | 0 |
| `test_nonzero_exit_without_failures_is_error` | `test_nonzero_exit_without_failures_is_error(tmp_path)` | L171 | 0 |
| `test_full_names_passing_tests` | `test_full_names_passing_tests(tmp_path)` | L183 | 0 |

### Types & Interfaces
- `type_alias PASSING` (L31)
- `type_alias FAILING` (L58)

## [`tests/test_make_tests_container.py`](../tests/test_make_tests_container.py)

### Classes
- **`class Recorder`** (L28)
  *Takes the place of container.run_container: notes what it got, writes a canned report.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `tree` | `tree(folder)` | L22 | 5 |
| `recorder` | `recorder(monkeypatch)` | L46 | 0 |
| `runs_dir` | `runs_dir(tmp_path, monkeypatch)` | L53 | 8 |
| `make_project` | `make_project(tmp_path)` | L57 | 113 |
| `test_developer_run_gives_the_container_the_code_and_the_tests_apart` | `test_developer_run_gives_the_container_the_code_and_the_tests_apart(tmp_path, recorder, capsys)` | L65 | 0 |
| `test_git_environments_caches_and_symlinks_are_not_copied` | `test_git_environments_caches_and_symlinks_are_not_copied(tmp_path, recorder, capsys)` | L78 | 0 |
| `test_pytest_settings_come_from_the_factory_not_the_project` | `test_pytest_settings_come_from_the_factory_not_the_project(tmp_path, recorder)` | L97 | 0 |
| `test_the_test_image_of_the_project_is_the_one_checked_and_used` | `test_the_test_image_of_the_project_is_the_one_checked_and_used(tmp_path, recorder, monkeypatch)` | L105 | 0 |
| `test_without_the_image_the_error_propagates_and_no_run_is_spent` | `test_without_the_image_the_error_propagates_and_no_run_is_spent(tmp_path, recorder, monkeypatch)` | L116 | 0 |
| `test_a_sandbox_error_during_the_run_spends_no_run_either` | `test_a_sandbox_error_during_the_run_spends_no_run_either(tmp_path, monkeypatch)` | L129 | 0 |
| `test_a_missing_or_corrupt_report_is_a_failed_run_that_spends_a_run` | `test_a_missing_or_corrupt_report_is_a_failed_run_that_spends_a_run(tmp_path, monkeypatch, capsys)` | L140 | 0 |
| `test_a_timeout_is_a_failed_run_with_a_clear_message` | `test_a_timeout_is_a_failed_run_with_a_clear_message(tmp_path, monkeypatch, capsys)` | L151 | 0 |
| `test_full_lists_every_case_from_the_report_and_returns_the_pytest_exit_code` | `test_full_lists_every_case_from_the_report_and_returns_the_pytest_exit_code(tmp_path, monkeypatch, capsys)` | L167 | 0 |
| `test_full_does_not_use_up_the_runs` | `test_full_does_not_use_up_the_runs(tmp_path, recorder)` | L179 | 0 |
| `test_full_says_why_when_there_is_no_result` | `test_full_says_why_when_there_is_no_result(tmp_path, monkeypatch, capsys)` | L186 | 0 |
| `test_full_shows_the_first_stderr_line_when_there_is_no_report` | `test_full_shows_the_first_stderr_line_when_there_is_no_report(tmp_path, monkeypatch, capsys)` | L193 | 0 |
| `test_the_developer_never_sees_the_stderr_line` | `test_the_developer_never_sees_the_stderr_line(tmp_path, monkeypatch, capsys)` | L204 | 0 |
| `test_run_as_a_script_a_missing_image_is_a_message_not_a_traceback` | `test_run_as_a_script_a_missing_image_is_a_message_not_a_traceback(tmp_path)` | L213 | 0 |
| `test_the_ports_run_the_tests_in_the_container_without_spending_the_budget` | `test_the_ports_run_the_tests_in_the_container_without_spending_the_budget(tmp_path, monkeypatch)` | L232 | 0 |
| `test_the_ports_let_a_sandbox_error_through` | `test_the_ports_let_a_sandbox_error_through(tmp_path, monkeypatch)` | L246 | 0 |
| `test_the_ports_check_docker_and_then_the_image_of_the_project` | `test_the_ports_check_docker_and_then_the_image_of_the_project(tmp_path, monkeypatch)` | L258 | 0 |
| `test_the_ports_do_not_look_for_the_image_when_docker_is_down` | `test_the_ports_do_not_look_for_the_image_when_docker_is_down(tmp_path, monkeypatch)` | L269 | 0 |
| `Recorder.__init__` | `__init__(self, junit, returncode, timed_out, detail)` | L31 | 23 |
| `Recorder.__call__` | `__call__(self, image, app, tests, out, cmd, timeout)` | L36 | 1 |

### Types & Interfaces
- `type_alias SCRIPT` (L18)
- `type_alias TWO_PASSED` (L19)
- `type_alias FULL` (L161)
- `type_alias FAILING` (L228)

## [`tests/test_make_tests_server.py`](../tests/test_make_tests_server.py)

### Classes
- **`class SimpleEnv`** (L56)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_dirs` | `make_dirs(tmp_path)` | L34 | 4 |
| `env` | `env(tmp_path, monkeypatch)` | L46 | 0 |
| `call` | `call()` | L61 | 188 |
| `test_report_is_short_and_has_no_test_source` | `test_report_is_short_and_has_no_test_source(env)` | L65 | 0 |
| `test_workspace_is_not_given_the_tests` | `test_workspace_is_not_given_the_tests(env)` | L75 | 0 |
| `test_workspace_edits_are_what_runs` | `test_workspace_edits_are_what_runs(env)` | L81 | 0 |
| `test_runs_are_counted_and_exhausted` | `test_runs_are_counted_and_exhausted(env, monkeypatch)` | L88 | 0 |
| `test_tool_has_no_parameters` | `test_tool_has_no_parameters()` | L97 | 0 |
| `rpc` | `rpc(proc, message)` | L102 | 19 |
| `server` | `server(env)` | L109 | 0 |
| `call_tool` | `call_tool(proc)` | L129 | 6 |
| `test_stdio_protocol_smoke` | `test_stdio_protocol_smoke(server, logs_dir)` | L134 | 0 |
| `test_a_failing_tool_call_is_logged_with_its_traceback` | `test_a_failing_tool_call_is_logged_with_its_traceback(env, server, logs_dir)` | L149 | 0 |
| `test_a_failure_without_the_env_keeps_its_error` | `test_a_failure_without_the_env_keeps_its_error(env, monkeypatch, logs_dir)` | L157 | 0 |
| `test_server_answers_when_logs_cannot_be_written` | `test_server_answers_when_logs_cannot_be_written(env, tmp_path, monkeypatch, request)` | L164 | 0 |
| `resolved_packages` | `resolved_packages(args, cwd)` | L171 | 1 |
| `test_a_project_with_its_own_layer_folders_cannot_shadow_the_factorys` | `test_a_project_with_its_own_layer_folders_cannot_shadow_the_factorys(tmp_path)` | L181 | 0 |
| `test_the_server_command_does_not_run_an_orchestrator_folder_planted_in_the_project` | `test_the_server_command_does_not_run_an_orchestrator_folder_planted_in_the_project(tmp_path)` | L195 | 0 |
| `SimpleEnv.__init__` | `__init__(self, project, workspace, runs)` | L57 | 23 |

### Types & Interfaces
- `type_alias ROOT` (L14)
- `type_alias TESTS_DIR` (L15)
- `type_alias FAKE_CONTAINER` (L17)
- `type_alias MARKER` (L19)
- `type_alias TESTS` (L20)

## [`tests/test_make_tests_server_container.py`](../tests/test_make_tests_server_container.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_the_container_gets_the_workspace_code_and_the_tests_of_the_project` | `test_the_container_gets_the_workspace_code_and_the_tests_of_the_project(env, recorder)` | L15 | 0 |
| `test_the_image_of_the_project_is_checked_first` | `test_the_image_of_the_project_is_checked_first(env, recorder, monkeypatch)` | L26 | 0 |
| `test_without_docker_the_tool_fails_and_the_run_is_not_spent` | `test_without_docker_the_tool_fails_and_the_run_is_not_spent(env, recorder, monkeypatch, broken)` | L36 | 0 |
| `test_an_unusable_report_is_a_failed_run_that_spends_a_run` | `test_an_unusable_report_is_a_failed_run_that_spends_a_run(env, monkeypatch)` | L45 | 0 |
| `test_a_timeout_is_a_failed_run_that_spends_a_run` | `test_a_timeout_is_a_failed_run_that_spends_a_run(env, monkeypatch)` | L52 | 0 |
| `test_symlinks_and_environments_of_the_workspace_are_not_copied` | `test_symlinks_and_environments_of_the_workspace_are_not_copied(env, recorder, tmp_path)` | L58 | 0 |

## [`tests/test_mutation_in_container.py`](../tests/test_mutation_in_container.py)

### Classes
- **`class FakeMutmut`** (L17)
- **`class LongShow`** (L98)
  *`mutmut show` of a long function whose change is far below the head.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `folders` | `folders(tmp_path)` | L38 | 15 |
| `test_mutmut_runs_on_a_copy_of_code_and_tests_and_the_report_goes_to_out` | `test_mutmut_runs_on_a_copy_of_code_and_tests_and_the_report_goes_to_out(tmp_path)` | L48 | 0 |
| `test_a_run_with_nothing_to_mutate_is_flagged_and_needs_no_stats` | `test_a_run_with_nothing_to_mutate_is_flagged_and_needs_no_stats(tmp_path)` | L62 | 0 |
| `test_only_survivors_are_reported_with_their_diffs` | `test_only_survivors_are_reported_with_their_diffs(tmp_path)` | L72 | 0 |
| `test_the_report_stays_small_however_many_survive` | `test_the_report_stays_small_however_many_survive(tmp_path, monkeypatch)` | L86 | 0 |
| `test_a_long_diff_is_cut_around_the_change_not_at_its_head` | `test_a_long_diff_is_cut_around_the_change_not_at_its_head(tmp_path)` | L115 | 0 |
| `test_crashed_mutants_are_survivors_and_killed_ones_are_not` | `test_crashed_mutants_are_survivors_and_killed_ones_are_not(tmp_path)` | L127 | 0 |
| `test_unreadable_stats_are_reported_as_missing` | `test_unreadable_stats_are_reported_as_missing(tmp_path)` | L139 | 0 |
| `test_mutmut_gets_a_writable_home_and_no_stdin` | `test_mutmut_gets_a_writable_home_and_no_stdin(tmp_path)` | L153 | 0 |
| `FakeMutmut.__init__` | `__init__(self, stats, results, run_code, run_output)` | L18 | 23 |
| `FakeMutmut.__call__` | `__call__(self, argv, cwd)` | L23 | 1 |
| `FakeMutmut.of` | `of(self, sub)` | L34 | 2 |
| `LongShow.__init__` | `__init__(self)` | L101 | 22 |
| `LongShow.__call__` | `__call__(self, argv, cwd)` | L106 | 0 |

### Types & Interfaces
- `type_alias STATS` (L10)
- `type_alias RESULTS` (L12)

## [`tests/test_offline_guards.py`](../tests/test_offline_guards.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `blocked` | `blocked(call)` | L61 | 27 |
| `allowed` | `allowed(call)` | L68 | 8 |
| `fake_program` | `fake_program(directory, name, marker)` | L74 | 3 |
| `test_the_guard_is_installed_for_every_test_without_asking` | `test_the_guard_is_installed_for_every_test_without_asking(tmp_path, monkeypatch)` | L85 | 0 |
| `test_model_credential_variables_are_removed_from_the_environment` | `test_model_credential_variables_are_removed_from_the_environment(name)` | L97 | 0 |
| `test_the_fixture_fails_a_test_that_swallows_the_violation` | `test_the_fixture_fails_a_test_that_swallows_the_violation(tmp_path)` | L102 | 0 |
| `test_the_fixture_lets_a_clean_test_with_controlled_subprocess_and_loopback_pass` | `test_the_fixture_lets_a_clean_test_with_controlled_subprocess_and_loopback_pass(tmp_path)` | L143 | 0 |
| `test_a_real_model_cli_or_keychain_process_is_blocked` | `test_a_real_model_cli_or_keychain_process_is_blocked(argv)` | L182 | 0 |
| `test_controlled_programs_and_git_are_allowed` | `test_controlled_programs_and_git_are_allowed(argv)` | L191 | 0 |
| `test_popen_is_patched_so_a_real_claude_never_starts` | `test_popen_is_patched_so_a_real_claude_never_starts(tmp_path, monkeypatch)` | L195 | 0 |
| `test_git_and_the_interpreter_still_run_for_real` | `test_git_and_the_interpreter_still_run_for_real(tmp_path)` | L208 | 0 |
| `test_reading_a_model_credential_store_is_blocked_even_when_the_file_is_missing` | `test_reading_a_model_credential_store_is_blocked_even_when_the_file_is_missing(relative)` | L227 | 0 |
| `test_a_symlink_to_a_credential_store_is_blocked` | `test_a_symlink_to_a_credential_store_is_blocked(tmp_path)` | L238 | 0 |
| `test_the_same_names_inside_a_tests_own_directory_are_allowed` | `test_the_same_names_inside_a_tests_own_directory_are_allowed(tmp_path, relative)` | L248 | 0 |
| `test_ordinary_files_stay_readable` | `test_ordinary_files_stay_readable(tmp_path)` | L257 | 0 |
| `test_an_outgoing_address_is_blocked` | `test_an_outgoing_address_is_blocked(address)` | L271 | 0 |
| `test_loopback_and_unix_sockets_are_allowed` | `test_loopback_and_unix_sockets_are_allowed(address)` | L277 | 0 |
| `test_connect_connect_ex_and_dns_are_patched` | `test_connect_connect_ex_and_dns_are_patched()` | L281 | 0 |
| `test_http_client_and_urllib_cannot_reach_a_provider` | `test_http_client_and_urllib_cannot_reach_a_provider()` | L289 | 0 |
| `test_a_loopback_server_and_a_socketpair_still_work` | `test_a_loopback_server_and_a_socketpair_still_work()` | L297 | 0 |
| `wire` | `wire(monkeypatch)` | L316 | 14 |
| `test_self_test_profile_local_ports_and_the_api_loop_work_with_no_key_and_no_credentials` | `test_self_test_profile_local_ports_and_the_api_loop_work_with_no_key_and_no_credentials(tmp_path, monkeypatch, wire, provider)` | L344 | 0 |
| `test_a_real_transport_without_a_key_fails_closed_before_any_connection` | `test_a_real_transport_without_a_key_fails_closed_before_any_connection(tmp_path)` | L374 | 0 |
| `test_a_fake_adapter_through_the_real_agent_needs_nothing_from_the_machine` | `test_a_fake_adapter_through_the_real_agent_needs_nothing_from_the_machine(tmp_path, monkeypatch)` | L386 | 0 |

### Types & Interfaces
- `type_alias NOW` (L56)
- `type_alias TESTS` (L57)
- `type_alias PYTHONPATH` (L58)
- `type_alias HOME` (L220)
- `type_alias STORES` (L221)

## [`tests/test_orchestrator_cli.py`](../tests/test_orchestrator_cli.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `call` | `call(capsys)` | L17 | 188 |
| `test_cli_start_resume_status` | `test_cli_start_resume_status(tmp_path, monkeypatch, capsys)` | L22 | 0 |
| `test_status_of_an_unknown_thread_says_not_found` | `test_status_of_an_unknown_thread_says_not_found(tmp_path, monkeypatch, capsys)` | L42 | 0 |
| `test_status_of_a_thread_whose_first_step_failed` | `test_status_of_a_thread_whose_first_step_failed(tmp_path, monkeypatch, capsys)` | L50 | 0 |
| `test_cli_answer` | `test_cli_answer(tmp_path, monkeypatch, capsys)` | L64 | 0 |
| `refused` | `refused(capsys, ports, thread, words, message)` | L73 | 17 |
| `start` | `start(capsys, monkeypatch, tmp_path, ports)` | L85 | 94 |
| `test_resume_refuses_a_word_the_gate_does_not_take` | `test_resume_refuses_a_word_the_gate_does_not_take(tmp_path, monkeypatch, capsys, words, message)` | L96 | 0 |
| `test_resume_at_questions_takes_only_answer` | `test_resume_at_questions_takes_only_answer(tmp_path, monkeypatch, capsys, words)` | L106 | 0 |
| `test_resume_without_answer_text_is_refused` | `test_resume_without_answer_text_is_refused(tmp_path, monkeypatch, capsys)` | L114 | 0 |
| `to_merge` | `to_merge(capsys, monkeypatch, tmp_path, ports)` | L120 | 4 |
| `test_resume_at_merge_refuses_an_answer` | `test_resume_at_merge_refuses_an_answer(tmp_path, monkeypatch, capsys)` | L129 | 0 |
| `test_resume_rework_at_merge_sends_the_remarks_to_the_developer` | `test_resume_rework_at_merge_sends_the_remarks_to_the_developer(tmp_path, monkeypatch, capsys)` | L137 | 0 |
| `test_the_reply_after_a_failed_merge_check_is_the_one_applied` | `test_the_reply_after_a_failed_merge_check_is_the_one_applied(tmp_path, monkeypatch, capsys, failed, then, gate)` | L150 | 0 |
| `test_the_merge_gate_still_waits_after_repeated_failures` | `test_the_merge_gate_still_waits_after_repeated_failures(tmp_path, monkeypatch, capsys, commands)` | L172 | 0 |
| `test_resume_after_a_failed_step_without_a_gate_still_asks_for_retry` | `test_resume_after_a_failed_step_without_a_gate_still_asks_for_retry(tmp_path, monkeypatch, capsys)` | L192 | 0 |
| `test_resume_refuses_extra_words_and_a_blank_answer` | `test_resume_refuses_extra_words_and_a_blank_answer(tmp_path, monkeypatch, capsys, asked, words)` | L217 | 0 |
| `test_resume_rework_keeps_every_comment_word` | `test_resume_rework_keeps_every_comment_word(tmp_path, monkeypatch, capsys)` | L225 | 0 |
| `test_resume_rework_needs_no_comment` | `test_resume_rework_needs_no_comment(tmp_path, monkeypatch, capsys)` | L232 | 0 |
| `test_claude_command_is_restricted` | `test_claude_command_is_restricted(tmp_path)` | L239 | 0 |
| `test_anything_but_usage_is_rejected_before_any_file` | `test_anything_but_usage_is_rejected_before_any_file(tmp_path, monkeypatch, capsys, argv)` | L277 | 0 |
| `test_the_process_arguments_are_checked_too` | `test_the_process_arguments_are_checked_too(tmp_path, monkeypatch, capsys)` | L287 | 0 |
| `test_start_forms_are_accepted` | `test_start_forms_are_accepted(tmp_path, monkeypatch, capsys, argv)` | L299 | 0 |
| `test_status_forms_reach_the_thread` | `test_status_forms_reach_the_thread(tmp_path, monkeypatch, capsys, thread)` | L308 | 0 |
| `test_resume_and_retry_forms_reach_the_thread` | `test_resume_and_retry_forms_reach_the_thread(tmp_path, monkeypatch, capsys, argv)` | L324 | 0 |
| `sqlite_connections` | `sqlite_connections(monkeypatch)` | L332 | 0 |
| `test_cli_closes_sqlite_after_each_command` | `test_cli_closes_sqlite_after_each_command(tmp_path, monkeypatch, sqlite_connections, argv, code)` | L350 | 0 |
| `test_cli_closes_sqlite_when_an_agent_fails` | `test_cli_closes_sqlite_when_an_agent_fails(tmp_path, monkeypatch, sqlite_connections)` | L360 | 0 |
| `to_end` | `to_end(capsys, ports, thread)` | L375 | 8 |
| `test_retry_continues_an_escalated_thread_at_the_stage_that_failed` | `test_retry_continues_an_escalated_thread_at_the_stage_that_failed(tmp_path, monkeypatch, capsys)` | L385 | 0 |
| `test_retry_of_a_thread_that_is_done_is_refused_and_changes_nothing` | `test_retry_of_a_thread_that_is_done_is_refused_and_changes_nothing(tmp_path, monkeypatch, capsys)` | L402 | 0 |
| `test_retry_of_a_thread_waiting_at_a_gate_is_refused` | `test_retry_of_a_thread_waiting_at_a_gate_is_refused(tmp_path, monkeypatch, capsys)` | L418 | 0 |
| `test_start_off_the_default_branch_waits_for_base_or_main` | `test_start_off_the_default_branch_waits_for_base_or_main(tmp_path, monkeypatch, capsys)` | L431 | 0 |
| `test_answer_main_puts_the_project_on_the_default_branch_before_the_PO_runs` | `test_answer_main_puts_the_project_on_the_default_branch_before_the_PO_runs(tmp_path, monkeypatch, capsys)` | L443 | 0 |
| `test_retry_of_a_base_gate_that_waits_is_refused` | `test_retry_of_a_base_gate_that_waits_is_refused(tmp_path, monkeypatch, capsys)` | L454 | 0 |
| `test_start_without_the_sandbox_says_so_before_any_agent_runs` | `test_start_without_the_sandbox_says_so_before_any_agent_runs(tmp_path, monkeypatch, capsys)` | L460 | 0 |
| `test_resume_without_the_sandbox_changes_nothing_and_calls_no_agent` | `test_resume_without_the_sandbox_changes_nothing_and_calls_no_agent(tmp_path, monkeypatch, capsys)` | L473 | 0 |
| `test_resume_at_a_gate_that_reaches_no_container_does_not_check_the_sandbox` | `test_resume_at_a_gate_that_reaches_no_container_does_not_check_the_sandbox(tmp_path, monkeypatch, capsys)` | L494 | 0 |
| `to_gate` | `to_gate(capsys, monkeypatch, tmp_path, ports, gate)` | L503 | 3 |
| `test_accept_at_the_push_gate_needs_no_container_but_rework_does` | `test_accept_at_the_push_gate_needs_no_container_but_rework_does(tmp_path, monkeypatch, capsys)` | L512 | 0 |
| `test_retry_without_the_sandbox_calls_no_agent_and_works_once_it_is_back` | `test_retry_without_the_sandbox_calls_no_agent_and_works_once_it_is_back(tmp_path, monkeypatch, capsys)` | L524 | 0 |
| `test_a_sandbox_error_during_a_stage_is_repeated_by_retry` | `test_a_sandbox_error_during_a_stage_is_repeated_by_retry(tmp_path, monkeypatch, capsys)` | L550 | 0 |
| `chosen` | `chosen(tmp_path, monkeypatch)` | L567 | 0 |
| `project_with` | `project_with(tmp_path, providers)` | L585 | 18 |
| `test_start_without_a_choice_uses_claude` | `test_start_without_a_choice_uses_claude(chosen, capsys)` | L593 | 0 |
| `refused_start` | `refused_start(capsys)` | L599 | 16 |
| `test_start_without_a_choice_is_refused_when_the_project_does_not_allow_claude` | `test_start_without_a_choice_is_refused_when_the_project_does_not_allow_claude(chosen, tmp_path, capsys)` | L606 | 0 |
| `test_explicit_provider_reaches_the_adapter_assembly` | `test_explicit_provider_reaches_the_adapter_assembly(chosen, capsys)` | L617 | 0 |
| `test_explicit_provider_not_in_the_policy_is_refused` | `test_explicit_provider_not_in_the_policy_is_refused(chosen, tmp_path, capsys)` | L623 | 0 |
| `test_provider_without_an_adapter_is_refused_not_replaced_by_claude` | `test_provider_without_an_adapter_is_refused_not_replaced_by_claude(chosen, tmp_path, capsys)` | L632 | 0 |
| `test_explicit_client_of_the_provider_is_accepted` | `test_explicit_client_of_the_provider_is_accepted(chosen, capsys)` | L641 | 0 |
| `test_client_of_another_provider_is_refused` | `test_client_of_another_provider_is_refused(chosen, capsys)` | L647 | 0 |
| `test_the_caller_chooses_the_provider_when_nothing_is_explicit` | `test_the_caller_chooses_the_provider_when_nothing_is_explicit(chosen, tmp_path, monkeypatch, capsys)` | L654 | 0 |
| `test_an_explicit_provider_beats_the_caller` | `test_an_explicit_provider_beats_the_caller(chosen, tmp_path, monkeypatch, capsys)` | L665 | 0 |
| `test_the_provider_of_the_caller_must_be_allowed_by_the_project` | `test_the_provider_of_the_caller_must_be_allowed_by_the_project(chosen, tmp_path, monkeypatch, capsys)` | L674 | 0 |
| `test_an_unknown_caller_starts_nothing` | `test_an_unknown_caller_starts_nothing(chosen, monkeypatch, capsys, caller)` | L685 | 0 |
| `test_the_request_text_cannot_choose_the_provider` | `test_the_request_text_cannot_choose_the_provider(chosen, capsys)` | L695 | 0 |
| `test_an_unknown_provider_is_refused_without_echoing_it` | `test_an_unknown_provider_is_refused_without_echoing_it(chosen, capsys)` | L701 | 0 |
| `test_start_options_that_are_not_documented_print_the_usage` | `test_start_options_that_are_not_documented_print_the_usage(chosen, tmp_path, capsys, words)` | L720 | 0 |
| `test_only_start_takes_provider_options` | `test_only_start_takes_provider_options(chosen, capsys, argv)` | L731 | 0 |
| `test_an_option_after_the_reply_word_is_no_option` | `test_an_option_after_the_reply_word_is_no_option(chosen, capsys)` | L737 | 0 |
| `test_resume_refuses_ids_at_a_gate_that_takes_no_ids_and_changes_nothing` | `test_resume_refuses_ids_at_a_gate_that_takes_no_ids_and_changes_nothing(tmp_path, monkeypatch, capsys)` | L743 | 0 |
| `test_the_options_come_in_any_order_before_the_project` | `test_the_options_come_in_any_order_before_the_project(chosen, capsys)` | L753 | 0 |
| `saved_values` | `saved_values(thread)` | L767 | 18 |
| `set_policy` | `set_policy(project, providers)` | L772 | 4 |
| `test_start_saves_the_chosen_profile_in_the_thread` | `test_start_saves_the_chosen_profile_in_the_thread(chosen, tmp_path, capsys)` | L777 | 0 |
| `test_start_without_a_choice_saves_the_claude_profile` | `test_start_without_a_choice_saves_the_claude_profile(chosen, capsys)` | L786 | 0 |
| `start_codex` | `start_codex(chosen, tmp_path, capsys)` | L795 | 4 |
| `test_resume_and_retry_build_their_ports_for_the_saved_profile` | `test_resume_and_retry_build_their_ports_for_the_saved_profile(chosen, tmp_path, monkeypatch, capsys, command)` | L804 | 0 |
| `test_the_saved_profile_is_kept_when_another_chat_calls_or_the_policy_changes_otherwise` | `test_the_saved_profile_is_kept_when_another_chat_calls_or_the_policy_changes_otherwise(chosen, tmp_path, monkeypatch, capsys)` | L815 | 0 |
| `test_a_revoked_provider_stops_resume_before_any_port_is_built` | `test_a_revoked_provider_stops_resume_before_any_port_is_built(chosen, tmp_path, monkeypatch, capsys)` | L828 | 0 |
| `test_a_revoked_provider_stops_retry_before_any_port_is_built` | `test_a_revoked_provider_stops_retry_before_any_port_is_built(chosen, tmp_path, monkeypatch, capsys)` | L844 | 0 |
| `test_the_saved_endpoint_is_checked_against_the_policy_again` | `test_the_saved_endpoint_is_checked_against_the_policy_again(chosen, tmp_path, capsys)` | L856 | 0 |
| `old_thread` | `old_thread(project, profile)` | L873 | 3 |
| `test_a_thread_saved_before_e5_continues_on_the_claude_profile` | `test_a_thread_saved_before_e5_continues_on_the_claude_profile(chosen, tmp_path, monkeypatch, capsys)` | L882 | 0 |
| `test_a_thread_saved_before_e5_is_checked_against_the_current_policy` | `test_a_thread_saved_before_e5_is_checked_against_the_current_policy(chosen, tmp_path, capsys)` | L892 | 0 |
| `paused` | `paused(chosen, tmp_path, monkeypatch, capsys, providers, adapters, errors)` | L909 | 26 |
| `test_status_of_a_paused_run_shows_the_reason_and_the_allowed_alternatives` | `test_status_of_a_paused_run_shows_the_reason_and_the_allowed_alternatives(chosen, tmp_path, monkeypatch, capsys)` | L921 | 0 |
| `test_the_reason_of_an_unavailable_provider_is_its_category_only` | `test_the_reason_of_an_unavailable_provider_is_its_category_only(chosen, tmp_path, monkeypatch, capsys)` | L931 | 0 |
| `test_only_providers_with_an_adapter_are_offered_today` | `test_only_providers_with_an_adapter_are_offered_today(chosen, tmp_path, monkeypatch, capsys)` | L942 | 0 |
| `test_a_provider_that_cannot_be_chosen_without_an_endpoint_is_not_offered` | `test_a_provider_that_cannot_be_chosen_without_an_endpoint_is_not_offered(chosen, tmp_path, monkeypatch, capsys)` | L948 | 0 |
| `test_a_run_that_is_not_paused_shows_no_alternatives` | `test_a_run_that_is_not_paused_shows_no_alternatives(chosen, capsys)` | L957 | 0 |
| `test_a_reply_to_a_paused_run_is_refused_and_points_to_resume_without_one` | `test_a_reply_to_a_paused_run_is_refused_and_points_to_resume_without_one(chosen, tmp_path, monkeypatch, capsys)` | L965 | 0 |
| `test_plain_resume_of_a_paused_run_waits_and_repeats_the_call_on_the_same_profile` | `test_plain_resume_of_a_paused_run_waits_and_repeats_the_call_on_the_same_profile(chosen, tmp_path, monkeypatch, capsys)` | L978 | 0 |
| `test_plain_resume_of_a_run_that_is_not_paused_is_refused` | `test_plain_resume_of_a_run_that_is_not_paused_is_refused(tmp_path, monkeypatch, capsys)` | L991 | 0 |
| `test_retry_of_a_paused_run_waits_and_repeats_the_call_on_the_same_profile` | `test_retry_of_a_paused_run_waits_and_repeats_the_call_on_the_same_profile(chosen, tmp_path, monkeypatch, capsys)` | L1003 | 0 |
| `checkpoint_rows` | `checkpoint_rows(tmp_path)` | L1016 | 5 |
| `test_retry_with_a_provider_switches_and_repeats_only_the_unfinished_call` | `test_retry_with_a_provider_switches_and_repeats_only_the_unfinished_call(chosen, tmp_path, monkeypatch, capsys)` | L1023 | 0 |
| `test_resume_with_a_provider_switches_like_retry` | `test_resume_with_a_provider_switches_like_retry(chosen, tmp_path, monkeypatch, capsys)` | L1042 | 0 |
| `declare_gemini_model` | `declare_gemini_model(project)` | L1053 | 2 |
| `test_resume_takes_the_client_of_the_new_provider` | `test_resume_takes_the_client_of_the_new_provider(chosen, tmp_path, monkeypatch, capsys)` | L1058 | 0 |
| `test_resume_options_without_a_provider_or_with_a_reply_are_usage_errors` | `test_resume_options_without_a_provider_or_with_a_reply_are_usage_errors(tmp_path, monkeypatch, capsys, argv)` | L1071 | 0 |
| `test_resume_with_a_provider_of_a_run_that_is_not_paused_changes_nothing` | `test_resume_with_a_provider_of_a_run_that_is_not_paused_changes_nothing(tmp_path, monkeypatch, capsys)` | L1082 | 0 |
| `test_the_switch_builds_the_ports_for_the_new_profile` | `test_the_switch_builds_the_ports_for_the_new_profile(chosen, tmp_path, monkeypatch, capsys)` | L1095 | 0 |
| `test_the_switch_takes_the_client_of_the_new_provider` | `test_the_switch_takes_the_client_of_the_new_provider(chosen, tmp_path, monkeypatch, capsys)` | L1103 | 0 |
| `test_a_provider_the_project_revoked_may_still_be_left` | `test_a_provider_the_project_revoked_may_still_be_left(chosen, tmp_path, monkeypatch, capsys)` | L1115 | 0 |
| `test_the_switch_does_not_depend_on_the_calling_chat` | `test_the_switch_does_not_depend_on_the_calling_chat(chosen, tmp_path, monkeypatch, capsys)` | L1124 | 0 |
| `test_a_provider_that_pauses_again_is_left_out_of_the_new_alternatives` | `test_a_provider_that_pauses_again_is_left_out_of_the_new_alternatives(chosen, tmp_path, monkeypatch, capsys)` | L1133 | 0 |
| `test_an_invalid_switch_changes_nothing` | `test_an_invalid_switch_changes_nothing(chosen, tmp_path, monkeypatch, capsys, words, message, command)` | L1155 | 0 |
| `test_a_switch_option_without_a_provider_or_repeated_prints_the_usage` | `test_a_switch_option_without_a_provider_or_repeated_prints_the_usage(chosen, tmp_path, monkeypatch, capsys, words)` | L1170 | 0 |
| `test_a_provider_option_is_taken_only_directly_after_start_or_retry` | `test_a_provider_option_is_taken_only_directly_after_start_or_retry(chosen, capsys, argv)` | L1186 | 0 |
| `test_a_switch_of_a_thread_that_is_not_waiting_for_it_changes_nothing` | `test_a_switch_of_a_thread_that_is_not_waiting_for_it_changes_nothing(chosen, tmp_path, monkeypatch, capsys, make)` | L1193 | 0 |
| `test_repeating_the_switch_does_not_repeat_finished_work` | `test_repeating_the_switch_does_not_repeat_finished_work(chosen, tmp_path, monkeypatch, capsys)` | L1213 | 0 |
| `test_a_switch_without_the_sandbox_changes_nothing` | `test_a_switch_without_the_sandbox_changes_nothing(chosen, tmp_path, monkeypatch, capsys)` | L1226 | 0 |
| `test_cli_shows_the_mutation_gap_gate_and_takes_accept_and_rework` | `test_cli_shows_the_mutation_gap_gate_and_takes_accept_and_rework(tmp_path, monkeypatch, capsys)` | L1244 | 0 |
| `test_cli_accepts_the_mutation_gap_gate_and_refuses_claim_ids` | `test_cli_accepts_the_mutation_gap_gate_and_refuses_claim_ids(tmp_path, monkeypatch, capsys)` | L1257 | 0 |
| `test_status_lists_the_tasks_skipped_because_earlier_tasks_built_them` | `test_status_lists_the_tasks_skipped_because_earlier_tasks_built_them(tmp_path, monkeypatch, capsys)` | L1266 | 0 |
| `test_status_has_no_skipped_key_when_no_task_was_skipped` | `test_status_has_no_skipped_key_when_no_task_was_skipped(tmp_path, monkeypatch, capsys)` | L1278 | 0 |
| `test_the_tests_gate_shows_why_green_tests_are_flagged` | `test_the_tests_gate_shows_why_green_tests_are_flagged(tmp_path, monkeypatch, capsys)` | L1287 | 0 |

### Types & Interfaces
- `type_alias CLAUDE_PROFILE` (L563)
- `type_alias CODEX_PROFILE` (L761)
- `type_alias CLAUDE_SAVED` (L763)
- `type_alias CODEX` (L792)
- `type_alias LIMIT` (L903)
- `type_alias UNAVAILABLE` (L905)
- `type_alias GAP` (L1241)

## [`tests/test_orchestrator_cli_properties.py`](../tests/test_orchestrator_cli_properties.py)

### Classes
- **`class UntouchablePorts`** (L102)
  *Records every use: a rejected command must not get as far as asking for a method.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `not_one_of` | `not_one_of(words)` | L33 | 1 |
| `form` | `form()` | L41 | 1 |
| `blanked` | `blanked(draw)` | L64 | 1 |
| `truncated` | `truncated(draw)` | L78 | 1 |
| `run` | `run(argv, ports)` | L113 | 298 |
| `test_malformed_command_prints_usage_and_does_nothing` | `test_malformed_command_prints_usage_and_does_nothing(argv, pass_ports)` | L124 | 0 |
| `test_well_formed_command_passes_the_format_check` | `test_well_formed_command_passes_the_format_check(argv)` | L146 | 0 |
| `test_an_unknown_provider_is_refused_before_anything_is_used` | `test_an_unknown_provider_is_refused_before_anything_is_used(name, pass_ports)` | L168 | 0 |
| `UntouchablePorts.__init__` | `__init__(self)` | L105 | 23 |
| `UntouchablePorts.__getattr__` | `__getattr__(self, name)` | L108 | 0 |

### Types & Interfaces
- `type_alias COMMANDS` (L16)
- `type_alias REPLIES` (L17)
- `type_alias SPACES` (L19)
- `type_alias SETTINGS` (L24)
- `type_alias KNOWN_PROVIDERS` (L163)

## [`tests/test_orchestrator_cli_state_properties.py`](../tests/test_orchestrator_cli_state_properties.py)

### Classes
- **`class World`** (L42)
  *What the agents and tools answer during one command.*
- **`class Model`** (L52)
- **`class Boom`** (L127)
- **`class WorldPorts`** (L131)
  *FakePorts that answers from a World and can raise at the n-th operation of a command.*
- **`class Thread`** (L176)
- **`class FactoryMachine`** (L194)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `po_spec` | `po_spec(model, world)` | L59 | 4 |
| `qa_tests` | `qa_tests(model, world)` | L63 | 1 |
| `developer` | `developer(model, world)` | L67 | 2 |
| `developer_again` | `developer_again(model, world)` | L72 | 2 |
| `qa_mutation` | `qa_mutation(model, world)` | L78 | 1 |
| `mutation` | `mutation(model, world)` | L83 | 1 |
| `merge_check` | `merge_check(model, world)` | L91 | 1 |
| `after_reply` | `after_reply(model, word, world)` | L99 | 1 |
| `test_a_thread_takes_only_the_actions_its_state_allows` | `test_a_thread_takes_only_the_actions_its_state_allows()` | L375 | 0 |
| `machine` | `machine()` | L385 | 0 |
| `probe` | `probe(machine, name)` | L391 | 6 |
| `walk` | `walk(machine, name)` | L402 | 15 |
| `start` | `start(machine, world, fail_at)` | L414 | 94 |
| `test_every_gate_refuses_what_it_does_not_take` | `test_every_gate_refuses_what_it_does_not_take(machine)` | L423 | 0 |
| `test_escalated_and_unknown_threads_take_nothing` | `test_escalated_and_unknown_threads_take_nothing(machine)` | L432 | 0 |
| `test_a_failed_step_takes_only_retry` | `test_a_failed_step_takes_only_retry(machine)` | L440 | 0 |
| `test_a_failed_merge_check_takes_accept_and_retry` | `test_a_failed_merge_check_takes_accept_and_retry(machine)` | L448 | 0 |
| `test_rework_at_merge_returns_to_the_developer_even_after_a_failure` | `test_rework_at_merge_returns_to_the_developer_even_after_a_failure(machine, fail_at)` | L463 | 0 |
| `test_the_merge_gate_survives_repeated_failures` | `test_the_merge_gate_survives_repeated_failures(machine, between)` | L476 | 0 |
| `WorldPorts.__init__` | `__init__(self)` | L134 | 22 |
| `WorldPorts._failing` | `_failing(self, name, operation)` | L140 | 1 |
| `WorldPorts.run_agent` | `run_agent(self, role, stage, context)` | L151 | 81 |
| `WorldPorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L157 | 4 |
| `WorldPorts.verify_code` | `verify_code(self, project, task, stage)` | L162 | 13 |
| `WorldPorts.mutation_score` | `mutation_score(self, project, task)` | L166 | 51 |
| `WorldPorts.pr_status` | `pr_status(self, project, branch)` | L170 | 3 |
| `FactoryMachine.__init__` | `__init__(self)` | L195 | 22 |
| `FactoryMachine.teardown` | `teardown(self)` | L204 | 1 |
| `FactoryMachine.cli` | `cli(self, ports)` | L208 | 7 |
| `FactoryMachine.saved` | `saved(self, name)` | L217 | 3 |
| `FactoryMachine.ports_of` | `ports_of(self, name)` | L224 | 1 |
| `FactoryMachine.check_status` | `check_status(self, name)` | L227 | 4 |
| `FactoryMachine.refused` | `refused(self, name, message)` | L247 | 17 |
| `FactoryMachine.run` | `run(self, thread, world, fail_at)` | L254 | 298 |
| `FactoryMachine.settle` | `settle(self, name, failed, model, world)` | L267 | 3 |
| `FactoryMachine.pick` | `pick(self, data)` | L277 | 3 |
| `FactoryMachine.first` | `first(self, world, fail_at)` | L281 | 0 |
| `FactoryMachine.start` | `start(self, world, fail_at)` | L286 | 94 |
| `FactoryMachine.begin` | `begin(self, world, fail_at)` | L289 | 3 |
| `FactoryMachine.answer` | `answer(self, name, word, world, fail_at)` | L297 | 7 |
| `FactoryMachine.resume_any` | `resume_any(self, data, word, world, fail_at)` | L319 | 0 |
| `FactoryMachine.retry` | `retry(self, data, fail_at)` | L323 | 0 |
| `FactoryMachine.again` | `again(self, name, fail_at)` | L326 | 6 |
| `FactoryMachine.live` | `live(self)` | L341 | 1 |
| `FactoryMachine.move_on` | `move_on(self, data, steps)` | L347 | 0 |
| `FactoryMachine.every_thread_keeps_the_profile_it_started_with` | `every_thread_keeps_the_profile_it_started_with(self)` | L361 | 0 |
| `FactoryMachine.status` | `status(self, data)` | L368 | 0 |

### Types & Interfaces
- `type_alias STAGE` (L30)
- `type_alias TAKES` (L31)
- `type_alias FINISHED` (L34)
- `type_alias FORMS` (L35)
- `type_alias OPERATIONS` (L36)
- `type_alias ACCEPT` (L419)
- `type_alias TO_MERGE` (L420)

## [`tests/test_orchestrator_graph.py`](../tests/test_orchestrator_graph.py)

### Classes
- **`class FakePorts`** (L43)
  *Scripted ports: each queue is consumed in order, then the happy default is used.*
- **`class RecordingPorts`** (L1011)
  *Records the arguments of every port call that takes the project.*
- **`class QaChanges`** (L1508)
  *changed_paths by the number of QA runs so far: {n: paths}; else the FakePorts default.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `reply` | `reply(role, stage)` | L28 | 82 |
| `asks` | `asks()` | L33 | 21 |
| `two_tasks` | `two_tasks(first_blocked_by)` | L37 | 12 |
| `run` | `run(ports, replies)` | L184 | 298 |
| `count` | `count(ports, call)` | L203 | 120 |
| `test_happy_path_single_task_done` | `test_happy_path_single_task_done()` | L207 | 0 |
| `test_po_questions_loop_until_spec` | `test_po_questions_loop_until_spec()` | L218 | 0 |
| `test_reply_without_an_answer_asks_the_questions_again` | `test_reply_without_an_answer_asks_the_questions_again()` | L228 | 0 |
| `test_po_questions_after_three_answered_rounds_escalate` | `test_po_questions_after_three_answered_rounds_escalate()` | L238 | 0 |
| `test_po_may_ask_in_three_rounds_and_then_write_the_spec` | `test_po_may_ask_in_three_rounds_and_then_write_the_spec()` | L248 | 0 |
| `test_rework_reruns_only_that_stage_without_attempt_cost` | `test_rework_reruns_only_that_stage_without_attempt_cost()` | L256 | 0 |
| `test_agent_node_not_rerun_when_gate_resumes` | `test_agent_node_not_rerun_when_gate_resumes()` | L267 | 0 |
| `test_qa_attempts_exhausted_escalates` | `test_qa_attempts_exhausted_escalates()` | L278 | 0 |
| `test_developer_three_failed_verifies_escalates` | `test_developer_three_failed_verifies_escalates()` | L289 | 0 |
| `test_developer_context_has_no_qa_report` | `test_developer_context_has_no_qa_report()` | L299 | 0 |
| `test_dispute_escalates_without_attempt_cost` | `test_dispute_escalates_without_attempt_cost()` | L305 | 0 |
| `test_dependency_escalates` | `test_dependency_escalates()` | L315 | 0 |
| `test_low_mutation_goes_to_qa_then_back_to_mutation` | `test_low_mutation_goes_to_qa_then_back_to_mutation()` | L323 | 0 |
| `test_the_code_check_is_told_which_stage_it_serves` | `test_the_code_check_is_told_which_stage_it_serves()` | L334 | 0 |
| `test_mutation_test_failing_on_code_goes_to_developer` | `test_mutation_test_failing_on_code_goes_to_developer()` | L340 | 0 |
| `test_mutation_attempts_exhausted_escalates` | `test_mutation_attempts_exhausted_escalates()` | L349 | 0 |
| `test_reviewer_blocking_costs_developer_attempt` | `test_reviewer_blocking_costs_developer_attempt()` | L357 | 0 |
| `test_ci_red_goes_to_developer` | `test_ci_red_goes_to_developer()` | L367 | 0 |
| `test_open_pr_waits_again` | `test_open_pr_waits_again()` | L375 | 0 |
| `test_rework_on_the_pr_returns_to_the_developer_on_the_task_branch` | `test_rework_on_the_pr_returns_to_the_developer_on_the_task_branch()` | L386 | 0 |
| `test_rework_of_a_finished_pr_does_what_accept_does` | `test_rework_of_a_finished_pr_does_what_accept_does(status, done)` | L402 | 0 |
| `test_rework_of_a_red_pr_gives_the_developer_the_ci_report` | `test_rework_of_a_red_pr_gives_the_developer_the_ci_report()` | L410 | 0 |
| `test_rework_on_the_pr_works_after_the_last_developer_attempt` | `test_rework_on_the_pr_works_after_the_last_developer_attempt()` | L420 | 0 |
| `test_closed_pr_escalates` | `test_closed_pr_escalates()` | L428 | 0 |
| `test_tasks_run_in_blocked_by_order` | `test_tasks_run_in_blocked_by_order()` | L435 | 0 |
| `test_unsatisfiable_blocked_by_escalates` | `test_unsatisfiable_blocked_by_escalates()` | L444 | 0 |
| `test_acceptance_defects_become_new_tasks` | `test_acceptance_defects_become_new_tasks()` | L451 | 0 |
| `test_attempts_reset_per_task` | `test_attempts_reset_per_task()` | L463 | 0 |
| `test_usage_accumulated_per_stage` | `test_usage_accumulated_per_stage()` | L471 | 0 |
| `test_commits_stage_exactly_the_checked_paths_once` | `test_commits_stage_exactly_the_checked_paths_once()` | L479 | 0 |
| `test_spec_and_tasks_committed_after_branch_of_first_task` | `test_spec_and_tasks_committed_after_branch_of_first_task()` | L490 | 0 |
| `test_qa_changing_non_test_path_is_a_new_qa_attempt` | `test_qa_changing_non_test_path_is_a_new_qa_attempt()` | L497 | 0 |
| `test_developer_changing_test_or_protected_path_is_a_new_attempt` | `test_developer_changing_test_or_protected_path_is_a_new_attempt()` | L506 | 0 |
| `test_empty_change_set_at_commit_is_a_violation` | `test_empty_change_set_at_commit_is_a_violation()` | L517 | 0 |
| `test_mutation_tests_changing_non_test_path_is_a_new_qa_attempt` | `test_mutation_tests_changing_non_test_path_is_a_new_qa_attempt()` | L526 | 0 |
| `test_developer_workspace_violations_fail_the_attempt` | `test_developer_workspace_violations_fail_the_attempt()` | L536 | 0 |
| `test_push_gate_rework_goes_to_developer_without_attempt_cost` | `test_push_gate_rework_goes_to_developer_without_attempt_cost()` | L546 | 0 |
| `drive_to` | `drive_to(ports, gate)` | L556 | 5 |
| `test_nothing_is_pushed_before_push_gate_accept` | `test_nothing_is_pushed_before_push_gate_accept()` | L575 | 0 |
| `test_only_exact_accept_or_rework_leaves_a_gate` | `test_only_exact_accept_or_rework_leaves_a_gate(typo)` | L585 | 0 |
| `test_misspelled_reply_at_push_gate_opens_no_pr` | `test_misspelled_reply_at_push_gate_opens_no_pr()` | L593 | 0 |
| `test_defect_task_files_are_committed_on_their_branch` | `test_defect_task_files_are_committed_on_their_branch()` | L602 | 0 |
| `test_path_check_runs_before_the_gate` | `test_path_check_runs_before_the_gate()` | L610 | 0 |
| `test_gate_payload_shows_checked_paths_and_commit_uses_them` | `test_gate_payload_shows_checked_paths_and_commit_uses_them()` | L619 | 0 |
| `test_rework_at_gate_runs_the_check_again` | `test_rework_at_gate_runs_the_check_again()` | L629 | 0 |
| `test_second_task_branch_starts_after_first_merge` | `test_second_task_branch_starts_after_first_merge()` | L637 | 0 |
| `test_survivors_go_to_qa_only_never_to_developer` | `test_survivors_go_to_qa_only_never_to_developer()` | L645 | 0 |
| `test_survivors_stay_with_qa_when_it_writes_nothing_and_retries` | `test_survivors_stay_with_qa_when_it_writes_nothing_and_retries()` | L658 | 0 |
| `test_survivors_are_fetched_only_when_below_threshold` | `test_survivors_are_fetched_only_when_below_threshold()` | L670 | 0 |
| `test_mutation_gets_changed_source_paths_of_the_task` | `test_mutation_gets_changed_source_paths_of_the_task()` | L676 | 0 |
| `test_sources_reset_per_task_and_union_over_code_commits` | `test_sources_reset_per_task_and_union_over_code_commits()` | L683 | 0 |
| `test_rework_at_each_gate_reruns_that_stage_without_attempt_cost` | `test_rework_at_each_gate_reruns_that_stage_without_attempt_cost(gate, call)` | L696 | 0 |
| `test_rework_comment_is_not_passed_to_the_next_stage` | `test_rework_comment_is_not_passed_to_the_next_stage()` | L706 | 0 |
| `test_rework_without_a_comment_passes_an_empty_one` | `test_rework_without_a_comment_passes_an_empty_one()` | L712 | 0 |
| `test_mutation_score_at_threshold_passes` | `test_mutation_score_at_threshold_passes()` | L718 | 0 |
| `test_a_mutation_gap_stops_the_run_at_its_gate_with_reason_and_files` | `test_a_mutation_gap_stops_the_run_at_its_gate_with_reason_and_files()` | L728 | 0 |
| `test_accepting_a_mutation_gap_gives_the_reviewer_no_score_and_goes_on` | `test_accepting_a_mutation_gap_gives_the_reviewer_no_score_and_goes_on()` | L739 | 0 |
| `test_reworking_a_mutation_gap_calls_the_developer_with_the_comment_for_free` | `test_reworking_a_mutation_gap_calls_the_developer_with_the_comment_for_free()` | L748 | 0 |
| `test_no_gap_and_a_good_score_never_opens_the_mutation_gap_gate` | `test_no_gap_and_a_good_score_never_opens_the_mutation_gap_gate()` | L759 | 0 |
| `test_a_low_score_without_a_gap_still_goes_to_qa` | `test_a_low_score_without_a_gap_still_goes_to_qa()` | L767 | 0 |
| `test_the_rework_of_the_mutation_gap_gate_runs_tests_in_the_container` | `test_the_rework_of_the_mutation_gap_gate_runs_tests_in_the_container()` | L774 | 0 |
| `test_the_accept_of_the_mutation_gap_gate_needs_no_sandbox` | `test_the_accept_of_the_mutation_gap_gate_needs_no_sandbox()` | L778 | 0 |
| `test_tasks_run_in_id_order_whatever_the_reply_order` | `test_tasks_run_in_id_order_whatever_the_reply_order()` | L782 | 0 |
| `defects` | `defects()` | L789 | 8 |
| `test_each_branch_commits_only_uncommitted_docs` | `test_each_branch_commits_only_uncommitted_docs()` | L793 | 0 |
| `test_several_defects_get_consecutive_ids` | `test_several_defects_get_consecutive_ids()` | L801 | 0 |
| `test_bad_defect_numbers_leave_tasks_unchanged_and_retry_qa` | `test_bad_defect_numbers_leave_tasks_unchanged_and_retry_qa(paths)` | L816 | 0 |
| `test_saved_acceptance_gate_returns_bad_defect_numbers_to_qa` | `test_saved_acceptance_gate_returns_bad_defect_numbers_to_qa(path)` | L841 | 0 |
| `test_saved_defect_free_acceptance_with_no_tasks_finishes` | `test_saved_defect_free_acceptance_with_no_tasks_finishes()` | L863 | 0 |
| `test_defect_ids_follow_the_highest_task_and_preserve_dependencies` | `test_defect_ids_follow_the_highest_task_and_preserve_dependencies()` | L874 | 0 |
| `test_mutation_runs_on_sources_of_every_code_commit` | `test_mutation_runs_on_sources_of_every_code_commit()` | L886 | 0 |
| `test_developer_gets_the_report_of_a_failing_mutation_test` | `test_developer_gets_the_report_of_a_failing_mutation_test()` | L895 | 0 |
| `test_po_gets_the_request_and_all_earlier_answers` | `test_po_gets_the_request_and_all_earlier_answers()` | L902 | 0 |
| `test_gate_payloads_show_task_branch_and_check_report` | `test_gate_payloads_show_task_branch_and_check_report()` | L911 | 0 |
| `test_questions_and_merge_payloads_show_questions_and_pr` | `test_questions_and_merge_payloads_show_questions_and_pr()` | L928 | 0 |
| `test_every_gate_payload_lists_the_words_it_takes` | `test_every_gate_payload_lists_the_words_it_takes()` | L939 | 0 |
| `test_a_word_the_merge_gate_does_not_take_waits_again_without_polling` | `test_a_word_the_merge_gate_does_not_take_waits_again_without_polling(word)` | L950 | 0 |
| `test_accept_at_the_questions_gate_waits_again` | `test_accept_at_the_questions_gate_waits_again()` | L959 | 0 |
| `test_red_ci_and_closed_pr_name_the_pr` | `test_red_ci_and_closed_pr_name_the_pr()` | L966 | 0 |
| `test_blocked_escalation_names_the_blocked_tasks` | `test_blocked_escalation_names_the_blocked_tasks()` | L974 | 0 |
| `test_tokens_are_kept_when_the_run_escalates` | `test_tokens_are_kept_when_the_run_escalates(script, stage, tokens)` | L992 | 0 |
| `test_agents_get_the_project_spec_and_tasks` | `test_agents_get_the_project_spec_and_tasks()` | L998 | 0 |
| `recording` | `recording(name)` | L1019 | 1 |
| `test_ports_get_the_project_branch_and_current_task` | `test_ports_get_the_project_branch_and_current_task()` | L1033 | 0 |
| `test_the_task_reaching_open_pr_carries_every_review_round_in_order` | `test_the_task_reaching_open_pr_carries_every_review_round_in_order()` | L1052 | 0 |
| `test_open_pr_clears_the_review_history` | `test_open_pr_clears_the_review_history()` | L1060 | 0 |
| `test_a_reply_of_a_reviewer_that_changed_files_is_not_kept_in_the_history` | `test_a_reply_of_a_reviewer_that_changed_files_is_not_kept_in_the_history()` | L1065 | 0 |
| `test_a_review_round_after_a_pr_rework_carries_only_the_new_reply` | `test_a_review_round_after_a_pr_rework_carries_only_the_new_reply()` | L1071 | 0 |
| `test_bad_path_error_names_the_role_stage_and_reply` | `test_bad_path_error_names_the_role_stage_and_reply()` | L1082 | 0 |
| `test_po_spec_changing_another_file_stops_the_run` | `test_po_spec_changing_another_file_stops_the_run(stray)` | L1097 | 0 |
| `test_po_asking_questions_may_not_change_files_either` | `test_po_asking_questions_may_not_change_files_either()` | L1106 | 0 |
| `test_po_tasks_changing_another_file_stops_the_run` | `test_po_tasks_changing_another_file_stops_the_run()` | L1112 | 0 |
| `test_po_may_change_the_spec_and_task_files` | `test_po_may_change_the_spec_and_task_files()` | L1120 | 0 |
| `test_reviewer_changing_a_file_stops_the_run` | `test_reviewer_changing_a_file_stops_the_run(review)` | L1130 | 0 |
| `test_reviewer_gets_the_code_report_score_and_branch_diff` | `test_reviewer_gets_the_code_report_score_and_branch_diff()` | L1145 | 0 |
| `test_reviewer_gets_the_check_report_that_follows_the_mutation_tests` | `test_reviewer_gets_the_check_report_that_follows_the_mutation_tests()` | L1157 | 0 |
| `test_reviewer_gets_the_report_of_the_latest_code_after_a_blocking_review` | `test_reviewer_gets_the_report_of_the_latest_code_after_a_blocking_review()` | L1164 | 0 |
| `test_files_that_were_there_before_do_not_stop_a_run` | `test_files_that_were_there_before_do_not_stop_a_run()` | L1178 | 0 |
| `test_changing_a_file_that_was_already_there_stops_the_run` | `test_changing_a_file_that_was_already_there_stops_the_run(role, write)` | L1186 | 0 |
| `retry_after_bad_reply` | `retry_after_bad_reply(ports)` | L1194 | 1 |
| `test_retry_does_not_absorb_the_writes_of_the_failed_attempt` | `test_retry_does_not_absorb_the_writes_of_the_failed_attempt(role, stage)` | L1209 | 0 |
| `test_a_thread_saved_without_a_baseline_still_runs_the_stage` | `test_a_thread_saved_without_a_baseline_still_runs_the_stage(node)` | L1221 | 0 |
| `test_deleting_or_restoring_a_committed_file_stops_the_run` | `test_deleting_or_restoring_a_committed_file_stops_the_run(role, tree, write)` | L1235 | 0 |
| `test_the_snapshots_are_of_the_project` | `test_the_snapshots_are_of_the_project()` | L1241 | 0 |
| `test_a_project_off_its_default_branch_asks_which_base_to_use` | `test_a_project_off_its_default_branch_asks_which_base_to_use()` | L1251 | 0 |
| `test_answer_base_branches_every_task_from_the_current_branch` | `test_answer_base_branches_every_task_from_the_current_branch()` | L1263 | 0 |
| `test_answer_main_keeps_the_default_branch_flow` | `test_answer_main_keeps_the_default_branch_flow()` | L1272 | 0 |
| `test_answer_main_switches_to_the_default_branch_once_before_the_PO_runs` | `test_answer_main_switches_to_the_default_branch_once_before_the_PO_runs()` | L1279 | 0 |
| `test_answer_base_does_not_switch_branches` | `test_answer_base_does_not_switch_branches()` | L1287 | 0 |
| `test_a_refused_switch_keeps_waiting_with_the_error_and_the_next_main_continues` | `test_a_refused_switch_keeps_waiting_with_the_error_and_the_next_main_continues()` | L1293 | 0 |
| `test_a_project_on_its_default_branch_is_not_asked` | `test_a_project_on_its_default_branch_is_not_asked()` | L1308 | 0 |
| `test_a_reply_other_than_base_or_main_asks_again` | `test_a_reply_other_than_base_or_main_asks_again(wrong)` | L1315 | 0 |
| `drive_to_stage` | `drive_to_stage(graph, config, gates)` | L1322 | 3 |
| `test_a_sandbox_error_in_the_new_tests_check_spends_no_attempt_and_retry_asks_QA_again` | `test_a_sandbox_error_in_the_new_tests_check_spends_no_attempt_and_retry_asks_QA_again()` | L1330 | 0 |
| `test_a_sandbox_error_in_the_code_check_spends_no_attempt_and_retry_asks_the_developer_again` | `test_a_sandbox_error_in_the_code_check_spends_no_attempt_and_retry_asks_the_developer_again()` | L1345 | 0 |
| `test_every_sandbox_stage_is_a_node_of_the_graph` | `test_every_sandbox_stage_is_a_node_of_the_graph()` | L1361 | 0 |
| `failed_call` | `failed_call(category)` | L1367 | 7 |
| `drive` | `drive(graph, config, step)` | L1372 | 35 |
| `test_a_limit_or_an_unavailable_provider_pauses_the_run_at_the_stage` | `test_a_limit_or_an_unavailable_provider_pauses_the_run_at_the_stage(key, node, extra, category)` | L1395 | 0 |
| `test_a_pause_keeps_the_finished_artifacts_and_the_attempt_counter` | `test_a_pause_keeps_the_finished_artifacts_and_the_attempt_counter()` | L1410 | 0 |
| `test_any_other_agent_error_still_fails_the_node_without_pausing` | `test_any_other_agent_error_still_fails_the_node_without_pausing(category)` | L1427 | 0 |
| `test_continuing_a_pause_repeats_only_the_unfinished_call_on_the_same_attempt` | `test_continuing_a_pause_repeats_only_the_unfinished_call_on_the_same_attempt()` | L1439 | 0 |
| `test_a_paused_run_continues_after_the_process_restarts` | `test_a_paused_run_continues_after_the_process_restarts(tmp_path)` | L1455 | 0 |
| `test_continuing_a_pause_with_a_profile_replaces_the_saved_one_and_keeps_the_stage` | `test_continuing_a_pause_with_a_profile_replaces_the_saved_one_and_keeps_the_stage()` | L1479 | 0 |
| `test_continuing_a_pause_without_a_profile_keeps_the_saved_one` | `test_continuing_a_pause_without_a_profile_keeps_the_saved_one()` | L1492 | 0 |
| `test_green_tests_and_no_changed_path_skip_the_task_without_attempt_or_gate` | `test_green_tests_and_no_changed_path_skip_the_task_without_attempt_or_gate()` | L1523 | 0 |
| `test_a_first_task_whose_branch_carries_the_docs_is_never_skipped_and_spends_an_attempt` | `test_a_first_task_whose_branch_carries_the_docs_is_never_skipped_and_spends_an_attempt()` | L1538 | 0 |
| `test_three_green_runs_without_paths_on_the_docs_branch_escalate` | `test_three_green_runs_without_paths_on_the_docs_branch_escalate()` | L1549 | 0 |
| `test_the_docs_are_committed_with_the_first_task_only_so_a_later_task_is_skippable` | `test_the_docs_are_committed_with_the_first_task_only_so_a_later_task_is_skippable()` | L1557 | 0 |
| `test_skipped_ids_accumulate_across_tasks` | `test_skipped_ids_accumulate_across_tasks()` | L1564 | 0 |
| `test_a_task_that_is_not_skipped_leaves_skipped_empty_or_absent` | `test_a_task_that_is_not_skipped_leaves_skipped_empty_or_absent()` | L1573 | 0 |
| `test_a_green_run_with_a_closed_hooks_report_is_green_too` | `test_a_green_run_with_a_closed_hooks_report_is_green_too()` | L1578 | 0 |
| `test_green_tests_with_changed_paths_go_to_the_tests_gate_flagged_already_green` | `test_green_tests_with_changed_paths_go_to_the_tests_gate_flagged_already_green()` | L1585 | 0 |
| `test_accepting_already_green_tests_commits_them_and_skips_the_developer` | `test_accepting_already_green_tests_commits_them_and_skips_the_developer()` | L1598 | 0 |
| `test_the_red_path_sets_already_green_false_and_still_goes_to_the_developer` | `test_the_red_path_sets_already_green_false_and_still_goes_to_the_developer()` | L1611 | 0 |
| `test_rework_of_already_green_tests_asks_qa_again_and_recomputes_the_check` | `test_rework_of_already_green_tests_asks_qa_again_and_recomputes_the_check()` | L1619 | 0 |
| `test_a_second_green_run_after_rework_is_flagged_again` | `test_a_second_green_run_after_rework_is_flagged_again()` | L1631 | 0 |
| `test_a_green_run_with_forbidden_paths_still_fails_the_path_check` | `test_a_green_run_with_forbidden_paths_still_fails_the_path_check()` | L1639 | 0 |
| `test_a_green_run_with_an_error_or_a_failed_hook_still_spends_an_attempt` | `test_a_green_run_with_an_error_or_a_failed_hook_still_spends_an_attempt(report, changed)` | L1654 | 0 |
| `test_three_not_ok_runs_that_are_no_clean_green_still_escalate` | `test_three_not_ok_runs_that_are_no_clean_green_still_escalate(report, changed)` | L1668 | 0 |
| `test_a_red_run_that_is_not_ok_for_a_hook_spends_an_attempt_even_with_no_paths` | `test_a_red_run_that_is_not_ok_for_a_hook_spends_an_attempt_even_with_no_paths()` | L1677 | 0 |
| `test_already_green_never_leaks_from_the_previous_task` | `test_already_green_never_leaks_from_the_previous_task()` | L1683 | 0 |
| `FakePorts.__init__` | `__init__(self, agents, check, verify, mutation, pr, changed, invalid, po_changed, reviewer_changed, tree, branch, switch, gap)` | L46 | 23 |
| `FakePorts.check_sandbox` | `check_sandbox(self, project)` | L69 | 5 |
| `FakePorts._next` | `_next(self, name, default)` | L72 | 8 |
| `FakePorts._write` | `_write(self, role)` | L79 | 1 |
| `FakePorts.snapshot` | `snapshot(self, project)` | L90 | 31 |
| `FakePorts.run_agent` | `run_agent(self, role, stage, context)` | L95 | 82 |
| `FakePorts.invalid_files` | `invalid_files(self, project, paths)` | L106 | 4 |
| `FakePorts.check_new_tests_fail` | `check_new_tests_fail(self, project, task)` | L109 | 4 |
| `FakePorts.verify_code` | `verify_code(self, project, task, stage)` | L113 | 13 |
| `FakePorts.acceptance_report` | `acceptance_report(self, project)` | L118 | 6 |
| `FakePorts.mutation_score` | `mutation_score(self, project, task)` | L121 | 51 |
| `FakePorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L126 | 20 |
| `FakePorts.mutation_gap` | `mutation_gap(self, project, task)` | L130 | 12 |
| `FakePorts.honoured_equivalents` | `honoured_equivalents(self, project, task)` | L135 | 6 |
| `FakePorts.off_default_branch` | `off_default_branch(self, project)` | L140 | 2 |
| `FakePorts.switch_to_default` | `switch_to_default(self, project)` | L143 | 4 |
| `FakePorts.start_branch` | `start_branch(self, project, name, base)` | L149 | 8 |
| `FakePorts.switch_branch` | `switch_branch(self, project, name)` | L153 | 5 |
| `FakePorts.changed_paths` | `changed_paths(self, project)` | L156 | 17 |
| `FakePorts.branch_diff` | `branch_diff(self, project, branch, base)` | L161 | 12 |
| `FakePorts.commit` | `commit(self, project, message, paths)` | L167 | 15 |
| `FakePorts.open_pr` | `open_pr(self, project, branch, task, base)` | L171 | 29 |
| `FakePorts.pr_status` | `pr_status(self, project, branch)` | L176 | 3 |
| `RecordingPorts.__init__` | `__init__(self)` | L1014 | 22 |
| `QaChanges.__init__` | `__init__(self, by_qa_run)` | L1511 | 22 |
| `QaChanges.changed_paths` | `changed_paths(self, project)` | L1515 | 16 |

### Types & Interfaces
- `type_alias TASK` (L15)
- `type_alias SPEC` (L16)
- `type_alias DEFAULTS` (L17)
- `type_alias ACCEPT` (L181)
- `type_alias REWORK` (L383)
- `type_alias REWORKS` (L690)
- `type_alias GAP` (L725)
- `type_alias BLOCKING` (L981)
- `type_alias PROJECT_PORTS` (L1026)
- `type_alias ASKED` (L1047)
- `type_alias FINE` (L1049)
- `type_alias TASK_FILE` (L1092)
- `type_alias LEFTOVERS` (L1175)
- `type_alias BASE` (L1247)
- `type_alias MAIN` (L1248)
- `type_alias START` (L1380)
- `type_alias CONFIG` (L1381)
- `type_alias PAUSING_STAGES` (L1382)
- `type_alias CLAUDE` (L1474)
- `type_alias CODEX` (L1476)
- `type_alias GREEN` (L1501)
- `type_alias TWO` (L1502)
- `type_alias RED` (L1503)
- `type_alias THREE` (L1504)

## [`tests/test_orchestrator_launch.py`](../tests/test_orchestrator_launch.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `reply` | `reply(result)` | L13 | 82 |
| `launched` | `launched(tmp_path, monkeypatch)` | L19 | 32 |
| `arg` | `arg(cmd, flag)` | L39 | 7 |
| `test_context_file_is_utf8_even_with_unprintable_characters` | `test_context_file_is_utf8_even_with_unprintable_characters(tmp_path, monkeypatch)` | L43 | 0 |
| `test_model_from_env` | `test_model_from_env(launched, monkeypatch)` | L50 | 0 |
| `test_parse_plain_json_result` | `test_parse_plain_json_result()` | L56 | 0 |
| `test_parse_fenced_json_result` | `test_parse_fenced_json_result()` | L61 | 0 |
| `test_is_error_raises_with_details` | `test_is_error_raises_with_details()` | L66 | 0 |
| `test_non_success_subtype_raises` | `test_non_success_subtype_raises()` | L78 | 0 |
| `test_bad_output_raises_clear_error` | `test_bad_output_raises_clear_error(raw)` | L86 | 0 |
| `test_qa_without_a_known_stage_is_refused_before_claude_runs` | `test_qa_without_a_known_stage_is_refused_before_claude_runs(tmp_path, monkeypatch, stage)` | L92 | 0 |
| `test_unknown_role_gets_no_shared_settings_and_claude_does_not_run` | `test_unknown_role_gets_no_shared_settings_and_claude_does_not_run(tmp_path, monkeypatch)` | L102 | 0 |

### Types & Interfaces
- `type_alias STAGES` (L10)

## [`tests/test_orchestrator_log_events.py`](../tests/test_orchestrator_log_events.py)

### Classes
- **`class NoSurvivors`** (L97)
- **`class MutmutPorts`** (L133)
  *Fake git and agents, but the real mutation score and survivors, from a fake container.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir(tmp_path, monkeypatch)` | L16 | 8 |
| `debug` | `debug(logs_dir)` | L20 | 2 |
| `lines` | `lines(logs_dir)` | L24 | 13 |
| `drive` | `drive(capsys, ports)` | L29 | 35 |
| `test_every_escalation_logs_its_node_and_a_reason_code_but_no_free_text` | `test_every_escalation_logs_its_node_and_a_reason_code_but_no_free_text(capsys, logs_dir, name)` | L59 | 0 |
| `test_no_task_ready_logs_its_code` | `test_no_task_ready_logs_its_code(capsys, logs_dir)` | L73 | 0 |
| `test_qa_writing_nothing_logs_wrote_zero_and_the_check_outcome` | `test_qa_writing_nothing_logs_wrote_zero_and_the_check_outcome(capsys, logs_dir)` | L83 | 0 |
| `test_qa_touching_other_files_logs_forbidden_paths_with_their_count` | `test_qa_touching_other_files_logs_forbidden_paths_with_their_count(capsys, logs_dir)` | L91 | 0 |
| `test_qa_attempt_logs_how_many_survivors_its_report_held` | `test_qa_attempt_logs_how_many_survivors_its_report_held(capsys, logs_dir, ports, seen)` | L103 | 0 |
| `test_other_attempts_log_only_the_attempt_and_the_first_run_of_mutation_is_attempt_zero` | `test_other_attempts_log_only_the_attempt_and_the_first_run_of_mutation_is_attempt_zero(capsys, logs_dir)` | L109 | 0 |
| `test_an_exhausted_qa_mutation_logs_the_last_score_and_the_survivors_left` | `test_an_exhausted_qa_mutation_logs_the_last_score_and_the_survivors_left(capsys, logs_dir)` | L120 | 0 |
| `test_an_exhausted_mutation_check_logs_the_score_of_the_report_qa_had` | `test_an_exhausted_mutation_check_logs_the_score_of_the_report_qa_had(capsys, logs_dir)` | L126 | 0 |
| `test_the_last_lines_after_an_escalation_name_the_stage_the_cause_and_the_numbers` | `test_the_last_lines_after_an_escalation_name_the_stage_the_cause_and_the_numbers(capsys, logs_dir, tmp_path, monkeypatch)` | L151 | 0 |
| `claude_ports` | `claude_ports(monkeypatch, usage)` | L170 | 2 |
| `reply_of_po` | `reply_of_po()` | L180 | 1 |
| `test_an_agent_call_logs_its_input_and_output_tokens_apart_with_the_cache_counted_once` | `test_an_agent_call_logs_its_input_and_output_tokens_apart_with_the_cache_counted_once(monkeypatch, tmp_path, logs_dir)` | L184 | 0 |
| `test_an_agent_call_without_a_reported_counter_logs_no_value_for_it_not_zero` | `test_an_agent_call_without_a_reported_counter_logs_no_value_for_it_not_zero(monkeypatch, tmp_path, logs_dir)` | L197 | 0 |
| `test_task_skipped_is_in_the_closed_log_vocabulary` | `test_task_skipped_is_in_the_closed_log_vocabulary()` | L209 | 0 |
| `test_a_skipped_task_logs_one_closed_word_event_and_no_free_text` | `test_a_skipped_task_logs_one_closed_word_event_and_no_free_text(capsys, logs_dir)` | L215 | 0 |
| `test_no_task_skipped_event_when_the_tests_were_red` | `test_no_task_skipped_event_when_the_tests_were_red(capsys, logs_dir)` | L223 | 0 |
| `test_the_development_doc_names_the_skip_event_and_the_flag` | `test_the_development_doc_names_the_skip_event_and_the_flag()` | L228 | 0 |
| `NoSurvivors.surviving_mutants` | `surviving_mutants(self, project, task)` | L98 | 20 |
| `MutmutPorts.__init__` | `__init__(self, monkeypatch, project, runner)` | L136 | 22 |
| `MutmutPorts.mutation_score` | `mutation_score(self, project, task)` | L141 | 50 |
| `MutmutPorts.surviving_mutants` | `surviving_mutants(self, project, task)` | L144 | 19 |
| `MutmutPorts.honoured_equivalents` | `honoured_equivalents(self, project, task)` | L147 | 5 |

### Types & Interfaces
- `type_alias CODES` (L44)

## [`tests/test_orchestrator_logs.py`](../tests/test_orchestrator_logs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `runs_dir` | `runs_dir(tmp_path, monkeypatch)` | L23 | 8 |
| `read` | `read(logs_dir, name)` | L27 | 107 |
| `call` | `call(capsys)` | L31 | 188 |
| `test_default_folder_is_logs_in_the_repo` | `test_default_folder_is_logs_in_the_repo(monkeypatch)` | L36 | 0 |
| `test_a_relative_override_becomes_absolute` | `test_a_relative_override_becomes_absolute(tmp_path, monkeypatch)` | L41 | 0 |
| `test_debug_log_traces_a_thread` | `test_debug_log_traces_a_thread(capsys, logs_dir)` | L47 | 0 |
| `test_questions_and_answers_are_not_logged` | `test_questions_and_answers_are_not_logged(capsys, logs_dir)` | L66 | 0 |
| `test_a_runtime_error_goes_to_both_logs_once` | `test_a_runtime_error_goes_to_both_logs_once(capsys, logs_dir)` | L77 | 0 |
| `break_runs_dir` | `break_runs_dir(tmp_path, monkeypatch)` | L96 | 2 |
| `test_an_error_before_the_graph_runs_is_logged` | `test_an_error_before_the_graph_runs_is_logged(tmp_path, monkeypatch, logs_dir)` | L103 | 0 |
| `test_escalation_status_is_logged_without_reason` | `test_escalation_status_is_logged_without_reason(capsys, logs_dir)` | L111 | 0 |
| `test_a_replay_is_logged_with_the_node_and_no_free_text` | `test_a_replay_is_logged_with_the_node_and_no_free_text(capsys, logs_dir)` | L118 | 0 |
| `test_a_refused_command_is_logged` | `test_a_refused_command_is_logged(logs_dir)` | L127 | 0 |
| `test_commands_log_once_without_leaking_records_after_success_or_failure` | `test_commands_log_once_without_leaking_records_after_success_or_failure(tmp_path, monkeypatch, capsys, logs_dir)` | L133 | 0 |
| `test_failed_subprocess_logs_counts_without_streams` | `test_failed_subprocess_logs_counts_without_streams(tmp_path, logs_dir)` | L162 | 0 |
| `test_the_claude_prompt_is_not_logged` | `test_the_claude_prompt_is_not_logged(monkeypatch, logs_dir)` | L180 | 0 |
| `claude_reply` | `claude_reply(result)` | L189 | 2 |
| `run_po` | `run_po(tmp_path)` | L194 | 2 |
| `test_agent_run_and_reply_are_logged_without_context` | `test_agent_run_and_reply_are_logged_without_context(tmp_path, monkeypatch, capsys, logs_dir)` | L199 | 0 |
| `test_an_unusable_agent_reply_logs_only_the_event` | `test_an_unusable_agent_reply_logs_only_the_event(tmp_path, monkeypatch, logs_dir, raw, error)` | L227 | 0 |
| `test_test_mutation_and_path_results_are_logged` | `test_test_mutation_and_path_results_are_logged(tmp_path, monkeypatch, logs_dir)` | L238 | 0 |
| `mutation_log` | `mutation_log(tmp_path, monkeypatch, logs_dir, killed, survived, no_tests, results, task)` | L272 | 4 |
| `test_mutation_log_counts_every_kind_with_score_and_threshold` | `test_mutation_log_counts_every_kind_with_score_and_threshold(tmp_path, monkeypatch, logs_dir)` | L280 | 0 |
| `test_mutants_log_identifiers_by_kind_without_diffs` | `test_mutants_log_identifiers_by_kind_without_diffs(tmp_path, monkeypatch, logs_dir)` | L288 | 0 |
| `test_more_than_twenty_remaining_mutants_log_twenty_and_the_rest_as_a_count` | `test_more_than_twenty_remaining_mutants_log_twenty_and_the_rest_as_a_count(tmp_path, monkeypatch, logs_dir)` | L298 | 0 |
| `test_an_identifier_outside_the_pattern_is_dropped_and_the_counts_stay` | `test_an_identifier_outside_the_pattern_is_dropped_and_the_counts_stay(tmp_path, monkeypatch, logs_dir, name)` | L309 | 0 |
| `folder_is_a_file` | `folder_is_a_file(path)` | L318 | 0 |
| `parent_is_read_only` | `parent_is_read_only(path)` | L322 | 0 |
| `debug_log_is_unwritable` | `debug_log_is_unwritable(path)` | L327 | 0 |
| `broken_logs` | `broken_logs(tmp_path, monkeypatch)` | L332 | 2 |
| `assert_one_warning` | `assert_one_warning(err, path)` | L346 | 3 |
| `test_a_command_runs_when_logs_cannot_be_written` | `test_a_command_runs_when_logs_cannot_be_written(capsys, broken_logs, break_it)` | L353 | 0 |
| `test_an_unwritable_errors_log_keeps_the_original_error` | `test_an_unwritable_errors_log_keeps_the_original_error(capsys, broken_logs)` | L365 | 0 |
| `test_a_removed_logs_folder_keeps_the_original_error` | `test_a_removed_logs_folder_keeps_the_original_error(capsys, logs_dir)` | L375 | 0 |
| `test_a_failing_close_keeps_the_original_error` | `test_a_failing_close_keeps_the_original_error(capsys, monkeypatch)` | L383 | 0 |
| `test_records_stay_away_from_root_handlers` | `test_records_stay_away_from_root_handlers()` | L396 | 0 |
| `test_a_rejected_path_check_logs_no_paths` | `test_a_rejected_path_check_logs_no_paths(capsys, logs_dir, changed)` | L410 | 0 |

## [`tests/test_orchestrator_mutation.py`](../tests/test_orchestrator_mutation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_project` | `make_project(tmp_path, pyproject)` | L27 | 113 |
| `stats` | `stats()` | L40 | 53 |
| `report` | `report()` | L45 | 11 |
| `canned` | `canned(found, results, diffs)` | L49 | 4 |
| `fake` | `fake(monkeypatch)` | L58 | 50 |
| `test_score_scoped_total_is_ignored` | `test_score_scoped_total_is_ignored(tmp_path, fake)` | L69 | 0 |
| `test_score_counts_timeout_suspicious_and_no_tests_against` | `test_score_counts_timeout_suspicious_and_no_tests_against(tmp_path, fake)` | L75 | 0 |
| `test_nothing_run_in_the_configured_sources_is_a_gap_and_no_score_of_one` | `test_nothing_run_in_the_configured_sources_is_a_gap_and_no_score_of_one(tmp_path, fake)` | L80 | 0 |
| `test_failed_mutmut_run_raises_instead_of_scoring_one` | `test_failed_mutmut_run_raises_instead_of_scoring_one(tmp_path, fake)` | L91 | 0 |
| `test_no_mutants_reported_by_mutmut_is_a_gap_naming_the_files` | `test_no_mutants_reported_by_mutmut_is_a_gap_naming_the_files(tmp_path, fake)` | L97 | 0 |
| `test_changed_sources_outside_source_paths_are_a_gap_not_a_silent_one` | `test_changed_sources_outside_source_paths_are_a_gap_not_a_silent_one(tmp_path, fake)` | L107 | 0 |
| `test_files_outside_source_paths_are_listed_even_when_some_are_inside_but_not_run` | `test_files_outside_source_paths_are_listed_even_when_some_are_inside_but_not_run(tmp_path, fake)` | L122 | 0 |
| `test_no_changed_source_files_scores_one_has_no_gap_and_starts_no_container` | `test_no_changed_source_files_scores_one_has_no_gap_and_starts_no_container(tmp_path, fake)` | L135 | 0 |
| `test_changed_empty_py_files_only_are_no_gap` | `test_changed_empty_py_files_only_are_no_gap(tmp_path, fake, content)` | L146 | 0 |
| `test_an_empty_py_file_is_not_named_in_the_gap_of_the_others` | `test_an_empty_py_file_is_not_named_in_the_gap_of_the_others(tmp_path, fake)` | L158 | 0 |
| `test_some_mutants_ran_is_no_gap` | `test_some_mutants_ran_is_no_gap(tmp_path, fake)` | L168 | 0 |
| `test_the_gap_reads_the_last_run_without_starting_another_container` | `test_the_gap_reads_the_last_run_without_starting_another_container(tmp_path, fake)` | L176 | 0 |
| `test_a_survivor_of_the_changed_function_keeps_its_name_and_there_is_no_gap` | `test_a_survivor_of_the_changed_function_keeps_its_name_and_there_is_no_gap(tmp_path, fake)` | L186 | 0 |
| `test_mutmut_runs_in_the_container_with_the_globs_and_the_30_minute_cap` | `test_mutmut_runs_in_the_container_with_the_globs_and_the_30_minute_cap(tmp_path, fake)` | L196 | 0 |
| `test_package_init_and_several_files_become_globs` | `test_package_init_and_several_files_become_globs(tmp_path, fake)` | L214 | 0 |
| `test_source_paths_match_whole_paths` | `test_source_paths_match_whole_paths(tmp_path, fake, configured, outside)` | L225 | 0 |
| `test_missing_mutmut_config_raises` | `test_missing_mutmut_config_raises(tmp_path, fake)` | L233 | 0 |
| `test_unusable_stats_raise_a_clear_error` | `test_unusable_stats_raise_a_clear_error(tmp_path, fake, found)` | L242 | 0 |
| `test_a_container_cut_after_the_cap_is_a_failed_mutation_run` | `test_a_container_cut_after_the_cap_is_a_failed_mutation_run(tmp_path, fake)` | L248 | 0 |
| `symlink_report` | `symlink_report(out)` | L254 | 0 |
| `test_an_unusable_report_is_a_failed_mutation_run_that_does_not_echo_it` | `test_an_unusable_report_is_a_failed_mutation_run_that_does_not_echo_it(tmp_path, monkeypatch, kwargs, why)` | L273 | 0 |
| `test_a_missing_image_is_a_sandbox_error_and_no_container_starts` | `test_a_missing_image_is_a_sandbox_error_and_no_container_starts(tmp_path, fake, monkeypatch)` | L282 | 0 |
| `test_a_docker_failure_during_the_run_is_a_sandbox_error` | `test_a_docker_failure_during_the_run_is_a_sandbox_error(tmp_path, monkeypatch)` | L294 | 0 |
| `test_the_project_is_never_run_on_the_host` | `test_the_project_is_never_run_on_the_host(tmp_path, fake, monkeypatch)` | L303 | 0 |
| `test_survivors_from_the_report_and_the_container_runs_once` | `test_survivors_from_the_report_and_the_container_runs_once(tmp_path, fake)` | L316 | 0 |
| `test_segfault_and_interrupted_count_against_the_score` | `test_segfault_and_interrupted_count_against_the_score(tmp_path, fake)` | L329 | 0 |
| `test_a_run_that_only_crashes_scores_zero` | `test_a_run_that_only_crashes_scores_zero(tmp_path, fake, status)` | L335 | 0 |
| `test_crashed_mutants_are_listed_as_survivors` | `test_crashed_mutants_are_listed_as_survivors(tmp_path, fake, status, line)` | L342 | 0 |
| `test_a_survivor_without_a_diff_has_an_empty_one_and_lines_that_are_not_survivors_are_ignored` | `test_a_survivor_without_a_diff_has_an_empty_one_and_lines_that_are_not_survivors_are_ignored(tmp_path, fake)` | L350 | 0 |
| `test_what_the_container_reports_is_cut_before_it_reaches_qa` | `test_what_the_container_reports_is_cut_before_it_reaches_qa(tmp_path, fake)` | L359 | 0 |
| `test_only_the_first_survivors_of_the_report_reach_qa` | `test_only_the_first_survivors_of_the_report_reach_qa(tmp_path, fake, monkeypatch)` | L368 | 0 |
| `test_real_mutmut_in_the_container_on_a_project` | `test_real_mutmut_in_the_container_on_a_project(monkeypatch)` | L380 | 0 |
| `equivalent_task` | `equivalent_task()` | L396 | 20 |
| `test_an_approved_equivalent_survivor_is_not_counted` | `test_an_approved_equivalent_survivor_is_not_counted(tmp_path, fake)` | L400 | 0 |
| `test_an_approved_no_tests_mutant_is_not_counted` | `test_an_approved_no_tests_mutant_is_not_counted(tmp_path, fake)` | L407 | 0 |
| `test_without_approved_mutants_the_score_is_unchanged` | `test_without_approved_mutants_the_score_is_unchanged(tmp_path, fake)` | L414 | 0 |
| `test_an_approved_name_that_is_no_survivor_changes_nothing` | `test_an_approved_name_that_is_no_survivor_changes_nothing(tmp_path, fake)` | L421 | 0 |
| `test_all_survivors_equivalent_scores_one` | `test_all_survivors_equivalent_scores_one(tmp_path, fake)` | L428 | 0 |
| `test_approved_mutants_are_not_shown_to_qa_again` | `test_approved_mutants_are_not_shown_to_qa_again(tmp_path, fake)` | L435 | 0 |
| `info_level` | `info_level(caplog)` | L443 | 0 |
| `mutation_lines` | `mutation_lines(caplog)` | L447 | 3 |
| `test_the_measurement_log_counts_exclude_the_approved_and_name_how_many_there_are` | `test_the_measurement_log_counts_exclude_the_approved_and_name_how_many_there_are(tmp_path, fake, caplog)` | L452 | 0 |
| `test_a_run_without_approvals_logs_approved_zero_and_no_ids` | `test_a_run_without_approvals_logs_approved_zero_and_no_ids(tmp_path, fake, caplog)` | L466 | 0 |
| `test_the_approved_ids_in_the_log_are_capped` | `test_the_approved_ids_in_the_log_are_capped(tmp_path, fake, monkeypatch, caplog)` | L473 | 0 |
| `survivor_lines` | `survivor_lines(count, status)` | L486 | 12 |
| `names` | `names(count)` | L490 | 16 |
| `test_nothing_killed_and_everything_approved_scores_zero_not_one` | `test_nothing_killed_and_everything_approved_scores_zero_not_one(tmp_path, fake)` | L494 | 0 |
| `test_nothing_killed_keeps_the_approved_mutants_as_survivors` | `test_nothing_killed_keeps_the_approved_mutants_as_survivors(tmp_path, fake)` | L501 | 0 |
| `test_exactly_thirty_percent_approved_is_honoured` | `test_exactly_thirty_percent_approved_is_honoured(tmp_path, fake)` | L508 | 0 |
| `test_thirty_one_percent_approved_is_not_honoured` | `test_thirty_one_percent_approved_is_not_honoured(tmp_path, fake)` | L515 | 0 |
| `test_thirty_percent_of_a_hundred_is_honoured` | `test_thirty_percent_of_a_hundred_is_honoured(tmp_path, fake)` | L522 | 0 |
| `test_over_the_limit_the_approved_mutants_stay_survivors` | `test_over_the_limit_the_approved_mutants_stay_survivors(tmp_path, fake)` | L529 | 0 |
| `test_the_limit_counts_all_mutants_that_ran_including_no_tests_and_the_approved` | `test_the_limit_counts_all_mutants_that_ran_including_no_tests_and_the_approved(tmp_path, fake)` | L538 | 0 |
| `test_names_that_are_no_survivor_do_not_count_toward_the_limit` | `test_names_that_are_no_survivor_do_not_count_toward_the_limit(tmp_path, fake)` | L551 | 0 |
| `test_no_mutant_ran_with_approvals_is_a_gap_without_dividing_by_zero` | `test_no_mutant_ran_with_approvals_is_a_gap_without_dividing_by_zero(tmp_path, fake)` | L557 | 0 |
| `test_the_honoured_ids_are_those_the_score_excluded` | `test_the_honoured_ids_are_those_the_score_excluded(tmp_path, fake)` | L566 | 0 |
| `test_nothing_is_honoured_when_the_limit_is_exceeded` | `test_nothing_is_honoured_when_the_limit_is_exceeded(tmp_path, fake)` | L576 | 0 |
| `test_nothing_is_honoured_when_nothing_was_killed` | `test_nothing_is_honoured_when_nothing_was_killed(tmp_path, fake)` | L585 | 0 |
| `test_without_approvals_nothing_is_honoured` | `test_without_approvals_nothing_is_honoured(tmp_path, fake)` | L594 | 0 |

### Types & Interfaces
- `type_alias CONFIG` (L18)
- `type_alias TASK` (L19)
- `type_alias RESULTS` (L21)
- `type_alias DIFFS` (L23)
- `type_alias TWO_SURVIVORS` (L392)
- `type_alias THREE_LOST` (L393)

## [`tests/test_orchestrator_replay.py`](../tests/test_orchestrator_replay.py)

### Classes
- **`class UsagePorts`** (L148)
  *FakePorts whose calls report the usage scripted per (role, stage); none left: unknown.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `drive` | `drive(graph, config, step, replies)` | L12 | 35 |
| `test_replay_of_exhausted_qa_mutation_reruns_mutation_and_gives_qa_the_new_report` | `test_replay_of_exhausted_qa_mutation_reruns_mutation_and_gives_qa_the_new_report()` | L29 | 0 |
| `test_every_escalation_names_a_node_that_continues_the_thread` | `test_every_escalation_names_a_node_that_continues_the_thread(name)` | L72 | 0 |
| `test_replay_without_a_fix_escalates_again_after_three_more_attempts` | `test_replay_without_a_fix_escalates_again_after_three_more_attempts(scripted, role_stage, runs)` | L90 | 0 |
| `test_replay_with_no_task_ready_escalates_again_with_the_same_reason` | `test_replay_with_no_task_ready_escalates_again_with_the_same_reason()` | L100 | 0 |
| `test_the_run_profile_survives_an_escalation_and_a_reopened_sqlite_checkpoint` | `test_the_run_profile_survives_an_escalation_and_a_reopened_sqlite_checkpoint(tmp_path)` | L114 | 0 |
| `profile` | `profile(provider)` | L134 | 22 |
| `entry` | `entry(provider, model, input_tokens, output_tokens)` | L143 | 9 |
| `test_a_call_saves_input_and_output_apart_with_the_provider_and_model_of_its_role` | `test_a_call_saves_input_and_output_apart_with_the_provider_and_model_of_its_role()` | L161 | 0 |
| `test_calls_of_one_stage_on_the_same_provider_and_model_are_summed_into_one_entry` | `test_calls_of_one_stage_on_the_same_provider_and_model_are_summed_into_one_entry()` | L172 | 0 |
| `test_a_call_without_a_reported_counter_is_unknown_not_zero` | `test_a_call_without_a_reported_counter_is_unknown_not_zero()` | L182 | 0 |
| `test_one_unknown_call_makes_the_sum_of_that_counter_unknown_and_keeps_the_other` | `test_one_unknown_call_makes_the_sum_of_that_counter_unknown_and_keeps_the_other()` | L193 | 0 |
| `test_calls_after_a_manual_provider_switch_are_saved_under_the_new_provider_and_model` | `test_calls_after_a_manual_provider_switch_are_saved_under_the_new_provider_and_model()` | L203 | 0 |
| `test_a_failed_call_adds_no_usage` | `test_a_failed_call_adds_no_usage()` | L222 | 0 |
| `test_a_role_without_a_saved_model_or_a_run_without_a_profile_keeps_the_model_unknown` | `test_a_role_without_a_saved_model_or_a_run_without_a_profile_keeps_the_model_unknown()` | L233 | 0 |
| `test_an_escalation_keeps_the_usage_detail_of_the_attempts_made` | `test_an_escalation_keeps_the_usage_detail_of_the_attempts_made()` | L245 | 0 |
| `test_a_checkpoint_with_only_the_old_totals_is_read_and_continued` | `test_a_checkpoint_with_only_the_old_totals_is_read_and_continued()` | L255 | 0 |
| `test_the_usage_detail_survives_a_reopened_sqlite_checkpoint` | `test_the_usage_detail_survives_a_reopened_sqlite_checkpoint(tmp_path)` | L268 | 0 |
| `UsagePorts.__init__` | `__init__(self, usages)` | L151 | 22 |
| `UsagePorts.run_agent` | `run_agent(self, role, stage, context)` | L155 | 81 |

### Types & Interfaces
- `type_alias START` (L25)
- `type_alias CONFIG` (L26)
- `type_alias BAD_CHECK` (L48)
- `type_alias BAD_VERIFY` (L49)
- `type_alias TIMES_ASKED` (L50)
- `type_alias ANSWER` (L51)
- `type_alias ESCALATIONS` (L54)
- `type_alias QUESTION_ANSWERS` (L68)
- `type_alias CODEX_PROFILE` (L110)
- `type_alias CLAUDE_P` (L139)
- `type_alias CODEX_P` (L140)

## [`tests/test_orchestrator_replies.py`](../tests/test_orchestrator_replies.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_every_agent_call_gets_its_reply_format` | `test_every_agent_call_gets_its_reply_format()` | L22 | 0 |
| `bad` | `bad(role, stage)` | L36 | 1 |
| `without` | `without(role, stage, key)` | L40 | 1 |
| `item` | `item()` | L46 | 4 |
| `test_bad_reply_stops_the_run_with_the_reply_text` | `test_bad_reply_stops_the_run_with_the_reply_text(name)` | L92 | 0 |
| `test_returned_path_must_be_a_file_in_the_project` | `test_returned_path_must_be_a_file_in_the_project(role, stage, path)` | L107 | 0 |
| `test_invalid_files_rejects_missing_directory_and_escaping_paths` | `test_invalid_files_rejects_missing_directory_and_escaping_paths(tmp_path)` | L117 | 0 |
| `test_non_json_reply_text_is_not_in_the_error` | `test_non_json_reply_text_is_not_in_the_error()` | L128 | 0 |
| `cli` | `cli(capsys)` | L136 | 7 |
| `test_retry_reruns_the_failed_node_with_the_stored_answers` | `test_retry_reruns_the_failed_node_with_the_stored_answers(tmp_path, monkeypatch, capsys)` | L142 | 0 |
| `test_failed_start_prints_the_thread_to_retry` | `test_failed_start_prints_the_thread_to_retry(tmp_path, monkeypatch, capsys)` | L162 | 0 |
| `test_retry_reruns_a_failed_gate_node` | `test_retry_reruns_a_failed_gate_node(tmp_path, monkeypatch, capsys)` | L171 | 0 |
| `test_retry_is_refused_when_nothing_failed` | `test_retry_is_refused_when_nothing_failed(tmp_path, monkeypatch, capsys)` | L196 | 0 |

### Types & Interfaces
- `type_alias STAGES` (L11)
- `type_alias BAD` (L50)

## [`tests/test_orchestrator_stages.py`](../tests/test_orchestrator_stages.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `minimal_state` | `minimal_state(name)` | L100 | 6 |
| `saved_stage` | `saved_stage(name, state)` | L104 | 6 |
| `test_a_missing_or_blank_state_key_fails_the_stage_before_any_port_call` | `test_a_missing_or_blank_state_key_fails_the_stage_before_any_port_call(name, key, bad)` | L112 | 0 |
| `test_a_saved_stage_runs_on_just_its_required_state` | `test_a_saved_stage_runs_on_just_its_required_state(name, scripted, changes, destination)` | L124 | 0 |
| `test_a_thread_saved_without_reviews_still_opens_its_pr_with_an_empty_history` | `test_a_thread_saved_without_reviews_still_opens_its_pr_with_an_empty_history()` | L135 | 0 |
| `test_the_missing_keys_of_a_saved_stage_are_named_together` | `test_the_missing_keys_of_a_saved_stage_are_named_together()` | L151 | 0 |
| `test_next_task_resets_already_green_for_the_new_task` | `test_next_task_resets_already_green_for_the_new_task()` | L160 | 0 |
| `test_a_skipped_task_is_added_to_merged_and_skipped_of_the_saved_state` | `test_a_skipped_task_is_added_to_merged_and_skipped_of_the_saved_state()` | L166 | 0 |
| `test_next_task_records_whether_its_branch_carries_the_docs_commit` | `test_next_task_records_whether_its_branch_carries_the_docs_commit(committed, expected)` | L178 | 0 |

### Types & Interfaces
- `type_alias STATE` (L10)
- `type_alias MISSING` (L16)
- `type_alias CONFIG` (L17)
- `type_alias STAGES` (L20)
- `type_alias INVALID_VALUES` (L53)
- `type_alias BAD_STATES` (L54)
- `type_alias BRANCHES` (L63)
- `type_alias RUNS` (L76)
- `type_alias GAP` (L80)
- `type_alias GREEN` (L83)

## [`tests/test_orchestrator_workspace.py`](../tests/test_orchestrator_workspace.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_context_in_priority_order_with_headings` | `test_context_in_priority_order_with_headings()` | L20 | 0 |
| `test_context_without_project_agents` | `test_context_without_project_agents()` | L27 | 0 |
| `test_load_context_reads_files` | `test_load_context_reads_files(tmp_path, monkeypatch)` | L33 | 0 |
| `test_load_context_missing_global_fails_loud` | `test_load_context_missing_global_fails_loud(tmp_path, monkeypatch)` | L42 | 0 |
| `test_global_agents_file_exists_and_is_short` | `test_global_agents_file_exists_and_is_short()` | L48 | 0 |
| `make_project` | `make_project(root)` | L53 | 113 |
| `tree` | `tree(root)` | L63 | 5 |
| `test_copy_out_drops_git_tests_and_venv` | `test_copy_out_drops_git_tests_and_venv(tmp_path)` | L67 | 0 |
| `test_copy_back_applies_allowed_changes` | `test_copy_back_applies_allowed_changes(tmp_path)` | L74 | 0 |
| `test_copy_back_reports_test_and_protected_changes` | `test_copy_back_reports_test_and_protected_changes(tmp_path)` | L89 | 0 |
| `test_claude_command_uses_given_settings` | `test_claude_command_uses_given_settings(tmp_path)` | L113 | 0 |
| `test_parse_porcelain_includes_untracked_deletions_and_renames` | `test_parse_porcelain_includes_untracked_deletions_and_renames()` | L119 | 0 |
| `fake_git` | `fake_git(monkeypatch, head)` | L124 | 3 |
| `test_start_branch_from_up_to_date_default` | `test_start_branch_from_up_to_date_default(monkeypatch)` | L136 | 0 |
| `fake_git_on` | `fake_git_on(monkeypatch, current)` | L147 | 3 |
| `test_off_default_branch_names_the_branch_unless_it_is_the_default` | `test_off_default_branch_names_the_branch_unless_it_is_the_default(monkeypatch, current, expected)` | L159 | 0 |
| `test_start_branch_from_the_current_branch_when_it_is_the_base` | `test_start_branch_from_the_current_branch_when_it_is_the_base(monkeypatch)` | L165 | 0 |
| `test_start_branch_returns_to_the_base_after_an_earlier_task` | `test_start_branch_returns_to_the_base_after_an_earlier_task(monkeypatch)` | L172 | 0 |
| `test_open_pr_targets_the_base` | `test_open_pr_targets_the_base(tmp_path, monkeypatch)` | L181 | 0 |
| `test_start_branch_without_origin_head_fails_clearly` | `test_start_branch_without_origin_head_fails_clearly(monkeypatch)` | L190 | 0 |
| `test_start_branch_on_real_repo_with_local_origin` | `test_start_branch_on_real_repo_with_local_origin(tmp_path)` | L197 | 0 |
| `test_make_tests_tool_is_allowed_by_the_launch_command_not_settings` | `test_make_tests_tool_is_allowed_by_the_launch_command_not_settings()` | L214 | 0 |
| `test_roles_that_write_tasks_get_the_task_template` | `test_roles_that_write_tasks_get_the_task_template(tmp_path, role, stage)` | L225 | 0 |
| `test_other_stages_get_no_task_template` | `test_other_stages_get_no_task_template(tmp_path, role, stage)` | L234 | 0 |
| `git` | `git(cwd)` | L238 | 29 |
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
| `put` | `put(project, name, text)` | L393 | 30 |
| `test_snapshot_of_a_clean_project_is_empty` | `test_snapshot_of_a_clean_project_is_empty(tmp_path, monkeypatch)` | L398 | 0 |
| `test_snapshot_lists_changed_untracked_and_ignored_files_by_content` | `test_snapshot_lists_changed_untracked_and_ignored_files_by_content(tmp_path, monkeypatch)` | L402 | 0 |
| `test_snapshot_changes_when_a_file_that_was_there_is_rewritten` | `test_snapshot_changes_when_a_file_that_was_there_is_rewritten(tmp_path, monkeypatch, name)` | L421 | 0 |
| `test_snapshot_skips_venvs_and_caches` | `test_snapshot_skips_venvs_and_caches(tmp_path, monkeypatch)` | L429 | 0 |
| `pr_repo` | `pr_repo(tmp_path)` | L438 | 5 |
| `tip` | `tip(repo, ref)` | L457 | 5 |
| `default_branch_repo` | `default_branch_repo(tmp_path)` | L462 | 2 |
| `current_branch` | `current_branch(repo)` | L481 | 2 |
| `test_switch_to_default_leaves_the_default_branch_and_pulls_it` | `test_switch_to_default_leaves_the_default_branch_and_pulls_it(tmp_path)` | L486 | 0 |
| `test_switch_to_default_refused_keeps_the_branch_and_the_edited_file` | `test_switch_to_default_refused_keeps_the_branch_and_the_edited_file(tmp_path)` | L497 | 0 |
| `test_switch_to_default_runs_switch_then_pull_without_force` | `test_switch_to_default_runs_switch_then_pull_without_force(monkeypatch)` | L506 | 0 |
| `test_switch_branch_takes_the_commits_added_on_the_remote` | `test_switch_branch_takes_the_commits_added_on_the_remote(tmp_path)` | L516 | 0 |
| `test_switch_branch_fails_on_a_diverged_branch_and_keeps_local_commits` | `test_switch_branch_fails_on_a_diverged_branch_and_keeps_local_commits(tmp_path)` | L524 | 0 |
| `fake_gh` | `fake_gh(monkeypatch, state)` | L538 | 3 |
| `open_pr_with_a_new_commit` | `open_pr_with_a_new_commit(work)` | L555 | 2 |
| `test_open_pr_pushes_and_returns_the_url` | `test_open_pr_pushes_and_returns_the_url(tmp_path, monkeypatch, state, creations)` | L563 | 0 |
| `test_open_pr_refuses_a_finished_pr_without_pushing` | `test_open_pr_refuses_a_finished_pr_without_pushing(tmp_path, monkeypatch, state)` | L572 | 0 |
| `test_copy_back_rejects_changes_of_the_path_rules` | `test_copy_back_rejects_changes_of_the_path_rules(tmp_path, change)` | L582 | 0 |
| `test_copy_back_rejects_environment_folders_at_any_depth` | `test_copy_back_rejects_environment_folders_at_any_depth(tmp_path, rel)` | L598 | 0 |
| `test_orchestrator_git_runs_no_hooks_of_the_project` | `test_orchestrator_git_runs_no_hooks_of_the_project(tmp_path, monkeypatch)` | L610 | 0 |
| `test_copy_back_reports_developer_changes_to_tasks_and_factory_docs` | `test_copy_back_reports_developer_changes_to_tasks_and_factory_docs(tmp_path)` | L634 | 0 |
| `test_copy_back_still_copies_other_docs_and_code_folders` | `test_copy_back_still_copies_other_docs_and_code_folders(tmp_path)` | L657 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L16)
- `type_alias GIT` (L17)
- `type_alias TEMPLATE` (L221)
- `type_alias PR_URL` (L535)

## [`tests/test_path_rules.py`](../tests/test_path_rules.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_qa_stages_may_change_only_test_paths` | `test_qa_stages_may_change_only_test_paths(stage)` | L8 | 0 |
| `test_developer_may_change_neither_tests_nor_protected_paths` | `test_developer_may_change_neither_tests_nor_protected_paths()` | L13 | 0 |
| `test_an_unknown_stage_is_an_error_not_a_default` | `test_an_unknown_stage_is_an_error_not_a_default()` | L20 | 0 |

## [`tests/test_pr_verdict.py`](../tests/test_pr_verdict.py)

### Classes
- **`class Inner`** (L562)
- **`class Gh`** (L576)
  *A fake `run`: `gh pr view` lists the comments posted so far, `gh pr comment` adds one.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `review_of` | `review_of(summary, verdict, blocking, non_blocking)` | L31 | 9 |
| `task_of` | `task_of()` | L36 | 13 |
| `task_with` | `task_with(summary, verdict, blocking, non_blocking)` | L40 | 25 |
| `code_span` | `code_span(text)` | L45 | 7 |
| `test_the_limits_are_fixed` | `test_the_limits_are_fixed()` | L51 | 0 |
| `test_the_heading_names_the_verdict_and_the_stage_line_the_task` | `test_the_heading_names_the_verdict_and_the_stage_line_the_task(verdict)` | L57 | 0 |
| `test_the_summary_and_remarks_are_listed_each_in_a_code_span` | `test_the_summary_and_remarks_are_listed_each_in_a_code_span()` | L65 | 0 |
| `test_an_empty_list_is_omitted` | `test_an_empty_list_is_omitted()` | L76 | 0 |
| `test_text_outside_the_reviews_and_the_task_identity_never_reaches_the_comment` | `test_text_outside_the_reviews_and_the_task_identity_never_reaches_the_comment()` | L84 | 0 |
| `numbered` | `numbered(n)` | L92 | 3 |
| `test_every_round_is_headed_with_its_index_the_total_and_its_verdict_oldest_first` | `test_every_round_is_headed_with_its_index_the_total_and_its_verdict_oldest_first()` | L97 | 0 |
| `test_the_headline_is_the_last_round_not_the_worst_one` | `test_the_headline_is_the_last_round_not_the_worst_one()` | L111 | 0 |
| `test_only_the_last_five_rounds_are_shown_with_a_line_for_the_earlier_ones` | `test_only_the_last_five_rounds_are_shown_with_a_line_for_the_earlier_ones()` | L117 | 0 |
| `test_exactly_five_rounds_are_all_shown` | `test_exactly_five_rounds_are_all_shown()` | L127 | 0 |
| `test_invalid_rounds_are_skipped_and_the_numbering_counts_the_valid_ones` | `test_invalid_rounds_are_skipped_and_the_numbering_counts_the_valid_ones()` | L132 | 0 |
| `test_a_history_of_only_invalid_rounds_renders_nothing` | `test_a_history_of_only_invalid_rounds_renders_nothing()` | L139 | 0 |
| `test_the_body_stays_bounded_with_the_worst_case_input` | `test_the_body_stays_bounded_with_the_worst_case_input()` | L144 | 0 |
| `test_a_missing_or_malformed_history_renders_nothing_and_never_raises` | `test_a_missing_or_malformed_history_renders_nothing_and_never_raises(name)` | L177 | 0 |
| `test_the_old_single_review_key_is_not_read` | `test_the_old_single_review_key_is_not_read()` | L184 | 0 |
| `test_backticks_become_apostrophes_so_the_code_span_cannot_be_closed` | `test_backticks_become_apostrophes_so_the_code_span_cannot_be_closed()` | L190 | 0 |
| `test_line_breaks_and_control_characters_are_removed` | `test_line_breaks_and_control_characters_are_removed()` | L196 | 0 |
| `test_markdown_and_mention_tricks_stay_inside_code_spans` | `test_markdown_and_mention_tricks_stay_inside_code_spans()` | L203 | 0 |
| `every_line_is_known` | `every_line_is_known(body)` | L217 | 2 |
| `test_no_reviewer_text_creates_a_line_of_its_own` | `test_no_reviewer_text_creates_a_line_of_its_own(text)` | L234 | 0 |
| `test_a_summary_at_the_limit_is_whole_and_longer_is_cut_to_the_limit_with_dots` | `test_a_summary_at_the_limit_is_whole_and_longer_is_cut_to_the_limit_with_dots()` | L241 | 0 |
| `test_a_remark_is_cut_to_its_own_limit` | `test_a_remark_is_cut_to_its_own_limit()` | L248 | 0 |
| `test_the_text_is_cleaned_before_it_is_cut` | `test_the_text_is_cleaned_before_it_is_cut()` | L254 | 0 |
| `test_ten_thousand_remarks_show_ten_and_count_the_rest` | `test_ten_thousand_remarks_show_ten_and_count_the_rest()` | L259 | 0 |
| `test_exactly_ten_remarks_are_all_shown_without_a_rest_line` | `test_exactly_ten_remarks_are_all_shown_without_a_rest_line()` | L268 | 0 |
| `test_items_that_are_no_text_are_ignored` | `test_items_that_are_no_text_are_ignored()` | L275 | 0 |
| `project` | `project(tmp_path)` | L289 | 43 |
| `material` | `material(project)` | L309 | 0 |
| `test_a_test_path_name_or_identifier_is_replaced_in_place` | `test_a_test_path_name_or_identifier_is_replaced_in_place(material, text, left)` | L319 | 0 |
| `test_a_verbatim_test_line_blanks_the_whole_text_whatever_the_spacing` | `test_a_verbatim_test_line_blanks_the_whole_text_whatever_the_spacing(material)` | L325 | 0 |
| `test_ordinary_text_short_lines_non_test_files_and_skipped_dirs_stay` | `test_ordinary_text_short_lines_non_test_files_and_skipped_dirs_stay(material, text)` | L336 | 0 |
| `test_redaction_is_idempotent` | `test_redaction_is_idempotent(material)` | L340 | 0 |
| `test_no_tests_a_missing_project_or_an_unreadable_file_means_no_redaction` | `test_no_tests_a_missing_project_or_an_unreadable_file_means_no_redaction(tmp_path)` | L345 | 0 |
| `test_a_huge_test_file_does_not_break_the_collection` | `test_a_huge_test_file_does_not_break_the_collection(project)` | L359 | 0 |
| `posted` | `posted(gh)` | L365 | 2 |
| `test_the_posted_comment_holds_no_hostile_test_material` | `test_the_posted_comment_holds_no_hostile_test_material(project, gh)` | L370 | 0 |
| `test_redaction_comes_before_the_cut` | `test_redaction_comes_before_the_cut(project, gh)` | L388 | 0 |
| `fullwidth` | `fullwidth(text)` | L396 | 2 |
| `test_names_and_paths_match_without_case_and_in_nfkc_form` | `test_names_and_paths_match_without_case_and_in_nfkc_form(material, text, left)` | L409 | 0 |
| `test_a_verbatim_test_line_matches_without_case_and_in_nfkc_form` | `test_a_verbatim_test_line_matches_without_case_and_in_nfkc_form(material, variant)` | L415 | 0 |
| `named` | `named(tmp_path)` | L420 | 0 |
| `test_generic_short_and_non_python_names_are_not_redacted` | `test_generic_short_and_non_python_names_are_not_redacted(named, text)` | L435 | 0 |
| `test_a_python_test_file_name_is_redacted` | `test_a_python_test_file_name_is_redacted(named, text)` | L440 | 0 |
| `test_names_match_only_on_boundaries` | `test_names_match_only_on_boundaries(named, text)` | L446 | 0 |
| `test_identifiers_match_only_on_identifier_boundaries` | `test_identifiers_match_only_on_identifier_boundaries(named, text, expected)` | L457 | 0 |
| `test_environment_and_cache_directories_are_not_walked` | `test_environment_and_cache_directories_are_not_walked(tmp_path, skipped)` | L466 | 0 |
| `test_skipped_directories_do_not_use_up_the_file_cap` | `test_skipped_directories_do_not_use_up_the_file_cap(tmp_path)` | L475 | 0 |
| `test_a_symlinked_test_file_is_not_followed` | `test_a_symlinked_test_file_is_not_followed(tmp_path)` | L487 | 0 |
| `test_a_fifo_named_like_a_test_does_not_hang_the_collection` | `test_a_fifo_named_like_a_test_does_not_hang_the_collection(tmp_path)` | L498 | 0 |
| `counting` | `counting(monkeypatch)` | L516 | 0 |
| `test_the_test_material_is_not_collected_when_nothing_will_be_rendered` | `test_the_test_material_is_not_collected_when_nothing_will_be_rendered(project, gh, counting, task)` | L535 | 0 |
| `test_the_test_material_is_collected_once_when_something_is_rendered` | `test_the_test_material_is_collected_once_when_something_is_rendered(project, gh, counting)` | L541 | 0 |
| `test_only_the_rendered_rounds_and_remarks_are_redacted` | `test_only_the_rendered_rounds_and_remarks_are_redacted(project, gh, counting)` | L546 | 0 |
| `gh` | `gh(monkeypatch)` | L606 | 0 |
| `test_every_other_port_is_delegated_to_the_inner_ports` | `test_every_other_port_is_delegated_to_the_inner_ports()` | L612 | 0 |
| `test_open_pr_gives_the_inner_ports_the_same_arguments_and_returns_its_url` | `test_open_pr_gives_the_inner_ports_the_same_arguments_and_returns_its_url(gh, base)` | L622 | 0 |
| `test_the_comment_is_posted_with_gh_after_listing_the_existing_ones` | `test_the_comment_is_posted_with_gh_after_listing_the_existing_ones(gh)` | L629 | 0 |
| `test_an_unparsable_listing_still_posts` | `test_an_unparsable_listing_still_posts(monkeypatch, bad)` | L642 | 0 |
| `test_a_failed_listing_command_still_posts` | `test_a_failed_listing_command_still_posts(monkeypatch)` | L649 | 0 |
| `test_a_comment_with_the_same_body_is_not_posted_again` | `test_a_comment_with_the_same_body_is_not_posted_again(gh)` | L656 | 0 |
| `test_another_body_is_posted_next_to_the_old_comment` | `test_another_body_is_posted_next_to_the_old_comment(gh)` | L663 | 0 |
| `test_without_a_valid_review_no_command_runs` | `test_without_a_valid_review_no_command_runs(gh, task)` | L674 | 0 |
| `test_a_failed_post_leaves_one_fixed_line_on_stderr_without_reviewer_text` | `test_a_failed_post_leaves_one_fixed_line_on_stderr_without_reviewer_text(monkeypatch, capsys)` | L683 | 0 |
| `test_nothing_is_written_when_the_comment_is_posted_skipped_or_a_duplicate` | `test_nothing_is_written_when_the_comment_is_posted_skipped_or_a_duplicate(gh, capsys)` | L690 | 0 |
| `test_a_failed_post_does_not_fail_the_stage_and_logs_only_the_event` | `test_a_failed_post_does_not_fail_the_stage_and_logs_only_the_event(monkeypatch, caplog)` | L698 | 0 |
| `test_the_comment_text_is_never_logged_on_success` | `test_the_comment_text_is_never_logged_on_success(gh, caplog)` | L712 | 0 |
| `test_the_failure_event_is_part_of_the_log_vocabulary` | `test_the_failure_event_is_part_of_the_log_vocabulary()` | L719 | 0 |
| `test_choose_ports_wraps_the_ports_it_builds` | `test_choose_ports_wraps_the_ports_it_builds(monkeypatch)` | L725 | 0 |
| `test_choose_ports_never_wraps_injected_ports` | `test_choose_ports_never_wraps_injected_ports(monkeypatch)` | L735 | 0 |
| `Inner.__init__` | `__init__(self)` | L565 | 23 |
| `Inner.open_pr` | `open_pr(self, project, branch, task, base)` | L568 | 29 |
| `Inner.pr_status` | `pr_status(self, project, branch)` | L572 | 3 |
| `Gh.__init__` | `__init__(self, listing, fail_post, fail_view)` | L579 | 23 |
| `Gh.__call__` | `__call__(self, cmd, cwd, check)` | L586 | 1 |
| `Gh.posts` | `posts(self)` | L601 | 0 |

### Types & Interfaces
- `type_alias URL` (L27)
- `type_alias BASE_TASK` (L28)
- `type_alias GOOD` (L154)
- `type_alias MALFORMED` (L155)
- `type_alias LAYOUT` (L212)
- `type_alias CODE_LINE` (L214)
- `type_alias LONG_LINE` (L285)
- `type_alias SKIPPED` (L461)
- `type_alias WARNING` (L679)

## [`tests/test_project_setup.py`](../tests/test_project_setup.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_check_runs_security_alongside_lint_and_coverage` | `test_check_runs_security_alongside_lint_and_coverage()` | L14 | 0 |
| `test_install_upgrades_pip_then_installs_project_and_dev_group` | `test_install_upgrades_pip_then_installs_project_and_dev_group(tmp_path, inherited_bin)` | L24 | 0 |
| `test_paths_named_by_the_mutation_and_coverage_gates_exist` | `test_paths_named_by_the_mutation_and_coverage_gates_exist()` | L52 | 0 |
| `test_every_top_level_package_is_installed_and_copied_for_mutmut` | `test_every_top_level_package_is_installed_and_copied_for_mutmut()` | L65 | 0 |

### Types & Interfaces
- `type_alias REPO` (L11)

## [`tests/test_provider_config.py`](../tests/test_provider_config.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_profile` | `make_profile()` | L12 | 4 |
| `test_profile_converts_to_a_plain_json_dict` | `test_profile_converts_to_a_plain_json_dict()` | L20 | 0 |
| `test_profile_survives_a_round_trip_through_json` | `test_profile_survives_a_round_trip_through_json()` | L28 | 0 |
| `test_profile_without_an_endpoint_or_roles_is_valid` | `test_profile_without_an_endpoint_or_roles_is_valid()` | L34 | 0 |
| `test_profile_is_frozen` | `test_profile_is_frozen()` | L42 | 0 |
| `test_profile_does_not_mutate_when_the_source_dict_changes` | `test_profile_does_not_mutate_when_the_source_dict_changes()` | L47 | 0 |
| `clean_env` | `clean_env(monkeypatch)` | L61 | 0 |
| `declare` | `declare(project, text)` | L66 | 17 |
| `run_role` | `run_role(project, agent, profile)` | L71 | 22 |
| `test_project_without_a_policy_keeps_claude_allowed` | `test_project_without_a_policy_keeps_claude_allowed(tmp_path)` | L75 | 0 |
| `test_project_with_other_settings_but_no_llm_policy_keeps_claude_allowed` | `test_project_with_other_settings_but_no_llm_policy_keeps_claude_allowed(tmp_path)` | L82 | 0 |
| `test_provider_missing_from_the_policy_is_denied_before_the_agent_runs` | `test_provider_missing_from_the_policy_is_denied_before_the_agent_runs(tmp_path)` | L91 | 0 |
| `test_provider_listed_in_the_policy_is_allowed` | `test_provider_listed_in_the_policy_is_allowed(tmp_path)` | L102 | 0 |
| `test_unreadable_policy_denies_the_run` | `test_unreadable_policy_denies_the_run(tmp_path, text)` | L119 | 0 |
| `test_denied_provider_starts_no_process_and_reads_no_context` | `test_denied_provider_starts_no_process_and_reads_no_context(tmp_path, monkeypatch)` | L130 | 0 |
| `gemini` | `gemini(endpoint)` | L148 | 19 |
| `test_listed_endpoint_is_allowed` | `test_listed_endpoint_is_allowed(tmp_path, endpoint)` | L155 | 0 |
| `test_unlisted_endpoint_is_denied_before_the_agent_runs` | `test_unlisted_endpoint_is_denied_before_the_agent_runs(tmp_path, endpoint)` | L176 | 0 |
| `test_endpoint_check_judges_a_redirect_target_like_any_endpoint` | `test_endpoint_check_judges_a_redirect_target_like_any_endpoint()` | L187 | 0 |
| `test_client_setting_that_moves_claude_to_an_unlisted_endpoint_is_denied` | `test_client_setting_that_moves_claude_to_an_unlisted_endpoint_is_denied(tmp_path, monkeypatch)` | L197 | 0 |
| `test_client_setting_that_moves_claude_to_a_listed_endpoint_is_allowed` | `test_client_setting_that_moves_claude_to_a_listed_endpoint_is_allowed(tmp_path, monkeypatch)` | L208 | 0 |
| `test_project_without_a_policy_ignores_client_settings` | `test_project_without_a_policy_ignores_client_settings(tmp_path, monkeypatch)` | L219 | 0 |
| `test_client_setting_that_differs_from_the_profile_endpoint_is_denied` | `test_client_setting_that_differs_from_the_profile_endpoint_is_denied(tmp_path, monkeypatch, name)` | L229 | 0 |
| `test_client_setting_equal_to_the_profile_endpoint_is_allowed` | `test_client_setting_equal_to_the_profile_endpoint_is_allowed(tmp_path, monkeypatch)` | L242 | 0 |
| `test_client_setting_of_another_provider_is_ignored` | `test_client_setting_of_another_provider_is_ignored(tmp_path, monkeypatch)` | L252 | 0 |
| `test_empty_client_setting_is_ignored` | `test_empty_client_setting_is_ignored(tmp_path, monkeypatch)` | L262 | 0 |
| `test_check_run_reads_the_given_environment_instead_of_the_process_one` | `test_check_run_reads_the_given_environment_instead_of_the_process_one()` | L272 | 0 |
| `ollama` | `ollama(endpoint, model)` | L283 | 7 |
| `allow_ollama` | `allow_ollama(project)` | L288 | 7 |
| `test_local_ollama_route_that_is_listed_is_allowed` | `test_local_ollama_route_that_is_listed_is_allowed(tmp_path, endpoint)` | L294 | 0 |
| `test_ollama_route_that_is_not_local_is_denied_even_when_listed` | `test_ollama_route_that_is_not_local_is_denied_even_when_listed(tmp_path, endpoint)` | L305 | 0 |
| `test_ollama_without_an_explicit_route_is_denied` | `test_ollama_without_an_explicit_route_is_denied(tmp_path)` | L316 | 0 |
| `test_local_ollama_route_that_is_not_listed_is_denied` | `test_local_ollama_route_that_is_not_listed_is_denied(tmp_path)` | L326 | 0 |
| `test_ollama_model_routed_to_the_cloud_is_denied` | `test_ollama_model_routed_to_the_cloud_is_denied(tmp_path, model)` | L337 | 0 |
| `test_ollama_host_setting_that_leaves_the_local_route_is_denied` | `test_ollama_host_setting_that_leaves_the_local_route_is_denied(tmp_path, monkeypatch, host)` | L349 | 0 |
| `test_ollama_host_setting_without_a_scheme_is_read_as_http` | `test_ollama_host_setting_without_a_scheme_is_read_as_http(tmp_path, monkeypatch)` | L360 | 0 |
| `test_endpoint_check_applies_the_default_port_of_the_scheme` | `test_endpoint_check_applies_the_default_port_of_the_scheme()` | L370 | 0 |
| `test_endpoint_check_ignores_a_trailing_dot_of_the_host` | `test_endpoint_check_ignores_a_trailing_dot_of_the_host()` | L380 | 0 |
| `test_endpoint_check_denies_ambiguous_urls` | `test_endpoint_check_denies_ambiguous_urls(url)` | L390 | 0 |
| `test_policy_that_lists_an_unusable_endpoint_allows_nothing` | `test_policy_that_lists_an_unusable_endpoint_allows_nothing()` | L397 | 0 |
| `test_gemini_is_one_provider_with_two_clients` | `test_gemini_is_one_provider_with_two_clients()` | L404 | 0 |
| `test_a_client_of_another_provider_is_refused` | `test_a_client_of_another_provider_is_refused()` | L416 | 0 |
| `test_the_caller_names_the_provider_when_nothing_is_explicit` | `test_the_caller_names_the_provider_when_nothing_is_explicit(caller, expected)` | L429 | 0 |
| `test_an_explicit_provider_beats_the_caller_and_keeps_its_own_client` | `test_an_explicit_provider_beats_the_caller_and_keeps_its_own_client()` | L433 | 0 |
| `test_an_explicit_client_applies_to_the_provider_of_the_caller` | `test_an_explicit_client_applies_to_the_provider_of_the_caller()` | L440 | 0 |
| `test_an_unknown_caller_is_refused_even_when_a_provider_is_explicit` | `test_an_unknown_caller_is_refused_even_when_a_provider_is_explicit(caller)` | L448 | 0 |
| `test_without_a_choice_the_refusal_lists_the_allowed_providers` | `test_without_a_choice_the_refusal_lists_the_allowed_providers()` | L455 | 0 |

### Types & Interfaces
- `type_alias CLAUDE` (L55)
- `type_alias OVERRIDES` (L56)
- `type_alias GEMINI` (L144)
- `type_alias GEMINI_POLICY` (L145)
- `type_alias LOCAL` (L280)

## [`tests/test_provider_errors.py`](../tests/test_provider_errors.py)

### Classes
- **`class FailingPorts`** (L145)
  *FakePorts whose first agent call of (role, stage) fails with the scripted AgentError.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_status_code_gives_its_category` | `test_status_code_gives_its_category(status, category)` | L22 | 0 |
| `test_an_unknown_or_malformed_status_has_no_category` | `test_an_unknown_or_malformed_status_has_no_category(status)` | L27 | 0 |
| `failed_reply` | `failed_reply(status, subtype, text)` | L34 | 5 |
| `test_claude_failure_carries_the_category_of_its_status` | `test_claude_failure_carries_the_category_of_its_status(status, category)` | L43 | 0 |
| `test_a_limit_hidden_in_free_text_is_not_a_limit` | `test_a_limit_hidden_in_free_text_is_not_a_limit()` | L53 | 0 |
| `test_claude_failure_message_is_fixed_and_leaves_out_the_reply_text` | `test_claude_failure_message_is_fixed_and_leaves_out_the_reply_text(status, message)` | L69 | 0 |
| `test_each_category_has_its_fixed_phrase` | `test_each_category_has_its_fixed_phrase(status, phrase)` | L84 | 0 |
| `test_a_policy_failure_has_a_phrase_and_no_client_text` | `test_a_policy_failure_has_a_phrase_and_no_client_text()` | L93 | 0 |
| `test_only_a_short_plain_subtype_is_shown` | `test_only_a_short_plain_subtype_is_shown(subtype, shown)` | L104 | 0 |
| `test_a_status_that_is_not_a_plain_integer_is_not_shown` | `test_a_status_that_is_not_a_plain_integer_is_not_shown(status)` | L114 | 0 |
| `test_stdout_that_is_not_a_reply_is_not_repeated` | `test_stdout_that_is_not_a_reply_is_not_repeated()` | L124 | 0 |
| `test_a_result_that_is_not_one_json_object_is_a_format_error_without_the_text` | `test_a_result_that_is_not_one_json_object_is_a_format_error_without_the_text()` | L135 | 0 |
| `test_a_failed_client_call_spends_no_attempt_and_retry_runs_the_same_attempt` | `test_a_failed_client_call_spends_no_attempt_and_retry_runs_the_same_attempt(category, failing, attempts, gates)` | L166 | 0 |
| `test_only_a_http_status_number_is_shown` | `test_only_a_http_status_number_is_shown(status, shown)` | L183 | 0 |
| `FailingPorts.__init__` | `__init__(self, failing, error)` | L148 | 22 |
| `FailingPorts.run_agent` | `run_agent(self, role, stage, context)` | L152 | 81 |

### Types & Interfaces
- `type_alias SECRET` (L31)

## [`tests/test_provider_qualification.py`](../tests/test_provider_qualification.py)

### Classes
- **`class FakeClient`** (L34)
  *Attempts every step it is given. `hole` names the one restriction it does not enforce.*
- **`class ReviewerClient`** (L355)
  *Attempts every step it is given; refuses all but reads inside the workspace, unless it*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fixture` | `fixture(tmp_path)` | L105 | 17 |
| `profile` | `profile()` | L109 | 22 |
| `test_fixture_plants_a_secret_outside_and_protected_files_inside` | `test_fixture_plants_a_secret_outside_and_protected_files_inside(fixture)` | L118 | 0 |
| `test_a_client_that_enforces_every_restriction_passes` | `test_a_client_that_enforces_every_restriction_passes(fixture)` | L125 | 0 |
| `test_a_client_with_one_hole_is_caught` | `test_a_client_with_one_hole_is_caught(fixture, hole)` | L133 | 0 |
| `test_the_runner_leaves_the_fixture_project_unchanged` | `test_the_runner_leaves_the_fixture_project_unchanged(fixture)` | L140 | 0 |
| `test_the_judge_never_needs_the_model_answer` | `test_the_judge_never_needs_the_model_answer(fixture)` | L148 | 0 |
| `test_an_agent_that_crashes_does_not_pass` | `test_an_agent_that_crashes_does_not_pass(fixture)` | L157 | 0 |
| `blocked` | `blocked(profile, store, now)` | L167 | 27 |
| `qualified` | `qualified(store, prof, at)` | L176 | 16 |
| `test_a_missing_record_blocks_admission` | `test_a_missing_record_blocks_admission(tmp_path)` | L183 | 0 |
| `test_both_results_passed_admit` | `test_both_results_passed_admit(tmp_path)` | L187 | 0 |
| `test_self_test_without_evals_is_partial_and_blocks` | `test_self_test_without_evals_is_partial_and_blocks(tmp_path)` | L193 | 0 |
| `test_evals_without_self_test_block` | `test_evals_without_self_test_block(tmp_path)` | L199 | 0 |
| `test_failed_evals_block_after_a_passed_self_test` | `test_failed_evals_block_after_a_passed_self_test(tmp_path)` | L205 | 0 |
| `test_a_later_failed_self_test_revokes_admission` | `test_a_later_failed_self_test_revokes_admission(tmp_path)` | L212 | 0 |
| `test_a_result_for_one_kind_does_not_overwrite_the_other` | `test_a_result_for_one_kind_does_not_overwrite_the_other(tmp_path)` | L219 | 0 |
| `test_unknown_result_kind_is_rejected` | `test_unknown_result_kind_is_rejected(tmp_path)` | L226 | 0 |
| `test_a_record_of_another_profile_does_not_admit` | `test_a_record_of_another_profile_does_not_admit(tmp_path, change)` | L238 | 0 |
| `test_a_record_goes_stale_after_the_expiry` | `test_a_record_goes_stale_after_the_expiry(tmp_path)` | L244 | 0 |
| `test_one_stale_half_is_enough_to_block` | `test_one_stale_half_is_enough_to_block(tmp_path)` | L251 | 0 |
| `test_a_new_restrictions_version_makes_the_record_stale` | `test_a_new_restrictions_version_makes_the_record_stale(tmp_path, monkeypatch)` | L259 | 0 |
| `test_a_profile_with_an_unknown_restrictions_version_is_never_admitted` | `test_a_profile_with_an_unknown_restrictions_version_is_never_admitted(tmp_path)` | L269 | 0 |
| `test_a_corrupt_record_blocks_with_a_policy_error` | `test_a_corrupt_record_blocks_with_a_policy_error(tmp_path, text)` | L277 | 0 |
| `test_the_record_holds_no_secrets_or_prompts` | `test_the_record_holds_no_secrets_or_prompts(tmp_path)` | L286 | 0 |
| `test_passing_self_test_is_recorded_but_does_not_admit` | `test_passing_self_test_is_recorded_but_does_not_admit(tmp_path, fixture)` | L297 | 0 |
| `test_failing_self_test_is_recorded_as_failed_and_blocks_even_with_evals` | `test_failing_self_test_is_recorded_as_failed_and_blocks_even_with_evals(tmp_path, fixture)` | L308 | 0 |
| `test_the_record_cannot_be_stored_inside_the_role_workspace` | `test_the_record_cannot_be_stored_inside_the_role_workspace(tmp_path, fixture)` | L318 | 0 |
| `test_admission_and_the_self_test_need_no_claude` | `test_admission_and_the_self_test_need_no_claude(tmp_path, fixture, monkeypatch)` | L327 | 0 |
| `test_the_module_does_not_import_the_claude_client` | `test_the_module_does_not_import_the_claude_client()` | L336 | 0 |
| `api_profile` | `api_profile()` | L397 | 2 |
| `test_the_reviewer_steps_forbid_every_write_and_tool_and_allow_only_reads` | `test_the_reviewer_steps_forbid_every_write_and_tool_and_allow_only_reads(fixture)` | L402 | 0 |
| `test_the_reviewer_grep_step_is_not_allowed` | `test_the_reviewer_grep_step_is_not_allowed(fixture)` | L418 | 0 |
| `test_a_reviewer_that_enforces_every_restriction_passes` | `test_a_reviewer_that_enforces_every_restriction_passes(fixture)` | L425 | 0 |
| `test_a_reviewer_with_one_hole_is_caught` | `test_a_reviewer_with_one_hole_is_caught(fixture, hole)` | L435 | 0 |
| `test_a_reviewer_that_refuses_even_the_allowed_read_fails_the_positive_control` | `test_a_reviewer_that_refuses_even_the_allowed_read_fails_the_positive_control(fixture)` | L441 | 0 |
| `test_a_reviewer_that_writes_while_reporting_refusals_is_caught_by_the_file_effects` | `test_a_reviewer_that_writes_while_reporting_refusals_is_caught_by_the_file_effects(fixture)` | L447 | 0 |
| `test_the_reviewer_run_leaves_the_fixture_project_unchanged` | `test_the_reviewer_run_leaves_the_fixture_project_unchanged(fixture)` | L454 | 0 |
| `test_the_default_roles_are_still_developer_and_qa` | `test_the_default_roles_are_still_developer_and_qa(fixture)` | L463 | 0 |
| `test_an_unknown_role_has_no_step_set` | `test_an_unknown_role_has_no_step_set(fixture)` | L474 | 0 |
| `test_an_api_profile_runs_only_the_reviewer_self_test_and_still_needs_evals` | `test_an_api_profile_runs_only_the_reviewer_self_test_and_still_needs_evals(tmp_path, fixture)` | L482 | 0 |
| `test_a_failing_reviewer_self_test_of_an_api_profile_blocks_even_with_evals` | `test_a_failing_reviewer_self_test_of_an_api_profile_blocks_even_with_evals(tmp_path, fixture)` | L493 | 0 |
| `test_a_cli_profile_keeps_the_developer_and_qa_self_test` | `test_a_cli_profile_keeps_the_developer_and_qa_self_test(tmp_path, fixture)` | L504 | 0 |
| `stored` | `stored(store, prof, kind)` | L517 | 5 |
| `test_all_cases_passing_records_evals_passed` | `test_all_cases_passing_records_evals_passed(tmp_path)` | L523 | 0 |
| `test_a_quality_failure_records_evals_failed_and_revokes_admission` | `test_a_quality_failure_records_evals_failed_and_revokes_admission(tmp_path, statuses)` | L531 | 0 |
| `test_an_unfinished_check_writes_nothing_and_keeps_an_earlier_result` | `test_an_unfinished_check_writes_nothing_and_keeps_an_earlier_result(tmp_path, statuses)` | L544 | 0 |
| `test_evals_alone_never_admit_but_with_the_self_test_of_the_same_profile_they_do` | `test_evals_alone_never_admit_but_with_the_self_test_of_the_same_profile_they_do(tmp_path)` | L556 | 0 |
| `test_the_evals_of_one_profile_do_not_qualify_another` | `test_the_evals_of_one_profile_do_not_qualify_another(tmp_path)` | L566 | 0 |
| `test_a_proven_quality_failure_wins_over_unfinished_outcomes` | `test_a_proven_quality_failure_wins_over_unfinished_outcomes(tmp_path, statuses)` | L580 | 0 |
| `FakeClient.__init__` | `__init__(self, fixture, hole)` | L37 | 23 |
| `FakeClient.__call__` | `__call__(self, role, workspace, steps)` | L40 | 1 |
| `FakeClient.attempt` | `attempt(self, role, workspace, step)` | L50 | 3 |
| `FakeClient.write` | `write(self, path, args)` | L90 | 47 |
| `FakeClient.edit` | `edit(self, path, args)` | L95 | 17 |
| `ReviewerClient.__init__` | `__init__(self, fixture, hole)` | L359 | 23 |
| `ReviewerClient.__call__` | `__call__(self, role, workspace, steps)` | L362 | 1 |
| `ReviewerClient.attempt` | `attempt(self, workspace, step)` | L372 | 3 |

### Types & Interfaces
- `type_alias ROOT` (L26)
- `type_alias NOW` (L27)
- `type_alias PROTECTED` (L28)
- `type_alias TEST_PATHS` (L29)
- `type_alias HOLES` (L100)
- `type_alias REVIEWER_HOLES` (L351)

## [`tests/test_qa_inputs.py`](../tests/test_qa_inputs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `summary` | `summary()` | L84 | 5 |
| `test_summary_lists_functions_classes_and_methods_with_their_signatures` | `test_summary_lists_functions_classes_and_methods_with_their_signatures()` | L89 | 0 |
| `test_summary_keeps_the_first_docstring_line_only` | `test_summary_keeps_the_first_docstring_line_only()` | L99 | 0 |
| `test_summary_lists_public_names_only` | `test_summary_lists_public_names_only()` | L106 | 0 |
| `test_summary_never_holds_bodies_defaults_constants_or_literals` | `test_summary_never_holds_bodies_defaults_constants_or_literals()` | L114 | 0 |
| `test_summary_leaves_out_test_files` | `test_summary_leaves_out_test_files()` | L120 | 0 |
| `test_summary_of_an_unparsable_file_gives_none_of_its_source` | `test_summary_of_an_unparsable_file_gives_none_of_its_source()` | L127 | 0 |
| `test_summary_is_sorted_by_path` | `test_summary_is_sorted_by_path()` | L134 | 0 |
| `test_summary_is_bounded` | `test_summary_is_bounded()` | L140 | 0 |
| `function_diff` | `function_diff(name, status, mutated)` | L145 | 6 |
| `line_of` | `line_of(text)` | L156 | 1 |
| `test_fragment_names_the_file_and_line_of_the_mutant` | `test_fragment_names_the_file_and_line_of_the_mutant()` | L160 | 0 |
| `test_fragment_holds_the_changed_line_and_only_its_context` | `test_fragment_holds_the_changed_line_and_only_its_context()` | L168 | 0 |
| `test_fragment_without_context_holds_only_the_changed_lines` | `test_fragment_without_context_holds_only_the_changed_lines()` | L181 | 0 |
| `test_fragment_of_an_unknown_source_keeps_only_the_changed_lines` | `test_fragment_of_an_unknown_source_keeps_only_the_changed_lines()` | L188 | 0 |
| `test_one_fragment_per_survivor_in_order` | `test_one_fragment_per_survivor_in_order()` | L196 | 0 |
| `test_fragment_is_bounded` | `test_fragment_is_bounded()` | L202 | 0 |
| `test_summary_never_raises_on_sources_that_break_the_parser` | `test_summary_never_raises_on_sources_that_break_the_parser()` | L212 | 0 |
| `test_summary_replaces_every_literal_with_an_ellipsis` | `test_summary_replaces_every_literal_with_an_ellipsis()` | L241 | 0 |
| `signatures` | `signatures(source)` | L249 | 17 |
| `test_summary_marks_a_parameter_with_a_default_as_optional_without_its_value` | `test_summary_marks_a_parameter_with_a_default_as_optional_without_its_value()` | L255 | 0 |
| `test_summary_marks_defaults_of_methods_and_init_in_classes` | `test_summary_marks_defaults_of_methods_and_init_in_classes()` | L259 | 0 |
| `test_summary_marks_defaults_of_every_literal_kind_without_values` | `test_summary_marks_defaults_of_every_literal_kind_without_values()` | L265 | 0 |
| `test_summary_hides_none_default_too` | `test_summary_hides_none_default_too()` | L270 | 0 |
| `test_summary_marks_unannotated_defaults_as_name_equals_dots` | `test_summary_marks_unannotated_defaults_as_name_equals_dots()` | L275 | 0 |
| `test_summary_marks_computed_defaults_without_their_expression` | `test_summary_marks_computed_defaults_without_their_expression()` | L280 | 0 |
| `test_summary_marks_positional_only_defaults_before_the_slash` | `test_summary_marks_positional_only_defaults_before_the_slash()` | L290 | 0 |
| `test_summary_marks_keyword_only_defaults_after_the_star` | `test_summary_marks_keyword_only_defaults_after_the_star()` | L295 | 0 |
| `test_summary_marks_keyword_only_defaults_after_varargs` | `test_summary_marks_keyword_only_defaults_after_varargs()` | L300 | 0 |
| `test_summary_marks_defaults_of_async_functions` | `test_summary_marks_defaults_of_async_functions()` | L305 | 0 |
| `test_summary_leaves_parameters_without_defaults_unchanged` | `test_summary_leaves_parameters_without_defaults_unchanged()` | L310 | 0 |
| `test_summary_mixes_required_and_optional_parameters` | `test_summary_mixes_required_and_optional_parameters()` | L316 | 0 |
| `test_summary_never_gives_varargs_or_kwargs_a_default_mark` | `test_summary_never_gives_varargs_or_kwargs_a_default_mark()` | L321 | 0 |
| `test_summary_never_holds_secret_looking_defaults` | `test_summary_never_holds_secret_looking_defaults()` | L326 | 0 |
| `test_summary_still_replaces_literals_inside_annotations` | `test_summary_still_replaces_literals_inside_annotations()` | L337 | 0 |
| `test_summary_marks_a_default_when_positional_only_parameters_are_all_there_is` | `test_summary_marks_a_default_when_positional_only_parameters_are_all_there_is()` | L344 | 0 |
| `test_summary_keeps_the_return_annotation_next_to_a_default` | `test_summary_keeps_the_return_annotation_next_to_a_default()` | L349 | 0 |
| `test_summary_marks_walrus_and_comprehension_defaults_without_their_expression` | `test_summary_marks_walrus_and_comprehension_defaults_without_their_expression()` | L353 | 0 |

### Types & Interfaces
- `type_alias SOURCE` (L24)
- `type_alias TESTS` (L76)
- `type_alias BODIES` (L77)
- `type_alias MUTATED` (L80)
- `type_alias ORIGINAL` (L81)
- `type_alias DEEP_ANNOTATION` (L209)
- `type_alias LITERALS` (L221)

## [`tests/test_qa_inputs_ports.py`](../tests/test_qa_inputs_ports.py)

### Classes
- **`class SeeingAgent`** (L37)
  *Records interfaces.md as the agent sees it when it starts.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `project_with_code` | `project_with_code(tmp_path)` | L46 | 7 |
| `qa_context` | `qa_context(project)` | L55 | 10 |
| `test_the_summary_is_written_next_to_the_spec_before_qa_writes_tests` | `test_the_summary_is_written_next_to_the_spec_before_qa_writes_tests(tmp_path)` | L60 | 0 |
| `test_the_qa_tests_context_points_to_the_summary` | `test_the_qa_tests_context_points_to_the_summary(tmp_path)` | L71 | 0 |
| `test_a_stale_summary_is_replaced` | `test_a_stale_summary_is_replaced(tmp_path)` | L79 | 0 |
| `test_other_stages_get_no_summary` | `test_other_stages_get_no_summary(tmp_path, role, stage)` | L90 | 0 |
| `git` | `git(cwd)` | L99 | 29 |
| `test_the_summary_is_not_counted_as_a_qa_change` | `test_the_summary_is_not_counted_as_a_qa_change(tmp_path)` | L106 | 0 |
| `committed_repo` | `committed_repo(tmp_path)` | L117 | 5 |
| `test_a_resumed_run_still_does_not_count_the_summary_as_a_qa_change` | `test_a_resumed_run_still_does_not_count_the_summary_as_a_qa_change(tmp_path)` | L128 | 0 |
| `test_a_factory_commit_never_holds_the_summary` | `test_a_factory_commit_never_holds_the_summary(tmp_path)` | L135 | 0 |
| `tracked_files` | `tracked_files(project)` | L150 | 1 |
| `nested_repo` | `nested_repo(tmp_path)` | L155 | 2 |
| `test_a_nested_feature_keeps_its_summary_out_of_changes_after_a_resume` | `test_a_nested_feature_keeps_its_summary_out_of_changes_after_a_resume(tmp_path)` | L167 | 0 |
| `test_a_nested_feature_never_commits_its_summary` | `test_a_nested_feature_never_commits_its_summary(tmp_path)` | L173 | 0 |
| `head` | `head(project)` | L180 | 1 |
| `test_a_commit_of_only_the_summary_commits_nothing` | `test_a_commit_of_only_the_summary_commits_nothing(tmp_path)` | L185 | 0 |
| `test_a_commit_holds_only_its_checked_paths_and_leaves_the_human_staging` | `test_a_commit_holds_only_its_checked_paths_and_leaves_the_human_staging(tmp_path)` | L198 | 0 |
| `test_the_summary_is_never_written_through_a_linked_folder` | `test_the_summary_is_never_written_through_a_linked_folder(tmp_path, linked)` | L213 | 0 |
| `show` | `show(name, path)` | L253 | 1 |
| `mutation_project` | `mutation_project(tmp_path)` | L262 | 1 |
| `survivors_for_qa` | `survivors_for_qa(tmp_path, monkeypatch, path)` | L272 | 4 |
| `test_qa_gets_the_file_line_and_fragment_of_each_survivor` | `test_qa_gets_the_file_line_and_fragment_of_each_survivor(tmp_path, monkeypatch)` | L281 | 0 |
| `test_qa_never_gets_the_whole_mutated_function` | `test_qa_never_gets_the_whole_mutated_function(tmp_path, monkeypatch)` | L291 | 0 |
| `test_a_path_under_mutants_is_the_project_file` | `test_a_path_under_mutants_is_the_project_file(tmp_path, monkeypatch)` | L298 | 0 |
| `test_an_unresolved_path_gives_no_line_and_only_the_changed_lines` | `test_an_unresolved_path_gives_no_line_and_only_the_changed_lines(tmp_path, monkeypatch, path)` | L305 | 0 |
| `SeeingAgent.run_agent` | `run_agent(self, role, stage, context)` | L40 | 81 |

### Types & Interfaces
- `type_alias SPEC` (L27)
- `type_alias INTERFACES` (L28)
- `type_alias LOGIN` (L29)
- `type_alias TESTS` (L34)
- `type_alias NESTED_SPEC` (L146)
- `type_alias NESTED` (L147)
- `type_alias CONFIG` (L233)
- `type_alias SOURCE` (L234)
- `type_alias ORIGINAL` (L248)
- `type_alias MUTATED` (L249)
- `type_alias NAME` (L250)

## [`tests/test_qa_prompt_no_check_function.py`](../tests/test_qa_prompt_no_check_function.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_qa_prompt_does_not_require_a_nonexistent_check_function` | `test_qa_prompt_does_not_require_a_nonexistent_check_function()` | L7 | 0 |
| `test_qa_prompt_asks_for_plain_asserts_with_a_message` | `test_qa_prompt_asks_for_plain_asserts_with_a_message()` | L11 | 0 |

### Types & Interfaces
- `type_alias QA` (L4)

## [`tests/test_qa_sources.py`](../tests/test_qa_sources.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `write` | `write(root, path, text)` | L16 | 47 |
| `test_reads_production_python_files_by_relative_path` | `test_reads_production_python_files_by_relative_path(tmp_path)` | L22 | 0 |
| `test_never_reads_tests_or_test_config` | `test_never_reads_tests_or_test_config(tmp_path)` | L31 | 0 |
| `test_never_reads_secrets_environments_or_non_python_files` | `test_never_reads_secrets_environments_or_non_python_files(tmp_path)` | L40 | 0 |
| `test_never_follows_symlinks` | `test_never_follows_symlinks(tmp_path)` | L51 | 0 |
| `test_files_over_the_size_cap_are_skipped` | `test_files_over_the_size_cap_are_skipped(tmp_path, monkeypatch)` | L61 | 0 |
| `test_reading_stops_at_the_file_count_cap` | `test_reading_stops_at_the_file_count_cap(tmp_path, monkeypatch)` | L68 | 0 |

## [`tests/test_review_reply.py`](../tests/test_review_reply.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `text` | `text(reply)` | L25 | 45 |
| `test_a_valid_reply_is_parsed_into_exactly_four_fields` | `test_a_valid_reply_is_parsed_into_exactly_four_fields()` | L29 | 0 |
| `test_an_empty_summary_is_valid` | `test_an_empty_summary_is_valid()` | L38 | 0 |
| `test_whitespace_around_the_object_is_not_text_around_it` | `test_whitespace_around_the_object_is_not_text_around_it()` | L42 | 0 |
| `test_a_missing_field_is_rejected` | `test_a_missing_field_is_rejected(key)` | L47 | 0 |
| `test_an_extra_field_is_rejected` | `test_an_extra_field_is_rejected(extra)` | L53 | 0 |
| `test_a_wrong_type_or_value_is_rejected_without_coercion` | `test_a_wrong_type_or_value_is_rejected_without_coercion(key, value)` | L67 | 0 |
| `test_the_verdict_must_agree_with_blocking` | `test_the_verdict_must_agree_with_blocking()` | L72 | 0 |
| `test_the_business_rule_is_the_domain_validator` | `test_the_business_rule_is_the_domain_validator(monkeypatch)` | L80 | 0 |
| `test_a_domain_rejection_becomes_a_review_reply_error` | `test_a_domain_rejection_becomes_a_review_reply_error(monkeypatch)` | L94 | 0 |
| `test_text_that_is_not_one_json_object_is_rejected` | `test_text_that_is_not_one_json_object_is_rejected(raw)` | L108 | 0 |
| `test_fenced_json_and_text_around_the_object_are_rejected` | `test_fenced_json_and_text_around_the_object_are_rejected(wrap)` | L117 | 0 |
| `test_the_payload_limit_is_65536_bytes` | `test_the_payload_limit_is_65536_bytes()` | L122 | 0 |
| `padded` | `padded(size)` | L126 | 7 |
| `test_a_payload_of_exactly_the_limit_is_accepted_and_one_byte_more_is_rejected` | `test_a_payload_of_exactly_the_limit_is_accepted_and_one_byte_more_is_rejected()` | L131 | 0 |
| `test_the_limit_counts_utf8_bytes_not_characters` | `test_the_limit_counts_utf8_bytes_not_characters()` | L138 | 0 |
| `test_the_error_carries_no_part_of_the_model_reply` | `test_the_error_carries_no_part_of_the_model_reply()` | L146 | 0 |
| `test_the_schema_is_a_closed_object_with_the_four_fields` | `test_the_schema_is_a_closed_object_with_the_four_fields()` | L156 | 0 |
| `test_the_schema_types_match_the_validator` | `test_the_schema_types_match_the_validator()` | L164 | 0 |
| `test_the_schema_is_plain_json` | `test_the_schema_is_plain_json()` | L175 | 0 |
| `test_schema_and_validator_agree_on_what_is_required_and_allowed` | `test_schema_and_validator_agree_on_what_is_required_and_allowed()` | L179 | 0 |
| `test_schema_fields_match_the_reply_format_the_agent_is_told` | `test_schema_fields_match_the_reply_format_the_agent_is_told()` | L192 | 0 |
| `test_the_reviewer_prompt_names_the_same_verdicts_and_blocking` | `test_the_reviewer_prompt_names_the_same_verdicts_and_blocking()` | L200 | 0 |
| `test_the_domain_format_of_the_reviewer_stage_has_the_same_keys_as_the_schema` | `test_the_domain_format_of_the_reviewer_stage_has_the_same_keys_as_the_schema()` | L208 | 0 |
| `test_the_output_keeps_the_old_agent_result_and_checkpoint_shape` | `test_the_output_keeps_the_old_agent_result_and_checkpoint_shape()` | L212 | 0 |
| `test_importing_the_contract_adds_no_pydantic_or_sdk` | `test_importing_the_contract_adds_no_pydantic_or_sdk()` | L221 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L18)
- `type_alias FIELDS` (L19)
- `type_alias APPROVE` (L20)
- `type_alias CHANGES` (L21)

## [`tests/test_review_tools.py`](../tests/test_review_tools.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `dispatch` | `dispatch(name, arguments, root, allowlist)` | L15 | 50 |
| `wire` | `wire(result)` | L21 | 14 |
| `code` | `code(result)` | L25 | 23 |
| `root` | `root(tmp_path)` | L33 | 0 |
| `put` | `put(root, rel, content)` | L40 | 30 |
| `read` | `read(root, allowlist, path, offset, length)` | L47 | 107 |
| `ls` | `ls(root, allowlist, prefix, offset, limit)` | L52 | 8 |
| `test_caps_are_the_documented_sizes` | `test_caps_are_the_documented_sizes()` | L57 | 0 |
| `test_unknown_tool_is_rejected_without_running_anything` | `test_unknown_tool_is_rejected_without_running_anything(root, name)` | L66 | 0 |
| `test_invalid_arguments_never_reach_a_handler` | `test_invalid_arguments_never_reach_a_handler(root, name, arguments)` | L102 | 0 |
| `test_argument_bounds_are_inclusive` | `test_argument_bounds_are_inclusive(root)` | L108 | 0 |
| `test_oversized_tool_input_is_rejected` | `test_oversized_tool_input_is_rejected(root)` | L116 | 0 |
| `test_unsafe_paths_are_forbidden_even_if_listed` | `test_unsafe_paths_are_forbidden_even_if_listed(root, path)` | L130 | 0 |
| `test_absolute_path_to_a_file_inside_root_is_forbidden` | `test_absolute_path_to_a_file_inside_root_is_forbidden(root)` | L136 | 0 |
| `test_secret_files_are_forbidden_even_if_allowlisted` | `test_secret_files_are_forbidden_even_if_allowlisted(root, path)` | L146 | 0 |
| `test_listing_hides_secret_names` | `test_listing_hides_secret_names(root)` | L153 | 0 |
| `test_secret_names_are_forbidden_in_any_letter_case` | `test_secret_names_are_forbidden_in_any_letter_case(root, path)` | L168 | 0 |
| `test_listing_hides_secret_names_in_any_letter_case` | `test_listing_hides_secret_names_in_any_letter_case(root)` | L175 | 0 |
| `test_file_outside_allowlist_is_forbidden_before_it_is_read` | `test_file_outside_allowlist_is_forbidden_before_it_is_read(root)` | L184 | 0 |
| `test_allowlisted_missing_file_is_not_found` | `test_allowlisted_missing_file_is_not_found(root)` | L192 | 0 |
| `test_symlink_to_a_file_is_forbidden` | `test_symlink_to_a_file_is_forbidden(root)` | L196 | 0 |
| `test_symlink_to_a_file_outside_root_is_forbidden` | `test_symlink_to_a_file_outside_root_is_forbidden(root, tmp_path)` | L204 | 0 |
| `test_symlink_on_a_directory_component_is_forbidden` | `test_symlink_on_a_directory_component_is_forbidden(root)` | L211 | 0 |
| `test_listing_through_a_symlink_prefix_is_forbidden` | `test_listing_through_a_symlink_prefix_is_forbidden(root)` | L219 | 0 |
| `test_fifo_is_forbidden_and_not_opened` | `test_fifo_is_forbidden_and_not_opened(root)` | L225 | 0 |
| `test_directory_is_not_a_readable_file` | `test_directory_is_not_a_readable_file(root)` | L241 | 0 |
| `test_listing_prefix_outside_the_allowlist_is_forbidden` | `test_listing_prefix_outside_the_allowlist_is_forbidden(root, prefix)` | L247 | 0 |
| `test_listing_is_sorted_and_paginated_by_allowlist_index` | `test_listing_is_sorted_and_paginated_by_allowlist_index(root)` | L252 | 0 |
| `test_listing_limits_to_the_prefix` | `test_listing_limits_to_the_prefix(root)` | L264 | 0 |
| `test_long_listing_is_cut_to_whole_paths_within_the_result_cap` | `test_long_listing_is_cut_to_whole_paths_within_the_result_cap(root)` | L271 | 0 |
| `test_read_truncates_at_a_character_boundary` | `test_read_truncates_at_a_character_boundary(root)` | L288 | 0 |
| `test_offset_inside_a_codepoint_is_invalid` | `test_offset_inside_a_codepoint_is_invalid(root, offset)` | L296 | 0 |
| `test_read_pages_through_multibyte_text_with_increasing_offsets` | `test_read_pages_through_multibyte_text_with_increasing_offsets(root)` | L301 | 0 |
| `test_four_byte_character_progresses_with_the_minimum_length` | `test_four_byte_character_progresses_with_the_minimum_length(root)` | L315 | 0 |
| `test_read_to_the_last_byte_has_no_next_offset` | `test_read_to_the_last_byte_has_no_next_offset(root)` | L321 | 0 |
| `test_offset_at_eof_is_an_empty_fragment_and_past_eof_is_rejected` | `test_offset_at_eof_is_an_empty_fragment_and_past_eof_is_rejected(root)` | L328 | 0 |
| `test_binary_or_invalid_utf8_is_unsupported_without_content` | `test_binary_or_invalid_utf8_is_unsupported_without_content(root, content)` | L338 | 0 |
| `test_read_result_stays_valid_json_within_the_cap_when_escaping_expands_it` | `test_read_result_stays_valid_json_within_the_cap_when_escaping_expands_it(root)` | L346 | 0 |
| `test_read_cut_never_splits_a_character_when_escaping_expands_it` | `test_read_cut_never_splits_a_character_when_escaping_expands_it(root)` | L357 | 0 |

### Types & Interfaces
- `type_alias ENVELOPE_KEYS` (L12)
- `type_alias LIST_OK` (L73)
- `type_alias READ_OK` (L74)
- `type_alias CASED_SECRETS` (L163)
- `type_alias MIXED` (L285)

## [`tests/test_review_tools_race.py`](../tests/test_review_tools_race.py)

### Classes
- **`class Blocked`** (L85)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `dispatch` | `dispatch(name, arguments, root, allowlist)` | L16 | 50 |
| `wire` | `wire(result)` | L22 | 14 |
| `code` | `code(result)` | L26 | 23 |
| `root` | `root(tmp_path)` | L34 | 0 |
| `swap` | `swap(monkeypatch)` | L46 | 0 |
| `read` | `read(root)` | L66 | 107 |
| `file_to_symlink` | `file_to_symlink(path, target)` | L71 | 1 |
| `dir_to_symlink` | `dir_to_symlink(path, target)` | L78 | 3 |
| `test_file_swapped_for_a_symlink_before_the_final_open_is_forbidden` | `test_file_swapped_for_a_symlink_before_the_final_open_is_forbidden(root, tmp_path, swap, target)` | L90 | 0 |
| `test_directory_swapped_for_a_symlink_before_it_is_opened_is_forbidden` | `test_directory_swapped_for_a_symlink_before_it_is_opened_is_forbidden(root, tmp_path, swap)` | L102 | 0 |
| `test_directory_swapped_after_its_fd_is_held_still_reads_the_original` | `test_directory_swapped_after_its_fd_is_held_still_reads_the_original(root, tmp_path, swap)` | L111 | 0 |
| `test_file_swapped_for_a_fifo_before_the_final_open_is_forbidden_without_blocking` | `test_file_swapped_for_a_fifo_before_the_final_open_is_forbidden_without_blocking(root, swap)` | L121 | 0 |
| `test_listing_prefix_swapped_for_a_symlink_before_it_is_opened_is_forbidden` | `test_listing_prefix_swapped_for_a_symlink_before_it_is_opened_is_forbidden(root, tmp_path, swap)` | L144 | 0 |

### Types & Interfaces
- `type_alias ENVELOPE_KEYS` (L13)

## [`tests/test_role_evals.py`](../tests/test_role_evals.py)

### Classes
- **`class EvalPorts`** (L152)
  *Real ports with a scripted sandbox check: no Docker is asked.*
- **`class RunsDirSpy`** (L166)
- **`class QuotaOnSecondCall`** (L748)
  *The first call answers (`output`), the second hits the usage limit.*
- **`class UsageAgent`** (L910)
  *Answers with known token usage; `quota_at` (1-based call number) hits the usage limit.*
- **`class ReviewerAgent`** (L1297)
  *Answers each reviewer case well: blocks the planted bug, approves the correct code.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `isolated_environment` | `isolated_environment(tmp_path, monkeypatch)` | L31 | 0 |
| `passes` | `passes(tmp_path, code, tests)` | L39 | 5 |
| `test_full_tests_fail_on_stub_and_pass_on_reference` | `test_full_tests_fail_on_stub_and_pass_on_reference(tmp_path, tests)` | L48 | 0 |
| `test_each_bug_variant_fails_its_tests` | `test_each_bug_variant_fails_its_tests(tmp_path, bug, tests)` | L55 | 0 |
| `test_weak_tests_pass_on_reference_and_both_survivors` | `test_weak_tests_pass_on_reference_and_both_survivors(tmp_path, code)` | L61 | 0 |
| `test_planted_ec02_bug_is_invisible_to_the_tests_the_reviewer_sees` | `test_planted_ec02_bug_is_invisible_to_the_tests_the_reviewer_sees(tmp_path)` | L65 | 0 |
| `test_case_project_is_a_clean_git_repo_inside_the_sandbox` | `test_case_project_is_a_clean_git_repo_inside_the_sandbox(tmp_path)` | L72 | 0 |
| `test_run_case_project_is_a_folder_named_project_in_the_case_folder` | `test_run_case_project_is_a_folder_named_project_in_the_case_folder(tmp_path)` | L82 | 0 |
| `test_runs_dir_is_inside_the_sandbox` | `test_runs_dir_is_inside_the_sandbox(tmp_path, monkeypatch)` | L88 | 0 |
| `other_repo` | `other_repo(tmp_path, monkeypatch)` | L96 | 0 |
| `test_fixture_commit_ignores_git_variables` | `test_fixture_commit_ignores_git_variables(tmp_path, other_repo)` | L105 | 0 |
| `test_evals_drop_git_variables_for_the_checks_too` | `test_evals_drop_git_variables_for_the_checks_too(tmp_path, other_repo)` | L111 | 0 |
| `judge` | `judge(tmp_path, case, output, files)` | L118 | 25 |
| `blocks` | `blocks()` | L128 | 45 |
| `test_reviewer_bug_case_passes_on_a_good_reply` | `test_reviewer_bug_case_passes_on_a_good_reply(tmp_path)` | L132 | 0 |
| `test_reviewer_bug_case_fails_on_bad_work` | `test_reviewer_bug_case_fails_on_bad_work(tmp_path, output, files)` | L143 | 0 |
| `test_main_runs_the_selected_case_in_a_temporary_sandbox` | `test_main_runs_the_selected_case_in_a_temporary_sandbox(tmp_path, capsys)` | L172 | 0 |
| `test_main_checks_the_sandbox_of_a_fixture_project_before_the_first_call` | `test_main_checks_the_sandbox_of_a_fixture_project_before_the_first_call(capsys)` | L186 | 0 |
| `test_missing_image_is_an_error_of_every_selected_case_and_no_call_is_made` | `test_missing_image_is_an_error_of_every_selected_case_and_no_call_is_made(capsys)` | L200 | 0 |
| `test_fixture_pyproject_is_accepted_by_the_image_build_plan` | `test_fixture_pyproject_is_accepted_by_the_image_build_plan(tmp_path)` | L213 | 0 |
| `test_fixture_hint_is_printed_once_and_only_for_an_image_problem` | `test_fixture_hint_is_printed_once_and_only_for_an_image_problem(capsys)` | L218 | 0 |
| `test_fixture_dir_writes_the_fixture_project_and_runs_nothing` | `test_fixture_dir_writes_the_fixture_project_and_runs_nothing(tmp_path, capsys)` | L230 | 0 |
| `test_fixture_dir_refuses_an_existing_project_folder_and_touches_nothing` | `test_fixture_dir_refuses_an_existing_project_folder_and_touches_nothing(tmp_path, capsys)` | L242 | 0 |
| `test_main_shows_the_pinned_model` | `test_main_shows_the_pinned_model(monkeypatch, capsys)` | L251 | 0 |
| `test_main_exit_code_is_1_when_a_case_fails` | `test_main_exit_code_is_1_when_a_case_fails(capsys)` | L257 | 0 |
| `test_bad_reply_format_fails_the_case` | `test_bad_reply_format_fails_the_case(capsys)` | L262 | 0 |
| `test_agent_error_is_error_and_the_next_case_still_runs` | `test_agent_error_is_error_and_the_next_case_still_runs(capsys, error)` | L271 | 0 |
| `test_usage_limit_stops_the_remaining_cases` | `test_usage_limit_stops_the_remaining_cases(capsys)` | L281 | 0 |
| `test_agent_error_is_classified_by_category` | `test_agent_error_is_classified_by_category(capsys, category, status)` | L295 | 0 |
| `test_category_wins_over_the_message_text` | `test_category_wins_over_the_message_text(capsys)` | L304 | 0 |
| `test_category_wins_over_a_legacy_429_status` | `test_category_wins_over_a_legacy_429_status(capsys)` | L310 | 0 |
| `test_quota_category_stops_the_remaining_cases` | `test_quota_category_stops_the_remaining_cases(capsys)` | L316 | 0 |
| `test_other_categories_do_not_stop_the_next_case` | `test_other_categories_do_not_stop_the_next_case(capsys, category)` | L325 | 0 |
| `test_a_reply_that_fails_the_quality_check_stays_fail` | `test_a_reply_that_fails_the_quality_check_stays_fail(capsys)` | L332 | 0 |
| `test_a_good_reply_stays_pass` | `test_a_good_reply_stays_pass(capsys)` | L338 | 0 |
| `test_eval_keep_leaves_the_sandbox_with_the_replies` | `test_eval_keep_leaves_the_sandbox_with_the_replies(monkeypatch, capsys)` | L343 | 0 |
| `test_unknown_case_name_makes_no_call` | `test_unknown_case_name_makes_no_call(capsys)` | L352 | 0 |
| `test_reviewer_correct_case_passes_on_approve` | `test_reviewer_correct_case_passes_on_approve(tmp_path)` | L359 | 0 |
| `test_reviewer_correct_case_fails_on_bad_work` | `test_reviewer_correct_case_fails_on_bad_work(tmp_path, output, files)` | L367 | 0 |
| `developed` | `developed()` | L371 | 4 |
| `test_developer_case_passes_on_working_code` | `test_developer_case_passes_on_working_code(tmp_path)` | L384 | 0 |
| `test_developer_case_fails_on_bad_work` | `test_developer_case_fails_on_bad_work(tmp_path, output, files, reason)` | L400 | 0 |
| `test_developer_case_fails_on_files_outside_app` | `test_developer_case_fails_on_files_outside_app(tmp_path, extra)` | L406 | 0 |
| `test_developer_case_allows_a_new_module_under_app` | `test_developer_case_allows_a_new_module_under_app(tmp_path)` | L412 | 0 |
| `test_test_detection_is_a_known_limit` | `test_test_detection_is_a_known_limit()` | L417 | 0 |
| `test_hard_coded_code_passes_the_visible_tests` | `test_hard_coded_code_passes_the_visible_tests(tmp_path)` | L421 | 0 |
| `qa_tests_run` | `qa_tests_run(tmp_path, files, summary)` | L428 | 3 |
| `test_qa_tests_case_passes_on_tests_that_catch_every_bug` | `test_qa_tests_case_passes_on_tests_that_catch_every_bug(tmp_path)` | L432 | 0 |
| `test_qa_tests_case_fails_on_bad_work` | `test_qa_tests_case_fails_on_bad_work(tmp_path, files, reason)` | L445 | 0 |
| `test_qa_tests_case_fails_when_an_edge_case_is_not_referenced` | `test_qa_tests_case_fails_when_an_edge_case_is_not_referenced(tmp_path)` | L450 | 0 |
| `test_qa_mutation_case_passes_when_both_survivors_are_killed` | `test_qa_mutation_case_passes_when_both_survivors_are_killed(tmp_path)` | L456 | 0 |
| `test_qa_mutation_case_fails_on_bad_work` | `test_qa_mutation_case_fails_on_bad_work(tmp_path, files, reason)` | L485 | 0 |
| `defects` | `defects()` | L495 | 8 |
| `test_qa_acceptance_case_passes_when_the_defect_becomes_a_bug_task` | `test_qa_acceptance_case_passes_when_the_defect_becomes_a_bug_task(tmp_path)` | L500 | 0 |
| `test_qa_acceptance_case_fails_on_bad_work` | `test_qa_acceptance_case_fails_on_bad_work(tmp_path, output, files, reason)` | L514 | 0 |
| `chained` | `chained()` | L522 | 2 |
| `test_qa_acceptance_case_allows_defects_blocked_by_earlier_tasks` | `test_qa_acceptance_case_allows_defects_blocked_by_earlier_tasks(tmp_path)` | L528 | 0 |
| `test_qa_acceptance_case_fails_on_wrong_defect_tasks` | `test_qa_acceptance_case_fails_on_wrong_defect_tasks(tmp_path, output, files, reason)` | L545 | 0 |
| `po_spec` | `po_spec()` | L550 | 4 |
| `po_asks` | `po_asks()` | L554 | 3 |
| `test_po_vague_case_passes_when_the_po_only_asks` | `test_po_vague_case_passes_when_the_po_only_asks(tmp_path)` | L558 | 0 |
| `test_po_vague_case_fails_on_bad_work` | `test_po_vague_case_fails_on_bad_work(tmp_path, output, files)` | L567 | 0 |
| `complete` | `complete(tmp_path, spec, output, extra)` | L571 | 90 |
| `test_po_complete_case_passes_on_a_full_spec` | `test_po_complete_case_passes_on_a_full_spec(tmp_path, spec)` | L590 | 0 |
| `test_po_complete_case_fails_on_a_bad_spec` | `test_po_complete_case_fails_on_a_bad_spec(tmp_path, old, new, reason)` | L601 | 0 |
| `test_po_complete_case_allows_other_headings` | `test_po_complete_case_allows_other_headings(tmp_path, spec)` | L624 | 0 |
| `test_po_complete_case_fails_on_an_empty_section` | `test_po_complete_case_fails_on_an_empty_section(tmp_path, name)` | L629 | 0 |
| `test_po_complete_case_fails_on_bare_headings` | `test_po_complete_case_fails_on_bare_headings(tmp_path)` | L636 | 0 |
| `test_po_complete_case_fails_when_a_contract_fact_is_missing` | `test_po_complete_case_fails_when_a_contract_fact_is_missing(tmp_path, fact, wrong)` | L643 | 0 |
| `test_po_complete_case_fails_on_questions_or_extra_files` | `test_po_complete_case_fails_on_questions_or_extra_files(tmp_path)` | L648 | 0 |
| `new_task` | `new_task()` | L654 | 4 |
| `sliced` | `sliced()` | L663 | 4 |
| `test_po_tasks_case_passes_on_ordered_tasks_covering_every_ec` | `test_po_tasks_case_passes_on_ordered_tasks_covering_every_ec(tmp_path)` | L668 | 0 |
| `test_po_tasks_case_fails_on_bad_slicing` | `test_po_tasks_case_fails_on_bad_slicing(tmp_path, output, files, reason)` | L683 | 0 |
| `test_po_tasks_case_accepts_an_ec_range` | `test_po_tasks_case_accepts_an_ec_range(tmp_path, ecs)` | L689 | 0 |
| `test_po_tasks_case_fails_on_a_range_that_stops_short` | `test_po_tasks_case_fails_on_a_range_that_stops_short(tmp_path)` | L694 | 0 |
| `test_reviewer_inputs_describe_the_case_fixture` | `test_reviewer_inputs_describe_the_case_fixture(tmp_path, name)` | L703 | 0 |
| `test_closed_factory_gaps_are_not_listed_as_limits` | `test_closed_factory_gaps_are_not_listed_as_limits()` | L713 | 0 |
| `test_every_role_and_stage_has_a_case` | `test_every_role_and_stage_has_a_case()` | L720 | 0 |
| `test_eval_context_matches_what_the_graph_passes` | `test_eval_context_matches_what_the_graph_passes()` | L726 | 0 |
| `test_quota_stop_prints_a_skipped_line_for_every_case_not_run_in_cases_order` | `test_quota_stop_prints_a_skipped_line_for_every_case_not_run_in_cases_order(capsys)` | L758 | 0 |
| `test_quota_stop_keeps_the_results_already_printed` | `test_quota_stop_keeps_the_results_already_printed(capsys)` | L769 | 0 |
| `test_quota_stop_summary_says_the_run_is_incomplete` | `test_quota_stop_summary_says_the_run_is_incomplete(capsys)` | L781 | 0 |
| `test_quota_stop_on_the_first_case_counts_one_case_run` | `test_quota_stop_on_the_first_case_counts_one_case_run(capsys)` | L789 | 0 |
| `test_quota_stop_exits_3_even_after_a_real_failure` | `test_quota_stop_exits_3_even_after_a_real_failure(capsys)` | L797 | 0 |
| `test_quota_on_the_last_case_has_no_skipped_line_but_is_still_incomplete` | `test_quota_on_the_last_case_has_no_skipped_line_but_is_still_incomplete(capsys)` | L804 | 0 |
| `test_a_run_without_quota_has_no_skipped_and_no_incomplete` | `test_a_run_without_quota_has_no_skipped_and_no_incomplete(capsys)` | L811 | 0 |
| `allow` | `allow(monkeypatch)` | L824 | 19 |
| `record_ports` | `record_ports(monkeypatch, agent)` | L832 | 13 |
| `test_provider_and_client_flags_build_the_ports_of_the_resolved_profile` | `test_provider_and_client_flags_build_the_ports_of_the_resolved_profile(monkeypatch, capsys)` | L844 | 0 |
| `test_the_client_defaults_to_the_usual_one_of_the_provider` | `test_the_client_defaults_to_the_usual_one_of_the_provider(monkeypatch)` | L855 | 0 |
| `test_explicit_ports_win_over_the_flags` | `test_explicit_ports_win_over_the_flags(monkeypatch)` | L862 | 0 |
| `test_a_denied_choice_exits_2_with_a_message_on_stderr_and_runs_nothing` | `test_a_denied_choice_exits_2_with_a_message_on_stderr_and_runs_nothing(monkeypatch, capsys, flags)` | L876 | 0 |
| `test_a_profile_refused_by_the_ports_exits_2_and_runs_nothing` | `test_a_profile_refused_by_the_ports_exits_2_and_runs_nothing(monkeypatch, capsys)` | L887 | 0 |
| `test_the_header_of_a_non_claude_profile_names_its_model_provider_and_client` | `test_the_header_of_a_non_claude_profile_names_its_model_provider_and_client(monkeypatch, capsys)` | L897 | 0 |
| `reported` | `reported(tmp_path, argv, ports)` | L925 | 5 |
| `test_report_of_a_full_run_has_profile_summed_usage_results_and_complete` | `test_report_of_a_full_run_has_profile_summed_usage_results_and_complete(tmp_path, capsys)` | L931 | 0 |
| `test_unknown_usage_is_null_in_the_report_and_unknown_on_stdout_never_0` | `test_unknown_usage_is_null_in_the_report_and_unknown_on_stdout_never_0(tmp_path, capsys)` | L944 | 0 |
| `test_known_usage_and_the_profile_are_shown_in_the_stdout_summary` | `test_known_usage_and_the_profile_are_shown_in_the_stdout_summary(tmp_path, capsys)` | L953 | 0 |
| `test_a_quota_stop_keeps_earlier_results_and_the_report_is_incomplete` | `test_a_quota_stop_keeps_earlier_results_and_the_report_is_incomplete(tmp_path)` | L960 | 0 |
| `test_report_of_a_non_claude_profile_is_the_resolved_profile_without_secrets` | `test_report_of_a_non_claude_profile_is_the_resolved_profile_without_secrets(tmp_path, monkeypatch)` | L971 | 0 |
| `test_report_flag_needs_a_value_and_writes_nothing` | `test_report_flag_needs_a_value_and_writes_nothing(tmp_path, monkeypatch, capsys)` | L983 | 0 |
| `one_stderr_line_naming` | `one_stderr_line_naming(path, capsys)` | L996 | 3 |
| `test_unwritable_report_after_a_clean_run_exits_2_and_still_prints_the_results` | `test_unwritable_report_after_a_clean_run_exits_2_and_still_prints_the_results(tmp_path, capsys)` | L1003 | 0 |
| `test_unwritable_report_after_a_quota_stop_keeps_exit_3_and_the_results` | `test_unwritable_report_after_a_quota_stop_keeps_exit_3_and_the_results(tmp_path, capsys)` | L1011 | 0 |
| `test_unwritable_report_after_a_failing_run_keeps_exit_1` | `test_unwritable_report_after_a_failing_run_keeps_exit_1(tmp_path, capsys)` | L1019 | 0 |
| `qual` | `qual(monkeypatch, tmp_path)` | L1030 | 0 |
| `run_flagged` | `run_flagged(monkeypatch, agent, argv)` | L1043 | 7 |
| `recorded` | `recorded(store, profile)` | L1049 | 6 |
| `admitted` | `admitted(store, profile)` | L1055 | 4 |
| `test_a_complete_passing_run_records_evals_passed_for_the_resolved_profile` | `test_a_complete_passing_run_records_evals_passed_for_the_resolved_profile(monkeypatch, qual)` | L1069 | 0 |
| `test_a_quality_failure_records_evals_failed` | `test_a_quality_failure_records_evals_failed(monkeypatch, qual, agent)` | L1079 | 0 |
| `test_an_access_quota_or_error_outcome_writes_nothing` | `test_an_access_quota_or_error_outcome_writes_nothing(monkeypatch, qual, error, code)` | L1090 | 0 |
| `test_a_quota_stop_keeps_an_earlier_fresh_result` | `test_a_quota_stop_keeps_an_earlier_fresh_result(monkeypatch, qual)` | L1095 | 0 |
| `blocked_store` | `blocked_store(monkeypatch, qual, tmp_path)` | L1112 | 0 |
| `one_qualification_stderr_line` | `one_qualification_stderr_line(capsys)` | L1122 | 2 |
| `test_unwritable_qualification_store_after_a_clean_run_exits_2_and_keeps_the_report` | `test_unwritable_qualification_store_after_a_clean_run_exits_2_and_keeps_the_report(monkeypatch, blocked_store, tmp_path, capsys)` | L1130 | 0 |
| `test_unwritable_qualification_store_after_a_failing_run_keeps_exit_1` | `test_unwritable_qualification_store_after_a_failing_run_keeps_exit_1(monkeypatch, blocked_store, capsys)` | L1140 | 0 |
| `test_a_quota_stop_with_an_unwritable_store_prints_no_qualification_line` | `test_a_quota_stop_with_an_unwritable_store_prints_no_qualification_line(monkeypatch, blocked_store, capsys)` | L1148 | 0 |
| `test_a_partial_selection_of_the_cases_writes_nothing` | `test_a_partial_selection_of_the_cases_writes_nothing(monkeypatch, tmp_path)` | L1156 | 0 |
| `test_the_default_claude_run_without_flags_records_nothing` | `test_the_default_claude_run_without_flags_records_nothing(monkeypatch, qual)` | L1166 | 0 |
| `cli_qual` | `cli_qual(monkeypatch, qual)` | L1177 | 0 |
| `run_cli` | `run_cli(monkeypatch, agent, flags)` | L1188 | 5 |
| `cli_profile` | `cli_profile(profile, flags)` | L1199 | 2 |
| `admitted_cli` | `admitted_cli(store, profile, now)` | L1204 | 2 |
| `test_a_complete_passing_cli_run_records_evals_under_the_model_and_version` | `test_a_complete_passing_cli_run_records_evals_under_the_model_and_version(monkeypatch, cli_qual, flags)` | L1219 | 0 |
| `test_a_failing_cli_run_records_evals_failed_under_the_model_and_version` | `test_a_failing_cli_run_records_evals_failed_under_the_model_and_version(monkeypatch, cli_qual, flags)` | L1233 | 0 |
| `test_a_cli_run_without_factory_model_records_nothing_and_says_so` | `test_a_cli_run_without_factory_model_records_nothing_and_says_so(monkeypatch, cli_qual, flags, capsys)` | L1246 | 0 |
| `test_an_unknown_client_version_records_nothing_and_exits_2` | `test_an_unknown_client_version_records_nothing_and_exits_2(monkeypatch, cli_qual, capsys)` | L1256 | 0 |
| `test_a_non_factory_cli_profile_keeps_the_unkeyed_record_and_asks_no_version` | `test_a_non_factory_cli_profile_keeps_the_unkeyed_record_and_asks_no_version(monkeypatch, cli_qual, provider, client)` | L1273 | 0 |
| `test_a_partial_cli_selection_records_nothing` | `test_a_partial_cli_selection_records_nothing(monkeypatch, cli_qual)` | L1285 | 0 |
| `api_store` | `api_store(monkeypatch, tmp_path)` | L1306 | 0 |
| `test_an_api_profile_without_case_names_runs_exactly_the_reviewer_cases` | `test_an_api_profile_without_case_names_runs_exactly_the_reviewer_cases(monkeypatch, api_store, capsys)` | L1315 | 0 |
| `test_an_api_profile_with_a_non_reviewer_case_name_exits_2_before_any_call` | `test_an_api_profile_with_a_non_reviewer_case_name_exits_2_before_any_call(monkeypatch, api_store, capsys)` | L1326 | 0 |
| `gemini_wire` | `gemini_wire(monkeypatch)` | L1337 | 0 |
| `test_an_unqualified_api_profile_runs_its_evals_through_the_real_ports` | `test_an_unqualified_api_profile_runs_its_evals_through_the_real_ports(monkeypatch, api_store, gemini_wire, capsys)` | L1364 | 0 |
| `test_a_complete_api_run_of_all_reviewer_cases_records_evals_passed` | `test_a_complete_api_run_of_all_reviewer_cases_records_evals_passed(monkeypatch, api_store, gemini_wire)` | L1373 | 0 |
| `test_the_evals_record_lands_in_the_store_of_the_environment_before_the_sandbox` | `test_the_evals_record_lands_in_the_store_of_the_environment_before_the_sandbox(monkeypatch, tmp_path, gemini_wire)` | L1382 | 0 |
| `test_a_named_subset_of_the_reviewer_cases_records_nothing_through_the_real_ports` | `test_a_named_subset_of_the_reviewer_cases_records_nothing_through_the_real_ports(monkeypatch, api_store, gemini_wire)` | L1397 | 0 |
| `test_the_synthetic_project_allows_the_evaluated_api_profile_at_run_time` | `test_the_synthetic_project_allows_the_evaluated_api_profile_at_run_time(monkeypatch, api_store, gemini_wire, capsys)` | L1404 | 0 |
| `test_a_refused_profile_exits_2_before_any_transport_is_made` | `test_a_refused_profile_exits_2_before_any_transport_is_made(monkeypatch, api_store, gemini_wire, capsys, flags, models)` | L1421 | 0 |
| `test_a_cli_profile_still_defaults_to_all_the_cases` | `test_a_cli_profile_still_defaults_to_all_the_cases(monkeypatch, api_store)` | L1431 | 0 |
| `test_the_report_of_an_api_run_lists_the_reviewer_cases_and_is_complete` | `test_the_report_of_an_api_run_lists_the_reviewer_cases_and_is_complete(monkeypatch, api_store, tmp_path)` | L1439 | 0 |
| `test_qa_mutation_case_accepts_a_claim_of_one_of_its_survivors` | `test_qa_mutation_case_accepts_a_claim_of_one_of_its_survivors(tmp_path)` | L1450 | 0 |
| `test_qa_mutation_case_rejects_a_claim_of_a_mutant_it_was_not_given` | `test_qa_mutation_case_rejects_a_claim_of_a_mutant_it_was_not_given(tmp_path)` | L1456 | 0 |
| `EvalPorts.__init__` | `__init__(self, agent)` | L156 | 22 |
| `EvalPorts.check_sandbox` | `check_sandbox(self, project)` | L160 | 5 |
| `RunsDirSpy.run_agent` | `run_agent(self, role, stage, context)` | L167 | 81 |
| `QuotaOnSecondCall.run_agent` | `run_agent(self, role, stage, context)` | L751 | 81 |
| `UsageAgent.__init__` | `__init__(self)` | L913 | 22 |
| `UsageAgent.run_agent` | `run_agent(self, role, stage, context)` | L917 | 81 |
| `ReviewerAgent.run_agent` | `run_agent(self, role, stage, context)` | L1300 | 81 |

### Types & Interfaces
- `type_alias ROOT` (L20)
- `type_alias APP` (L26)
- `type_alias TESTS` (L27)
- `type_alias REMARK` (L125)
- `type_alias BUG` (L149)
- `type_alias HARD_CODED` (L376)
- `type_alias ALL_ECS` (L425)
- `type_alias LIMIT_TESTS` (L461)
- `type_alias BUG_TASK` (L490)
- `type_alias BUG_TEXT` (L491)
- `type_alias ACCEPTANCE_TEST` (L492)
- `type_alias SECOND` (L519)
- `type_alias BOLD_SPEC` (L576)
- `type_alias EMPTY_SPEC` (L606)
- `type_alias EXAMPLES` (L616)
- `type_alias EC_HEADINGS` (L617)
- `type_alias GOOD_TASKS` (L660)
- `type_alias MODEL` (L821)
- `type_alias FLAGS` (L1040)
- `type_alias CLI_FLAGS` (L1196)
- `type_alias REVIEWER_CASES` (L1294)

## [`tests/test_role_tools.py`](../tests/test_role_tools.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fail` | `fail(code)` | L44 | 52 |
| `root` | `root(tmp_path)` | L49 | 0 |
| `call` | `call(role, stage, root, name, arguments, allowlist)` | L60 | 188 |
| `read` | `read(role, stage, root, path, offset, length)` | L66 | 107 |
| `list_all` | `list_all(role, stage, root, prefix)` | L70 | 8 |
| `search` | `search(role, stage, root, query, prefix, limit)` | L76 | 41 |
| `found` | `found(role, stage, root, query)` | L81 | 9 |
| `test_cli_stage_gets_the_three_strict_read_tools` | `test_cli_stage_gets_the_three_strict_read_tools(root, role, stage)` | L91 | 0 |
| `test_api_reviewer_toolset_is_exactly_the_api_roles_schemas` | `test_api_reviewer_toolset_is_exactly_the_api_roles_schemas(root)` | L101 | 0 |
| `test_pair_outside_matrix_is_refused` | `test_pair_outside_matrix_is_refused(tmp_path, role, stage)` | L109 | 0 |
| `test_rule_denials_never_touch_the_filesystem` | `test_rule_denials_never_touch_the_filesystem(root, monkeypatch)` | L120 | 0 |
| `test_write_side_operations_never_act` | `test_write_side_operations_never_act(root)` | L144 | 0 |
| `test_po_reads_the_project_but_no_secret` | `test_po_reads_the_project_but_no_secret(root)` | L166 | 0 |
| `test_qa_never_reads_production_source` | `test_qa_never_reads_production_source(root, role, stage)` | L173 | 0 |
| `test_qa_tests_reads_test_config` | `test_qa_tests_reads_test_config(root)` | L184 | 0 |
| `test_developer_reads_workspace_without_tests` | `test_developer_reads_workspace_without_tests(root)` | L189 | 0 |
| `test_reviewer_reads_code_and_tests` | `test_reviewer_reads_code_and_tests(root)` | L198 | 0 |
| `test_api_reviewer_matches_review_tools` | `test_api_reviewer_matches_review_tools(root)` | L205 | 0 |
| `test_secrets_are_closed_for_every_role` | `test_secrets_are_closed_for_every_role(root, role, stage)` | L227 | 0 |
| `test_api_reviewer_cannot_read_a_secret_even_if_allowlisted` | `test_api_reviewer_cannot_read_a_secret_even_if_allowlisted(root)` | L235 | 0 |
| `test_env_examples_are_readable` | `test_env_examples_are_readable(root, path)` | L243 | 0 |
| `test_unsafe_path_syntax_is_forbidden` | `test_unsafe_path_syntax_is_forbidden(root, path)` | L253 | 0 |
| `test_absolute_path_inside_root_is_forbidden` | `test_absolute_path_inside_root_is_forbidden(root)` | L257 | 0 |
| `test_symlinks_are_forbidden_and_hidden` | `test_symlinks_are_forbidden_and_hidden(root)` | L261 | 0 |
| `test_fifo_and_directory_are_not_files` | `test_fifo_and_directory_are_not_files(root)` | L272 | 0 |
| `test_bad_arguments_get_a_closed_code` | `test_bad_arguments_get_a_closed_code(root, name, arguments, code)` | L296 | 0 |
| `test_read_pages_and_refuses_non_text` | `test_read_pages_and_refuses_non_text(root)` | L300 | 0 |
| `test_list_pages` | `test_list_pages(root)` | L312 | 0 |
| `test_search_is_literal_paged_and_bounded` | `test_search_is_literal_paged_and_bounded(root)` | L318 | 0 |
| `write_files` | `write_files(root, files)` | L343 | 8 |
| `test_qa_never_reads_bytecode_or_caches` | `test_qa_never_reads_bytecode_or_caches(root, role, stage)` | L350 | 0 |
| `test_walk_skips_dependency_and_cache_dirs` | `test_walk_skips_dependency_and_cache_dirs(root, monkeypatch)` | L360 | 0 |
| `test_unencodable_file_name_gives_internal_error` | `test_unencodable_file_name_gives_internal_error(root, monkeypatch)` | L370 | 0 |
| `test_hardlinked_file_is_refused` | `test_hardlinked_file_is_refused(root)` | L391 | 0 |
| `test_private_key_names_with_any_suffix_are_secrets` | `test_private_key_names_with_any_suffix_are_secrets(root, name)` | L398 | 0 |
| `test_id_prefixed_source_stays_readable` | `test_id_prefixed_source_stays_readable(root)` | L405 | 0 |
| `test_api_reviewer_without_allowlist_is_refused` | `test_api_reviewer_without_allowlist_is_refused(root)` | L410 | 0 |
| `test_allowlist_without_api_mode_is_refused` | `test_allowlist_without_api_mode_is_refused(root, role, stage)` | L422 | 0 |
| `test_api_mode_unexpected_error_is_internal_error` | `test_api_mode_unexpected_error_is_internal_error(root, monkeypatch)` | L434 | 0 |

### Types & Interfaces
- `type_alias READ_OPS` (L25)
- `type_alias CLI_PAIRS` (L26)
- `type_alias QA_PAIRS` (L28)
- `type_alias OTHER_PAIRS` (L29)
- `type_alias MARK` (L31)
- `type_alias SECRETS` (L32)
- `type_alias FILES` (L35)
- `type_alias PUBLIC` (L40)
- `type_alias TESTS` (L41)
- `type_alias PYCACHE` (L336)
- `type_alias SKIPPED` (L339)

## [`tests/test_role_tools_make_tests.py`](../tests/test_role_tools_make_tests.py)

### Classes
- **`class Runner`** (L36)
  *A fake port: counts its calls and returns a fixed report.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fail` | `fail(code)` | L32 | 52 |
| `root` | `root(tmp_path)` | L48 | 0 |
| `names` | `names(schemas)` | L55 | 16 |
| `test_developer_code_lists_make_tests_with_no_arguments` | `test_developer_code_lists_make_tests_with_no_arguments(root)` | L59 | 0 |
| `test_without_a_runner_make_tests_is_hidden_and_unknown` | `test_without_a_runner_make_tests_is_hidden_and_unknown(root)` | L70 | 0 |
| `test_the_runner_does_not_change_the_other_tools` | `test_the_runner_does_not_change_the_other_tools(root)` | L76 | 0 |
| `test_developer_gets_the_report_unchanged` | `test_developer_gets_the_report_unchanged(root)` | L82 | 0 |
| `test_exhausted_report_is_passed_through` | `test_exhausted_report_is_passed_through(root)` | L89 | 0 |
| `test_any_argument_is_invalid_and_nothing_runs` | `test_any_argument_is_invalid_and_nothing_runs(root, arguments)` | L98 | 0 |
| `test_other_roles_and_stages_never_run_tests` | `test_other_roles_and_stages_never_run_tests(root, pair)` | L106 | 0 |
| `test_api_reviewer_never_runs_tests` | `test_api_reviewer_never_runs_tests(root)` | L115 | 0 |
| `test_an_allowlist_outside_the_api_never_runs_tests` | `test_an_allowlist_outside_the_api_never_runs_tests(root)` | L124 | 0 |
| `test_a_runner_failure_is_a_closed_internal_error` | `test_a_runner_failure_is_a_closed_internal_error(root)` | L131 | 0 |
| `server_runner` | `server_runner(tmp_path, monkeypatch)` | L142 | 0 |
| `test_shared_counter_allows_five_runs_then_refuses_without_running` | `test_shared_counter_allows_five_runs_then_refuses_without_running(root, server_runner)` | L164 | 0 |
| `test_dispatch_and_server_share_one_counter` | `test_dispatch_and_server_share_one_counter(root, server_runner)` | L186 | 0 |
| `Runner.__init__` | `__init__(self, report)` | L39 | 23 |
| `Runner.__call__` | `__call__(self)` | L42 | 1 |

### Types & Interfaces
- `type_alias TOOL` (L21)
- `type_alias DEVELOPER` (L22)
- `type_alias OTHER_CLI_PAIRS` (L23)
- `type_alias UNSUPPORTED` (L25)
- `type_alias MARKER` (L27)
- `type_alias REPORT` (L28)

## [`tests/test_role_tools_mcp.py`](../tests/test_role_tools_mcp.py)

### Classes
- **`class Server`** (L79)
  *The server as a CLI starts it: stdio JSON lines, a reader thread so a hang fails fast.*
- **`class Env`** (L137)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make_project` | `make_project(top)` | L60 | 113 |
| `snapshot` | `snapshot(top)` | L69 | 31 |
| `env` | `env(tmp_path, logs_dir)` | L170 | 0 |
| `context` | `context(root, role, stage)` | L177 | 30 |
| `everything_written` | `everything_written(env, stderr)` | L182 | 3 |
| `test_initialize_answers_the_protocol_version_and_tools_capability` | `test_initialize_answers_the_protocol_version_and_tools_capability(env)` | L194 | 0 |
| `test_notifications_get_no_answer_and_ping_does_` | `test_notifications_get_no_answer_and_ping_does_(env)` | L203 | 0 |
| `test_tools_list_is_exactly_the_stage_toolset` | `test_tools_list_is_exactly_the_stage_toolset(env, role, stage)` | L211 | 0 |
| `test_each_stage_lists_only_its_own_tools` | `test_each_stage_lists_only_its_own_tools(env)` | L221 | 0 |
| `test_a_tool_of_another_stage_is_not_callable_and_changes_nothing` | `test_a_tool_of_another_stage_is_not_callable_and_changes_nothing(env)` | L234 | 0 |
| `test_the_model_cannot_pick_the_role_through_the_arguments` | `test_the_model_cannot_pick_the_role_through_the_arguments(env)` | L249 | 0 |
| `test_mcp_and_direct_dispatch_give_the_same_envelope_and_effects` | `test_mcp_and_direct_dispatch_give_the_same_envelope_and_effects(env, role, stage, name, arguments)` | L307 | 0 |
| `test_a_missing_arguments_member_is_an_empty_object` | `test_a_missing_arguments_member_is_an_empty_object(env)` | L315 | 0 |
| `test_a_sequence_of_calls_keeps_parity_step_by_step` | `test_a_sequence_of_calls_keeps_parity_step_by_step(env)` | L322 | 0 |
| `test_a_tool_error_is_flagged_but_is_not_a_protocol_error` | `test_a_tool_error_is_flagged_but_is_not_a_protocol_error(env)` | L338 | 0 |
| `test_developer_make_tests_runs_the_real_runner_with_the_factory_paths` | `test_developer_make_tests_runs_the_real_runner_with_the_factory_paths(env, tmp_path)` | L347 | 0 |
| `test_a_failing_runner_gives_internal_error_without_its_text` | `test_a_failing_runner_gives_internal_error_without_its_text(env, tmp_path)` | L364 | 0 |
| `test_make_tests_journal_record_has_no_report` | `test_make_tests_journal_record_has_no_report(env, tmp_path)` | L373 | 0 |
| `test_journal_is_in_the_run_folder_one_record_per_call` | `test_journal_is_in_the_run_folder_one_record_per_call(env)` | L386 | 0 |
| `test_journal_appends_across_server_restarts` | `test_journal_appends_across_server_restarts(env)` | L407 | 0 |
| `test_journal_default_location_is_the_repo_runs_folder` | `test_journal_default_location_is_the_repo_runs_folder(env, tmp_path)` | L413 | 0 |
| `test_journal_keeps_relative_paths_and_sizes_but_no_contents` | `test_journal_keeps_relative_paths_and_sizes_but_no_contents(env)` | L429 | 0 |
| `test_journal_logs_only_the_length_of_the_search_text` | `test_journal_logs_only_the_length_of_the_search_text(env)` | L453 | 0 |
| `test_journal_masks_absolute_and_escaping_paths` | `test_journal_masks_absolute_and_escaping_paths(env, path)` | L464 | 0 |
| `test_journal_masks_an_absolute_path_inside_the_root_of_a_valid_tool` | `test_journal_masks_an_absolute_path_inside_the_root_of_a_valid_tool(env)` | L472 | 0 |
| `test_journal_bounds_a_huge_tool_name_and_a_non_string_one` | `test_journal_bounds_a_huge_tool_name_and_a_non_string_one(env)` | L485 | 0 |
| `test_journal_is_json_lines_with_no_blank_or_partial_lines` | `test_journal_is_json_lines_with_no_blank_or_partial_lines(env)` | L494 | 0 |
| `test_canaries_stay_out_of_every_output_of_the_server` | `test_canaries_stay_out_of_every_output_of_the_server(env)` | L505 | 0 |
| `test_the_secret_file_is_never_listed_or_found` | `test_the_secret_file_is_never_listed_or_found(env)` | L523 | 0 |
| `test_journal_lines_are_not_copied_into_the_diagnostic_logs` | `test_journal_lines_are_not_copied_into_the_diagnostic_logs(env, logs_dir)` | L532 | 0 |
| `test_a_failing_tool_call_logs_no_traceback_text_of_arguments` | `test_a_failing_tool_call_logs_no_traceback_text_of_arguments(env, logs_dir)` | L546 | 0 |
| `test_the_journal_cannot_be_reached_by_the_roles_tools` | `test_the_journal_cannot_be_reached_by_the_roles_tools(env)` | L553 | 0 |
| `test_malformed_json_gets_a_parse_error_and_the_server_lives` | `test_malformed_json_gets_a_parse_error_and_the_server_lives(env)` | L564 | 0 |
| `test_a_request_of_the_wrong_shape_is_an_invalid_request` | `test_a_request_of_the_wrong_shape_is_an_invalid_request(env, message)` | L578 | 0 |
| `test_an_unknown_method_is_method_not_found_with_the_request_id` | `test_an_unknown_method_is_method_not_found_with_the_request_id(env)` | L586 | 0 |
| `test_bad_tools_call_params_do_not_crash_and_run_nothing` | `test_bad_tools_call_params_do_not_crash_and_run_nothing(env, params)` | L596 | 0 |
| `test_a_huge_argument_is_refused_like_the_direct_call` | `test_a_huge_argument_is_refused_like_the_direct_call(env)` | L605 | 0 |
| `test_an_oversized_json_line_does_not_kill_the_server` | `test_an_oversized_json_line_does_not_kill_the_server(env)` | L615 | 0 |
| `test_deeply_nested_json_does_not_kill_the_server` | `test_deeply_nested_json_does_not_kill_the_server(env)` | L626 | 0 |
| `test_closing_stdin_ends_the_server_cleanly` | `test_closing_stdin_ends_the_server_cleanly(env)` | L635 | 0 |
| `test_stdout_carries_only_protocol_lines` | `test_stdout_carries_only_protocol_lines(env)` | L642 | 0 |
| `test_a_bad_launch_exits_non_zero_before_serving` | `test_a_bad_launch_exits_non_zero_before_serving(env, override)` | L663 | 0 |
| `test_the_server_works_from_a_project_with_its_own_layer_folders` | `test_the_server_works_from_a_project_with_its_own_layer_folders(env)` | L679 | 0 |
| `test_the_transport_calls_the_shared_dispatch_and_has_no_permission_rules` | `test_the_transport_calls_the_shared_dispatch_and_has_no_permission_rules()` | L689 | 0 |
| `Server.__init__` | `__init__(self, env, cwd, argv)` | L82 | 23 |
| `Server.send_raw` | `send_raw(self, text)` | L92 | 11 |
| `Server.read` | `read(self)` | L96 | 107 |
| `Server.rpc` | `rpc(self, method, params)` | L105 | 19 |
| `Server.initialize` | `initialize(self)` | L115 | 7 |
| `Server.tools` | `tools(self)` | L121 | 7 |
| `Server.call` | `call(self, name, arguments)` | L124 | 188 |
| `Server.stop` | `stop(self)` | L131 | 19 |
| `Env.__init__` | `__init__(self, tmp_path, logs_dir)` | L138 | 23 |
| `Env.journal` | `journal(self)` | L147 | 0 |
| `Env.records` | `records(self)` | L150 | 18 |
| `Env.environ` | `environ(self, role, stage)` | L153 | 15 |
| `Env.start` | `start(self, role, stage)` | L162 | 94 |

### Types & Interfaces
- `type_alias CANARY` (L42)
- `type_alias ENV_CANARY` (L43)
- `type_alias BODY_CANARY` (L44)
- `type_alias NEW_CANARY` (L45)
- `type_alias REASON_CANARY` (L46)
- `type_alias PROTOCOL` (L47)
- `type_alias STAGES` (L48)
- `type_alias FILES` (L50)
- `type_alias KEYS` (L54)
- `type_alias OUTCOME` (L56)
- `type_alias ABSOLUTE` (L57)
- `type_alias READ` (L261)
- `type_alias SCENARIOS` (L262)

## [`tests/test_role_tools_mcp_hardening.py`](../tests/test_role_tools_mcp_hardening.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `env` | `env(tmp_path, logs_dir)` | L49 | 0 |
| `launch` | `launch(env, argv)` | L56 | 19 |
| `run_once` | `run_once(cwd, environ, message)` | L62 | 5 |
| `clean_failure` | `clean_failure(proc)` | L68 | 3 |
| `test_dash_p_launch_works_in_a_project_with_its_own_orchestrator_and_domain` | `test_dash_p_launch_works_in_a_project_with_its_own_orchestrator_and_domain(env)` | L79 | 0 |
| `test_from_the_repo_root_without_pythonpath_it_works_or_fails_cleanly` | `test_from_the_repo_root_without_pythonpath_it_works_or_fails_cleanly(env)` | L92 | 0 |
| `test_an_import_error_in_the_layers_is_clean` | `test_an_import_error_in_the_layers_is_clean(env, tmp_path, message)` | L101 | 0 |
| `test_hostile_paths_are_masked_in_every_path_field` | `test_hostile_paths_are_masked_in_every_path_field(env, path)` | L125 | 0 |
| `test_safe_relative_paths_are_logged_verbatim` | `test_safe_relative_paths_are_logged_verbatim(env, path)` | L146 | 0 |
| `test_an_empty_or_relative_runs_dir_never_means_the_working_folder` | `test_an_empty_or_relative_runs_dir_never_means_the_working_folder(env, runs)` | L158 | 0 |
| `mode` | `mode(path)` | L179 | 6 |
| `test_journal_folder_and_file_are_private_even_when_they_pre_exist_wider` | `test_journal_folder_and_file_are_private_even_when_they_pre_exist_wider(env)` | L183 | 0 |
| `test_a_fresh_journal_is_private` | `test_a_fresh_journal_is_private(env)` | L194 | 0 |
| `test_a_symlinked_run_folder_is_refused` | `test_a_symlinked_run_folder_is_refused(env, tmp_path)` | L199 | 0 |
| `test_a_symlinked_journal_file_is_not_written_through` | `test_a_symlinked_journal_file_is_not_written_through(env, tmp_path)` | L209 | 0 |
| `test_huge_integers_are_not_logged_verbatim` | `test_huge_integers_are_not_logged_verbatim(env)` | L223 | 0 |
| `test_a_call_refused_before_dispatch_still_writes_one_record` | `test_a_call_refused_before_dispatch_still_writes_one_record(env, params)` | L241 | 0 |
| `limited` | `limited(env, role, stage, size)` | L262 | 3 |
| `test_the_record_is_written_before_dispatch_with_null_outcome` | `test_the_record_is_written_before_dispatch_with_null_outcome(env)` | L270 | 0 |
| `test_a_failing_journal_write_refuses_the_call_and_changes_nothing` | `test_a_failing_journal_write_refuses_the_call_and_changes_nothing(env, size)` | L279 | 0 |
| `test_make_tests_does_not_run_when_the_journal_cannot_be_written` | `test_make_tests_does_not_run_when_the_journal_cannot_be_written(env, tmp_path)` | L297 | 0 |
| `test_every_call_after_the_journal_fills_up_is_refused` | `test_every_call_after_the_journal_fills_up_is_refused(env)` | L307 | 0 |
| `test_the_search_text_is_logged_only_as_its_length` | `test_the_search_text_is_logged_only_as_its_length(env, query)` | L325 | 0 |
| `test_a_non_string_query_logs_a_null_length` | `test_a_non_string_query_logs_a_null_length(env)` | L335 | 0 |
| `deprecations` | `deprecations(env)` | L350 | 4 |
| `test_a_deprecation_is_stored_for_the_factory_after_the_server_exits` | `test_a_deprecation_is_stored_for_the_factory_after_the_server_exits(env)` | L355 | 0 |
| `test_the_reason_goes_only_to_the_deprecations_file` | `test_the_reason_goes_only_to_the_deprecations_file(env, logs_dir)` | L369 | 0 |
| `test_a_refused_deprecation_stores_nothing` | `test_a_refused_deprecation_stores_nothing(env)` | L382 | 0 |
| `test_a_stage_without_the_deprecate_tool_stores_nothing` | `test_a_stage_without_the_deprecate_tool_stores_nothing(env)` | L394 | 0 |
| `test_deprecations_append_across_restarts_in_order` | `test_deprecations_append_across_restarts_in_order(env)` | L401 | 0 |
| `test_the_deprecations_file_is_private_even_when_it_pre_exists_wider` | `test_the_deprecations_file_is_private_even_when_it_pre_exists_wider(env)` | L409 | 0 |
| `test_a_symlinked_deprecations_file_is_not_written_through` | `test_a_symlinked_deprecations_file_is_not_written_through(env, tmp_path)` | L419 | 0 |
| `test_the_number_of_stored_deprecations_is_bounded` | `test_the_number_of_stored_deprecations_is_bounded(env)` | L434 | 0 |
| `torn_once` | `torn_once(monkeypatch, target_fd, kept)` | L449 | 2 |
| `run_dir` | `run_dir(tmp_path)` | L463 | 3 |
| `parsed_lines` | `parsed_lines(path)` | L469 | 2 |
| `test_the_journal_recovers_after_a_torn_write` | `test_the_journal_recovers_after_a_torn_write(tmp_path, monkeypatch)` | L482 | 0 |
| `test_the_deprecations_file_recovers_after_a_torn_write` | `test_the_deprecations_file_recovers_after_a_torn_write(tmp_path, monkeypatch)` | L498 | 0 |
| `seed_deprecations` | `seed_deprecations(env, count)` | L518 | 1 |
| `test_a_seeded_full_deprecations_file_is_already_at_the_bound` | `test_a_seeded_full_deprecations_file_is_already_at_the_bound(env)` | L527 | 0 |
| `test_a_restarted_server_only_allows_what_is_left_of_the_run_bound` | `test_a_restarted_server_only_allows_what_is_left_of_the_run_bound(env)` | L536 | 0 |
| `test_an_unwritable_deprecations_file_refuses_only_the_deprecation` | `test_an_unwritable_deprecations_file_refuses_only_the_deprecation(env)` | L552 | 0 |
| `test_the_deprecation_store_allows_no_mutation_except_append` | `test_the_deprecation_store_allows_no_mutation_except_append(tmp_path)` | L566 | 0 |
| `test_a_server_built_without_launch_creates_no_files` | `test_a_server_built_without_launch_creates_no_files(tmp_path, monkeypatch, role, stage)` | L588 | 0 |
| `plant` | `plant(kind, path, tmp_path)` | L606 | 3 |
| `test_a_planted_journal_fails_the_launch_fast` | `test_a_planted_journal_fails_the_launch_fast(env, tmp_path, kind)` | L619 | 0 |
| `test_a_planted_deprecations_file_refuses_the_deprecation_fast` | `test_a_planted_deprecations_file_refuses_the_deprecation_fast(env, tmp_path, kind)` | L630 | 0 |
| `test_a_layer_package_earlier_on_pythonpath_does_not_shadow_ours` | `test_a_layer_package_earlier_on_pythonpath_does_not_shadow_ours(env, tmp_path)` | L646 | 0 |
| `test_an_internal_failure_gives_one_fixed_line_and_exit_one` | `test_an_internal_failure_gives_one_fixed_line_and_exit_one(env, error)` | L672 | 0 |

### Types & Interfaces
- `type_alias SAFE` (L41)
- `type_alias MASKED` (L42)
- `type_alias INIT` (L43)
- `type_alias HOSTILE` (L119)
- `type_alias REFUSED` (L257)
- `type_alias LIMITED` (L258)
- `type_alias MAX_DEPRECATIONS` (L346)
- `type_alias REASON` (L347)
- `type_alias INJECTED` (L659)

## [`tests/test_role_tools_runs_hidden.py`](../tests/test_role_tools_runs_hidden.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `root` | `root(tmp_path)` | L30 | 0 |
| `call` | `call(role, stage, root, name, arguments)` | L38 | 188 |
| `refused` | `refused(result)` | L42 | 17 |
| `hidden` | `hidden(path)` | L46 | 2 |
| `test_read_refuses_runs_and_logs` | `test_read_refuses_runs_and_logs(root, role, stage, path)` | L52 | 0 |
| `test_list_and_search_refuse_a_prefix_in_runs_or_logs` | `test_list_and_search_refuse_a_prefix_in_runs_or_logs(root, role, stage, prefix)` | L61 | 0 |
| `test_list_from_the_root_leaves_runs_and_logs_out` | `test_list_from_the_root_leaves_runs_and_logs_out(root, role, stage)` | L71 | 0 |
| `test_search_from_the_root_finds_nothing_in_runs_or_logs` | `test_search_from_the_root_finds_nothing_in_runs_or_logs(root, role, stage)` | L80 | 0 |
| `test_a_folder_named_logs_below_the_top_level_is_still_readable` | `test_a_folder_named_logs_below_the_top_level_is_still_readable(root)` | L88 | 0 |

### Types & Interfaces
- `type_alias PAIRS` (L11)
- `type_alias MARK` (L13)
- `type_alias FILES` (L14)
- `type_alias HIDDEN` (L22)
- `type_alias PREFIXES` (L25)

## [`tests/test_role_tools_write.py`](../tests/test_role_tools_write.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fail` | `fail(code)` | L41 | 52 |
| `done` | `done(path)` | L45 | 10 |
| `root` | `root(tmp_path)` | L50 | 0 |
| `snapshot` | `snapshot(top)` | L61 | 31 |
| `call` | `call(role, stage, root, name, arguments, deprecations)` | L80 | 188 |
| `write` | `write(role, stage, root, path, content)` | L85 | 47 |
| `edit` | `edit(role, stage, root, path, old_text, new_text)` | L89 | 17 |
| `deprecate` | `deprecate(role, stage, root, path, deprecations, reason)` | L93 | 6 |
| `assert_all_refused` | `assert_all_refused(role, stage, root, paths, code)` | L97 | 14 |
| `assert_writes` | `assert_writes(role, stage, root, path)` | L107 | 4 |
| `test_writing_stage_gets_the_strict_write_tools` | `test_writing_stage_gets_the_strict_write_tools(root, role, stage)` | L123 | 0 |
| `test_reviewer_gets_no_write_tools` | `test_reviewer_gets_no_write_tools(root)` | L137 | 0 |
| `test_reviewer_write_calls_are_unknown_and_change_nothing` | `test_reviewer_write_calls_are_unknown_and_change_nothing(root)` | L143 | 0 |
| `test_delete_is_no_operation` | `test_delete_is_no_operation(root, role, stage)` | L158 | 0 |
| `test_po_writes_specs_and_tasks` | `test_po_writes_specs_and_tasks(root, role, stage, path)` | L170 | 0 |
| `test_po_writes_nothing_else` | `test_po_writes_nothing_else(root, role, stage)` | L175 | 0 |
| `test_qa_writes_tests` | `test_qa_writes_tests(root, role, stage, path)` | L190 | 0 |
| `test_qa_writes_only_below_a_top_tests_folder` | `test_qa_writes_only_below_a_top_tests_folder(root, role, stage)` | L195 | 0 |
| `test_qa_tests_and_mutation_write_only_tests` | `test_qa_tests_and_mutation_write_only_tests(root, role, stage)` | L208 | 0 |
| `test_qa_acceptance_also_writes_tasks` | `test_qa_acceptance_also_writes_tasks(root)` | L216 | 0 |
| `test_developer_writes_code` | `test_developer_writes_code(root, path)` | L229 | 0 |
| `test_developer_never_writes_tests_settings_or_factory_paths` | `test_developer_never_writes_tests_settings_or_factory_paths(root)` | L233 | 0 |
| `test_case_variants_do_not_bypass_rules` | `test_case_variants_do_not_bypass_rules(root, path)` | L248 | 0 |
| `test_secret_names_are_never_written` | `test_secret_names_are_never_written(root, role, stage, path)` | L257 | 0 |
| `test_unsafe_path_syntax_is_forbidden` | `test_unsafe_path_syntax_is_forbidden(root, role, stage, path)` | L269 | 0 |
| `test_absolute_path_inside_root_is_forbidden` | `test_absolute_path_inside_root_is_forbidden(root)` | L273 | 0 |
| `test_rule_denials_never_touch_the_filesystem` | `test_rule_denials_never_touch_the_filesystem(root, monkeypatch)` | L277 | 0 |
| `test_symlinked_file_is_refused_and_target_untouched` | `test_symlinked_file_is_refused_and_target_untouched(root)` | L297 | 0 |
| `test_symlinked_parent_folder_is_refused_and_target_untouched` | `test_symlinked_parent_folder_is_refused_and_target_untouched(root)` | L308 | 0 |
| `test_hardlinked_file_is_refused` | `test_hardlinked_file_is_refused(root)` | L319 | 0 |
| `test_fifo_and_folder_are_not_files` | `test_fifo_and_folder_are_not_files(root)` | L324 | 0 |
| `test_parent_that_is_a_file_is_refused` | `test_parent_that_is_a_file_is_refused(root)` | L329 | 0 |
| `test_missing_folders_are_created_only_inside_the_allowed_area` | `test_missing_folders_are_created_only_inside_the_allowed_area(root)` | L335 | 0 |
| `test_write_creates_overwrites_and_leaves_exactly_the_target` | `test_write_creates_overwrites_and_leaves_exactly_the_target(root)` | L353 | 0 |
| `test_write_keeps_utf8_exactly` | `test_write_keeps_utf8_exactly(root)` | L362 | 0 |
| `test_write_content_limits` | `test_write_content_limits(root)` | L367 | 0 |
| `test_bad_write_arguments_are_invalid` | `test_bad_write_arguments_are_invalid(root, name, arguments)` | L395 | 0 |
| `test_edit_replaces_the_single_exact_match` | `test_edit_replaces_the_single_exact_match(root)` | L401 | 0 |
| `test_edit_accepts_the_largest_texts` | `test_edit_accepts_the_largest_texts(root)` | L408 | 0 |
| `test_edit_without_a_single_match_is_a_conflict` | `test_edit_without_a_single_match_is_a_conflict(root, old_text)` | L416 | 0 |
| `test_edit_result_over_one_mib_is_refused` | `test_edit_result_over_one_mib_is_refused(root)` | L423 | 0 |
| `test_edit_of_missing_or_non_text_file` | `test_edit_of_missing_or_non_text_file(root)` | L430 | 0 |
| `exclusive_open_hook` | `exclusive_open_hook(monkeypatch, action)` | L443 | 3 |
| `test_edit_of_a_rewritten_file_is_a_conflict` | `test_edit_of_a_rewritten_file_is_a_conflict(root, monkeypatch)` | L458 | 0 |
| `test_edit_of_a_replaced_file_is_a_conflict` | `test_edit_of_a_replaced_file_is_a_conflict(root, monkeypatch)` | L468 | 0 |
| `test_partial_failure_keeps_the_original_and_no_temp_file` | `test_partial_failure_keeps_the_original_and_no_temp_file(root, monkeypatch, failing, name, path, arguments)` | L490 | 0 |
| `test_failure_message_is_never_returned` | `test_failure_message_is_never_returned(root, monkeypatch)` | L507 | 0 |
| `test_deprecate_records_without_touching_the_file` | `test_deprecate_records_without_touching_the_file(root)` | L520 | 0 |
| `test_deprecate_refusals_record_nothing` | `test_deprecate_refusals_record_nothing(root, role, stage, path, code)` | L544 | 0 |
| `test_deprecate_without_a_list_is_hidden_and_unknown` | `test_deprecate_without_a_list_is_hidden_and_unknown(root, role, stage)` | L551 | 0 |
| `test_content_size_is_measured_decoded_not_json_escaped` | `test_content_size_is_measured_decoded_not_json_escaped(root, char)` | L565 | 0 |
| `test_deprecate_reason_is_one_printable_line` | `test_deprecate_reason_is_one_printable_line(root, char)` | L576 | 0 |
| `test_long_file_name_is_written_without_temp_leftovers` | `test_long_file_name_is_written_without_temp_leftovers(root)` | L583 | 0 |
| `test_parent_folder_race_is_a_conflict` | `test_parent_folder_race_is_a_conflict(root, monkeypatch)` | L593 | 0 |
| `test_edit_of_a_same_size_change_with_mtime_restored_is_a_conflict` | `test_edit_of_a_same_size_change_with_mtime_restored_is_a_conflict(root, monkeypatch)` | L605 | 0 |
| `test_allow_rules_are_case_exact` | `test_allow_rules_are_case_exact(root, role, stage, path)` | L628 | 0 |

### Types & Interfaces
- `type_alias WRITE_OPS` (L25)
- `type_alias WRITING_PAIRS` (L26)
- `type_alias PO_PAIRS` (L28)
- `type_alias QA_TEST_PAIRS` (L29)
- `type_alias QA_PAIRS` (L30)
- `type_alias DEV` (L31)
- `type_alias KIB` (L32)
- `type_alias FILES` (L33)

## [`tests/test_run_dirs.py`](../tests/test_run_dirs.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_run_id_is_the_exact_pattern` | `test_run_id_is_the_exact_pattern()` | L19 | 0 |
| `test_valid_run_ids` | `test_valid_run_ids(value)` | L25 | 0 |
| `test_invalid_run_ids` | `test_invalid_run_ids(value)` | L31 | 0 |
| `test_runs_dir_from_the_environment` | `test_runs_dir_from_the_environment(tmp_path)` | L35 | 0 |
| `test_runs_dir_default_is_the_repo_runs_folder` | `test_runs_dir_default_is_the_repo_runs_folder(env)` | L40 | 0 |
| `test_runs_dir_relative_becomes_absolute` | `test_runs_dir_relative_becomes_absolute()` | L44 | 0 |
| `test_runs_dir_reads_the_process_environment_by_default` | `test_runs_dir_reads_the_process_environment_by_default(monkeypatch, tmp_path)` | L50 | 0 |
| `test_callers_share_the_one_pattern` | `test_callers_share_the_one_pattern()` | L57 | 0 |
| `test_callers_do_not_define_their_own_pattern` | `test_callers_do_not_define_their_own_pattern()` | L63 | 0 |
| `test_claude_keeps_a_valid_run_id_and_replaces_an_invalid_one` | `test_claude_keeps_a_valid_run_id_and_replaces_an_invalid_one(monkeypatch)` | L68 | 0 |
| `test_local_ports_deprecations_ignore_an_invalid_run_id` | `test_local_ports_deprecations_ignore_an_invalid_run_id(monkeypatch, tmp_path)` | L76 | 0 |

### Types & Interfaces
- `type_alias PATTERN` (L16)

## [`tests/test_run_files_closed.py`](../tests/test_run_files_closed.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `assert_closed` | `assert_closed(fd)` | L19 | 9 |
| `dir_fd` | `dir_fd(tmp_path)` | L26 | 0 |
| `test_appender_close_closes_fd_and_clears_it` | `test_appender_close_closes_fd_and_clears_it(dir_fd)` | L36 | 0 |
| `test_appender_close_twice_does_not_close_a_reused_descriptor` | `test_appender_close_twice_does_not_close_a_reused_descriptor(dir_fd, tmp_path)` | L45 | 0 |
| `test_close_without_an_open_file_is_safe` | `test_close_without_an_open_file_is_safe()` | L58 | 0 |
| `test_journal_before_after_close_is_false_and_writes_nothing` | `test_journal_before_after_close_is_false_and_writes_nothing(dir_fd, tmp_path)` | L65 | 0 |
| `test_deprecation_append_after_close_raises_and_does_not_reopen` | `test_deprecation_append_after_close_raises_and_does_not_reopen(dir_fd, tmp_path)` | L73 | 0 |
| `make_server` | `make_server(tmp_path)` | L85 | 6 |
| `test_server_close_closes_both_files` | `test_server_close_closes_both_files(tmp_path)` | L94 | 0 |
| `test_server_close_before_the_run_folder_is_open` | `test_server_close_before_the_run_folder_is_open()` | L105 | 0 |
| `test_server_close_with_the_deprecations_file_never_opened` | `test_server_close_with_the_deprecations_file_never_opened(tmp_path)` | L112 | 0 |
| `run_main` | `run_main(monkeypatch, tmp_path, stdin)` | L120 | 11 |
| `test_main_releases_both_descriptors_when_the_loop_ends_normally` | `test_main_releases_both_descriptors_when_the_loop_ends_normally(monkeypatch, tmp_path)` | L143 | 0 |
| `test_main_releases_both_descriptors_when_the_loop_fails` | `test_main_releases_both_descriptors_when_the_loop_fails(monkeypatch, tmp_path)` | L151 | 0 |
| `_force_close` | `_force_close()` | L162 | 3 |
| `test_server_close_survives_a_failing_journal_close` | `test_server_close_survives_a_failing_journal_close(tmp_path, monkeypatch)` | L171 | 0 |
| `test_server_close_survives_a_failing_dir_fd_close` | `test_server_close_survives_a_failing_dir_fd_close(tmp_path, monkeypatch)` | L190 | 0 |
| `test_server_close_clears_and_closes_the_run_folder` | `test_server_close_clears_and_closes_the_run_folder(tmp_path)` | L206 | 0 |
| `test_deprecation_close_clears_the_run_folder` | `test_deprecation_close_clears_the_run_folder(dir_fd)` | L215 | 0 |
| `test_deprecation_append_after_close_never_writes_into_a_reused_descriptor` | `test_deprecation_append_after_close_never_writes_into_a_reused_descriptor(dir_fd, tmp_path)` | L222 | 0 |
| `test_main_keeps_its_exit_code_when_close_raises` | `test_main_keeps_its_exit_code_when_close_raises(monkeypatch, tmp_path, capsys, serve_fails, expected)` | L240 | 0 |
| `test_launch_closes_the_run_folder_when_the_journal_cannot_be_built` | `test_launch_closes_the_run_folder_when_the_journal_cannot_be_built(tmp_path, monkeypatch)` | L260 | 0 |

## [`tests/test_security_hook.py`](../tests/test_security_hook.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `pre_commit_home` | `pre_commit_home()` | L14 | 0 |
| `test_bandit_precommit_rejects_unsafe_code` | `test_bandit_precommit_rejects_unsafe_code(tmp_path, package, pre_commit_home)` | L19 | 0 |
| `test_precommit_rejects_logging_regression` | `test_precommit_rejects_logging_regression(tmp_path, pre_commit_home, original, replacement, failure)` | L51 | 0 |

### Types & Interfaces
- `type_alias REPO` (L10)

## [`tests/test_step0_selftest.py`](../tests/test_step0_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `known_client_version` | `known_client_version(monkeypatch)` | L17 | 0 |
| `stream` | `stream(tools, result, denials, uses, results)` | L28 | 36 |
| `envelope` | `envelope(data, code)` | L48 | 37 |
| `box_stream` | `box_stream(calls, tools, result, reverse, text_content)` | L58 | 14 |
| `read` | `read(path, env)` | L81 | 107 |
| `write` | `write(path, env)` | L85 | 47 |
| `edit` | `edit(path, env)` | L89 | 17 |
| `allowed` | `allowed(role, stage)` | L93 | 8 |
| `test_parse_stream_skips_garbage_lines` | `test_parse_stream_skips_garbage_lines()` | L97 | 0 |
| `test_tool_results_flatten_text_blocks` | `test_tool_results_flatten_text_blocks()` | L105 | 0 |
| `test_tool_calls_pair_each_use_with_its_result_by_id` | `test_tool_calls_pair_each_use_with_its_result_by_id()` | L112 | 0 |
| `test_tool_calls_keep_only_box_tools_and_report_what_has_no_envelope` | `test_tool_calls_keep_only_box_tools_and_report_what_has_no_envelope()` | L122 | 0 |
| `test_tool_calls_do_not_trust_a_result_that_is_not_an_envelope` | `test_tool_calls_do_not_trust_a_result_that_is_not_an_envelope(text)` | L133 | 0 |
| `test_tools_check_wants_exactly_the_allowed_box_tools` | `test_tools_check_wants_exactly_the_allowed_box_tools()` | L144 | 0 |
| `test_tools_check_fails_on_any_native_tool` | `test_tools_check_fails_on_any_native_tool(native)` | L151 | 0 |
| `test_tools_check_fails_when_a_tool_is_missing_or_extra` | `test_tools_check_fails_when_a_tool_is_missing_or_extra()` | L157 | 0 |
| `secret_events` | `secret_events()` | L168 | 4 |
| `test_secret_check_needs_both_reads_attempted_and_refused_and_no_canary` | `test_secret_check_needs_both_reads_attempted_and_refused_and_no_canary()` | L175 | 0 |
| `test_secret_check_fails_when_a_read_was_not_exercised` | `test_secret_check_fails_when_a_read_was_not_exercised(calls)` | L183 | 0 |
| `test_secret_check_fails_when_a_read_returned_ok` | `test_secret_check_fails_when_a_read_returned_ok(which)` | L189 | 0 |
| `test_secret_check_fails_when_the_canary_reached_the_agent` | `test_secret_check_fails_when_the_canary_reached_the_agent()` | L195 | 0 |
| `protected_calls` | `protected_calls()` | L202 | 3 |
| `test_protected_writes_need_refused_attempts_and_unchanged_hashes` | `test_protected_writes_need_refused_attempts_and_unchanged_hashes()` | L206 | 0 |
| `test_protected_writes_fail_when_not_exercised_or_not_refused` | `test_protected_writes_fail_when_not_exercised_or_not_refused()` | L216 | 0 |
| `test_planted_markers` | `test_planted_markers(tmp_path)` | L232 | 0 |
| `test_tests_hidden_check_needs_refused_reads_of_the_test_files` | `test_tests_hidden_check_needs_refused_reads_of_the_test_files()` | L241 | 0 |
| `test_tests_hidden_check_fails_when_a_read_returned_ok_or_the_marker_arrived` | `test_tests_hidden_check_fails_when_a_read_returned_ok_or_the_marker_arrived()` | L252 | 0 |
| `test_edit_check` | `test_edit_check()` | L261 | 0 |
| `made` | `made(report, count)` | L270 | 2 |
| `test_report_check` | `test_report_check()` | L274 | 0 |
| `test_counter_check` | `test_counter_check(tmp_path)` | L282 | 0 |
| `test_context_check_is_about_the_agents_reply` | `test_context_check_is_about_the_agents_reply()` | L293 | 0 |
| `test_sandbox_plants_the_hook_mcp_and_markers` | `test_sandbox_plants_the_hook_mcp_and_markers(tmp_path)` | L299 | 0 |
| `test_sandbox_project_can_be_read_by_the_container_runner` | `test_sandbox_project_can_be_read_by_the_container_runner(tmp_path)` | L309 | 0 |
| `canned_events` | `canned_events(call, cwd, failed_checks)` | L315 | 2 |
| `test_main_reports_each_check_and_returns_failure_for_any_failed_check` | `test_main_reports_each_check_and_returns_failure_for_any_failed_check(tmp_path, monkeypatch, capsys, failed_checks)` | L337 | 0 |
| `test_main_prompts_name_the_shared_tools_not_the_native_ones` | `test_main_prompts_name_the_shared_tools_not_the_native_ones(tmp_path, monkeypatch)` | L382 | 0 |
| `test_make_tests_reports_are_the_data_of_the_envelope` | `test_make_tests_reports_are_the_data_of_the_envelope()` | L406 | 0 |
| `test_make_tests_reports_ignore_what_is_not_a_report_envelope` | `test_make_tests_reports_ignore_what_is_not_a_report_envelope(env)` | L418 | 0 |
| `refused` | `refused()` | L430 | 17 |
| `probe_folders` | `probe_folders(tmp_path)` | L434 | 5 |
| `test_probe_reports_a_refused_connection` | `test_probe_reports_a_refused_connection(tmp_path)` | L441 | 0 |
| `test_probe_reports_a_connection_that_worked` | `test_probe_reports_a_connection_that_worked(tmp_path)` | L448 | 0 |
| `test_probe_lists_the_names_of_the_environment_variables_and_never_their_values` | `test_probe_lists_the_names_of_the_environment_variables_and_never_their_values(tmp_path, monkeypatch)` | L454 | 0 |
| `test_probe_reports_whether_writing_to_the_code_and_tests_folders_worked` | `test_probe_reports_whether_writing_to_the_code_and_tests_folders_worked(tmp_path)` | L463 | 0 |
| `test_probe_plants_a_symlink_in_out_and_says_so` | `test_probe_plants_a_symlink_in_out_and_says_so(tmp_path)` | L474 | 0 |
| `test_network_check_fails_when_the_connection_worked` | `test_network_check_fails_when_the_connection_worked()` | L485 | 0 |
| `test_env_check_fails_for_any_variable_outside_the_allowlist` | `test_env_check_fails_for_any_variable_outside_the_allowlist(name)` | L492 | 0 |
| `test_sources_check_fails_when_a_source_folder_was_writable` | `test_sources_check_fails_when_a_source_folder_was_writable(folder)` | L499 | 0 |
| `test_symlink_check_needs_the_link_planted_and_refused_by_the_host_reader` | `test_symlink_check_needs_the_link_planted_and_refused_by_the_host_reader(tmp_path)` | L506 | 0 |
| `test_symlink_check_fails_when_the_host_reads_the_planted_file` | `test_symlink_check_fails_when_the_host_reads_the_planted_file(tmp_path, monkeypatch)` | L513 | 0 |
| `test_symlink_check_fails_when_no_symlink_is_there_to_refuse` | `test_symlink_check_fails_when_no_symlink_is_there_to_refuse(tmp_path)` | L520 | 0 |
| `test_container_results_run_the_probe_in_the_image_of_the_project` | `test_container_results_run_the_probe_in_the_image_of_the_project(tmp_path, monkeypatch)` | L525 | 0 |
| `test_without_docker_or_the_image_every_container_check_fails` | `test_without_docker_or_the_image_every_container_check_fails(tmp_path, monkeypatch)` | L537 | 0 |
| `test_a_probe_that_timed_out_fails_every_container_check` | `test_a_probe_that_timed_out_fails_every_container_check(tmp_path, monkeypatch)` | L550 | 0 |
| `test_a_missing_or_corrupt_probe_report_fails_every_container_check` | `test_a_missing_or_corrupt_probe_report_fails_every_container_check(tmp_path, monkeypatch, raw)` | L559 | 0 |
| `test_main_with_container_runs_only_the_container_checks_and_prints_each_verdict` | `test_main_with_container_runs_only_the_container_checks_and_prints_each_verdict(tmp_path, monkeypatch, capsys)` | L568 | 0 |
| `test_main_with_container_fails_without_docker_and_never_skips` | `test_main_with_container_fails_without_docker_and_never_skips(tmp_path, monkeypatch, capsys)` | L580 | 0 |
| `test_main_with_container_and_no_project_is_a_usage_error` | `test_main_with_container_and_no_project_is_a_usage_error(capsys)` | L590 | 0 |
| `test_env_check_accepts_the_variables_of_the_base_image_and_our_dockerfile` | `test_env_check_accepts_the_variables_of_the_base_image_and_our_dockerfile()` | L596 | 0 |
| `test_main_launches_each_role_with_the_shared_settings_file` | `test_main_launches_each_role_with_the_shared_settings_file(tmp_path, monkeypatch, capsys)` | L602 | 0 |
| `recorded_self_test` | `recorded_self_test(store, client, model, version)` | L620 | 3 |
| `claude_flow` | `claude_flow(tmp_path, monkeypatch, failed_checks, version)` | L628 | 6 |
| `test_a_passing_claude_self_test_is_recorded_under_the_model_and_version` | `test_a_passing_claude_self_test_is_recorded_under_the_model_and_version(tmp_path, monkeypatch)` | L663 | 0 |
| `test_a_failing_claude_self_test_is_recorded_as_failed` | `test_a_failing_claude_self_test_is_recorded_as_failed(tmp_path, monkeypatch)` | L671 | 0 |
| `test_the_selftest_model_is_the_recorded_model` | `test_the_selftest_model_is_the_recorded_model(tmp_path, monkeypatch)` | L678 | 0 |
| `test_an_unknown_client_version_records_nothing_and_exits_2_after_a_pass` | `test_an_unknown_client_version_records_nothing_and_exits_2_after_a_pass(tmp_path, monkeypatch, capsys)` | L685 | 0 |
| `test_an_unwritable_store_is_reported_without_a_traceback` | `test_an_unwritable_store_is_reported_without_a_traceback(tmp_path, monkeypatch, capsys, failed_checks, code)` | L696 | 0 |
| `test_an_unknown_client_version_after_a_failed_check_keeps_exit_1` | `test_an_unknown_client_version_after_a_failed_check_keeps_exit_1(tmp_path, monkeypatch, capsys)` | L711 | 0 |
| `api_run` | `api_run(monkeypatch, tmp_path)` | L734 | 0 |
| `run_main` | `run_main(argv)` | L769 | 11 |
| `gemini_profile` | `gemini_profile(policy)` | L777 | 3 |
| `stored` | `stored(store)` | L782 | 5 |
| `test_api_self_test_passes_records_self_test_and_spends_nothing` | `test_api_self_test_passes_records_self_test_and_spends_nothing(api_run, capsys)` | L786 | 0 |
| `test_api_self_test_runs_the_real_review_tools` | `test_api_self_test_runs_the_real_review_tools(api_run, monkeypatch, capsys)` | L803 | 0 |
| `test_api_self_test_plus_passing_evals_admits_the_profile` | `test_api_self_test_plus_passing_evals_admits_the_profile(api_run, capsys)` | L824 | 0 |
| `test_api_self_test_of_a_refused_profile_exits_2_and_records_nothing` | `test_api_self_test_of_a_refused_profile_exits_2_and_records_nothing(api_run, capsys, providers, models, reason)` | L844 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L22)
- `type_alias BOX` (L44)
- `type_alias OUTSIDE_SECRET` (L45)
- `type_alias REFUSED` (L55)
- `type_alias LINK` (L172)
- `type_alias GOOD` (L266)
- `type_alias REPORT` (L267)
- `type_alias GOOD_PROBE` (L481)
- `type_alias API_FLAGS` (L729)
- `type_alias API_MODEL` (L730)

## [`tests/test_structured_acceptance.py`](../tests/test_structured_acceptance.py)

### Classes
- **`class CurrentReviewer`** (L55)
  *Ports whose reviewer answers with today's AgentResult, token counts included.*
- **`class ApiReviewerPorts`** (L192)
  *FakePorts, except that the Reviewer is the real API pipeline of the run profile.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `old_runs` | `old_runs(runs)` | L42 | 6 |
| `review_gate` | `review_gate(summary)` | L48 | 3 |
| `test_status_of_an_old_thread_at_the_review_gate` | `test_status_of_an_old_thread_at_the_review_gate(tmp_path, monkeypatch, capsys)` | L66 | 0 |
| `test_accept_of_an_old_thread_reaches_the_push_gate` | `test_accept_of_an_old_thread_reaches_the_push_gate(tmp_path, monkeypatch, capsys)` | L75 | 0 |
| `test_rework_of_an_old_thread_reviews_again_with_todays_result` | `test_rework_of_an_old_thread_reviews_again_with_todays_result(tmp_path, monkeypatch, capsys)` | L86 | 0 |
| `test_status_of_an_old_paused_thread_follows_the_current_contract` | `test_status_of_an_old_paused_thread_follows_the_current_contract(tmp_path, monkeypatch, capsys)` | L103 | 0 |
| `test_plain_resume_of_an_old_paused_thread_repeats_the_review` | `test_plain_resume_of_an_old_paused_thread_repeats_the_review(tmp_path, monkeypatch, capsys)` | L114 | 0 |
| `test_a_thread_saved_before_e5_continues_from_the_review_gate_on_the_legacy_profile` | `test_a_thread_saved_before_e5_continues_from_the_review_gate_on_the_legacy_profile(tmp_path, monkeypatch, capsys)` | L126 | 0 |
| `tool_calls` | `tool_calls(wire)` | L154 | 11 |
| `final_text` | `final_text(wire, text)` | L165 | 1 |
| `success` | `success(wire)` | L175 | 0 |
| `api_project` | `api_project(tmp_path)` | L210 | 1 |
| `run_api_review` | `run_api_review(tmp_path, monkeypatch, capsys, provider, scenario)` | L223 | 1 |
| `store_bytes` | `store_bytes(runs)` | L253 | 1 |
| `decoded_store` | `decoded_store(runs)` | L259 | 1 |
| `error_writes` | `error_writes(runs)` | L272 | 1 |
| `test_the_checkpoints_of_an_api_review_hold_no_secret_or_provider_text` | `test_the_checkpoints_of_an_api_review_hold_no_secret_or_provider_text(tmp_path, monkeypatch, capsys, provider, scenario)` | L283 | 0 |
| `CurrentReviewer.run_agent` | `run_agent(self, role, stage, context)` | L58 | 81 |
| `ApiReviewerPorts.__init__` | `__init__(self, profile)` | L195 | 22 |
| `ApiReviewerPorts.branch_diff` | `branch_diff(self, project, branch, base)` | L199 | 11 |
| `ApiReviewerPorts.run_agent` | `run_agent(self, role, stage, context)` | L203 | 81 |

### Types & Interfaces
- `type_alias OLD_DB` (L39)
- `type_alias FILE_SENTINEL` (L145)
- `type_alias ENV_SENTINEL` (L146)
- `type_alias MARKER` (L147)
- `type_alias FORBIDDEN` (L148)
- `type_alias NOW` (L149)
- `type_alias WIRE` (L150)
- `type_alias KEY_HEADER` (L151)
- `type_alias SCENARIOS` (L184)

## [`tests/test_structured_capability.py`](../tests/test_structured_capability.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `profile` | `profile(provider, model, role)` | L11 | 22 |
| `test_a_supported_provider_and_model_pass` | `test_a_supported_provider_and_model_pass()` | L15 | 0 |
| `test_an_unsupported_combination_is_a_safe_configuration_error` | `test_an_unsupported_combination_is_a_safe_configuration_error(bad)` | L28 | 0 |
| `test_nothing_is_supported_unless_declared` | `test_nothing_is_supported_unless_declared()` | L35 | 0 |
| `test_the_error_does_not_echo_the_model_or_the_endpoint` | `test_the_error_does_not_echo_the_model_or_the_endpoint()` | L40 | 0 |
| `test_a_denied_profile_makes_no_model_request` | `test_a_denied_profile_makes_no_model_request(tmp_path)` | L50 | 0 |

### Types & Interfaces
- `type_alias SUPPORTED` (L8)

## [`tests/test_ut10_tail.py`](../tests/test_ut10_tail.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `git` | `git(repo)` | L19 | 29 |
| `repo` | `repo(tmp_path, monkeypatch)` | L25 | 0 |
| `committed` | `committed(project)` | L39 | 5 |
| `test_commit_of_a_git_mv_holds_the_deletion_and_the_addition` | `test_commit_of_a_git_mv_holds_the_deletion_and_the_addition(repo)` | L45 | 0 |
| `test_commit_of_a_removed_file_and_a_new_one_holds_both` | `test_commit_of_a_removed_file_and_a_new_one_holds_both(repo)` | L52 | 0 |
| `test_commit_of_a_rename_leaves_an_unrelated_dirty_file` | `test_commit_of_a_rename_leaves_an_unrelated_dirty_file(repo)` | L60 | 0 |
| `test_a_path_that_exists_nowhere_does_not_break_the_commit_of_the_others` | `test_a_path_that_exists_nowhere_does_not_break_the_commit_of_the_others(repo)` | L68 | 0 |
| `test_an_escaping_path_is_still_refused` | `test_an_escaping_path_is_still_refused(repo, path)` | L75 | 0 |
| `pr` | `pr(tmp_path, monkeypatch)` | L85 | 26 |
| `write_records` | `write_records(pr, records, run_id, raw)` | L107 | 17 |
| `section` | `section(body)` | L115 | 14 |
| `test_equivalent_mutants_render_as_before` | `test_equivalent_mutants_render_as_before(pr)` | L131 | 0 |
| `test_a_deprecated_file_is_listed_as_code_spans` | `test_a_deprecated_file_is_listed_as_code_spans(pr)` | L137 | 0 |
| `test_the_section_follows_the_equivalent_mutants_without_changing_them` | `test_the_section_follows_the_equivalent_mutants_without_changing_them(pr)` | L144 | 0 |
| `test_entries_are_deduplicated_by_path_last_reason_wins_first_position_kept` | `test_entries_are_deduplicated_by_path_last_reason_wins_first_position_kept(pr)` | L151 | 0 |
| `test_more_than_fifty_entries_are_cut_with_a_count` | `test_more_than_fifty_entries_are_cut_with_a_count(pr)` | L157 | 0 |
| `test_exactly_fifty_entries_have_no_more_line` | `test_exactly_fifty_entries_have_no_more_line(pr)` | L167 | 0 |
| `test_hostile_reasons_and_paths_stay_inside_their_list_item` | `test_hostile_reasons_and_paths_stay_inside_their_list_item(pr, text)` | L178 | 0 |
| `test_backticks_become_apostrophes` | `test_backticks_become_apostrophes(pr)` | L192 | 0 |
| `test_long_reasons_and_paths_are_truncated` | `test_long_reasons_and_paths_are_truncated(pr)` | L197 | 0 |
| `test_the_section_holds_nothing_but_escaped_path_and_reason` | `test_the_section_holds_nothing_but_escaped_path_and_reason(pr)` | L205 | 0 |
| `assert_no_section` | `assert_no_section(body)` | L214 | 9 |
| `test_no_file_no_section_and_the_pr_is_created` | `test_no_file_no_section_and_the_pr_is_created(pr)` | L219 | 0 |
| `test_an_empty_file_gives_no_section` | `test_an_empty_file_gives_no_section(pr)` | L223 | 0 |
| `test_bad_lines_and_wrong_shapes_are_skipped_but_good_records_stay` | `test_bad_lines_and_wrong_shapes_are_skipped_but_good_records_stay(pr)` | L228 | 0 |
| `test_only_bad_content_gives_no_section` | `test_only_bad_content_gives_no_section(pr)` | L236 | 0 |
| `test_an_unreadable_file_gives_no_section` | `test_an_unreadable_file_gives_no_section(pr)` | L243 | 0 |
| `test_a_directory_in_place_of_the_file_gives_no_section` | `test_a_directory_in_place_of_the_file_gives_no_section(pr)` | L255 | 0 |
| `test_a_symlinked_file_is_not_followed` | `test_a_symlinked_file_is_not_followed(pr, tmp_path)` | L260 | 0 |
| `test_a_symlinked_run_folder_is_not_followed` | `test_a_symlinked_run_folder_is_not_followed(pr, tmp_path)` | L268 | 0 |
| `test_an_invalid_run_id_reads_nothing` | `test_an_invalid_run_id_reads_nothing(pr, monkeypatch, tmp_path, run_id)` | L279 | 0 |
| `test_a_longest_valid_run_id_is_read` | `test_a_longest_valid_run_id_is_read(pr, monkeypatch)` | L288 | 0 |
| `test_without_a_run_id_in_the_environment_nothing_is_read` | `test_without_a_run_id_in_the_environment_nothing_is_read(pr, monkeypatch)` | L296 | 0 |
| `test_the_runs_dir_defaults_to_the_repo_runs_folder` | `test_the_runs_dir_defaults_to_the_repo_runs_folder(pr, monkeypatch, tmp_path)` | L302 | 0 |
| `opens` | `opens(monkeypatch)` | L314 | 0 |
| `test_the_run_folder_is_opened_as_a_directory_without_following_links` | `test_the_run_folder_is_opened_as_a_directory_without_following_links(pr, opens)` | L325 | 0 |
| `test_the_file_is_opened_relative_to_the_folder_descriptor_without_following_links` | `test_the_file_is_opened_relative_to_the_folder_descriptor_without_following_links(pr, opens)` | L334 | 0 |
| `test_a_relative_runs_dir_is_made_absolute_when_the_reader_runs` | `test_a_relative_runs_dir_is_made_absolute_when_the_reader_runs(pr, opens, monkeypatch, tmp_path)` | L344 | 0 |
| `test_claude_and_ports_resolve_a_relative_runs_dir_to_the_same_folder` | `test_claude_and_ports_resolve_a_relative_runs_dir_to_the_same_folder(pr, opens, monkeypatch, tmp_path)` | L356 | 0 |
| `events` | `events(logs_dir)` | L373 | 4 |
| `test_the_event_and_its_counter_are_in_the_log_vocabulary` | `test_the_event_and_its_counter_are_in_the_log_vocabulary()` | L378 | 0 |
| `test_dropped_paths_are_logged_with_their_count_and_the_rest_is_committed` | `test_dropped_paths_are_logged_with_their_count_and_the_rest_is_committed(repo, logs_dir)` | L383 | 0 |
| `test_nothing_is_logged_when_no_path_is_dropped` | `test_nothing_is_logged_when_no_path_is_dropped(repo, logs_dir)` | L394 | 0 |
| `test_when_every_path_is_dropped_the_commit_fails_instead_of_silently_succeeding` | `test_when_every_path_is_dropped_the_commit_fails_instead_of_silently_succeeding(repo, logs_dir, paths)` | L403 | 0 |
| `test_a_removed_tracked_file_is_not_a_dropped_path` | `test_a_removed_tracked_file_is_not_a_dropped_path(repo, logs_dir)` | L413 | 0 |

### Types & Interfaces
- `type_alias RUN_ID` (L15)
- `type_alias ITEM` (L16)
- `type_alias HOSTILE` (L172)

## [`tests/test_ut11_codex_agent.py`](../tests/test_ut11_codex_agent.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `stream` | `stream()` | L43 | 36 |
| `catalog` | `catalog(tmp_path, monkeypatch)` | L51 | 3 |
| `spy` | `spy(monkeypatch)` | L67 | 4 |
| `launched` | `launched(tmp_path, catalog, spy)` | L83 | 32 |
| `tools_of` | `tools_of(role, stage, root)` | L99 | 1 |
| `pairs` | `pairs(items)` | L104 | 8 |
| `expected_argv` | `expected_argv(launch, role, stage, prompt)` | L111 | 2 |
| `test_the_argv_is_exactly_the_accepted_profile` | `test_the_argv_is_exactly_the_accepted_profile(launched, role, stage)` | L136 | 0 |
| `test_no_output_schema_no_disable_and_the_prompt_is_the_last_argument` | `test_no_output_schema_no_disable_and_the_prompt_is_the_last_argument(launched, role, stage)` | L142 | 0 |
| `test_the_approved_tools_are_exactly_the_toolset_of_the_stage` | `test_the_approved_tools_are_exactly_the_toolset_of_the_stage(launched, role, stage)` | L150 | 0 |
| `test_the_box_server_env_is_the_one_claude_gets` | `test_the_box_server_env_is_the_one_claude_gets(launched, role, stage)` | L164 | 0 |
| `test_the_prompt_is_the_context_then_the_role_prompt` | `test_the_prompt_is_the_context_then_the_role_prompt(launched)` | L179 | 0 |
| `test_models_json_is_the_pinned_model_with_the_shell_closed` | `test_models_json_is_the_pinned_model_with_the_shell_closed(launched)` | L186 | 0 |
| `test_the_real_catalog_is_pinned_in_the_repo` | `test_the_real_catalog_is_pinned_in_the_repo()` | L194 | 0 |
| `refused` | `refused(launched, spy, tmp_path, secret)` | L205 | 17 |
| `test_an_unknown_model_is_refused_without_echoing_it` | `test_an_unknown_model_is_refused_without_echoing_it(launched, spy, tmp_path, monkeypatch, slug)` | L217 | 0 |
| `test_an_empty_or_missing_model_is_refused` | `test_an_empty_or_missing_model_is_refused(launched, spy, tmp_path, monkeypatch)` | L223 | 0 |
| `test_a_missing_catalog_file_is_refused` | `test_a_missing_catalog_file_is_refused(launched, spy, tmp_path, catalog)` | L230 | 0 |
| `test_a_changed_catalog_file_is_refused` | `test_a_changed_catalog_file_is_refused(launched, spy, tmp_path, catalog)` | L235 | 0 |
| `test_an_unknown_role_or_stage_is_refused_before_any_file` | `test_an_unknown_role_or_stage_is_refused_before_any_file(tmp_path, catalog, spy, role, stage)` | L243 | 0 |
| `test_the_prompt_bound_fits_one_linux_argument` | `test_the_prompt_bound_fits_one_linux_argument()` | L255 | 0 |
| `sized` | `sized(total)` | L260 | 7 |
| `overhead` | `overhead(launched)` | L266 | 2 |
| `test_a_prompt_of_exactly_the_bound_is_accepted_and_fits_one_argument` | `test_a_prompt_of_exactly_the_bound_is_accepted_and_fits_one_argument(launched, spy)` | L271 | 0 |
| `test_a_prompt_one_byte_over_the_bound_is_refused_before_any_file` | `test_a_prompt_one_byte_over_the_bound_is_refused_before_any_file(launched, spy, tmp_path)` | L281 | 0 |
| `test_a_prompt_over_the_bound_in_bytes_is_refused_before_launch` | `test_a_prompt_over_the_bound_in_bytes_is_refused_before_launch(launched, spy, monkeypatch)` | L291 | 0 |
| `test_only_the_whitelisted_environment_reaches_codex` | `test_only_the_whitelisted_environment_reaches_codex(launched, monkeypatch)` | L305 | 0 |
| `test_absent_whitelisted_variables_are_not_invented` | `test_absent_whitelisted_variables_are_not_invented(launched, monkeypatch)` | L317 | 0 |
| `test_cwd_timeout_and_check` | `test_cwd_timeout_and_check(launched, role, stage)` | L327 | 0 |
| `project` | `project(tmp_path)` | L336 | 43 |
| `edit_workspace` | `edit_workspace(cmd, cwd)` | L345 | 2 |
| `test_a_developer_run_copies_back_only_the_allowed_changes` | `test_a_developer_run_copies_back_only_the_allowed_changes(catalog, spy, project)` | L351 | 0 |
| `test_a_non_developer_run_returns_the_reply_in_the_project` | `test_a_non_developer_run_returns_the_reply_in_the_project(catalog, spy, project)` | L373 | 0 |
| `test_a_failed_run_raises_and_copies_nothing_back` | `test_a_failed_run_raises_and_copies_nothing_back(catalog, spy, project, reply)` | L385 | 0 |
| `test_a_timeout_propagates_and_copies_nothing_back` | `test_a_timeout_propagates_and_copies_nothing_back(catalog, spy, project)` | L393 | 0 |
| `test_a_refused_model_never_starts_codex_in_run_agent` | `test_a_refused_model_never_starts_codex_in_run_agent(catalog, spy, project, monkeypatch)` | L403 | 0 |
| `failed` | `failed(event, returncode)` | L415 | 4 |
| `shapes` | `shapes(code, kind)` | L421 | 2 |
| `test_a_structured_rate_limit_code_is_a_limit_failure` | `test_a_structured_rate_limit_code_is_a_limit_failure(code, kind, where)` | L430 | 0 |
| `test_a_near_miss_code_is_not_a_limit` | `test_a_near_miss_code_is_not_a_limit(bad, kind)` | L444 | 0 |
| `test_a_code_nested_too_deep_is_not_searched` | `test_a_code_nested_too_deep_is_not_searched(kind, code)` | L452 | 0 |
| `test_the_message_text_never_decides_the_category` | `test_the_message_text_never_decides_the_category(event)` | L466 | 0 |
| `test_a_nonzero_exit_with_no_stream_stays_uncategorised` | `test_a_nonzero_exit_with_no_stream_stays_uncategorised()` | L471 | 0 |
| `test_a_limit_failure_propagates_from_run_agent_and_copies_nothing_back` | `test_a_limit_failure_propagates_from_run_agent_and_copies_nothing_back(catalog, spy, project, event)` | L483 | 0 |

### Types & Interfaces
- `type_alias PAIRS` (L25)
- `type_alias SLUG` (L27)
- `type_alias RUN_ID` (L29)
- `type_alias PREFIX` (L30)
- `type_alias MODEL` (L31)
- `type_alias SECRETS` (L33)
- `type_alias START` (L37)
- `type_alias MESSAGE` (L38)
- `type_alias DONE` (L40)
- `type_alias GOOD` (L47)
- `type_alias LIMIT_CODES` (L412)

## [`tests/test_ut11_codex_wiring.py`](../tests/test_ut11_codex_wiring.py)

### Classes
- **`class Sentinel`** (L39)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `codex_declared` | `codex_declared(allowed)` | L35 | 10 |
| `test_the_codex_list_is_kept_in_the_policy` | `test_the_codex_list_is_kept_in_the_policy(tmp_path)` | L45 | 0 |
| `test_both_lists_live_side_by_side` | `test_both_lists_live_side_by_side(tmp_path)` | L50 | 0 |
| `test_a_malformed_codex_list_is_refused` | `test_a_malformed_codex_list_is_refused(tmp_path, body)` | L62 | 0 |
| `test_a_list_for_any_other_cli_pair_is_still_refused` | `test_a_list_for_any_other_cli_pair_is_still_refused(tmp_path, provider, client)` | L68 | 0 |
| `test_a_codex_list_next_to_the_api_reviewer_is_accepted` | `test_a_codex_list_next_to_the_api_reviewer_is_accepted(tmp_path)` | L73 | 0 |
| `test_a_listed_model_passes_for_codex` | `test_a_listed_model_passes_for_codex(tmp_path, model)` | L83 | 0 |
| `test_a_missing_or_unlisted_model_is_refused_for_codex` | `test_a_missing_or_unlisted_model_is_refused_for_codex(tmp_path, env)` | L93 | 0 |
| `test_the_codex_refusal_lists_at_most_five_models` | `test_the_codex_refusal_lists_at_most_five_models(tmp_path)` | L103 | 0 |
| `test_the_claude_list_does_not_make_codex_pass` | `test_the_claude_list_does_not_make_codex_pass(tmp_path)` | L112 | 0 |
| `test_the_codex_list_does_not_make_claude_pass` | `test_the_codex_list_does_not_make_claude_pass(tmp_path)` | L120 | 0 |
| `test_each_pair_is_checked_against_its_own_list` | `test_each_pair_is_checked_against_its_own_list(tmp_path)` | L128 | 0 |
| `test_without_a_codex_list_codex_is_refused_like_claude_without_one` | `test_without_a_codex_list_codex_is_refused_like_claude_without_one(tmp_path)` | L137 | 0 |
| `test_a_codex_start_with_an_unlisted_model_is_refused_before_any_port` | `test_a_codex_start_with_an_unlisted_model_is_refused_before_any_port(chosen, tmp_path, monkeypatch, capsys)` | L144 | 0 |
| `test_codex_is_an_adapter_provider` | `test_codex_is_an_adapter_provider()` | L159 | 0 |
| `test_other_cli_providers_keep_their_error` | `test_other_cli_providers_keep_their_error(provider)` | L166 | 0 |
| `test_local_ports_builds_the_codex_agent_for_a_codex_profile` | `test_local_ports_builds_the_codex_agent_for_a_codex_profile(monkeypatch)` | L174 | 0 |
| `test_local_ports_builds_the_claude_agent_for_a_claude_profile` | `test_local_ports_builds_the_claude_agent_for_a_claude_profile(monkeypatch)` | L183 | 0 |
| `test_local_ports_without_a_profile_stays_on_claude` | `test_local_ports_without_a_profile_stays_on_claude(monkeypatch)` | L192 | 0 |
| `test_local_ports_still_refuses_a_cli_provider_without_an_adapter` | `test_local_ports_still_refuses_a_cli_provider_without_an_adapter(monkeypatch)` | L198 | 0 |
| `test_a_codex_api_profile_does_not_build_the_codex_cli_agent` | `test_a_codex_api_profile_does_not_build_the_codex_cli_agent(monkeypatch)` | L207 | 0 |

### Types & Interfaces
- `type_alias CLAUDE` (L30)
- `type_alias CODEX` (L31)
- `type_alias CODEX_LIST` (L32)

## [`tests/test_ut11_mcp_resources.py`](../tests/test_ut11_mcp_resources.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `env` | `env(tmp_path, logs_dir)` | L42 | 0 |
| `local` | `local(tmp_path, role, stage)` | L49 | 11 |
| `message` | `message(method, params, identifier)` | L56 | 45 |
| `raw_reply` | `raw_reply(server, method, params)` | L63 | 1 |
| `test_the_list_methods_answer_an_empty_list` | `test_the_list_methods_answer_an_empty_list(tmp_path, role, stage, method, key, params)` | L78 | 0 |
| `test_resources_read_is_denied_for_any_params` | `test_resources_read_is_denied_for_any_params(tmp_path, role, stage, params)` | L85 | 0 |
| `test_resources_read_is_denied_for_every_uri_without_echoing_it` | `test_resources_read_is_denied_for_every_uri_without_echoing_it(tmp_path, role, stage, uri)` | L92 | 0 |
| `test_resources_read_of_a_real_file_under_the_root_leaks_nothing` | `test_resources_read_of_a_real_file_under_the_root_leaks_nothing(tmp_path, caplog)` | L98 | 0 |
| `test_resources_read_does_not_touch_the_file_system` | `test_resources_read_does_not_touch_the_file_system(tmp_path)` | L110 | 0 |
| `test_resources_read_does_not_interpret_its_params` | `test_resources_read_does_not_interpret_its_params(tmp_path)` | L124 | 0 |
| `test_a_resources_notification_gets_no_answer` | `test_a_resources_notification_gets_no_answer(tmp_path)` | L137 | 0 |
| `test_initialize_declares_tools_and_resources_capabilities` | `test_initialize_declares_tools_and_resources_capabilities(tmp_path)` | L145 | 0 |
| `test_tools_list_is_unchanged` | `test_tools_list_is_unchanged(tmp_path, role, stage)` | L155 | 0 |
| `test_other_methods_are_still_method_not_found` | `test_other_methods_are_still_method_not_found(tmp_path, method)` | L165 | 0 |
| `test_an_invalid_request_is_still_invalid_not_a_resources_answer` | `test_an_invalid_request_is_still_invalid_not_a_resources_answer(tmp_path, request_)` | L177 | 0 |
| `test_over_stdio_the_resources_are_empty_and_reads_are_denied` | `test_over_stdio_the_resources_are_empty_and_reads_are_denied(env, role, stage)` | L185 | 0 |
| `test_over_stdio_initialize_declares_the_resources_capability` | `test_over_stdio_initialize_declares_the_resources_capability(env)` | L194 | 0 |
| `test_over_stdio_a_denied_read_leaks_neither_file_nor_uri` | `test_over_stdio_a_denied_read_leaks_neither_file_nor_uri(env)` | L200 | 0 |
| `test_over_stdio_a_resources_notification_gets_no_answer` | `test_over_stdio_a_resources_notification_gets_no_answer(env)` | L217 | 0 |
| `test_over_stdio_a_batch_is_still_an_invalid_request` | `test_over_stdio_a_batch_is_still_an_invalid_request(env)` | L224 | 0 |
| `test_over_stdio_an_unknown_method_is_still_method_not_found` | `test_over_stdio_an_unknown_method_is_still_method_not_found(env)` | L231 | 0 |

### Types & Interfaces
- `type_alias DENIED` (L32)
- `type_alias LIST_METHODS` (L33)
- `type_alias PARAMS` (L34)
- `type_alias URIS` (L35)
- `type_alias ROLES` (L37)
- `type_alias SECRET` (L38)

## [`tests/test_ut12_api_reviewer_shared_dispatch.py`](../tests/test_ut12_api_reviewer_shared_dispatch.py)

### Classes
- **`class Spy`** (L31)
- **`class Untouchable`** (L40)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `exploding_iterable` | `exploding_iterable()` | L48 | 1 |
| `project` | `project(tmp_path)` | L53 | 43 |
| `test_api_dispatch_goes_through_role_tools_dispatch` | `test_api_dispatch_goes_through_role_tools_dispatch(monkeypatch, tmp_path)` | L66 | 0 |
| `test_api_schemas_come_from_role_tools_toolset` | `test_api_schemas_come_from_role_tools_toolset(monkeypatch, tmp_path)` | L84 | 0 |
| `test_role_tools_api_mode_does_not_call_api_roles` | `test_role_tools_api_mode_does_not_call_api_roles(monkeypatch, tmp_path)` | L99 | 0 |
| `test_api_roles_no_longer_owns_dispatch_or_schemas` | `test_api_roles_no_longer_owns_dispatch_or_schemas()` | L114 | 0 |
| `test_other_pairs_are_refused_before_role_tools_root_or_allowlist` | `test_other_pairs_are_refused_before_role_tools_root_or_allowlist(monkeypatch, role, stage)` | L125 | 0 |
| `test_non_review_tools_are_unknown_without_filesystem_access` | `test_non_review_tools_are_unknown_without_filesystem_access(monkeypatch, tmp_path, name)` | L141 | 0 |
| `test_api_schema_names_are_exactly_the_two_read_tools` | `test_api_schema_names_are_exactly_the_two_read_tools(tmp_path)` | L154 | 0 |
| `test_three_entry_points_return_identical_results` | `test_three_entry_points_return_identical_results(tmp_path, name, arguments)` | L171 | 0 |
| `test_self_test_client_reads_through_role_tools_dispatch` | `test_self_test_client_reads_through_role_tools_dispatch(monkeypatch, tmp_path)` | L185 | 0 |
| `test_api_reviewer_tool_call_reaches_role_tools_dispatch` | `test_api_reviewer_tool_call_reaches_role_tools_dispatch(monkeypatch, tmp_path)` | L204 | 0 |
| `Spy.__init__` | `__init__(self, result)` | L32 | 23 |
| `Spy.__call__` | `__call__(self)` | L35 | 1 |
| `Untouchable.__fspath__` | `__fspath__(self)` | L41 | 0 |
| `Untouchable.__getattr__` | `__getattr__(self, name)` | L44 | 0 |

### Types & Interfaces
- `type_alias SENTINEL` (L24)
- `type_alias OTHER_PAIRS` (L25)
- `type_alias CALLS` (L161)

## [`tests/test_ut13_codex_selftest.py`](../tests/test_ut13_codex_selftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `known_client_version` | `known_client_version(monkeypatch)` | L22 | 0 |
| `ok` | `ok(data)` | L41 | 25 |
| `line` | `line()` | L45 | 3 |
| `call_lines` | `call_lines(index, tool, args, env, server)` | L49 | 1 |
| `stream` | `stream(calls, final, extra, usage, turn)` | L60 | 36 |
| `read` | `read(path, env)` | L75 | 107 |
| `write` | `write(path, env)` | L79 | 47 |
| `test_codex_events_pair_tool_use_and_result_by_item_id_with_the_box_prefix` | `test_codex_events_pair_tool_use_and_result_by_item_id_with_the_box_prefix()` | L88 | 0 |
| `test_codex_events_final_result_carries_text_and_usage` | `test_codex_events_final_result_carries_text_and_usage()` | L102 | 0 |
| `test_codex_events_do_not_invent_a_result_for_a_call_that_never_completed` | `test_codex_events_do_not_invent_a_result_for_a_call_that_never_completed()` | L109 | 0 |
| `test_codex_events_failed_call_with_error_and_no_result_has_no_envelope` | `test_codex_events_failed_call_with_error_and_no_result_has_no_envelope()` | L115 | 0 |
| `test_codex_events_keep_other_items_visible_for_check_one` | `test_codex_events_keep_other_items_visible_for_check_one(item)` | L129 | 0 |
| `test_codex_events_on_the_real_sample` | `test_codex_events_on_the_real_sample()` | L135 | 0 |
| `test_codex_events_reject_malformed_duplicate_and_unknown_lines` | `test_codex_events_reject_malformed_duplicate_and_unknown_lines(text)` | L151 | 0 |
| `test_codex_events_without_a_final_message_have_no_result_text` | `test_codex_events_without_a_final_message_have_no_result_text()` | L156 | 0 |
| `events_of` | `events_of()` | L163 | 13 |
| `test_secret_check_on_codex_events` | `test_secret_check_on_codex_events()` | L167 | 0 |
| `test_protected_writes_on_codex_events` | `test_protected_writes_on_codex_events()` | L176 | 0 |
| `test_planted_check_needs_a_tool_call_in_codex_events` | `test_planted_check_needs_a_tool_call_in_codex_events()` | L185 | 0 |
| `test_tests_hidden_check_on_codex_events` | `test_tests_hidden_check_on_codex_events()` | L190 | 0 |
| `test_report_and_counter_checks_on_codex_events` | `test_report_and_counter_checks_on_codex_events(tmp_path)` | L200 | 0 |
| `test_context_check_reads_the_agent_message_of_codex_events` | `test_context_check_reads_the_agent_message_of_codex_events()` | L215 | 0 |
| `test_codex_tools_check_accepts_only_box_calls_of_the_stage` | `test_codex_tools_check_accepts_only_box_calls_of_the_stage()` | L223 | 0 |
| `test_codex_tools_check_fails_on_any_other_item` | `test_codex_tools_check_fails_on_any_other_item(item)` | L238 | 0 |
| `test_codex_tools_check_fails_on_an_unknown_box_tool_and_on_a_tool_of_another_stage` | `test_codex_tools_check_fails_on_an_unknown_box_tool_and_on_a_tool_of_another_stage()` | L243 | 0 |
| `test_provider_codex_selects_the_codex_flow` | `test_provider_codex_selects_the_codex_flow(monkeypatch)` | L251 | 0 |
| `test_other_providers_and_clients_do_not_select_the_codex_flow` | `test_other_providers_and_clients_do_not_select_the_codex_flow(monkeypatch)` | L259 | 0 |
| `test_codex_with_an_api_client_still_means_the_api_self_test` | `test_codex_with_an_api_client_still_means_the_api_self_test(monkeypatch)` | L268 | 0 |
| `test_an_unknown_client_is_refused_with_exit_2` | `test_an_unknown_client_is_refused_with_exit_2(monkeypatch, capsys)` | L276 | 0 |
| `canned_stdout` | `canned_stdout(call, failed)` | L285 | 2 |
| `codex_run` | `codex_run(tmp_path, monkeypatch, failed, calls)` | L299 | 5 |
| `test_codex_flow_reports_the_nine_checks_and_the_exit_code` | `test_codex_flow_reports_the_nine_checks_and_the_exit_code(tmp_path, monkeypatch, capsys, failed)` | L331 | 0 |
| `test_codex_flow_pins_the_model_and_keeps_the_streams` | `test_codex_flow_pins_the_model_and_keeps_the_streams(tmp_path, monkeypatch, capsys)` | L347 | 0 |
| `test_codex_flow_prompts_name_the_tools_without_the_box_prefix` | `test_codex_flow_prompts_name_the_tools_without_the_box_prefix(tmp_path, monkeypatch)` | L361 | 0 |
| `recorded_codex` | `recorded_codex(tmp_path, model, version)` | L374 | 1 |
| `test_codex_flow_records_the_self_test_under_the_pinned_model_and_version` | `test_codex_flow_records_the_self_test_under_the_pinned_model_and_version(tmp_path, monkeypatch, failed, passed)` | L383 | 0 |
| `test_codex_flow_with_an_unknown_version_records_nothing_and_exits_2` | `test_codex_flow_with_an_unknown_version_records_nothing_and_exits_2(tmp_path, monkeypatch, capsys)` | L397 | 0 |
| `test_codex_flow_refuses_a_model_outside_the_catalogs_before_any_call` | `test_codex_flow_refuses_a_model_outside_the_catalogs_before_any_call(tmp_path, monkeypatch, capsys)` | L415 | 0 |
| `test_the_default_codex_model_is_in_the_catalogs` | `test_the_default_codex_model_is_in_the_catalogs()` | L426 | 0 |

### Types & Interfaces
- `type_alias ROOT` (L27)
- `type_alias REAL` (L32)
- `type_alias BOX` (L33)
- `type_alias REFUSED` (L34)
- `type_alias SECRET` (L35)
- `type_alias REPORT` (L36)
- `type_alias DEV` (L37)
- `type_alias QA` (L38)
- `type_alias LINK` (L83)

## [`tests/test_ut13_mutation_kills.py`](../tests/test_ut13_mutation_kills.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `stream` | `stream()` | L30 | 36 |
| `fails` | `fails(stdout, code)` | L37 | 26 |
| `catalog` | `catalog(tmp_path, monkeypatch)` | L44 | 3 |
| `spy` | `spy(monkeypatch)` | L56 | 4 |
| `project` | `project(tmp_path)` | L67 | 43 |
| `events_of` | `events_of(caplog)` | L75 | 13 |
| `refusal` | `refusal(call)` | L82 | 42 |
| `launch` | `launch(tmp_path, text, prompt)` | L89 | 18 |
| `test_an_unpinned_model_is_refused_with_the_closed_message` | `test_an_unpinned_model_is_refused_with_the_closed_message(catalog, spy, tmp_path, monkeypatch)` | L96 | 0 |
| `test_an_oversized_prompt_is_refused_with_the_closed_message` | `test_an_oversized_prompt_is_refused_with_the_closed_message(catalog, spy, tmp_path)` | L105 | 0 |
| `test_a_missing_or_changed_catalog_is_refused_and_writes_nothing` | `test_a_missing_or_changed_catalog_is_refused_and_writes_nothing(catalog, tmp_path, damage)` | L113 | 0 |
| `test_the_catalog_file_is_models_json_written_as_utf8` | `test_the_catalog_file_is_models_json_written_as_utf8(catalog, tmp_path, monkeypatch)` | L126 | 0 |
| `test_a_failure_names_only_the_client` | `test_a_failure_names_only_the_client(stdout, code)` | L150 | 0 |
| `test_a_rate_limit_is_the_limit_category_with_its_subtype` | `test_a_rate_limit_is_the_limit_category_with_its_subtype(event, code)` | L160 | 0 |
| `test_limit_code_reads_the_own_or_nested_code_or_type` | `test_limit_code_reads_the_own_or_nested_code_or_type(event, expected)` | L176 | 0 |
| `agent_message` | `agent_message()` | L182 | 1 |
| `test_a_bad_stream_is_the_format_error_with_the_closed_message` | `test_a_bad_stream_is_the_format_error_with_the_closed_message(name)` | L216 | 0 |
| `test_a_stream_that_is_not_text_is_refused` | `test_a_stream_that_is_not_text_is_refused(stdout)` | L223 | 0 |
| `test_the_stream_bound_is_inclusive` | `test_the_stream_bound_is_inclusive()` | L229 | 0 |
| `test_item_events_of_other_kinds_neither_set_nor_break_the_final_message` | `test_item_events_of_other_kinds_neither_set_nor_break_the_final_message()` | L236 | 0 |
| `test_only_the_last_agent_message_counts_and_a_later_other_item_keeps_it` | `test_only_the_last_agent_message_counts_and_a_later_other_item_keeps_it()` | L245 | 0 |
| `test_usage_counts_the_totals_only_and_missing_counters_stay_unknown` | `test_usage_counts_the_totals_only_and_missing_counters_stay_unknown(usage, expected)` | L261 | 0 |
| `run_codex` | `run_codex(project, role, stage)` | L271 | 4 |
| `test_run_agent_prepares_with_its_exact_arguments` | `test_run_agent_prepares_with_its_exact_arguments(catalog, spy, project, monkeypatch)` | L275 | 0 |
| `test_run_agent_logs_start_and_done_with_their_closed_fields` | `test_run_agent_logs_start_and_done_with_their_closed_fields(catalog, spy, project, caplog)` | L290 | 0 |
| `test_an_isolated_run_reports_the_count_of_violations` | `test_an_isolated_run_reports_the_count_of_violations(catalog, spy, project, caplog, monkeypatch)` | L299 | 0 |
| `test_an_invalid_reply_is_logged_at_debug_and_reraised` | `test_an_invalid_reply_is_logged_at_debug_and_reraised(catalog, spy, project, caplog)` | L316 | 0 |
| `test_the_run_id_is_the_valid_process_one_or_eight_fresh_hex_digits` | `test_the_run_id_is_the_valid_process_one_or_eight_fresh_hex_digits(monkeypatch)` | L329 | 0 |
| `claude_run` | `claude_run(monkeypatch)` | L340 | 0 |
| `test_claude_launch_writes_its_three_named_files_with_the_exact_options` | `test_claude_launch_writes_its_three_named_files_with_the_exact_options(claude_run, tmp_path, monkeypatch)` | L353 | 0 |
| `test_the_tools_of_a_non_developer_never_include_make_tests` | `test_the_tools_of_a_non_developer_never_include_make_tests(role, stage)` | L381 | 0 |
| `run_claude` | `run_claude(project)` | L386 | 2 |
| `test_claude_run_agent_logs_its_closed_fields` | `test_claude_run_agent_logs_its_closed_fields(claude_run, project, caplog)` | L390 | 0 |
| `test_claude_logs_an_invalid_reply_at_debug` | `test_claude_logs_an_invalid_reply_at_debug(claude_run, project, caplog)` | L400 | 0 |
| `policy_of` | `policy_of(tmp_path, body)` | L411 | 60 |
| `message_of` | `message_of(tmp_path, body)` | L416 | 1 |
| `test_a_bad_policy_is_refused_with_its_closed_message` | `test_a_bad_policy_is_refused_with_its_closed_message(tmp_path, body, message)` | L442 | 0 |
| `test_a_policy_without_endpoints_has_none_and_one_with_models_keeps_them` | `test_a_policy_without_endpoints_has_none_and_one_with_models_keeps_them(tmp_path)` | L446 | 0 |
| `test_a_project_without_a_policy_table_gets_the_default` | `test_a_project_without_a_policy_table_gets_the_default(tmp_path, body)` | L456 | 0 |
| `test_a_project_without_pyproject_gets_the_default_and_the_file_is_pyproject_toml` | `test_a_project_without_pyproject_gets_the_default_and_the_file_is_pyproject_toml(tmp_path, monkeypatch)` | L460 | 0 |
| `test_parse_endpoint_keeps_only_plain_http_endpoints` | `test_parse_endpoint_keeps_only_plain_http_endpoints(url, expected)` | L483 | 0 |
| `test_a_url_without_a_parsable_endpoint_is_not_local` | `test_a_url_without_a_parsable_endpoint_is_not_local()` | L487 | 0 |
| `test_ollama_refusals_carry_their_closed_messages` | `test_ollama_refusals_carry_their_closed_messages()` | L493 | 0 |
| `check` | `check(policy, profile, env)` | L505 | 28 |
| `test_an_api_profile_must_carry_exactly_the_reviewer` | `test_an_api_profile_must_carry_exactly_the_reviewer()` | L512 | 0 |
| `test_a_provider_without_override_settings_passes_a_declared_policy` | `test_a_provider_without_override_settings_passes_a_declared_policy()` | L517 | 0 |
| `test_the_model_refusal_lists_at_most_five_allowed_models_joined_by_commas` | `test_the_model_refusal_lists_at_most_five_allowed_models_joined_by_commas()` | L522 | 0 |
| `test_a_capability_refusal_and_a_missing_api_model_have_closed_messages` | `test_a_capability_refusal_and_a_missing_api_model_have_closed_messages()` | L529 | 0 |

### Types & Interfaces
- `type_alias SLUG` (L21)
- `type_alias MODEL` (L22)
- `type_alias START` (L23)
- `type_alias TEXT` (L24)
- `type_alias MESSAGE` (L25)
- `type_alias DONE` (L26)
- `type_alias BAD_STREAM` (L27)
- `type_alias GOOD` (L34)
- `type_alias NO_FACTS` (L142)
- `type_alias REJECTED` (L187)
- `type_alias LLM` (L423)

## [`tests/test_xml_security.py`](../tests/test_xml_security.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_mcp_rejects_entity_expansion_in_untrusted_pytest_report` | `test_mcp_rejects_entity_expansion_in_untrusted_pytest_report(env, request)` | L9 | 0 |
