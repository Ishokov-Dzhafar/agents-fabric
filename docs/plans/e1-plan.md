# План E1: слои архитектуры и проверка импортов

Это план, а не задача фабрики (не по `tasks/template.md`). Источник: раздел E1 в [epics.md](../epics.md), список «Decided» обязателен. Поведение не меняется. Чек-лист: [e1-todo.md](e1-todo.md).

## Принятые условия

- Пакеты: `domain/`, `application/`, `infrastructure/` в корне репозитория (решение человека при реализации: сначала они лежали в `orchestrator/`).
- `orchestrator/__main__.py` и `orchestrator/make_tests_server.py` остаются на месте как точки входа вне слоёв. Пути `python -m orchestrator` и `-m orchestrator.make_tests_server` не меняются.
- `graph.py` переезжает целиком, без разбиения.
- Решения по вопросам В1–В9 приняты человеком, см. раздел «Решения».

## Как переносим

Расширить, перевести, удалить. Перенос оставляет по старому пути модуль-алиас:

```python
import sys
from infrastructure import local_ports
sys.modules[__name__] = local_ports
```

Алиас, а не `from x import *`: тесты патчат `ports.run`, `claude.run`, `process.subprocess.run`, `cli.LocalPorts`. Патч копии-реэкспорта молча не действует, и тест может запустить настоящие `git`, `gh` или `claude`. Работа алиаса с `from orchestrator import x` и mutmut проверяется в задаче 3, пока что это не проверено. Алиас нельзя запустить через `python -m`.

Импортёры переводятся позже (задачи 15–17), алиасы удаляются в задаче 18.

## Карта: сейчас → слой

| Модуль / группа | Куда | Заметки |
|---|---|---|
| `llm/__init__.py`: `AgentResult`, `AgentError` | `domain/agent.py` | нужны в сигнатуре `Ports` |
| `replies.py`: все форматы и проверки, `ReplyError` | `domain/replies.py` | только `json`, `re` |
| `developer_guard.py`: `TEST_*`, `PROTECTED_*`, `is_test_path`, `is_protected` | `domain/path_rules.py` | В1; сам hook вне слоёв |
| `developer_guard.py`: `check*`, `relative_to`, `active_project`, `main` | остаётся | вне слоёв |
| `ports.py`: `Ports` | `application/ports.py` | решено |
| `state.py`: `State` | `application/state.py` | В3 |
| `graph.py`: `build_graph` и все узлы, `declare`, `blank`, `word`, `attempt`, `escalate`, `StateError`, `LIMIT`, `MUTATION_MIN` | `application/graph.py` | LangGraph, решено |
| `ports.py`: `LocalPorts`, `default_branch`, `parse_porcelain`, `digest`, `omit_binary`, `mutmut_*`, загрузка `make_tests` | `infrastructure/local_ports.py` | |
| `process.py`: `run` | `infrastructure/process.py` | |
| `logs.py` | `infrastructure/logs.py` | имена логгеров заданы строками и не меняются |
| `workspace.py`: `files`, `copy_out`, `copy_back`, `SKIP_DIRS`, `UNCHECKED_DIRS` | `infrastructure/workspace.py` | |
| `llm/claude.py` | `infrastructure/llm/claude.py` | |
| `llm/context.py` | `infrastructure/llm/context.py` | В4 |
| `REPO_ROOT` (сейчас в `workspace.py` и `llm/context.py`) | `infrastructure/paths.py` | одно определение |
| `__main__.py`: `open_graph`, `LocalPorts()` | `infrastructure/bootstrap.py` | решено: SQLite и создание адаптеров |
| `__main__.py`: `USAGE`, `matches_usage`, `refusal`, `trace`, `main`, `execute` | остаётся | точка входа |
| `make_tests_server.py` | остаётся | точка входа |
| `scripts/*`, `.claude/hooks/*` | остаются | вне слоёв (решено), но их импорты и пути обновляются |

## Задачи

Общие критерии для каждой: `make check` зелёный, поведение не меняется, документы, называющие перенесённый путь (спецификация, `docs/*.md`, `AGENTS.md`, `README.md`), обновлены в том же изменении. Лимит «около 5 файлов» считается без `__init__.py`, алиасов и однострочных правок путей в документах.

Общая проверка: `make check`. Ниже указана только дополнительная.

### Этап 1. Domain

**1. Защита от тихого прохода проверок путей** (S)
- Описание: тест, что каждый путь из `[tool.mutmut]` (`only_mutate` с раскрытием glob, список тестов), из `TASK["sources"]` обоих mutation-скриптов и модуль из `--cov=` существуют.
- Приёмка: несуществующий путь в любом из этих мест роняет тест; на текущем коде тест зелёный.
- Проверка: `venv/bin/pytest tests/test_project_setup.py`; базовые `make mutation`, `make mutation-llm` (записать результаты).
- Зависимости: нет. Файлы: `tests/test_project_setup.py`.

