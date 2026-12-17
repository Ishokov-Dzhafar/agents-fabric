# RR-13c. `retrieval explain` для API-профиля

**Тип — код.** Зависит от RR-13b.

## Цель

API-профиль Reviewer выполняет `explain` так же, как `review`, с теми же двумя читающими инструментами.

## Читать

`infrastructure/llm/api_reviewer.py`, `api_roles.py`, `role_tools.py` (`toolset`, `dispatch`, ветка `context.api`), `operation.py` (`run_operation`, `parse_review_reply`), `review_reply.py`.

## Менять

Эти пять файлов и `commands.py`; новый `tests/test_retrieval_explain_api.py`.

## Контракт

- `run_operation(..., parse=parse_review_reply)` — новый параметр вместо зашитого вызова. Результат `parse` имеет метод `to_output()`. Ошибка формата по-прежнему `ReviewReplyError`.
- `review_reply.py`: `EXPLAIN_REPLY_SCHEMA` (JSON Schema формата из RR-13a, `additionalProperties: false`) и `parse_explain_reply(raw)` (тот же лимит `MAX_PAYLOAD_BYTES`, проверка через `replies.check("reviewer","explain",…)`, сообщения ошибок без текста ответа).
- `api_roles.toolset` и `role_tools` в API-ветке допускают ровно `("reviewer","review")` и `("reviewer","explain")`.
- Allowlist для explain: `{chunk["path"] for chunk in context["retrieval"]["chunks"]}`, отфильтрованный `is_safe_path`.
- `ApiReviewerAgent.run_agent` выбирает схему и `parse` по стадии. Для `review` поведение не меняется.
- Убрать отказ `api_not_supported` из `commands.py`.

## Тесты (`tests/fake_llm.py`)

1. `explain` через API возвращает словарь формата RR-13a.
2. Читается только файл из чанков; другой файл → `forbidden_path`.
3. Другие пары роль/стадия по-прежнему отклоняются.
4. Ответ формата review на explain → ошибка формата, и наоборот.
5. Все прежние тесты API зелёные.

## Проверка

```bash
venv/bin/pytest tests/test_retrieval_explain_api.py tests/test_api_reviewer.py tests/test_api_roles.py tests/test_llm_operation.py
make check
```
