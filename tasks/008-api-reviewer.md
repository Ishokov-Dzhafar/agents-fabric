# 008: Подключить API tool loop Reviewer

- **Type:** Story
- **Blocked by:** [006](006-bounded-llm-retries.md), [007](007-review-tool-registry.md), внешние [E5 4–12, 29 и применимые ограничения 30](../docs/plans/e5-plan.md#зависимости), E5 22 при выборе role-eval пути
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

ApiReviewerAgent проверяется через выбранный профиль и self-test из E5 12 с существующим AgentPort. Два read-only tools доступны через общий API loop E5, результат возвращается после полной проверки.

## Edge cases

EC-12, EC-13, EC-14

## Acceptance criteria

- Профиль E5 выбирает OpenAI либо Claude API для квалификационного reviewer/review без смешения провайдеров по ролям. Общие checkpoint, resume/retry, policy и механизм допуска E5 переиспользуются. Неподдержанный role/stage отвергается до network, обычный полный запуск ожидает поддержки нужных ролей и квалификации.
- Общий API loop E5 соблюдает 6 tool batches и 12 calls на всю операцию. Седьмой batch и batch сверх остатка calls целиком отклоняются до handlers. Invalid requests расходуют slots. Вызовы последовательны, duplicate ID с разными args terminal, одинаковый ID использует cached result.
- API messages переиспользуют infrastructure.llm.context в порядке global AGENTS → project AGENTS → reviewer prompt → stage context/diff, включая spec/task/changed_files и bounded diff. Интеграционный тест проверяет порядок и сохранность данных. Fake transcript вызывает оба tools, возвращает results по call IDs и формирует valid Reviewer verdict через production pipeline. Transport retry повторяет messages без повторного dispatch. Основная spec/ADR/workflow обновлены согласованно с расширением профилей E5.
