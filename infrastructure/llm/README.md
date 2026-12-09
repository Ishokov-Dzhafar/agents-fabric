# Работа с LLM

Здесь находится код, который готовит запрос к модели, запускает её и разбирает ответ.

- `claude.py` — адаптер `ClaudeAgent`. `claude_command` собирает команду Claude CLI, `launch` готовит файлы контекста, разрешений и MCP, `run_agent` выполняет этап роли и возвращает результат. `parse_reply` разбирает JSON и расход токенов. `launch` выбирает файл настроек из `config/` по роли и этапу (`SETTINGS`, `QA_SETTINGS`: у QA на этапах tests и mutation `qa-settings.json`, на acceptance `qa-acceptance-settings.json`) и копирует его в папку запуска.
- `context.py` — `build_context`, `load_context` и `diff_block` собирают промпт из правил, роли и данных этапа.
- `config.py` — политика проекта в `pyproject.toml`, секция `[tool.factory.llm]` (`providers`, `endpoints`); без неё разрешён только Claude. `check_run` до чтения контекста и запуска процесса проверяет профиль запуска: провайдера, endpoint и переменные клиента, которые его подменяют (для ollama только локальный endpoint и локальная модель). `resolve_profile` строит профиль `RunProfile` по `--provider`, `--client` или идентичности вызывающего агента. `LEGACY_PROFILE` — профиль треда, сохранённого до E5.
- `errors.py` — разбор сбоя клиента по структурным признакам, не по тексту. `classify` сопоставляет HTTP-статус с `ErrorCategory`, `failure` собирает `AgentError` из закрытых фактов (категория, короткий подтип, статус) без stdout, stderr и текста ответа, `PHRASES` — подсказки по категориям.
- `review_tools.py` — реестр двух инструментов чтения для Reviewer (`list_project_files`, `read_project_file`). `dispatch` проверяет аргументы вручную и пути (без symlink, только regular files, root и allowlist от оркестратора), возвращает конверт `{ok, data, error, truncated}` с закрытым кодом ошибки и ограничивает вход 4096 и результат 16384 байтами.
- `adapter.py` — нормализованный контракт драйвера модели: протокол `LLMAdapter.complete`, `LLMResponse` (закрытый `completion_kind`: `final`, `tool_calls`, `refusal`, `incomplete`; расход неизвестен как `None`) и `ToolCall`. Только `final` с текстом без вызовов инструментов считается успехом.
- `review_reply.py` — `REVIEW_REPLY_SCHEMA` и `parse_review_reply`: ответ Reviewer — ровно один JSON-объект до 65536 байт, проверяется `domain.replies.check`; ошибка `ReviewReplyError` не содержит текста ответа.
- `wire.py` — общая часть HTTP-драйверов: `exchange` делает один вызов внедрённого транспорта без повторов, сбой транспорта — `UNAVAILABLE`, статус не 200 — категория по статусу (неизвестный — `FORMAT`), ответ больше 1 МиБ или не JSON-объект — `FORMAT` (размер проверяется до разбора); `token_count` — известный расход или `None`. Ключ адаптеры не видят: его добавляет транспорт.
- `openai_chat.py` — `OpenAIChatAdapter` (Chat Completions): `response_format` json_schema strict, инструменты strict, один choice; отказ, `content_filter`, `length` и неизвестный `finish_reason` разобраны в `refusal` или `incomplete`, а не в успех.
- `anthropic_messages.py` — `AnthropicMessagesAdapter` (Messages): `system` из system-сообщений, `output_config.format`, инструменты strict, результаты инструментов одним user-сообщением; `refusal`, `max_tokens` и неизвестный `stop_reason` не бывают успехом, кэш-токены входят во вход один раз.
- `config.py` также содержит `check_capability`: провайдер и модель роли должны быть среди поддерживаемых пар, иначе ошибка политики без имени модели и endpoint.
- `__init__.py` — повторно экспортирует `AgentResult` и `AgentError` из [`application/agent.py`](../../application/agent.py), где объявлен и порт `AgentPort`.

Сюда добавляют адаптеры моделей, подготовку запросов, параметры запуска и разбор ответов. Порядок стадий находится в `application/graph.py`, операции Git и проверки проекта — в `infrastructure/local_ports.py`, копирование рабочего каталога — в `infrastructure/workspace.py`. Тексты ролей и настройки разрешений хранятся в корневых `agents/` и `config/`.

Сегодня адаптер есть только у Claude; остальные провайдеры из `config.py` пока только допускаются политикой.

`LocalPorts` получает агента (`AgentPort`) в конструкторе, по умолчанию `ClaudeAgent`. Прежние импорты типов из `local_ports.py` и функций контекста из `infrastructure/workspace.py` поддерживаются.

Тесты находятся в `tests/test_llm.py` и `tests/test_llm_properties.py`. Hypothesis проверяет JSON-ответы, промпты и параметры запуска на генерируемых данных. `make mutation-llm` запускает mutmut для этой папки, `application/agent.py` и общего `infrastructure/process.py`, требует минимум 80% и показывает выжившие мутации.

Общие настройки Hypothesis находятся в `tests/conftest.py`. Профиль `project` задаёт `max_examples=200` и `derandomize=True`. Для отдельного теста можно задать, например, `@settings(max_examples=300)` из `hypothesis`, остальные настройки он унаследует. Генерация детерминирована до изменения теста, версии Python или Hypothesis. База сохранённых примеров при `derandomize=True` отключена.
