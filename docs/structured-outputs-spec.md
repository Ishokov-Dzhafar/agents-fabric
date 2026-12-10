# Structured Outputs и безопасные инструменты

Статус — черновик для согласования: offline-реализация задач 003–010 готова на ветке `feature/structured-outputs-impl` (ветка спецификации — `feature/structured-outputs`), к человеку остаются endpoints, scope, бюджеты, Pydantic/SDK, live API и push. Дата — 2026-12-09.

## Цель и область реализации

Расширить основу E5 отдельными API-адаптерами LLM с проверяемым structured результатом, безопасным общим API tool loop и полностью offline CI. Выбор отдельного API-адаптера подтверждён человеком.

Предлагаемая минимальная интеграция — изолированный квалификационный сценарий `reviewer/review` через `AgentPort` и выбранный профиль E5. Это read-only сценарий с файлами проекта и вердиктом по спецификации. Все роли одного запуска используют единый профиль. Неподдержанная роль отклоняется до transport call, допуск к полному обычному запуску требует поддержки нужных ролей и квалификации E5. Существующие ограничения ролей, человеческие gates и скрытие тестов от Developer сохраняются.

Человек выбрал два API-провайдера — OpenAI и Claude. Предлагаемые протоколы первой реализации — OpenAI Chat Completions и Anthropic Messages. Модель задаётся явно в `[tool.factory.llm.models.<provider>.api]` проекта (`reviewer = "<model>"`), клиенты профиля называются `claude/api` и `codex/api`. Расширение API backend на пишущие роли требует отдельного полного filesystem-agent контракта.

Нормативная база находится в [основной спецификации](dark-factory-design.md), [ADR 0001](adr/0001-architecture-and-ai-boundary.md), [архитектуре](architecture.md), [правилах](factory-rules.md) и [workflow](factory-workflow.md). Этот документ описывает предлагаемую фичу. Каждый runtime ticket обновляет затронутые основную спецификацию, правила, workflow, prompts и settings в том же изменении. Задача 010 выполняет итоговую сверку и проверку generated context.

## Исходное состояние

`AgentPort.run_agent(role, stage, context)` возвращает `AgentResult(output, tokens)`. `LocalPorts` принимает внедрённый adapter. `ClaudeAgent` запускает CLI и обеспечивает агентный цикл и файловые side effects ролей. Граф вызывает `domain.replies.check` и проверку файловых путей.

Domain использует только stdlib, application зависит от domain и LangGraph, LLM SDK допускаются только в infrastructure. CI запускает `make check` с fake-портами и controlled subprocess. `FakeAgent` моделирует полный AgentPort, поэтому для проверки нового transport loop нужен дополнительный fake ниже его orchestration logic.

## Зависимость от E5

