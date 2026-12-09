# 010: Согласовать документацию API контракта

- **Type:** Story
- **Blocked by:** [009](009-offline-llm-ci.md)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

Итоговая сверка подтверждает, что каждый runtime change уже синхронно обновил нормативные документы. Навигация и generated context отражают итоговый API Reviewer.

## Edge cases

Все EC-01–EC-18 через итоговую traceability-проверку

## Acceptance criteria

- Сверка подтверждает согласованность обновлённых в runtime tickets основной specification, ADR 0001, factory rules/workflow, architecture, LLM README и affected prompts/settings. Backend, оба provider drivers, configured model и бюджеты имеют явное решение.
- Каждый EC связан с проходящим тестом и задачей. Todo отмечает закрытые задачи после реализации, проверок и принятия человеком. Offline baseline и отдельно одобренный live API measurement различимы.
- Generated signatures и affected prose обновлены, context-refresh/context-verify проходят. Итоговый make check и требуемые mutation gates проходят. Непроверенные live capabilities не объявлены подтверждёнными.