**2. Типы агента в domain** (M)
- Описание: `AgentResult`, `AgentError` в `domain/agent.py`; `orchestrator.llm` импортирует их оттуда.
- Приёмка: старые и новые импорты дают те же объекты классов; новый файл входит в mutation-проверку LLM.
- Проверка: `make mutation-llm`.
- Зависимости: 1. Файлы: `domain/agent.py`, `llm/__init__.py`, `pyproject.toml`, `scripts/llm_mutation.py`, `tests/test_llm_mutation.py`.

**3. replies в domain** (S)
- Описание: перенос в `domain/replies.py`, по старому пути алиас.
- Приёмка: `orchestrator.replies is domain.replies`; тесты не меняются.
- Проверка: `make mutation` (replies участвует в тестах графа).
- Зависимости: 1. Файлы: `domain/replies.py`, `replies.py`, `docs/dark-factory-design.md` §8, `docs/development.md`.

**4. Правила путей в domain** (M)
- Описание: `is_test_path`, `is_protected` и их наборы в `domain/path_rules.py`; hook загружает этот файл по пути (без импорта пакета), `workspace.py` импортирует обычным импортом.
- Приёмка: одно определение правил; hook, запущенный отдельным процессом, по-прежнему отказывает (код 2); если файл правил не загрузился, hook отказывает, а не падает с кодом 1.
- Проверка: `venv/bin/pytest tests/test_developer_guard.py tests/test_orchestrator_workspace.py`.
- Зависимости: 1. Файлы: `domain/path_rules.py`, `.claude/hooks/developer_guard.py`, `workspace.py`, `tests/test_developer_guard.py`.

**Контрольная точка A** (после 2–4): `make check`, `make mutation`, `make mutation-llm`; `make context-refresh` и `context-verify`; ревью человеком, особенно hook.

### Этап 2. Проверка импортов и application

**5. import-linter и правило domain** (M, установка требует одобрения человека)
- Описание: добавить `import-linter` в dev-группу, контракт «domain импортирует только stdlib и `domain`», вызвать `lint-imports` из `make lint`.
- Приёмка: на текущем коде проходит; запрещённый импорт (сторонний пакет и старый плоский модуль) роняет проверку и называет модуль и правило; CI получает пакет через `make install`.
- Проверка: `venv/bin/lint-imports`; тест с временным нарушением.
- Зависимости: 2–4. Файлы: `pyproject.toml`, `Makefile`, `scripts/import_contracts.py`, `tests/test_architecture.py`.

**6. Ports в application** (S)
- Описание: протокол `Ports` в `application/ports.py`; `ports.py` импортирует его.
- Приёмка: `Ports` импортирует только domain и stdlib.
- Зависимости: 2. Файлы: `application/ports.py`, `ports.py`, `docs/architecture.md`.

**7. State в application** (S)
- Описание: перенос `state.py`, по старому пути алиас.
- Приёмка: существующий thread из SQLite, созданный до переноса, читается командой `status` (проверить вручную).
- Зависимости: 1. Файлы: `application/state.py`, `state.py`.

**Контрольная точка B** (после 5–7): `make check`, context refresh/verify, ревью.

### Этап 3. Infrastructure

**8. paths и logs** (M)
- Описание: `infrastructure/paths.py` с `REPO_ROOT`; `logs.py` в infrastructure; `workspace.py` и `llm/context.py` берут `REPO_ROOT` из paths.
- Приёмка: `REPO_ROOT`, `logs.folder()` и путь к hook/config/agents/tasks те же.
- Проверка: `venv/bin/pytest tests/test_orchestrator_logs.py tests/test_llm.py`.
- Зависимости: 1. Файлы: `infrastructure/paths.py`, `infrastructure/logs.py`, `logs.py`, `workspace.py`, `llm/context.py`.

**9. process в infrastructure** (S)
- Приёмка: патч `process.subprocess.run` в тестах действует; mutation-пути обновлены; логгер остаётся `orchestrator.ports`.
- Проверка: `make mutation-llm`.
- Зависимости: 8. Файлы: `infrastructure/process.py`, `process.py`, `pyproject.toml`, `scripts/llm_mutation.py`, `tests/test_llm_mutation.py`.

**10. llm в infrastructure** (M)
- Описание: `claude.py`, `context.py`, `README.md` в `infrastructure/llm/`; алиасы `orchestrator.llm`, `.claude`, `.context`.
- Приёмка: патчи `claude.run` действуют; `only_mutate` и `TASK["sources"]` указывают на новые файлы, число мутантов не меньше базового.
- Проверка: `make mutation-llm`.
- Зависимости: 8, 9. Файлы: `infrastructure/llm/*`, алиасы в `llm/`, `pyproject.toml`, `scripts/llm_mutation.py`, `tests/test_llm_mutation.py`.

