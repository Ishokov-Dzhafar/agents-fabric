# 005: Реализовать Anthropic driver

- **Type:** Story
- **Blocked by:** [003](003-structured-capability.md)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

Anthropic Messages driver преобразует общий контракт в native JSON output и client tool use. Вызывающий код получает те же normalized outcomes, что у OpenAI.

## Edge cases

EC-04, EC-05 для Claude

## Acceptance criteria

- Request использует output_config.format json_schema и tools strict/input_schema. Schema subset адаптирован без ослабления runtime Pydantic/domain checks, enum casing не приводится автоматически.
- stop_reason refusal terminal до candidate, end_turn допускает final после validation, tool_use отдаёт calls. max_tokens/context overflow и неподдержанные pause/sequence/unknown reasons terminal. tool_result содержит правильный tool_use_id и следует соответствующему assistant content.
- Synthetic Claude wire fixtures через mock HTTP проходят тот же conformance suite, включая text+tool_use, refusal HTTP200, malformed envelope и timeout/error translation. Driver принимает общий budget и не имеет скрытого цикла retries.
