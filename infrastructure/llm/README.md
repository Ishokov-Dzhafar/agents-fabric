# Работа с LLM

Здесь находится код, который готовит запрос к модели, запускает её и разбирает ответ.

- `claude.py` — адаптер `ClaudeAgent`. `claude_command` собирает команду Claude CLI, `launch` готовит файлы контекста, разрешений и MCP, `run_agent` выполняет этап роли и возвращает результат. `parse_reply` разбирает JSON и расход токенов.
- `context.py` — `build_context`, `load_context` и `diff_block` собирают промпт из правил, роли и данных этапа.
- `__init__.py` — повторно экспортирует `AgentResult` и `AgentError` из [`application/agent.py`](../../application/agent.py), где объявлен и порт `AgentPort`.

Сюда добавляют адаптеры моделей, подготовку запросов, параметры запуска и разбор ответов. Порядок стадий находится в `application/graph.py`, операции Git и проверки проекта — в `infrastructure/local_ports.py`, копирование рабочего каталога — в `infrastructure/workspace.py`. Тексты ролей и настройки разрешений хранятся в корневых `agents/` и `config/`.

`LocalPorts` получает агента (`AgentPort`) в конструкторе, по умолчанию `ClaudeAgent`. Прежние импорты типов из `local_ports.py` и функций контекста из `infrastructure/workspace.py` поддерживаются.

Тесты находятся в `tests/test_llm.py` и `tests/test_llm_properties.py`. Hypothesis проверяет JSON-ответы, промпты и параметры запуска на генерируемых данных. `make mutation-llm` запускает mutmut для этой папки, `application/agent.py` и общего `infrastructure/process.py`, требует минимум 80% и показывает выжившие мутации.

Общие настройки Hypothesis находятся в `tests/conftest.py`. Профиль `project` задаёт `max_examples=200` и `derandomize=True`. Для отдельного теста можно задать, например, `@settings(max_examples=300)` из `hypothesis`, остальные настройки он унаследует. Генерация детерминирована до изменения теста, версии Python или Hypothesis. База сохранённых примеров при `derandomize=True` отключена.
