# RR-13a. Стадия `reviewer/explain`: права и формат ответа

**Тип — код.** Зависит от RR-02b.

## Цель

У Reviewer появляется вторая стадия `explain` со своим форматом ответа и только читающими инструментами. Стадия `review` не меняется.

## Читать

`domain/replies.py`, `infrastructure/llm/role_tools.py` (`READS`, `WRITES`, `toolset`, `dispatch`), `infrastructure/logs.py` (`ENUMS`). Затем `grep -rn '"review"' infrastructure orchestrator application domain` — проверить, где пара `reviewer/review` зашита отдельно.

## Менять

`domain/replies.py`, `role_tools.py` (только `READS`), `logs.py` (только `ENUMS["stage"]`); новый `tests/test_retrieval_explain_reply.py`.

## Контракт

- `formats(feature)[("reviewer", "explain")]` — три ключа:
  - `summary`: строка;
  - `observations`: список объектов ровно `{"text": str, "chunk_ids": [str, ...]}`, `text` непустой, `chunk_ids` непустой;
  - `hypotheses`: такие же объекты, `chunk_ids` может быть пустым.
  Не больше 20 объектов в списке. Описания ключей — по-английски, в стиле соседних, со словами «chunk_id values from retrieval.chunks only».
- `domain/replies.py`, функция `check`: последнее правило сейчас `if role == "reviewer" and bool(reply["blocking"]) != ...` и на `explain` бросает `KeyError`. Заменить условие `role == "reviewer"` на `(role, stage) == ("reviewer", "review")`.
- `READS[("reviewer", "explain")] = _everything`. В `WRITES` не добавлять.
- `"explain"` в `ENUMS["stage"]`.
- `claude.py`, `codex.py`, `role_tools_mcp.py`, `graph.py`, `agents/reviewer.md` не менять.

## Тесты

1. `replies.check("reviewer","explain", {"summary":"s","observations":[{"text":"t","chunk_ids":["a"]}],"hypotheses":[{"text":"h","chunk_ids":[]}]}, "f")` возвращает `[]`.
2. `ReplyError`: нет `hypotheses`; лишний ключ `verdict`; `observations` с пустым `chunk_ids`; пустой `text`; лишний ключ в объекте; 21 объект.
3. `role_tools.toolset("reviewer","explain", ToolContext(root=tmp_path))` — только читающие инструменты, те же имена, что у `("reviewer","review")`.
4. `dispatch` записи для `reviewer/explain` → `{"ok": False, "error": {"code": "unknown_tool"}, ...}`.

5. `replies.check("reviewer","review", …)` по-прежнему отклоняет `verdict="approve"` с непустым `blocking`.

## Проверка

```bash
venv/bin/pytest tests/test_retrieval_explain_reply.py tests/test_role_tools.py tests/test_review_reply.py
make check
```

Если существующий тест перечисляет все пары роль/стадия и падает из-за новой — остановись и спроси.
