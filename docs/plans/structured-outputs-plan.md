# План Structured Outputs. Безопасные API-адаптеры

Это план реализации [Structured Outputs](../structured-outputs-spec.md) на ветке `feature/structured-outputs` от локальной `main`. Чек-лист находится в [structured-outputs-todo.md](structured-outputs-todo.md). Формат и расположение повторяют [план E5](e5-plan.md). Каждая задача оформлена отдельным файлом по [tasks/template.md](../../tasks/template.md). Задачи ещё не выполнены.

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
- `ReviewReply` и аргументы инструментов описываются Pydantic v2 в infrastructure. Domain сохраняет stdlib-only границу и существующие бизнес-инварианты. Два явных преобразования адаптируют схему к subset каждого провайдера.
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

Реализация задач пока отсутствует. При подготовке исходного черновика на этой ветке `make check` завершился с exit 0, 1451 passed и 1 skipped. Покрытие `application/graph.py` по строкам и ветвям составило 100%, Ruff, import contracts, Bandit и log-confidentiality прошли. Этот baseline относится к существующему коду, новые API-контракты будут проверены задачами реализации.
