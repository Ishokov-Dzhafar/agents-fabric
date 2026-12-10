# План Structured Outputs. Безопасные API-адаптеры

Это план реализации [Structured Outputs](../structured-outputs-spec.md) на ветке `feature/structured-outputs` от локальной `main`. Чек-лист находится в [structured-outputs-todo.md](structured-outputs-todo.md). Формат и расположение повторяют [план E5](e5-plan.md). Каждая задача оформлена отдельным файлом по [tasks/template.md](../../tasks/template.md). Задачи 003–010 выполнены на ветке `feature/structured-outputs-impl`, итоги — в разделе «Результаты выполнения».

## Результат

Фабрика расширяет общую основу E5 API-драйверами OpenAI и Claude, строгим результатом и безопасным реестром из двух инструментов. `LLMAdapter` и ограниченный цикл вызовов используют контракты и API tool loop E5. Внутренний контракт позволяет добавлять других провайдеров через отдельный драйвер и явную регистрацию. Полный CI проверяет production validation, ретраи, инструменты и routing через `FakeLLMAdapter` и синтетические wire fixtures без реального API-ключа.

## Решения человека

- Разработка планируется в ветке `feature/structured-outputs`, созданной от локальной `main`.
- Спецификация и граф задач хранятся в репозитории в Markdown.
- Для LLM используется отдельный API-адаптер.
- Первый набор API-провайдеров включает OpenAI и Claude. Контракт допускает последующее подключение других AI.
- План и чек-лист оформляются по образцу E5. Отдельные задачи используют `tasks/template.md`.

## Предлагаемые технические решения

Эти детали выбраны при составлении плана и требуют согласования перед реализацией.

- Первый сценарий — изолированная квалификационная проверка `reviewer/review` через выбранный профиль E5 и существующий `AgentPort`. Поддержка остальных ролей и допуск к полному обычному запуску проверяются по правилам E5.
- Первые протоколы — OpenAI Chat Completions и Anthropic Messages. Модели задаются явно в trusted configuration и проверяются на поддержку native structured outputs и tools.
- `ReviewReply` и аргументы инструментов описываются Pydantic v2 в infrastructure. Domain сохраняет stdlib-only границу и существующие бизнес-инварианты. Фактически (до approval на пакет) Pydantic не добавлен: схема — обычный JSON-словарь, проверка — вручную на stdlib (см. «Результаты выполнения»). Два явных преобразования адаптируют схему к subset каждого провайдера.
- Безопасный реестр содержит `list_project_files` и `read_project_file`. Trusted root и allowlist выдаёт оркестратор. Модель не выбирает исполняемый код, корневой каталог или endpoint.
- Выбор provider/client/model, checkpoint, resume/retry, контекст, usage и допуск переиспользуются из E5. Драйверы регистрируются в общем реестре E5. Профиль един для запуска, отдельного выбора провайдера Reviewer нет.
- Один вызов ограничивается 120 секундами, запрос — 30 секундами, цикл — 6 tool batches и 12 calls. Общие лимиты составляют 10 HTTP attempts, 2 transient retries и 1 исправление итогового ответа без tools. Все численные ограничения и правила приоритетов находятся в спецификации.
- Используется non-streaming с измерением request/operation latency. TTFT хранится как `null` с причиной `non_streaming`. Реальное измерение latency и проверка model capabilities требуют отдельно одобренных вызовов.
- Новый provider подключается реализацией общего порта, статической регистрацией и прохождением conformance suite. Автоматическое переключение после ошибки не добавляется.

## Текущее состояние и границы

`AgentPort` уже определяет `AgentResult(output, tokens)`, а `LocalPorts` принимает внедрённую реализацию. Текущий `ClaudeAgent` обеспечивает CLI agent loop и файловые side effects. Новый API backend переиспользует существующую сборку контекста и проверку `domain.replies.check`. `FakeAgent` остаётся средством тестирования общего порта, дополнительный `FakeLLMAdapter` подменяет transport внутри настоящего API pipeline.

