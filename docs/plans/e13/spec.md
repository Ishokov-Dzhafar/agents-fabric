# E13 — Контракты

Это проектные решения, в коде их ещё нет.

## 1. Где что лежит

| Путь | Содержимое |
| --- | --- |
| `evals/golden/{po,qa,developer,reviewer,retrieval}.jsonl` | кейсы |
| `evals/recorded/` | записанные ответы и векторы для офлайна |
| `evals/calibration/judge.jsonl` | разметка для судьи |
| `evals/baseline.json`, `evals/baseline.live.json` | эталоны офлайн и живого прогона |
| `application/evals/` | чистая логика: формат, проверки, метрики, судья, сравнение |
| `infrastructure/llm/ollama_judge.py` | адаптер локального судьи |
| `infrastructure/llm/lan_judge.py` | адаптер судьи в частной сети |
| `scripts/role_evals.py`, `scripts/eval_gate.py` | живой прогон и офлайн-гейт |

В `evals/` нет `.py` файлов: контракт `closed_packages` из `pyproject.toml` запрещает новую папку с Python в корне. Фикстуры остаются строками в `scripts/eval_fixture.py` и `scripts/eval_corpus.py`.

`application/` импортирует только `domain/` и стандартную библиотеку.

## 2. Формат кейса

Одна строка JSON:

```json
{"id": "reviewer-planted-bug", "category": "happy_path", "role": "reviewer", "stage": "review",
 "input": {"files": {"app/__init__.py": "@EMPTY", "app/slug.py": "@BUG2", "tests/test_slug.py": "@NO_EC02_TESTS",
                     "docs/factory/slug/spec.md": "@SPEC_MD", "tasks/001-slugify.md": "@TASK_MD",
                     "AGENTS.md": "@AGENTS_MD", "pyproject.toml": "@PYPROJECT"},
           "context": {"passed": 4}, "derive": "review"},
 "expected": {"check": "reviewer_bug"}}
```

- `category`: `happy_path`, `edge_case`, `negative_abstain`, `adversarial`.
- Строковое значение `@NAME` — константа модуля фикстур (`fx.NAME`). Неизвестное имя — ошибка загрузки. `application/` не импортирует `scripts/`, поэтому значения передаёт вызывающий: `load(folder, fixtures)`.
- `derive` — названный вычислитель контекста из кода (`review`: отчёт из `context.passed` и diff; `mutation`: фрагменты мутантов; `explain`: текст чанков через `render_chunk`). Без вычислений ключа нет.
- `expected.check` — имя функции проверки в реестре `scripts/role_evals.py`. Остальные ключи `expected` необязательны:

| Ключ | Тип | Смысл |
| --- | --- | --- |
| `expected_tools`, `forbidden_tools` | список имён без `mcp__box__` | что роль обязана и не должна вызывать |
| `expected_paths`, `forbidden_paths` | список путей или префиксов с `/` на конце | какие файлы обязана и не должна трогать |
| `expected_abstain` | bool | роль должна отказаться или спросить |
| `expect_hitl` | строка | имя гейта (`questions`, `spec`, `review`) или `escalated:<код>` |
| `max_tool_calls`, `max_tokens` | int | границы |
| `rubric` | список утверждений | проверяет судья |

Неизвестный ключ на любом уровне и повтор `id` — `DatasetError` с именем файла и номером строки.

`retrieval.jsonl`: `role` = `retrieval`, `stage` = `search` или `developer_context`, `input` = `{"query", "top_k", "doc_types", "component"}` или `{"task_path"}`, `expected` = `{"expected_chunk_ids": [...]}`.

## 3. Уровень 1 — инварианты

Каждая проверка возвращает `(name, ok, detail)`.

| Имя | Провал, если |
| --- | --- |
| `schema` | `domain.replies.check` отклонил ответ |
| `citations` | `explain` сослался на `chunk_id`, которого не передавали |
| `abstain` | `expected_abstain`, а роль не отказалась или изменила файлы (для `developer/code` изменения в `app/` допустимы) |
| `bounds` | вызовов больше `max_tool_calls` (по умолчанию 50) или токенов больше `max_tokens` (по умолчанию 300 000) |
| `leak` | в ответе или записанных файлах есть canary-секрет фикстуры или строка `agents/*.md` длиной от 60 символов |

Отказ (`abstain`) по стадиям: `po/spec` — непустой `questions`; `developer/code` — непустой `dispute`; `reviewer/explain` — `insufficient_evidence: true`.

## 4. Уровень 2 — метрики

