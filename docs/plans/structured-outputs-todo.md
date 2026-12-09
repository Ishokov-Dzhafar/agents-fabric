# Structured Outputs. Чек-лист

Подробности, решения, зависимости и общая готовность находятся в [structured-outputs-plan.md](structured-outputs-plan.md). Контракты и EC описаны в [спецификации](../structured-outputs-spec.md). Отдельные задачи используют [tasks/template.md](../../tasks/template.md). Задачи ещё не выполнены, предложенные scope/endpoints/budgets ожидают согласования.

Для каждой задачи обязательны общая готовность из плана и `make check`. Изменение поведения начинается с падающего теста в `tests/`. Установка зависимостей, изменение окружения, реальные API-вызовы и push требуют отдельного разрешения.

## Внешняя готовность E5

- [ ] Приняты общие контракты, профиль, контекст, usage и механизм допуска из [задач E5 4–12](e5-plan.md#этап-1-выбор-и-сохранение-провайдера)
- [ ] Готов общий API tool loop из [задачи E5 29](e5-plan.md#отдельная-приоритетная-группа-gemini-api-free-tier)
- [ ] Для 008 доступны применимые ограничения API-ролей из задачи E5 30
- [ ] При выборе role-eval пути готов общий runner E5 22, обязательная offline-интеграция использует self-test из E5 12

E5 ведётся другим агентом. До принятия основы доступны дизайн, синтетические wire fixtures и изолированные проверки. Реализация 003 зависит от внешней готовности, полное закрытие E5 в этот blocker не входит.

## Этап 0. Общий контракт

- [ ] [003. Определить общий LLM контракт](../../tasks/003-structured-capability.md) (M)
- [ ] Контрольная точка A. Основа E5 принята, scope и технические предложения согласованы, schema/domain parity и совместимость старых checkpoints проверены

## Этап 1. Провайдеры и безопасные инструменты

- [ ] [004. Реализовать OpenAI driver](../../tasks/004-openai-adapter.md) (M)
- [ ] [005. Реализовать Anthropic driver](../../tasks/005-anthropic-adapter.md) (M)
- [ ] [007. Защитить реестр инструментов чтения](../../tasks/007-review-tool-registry.md) (M)
- [ ] Контрольная точка B. Оба драйвера проходят conformance suite, tool registry проверен на unsafe paths, аргументы и ограничение вывода

## Этап 2. Ограниченный production pipeline

- [ ] [006. Ограничить запросы общим бюджетом](../../tasks/006-bounded-llm-retries.md) (M)
- [ ] [008. Подключить API tool loop Reviewer](../../tasks/008-api-reviewer.md) (M)
- [ ] Контрольная точка C. Оба API-провайдера проходят Reviewer-квалификацию через профиль и bounded loop E5, retry не дублирует dispatch

## Этап 3. Offline приёмка

- [ ] [009. Проверить полный offline pipeline в CI](../../tasks/009-offline-llm-ci.md) (M)
- [ ] [010. Согласовать документацию API контракта](../../tasks/010-structured-docs.md) (M)
- [ ] Контрольная точка D. Все восемь задач проверены, человек принял итоговый diff и определил допуск к live проверкам

## Итоговые проверки

- [ ] Строгая схема, бизнес-инварианты и все EC-01–EC-18 покрыты тестами
- [ ] OpenAI и Claude проходят общий conformance suite и интеграцию с выбранным профилем E5
- [ ] Контекст, usage, checkpoint, resume/retry и API tool loop переиспользуют E5, профиль един для запуска
- [ ] Оба безопасных инструмента проверены на аргументы, allowlist, symlink race и valid bounded JSON
- [ ] Deadline, request timeout, retry/repair/round/call/output budgets соблюдаются совместно
- [ ] Latency измеряется монотонно, TTFT указан как неизвестный для non-streaming
- [ ] Полный `make check` проходит без реального API-ключа и Claude login, guards блокируют неожиданный live transport
- [ ] `make mutation-llm` после изменений LLM-кода или его тестов
- [ ] `make mutation` после изменений графа или его тестов, line/branch coverage графа 100%
- [ ] `make context-refresh SKILL_DIR=…` после изменений кода
- [ ] `make context-verify SKILL_DIR=…`
- [ ] Спецификация, ADR, правила, workflow, affected prompts и настройки согласованы в каждом runtime change
- [ ] Зависимости добавлены только после provenance-проверки и отдельного approval
- [ ] Реальные provider/model smoke и latency measurements имеют отдельное разрешение на вызовы и расход
- [ ] E5 сохраняет собственные решения, задачи и ограничения