E5 реализует другой агент. Этот инкремент начинается после готовности его общей основы — задач 4–12 и общего API tool loop из задачи 29. Для интеграции нужны применимые ограничения API-ролей из задачи 30. Внешние зависимости включают собственные prerequisites E5, в том числе E2. Полная квалификация всех CLI-провайдеров и итоговое закрытие E5 идут независимо от этого инкремента. До готовности основы можно уточнять дизайн, готовить синтетические wire fixtures и изолированные проверки, сохраняя production-контракты за E5. [План E5](e5-plan.md) ведётся отдельно, изменения его задач остаются у ответственного агента. Платные API-проверки этого инкремента согласуются отдельно.

Первый API-сценарий ограничен Reviewer в квалификационном режиме E5. Все роли одного запуска используют единый выбранный профиль, а неподдержанная роль отклоняется до transport call. Допуск к обычному полному циклу требует поддержки всех нужных ролей и квалификации по E5. Человеческие gates и скрытие тестов от Developer сохраняются. Структурированный результат содержит четыре обязательных поля, строгие типы и запрет extra fields. Refusal и incomplete terminal, schema/business validation допускает одно исправление. Провайдерные различия и 18 edge cases описаны в [спецификации](../structured-outputs-spec.md).

## Общая готовность задачи

- Изменение поведения начинается с падающего теста в `tests/`, затем следует минимальная реализация. Каждый критерий задачи и её `EC-` имеют проверяемый результат.
- Каждая задача завершается зелёным `make check`. Полный прогон не требует API credentials или Claude login. Live model transport, credential stores и реальный `claude` блокируются guards в offline tests.
- После изменения LLM-кода или его тестов выполняется `make mutation-llm` с существующим порогом 80%. После изменения графа или его тестов выполняется `make mutation`, сохраняются 100% line и branch coverage графа.
- Каждый runtime change одновременно обновляет затронутые основную спецификацию, ADR, factory rules, workflow, глобальный и ролевые prompts, permission/provider settings и эксплуатационные документы. Задача 010 проверяет итоговую согласованность уже обновлённых документов.
- После изменения кода обновляются affected generated context и prose. Выполняются `make context-refresh SKILL_DIR=…` и `make context-verify SKILL_DIR=…` с установленным `codebase-context-generator`.
- Секреты берутся transport adapter из окружения. Prompt, payload, пути, refusal text, validation errors и credentials исключаются из технических logs и checkpoint metadata. Sentinel-тесты проверяют ошибочные ветки.
- До добавления Pydantic или SDK проверяются точные имена пакетов, maintainers и release history, затем запрашивается отдельное approval. Изменение окружения, live API/self-test/evals и push также требуют отдельного разрешения.

Задачи содержат поведение, зависимости, EC и критерии по шаблону. Если фактический объём выходит за одну проверяемую сессию, задача делится до реализации. Ожидаемые новые файлы уточняются в ходе работы внутри существующих слоёв, без изменения области фичи.

## Зависимости

| Основание | Зависимые задачи |
|---|---|
| Внешняя основа E5, задачи 4–12 и 29 | Расширение общего контракта 003 |
| Общий контракт и строгая схема, 003 | OpenAI 004, Anthropic 005 и tool registry 007 |
| Оба provider drivers, 004–005 | Единые бюджеты и retry/repair 006 |
| Бюджеты 006, безопасные tools 007 и применимые ограничения E5 30 | Интеграция через профиль и общий tool loop E5, 008 |
| Интегрированный pipeline 008 | Полный offline CI и метрики 009 |
| Проверенный pipeline и CI 009 | Итоговая traceability и документы 010 |

Production-реализация 003 заблокирована внешней основой E5. После 003 технически готовы 004, 005 и 007. Общий контракт фиксируется прежде, чем эти задачи затронут отдельные реализации. Подробные blocking links находятся в файлах задач. Обязательная offline-интеграция использует self-test interface E5 12. Для role-eval пути дополнительно нужен общий runner E5 22.

## Задачи

### Этап 0. Общий контракт

- [003. Определить общий LLM контракт](../../tasks/003-structured-capability.md) (M). Строгий ReviewReply, закрытые normalized outcomes, trusted configuration и общий conformance contract. Покрывает EC-01–EC-03.

