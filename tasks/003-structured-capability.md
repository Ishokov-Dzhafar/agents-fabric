# 003: Определить общий LLM контракт

- **Type:** Story
- **Blocked by:** внешняя основа [E5, задачи 4–12 и 29](../docs/plans/e5-plan.md#зависимости)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

Принятый контракт E5 расширяется строгим ReviewReply и нормализованным LLMAdapter для OpenAI и Claude. Драйверы используют единые профиль, контекст, usage и API tool loop E5 внутри infrastructure.

## Edge cases

EC-01, EC-02, EC-03

## Acceptance criteria

- ReviewReply имеет четыре обязательных поля, strict types и extra forbidden. Verdict согласован с blocking через переиспользованный domain validator. JSON Schema, prompt и domain rules имеют parity tests. Старые AgentResult callers/checkpoints совместимы.
- Общая основа E5 4–12 и 29 принята. Её профиль, policy checks, checkpoint и реестр/DI переиспользуются для новых драйверов, провайдер един для запуска. Новый provider добавляется драйвером и регистрацией без изменения domain/graph.
- LLMAdapter расширяет общий API-контракт E5 и задаёт normalized messages/tool calls/final/refusal/incomplete, usage и deadlines. Общие conformance assertions и сценарии создаются здесь для повторного использования обоими drivers. До добавления Pydantic/SDK проверены точные имена, maintainers и release history и получено отдельное approval. API keys доступны только transport adapter.
