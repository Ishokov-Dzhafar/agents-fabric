# Structured Outputs. Чек-лист

Подробности, решения, зависимости и общая готовность находятся в [structured-outputs-plan.md](structured-outputs-plan.md). Контракты и EC описаны в [спецификации](../structured-outputs-spec.md). Отдельные задачи используют [tasks/template.md](../../tasks/template.md). Задачи 003–010 выполнены offline на ветке `feature/structured-outputs-impl`, итоги и traceability EC — в [плане](structured-outputs-plan.md#результаты-выполнения). Пункты, требующие человека (Pydantic/SDK, live API, push, принятие diff), остаются открытыми.

Для каждой задачи обязательны общая готовность из плана и `make check`. Изменение поведения начинается с падающего теста в `tests/`. Установка зависимостей, изменение окружения, реальные API-вызовы и push требуют отдельного разрешения.

## Внешняя готовность E5

- [x] Приняты общие контракты, профиль, контекст, usage и механизм допуска из [задач E5 4–12](e5-plan.md#этап-1-выбор-и-сохранение-провайдера) (в репозитории есть 4–9, 10, 11; 12 — допуск подключён только для API-профилей, для CLI-профилей нет)
- [x] Готов общий API tool loop из [задачи E5 29](e5-plan.md#отдельная-приоритетная-группа-gemini-api-free-tier) (`infrastructure/llm/operation.py`, без отдельного `tool_loop.py`; инструмент записи не покрыт)
- [x] Для 008 доступны применимые ограничения API-ролей из задачи E5 30 (сужено до reviewer/review, `api_roles.py`)
- [x] Готов общий runner E5 22 (`scripts/role_evals.py`, API-профиль запускает только сценарии Reviewer), обязательная offline-интеграция использует self-test из E5 12

E5 ведётся другим агентом. До принятия основы доступны дизайн, синтетические wire fixtures и изолированные проверки. Реализация 003 зависит от внешней готовности, полное закрытие E5 в этот blocker не входит.

## Этап 0. Общий контракт

- [x] [003. Определить общий LLM контракт](../../tasks/003-structured-capability.md) (M)
- [ ] Контрольная точка A. Технически выполнена: schema/domain parity проверена, настоящий старый SQLite-checkpoint читается через CLI (`test_structured_acceptance.py`). Остаётся человеку: принять основу E5, согласовать scope, endpoints и бюджеты

## Этап 1. Провайдеры и безопасные инструменты

- [x] [004. Реализовать OpenAI driver](../../tasks/004-openai-adapter.md) (M)
- [x] [005. Реализовать Anthropic driver](../../tasks/005-anthropic-adapter.md) (M)
- [x] [007. Защитить реестр инструментов чтения](../../tasks/007-review-tool-registry.md) (M)
- [x] Контрольная точка B. Оба драйвера проходят conformance suite на подменах HTTP (не вживую), tool registry проверен на unsafe paths, аргументы и ограничение вывода; гонка проверка/открытие закрыта `O_NOFOLLOW` и проверена подменой перед `os.open` (`test_review_tools_race.py`)

## Этап 2. Ограниченный production pipeline

- [x] [006. Ограничить запросы общим бюджетом](../../tasks/006-bounded-llm-retries.md) (M)
- [x] [008. Подключить API tool loop Reviewer](../../tasks/008-api-reviewer.md) (M)
- [x] Контрольная точка C. Оба API-провайдера проходят fake Reviewer transcript через профиль, допуск и `operation.py`, retry не дублирует dispatch. Единый сценарий от CLI self-test через допуск до вердикта с обоими tools — `test_api_qualification_flow.py`

## Этап 3. Offline приёмка

- [x] [009. Проверить полный offline pipeline в CI](../../tasks/009-offline-llm-ci.md) (M)
- [x] [010. Согласовать документацию API контракта](../../tasks/010-structured-docs.md) (M)
- [ ] Контрольная точка D. Все восемь задач проверены offline. Открыто: человек принимает итоговый diff и определяет допуск к live проверкам

## Итоговые проверки

- [x] Строгая схема, бизнес-инварианты и все EC-01–EC-18 покрыты тестами (см. traceability в плане; EC-15 — на loopback, включая TLS)
- [x] OpenAI и Claude проходят общий conformance suite и интеграцию с выбранным профилем E5 (на подменах)
- [x] Контекст, usage, checkpoint, resume/retry и API tool loop переиспользуют E5, профиль един для запуска
- [x] Оба безопасных инструмента проверены на аргументы, allowlist, symlink и valid bounded JSON, гонка подмены между проверкой и открытием проверена тестом
- [x] Deadline, request timeout, retry/repair/round/call/output budgets соблюдаются совместно
- [x] Latency измеряется монотонно, TTFT указан как неизвестный для non-streaming
- [x] Полный `make check` проходит без реального API-ключа и Claude login, guards блокируют неожиданный live transport (3583 passed, 1 skipped)
- [x] `make mutation-llm` после изменений LLM-кода или его тестов (86,9%)
- [x] `make mutation` после изменений графа или его тестов, line/branch coverage графа 100% (граф не менялся, mutation не требовался, покрытие 100%)
- [x] `make context-refresh SKILL_DIR=…` после изменений кода
- [x] `make context-verify SKILL_DIR=…`
- [ ] Спецификация, ADR, правила, workflow, affected prompts и настройки согласованы в каждом runtime change. Правки `dark-factory-design.md` и ADR 0001 из [structured-outputs-spec-edits.md](structured-outputs-spec-edits.md) применены коммитом `4d03086`, итоговая приёмка согласованности остаётся открытой
- [ ] Зависимости добавлены только после provenance-проверки и отдельного approval (Pydantic и SDK не добавлены, реализация на stdlib; решение о добавлении за человеком)
- [ ] Реальные provider/model smoke и latency measurements имеют отдельное разрешение на вызовы и расход (не выполнялись, разрешения нет)
- [ ] E5 сохраняет собственные решения, задачи и ограничения