**Контрольная точка A** — общая основа E5 принята, человек согласовал scope, endpoints и бюджеты. Схема соответствует domain rules, старые checkpoints совместимы, неподдержанный provider/model отклонён до запроса.

### Этап 1. Провайдеры и безопасные инструменты

- [004. Реализовать OpenAI driver](../../tasks/004-openai-adapter.md) (M). Native strict schema, function calling, `refusal` и `finish_reason`. Покрывает EC-04–EC-05 для OpenAI.
- [005. Реализовать Anthropic driver](../../tasks/005-anthropic-adapter.md) (M). Native JSON output, client tools, `stop_reason` и связанные tool results. Покрывает EC-04–EC-05 для Claude.
- [007. Защитить реестр инструментов чтения](../../tasks/007-review-tool-registry.md) (M). Строгие аргументы, allowlist, symlink/path/secret защита и bounded UTF-8/JSON pagination. Покрывает EC-09–EC-11.

**Контрольная точка B** — оба драйвера проходят единый conformance suite на mock HTTP. Tool handlers недоступны через неизвестное имя или недопустимые аргументы, вывод ограничен и остаётся валидным JSON.

### Этап 2. Ограниченный production pipeline

- [006. Ограничить запросы общим бюджетом](../../tasks/006-bounded-llm-retries.md) (M). Сквозной deadline, transient retry, одна corrective generation и bounded readers. Покрывает EC-06–EC-08 и EC-15.
- [008. Подключить API tool loop Reviewer](../../tasks/008-api-reviewer.md) (M). Интеграция с выбранным профилем E5, существующими context assembly, checkpoint и общим tool loop. Покрывает EC-12–EC-14.

**Контрольная точка C** — оба провайдера проходят fake Reviewer transcript через self-test entrypoint из E5 12 с обоими tools и валидным verdict. Retry не повторяет dispatch, combined budgets не сбрасываются, resume обнаруживает неявную смену профиля по правилам E5.

### Этап 3. Offline приёмка

- [009. Проверить полный offline pipeline в CI](../../tasks/009-offline-llm-ci.md) (M). Fake transport, guards против live вызовов, безопасные logs и deterministic latency. Покрывает EC-16–EC-18.
- [010. Согласовать документацию API контракта](../../tasks/010-structured-docs.md) (M). Итоговая сверка всех EC с тестами, нормативных документов и generated context.

**Контрольная точка D** — все восемь задач имеют проверяемый результат, полный `make check` проходит без API-ключа. Человек проверил итоговый diff и отдельно определил допуск к реальным provider/model проверкам.

## Риски и меры

| Риск | Влияние | Меры |
|---|---|---|
| API backend не обеспечивает filesystem-agent контракт пишущих ролей | высокое | первый scope ограничен существующим Reviewer |
| Providers имеют разные schema subsets и finish semantics | высокое | отдельные normalizers, локальная validation и общий conformance suite |
| Hidden SDK retries обходят budgets | высокое | отключение или учёт в едином проверяемом счётчике |
| Tool result содержит секрет или инструкции | высокое | trusted allowlist, path/secret checks, data-only framing и sentinel tests |
| Fake подменяет production validation | высокое | замена нижнего transport seam и end-to-end тест через обычный entrypoint |
| Контракты E5 меняются у другого агента | среднее | внешний blocker до принятия основы, затем переиспользование профиля и общего API loop |

## Открытые технические проверки

- Подтвердить предложенный квалификационный Reviewer MVP, OpenAI Chat Completions, Anthropic Messages и численные budgets.
- Зафиксировать готовность внешних задач E5 4–12, 29 и применимых ограничений 30 перед снятием blockers.
- Выбрать model identifiers и подтвердить native structured outputs и tools для конкретной конфигурации каждого провайдера.
- Проверить provenance зависимостей и получить approval до добавления.
- Отдельно согласовать live smoke и latency measurements по каждому провайдеру. Synthetic fixtures не подтверждают доступность модели в аккаунте.

## Источники проверки способов доступа

