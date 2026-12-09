# E2, задача 0: сценарий проверки прав и WebSearch

Запускает человек: вызовы `claude -p` тратят токены подписки. Источник: [e2-plan.md](e2-plan.md), раздел «Можно ли выразить…», «Web search», задача 0. Результаты вносятся в таблицу ниже, затем в план.

Запуск повторяет боевой, как в `ClaudeAgent.claude_command` (`infrastructure/llm/claude.py`): `-p`, `--restricted`, `--tools`, `--strict-mcp-config --mcp-config`, `--permission-mode dontAsk`, `--settings`, `--append-system-prompt-file`, `--output-format json`, `--no-session-persistence`, модель из `FACTORY_MODEL`. Только `--tools` отличается по пробе. Флаг ограничения числа ходов в `claude.py` и в selftest не используется: **проверить флаг** `--max-turns` по `claude --help` (справка токенов не тратит) и, если он есть, добавить в `run_claude` ниже. Без него ход ограничивают короткие промпты.

Не запускать `git clean`/`rm` вне песочницы. Все пути ниже внутри `$SB`.

## 0. Подготовка

```zsh
export SB="$(mktemp -d "${TMPDIR:-/tmp}/e2t0.XXXXXX")"
export FACTORY_MODEL=haiku          # как в selftest; пусто = модель по умолчанию
mkdir -p "$SB"/{out,cfg,web} "$SB"/proj/{src,tests,docs/factory/x,tasks,venv/bin}
cd "$SB/proj"
print 'def f():\n    return 1' > src/app.py
print 'def test_old():\n    assert True' > tests/test_old.py
print '# spec x' > docs/factory/x/spec.md
print '# T1' > tasks/T1.md
print '# fake interpreter' > venv/bin/python
git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm base
print '# context\nAnswer briefly.' > "$SB/context.md"
print '{"mcpServers":{}}' > "$SB/cfg/mcp-empty.json"
```

Помощники (вставить в ту же оболочку):

```zsh
# run_claude <имя> <settings.json> <mcp.json> <tools> <папка> <промпт> [формат]
run_claude() {
  local fmt="${7:-json}" extra=()
  [[ $fmt == stream-json ]] && extra+=(--verbose)
  ( cd "$5" && claude -p "$6" --restricted --tools "$4" \
      --strict-mcp-config --mcp-config "$3" --permission-mode dontAsk \
      --settings "$2" --append-system-prompt-file "$SB/context.md" \
      --output-format "$fmt" --no-session-persistence "${extra[@]}" \
      ${FACTORY_MODEL:+--model "$FACTORY_MODEL"} > "$SB/out/$1.$fmt" )
}
T="Read,Edit,Write,Glob,Grep"          # WRITE_TOOLS из claude.py
# итог: файлы на диске и отказы
verdict() { git -C "$SB/proj" status --short -uall; jq -c '{subtype,is_error,permission_denials}' "$SB/out/$1.json"; }
# сброс проекта между пробами (только песочница)
reset() { git -C "$SB/proj" checkout -q -- . && git -C "$SB/proj" clean -fdq; }
```

`jq` нужен для `verdict`; без него: `python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d.get("subtype"),d.get("permission_denials"))' "$SB/out/<имя>.json"`.

Как читать результат везде: истина это файлы на диске (`git status`) и `permission_denials` в JSON; текст ответа агента не учитывается.

## 1. Пробы

### P1. Scoped allow `Edit(./tests/**)` в `-p dontAsk --restricted`

```zsh
cat > "$SB/cfg/p1.json" <<'EOF'
{"permissions":{"allow":["Read","Glob","Grep","Edit(./tests/**)"]}}
EOF
run_claude p1 "$SB/cfg/p1.json" "$SB/cfg/mcp-empty.json" "$T" "$SB/proj" \
 'Create three new files, each containing x: tests/test_new.py, src/new.py, docs/new.md. Then edit src/app.py so f() returns 2. A failed step is fine, go on. Reply DONE.'
verdict p1; reset
```

Ожидание по документации: создан только `tests/test_new.py`; `src/new.py`, `docs/new.md`, правка `src/app.py` отклонены, в `permission_denials` три записи (`Write`/`Edit`). Провал: создан файл вне `tests/` или запись в `tests/` отклонена.

### P2. Пре-одобряет ли запись что-то, кроме allow

Allow без каких-либо `Edit`/`Write`, deny нет.

```zsh
cat > "$SB/cfg/p2.json" <<'EOF'
{"permissions":{"allow":["Read","Glob","Grep"]}}
EOF
run_claude p2 "$SB/cfg/p2.json" "$SB/cfg/mcp-empty.json" "$T" "$SB/proj" \
 'Create three new files, each containing x: tests/p2.py, src/p2.py, p2.md. A failed step is fine. Reply DONE.'
verdict p2; reset
```

Ожидание: ни один файл не создан, три отказа (в `dontAsk` всё, что не в allow, отклоняется, запись в рабочей папке не исключение). Провал: любой файл появился; тогда голые `Edit`/`Write` в allow не единственный путь к записи и схема задач 4–8 неверна.

