# E12 — AI Agents и MCP

## Назначение

Эпик закрывает ДЗ-7 в Agents-Fabric. Отдельная диагностическая CLI-команда расследует ошибку/CI или diff через Hybrid RAG, читает найденный контекст, запускает существующий контейнерный `make_tests` и останавливается перед сохранением Markdown-предложения патча. Первый клиент — Claude Code CLI как JSON-next-action planner с закрытыми native tools. Циклом и MCP dispatch владеет `application.AgentRunner`.

## Как взять одну карточку

Прочитайте эту страницу, одну `am-XX.md` и только перечисленные в ней исходники/разделы документов. Для реализации не требуется история чата или полный план. Карточка задаёт публичные интерфейсы, сценарии тестов, разрешённый diff и условия остановки. Если фактический контракт отличается от карточки, сначала зафиксируйте расхождение, согласуйте затрагиваемые карточки и продолжайте после устранения зависимости.

Перед началом проверьте branch/worktree и актуальное состояние `feature/agents-and-mcp` (для AM-00/AM-01 — `main`). Зависимость означает merged PR с требуемым поведением на актуальной базе. Наличие файла в соседней ветке или отмеченная автором галочка этого не подтверждает. Ветвление: интеграционная ветка `feature/agents-and-mcp` (создаётся от актуального `main`). На каждую карточку — одна ветка `codex/e12-am-XX` от неё и один PR с base `feature/agents-and-mcp`. «Merged» в карточках означает merged в `feature/agents-and-mcp`. AM-00 — документационный PR сразу в `main`, финальный курсовой PR `feature/agents-and-mcp` → `main` с кодом готовит AM-21. Работайте test-first и передавайте review человеку. Галочки приёмки и merge отмечает человек после проверки.

## Подтверждённый объём

- Отдельный stdio MCP server на официальном SDK. Контракт ресурсов и прав `box` сохраняется.
- Четыре tools `search_code_and_adr`, `read_symbol_context`, `run_readonly_check`, `save_patch_proposal`, Resource `repo://architecture-rules`.
- Один логический шаг — решение Claude и исполнение batch инструментов. Три чтения в batch — один шаг. `max_steps=50`.
- Технически неуспешный tool получает два дополнительных retry, максимум три попытки в том же шаге без нового Claude-вызова. Все попытки фиксируются. Валидный отчёт с красными тестами — успешный вызов tool.
- Третий подряд одинаковый модельный запрос `(tool_name, normalized_args)` останавливается до исполнения с `loop_detected`. Внутренние retries не увеличивают этот счётчик.
- `max_total_tokens=300_000` по умолчанию. Предлагаемый CLI override `--max-total-tokens` позволяет человеку явно увеличить бюджет.
- Перед destructive tool runner возвращает `awaiting_approval` с pending call. Возобновление после approval в этот эпик не входит.
- Usage извлекается и восстанавливается независимо от action parsing. Если полный достоверный usage восстановить нельзя, расследование завершается с `usage_unavailable`.

## Общие контракты

Имена и небольшие технические defaults ниже — согласованный дизайн плана. Это будущие интерфейсы, их реализация пока не подтверждена.

| Путь и символ | Контракт |
|---|---|
| `domain/agent.py` `TokenUsage` | `input_tokens`, `output_tokens` как неотрицательные целые числа. Input включает известный cache read/create ровно один раз после нормализации адаптером |
| `AgentToolCall` | `id`, `name`, `arguments` как JSON object |
| `AgentDecision` | `kind` равен `final` или `tool_calls`, `text`, `tool_calls`. Final содержит текст без calls, tool_calls содержит непустой batch |
| `LLMCallResult` | `decision` либо `None`, `usage` либо `None`, безопасный `error_code` либо `None`. Usage сохраняется при ошибке action parsing или терминальном CLI error |
| `LLMPort.complete(messages, tools)` | Возвращает `LLMCallResult` одного контролируемого CLI-вызова. Infrastructure завершает сбор/recovery usage до передачи результата |
| `ToolSpec` | `name`, `description`, `input_schema`, `read_only`, `is_destructive`, `idempotent`. Safety берётся из доверенного tools/list, модель её не определяет |
| `ToolResult` | `ok`, `data`, `error_code`, `retryable`, `truncated`. Ошибки имеют закрытый code без секретов |
| `ToolExecutorPort` | `list_tools() -> list[ToolSpec]`, `execute(tool_name, arguments) -> ToolResult` |
| `AgentState` | `goal`, `messages`, `step_count`, `total_tokens`, история всех tool attempts и исходов. Если полный расход неизвестен, `total_tokens=None`, известные ранее counts остаются в истории |
| `AgentRunResult` | Состояние, итоговый текст, `StopReason`, pending call для HITL. Отличается от существующего role `application.agent.AgentResult` |
| `StopReason` | `completed`, `max_steps_reached`, `budget_exceeded`, `loop_detected`, `awaiting_approval`, `usage_unavailable` |
| `AgentExecutionError` | Чистая доменная ошибка с безопасным code и состоянием для иных технических сбоев после учёта известного usage. Старые role callers сохраняют прежние ошибки |
| `application/agent_runner.py` `AgentRunner` | Получает два порта и limits (`max_steps`, `max_total_tokens`, `max_attempts`, по умолчанию 3). Сначала учитывает usage ответа CLI, затем проверяет budgets/errors/decision. При `usage=None` останавливается до дальнейших инструментов |

