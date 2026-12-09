# 006: Ограничить запросы общим бюджетом

- **Type:** Story
- **Blocked by:** [004](004-openai-adapter.md), [005](005-anthropic-adapter.md)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

API retries, tools и corrective generation расширяют единый operation budget API loop E5 с детерминированными часами. На невалидный final разрешена одна попытка исправления без tools.

## Edge cases

EC-06, EC-07, EC-08, EC-15

## Acceptance criteria

- 120-second deadline, request timeout ≤30 секунд, ≤10 HTTP attempts, ≤2 transient retries и ≤1 repair соблюдаются совместно. SDK hidden retries отключены либо учитываются в том же счётчике.
- Connection/timeout/408/429/5xx используют bounded backoff и Retry-After. Auth/permission/invalid request/refusal/incomplete terminal. Repair отключает tools, повторная validation error terminal, usage всех known responses суммируется.
- Операция не начинает request/sleep/tool после deadline. Response reader останавливает wire output >1 MiB, final candidate ограничен 65536 байт. HTTP/tool cleanup не оставляет работу в фоне. Fake clock/sleep/jitter проверяют точные budgets.
