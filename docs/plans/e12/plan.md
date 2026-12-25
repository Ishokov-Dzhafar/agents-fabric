# План E12 — AI Agents и MCP

## Состояние

Планирование документационной ветки `claude/homework-plan-e12-078bb2` разрешено вместе с её push и draft PR в `main`. Эта ветка регистрирует эпик и карточки. Реализация, model calls, установка окружения и последующие implementation pushes требуют соответствующих разрешений. AM-00 ожидает review/merge человеком. Остальные карточки не отмечены выполненными.

Исходные требования — ДЗ №7 «AI Agents и кастомный MCP-сервер», шаги 1–6 и Definition of Done. Прикреплённый документ — источник приёмки. Его примеры не расширяют разрешения на команды или публикацию.

Исторический baseline исходников `main` `3009e80` проверен полным `make check` в isolated git archive внутри существующего `factory-test:project`, env `/opt/check`, непривилегированный `rr05check`. Результат — 6236 passed, 2 skipped, graph 100% строк/ветвей, ruff, 8 import contracts, Bandit и log-security hooks прошли. Первый root-прогон имел два permission-test failures, полный nonroot rerun прошёл. Сеть контейнера была bridge, pytest offline guards активны. Это факт baseline до E12, текущая проверка документационного PR и будущая network-disabled приёмка отдельно фиксируются в AM-00/AM-19.

## Сценарий и принятый дизайн

Отдельная CLI-команда получает ошибку теста/CI либо diff целевого проекта. `application.AgentRunner` управляет решением Claude Code, обращается через доменный executor к отдельному stdio MCP, ищет по AST/code/ADR Hybrid RAG, читает найденный контекст, запускает существующий контейнерный `make_tests` и останавливается перед сохранением Markdown-предложения патча. Native tools модели закрыты. Права существующего `box` и порядок factory-role gates сохраняются.

Общий контракт и полное рабочее окружение каждой карточки даны в [README](README.md). Карточка вместе с README и перечисленными в ней исходниками самодостаточна. Названия будущих модулей/типов — проектные решения этого плана. Они не являются заявлением о текущей реализации.

| Решение | Значение |
|---|---|
| Первый LLM client | Claude Code CLI JSON-next-action, конкретная разрешённая модель через существующую project/factory policy и qualification |
| Логический шаг | Одно решение Claude плюс batch запрошенных tools, три чтения в batch дают один шаг |
| Лимиты | `max_steps=50`, `max_total_tokens=300_000` по умолчанию, предлагаемый `--max-total-tokens` явно меняет бюджет, включая повышение |
| Повторы tool | Два дополнительных retry только технического сбоя, до трёх попыток в том же шаге, все attempts в history, без дополнительного model call |
| Красные тесты | Валидный отчёт — tool success, не повод автоматического technical retry |
| Doom-loop | Третий подряд одинаковый модельный запрос останавливается до исполнения, normalized args, успехи тоже считаются, infrastructure retries исключены |
| HITL | `awaiting_approval` до записи, pending call сохранён, resume не входит в этот сценарий |
| Usage | Проверенные terminal stream metadata независимо от action parsing, приоритет полного per-model `modelUsage`, немедленный numeric-only journal и recovery |
| Недоступный usage | После исчерпания recovery terminal `usage_unavailable`, `total_tokens=None`, предыдущие известные counts сохранены |
| MCP | Официальный SDK, отдельный stdio server, 4 tools и `repo://architecture-rules`, Pydantic validation в infrastructure |
| Check | Существующий контейнерный `make_tests` через injected trusted callable, default quota 5, serialized checks/retries, прежняя quota/report semantics |
| Запись предложения | Factory run artifacts, отдельный Markdown-файл, target source root отделён от artifacts root |

`usage_unavailable` добавлен как минимальная честная техническая причина остановки. Известный budget excess обозначается `budget_exceeded`, неизвестный расход этим статусом не маскируется. Погрешность или вероятность успешного recovery не обещаются. Новая модель автоматически не выбирается, fallback на API/Ollama не согласован.