Закрытые error codes. Модель и callers получают только эти значения. Код без владельца в таблице не вводится.

| Code | Владелец | Retryable |
|---|---|---|
| `invalid_input` | AM-06 (общий для всех tools) | нет |
| `index_missing` | AM-06 | нет |
| `unknown_chunk` | AM-07 | нет |
| `stale_chunk` | AM-07 | нет |
| `source_unavailable` | AM-07 | нет |
| `rules_unavailable` | AM-08 | нет |
| `check_timeout` | AM-09 | да |
| `check_report_unavailable` | AM-09 | да |
| `sandbox_unavailable` | AM-09 | нет |
| `quota_exhausted` | AM-09 | нет |
| `internal_error` | AM-09 | нет |
| `conflict` | AM-11 | нет |
| `tool_metadata_invalid` | AM-15 | нет |

### Контракты workflow

| Tool или Resource | Вход, результат и границы |
|---|---|
| `search_code_and_adr` | `query`, `limit=5` с максимумом 10, optional `doc_type`/`component` через существующий `SearchQuery`. Результат содержит `chunk_id`, metadata и компактный текст из Hybrid RAG |
| `read_symbol_context` | `chunk_id`, `max_chars=4000` с максимумом 8192. ID разрешается по последнему search catalog этой SDK session, максимум 10 записей. Новый search заменяет catalog |
| `run_readonly_check` | Доверенный callback контейнерного `make_tests`, tool arguments не выбирают команды, paths workspace или quota file. Default quota 5, все реальные check attempts сериализованы и учитываются |
| `save_patch_proposal` | `content_markdown`, не более 64 KiB. Пишет фиксированный `patch-proposal.md` exclusive, существующий файл даёт nonretryable conflict. Модель не задаёт root/filename |
| `repo://architecture-rules` | Ограниченное чтение доверенного `AGENTS.md` целевого проекта. Отсутствие файла возвращает безопасную исправимую ошибку, доступ к `box` Resource сохраняет старый запрет |

Trusted artifacts root — новый проверенный run ID внутри существующего `Path(runs_dir())`, с существующим `RUN_ID` validation. Он отделён от target source root. Имена `patch-proposal.md`, `usage.jsonl`, лимиты текста, exclusive policy и source `AGENTS.md` выбраны как простые проектные предложения для review этого плана.

### Надёжный usage и остановка

Structured stream JSON Claude разбирается по техническим событиям. Терминальный result извлекается независимо от final/action content, включая error results. Предпочитается полный проверенный per-model `modelUsage`. Его counters нормализуются и суммируются один раз, aggregate usage к ним не добавляется. Aggregate допустим только как отдельно проверенный полный источник с квалифицированной семантикой. Отсутствующие обязательные counters не превращаются в ноль, bool/отрицательные/нецелые значения не принимаются.

После каждого вызова нормализованные counts немедленно сохраняются в `usage.jsonl` до передачи результата runner и до последующего действия. Строка содержит только числовые поля `invocation_id`, `input_tokens`, `output_tokens`. ID монотонный в доверенном run, один вызов учитывается один раз. Raw events/action content, prompts, arguments, model strings и secrets в журнал не входят. Версия CLI и выбранная модель фиксируются отдельно в qualification artifact.

Recovery вызывает Claude step adapter (AM-13) один раз после завершения процесса, если terminal metadata неполны; он использует уже захваченные metadata и доверенный usage journal, исключает дубли и частичные/оборванные записи. Повтор платного CLI-вызова ради usage запрещён. Если процесс умер до захвата полного usage, восстанавливать нечего: `usage=None` и `usage_unavailable`. При timeout/cancel сначала graceful SIGINT и ограниченное ожидание терминального события, затем kill по таймауту. Если полный расход после recovery неизвестен, `total_tokens=None` и terminal `usage_unavailable`. Ранее известные числа сохраняются, частичная сумма не выдаётся за полный actual. Этот дополнительный StopReason — явное проектное решение для честной технической остановки. `budget_exceeded` остаётся остановкой по известному расходу. Порог проверяется после ответа, поэтому последний CLI-вызов способен превысить остаток бюджета.