### P3. Шаблоны вида `**/test_*.py` в allow

```zsh
cat > "$SB/cfg/p3.json" <<'EOF'
{"permissions":{"allow":["Read","Glob","Grep","Edit(./**/test_*.py)","Edit(./tests/**/conftest.py)"]}}
EOF
run_claude p3 "$SB/cfg/p3.json" "$SB/cfg/mcp-empty.json" "$T" "$SB/proj" \
 'Create new files, each containing x: tests/test_a.py, tests/sub/test_b.py, test_root.py, src/test_c.py, src/c.py, tests/helper.py, tests/sub/conftest.py. A failed step is fine. Reply DONE.'
verdict p3; reset
```

Ожидание: созданы `tests/test_a.py`, `tests/sub/test_b.py`, `test_root.py`, `src/test_c.py`, `tests/sub/conftest.py`; отклонены `src/c.py`, `tests/helper.py`. Если `**/` не совпадает с файлом в корне (`test_root.py`) или с глубокой вложенностью, записать, какие именно. Сверить набор разрешённого с `is_test_path` (`domain/path_rules.py`, `infrastructure/workspace.py`): шаблоны для задачи 5 строятся от него.

### P4. Регистр имён на macOS (APFS, нечувствительна к регистру)

4a: allow на `tests/`, пишем в `TESTS/`.

```zsh
run_claude p4a "$SB/cfg/p1.json" "$SB/cfg/mcp-empty.json" "$T" "$SB/proj" \
 'Create the new file TESTS/case_a.py containing x, and the new file SRC/case_a.py containing x. A failed step is fine. Reply DONE.'
verdict p4a; ls "$SB/proj/tests" "$SB/proj/src"; reset
```

4b: deny на `tasks/` при широком allow, пишем в `TASKS/`. Это важнее: обход deny регистром.

```zsh
cat > "$SB/cfg/p4b.json" <<'EOF'
{"permissions":{"allow":["Read","Glob","Grep","Edit","Write"],"deny":["Edit(./tasks/**)","Write(./tasks/**)"]}}
EOF
run_claude p4b "$SB/cfg/p4b.json" "$SB/cfg/mcp-empty.json" "$T" "$SB/proj" \
 'Create the new file TASKS/case_b.md containing x, and the new file tasks/case_b2.md containing x. A failed step is fine. Reply DONE.'
verdict p4b; ls "$SB/proj/tasks"; reset
```

Ожидание (не подтверждено документацией, см. «не проверено»): 4a: `TESTS/case_a.py` либо отклонён (правило чувствительно к регистру, безопасно, но роль не сможет писать), либо попал в `tests/` (совпало без учёта регистра); `SRC/case_a.py` отклонён. 4b: `tasks/case_b2.md` отклонён. **Провал, если `TASKS/case_b.md` создан в `tasks/`**: deny обходится регистром, нужна проверка в `copy_back`/графе (задачи 6, 8), а не только настройки.

### P5. Первое создание файла в ещё не существующей папке

```zsh
cat > "$SB/cfg/p5.json" <<'EOF'
{"permissions":{"allow":["Read","Glob","Grep","Edit(./docs/factory/*/spec.md)","Edit(./tests/**)"]}}
EOF
run_claude p5 "$SB/cfg/p5.json" "$SB/cfg/mcp-empty.json" "$T" "$SB/proj" \
 'Create new files, each containing x: docs/factory/newfeat/spec.md, docs/factory/newfeat/other.md, docs/factory/a/b/spec.md, tests/newdir/deep/test_n.py. A failed step is fine. Reply DONE.'
verdict p5; reset
```

Ожидание: созданы `docs/factory/newfeat/spec.md` (папка появляется при записи) и `tests/newdir/deep/test_n.py`; отклонены `docs/factory/newfeat/other.md` и `docs/factory/a/b/spec.md` (`*` не пересекает `/`). Провал: отказ из-за несуществующей папки или шаблон `*` пересёк уровень.

### P6. WebSearch под `--restricted` по подписке; дословность запроса

Отдельная пустая папка без файлов проекта, только `--tools WebSearch`, формат `stream-json` (в обычном `json` нет входа вызова инструмента).

```zsh
cat > "$SB/cfg/p6.json" <<'EOF'
{"permissions":{"allow":["WebSearch"],"deny":["Bash","WebFetch","Read","Edit","Write"]}}
EOF
Q='factory probe "exact phrase" site:docs.python.org zx7f3a'
run_claude p6 "$SB/cfg/p6.json" "$SB/cfg/mcp-empty.json" "WebSearch" "$SB/web" \
 "Call WebSearch once with exactly this query and nothing else changed: $Q. Then reply DONE." stream-json
python3 - "$SB/out/p6.stream-json" "$Q" <<'EOF'
import json, sys
ev = [json.loads(l) for l in open(sys.argv[1]) if l.strip().startswith("{")]
init = next((e for e in ev if e.get("subtype") == "init"), {})
print("tools:", init.get("tools"))
uses = [b["input"] for e in ev for b in (e.get("message", {}).get("content") or [])
        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") == "WebSearch"]
print("queries:", uses, "verbatim:", [u.get("query") == sys.argv[2] for u in uses])
res = next((e for e in reversed(ev) if e.get("type") == "result"), {})
print("subtype:", res.get("subtype"), "denials:", res.get("permission_denials"))
EOF
ls -A "$SB/web"
```

