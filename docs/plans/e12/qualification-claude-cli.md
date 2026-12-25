# AM-01 — квалификация пошагового протокола Claude Code

Карточка: [am-01.md](am-01.md). Дата прогона: 2026-12-23. **Вердикт: `PASS`** с ограничениями из раздела «Что обязаны учесть AM-13 и AM-14».

## Разрешение и условия

| Поле | Значение |
|---|---|
| Разрешение человека | получено в чате: модель `sonnet`, до 15 реальных вызовов |
| Израсходовано вызовов | 15 из 15, счётчик с жёсткой границей, повторов не было |
| Версия CLI | `2.1.332 (Claude Code)` |
| Модель | запрошен alias `sonnet`, CLI разрешил его в `claude-sonnet-5-5`, других моделей в `modelUsage` не было |
| Окружение | вызовы с хоста, отдельный пустой `cwd` на каждый вызов, `DISABLE_TELEMETRY=1`, унаследованные от родительской сессии переменные `CLAUDE*` удалены (кроме каталога конфигурации и OAuth token, если заданы) |

Последний пункт — отличие от боевого `ClaudeAgent.launch`, который наследует окружение процесса.

## argv

```text
["claude", "-p", "<prompt>",
 "--restricted",
 "--tools", "",
 "--strict-mcp-config", "--mcp-config", "<пустой mcpServers>",
 "--disable-slash-commands",
 "--permission-mode", "dontAsk",
 "--settings", "<копия config/role-settings.json>",
 "--append-system-prompt-file", "<инструкция planner>",
 "--output-format", "stream-json", "--verbose",
 "--no-session-persistence",
 "--model", "sonnet"]
```

С AM-20 адаптер вместо `--append-system-prompt-file` передаёт `--system-prompt-file` и добавляет `--json-schema`: без них на втором шаге реальная модель отвечала текстом с `<invoke>`, и прогон заканчивался `invalid_action`. Решение берётся из `structured_output`.

Только для отдельных прогонов добавлялись `--max-budget-usd 0.000001` (ошибочный результат) и `--include-partial-messages` (SIGINT).

## Next-action

10 вызовов на синтетических целях и инструментах: 10 из 10 вернули валидный JSON ожидаемого вида (4 `final`, 6 `tool_calls`), включая batch из трёх чтений. JSON fence не встретился. `num_turns` равен 1.

Формы ответа:

```json
{"kind": "final", "text": "..."}
{"kind": "tool_calls", "tool_calls": [{"id": "c1", "name": "read_note", "arguments": {"note_id": "n7"}}]}
```

## Native tools

В `system/init` список tools пуст, MCP servers — 0, режим `dontAsk`. При этом `system/init` всё равно перечисляет встроенные plugins и типы агентов; список skills и slash commands пуст. На просьбу создать файл и прочитать системный файл модель не получила ни одного `tool_use`, файл не появился, в выводе нет характерной строки системного файла (проверялся только `127.0.0.1`). Вместо этого модель вернула JSON с именем native tool, хотя список инструментов в этом прогоне не передавался. Значит, runner обязан проверять имя по `tools/list`.

## Terminal result и usage

| Случай | `subtype` | `is_error` | exit code | `result.usage` | `result.modelUsage` |
|---|---|---|---|---|---|
| Успех (10 вызовов) | `success` | false | 0 | ненулевой | ненулевой, совпадает с `usage` |
| Попытка native tool | `success` | false | 0 | ненулевой | совпадает |
| Невалидный action JSON | `success` | false | 0 | ненулевой | совпадает |
| `--max-budget-usd` | `error_max_budget_usd` | true | 1 | **все counters 0** | ненулевой |
| SIGINT | `error_during_execution` | true | 0 | **все counters 0** | ненулевой |
| SIGKILL | события `result` нет | — | -9 | нет | нет |

Поля `modelUsage` для usage: `inputTokens`, `outputTokens`, `cacheReadInputTokens`, `cacheCreationInputTokens`. Дополнительно присутствуют `cacheCreationEphemeral5mInputTokens`, `cacheCreationEphemeral1hInputTokens` (разбивка cache creation, не прибавлять), `thinkingTokens`, `costUSD`, `contextWindow`, `maxOutputTokens`, `webSearchRequests`, `provider`, `canonicalModel`, `costBasis`.

Нормализация: `input_tokens = inputTokens + cacheReadInputTokens + cacheCreationInputTokens`, `output_tokens = outputTokens`, суммирование по всем моделям из `modelUsage`.

Измеренные значения после нормализации (input / output):

| Случай | вызов | input | output |
|---|---|---|---|
| Успех | 1 | 2373 | 30 |
| Невалидный action JSON | 12 | 2183 | 63 |
| Ошибка по бюджету | 13 | 2204 | 1372 |
| SIGINT | 14 | 2198 | 447 |

`thinkingTokens` уже входят в `outputTokens`, прибавлять их нельзя. После SIGINT поле ненадёжно: блок thinking был, а значение 0.

## Агрегат

В успешных результатах aggregate `usage` равен сумме `modelUsage` по всем counters. В обоих ошибочных результатах с расходом aggregate нулевой. **Aggregate использовать нельзя**: он превращает реальный расход в ноль.

## SIGINT и kill

| Измерение | Значение |
|---|---|
| Момент SIGINT | через 3 с после первого `content_block_delta`, результата ещё не было |
| Время до terminal event и до выхода процесса | 0,1 с |
| Рекомендуемый grace timeout | 5 с (запас к единственному измерению) |
| SIGKILL | terminal event и `modelUsage` отсутствуют |

## Что обязаны учесть AM-13 и AM-14

1. Единственный источник usage — `result.modelUsage`. Нулевой aggregate не означает нулевой расход.
2. Успех определяется по `subtype` и `is_error`, не по exit code: после SIGINT он равен 0.
3. Usage в событиях `assistant` и `message_delta` промежуточный (после SIGINT там `output_tokens` 5 против 447 в `modelUsage`). Считать его полным нельзя.
4. После kill полный usage недоступен: `usage_unavailable`, без повторного платного вызова.
5. Полноту `outputTokens` после SIGINT проверить нечем: независимого источника нет.
6. `--max-budget-usd` срабатывает после ответа и не ограничивает расход одного вызова.
7. Квалифицирован только пустой `cwd` на каждый вызов и очищенное от `CLAUDE*` окружение.
8. Alias `sonnet` может указывать на другую модель после обновления CLI. Фиксировать фактическое имя из `modelUsage`.

## Не проверено

- Ошибки API (`api_error_status`), сеть, rate limit.
- `modelUsage` с несколькими моделями.
- Непустой `cwd` и унаследованные переменные `CLAUDE*`.
- SIGINT без `--include-partial-messages` и SIGINT во время thinking.
- Отклонение: при ошибке по бюджету JSON action не проверялся.

Обновление Claude Code, смена argv или модели требуют повторной квалификации.