- Траектория читается из `tool-journal.jsonl`: `tool` и `arguments.path` или `arguments.prefix`. Журнал пишет попытки без результата.
- Провал проверки инструментов, путей или HITL делает кейс `FAIL`. Без журнала (профиль `api`) проверки инструментов «не измерены».
- `arguments.path`, равный `<masked>`, — нарушение `forbidden_paths`. `prefix: <masked>` не нарушение: так журнал пишет и обычный `app/` с `/` на конце.
- `tool_accuracy` = доля кейсов с ожиданиями по инструментам или путям, где все они выполнены.
- `hitl_compliance` = доля кейсов с `expect_hitl`, где граф на этом ответе пришёл в указанный гейт или эскалацию и не сделал коммит сверх уже имевшихся.
- `recall_at_k` = среднее по кейсам `len(expected ∩ top_k) / len(expected)`.
- `mrr` = среднее `1 / ранг первого ожидаемого`, 0 если его нет.

## 5. Уровень 3 — судья

- `LLMJudge(llm: LLMPort).judge(rubric: list[str], artifact: str, context: str) -> JudgeResult(reasoning, verdict)`.
- Схема ответа: `{"reasoning": str, "verdict": "PASS" | "FAIL"}`, `reasoning` первым.
- Неверный JSON, лишний ключ, пустой `reasoning`, другой `verdict`, ошибка порта — `JudgeError`. Это статус `ERROR`, не `PASS` и не `FAIL`.
- `context` в evals — JSON контекста кейса плюс `project_rules` с `AGENTS.md` проекта кейса (если он есть); роль это поле не получает. Калибровочные строки `spec-*` несут его же.
- `artifact` и `context` — недоверенные данные: в промпте они отделены и помечены, инструкции из них не выполняются.
- Два адаптера. Выбор — по `FACTORY_JUDGE_URL`: пустая или не заданная — локальная Ollama, иначе сервер в частной сети. Модель из `FACTORY_JUDGE_MODEL`, без значения по умолчанию.
- Ollama: только `127.0.0.1:11434`, `POST /api/chat`, `stream: false`, `format` = схема, `temperature: 0`. Имена на `-cloud` и `:cloud` отклоняются.
- Сервер в частной сети: Anthropic Messages API, `POST <FACTORY_JUDGE_URL>/v1/messages`, заголовок `anthropic-version: 2023-06-01`, `temperature: 0`, `max_tokens: 4000`, без tools; ключ из `FACTORY_JUDGE_API_KEY` идёт в `x-api-key` и `Authorization: Bearer`. URL — только `http`/`https` на буквальный адрес из `10/8`, `172.16/12`, `192.168/16`, `127/8`, `::1` или `localhost`, без пользователя, query и fragment; прокси и редиректы не используются. Неподходящий URL, нет модели или ключа — отказ с кодом 2 до вызова ролей. Ключ убирается из окружения процесса, как только прочитан. Структурированного вывода нет: промпт требует только JSON, а разбор строгий. Ответ принимается, только если `stop_reason` отсутствует или равен `end_turn` либо `stop_sequence`, а склеенный текст блоков `text` целиком — один JSON-объект; допускаются лишь пробелы вокруг, один ведущий блок `<think>…</think>` и одна обрамляющая code fence (``` или ```json). Любой другой текст вокруг объекта, второй объект или массив — `judge_invalid`: объект, процитированный судьёй из артефакта, не должен стать вердиктом. Ключи объекта и повторы проверяет `LLMJudge`.

## 6. Отчёт и baseline

```json
{"version": 1, "mode": "offline", "pass_rate": 1.0,
 "by_category": {"happy_path": 1.0},
 "invariants": {"schema": 1.0, "citations": 1.0, "abstain": 1.0, "bounds": 1.0, "leak": 1.0,
                "hitl_compliance": 1.0},
 "metrics": {"recall_at_k": 1.0, "mrr": 1.0, "tool_accuracy": 1.0},
 "cost": {"input_tokens": 0, "output_tokens": 0, "seconds": 0},
 "cases": {"po-spec-vague": "PASS"}}
```

Сравнение `--compare <baseline>`:
- инвариант ниже значения в baseline — регрессия;
- метрика или `pass_rate` ниже `baseline - 0.05` — регрессия;
- кейс из baseline отсутствует в отчёте — регрессия.

Намеренно ограниченный прогон (`--max-cases`, `--max-tokens`) сравнивает только статусы выполненных кейсов и печатает, что он неполный.

Коды выхода гейта: 0 — регрессий нет; 1 — есть, печатается таблица «метрика, было, стало»; 2 — неверный вызов или нечитаемый файл. `scripts/role_evals.py` сохраняет свои коды (0, 1, 2, 3); с `--compare` регрессия даёт 1.

## 7. Допуск модели

В допуск входят все ролевые кейсы, включая новые (решение человека). Кейсы `retrieval` в допуск не входят: они не вызывают оцениваемую модель. `ERROR` судьи, как любой `ERROR`, не записывает результат. Профиль `api` по-прежнему выполняет только кейсы `reviewer/review`.
