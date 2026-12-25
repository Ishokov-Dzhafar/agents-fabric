# RR-02a. Запретить драйверы БД в `domain/`

**Тип — код.** Зависит от RR-01.

## Цель

Слой `domain/` не может импортировать `sqlite3`, `psycopg`, `pgvector`. Это проверяет `lint-imports`.

## Читать

`pyproject.toml` (секции `[tool.importlinter]`), `tests/test_architecture.py` (функции `lint_copy`, `test_a_forbidden_import_fails_and_names_the_module_and_rule`).

## Менять

`pyproject.toml`, `tests/test_architecture.py`. Секции `dependencies` не трогать.

## Контракт

Новый контракт в `pyproject.toml`, после контракта `domain has no LangGraph, MCP or LLM SDKs`:

```toml
[[tool.importlinter.contracts]]
name = "domain has no database drivers"
type = "forbidden"
source_modules = ["domain"]
forbidden_modules = ["sqlite3", "psycopg", "pgvector"]
```

## Тесты

В `tests/test_architecture.py` добавь константу `DOMAIN_DB = "domain has no database drivers"` и строки в существующий `parametrize`:

1. `("domain", "import sqlite3", "sqlite3", [DOMAIN_DB])`
2. `("domain", "import psycopg", "psycopg", [STDLIB, DOMAIN_DB])`
3. `("domain", "import pgvector", "pgvector", [STDLIB, DOMAIN_DB])`
4. `("domain", "import openai", "openai", [STDLIB, DOMAIN_AI])` — уже проходит без изменений, это регрессия.

Строки 1–3 до правки `pyproject.toml` должны падать.

## Проверка

```bash
venv/bin/pytest tests/test_architecture.py
make check
```

## Готово, когда

Новые строки зелёные, `test_the_current_code_keeps_the_import_contracts` зелёный.

## Не делать

Не запрещать `sqlite3` в `application/` и `infrastructure/`.