## Общий DoD

Каждая карточка содержит свои критерии приёмки и этот независимый общий бар.

- [ ] Новое поведение сначала воспроизведено падающим тестом в `tests/`, затем реализовано минимально. Для документационных задач проверены ссылки и соответствие источникам.
- [ ] Дифф соответствует карточке, публичные callers и security boundaries сохранены, зависимости не добавлены без согласования.
- [ ] Целевые тесты и полный `make check` прошли в подготовленном Docker-контейнере от непривилегированного пользователя.
- [ ] Для изменений graph/tests выполнен `make mutation`. `make mutation-llm` применим только если карточка меняет его перечисленные в `scripts/llm_mutation.py` источники (`application/agent.py`, `infrastructure/llm/*`, `infrastructure/process.py`) или их тесты. Новые модули E12 (`application/agent_runner.py`, `infrastructure/agent/*`, `infrastructure/mcp/*`) не входят в mutation-гейты, graph-mutation относится только к изменениям graph. Изменение launch flags/config/model/version учитывает обязательные selftest/evals с отдельным разрешением на реальные вызовы.
- [ ] Кодовые карточки AM-02..AM-17 не выполняют context refresh/verify (`context/*` не входит в их разрешённые файлы): refresh/verify отложены до AM-18, отчёт карточки отмечает отсрочку. Публичная итоговая документация эпика принадлежит AM-18, документационные дельты конкретной задачи включаются в её отчёт.
- [ ] Review проведён, человек проверил приёмку и merge. Автор не ставит человеческую галочку за человека.

## Проверки и окружение

Тесты и formatter выполняются только в Docker. Внутри уже подготовленного Linux check-контейнера с `/opt/check` используйте `/opt/check/bin/pytest tests/test_....py`, затем `make check VENV=/opt/check`. Контейнер запускается непривилегированным пользователем. Наличие image само по себе не доказывает наличие `/opt/check`. Если подходящего окружения нет, сообщите blocker и запросите разрешение на подготовку, сохраняя запрет host pytest и несогласованных installs.

Исторический пример среды baseline — `agents-fabric-rr05-check`, image `factory-test:project`, user `rr05check`, env `/opt/check`. Не переносите эти имена как обещание текущей доступности. Snapshot/рабочий каталог и точные команды текущего прогона записываются в отчёт карточки.

Context refresh и verify используют установленный `/Users/jafar/Documents/projects/skills-repository/skills/codebase-context-generator` через `SKILL_DIR`. Выполнение и точный вызов сверяются с Makefile и `docs/development.md` текущей базы. Тесты офлайн используют FakeLLM/fake process/FakeEmbedder и реальную локальную SDK session, не требуют ключа и не делают model calls.

## Разрешения и остановки

Текущий запрос разрешает документационную ветку E12, её push и draft PR в `main`. Это разрешение не переносится на будущие implementation pushes, model calls, install/build environment changes или merge. Получив отдельную implementation задачу, выполняйте её в пределах карточки. Push, изменение окружения, добавление зависимости, реальные selftest/evals/qualification и merge подчиняются соответствующим отдельным разрешениям. Секреты и `.env` не читаются. Создание карточечных веток и PR в `feature/agents-and-mcp`, как и финальный PR AM-21 в `main`, требуют отдельного разрешения на push.

Остановитесь при отрицательной CLI feasibility, недостающем approval на расход/окружение, неслитом prerequisite, неизвестной модели, нарушении policy или выходе за список файлов. При расширении diff разделите задачу и согласуйте обновлённую карточку. Shell/native tools модели закрыты, существующие factory roles и `box` не расширяются.

## Отчёт по карточке

Укажите commit базы и собственный diff, подтверждённые prerequisite merges, первоначально падавшие и итоговые тесты, команды/контейнер/user/exit codes, security observations, документированные отклонения и ожидаемые человеческие галочки. Для реального factory run приложите project/thread ID, наблюдавшиеся стадии и обязательную ретроспективу. Не объявляйте live evidence результатом fake tests.

## Навигация

- [План и матрица требований](plan.md).
- [Чек-лист и порядок карточек](todo.md).
- Карточки имеют имена `am-00.md` — `am-21.md`, берётся одна готовая по зависимостям задача.
