# 004: Реализовать OpenAI driver

- **Type:** Story
- **Blocked by:** [003](003-structured-capability.md)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

OpenAI Chat Completions driver преобразует общий контракт в native structured schema и function calling, затем нормализует ответ для общего tool loop.

## Edge cases

EC-04, EC-05 для OpenAI

## Acceptance criteria

- Request использует response_format json_schema strict и strict function tools с required fields/additionalProperties false. Provider/model capabilities проверены, API key из окружения не попадает в messages/logs/checkpoint.
- message.refusal имеет приоритет над content. finish_reason stop допускает final после validation, tool_calls выдаёт нормализованные calls, length/content_filter/unknown/deprecated reasons terminal по спецификации. Result messages связаны tool_call_id.
- Synthetic OpenAI wire fixtures через mock HTTP проходят общий provider conformance suite, включая malformed envelope, one-choice contract, strict schema serialization и typed errors. Driver принимает общий timeout/attempt budget, скрытые retries отключены.