**11. workspace в infrastructure** (S)
- Приёмка: реэкспорты `build_context`, `load_context`, `diff_block` сохранены; алиас по старому пути.
- Зависимости: 4, 8, 10. Файлы: `infrastructure/workspace.py`, `workspace.py`, `docs/architecture.md`.

**12. LocalPorts в infrastructure** (M)
- Приёмка: патчи `ports.run` действуют; `MAKE_TESTS` строится от `REPO_ROOT`; алиас по старому пути.
- Проверка: `venv/bin/pytest tests/test_orchestrator_mutation.py tests/test_orchestrator_workspace.py`.
- Зависимости: 6, 8–11. Файлы: `infrastructure/local_ports.py`, `ports.py`, `docs/architecture.md`, `docs/development.md`.

**Контрольная точка C** (после 8–10 и 11–12): `make check`, `make mutation-llm`, context refresh/verify, ревью.

### Этап 4. Workflow и точки входа

**13. Граф в application** (M)
- Описание: `graph.py` в `application/graph.py`; правила путей берутся из `domain.path_rules`, не из workspace.
- Приёмка: 100% line и branch для `application.graph`; mutation не ниже 80% и базового; в графе нет импортов infrastructure.
- Проверка: `make mutation`.
- Зависимости: 3, 4, 7. Файлы: `application/graph.py`, `graph.py`, `Makefile`, `pyproject.toml`, `scripts/graph_mutation.py`, `tests/test_graph_mutation.py` (плюс упоминания в `AGENTS.md`, `docs/development.md`).

**14. Сборка в infrastructure** (S)
- Описание: `open_graph` и создание `LocalPorts` в `infrastructure/bootstrap.py`.
- Приёмка: `__main__` не импортирует `SqliteSaver` и не создаёт адаптеры сам; соединение закрывается как раньше.
- Проверка: `venv/bin/pytest tests/test_orchestrator_cli.py tests/test_orchestrator_cli_properties.py`.
- Зависимости: 12, 13. Файлы: `infrastructure/bootstrap.py`, `__main__.py`, `tests/test_orchestrator_cli_properties.py` (патчит `cli.LocalPorts`).

**Контрольная точка D**: `make check`, `make mutation`, ручной `python -m orchestrator status <thread>`, ревью.

### Этап 5. Перевод импортов, ужесточение, документы

**15. Импортёры в коде и скриптах** (M)
- Приёмка: `__main__`, `make_tests_server`, `scripts/` не импортируют старые пути; пакет не импортирует свои алиасы.
- Проверка: `venv/bin/python -c "import scripts.role_evals, scripts.step0_selftest"`; grep по старым путям, включая импорты внутри функций (`step0_selftest.py`).
- Зависимости: 14. Файлы: `__main__.py`, `make_tests_server.py`, `scripts/role_evals.py`, `scripts/step0_selftest.py`, `scripts/*_mutation.py`.

**16. Импортёры в тестах: workflow** (M)
- Приёмка: новые пути в импортах и патчах; число тестов не изменилось.
- Зависимости: 14. Файлы: `tests/test_orchestrator_{graph,stages,cli,cli_properties,replies}.py`.

**17. Импортёры в тестах: адаптеры** (M, при необходимости разделить на две)
- Приёмка: то же; grep по старым путям в `tests/` пуст.
- Зависимости: 14. Файлы: `tests/test_llm*.py`, `test_orchestrator_{launch,logs,mutation,workspace}.py`, `test_make_tests_server.py`, `test_role_evals.py`.

**Контрольная точка E**: `make check`, обе mutation-проверки.

**18. Удаление алиасов** (S, удаление требует одобрения человека)
- Приёмка: в `orchestrator/` только `__init__.py`, `__main__.py`, `make_tests_server.py`; слои лежат в корне.
- Зависимости: 15–17. Файлы: `graph.py`, `ports.py`, `state.py`, `replies.py`, `logs.py`, `process.py`, `workspace.py`, `llm/` (только удаление).

**19. Полные правила слоёв** (M)
- Описание: контракт layers `infrastructure > application > domain`; новый модуль вне слоёв и списка исключений запрещён.
- Приёмка: исключения перечислены явно; для каждого правила нарушающий импорт роняет проверку с модулем и названием правила.
- Проверка: `venv/bin/lint-imports`, `tests/test_architecture.py`.
- Зависимости: 18. Файлы: `pyproject.toml`, `tests/test_architecture.py`.

**20. Документы и context** (M)
- Приёмка: пакеты и правила записаны в одном месте (`docs/architecture.md`), остальные ссылаются; статус E1 обновлён; `context-verify` проходит.
- Проверка: `make context-refresh SKILL_DIR=…`, `make context-verify SKILL_DIR=…`.
- Зависимости: 19. Файлы: `docs/architecture.md`, `docs/dark-factory-design.md` §8, `AGENTS.md`, `README.md`/`docs/context.md`, `context/*.md`, `docs/epics.md`.