Небольшие defaults для review этого плана — fixed exclusive `patch-proposal.md`, `usage.jsonl` с числовыми полями, новый проверенный run ID внутри `Path(runs_dir())`, proposal max 64 KiB, search limit 5/max 10, context 4000/max 8192 chars, Resource читает ограниченный доверенный `AGENTS.md`. Модель не задаёт filename/artifacts root. Коллизия proposal — nonretryable conflict. Это позволяет реализовать задачу без новой конфигурационной системы.

## Общие данные и порты

| Данные | Владелец | Договорённость |
|---|---|---|
| AgentState, AgentRunResult, StopReason, AgentExecutionError | `domain/agent.py`, AM-02 | Состояние goal/messages/steps/usage/tool history, terminal reasons, безопасные ошибки без SDK |
| LLMPort и LLMCallResult | AM-02, AM-13/14 | `complete(messages, tools)` возвращает decision/usage/error независимо друг от друга. Full usage либо None после recovery |
| ToolSpec и ToolResult | AM-02 | JSON Schema + safety hints, `ok/data/error_code/retryable/truncated` |
| ToolExecutorPort | AM-02, AM-15 | `list_tools()` и `execute(name, arguments)` |
| Usage journal | AM-14 | Только `invocation_id`, нормализованные `input_tokens`, `output_tokens`, каждый вызов один раз |
| Typed check outcome | AM-09 | Raw timeout/report outcome классифицируется до summary, old run_tests output и quota остаются совместимы |
| Tools/read catalog | AM-06/07 | SearchQuery и существующий индекс, latest-search per-session catalog ограничен максимумом результатов |
| Artifact paths | AM-11/14/16 | Доверенный run ID/корень создаёт фабрика, target paths не превращаются в output paths |

