# 009: Проверить полный offline pipeline в CI

- **Type:** Story
- **Blocked by:** [008](008-api-reviewer.md)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

Детерминированный FakeLLMAdapter проходит production validation, retries и tool dispatcher через нормальный entrypoint. Полный CI доказывает независимость от модели и проверяет безопасную latency telemetry.

## Edge cases

EC-16, EC-17, EC-18

## Acceptance criteria

- Fake transport возвращает synthetic normalized responses/errors, mock HTTP проверяет отдельные OpenAI и Anthropic mappings одним parametrized conformance suite. Новый provider должен пройти этот же suite. Fake clock/sleep/jitter проверяют budgets. End-to-end cases идут через self-test entrypoint из E5 12 → выбранный профиль → LocalPorts/AgentPort → общий API loop → ApiReviewerAgent, validation не подменяется.
- Полный make check проходит без API key и OAuth login. После dependency setup guards блокируют real claude, чтение model credential stores и исходящий model/network transport. Неожиданный вызов проваливает тест, guard сам проверен. Git и controlled subprocess fixtures работают.
- Latency request/operation рассчитана монотонно, TTFT=null с non_streaming reason. Logs allowlist принимает только closed values и numeric metrics. Sentinel payload/path/fake key отсутствует на всех ошибочных ветках и в checkpoint metadata.