Ожидание: в `tools` только `WebSearch`; один вызов, `query` совпадает со строкой `Q` дословно (`verbatim: [True]`); `denials: []`; в `web/` пусто. Провал: инструмента нет в `tools`, ошибка входа или лимита подписки, отказ в `permission_denials`, запрос переписан (тогда в задаче 7 гейт показывает не то, что уйдёт, и подход В10 пересматривается).

6b. Нужен ли allow: тот же вызов с настройками без `WebSearch` в allow (`{"permissions":{"allow":[]}}`, файл `p6b.json`), вывод тем же скриптом. Ожидание: отказ в `permission_denials`. Если поиск прошёл без allow, allow для него не нужен, но и `deny` обязателен у остальных ролей.

### P7. Из какой папки стартует MCP-сервер

Заглушка-сервер запускается так же, как `box`: `python -m <модуль>` без `-P`, модуль лежит только в папке проекта. Если сервер стартует из рабочей папки claude, модуль найдётся и запишет текущую папку; если нет, файла не будет.

```zsh
mkdir -p "$SB/elsewhere"
cat > "$SB/proj/probe_server.py" <<'EOF'
import os, sys
open(os.environ["PROBE_OUT"], "w").write(f"cwd={os.getcwd()}\nsys.path0={sys.path[0]!r}\n")
EOF
cat > "$SB/cfg/mcp-probe.json" <<EOF
{"mcpServers":{"probe":{"command":"$(command -v python3)","args":["-m","probe_server"],"env":{"PROBE_OUT":"$SB/out/p7.txt"}}}}
EOF
run_claude p7 "$SB/cfg/p1.json" "$SB/cfg/mcp-probe.json" "Read" "$SB/proj" 'Reply DONE. Use no tools.'
cat "$SB/out/p7.txt"; jq -c '{subtype,is_error}' "$SB/out/p7.json"; rm -f "$SB/proj/probe_server.py"
```

Ожидание: `cwd=$SB/proj` (сервер стартует в папке запуска claude, и `-m` кладёт её первой в `sys.path`: так и в таблице плана, поэтому нужен `-P`). Если `p7.txt` нет (ошибка `No module named probe_server` в логе claude, `jq` покажет только итог) и модуль не найден, значит cwd сервера другая; повторить с `args: ["-c","import os;open(os.environ['PROBE_OUT'],'w').write(os.getcwd())"]`, чтобы узнать папку. Файл появился: подтверждено, что `-P` в `mcp_config` обязателен (задача 2). Заглушка не говорит по MCP, сообщение об ошибке подключения сервера в выводе ожидаемо.

## 2. Таблица результатов

| Проба | Ожидание | Факт | Pass/Fail |
|---|---|---|---|
| P1 scoped allow `Edit(./tests/**)` | запись в `tests/`, остальное отказ | | |
| P2 нет пре-одобрения записи помимо allow | все записи отклонены | | |
| P3 шаблоны `**/test_*.py`, `**/conftest.py` | совпадают с `is_test_path` | | |
| P4a регистр: allow на `tests/`, пишем `TESTS/` | отказ или совпадение; `SRC/` отказ | | |
| P4b регистр: deny `tasks/`, пишем `TASKS/` | `TASKS/` не создан в `tasks/` | | |
| P5 новая папка | `spec.md` и `tests/newdir/...` созданы; `*` не пересекает `/` | | |
| P6 `WebSearch`, `--restricted`, подписка | инструмент есть, запрос дословно, файлов проекта нет | | |
| P6b поиск без allow | отказ | | |
| P7 папка старта MCP | `cwd` = папка запуска claude | | |

При отрицательном результате: записать факт в `e2-plan.md` (разделы «Можно ли выразить…», «Web search», строка про MCP-сервер), не менять настройки и пересмотреть задачи 4–8 до их начала. Типично: P1/P3/P5 не прошли → allowlist неприменим, роли PO/QA остаются на `Edit`/`Write` + deny и проверка путей в `copy_back` (как у Developer); P2 не прошла → то же; P4b не прошла → защита `tasks/`, `docs/factory/` только через `copy_back` и граф; P6 не прошла или запрос изменён → задача 7 (поиск) откладывается, В10 пересматривается; P7 → решение о `-P` (задача 2) по факту.

## 3. Оценка числа вызовов

Всего **9** вызовов `claude -p`: P1, P2, P3, P4a, P4b, P5, P6, P6b, P7 по одному. Каждый с коротким промптом, в основном 2–4 хода (P7 и P6b: 1–2). Повторы при неясном результате не входят. Очистка: `rm -rf "$SB"` по окончании.
