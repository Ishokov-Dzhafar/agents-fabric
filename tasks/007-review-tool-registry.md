# 007: Защитить реестр инструментов чтения

- **Type:** Story
- **Blocked by:** [003](003-structured-capability.md)
- **Spec:** [Structured Outputs](../docs/structured-outputs-spec.md)

## Behavior

Фиксированный реестр list_project_files/read_project_file проверяет аргументы и права до чтения. Ограниченный вывод сохраняет валидный JSON и гарантирует pagination progress.

## Edge cases

EC-09, EC-10, EC-11

## Acceptance criteria

- Handlers зарегистрированы явно, strict Pydantic args запрещают unknown fields и coercion. Root/allowlist выдаёт trusted orchestrator. Shell и dynamic execution отсутствуют.
- Traversal, secrets включая .env.*, symlinks и replacement race, special files, absolute/NUL paths и выход из allowlist отклоняются до чтения или listing.
- Unicode offset внутри codepoint invalid, length ≥4 и next_offset обеспечивают progress. 4096-byte args, 16384-byte serialized result и 65536-byte total проверяются после serialization с целым UTF-8/JSON envelope.