E5 реализует другой агент. Production-реализация этого инкремента опирается на принятые общие контракты, выбор и сохранение профиля, ошибки, контекст, usage и механизм допуска из [задач E5 4–12](plans/e5-plan.md#этап-1-выбор-и-сохранение-провайдера), а также общий API tool loop из [задачи 29](plans/e5-plan.md#отдельная-приоритетная-группа-gemini-api-free-tier). Интеграция 008 требует применимых ограничений API-ролей из задачи E5 30 (в реализации сужены до `reviewer/review`, `api_roles.py`). Собственные prerequisites этих задач, включая E2, сохраняются. Квалификация всех CLI-провайдеров и итоговое закрытие E5 выполняются отдельно. До готовности основы допустимы дизайн, синтетические wire fixtures и изолированные проверки. Обязательная offline-интеграция использует self-test interface E5 12. Role-eval путь становится доступен после отдельной готовности общего runner из E5 22.

## Архитектурный контракт

- `ApiReviewerAgent` реализует существующий `AgentPort` для пары `reviewer/review`. Другую пару он отвергает до transport call.
- Точка интеграции — выбранный профиль E5 и его режим квалификации через существующий запуск фабрики. Provider/client/model и разрешённый endpoint задаются интерфейсом E5, проходят общую policy/capability validation и регистрацию драйвера до передачи контекста.
- Выбор провайдера, сохранённый профиль, resume/retry и явное переключение переиспользуют E5. Контекст, usage и допуск также используют его общие механизмы. Общий API loop — `infrastructure/llm/operation.py` (`run_operation`), он же закрывает задачу E5 29; драйверы подключаются к нему через `LLMAdapter`. Совместимость старых checkpoints и проверка текущей политики следуют E5, отдельного состояния или выбора провайдера Reviewer нет.
- ApiReviewerAgent переиспользует сборку `infrastructure.llm.context` в порядке global AGENTS → project AGENTS → reviewer prompt → stage context/diff. Spec, task, changed_files и bounded diff сохраняются при преобразовании в API messages. Интеграционный тест сравнивает порядок и данные с текущим Claude path.
- Внутренний `LLMAdapter` принимает messages, final-response schema, список tool schemas, remaining timeout и возвращает нормализованный `LLMResponse`. Provider implementation преобразует wire protocol. Fake заменяет этот seam. SDK-типы не выходят через AgentPort.
- `ReviewReply` и аргументы двух tools описаны в infrastructure без Pydantic: схема — словарь JSON Schema (`REVIEW_REPLY_SCHEMA`, `api_roles.py`), ответ проверяет `parse_review_reply` на stdlib, аргументы tools — `review_tools.py` вручную. Доменные бизнес-инварианты переиспользуются из `domain.replies.check`. Pydantic и SDK не добавлены: пакет добавляют только после provenance-проверки и отдельного approval человека, тогда замена локальна для этих двух модулей.
- Native schema capability и tool calling подтверждаются конкретным provider/model configuration. Неподдерживаемая комбинация завершается безопасной configuration error. Schema в prompt служит пояснением, native structured mode и локальная валидация обязательны.

Задача 003 расширяет принятый общий контракт E5 схемами и normalized outcomes, 004 и 005 реализуют отдельные provider drivers. Провайдер выбирается через общий профиль и статический реестр фабрик E5 с dependency injection в infrastructure. Новый driver добавляется реализацией LLMAdapter, регистрацией и прохождением общего conformance suite, без изменений domain и graph. Конфигурация не загружает произвольные модули. Автоматического переключения провайдера после ошибки нет. Секрет API берётся из окружения только transport adapter, не передаётся model messages, tool handlers, child processes, logs или checkpoint. Offline test mode использует FakeLLMAdapter и не читает secret stores.

## Structured результат

Результат и usage используют общий контракт E5 4 и 11 с совместимостью старых callers `AgentResult(output, tokens)` и checkpoints. Usage суммирует известные значения всех ответов API в операции, включая tools, исправление и повтор. Неизвестный usage отмечается как unknown в диагностике, число не выдумывается.

`ReviewReply` содержит ровно четыре обязательных поля.

| Поле | Тип и ограничение |
|---|---|
| `summary` | Строка, пустая строка допустима по существующему контракту |
| `verdict` | Enum `approve` или `changes_requested` |
| `blocking` | Список строк с непробельным текстом |
| `non_blocking` | Список строк с непробельным текстом |

Дополнительные поля запрещены. Coercion строк, чисел и bool запрещён. `verdict=changes_requested` эквивалентен непустому `blocking`. Проверка выполняется локально и повторно в существующем graph seam. Замечания Reviewer не цитируют скрытые тесты, поскольку результат позже получает Developer.

JSON Schema объявлена в `review_reply.py` и передаётся native structured-output механизму выбранного provider. Соответствие schema, prompt instructions и domain validator закрепляется тестами. Потолок итогового payload — 65536 байт UTF-8. Fenced JSON и поясняющий текст вокруг объекта отклоняются на новом пути.

## Нормализация завершения и ошибок

`LLMResponse` имеет закрытый kind `final`, `tool_calls`, `refusal`, `incomplete` и known usage. `final` несёт кандидат ответа, `tool_calls` — последовательность ID, имени и аргументов. Provider-specific normalizers используют таблицу ниже. Во внутреннем контракте поле называется `completion_kind`, чтобы Claude `stop_reason` не выдавался за wire `finish_reason`.

Приоритет разбора — сначала transport/configuration errors, затем явный refusal, затем incomplete/unknown completion, затем tool calls, затем final candidate. Отказ с валидным JSON всё равно terminal refusal. Length limit, незавершённый ответ и неизвестная причина завершения никогда не принимаются как success. Одновременные несовместимые final и tool_calls считаются protocol error. Отсутствие payload без явного refusal считается incomplete.

| Категория | Действие |
|---|---|
| Refusal, incomplete, unknown completion | Безопасная terminal error |
| JSON/schema/business validation | Одно исправление итогового ответа |
| Timeout, connection failure, HTTP 408/429/5xx | Ограниченный transient retry |
| Authentication, permission, invalid request/configuration | Terminal error |
| Tool argument/name/path error | Закрытая tool error модели внутри общего loop budget |
| Исчерпанный deadline, round/call/output budget | Terminal budget error: `AgentError` без категории с подтипом `deadline`, `tool_rounds`, `tool_calls` или `tool_results` |

Messages провайдера, Pydantic errors, paths и response body исключаются из технических logs и ошибок CLI. Человек получает безопасный код и обычный путь `retry`.

## Два provider drivers

Предлагаемый OpenAI driver использует Chat Completions. Итоговая схема передаётся через `response_format` с `type=json_schema` и `strict=true`. У function tools также включается strict mode, все поля обязательны и objects запрещают дополнительные свойства. Совместимость схем проверяется для явно выбранной модели. [Structured Outputs OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat) · [Function calling OpenAI](https://developers.openai.com/api/docs/guides/function-calling)

| OpenAI wire | Нормализованный исход |
|---|---|
| Непустой `message.refusal` | `refusal`, до чтения candidate |
| `finish_reason=stop`, content содержит объект | `final`, затем локальная validation |
| `finish_reason=tool_calls`, message.tool_calls | `tool_calls`, arguments разбираются как JSON |
| `length` | `incomplete` |
| `content_filter` | Terminal refusal/filter outcome |
| `function_call`, null и неизвестное значение | Protocol/incomplete error |

Один request требует один choice. Tool results возвращаются сообщениями роли `tool` по `tool_call_id` после соответствующего assistant message. [Chat Completions API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

Предлагаемый Anthropic driver использует Messages API с `max_tokens=4096`. JSON Schema передаётся через `output_config.format` с `type=json_schema`, tools используют `input_schema` и `strict=true`. Эти механизмы поддерживают совместное применение. Локальная строгая валидация сохраняет точные enum и бизнес-правила независимо от провайдерного schema subset. [Structured Outputs Claude](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)

| Anthropic wire | Нормализованный исход |
|---|---|
| `stop_reason=refusal` | `refusal`, до чтения candidate |
| `end_turn`, text block содержит объект | `final`, затем локальная validation |
| `tool_use` и tool_use blocks | `tool_calls` с ID, name, input |
| `max_tokens`, `model_context_window_exceeded` | `incomplete` |
| `pause_turn`, `stop_sequence`, null и неизвестное значение | Unsupported/incomplete error |

Tool results возвращаются в user message блоками `tool_result` с `tool_use_id` после сохранённого assistant content. Серверные tools и extended thinking не включаются в первый сценарий. Обычный текст рядом с tool_use не считается итоговым ReviewReply. [Client tools Claude](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) · [Stop reasons Claude](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)

Оба driver используют одну локальную схему. Два явных provider-specific преобразования экспортируют поддерживаемый native JSON Schema subset и отвергают неподдерживаемые конструкции. Универсальный compiler или plugin framework не требуется. Ограничения длины, непробельные строки и бизнес-инварианты всегда проверяются локально, даже когда native schema их не выражает. Native strict не объявляется эквивалентом полной бизнес-валидации. Ошибка компиляции или неподдержанная model capability — configuration error. Synthetic wire fixtures отражают реальные протоколы, происхождение обозначено явно. Общий conformance suite запускает одинаковые final/tool/refusal/truncation/retry сценарии для обоих drivers через mock HTTP и для FakeLLMAdapter через общий port.

## Общие бюджеты операции

Бюджеты расширяют единый API tool loop E5. Его существующие counters, retries и deadline используются во всех драйверах. Это предлагаемые фиксированные defaults первой реализации.

| Ограничение | Значение |
|---|---|
| Deadline одного `run_agent` | 120 секунд вместе с API, tools, backoff и исправлением |
| Один API request | До 30 секунд и не дольше остатка deadline |
| Успешные tool rounds | До 6 batches с tool requests |
| Tool calls | До 12 на операцию, включая отклонённые и повторные |
| HTTP attempts | До 10 вместе с первым, всеми rounds, исправлением и transient retries |
| Исправление итогового ответа | 1 дополнительная генерация |
| Transient retries | 2 на всю операцию, без сброса между rounds |
| Backoff | 1 и 2 секунды с jitter до 250 мс, с bounded Retry-After |
| Tool execution | До 5 секунд в пределах общего deadline |
| Один вход tool | 4096 байт UTF-8 |
| Один полный tool result | 16384 байта UTF-8 |
| Все tool results | 65536 байт UTF-8 |
| Один wire response API | 1 MiB, ограничение при чтении до parsing |

Всего возможны семь успешных model responses для шести tool rounds и final, одно исправление и два transient retries. Любой вызов сверх глобального HTTP budget запрещён. Встроенные SDK retries отключаются либо входят в тот же проверяемый счётчик. Ретраи не превращаются в отдельный вложенный цикл SDK.

Очередной ответ с tool calls проверяется целиком до dispatch. Если это седьмая tool round либо batch превышает остаток call budget, операция завершается и ни один handler этого batch не запускается. Каждый принятый к обработке вызов расходует слот до проверки аргументов. Invalid/unknown вызовы возвращают безопасную ошибку и расходуют round/call budget. Calls внутри batch выполняются последовательно. Дубликат call ID с другими аргументами — protocol error. Повтор того же ID с теми же аргументами возвращает cached result, расходуя слот без повторного чтения.

Transient retry повторяет тот же API request и messages. Оба инструмента read-only, а внешний граф не получает промежуточного результата, поэтому такой повтор не воспроизводит записи проекта. Потеря ответа API не допускает повторного dispatch уже выполненного tool call. После успешного tool round request содержит tool results с точными call IDs.

При невалидном final разрешён один corrective request с candidate, schema и безопасными кодами нарушений. Tools отключены, ответ с tool calls в этой фазе отклоняется. Исправление проходит всю схему и domain validation заново. Повторная ошибка terminal. Refusal/incomplete не исправляются как schema error.

Monotonic deadline проверяется до request, sleep и dispatch. Backoff с учётом Retry-After ограничен 10 секундами и остатком deadline. Retry-After с неверным форматом использует обычный backoff. Не начинается операция, для которой нет оставшегося бюджета. HTTP connection/read timeout и bounded response reader прекращают I/O. Файловые tools допускают только bounded regular-file reads и выполняются с контролируемым deadline, без оставленных background tasks. Clock, sleep и jitter внедряются в тестах.

Workflow attempts и локальные бюджеты независимы. После неуспеха graph не переходит на следующий gate и не публикует результат. Ручной `retry` начинает новую ограниченную операцию с сохранёнными входами.

## Безопасный реестр инструментов

Имена сопоставлены с двумя явно зарегистрированными handlers и схемами аргументов. Root и allowlist выдаёт оркестратор: `review_allowlist` берёт `spec_path`, путь задачи и `changed_files`, отбрасывает небезопасные пути и секреты, тесты остаются читаемыми, пути, названные только в diff, отчёте или оценке, ничего не добавляют. Model output не определяет root, endpoint или handler code.

| Инструмент | Обязательные аргументы | Результат |
|---|---|---|
| `list_project_files` | `prefix` как относительный путь, `offset` как int ≥ 0, `limit` как int от 1 до 100 | Сортированные разрешённые пути, `next_offset` либо `null`, `truncated` |
| `read_project_file` | `path` как относительный путь, `offset` как int ≥ 0, `length` как int от 4 до 8192 | Текстовый фрагмент UTF-8, `next_offset` либо `null`, `truncated` |

Extra fields и coercion запрещены. Listing offset — индекс в сортированном allowlist. Read offset — байты UTF-8. Offset внутри codepoint отклоняется как invalid_arguments. Чтение заканчивается на полной UTF-8 границе, каждый непустой остаток даёт минимум один символ и strictly increasing next_offset. Offset в EOF даёт пустой фрагмент и `next_offset=null`. Offset за EOF отклоняется. Минимальная length=4 обеспечивает progress для четырёхбайтного символа. Невалидный UTF-8 и бинарный файл возвращают фиксированную ошибку без содержимого.

Результат имеет `ok`, `data`, `error`, `truncated`. Коды ошибок ограничены `unknown_tool`, `invalid_arguments`, `forbidden_path`, `not_found`, `unsupported_file`, `tool_timeout`, `tool_limit`, `output_limit`. Размер проверяется после полной JSON serialization с UTF-8. Обрезание уменьшает data до границы символа или элемента, затем повторно сериализует envelope. `next_offset` отражает реально возвращённый фрагмент. JSON всегда валиден. Если даже минимальный envelope не помещается в оставшийся total budget, API request с результатами не отправляется и операция останавливается.

Allowlist проверяется до чтения и listing. Absolute paths, `..`, NUL, symlinks на любом компоненте, special files и выход из root отклоняются. Открытие компонентов без symlink following закрывает race между проверкой и открытием. `.env`, `.env.*`, `.git`, credential stores и файлы учётных данных (имена секретов сравниваются без учёта регистра) исключаются из allowlist и имён listing. Handler работает только с regular files. Динамические импорты handlers, shell и execution текста из модели запрещены. Прочитанный текст остаётся недоверенными данными и не меняет permissions.

## Non-streaming и метрики

Выбран non-streaming. Reviewer нужен завершённый проверенный объект, промежуточный текст не используется графом. Измеряется latency каждого request и всей операции монотонными часами, отдельно backoff и tool durations. TTFT остаётся `null` с закрытым основанием `non_streaming`, поскольку итоговый response не даёт времени первого токена. Время до первого байта, если доступно транспорту, имеет отдельное имя.

Offline fake-clock тесты проверяют расчёт latency, а не скорость провайдера. Live measurement проводится отдельно после approval API spending с фиксацией provider/model, числа запросов, p50/p95 latency и отсутствия TTFT measurement. Производительность до измерения не обещается.

Логи содержат только закрытые event/reason/provider values и числовые counters/durations. Новые поля включаются в allowlist `infrastructure/logs.py`. Sentinel-тесты проверяют отсутствие payload, prompt, аргументов, путей, refusal text, Pydantic errors и fake credential во всех ветках.

## Offline CI

`FakeLLMAdapter` заменяет provider transport внутри настоящего `ApiReviewerAgent`. Он выдаёт последовательность final/tool/refusal/incomplete responses и transport errors, фиксирует запросы и использует fake clock/sleep/jitter. Schema validation, domain invariants, registry, budgets и выбор драйвера по профилю E5 выполняет production code. Фикстуры синтетические и не содержат приватных ответов аккаунта.

Интеграционные тесты проходят через self-test entrypoint из E5 12 (для API-профиля — только шаги Reviewer, допуск требует ещё и evals) → выбранный профиль → LocalPorts/AgentPort → общий API loop → ApiReviewerAgent → fake transport. Отдельные provider contract tests проверяют wire normalization с mock HTTP. Existing FakeAgent сохраняется для тестов общего AgentPort.

Полный `make check` проходит без API credentials и Claude subscription login. После установки dependencies guards блокируют реальный `claude` process, чтение model credential stores и исходящий model/network transport. Непредусмотренный вызов проваливает тест. Guard имеет собственный тест. Контролируемые subprocess fixtures и Git во временных репозиториях остаются доступны. CI не запускает платные selftests или live API.

## Edge cases

| ID | Случай | Задача |
|---|---|---|
| EC-01 | Неразрешённый профиль или неподдержанный provider/model отклонён механизмом E5 до model request | 003 |
| EC-02 | Missing/extra/wrong type и противоречивый verdict отклонены | 003 |
| EC-03 | Schema/prompt/domain parity и старые AgentResult/checkpoint работают | 003 |
| EC-04 | Refusal имеет приоритет над валидным payload у обоих providers | 004, 005 |
| EC-05 | Unknown/incomplete/length limit, mixed output и malformed envelope не проходят как final | 004, 005 |
| EC-06 | Corrective request один, tools отключены, повторная ошибка terminal | 006 |
| EC-07 | Transient затем success, 401/403/invalid request и исчерпание retries | 006 |
| EC-08 | Deadline и совмещённые retry/round/call/HTTP budgets не сбрасываются | 006 |
| EC-09 | Unknown tool и невалидные args не запускают handler | 007 |
| EC-10 | Traversal, secrets, symlink race, special files и вне allowlist отклонены | 007 |
| EC-11 | UTF-8 pagination делает progress, caps сохраняют valid JSON | 007 |
| EC-12 | Седьмая tool round и oversized batch целиком отклонены до dispatch | 008 |
| EC-13 | Duplicate call ID, cached result и transport retry не дублируют dispatch | 008 |
| EC-14 | Reviewer-квалификация через выбранный профиль E5 использует оба tools и выдаёт валидный verdict | 008 |
| EC-15 | HTTP/tool timeout и oversized wire response ограничивают ресурсы | 006 |
| EC-16 | Sentinel отсутствует в logs и checkpoint metadata | 009 |
| EC-17 | Полный no-key CI блокирует live model, а fake проходит production seams | 009 |
| EC-18 | Latency рассчитана корректно, TTFT явно неизвестен | 009 |

## Критерии приёмки

- Каждый EC связан с поведенческим failing test в `tests/` и задачей. Каждый ticket завершается `make check`.
- Полный CI проходит offline, `application/graph.py` сохраняет 100% line/branch coverage. Изменения LLM modules сопровождаются `make mutation-llm` ≥ 80%, graph/tests — `make mutation` ≥ 80%.
- Основная спецификация, ADR 0001, правила, workflow, affected prompts, provider settings и architecture согласованы в задачах реализации. Generated context refreshed и verified.
- Live API и dependency installation проходят отдельное human approval. Фактические provider capabilities имеют synthetic fixture proof и отдельно одобренную live проверку перед production use.

## Решения для согласования

1. Подтвердить предложенные OpenAI Chat Completions и Anthropic Messages endpoints. Поддержка обоих providers и отдельные adapters уже выбраны. Модели задаются конфигурацией реализации.
2. Подтвердить предложенный scope квалификационного Reviewer и численные бюджеты после готовности общей основы E5.
3. При реализации отдельно одобрить provenance-checked Pydantic/SDK и платную live проверку.

Трассировка EC к тестам находится в [плане](plans/structured-outputs-plan.md#traceability-ec). Все EC покрыты offline-тестами. Ограничения указаны там: EC-15 проверен на loopback, в том числе через TLS, но без прерывания DNS, EC-14 заканчивается на `LocalPorts.run_agent` без `start --client api`.

[План](plans/structured-outputs-plan.md) · [Чек-лист](plans/structured-outputs-todo.md)