**Контрольная точка F (финал)**: `make check`, `make mutation`, `make mutation-llm`, критерии E1; `make selftest` и `make evals` один раз (тратят токены).

## Результаты mutation

| Проверка | До переноса | После задач 18–20 |
|---|---|---|
| `make mutation` | 95,5%, 507 мутантов | 95,5%, 507 мутантов |
| `make mutation-llm` | 91,8–92,2%, 564 мутанта | 91,7–92,0%, 564 мутанта, 44 выживших |

Разброс оценки LLM дают мутанты со статусом suspicious. `make selftest` и `make evals` после переноса не запускались.

## Что проверено про import-linter

По документации (не запускалось, пакет не устанавливался):
- Встроенные контракты: forbidden, protected, layers, independence, private modules, acyclic siblings.
- **Белого списка «что можно импортировать» нет.** `protected` ограничивает, кто импортирует модуль, а не что импортирует он.
- `forbidden` с `include_external_packages = True` запрещает перечисленные корневые пакеты. Это чёрный список: новая зависимость пройдёт незамеченной.
- Grimp включает в граф и stdlib как внешние пакеты, поэтому «только stdlib» выражается **своим типом контракта**: для каждого импорта из domain разрешить `sys.stdlib_module_names` и `domain`.

Не проверено: работа своего контракта на нашем графе; видны ли импорты внутри функций; опции `exhaustive` у layers; формат вывода (имя файла и строка); какой checkout анализируется при editable-установке из другого каталога. Динамические загрузки через `importlib` (hook, `make_tests`) статический анализ, вероятно, не видит.

## Риски

| Риск | Влияние | Меры |
|---|---|---|
| Mutation-проверка молча даёт 100%, если пути не совпали (`NO_MUTANTS` → 1.0) | высокое | задача 1, сравнение с базой |
| Патч на старом пути не действует, тест запускает настоящие `git`/`gh`/`claude` | высокое | алиасы модулей; патчи переводятся вместе с импортами |
| Ошибка импорта в hook даёт код 1, и вызов Developer проходит | высокое | критерий задачи 4: отказ при любой ошибке загрузки |
| `REPO_ROOT` от `__file__` меняется с глубиной файла: ломаются config, agents, tasks, hook, `.runs`, `logs`, `PYTHONPATH` MCP | высокое | `paths.py`, задача 8 |
| `make selftest` и `make evals` не входят в `make check`; поломка их импортов не видна | среднее | задача 15, запуск человеком в финале |
| Незавершённые thread и работающий оркестратор во время переноса | среднее | не переносить при активных запусках; проверка в задаче 7 |
| `make mutation` в копии mutmut ведёт себя иначе с алиасами | среднее | проверить на задаче 3 |
| Статический контракт не видит `importlib`-зависимости | низкое | записать их как явные исключения |
| `context/` и документы расходятся с кодом | низкое | refresh на контрольных точках |

Параллелить: 2 и 3; 6 и 7; 16 и 17. Остальное последовательно (общие `pyproject.toml` и алиасы).

## Решения

- **В1.** Правила путей определяются в `domain`; hook загружает этот файл по пути.
- **В2.** «Только stdlib» проверяет свой тип контракта import-linter. `os` и `subprocess` отдельно не запрещаются.
- **В3.** `State` — в `application`.
- **В4.** `build_context` и `diff_block` остаются в `infrastructure`.
- **В5.** `__main__` и `make_tests_server` — вне слоёв, это точки входа.
- **В6.** Новые правила Ruff не добавляются. **Изменено человеком при реализации:** по ADR 0001 добавлен `TID251` (запрет `importlib`) только для `domain` и `application`; контракты import-linter также запрещают LangGraph, MCP и LLM SDK в `domain`, MCP и LLM SDK в `application` и импорт ещё не перенесённых модулей из слоёв.
- **В7.** Перед реализацией создать `venv` в worktree (`make install`).
- **В8.** `make selftest` и `make evals` запускаются один раз в конце (тратят токены подписки).
- **В9.** План и чек-лист хранятся в `docs/plans/`.
- **В10.** Решение человека при реализации: слои — папки верхнего уровня (`domain/`, `application/`, `infrastructure/`), в `orchestrator/` только точки входа. Полноту проверяет свой контракт import-linter `closed_packages` (`scripts/import_contracts.py`; любая папка верхнего уровня с `.py`, корень берётся от файла контракта, не от cwd): `exhaustive` у `layers` требует общего контейнера. Слои не импортируют `scripts` (контракт `forbidden`). Имена общие: см. раздел про `sys.path` в `docs/architecture.md`.