Официальные источники для protocol mapping находятся в разделе [двух provider drivers](../structured-outputs-spec.md#два-provider-drivers). Возможности конкретного аккаунта и модели проверяются отдельно перед production use.

## Результаты выполнения

Задачи 003–010 выполнены на ветке `feature/structured-outputs-impl` поверх `feature/e5-llm-providers`: 003 (контракт, `ReviewReply`, capability), 004 и 005 (драйверы OpenAI и Anthropic), 007 (инструменты чтения), 006 (`operation.py`), 008 (`ApiReviewerAgent` через профиль и допуск), 009 (offline guards, события `api_done`/`api_failed`, метрики), 010 (эта сверка). Вместе с ними на этой ветке сделаны E5 10, 12, 29 и 30 в объёме, нужном Reviewer; E5 4–9 и 11 пришли с `feature/e5-llm-providers`.

Проверки на HEAD перед 010: `make check` — 3140 passed, 1 skipped, покрытие `application/graph.py` по строкам и ветвям 100%, Ruff, import contracts, Bandit и log-confidentiality прошли; `make mutation-llm` — 85,9% (порог 80%). `make mutation` не требовался: граф и его тесты на ветке не менялись (в `application/` изменена одна строка `agent.py`). Реальных вызовов API не было ни разу: ни ключа, ни сети, ни `claude`; offline guards в `tests/offline_guard.py` блокируют их в каждом тесте.

Отличия от предложенного дизайна:

- Pydantic и SDK провайдеров не добавлены. Новый пакет требует provenance-проверки и отдельного approval человека (правила AGENTS.md), поэтому схема `ReviewReply` и схемы инструментов — словари JSON Schema, проверка ответа — `parse_review_reply` на stdlib плюс `domain.replies.check`, проверка аргументов инструментов — вручную в `review_tools.py`. Тест `test_importing_the_contract_adds_no_pydantic_or_sdk` фиксирует это. Если человек одобрит Pydantic, замена локальна для `review_reply.py` и `review_tools.py`.
- Реальный HTTP-транспорт есть (`infrastructure/llm/transport.py`, `http.client`, фиксированные хосты `api.openai.com` и `api.anthropic.com`), но ни разу не выполнялся вживую: проверен только против подмен и loopback. Совместимость strict-схем и доступность моделей в аккаунте не подтверждены.
- Модель Reviewer объявляет проект в `[tool.factory.llm.models.<provider>.api]`, клиенты называются `claude/api` и `codex/api`.

### Traceability EC

Обозначения: тесты в `tests/`. «Частично» означает, что поведение проверено не во всём объёме формулировки EC.

| EC | Тесты | Оценка |
|---|---|---|
| EC-01 | `test_structured_capability.py` (поддержка пары, безопасная ошибка без имени модели и endpoint, отказ профиля без запроса); `test_api_profile_config.py` (необъявленная модель, модель восстановленного профиля); `test_api_bootstrap.py` (политика, отсутствие допуска и чужой клиент блокируют до транспорта) | Покрыт |
| EC-02 | `test_review_reply.py` (missing, extra, wrong type, verdict и blocking, лимит 65536 байт, fenced JSON) | Покрыт |
| EC-03 | `test_review_reply.py` (parity схемы, валидатора, prompt и формата домена; форма `AgentResult`), `test_structured_acceptance.py` (`status`, `resume` и `rework` через CLI на настоящем SQLite-checkpoint `tests/fixtures/checkpoints/pre_structured_outputs.sqlite`, записанном кодом 87d90f2 до Structured Outputs и 865ac7d до E5; генератор `tests/fixtures/make_old_checkpoints.py`) | Покрыт |
| EC-04 | `test_llm_openai.py`, `test_anthropic_messages.py` (отказ раньше candidate, отказ с валидным JSON, `content_filter`), общий `tests/llm_conformance.py` | Покрыт |
| EC-05 | те же файлы (`length`, `max_tokens`, неизвестные reason, mixed output, битый envelope, нет payload), `test_llm_adapter.py` | Покрыт |
| EC-06 | `test_llm_operation.py` (одно исправление без tools, второй сбой terminal, повторная domain-проверка) | Покрыт |
| EC-07 | `test_llm_operation.py`, `test_llm_retry_after.py` (transient затем успех, исчерпание, terminal для остальных категорий, `Retry-After`) | Покрыт: 401/403/invalid request проверены обобщённым тестом «other provider errors are terminal» |
| EC-08 | `test_llm_operation.py` (deadline 120 с, общие 2 retries, 10 HTTP attempts, round и call budgets) | Покрыт |
| EC-09 | `test_review_tools.py`, `test_api_roles.py`, `test_llm_operation.py` (цикл продолжается после unknown tool) | Покрыт |
| EC-10 | `test_review_tools.py`, `test_api_roles.py`, `test_api_reviewer.py` (traversal, секреты в любом регистре, symlink на файле, каталоге и префиксе, FIFO, вне allowlist), `test_review_tools_race.py` (подмена файла, каталога и префикса на symlink или FIFO после проверки allowlist непосредственно перед `os.open`, подмена каталога после открытия его fd) | Покрыт |
| EC-11 | `test_review_tools.py` (границы UTF-8, 4-байтовый символ, EOF, валидный JSON при экранировании) | Покрыт |
| EC-12 | `test_llm_operation.py`, `test_api_reviewer.py` (седьмой batch и batch сверх остатка отклоняются целиком, в том числе через настоящий драйвер) | Покрыт |
| EC-13 | `test_llm_operation.py`, `test_api_reviewer.py` (дубликат ID, cached result, retry с теми же байтами без повторного dispatch) | Покрыт |
| EC-14 | `test_api_reviewer.py` (оба tools, вердикт, оба драйвера), `test_api_bootstrap.py` (профиль, допуск, один профиль на запуск), `test_api_qualification_flow.py` (единый сценарий для `codex/api` и `claude/api`: `step0_selftest.main` → `role_evals.main` и допуск → `local_ports(...).run_agent("reviewer")` с обоими tools через настоящий `make_transport` → валидный вердикт) | Покрыт: оркестратор `start --client api` не входит, так как API-профиль допускает только Reviewer, а PO идёт первым |
| EC-15 | `test_llm_operation.py` (запрос 30 с или остаток, tool 5 с), `test_llm_openai.py`, `test_anthropic_messages.py`, `test_llm_transport.py` (ответ больше 1 МиБ до разбора), `test_llm_transport_timeout.py` (настоящий таймаут сокета на loopback-сервере: молчание, deadline, 2 retries, медленные connect, отдача заголовков и тела ограничены временем всего запроса, без TLS и через настоящий TLS с самоподписанным сертификатом, созданным при запуске) | Покрыт на loopback; DNS таймер не прерывает, выбор `socket.socket.shutdown` вместо `SSLSocket.shutdown` тестом не закреплён (гонка недетерминирована). Тест выявил дефект: таймаут `http.client` ограничивал каждую операцию сокета, а не весь запрос; исправлено таймером в `transport.py` |
| EC-16 | `test_api_logs_and_metrics.py` (sentinel в ветках ошибок настоящего pipeline, allowlist `logs.py`), `test_llm_openai.py`, `test_anthropic_messages.py`, `test_structured_acceptance.py` (успех, 401, исчерпание 503 и refusal через CLI и настоящий API Reviewer: ключ, тело ошибки, секрет, содержимое файлов, аргументы, пути, refusal и отклонённый candidate отсутствуют в байтах `orchestrator.sqlite*` и в декодированных записях; позитивный контроль: сохранённый итог успеха и запись `__error__` с закрытым текстом для 401 и refusal) | Покрыт: prompt проверен только в metadata checkpoint, как требует спецификация |
| EC-17 | `test_offline_guards.py`, `tests/conftest.py` (autouse guard, самопроверка guard, fake проходит production seams) | Покрыт |
| EC-18 | `test_api_logs_and_metrics.py` (латентность по fake clock, backoff и tool отдельно, `ttft_reason=non_streaming`, часы монотонны) | Покрыт |

Не подтверждено и не заявляется: живые capabilities провайдеров, польза моделей, фактическая латентность и p50/p95, работа strict-схем у конкретных моделей, поведение транспорта против настоящих серверов.