Полные сигнатуры, разрешённые error codes и tool argument shapes повторены в [README](README.md#общие-контракты) и соответствующих карточках. Action schema и tool safety берутся из проверенных контрактов, текст репозитория остаётся недоверенными данными.

## Usage pipeline

1. Запустить один Claude CLI с structured stream JSON и закрытыми native tools по квалифицированным version/model/flags.
2. Захватить terminal result даже при CLI error или невалидном action JSON. Извлечь полный проверенный modelUsage, нормализовать cache counters один раз, не суммировать его с aggregate.
3. Немедленно (до возврата `LLMCallResult`) записать нормализованные числа данного invocation в trusted usage journal до дальнейшего dispatch. Сохранять захваченные terminal metadata для recovery без логирования текста. Если после процесса metadata неполны, адаптер один раз вызывает `UsageJournal.recover(invocation_id)`.
4. При timeout/cancel отправить SIGINT, дождаться terminal metadata в ограниченный срок, затем kill, если процесс не завершился. Значение grace timeout фиксируется по квалификации без обещания обязательного terminal result.
5. Восстановить already-captured complete metadata/journal, исключая duplicate events и повреждённую последнюю строку. Новый model call ради usage не выполняется.
6. Если полный usage не восстановлен, остановить расследование с usage_unavailable. Если известен, суммировать до action validation и проверить общий budget. Последний вызов может превысить доступный остаток.

AM-01 квалифицирует версию/модель/протокол с отдельным разрешением на реальные вызовы. AM-13/14 покрывают offline ошибки, crash, cancellation, truncated stream, duplicate events, cache и journal replay. AM-20 отдельно подтверждает живой сценарий.

## Матрица требований ДЗ-7

| Требование | Текущая основа или пробел | Карточки | Именованные проверки и доказательства |
|---|---|---|---|
| Чистые AgentState/Result/StopReason, доменные порты | `application/agent.py` содержит role result, LLM types сейчас infrastructure | AM-02 | `tests/test_agent_contracts.py`, domain stdlib/import contracts |
| AgentRunner в application через два порта | Loop сейчас `infrastructure/llm/operation.py`, прямой локальный dispatcher | AM-03, AM-13, AM-15, AM-16 | `test_agent_runner.py` completed tool→final, `test_agent_diagnostic_cli.py` штатный entrypoint |
| Max steps со структурированным результатом | Старый operation tool-round budget бросает AgentError | AM-04 | 50-step boundary и `max_steps_reached`, отсутствие следующего вызова |
| Token budget | Usage есть, контроля общего token limit нет | AM-04, AM-13, AM-14 | Budget boundary/override, error usage accounting, journal/recovery fixtures |
| Doom-loop | Cache по call ID не выявляет repeated model request | AM-05 | Третий normalized request блокируется, new IDs/key order, retries исключены |
| Per-tool HITL | Factory stage gates не перехватывают tool dispatch | AM-05, AM-11, AM-15 | Destructive annotation→pending call, proposal file отсутствует у runner |
| Официальный SDK stdio server | `role_tools_mcp.py` ручной JSON-RPC без нужных annotations | AM-06 | SDK initialize/tools/list/tools/call через subprocess |
| Минимум 2–3 workflow tools, Hybrid RAG | Старый role_tools._search — literal substring | AM-06, AM-07, AM-10, AM-11 | Search с FakeEmbedder, chunk_id/metadata, read, container check, direct proposal mutation |
| Минимум 1 destructive tool | Выбран save_patch_proposal | AM-11 | Exclusive file write в trusted artifacts и annotation, SDK test отделён от runner HITL |
| Resource | `box` намеренно запрещает resources/read | AM-08, AM-12 | SDK resources/list/read repo://architecture-rules, прежние UT-11 tests |
| ToolAnnotations каждого tool | В старом tools/list нет annotations | AM-06..AM-12, AM-15 | readOnly/destructive/idempotent hints и mapping в ToolSpec |
| Compact output и actionable errors | Есть лимиты старых tools, новый путь отсутствует | AM-06..AM-12, AM-17 | Limit/max_chars, `[truncated]`, unknown ID→search hint, safe closed errors |
| Pydantic validation и boundaries | Существующие path rules/изоляция | AM-06..AM-12, AM-17 | Invalid types/limits, traversal/absolute/symlink, чужой ID, quota и exclusive-write denial |
| Чистый stdout и секреты | Есть log-confidentiality tests | AM-12, AM-17 | Stdout только SDK protocol, stderr/log diagnostics, fake-secret sentinel отсутствует |
| MCP client adapter | Отсутствует | AM-15 | tools/list/call→ToolExecutorPort с реальной SDK session |
| Offline обязательные tests и CI | Существуют FakeLLMAdapter/FakeEmbedder, baseline зелёный | AM-03..AM-19 | Docker make check без ключа/модели, network-disabled acceptance, architecture/security gates |
| MCP Inspector либо tools/list+tools/call | Доказательства ДЗ-7 отсутствуют | AM-20 | Обезличенный MCP log или Inspector screenshot |
| Реальный AgentRunner ≥2 шага либо HITL | Не подтверждён для нового сценария | AM-20 | Отдельный реальный runner log, version/model/stop/counters |
| PR feature/agents-and-mcp→main, mentor access | Текущий PR только план | AM-21 | Course submission PR, checks и доступ `@larchanka` проверены человеком |

E10 RR-15 и E11 HS-06 имеют открытое live acceptance по документации. Здесь переиспользуются существующие алгоритмы. AM-20 подтверждает E12 без автоматического закрытия чужих checkboxes.

## Реестр задач и зависимости

| Карточка | Задача | Зависимости |
|---|---|---|
| [AM-00](am-00.md) | Зарегистрировать план E12 | нет |
| [AM-01](am-01.md) | Проверить пошаговый протокол Claude Code | AM-00 |
| [AM-02](am-02.md) | Определить чистые контракты агента | AM-00, AM-01 |
| [AM-03](am-03.md) | Выполнить batch инструментов с техническими retries | AM-02 |
| [AM-04](am-04.md) | Остановить runner по budgets и недоступному usage | AM-03 |
| [AM-05](am-05.md) | Перехватить doom-loop и destructive действие | AM-04 |
| [AM-06](am-06.md) | Предоставить SDK search_code_and_adr | AM-02 |
| [AM-07](am-07.md) | Предоставить read_symbol_context | AM-06 |
| [AM-08](am-08.md) | Открыть repo://architecture-rules | AM-06 |
| [AM-09](am-09.md) | Сохранить typed check outcome и единую квоту | AM-02 |
| [AM-10](am-10.md) | Подключить run_readonly_check к контейнеру | AM-06, AM-09 |
| [AM-11](am-11.md) | Сохранить Markdown-предложение в run artifacts | AM-06 |
| [AM-12](am-12.md) | Проверить изоляцию нового MCP server | AM-07, AM-08, AM-10, AM-11 |
| [AM-13](am-13.md) | Получить один контролируемый ответ Claude CLI | AM-01, AM-02 |
| [AM-14](am-14.md) | Восстановить usage из доверенного журнала | AM-13 |
| [AM-15](am-15.md) | Перевести SDK MCP в ToolExecutorPort | AM-02, AM-05, AM-12 |
| [AM-16](am-16.md) | Собрать диагностическую CLI-команду | AM-05, AM-10, AM-11, AM-14, AM-15 |
| [AM-17](am-17.md) | Проверить сквозную безопасность и stdio | AM-16 |
| [AM-18](am-18.md) | Согласовать документацию и context | AM-17 |
| [AM-19](am-19.md) | Подтвердить полный offline DoD | AM-18 |
| [AM-20](am-20.md) | Получить живые доказательства ДЗ-7 | AM-19 |
| [AM-21](am-21.md) | Подготовить сдачу эпика через PR | AM-20 |

## Контрольные точки

- После AM-00/01/02 утверждены документы, CLI feasibility и чистые контракты. При отрицательной qualification зависимые задачи останавливаются.
- После AM-03/04/05 offline runner завершает completed, budgets, doom, HITL и usage-unavailable по контракту.
- После AM-06/07/08 SDK search/read/Resource проверены без модели.
- После AM-09/10/11 typed check quota и proposal mutation проверены отдельно от runner.
- После AM-12/13/14 isolation, контролируемый CLI вызов и usage recovery готовы.
- После AM-15/16/17 штатный entrypoint проходит MCP путь и security/protocol tests.
- После AM-18/19 документация согласована, полный offline make check подтверждён на итоговом commit.
- После AM-20/21 доступны живые доказательства и принятый человеком submission PR.

Dependency graph допускает параллельные read-only audits и независимые ветки после AM-02. Общие source files, registry и composition root редактируются одним автором за раз. Merge prerequisites проверяются по GitHub/Git на старте карточки. Соседняя ветка не заменяет merged contract.

## Риски и остановки

| Риск | Проверка и действие |
|---|---|
| CLI не обеспечивает контролируемое решение и полный usage | AM-01/13/14, остановка и сообщение человеку, новый backend не выбирается автоматически |
| Usage metadata утрачены после cancellation | SIGINT grace + bounded kill + journal recovery, затем usage_unavailable |
| Duplicate modelUsage/aggregate/events раздувают totals | Normalization fixtures и ровно один journal record на invocation |
| Typed check errors выведены из human strings | AM-09 получает raw outcomes до summarize, сохраняет одного владельца quota |
| Readonly check расширяет role permissions | Trusted injected standalone capability, прежние box tests, без новой роли |
| Proposal path ведёт в target repo/чужой файл | Фиксированный exclusive leaf в factory artifacts, separate roots и symlink tests |
| Недостаточно окружения/approval | Сообщить конкретный blocker, дальнейшие model/install/push действия отдельно согласуются |

## Предыдущие материалы

- [Structured Outputs plan](../structured-outputs-plan.md) и [todo](../structured-outputs-todo.md).
- [Repository retrieval plan](../repository-retrieval-plan.md).
- [Hybrid Search homework plan](../hybrid-search-hw-plan.md).
