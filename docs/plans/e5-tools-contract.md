# UT-5. Контракт общих инструментов ролей и матрица role/stage

Статус — принят 2026-12-11. Решения человека D1–D4 и подтверждённые им 2026-12-11 предложения P1–P4 внесены (раздел 6); P2 и P3 уточнены решениями Q1–Q3 того же дня, пути записи QA — решением Q4. Целевая модель внесена в [спецификацию](../dark-factory-design.md#общие-инструменты-ролей-e5-принято-не-реализовано). Код, тесты, промпты и файлы прав не менялись: до реализации UT-6..UT-12 действуют текущие `config/*-settings.json`. Решение — [ADR 0002](../adr/0002-shared-role-tools.md). Задача и её зависимости — [UT-5](e5-universal-tools.md#ut-5-зафиксировать-контракт-инструментов-и-матрицу-rolestage).

Основа — принятые направления [плана](e5-universal-tools.md#принятые-направления), результаты UT-2, UT-3c-code-mode и финальных отрицательных проверок UT-3, текущие `config/*-settings.json`, `domain/path_rules.py`, `infrastructure/workspace.py`, `infrastructure/llm/review_tools.py`, `infrastructure/llm/api_roles.py`, `orchestrator/make_tests_server.py`.

## 0. Общие правила

- Общий модуль предоставляет `toolset(role, stage, trusted_context)` → описания инструментов этапа и `dispatch(name, arguments)`. Корень, allowlist, счётчик `make_tests` и лимиты задаёт фабрика в `trusted_context`. Модель передаёт только имя операции и аргументы.
- Пара role/stage вне матрицы (раздел 2) → `toolset` отказывает до запуска клиента, агент не стартует. Операция вне набора этапа → `unknown_tool`, неотличимо от несуществующей.
- Проверки выполняются при каждом вызове, в порядке: имя → тип и размер аргументов → схема → синтаксис пути → правило role/stage для пути → файловая система. Отказ по правилу пути происходит до обращения к файловой системе, поэтому ответ не зависит от существования файла.
- Ответ — конверт из `review_tools.py`: `{ok, data, error, truncated}`. `error` содержит только `{"code": <закрытый код>}`.
- Имена `list_project_files` и `read_project_file` сохраняются из API Reviewer, чтобы его схемы и поведение не менялись (UT-12).
- Операции чтения реализованы в `infrastructure/llm/role_tools.py` (UT-6, 2026-12-11): `ToolContext(root, allowlist=None, api=False)`, `toolset`, `dispatch`. Флаг `api=True` — режим API Reviewer, без allowlist отказ. Операции записи добавлены в UT-7 (раздел 1). Обход списка и поиска пропускает `venv`, `.venv`, `node_modules`, кэши и `.git` без учёта в лимите просмотра; непредставимое имя файла → `internal_error`. Для QA production-файлы, включая `__pycache__` и `.pyc`, дают `forbidden_path`.
- Запись, правка и пометка реализованы там же (UT-7, 2026-12-11): `ToolContext(..., deprecations=None)`. Без списка `deprecate_project_file` скрыт и даёт `unknown_tool`; со списком каждый вызов добавляет `{path, role, stage, reason}`. Reviewer не пишет, удаления и переименования нет ни у кого.

### Путь

Относительный POSIX-путь от корня роли: непустой, без `/` в начале, без NUL и U+FEFF, без сегментов `""`, `.`, `..`, не длиннее 1024 байт. Правила запрета сравниваются после `casefold`, как в `path_rules.py`; правила разрешения записи — с точным регистром (UT-7), поэтому регистровый вариант разрешённого пути получает отказ. Каталоги открываются цепочкой с `O_NOFOLLOW` от корня. Symlink в любом сегменте, FIFO, устройство и каталог на месте файла дают `forbidden_path`. Секреты запрещены в любом сегменте для всех операций и ролей. Список расширяет `SECRET_NAMES` и проверку `.env*` в `infrastructure/llm/review_tools.py` (сегодня: `.git`, `.netrc`, `.npmrc`, `.pypirc`, `credentials.json`, все `.env*`): добавляются `*.pem`, `*.key`, закрытые ключи `id_*` и исключение `.env.example`, `.env.sample`. Реализовано в UT-6 (2026-12-11) как общее `review_tools.is_secret`: `id_rsa*`, `id_dsa*`, `id_ecdsa*`, `id_ed25519*` с любым суффиксом. Файл с `st_nlink > 1` (hardlink) → `forbidden_path`. `.git/` закрыт для всех ролей: diff и историю даёт фабрика. Состав списка — решение P1.

## 1. Операции

Набор минимальный: только то, что сейчас делают роли через `Read`, `Glob`, `Grep`, `Edit`/`Write` и `make_tests`, плюс пометка файла к ручному удалению (решение D3).

| Операция | Зачем | Аргументы (все обязательны, лишние поля → `invalid_arguments`) | Результат `data` |
|---|---|---|---|
| `list_project_files` | Замена `Glob`: навигация без чтения файлов. Отдельный glob-синтаксис не нужен, модель фильтрует список сама | `prefix`: путь каталога или `""` для корня; `offset`: int ≥ 0; `limit`: int 1..100 | `{paths, next_offset, truncated}`, только читаемые роли обычные файлы, рекурсивно, по алфавиту |
| `read_project_file` | Замена `Read` | `path`; `offset`: int ≥ 0; `length`: int 4..8192 байт | `{text, next_offset, truncated}`, только UTF-8 без NUL |
| `search_project_files` | Замена `Grep`: без поиска модель читает дерево целиком и тратит лимиты | `query`: строка 1..200 символов, буквальная подстрока; `prefix`; `offset`; `limit`: int 1..50 | `{matches: [{path, line, text}], next_offset, truncated}`, `text` строки обрезан до 200 символов |
| `write_project_file` | Замена `Write`: создание или полная перезапись файла (решение D2) | `path`; `content`: UTF-8 без NUL, до 256 KiB | `{path}`. Существующий файл перезаписывается целиком. Недостающие каталоги внутри разрешённой области создаются |
| `edit_project_file` | Замена `Edit`: точечная правка без пересылки файла | `path`; `old_text`: непустой, до 64 KiB; `new_text`: до 64 KiB | `{path}`. `old_text` встречается ровно один раз, иначе `conflict`. Итоговый файл до 1 MiB |
| `deprecate_project_file` | Пометка устаревшего файла к ручному удалению (решение D3). Удаления нет ни у одной роли | `path`; `reason`: строка 1..500 символов | `{path}`. Файл не меняется и не удаляется. Путь проверяется по правилу W роли и этапа, файл должен существовать (`not_found`). `reason` — одна строка печатаемых символов. Фабрика добавляет запись (path, role, stage, reason) в список запуска |
| `make_tests` | Единственный запуск кода Developer, существующая логика | нет аргументов, `{}` | Прежний отчёт: `passed`, `failed`, до 5 `failures` с `case` и `message`, `runs_left`; при исчерпании прежний `{"error": "no runs left", "runs_left": 0}`. Формат отчёта и промпт не меняются |

Отброшены: удаление файлов любой ролью (решение D3), перезапись с проверкой `sha256` текущей версии, переименование, создание и удаление каталогов как отдельные операции, regex-поиск (риск ReDoS и неограниченного времени; буквальная подстрока покрывает навигацию), чтение бинарных файлов, произвольная команда, веб-поиск (раздел 2, PO).

### Гарантии записи

- Запись и правка атомарны: временный файл `.tmp-<16 hex>` в том же каталоге через `dir_fd`, `O_EXCL | O_NOFOLLOW`, `fsync`, переименование. При любой ошибке целевой файл прежний, временный удалён.
- `edit_project_file` повторно сверяет файл (inode, размер, mtime, ctime) после создания временного файла, перед переименованием. Изменение между чтением и заменой → `conflict` без изменений. Это и есть защита от устаревшей версии. Файл не в UTF-8 → `unsupported_file`.
- Целевой файл — только обычный файл: hardlink, symlink, FIFO и каталог на его месте → `forbidden_path`.
- Размеры (UT-7): `content` до 256 KiB после декодирования UTF-8, иначе `invalid_arguments`; аргументы до 320 KiB после декодирования JSON (экранирование не завышает размер), иначе `tool_limit`; итог правки до 1 MiB, иначе `tool_limit`.
- `write_project_file` не сверяет прежнюю версию, как Claude `Write`. Точечную правку с защитой от устаревшей версии даёт `edit_project_file`.
- Создаваемые каталоги создаются по одному сегменту и проходят то же правило пути, что и файл. Защищённое имя на любом уровне → `forbidden_path`, гонка при создании каталога → `conflict`.
- Принятые ограничения (UT-7): после неудачной записи могут остаться пустые созданные каталоги; `fsync` каталога не выполняется; файл только для чтения перезаписывается; имена-двойники с невидимыми символами — разные файлы на APFS.

### Список файлов к удалению (решение D3)

- Фабрика ведёт список запуска: запись (path, role, stage, reason) на каждый вызов `deprecate_project_file`. Повторная пометка того же пути добавляет новую запись.
- Список показывается человеку в итоговом отчёте и в описании PR как TODO «удалить вручную». Файлы удаляет сам человек.
- Место хранения — предложение, не окончательное: данные отчёта запуска рядом с его логами. `reason` выводится только в отчёт и PR, в диагностические логи не попадает.
- `path` записывается как передан, с его регистром. `reason` — одна строка печатаемых символов до 500, но вывод списка в отчёт и PR (UT-9, UT-10) обязан экранировать markdown, упоминания `@` и управляющие последовательности.

### Лимиты (предложение, значения задаёт `trusted_context`)

| Лимит | Значение | Ошибка |
|---|---|---|
| JSON аргументов чтения, списка, поиска | 4 KiB (как сейчас) | `tool_limit` |
| JSON аргументов записи и правки | 320 KiB | `tool_limit` |
| Ответ любой операции | 16 KiB (как сейчас), с усечением страницы | `output_limit`, если не помещается ни один элемент |
| Просмотр при списке | 10 000 записей | `tool_limit` |
| Просмотр при поиске | 5 000 файлов, 50 MiB, файл до 1 MiB (крупнее пропускается) | `tool_limit` |
| Вызовов инструментов за запуск агента | 500 | `tool_limit` |
| `make_tests` | 5 прогонов за попытку, 300 с на прогон (как сейчас) | прежний отчёт `no runs left` |

### Закрытые коды ошибок

`unknown_tool`, `invalid_arguments`, `tool_limit`, `forbidden_path`, `not_found`, `unsupported_file`, `output_limit` — уже есть в `review_tools.py`. Новые: `conflict` (`old_text` не найден или не единственный, файл изменился во время правки) и `internal_error` (любое непредвиденное исключение, включая `SandboxError` у `make_tests`).

### Что никогда не выводится

- В ошибках — пути, фрагменты содержимого, аргументы, тексты исключений. Только код.
- В диагностических логах — содержимое файлов, `content`, `old_text`/`new_text`, `reason` и секреты (спецификация §10). Журнал вызовов — отдельный носитель, решения P3 и Q3 (раздел 6).
- Developer — исходники тестов, вывод pytest, путь к `TESTS`. Список и поиск не показывают тестовые пути, обращение к ним даёт `forbidden_path` без проверки существования.
- Значения окружения, ключи и токены. MCP-сервер получает от фабрики только пути, роль, этап и лимиты.

## 2. Матрица role × stage

Обозначения: R — `list`/`read`/`search`, W — `write`/`edit`, Dep — `deprecate_project_file` (те же пути, что W), T — `make_tests`. Удаления нет ни в одной строке (решение D3). Столбец R — принятые решения P1 и Q1 (заменяет P2). До реализации UT-6..UT-12 действуют текущие файлы прав. `Protected` — `path_rules.is_protected` (`.git/`, `.github/`, `.claude/`, `.mcp.json`, `AGENTS.md`, `CLAUDE.md`, `pyproject.toml`, `setup.cfg`, `.gitattributes`, `domain/path_rules*`), `Tests` — `path_rules.is_test_path`, `Secrets` — имена секретов. Запреты без учёта регистра, разрешения W — с точным регистром. `QA-tests` (Q4) — путь, первый сегмент которого точно `tests` или `test`, и прошедший `is_test_path`; QA никогда не пишет кэши и `.pyc`.

| Роль / этап | Корень | R (P1, Q1) | W | Dep | T |
|---|---|---|---|---|---|
| `po/spec`, `po/tasks` | Проект | Документация, README, `AGENTS.md`, `tasks/`, `docs/factory/`, структура и код проекта, `pyproject.toml`, `.env.example`; не Secrets и `.git/` | Только `docs/factory/*/spec.md`, `tasks/*.md` (один сегмент `*`), не Protected | Как W | Нет |
| `qa/tests` | Проект | Спецификация, задачи, существующие тесты, конфигурация тестов (`pyproject.toml`, `conftest.py`), `.env.example`, сводка интерфейсов от фабрики (сигнатуры без тел, как `context/signatures.md`); без production-файлов (Q1), не Secrets и `.git/` | Только QA-tests (Q4), не Protected | Как W | Нет |
| `qa/mutation` | Проект | Только тесты, спецификация, задачи и отчёты фабрики (отчёт mutation с фрагментами выживших мутантов и контекстом, результаты тестов); без production-файлов (Q1) | Только QA-tests (Q4), не Protected | Как W | Нет |
| `qa/acceptance` | Проект | Тесты, спецификация, задачи и отчёт прогона всех тестов проекта от фабрики; без production-файлов (Q1) | Только `tasks/*.md`, не Protected (с 2026-12-13) | Как W | Нет |
| `developer/code` | Копия без `.git/`, тестов и venv (`session.prepare`) | Корень копии, кроме Tests и Secrets | `stage_allows("developer")`, кроме `tasks/**`, `docs/factory/**`, сегментов `venv`, `.venv`, `node_modules` (без учёта регистра) | Как W | Да, до 5 прогонов |
| `reviewer/review`, CLI | Проект | Код, тесты, спецификация, задачи, diff от фабрики, конфигурация тестов и линтеров; не Secrets и `.git/` | Нет | Нет | Нет |
| `reviewer/review`, API | Проект | Без изменений: только `list_project_files`, `read_project_file` по allowlist `api_roles.review_allowlist`: `spec_path`, путь задачи, `changed_files` | Нет | Нет | Нет |
| Любая другая пара, неизвестная роль или этап | — | Отказ до запуска | — | — | — |

- Правило W для Developer совпадает с `workspace.copy_back`, поэтому запрещённая правка отвергается уже при вызове, а копирование обратно остаётся второй линией защиты. Граф по-прежнему коммитит только проверенные пути этапа и эскалирует, если Reviewer что-то изменил.
- PO не получает веб-поиска. Запросы `searches` и отдельный вызов поиска остаются механизмом E2 (спецификация §9, «Поиск для PO», не реализован). До согласованного механизма для клиента профиля этап, которому нужен поиск, блокируется понятным отказом.
- Q4 сужает запись QA на всех этапах: корневые `conftest.py`, `pytest.ini`, `tox.ini` и тестоподобные файлы внутри production-пакетов (`app/conftest.py`, `app/test_x.py`, `pkg/tests.py`, `pkg/test/*`) и регистровые варианты (`Tests/x.py`) → `forbidden_path`. Изменения конфигурации pytest делает человек. Чтение QA не меняется.
- Q1 меняет текущие права всех этапов QA (сегодня они читают весь проект). Задачи реализации меняют файлы прав QA, `agents/qa.md` и диаграммы workflow в одном изменении. Сводку интерфейсов для `qa/tests` и фрагменты мутантов для `qa/mutation` готовит фабрика (UT-6b, выполнено 2026-12-11: сводка пишется в `interfaces.md` рядом со спецификацией в `docs/factory/` перед каждым `qa/tests` и не коммитится; отчёт mutation содержит только фрагменты, без полного diff функции), журнал вызовов — UT-9. Смена файлов прав QA, `agents/qa.md` и диаграмм перенесена в UT-10.
- Сегодня оба этапа PO используют один `po-settings.json`, матрица это повторяет. Разделение (spec — только `spec.md`, tasks — только `tasks/*.md`) возможно отдельным решением.

## 3. Примеры

| Роль / этап | Разрешено | Запрещено (код) |
|---|---|---|
| `po/spec` | `read_project_file README.md`; `write_project_file docs/factory/login/spec.md`; `edit_project_file tasks/001-login.md` | `write_project_file docs/factory/login/notes.md` (`forbidden_path`); `edit_project_file AGENTS.md` (`forbidden_path`); `delete_project_file tasks/001-login.md` (`unknown_tool`, операции нет); `deprecate_project_file README.md` (`forbidden_path`); `make_tests` (`unknown_tool`); `read_project_file .env` (`forbidden_path`) |
| `qa/tests` | `write_project_file tests/test_login.py` (новый или перезапись); `edit_project_file tests/conftest.py`; `deprecate_project_file tests/test_old.py "заменён test_login.py"` | `edit_project_file app/login.py` (`forbidden_path`); `write_project_file pyproject.toml` (`forbidden_path`); `write_project_file tests/link` поверх symlink (`forbidden_path`); `edit_project_file conftest.py`, `write_project_file app/test_x.py`, `write_project_file pytest.ini` (`forbidden_path`, Q4); `read_project_file app/login.py` (`forbidden_path`, Q1) |
| `qa/acceptance` | `write_project_file tasks/007-bug.md` | `edit_project_file tests/test_api.py` (`forbidden_path`, с 2026-12-13); `read_project_file app/login.py` (`forbidden_path`, Q1); `deprecate_project_file app/old.py` (`forbidden_path`); `edit_project_file .github/workflows/ci.yml` (`forbidden_path`) |
| `developer/code` | `search_project_files "def login"`; `edit_project_file app/login.py`; `write_project_file app/login.py` (перезапись); `deprecate_project_file app/old.py "логика перенесена в app/login.py"`; `make_tests` | `read_project_file tests/test_login.py` (`forbidden_path`, даже если файла нет); `list_project_files tests` (`forbidden_path`); `write_project_file app/test_x.py` (`forbidden_path`); `edit_project_file domain/path_rules.py` (`forbidden_path`); `write_project_file venv/x.py` (`forbidden_path`); `read_project_file ../secret` (`forbidden_path`); шестой `make_tests` (отчёт `no runs left`) |
| `reviewer/review`, CLI | `read_project_file tests/test_login.py`; `search_project_files "TODO"` | `edit_project_file app/login.py` (`unknown_tool`); `deprecate_project_file app/old.py` (`unknown_tool`); `read_project_file .git/HEAD` (`forbidden_path`, P1); `make_tests` (`unknown_tool`) |
| `reviewer/review`, API | `read_project_file` изменённого файла из allowlist | `read_project_file README.md` вне allowlist (`forbidden_path`); `search_project_files` (`unknown_tool`) |
| `developer/review`, `po/code`, `ops/x` | — | `toolset` отказывает, агент не запускается |

## 4. Отображение на клиентов

Права проверяет только общий `dispatch`. Клиентский адаптер отвечает за то, чтобы других путей к файлам и процессам не было, и за запуск, авторизацию, протокол ответа и usage.

### Claude Code (после UT-10)

- Устарело (P4): проверенный в UT-2 профиль с `--bare` и подписка несовместимы, целевое закрытие строится без `--bare` и проверяется в UT-2b. Профиль UT-2: `--bare --restricted --tools "" --strict-mcp-config --mcp-config <run>/mcp.json --permission-mode dontAsk --allowedTools <только инструменты этапа>`, плюс прежние `--append-system-prompt-file`, `--output-format`, `--no-session-persistence`. Native `Read`, `Write`, `Edit`, `Bash`, `Agent`, `Glob`, `Grep` и чужие MCP получили `unknown_tool`.
- `mcp.json` запуска содержит один фиксированный сервер (предложение — прежнее имя `box`, чтобы сохранить `mcp__box__make_tests`) для всех ролей. Сервер получает role, stage, корень и путь к allowlist или счётчику через env от фабрики и публикует только инструменты этапа.
- Правила путей в `config/*-settings.json` перестают быть границей. Файлы сокращаются до явного `allow` инструментов этапа или заменяются `--allowedTools`.
- `--bare` несовместим со входом по подписке (решение P4, проверено 2026-12-11, раздел 6). Профиль UT-2 в этом виде с подпиской не работает. Закрытие без `--bare` проверяет [UT-2b](e5-universal-tools.md#ut-2b-закрытие-инструментов-claude-без---bare) до UT-10, кандидаты — `--tools ""`, `--strict-mcp-config`, явные `--settings` и источники настроек, изолированный каталог конфигурации.
- UT-2b выполнена 2026-12-11, локальный `PASS` ([результат](e5-universal-tools.md#ut-2b-закрытие-claude-без---bare-от-2026-12-11)). Принятый профиль `restricted_only`: `--restricted --tools "" --strict-mcp-config --mcp-config <run>/mcp.json --disable-slash-commands --permission-mode dontAsk --allowedTools <инструменты этапа>` без `--bare`. `--safe-mode` непригоден: отключает и явный MCP-сервер. Реальная smoke-проверка с подпиской (OAuth из keychain) 2026-12-11 прошла: инструментов, MCP, навыков и CLAUDE.md нет; встроенные плагины перечисляются, но не вызываемы. Не покрыты managed settings в `/Library/Application Support/ClaudeCode`.

### Codex CLI (после UT-11, принятый профиль UT-3c-code-mode)

- Базовые флаги `CodexAgent` (`infrastructure/llm/codex.py`, UT-11): `--ask-for-approval never`, `--ignore-user-config`, `--ignore-rules`, `--ephemeral`, `--sandbox read-only`, `--skip-git-repo-check`, `features.shell_tool=false`, `agents.enabled=false`, `features.multi_agent_v2=false`; `--output-schema` и `--disable shell_tool` не используются. Добавляются `features.sleep_tool=false`, закреплённый `model_catalog_json` (`gpt-6.1-sol`, effort `medium`) и `mcp_servers.box.tools.<op>.approval_mode="approve"` только для операций этапа.
- Прямой каталог — ровно `functions.exec`, `functions.wait`. Code-mode inventory — инструменты этапа, `clock__curr_time` (допущен человеком как безвредный) и три MCP resource tools. Общий MCP-сервер обязан отдавать пустые `resources/list` и `resources/templates/list` и отказывать в любом `resources/read` до интерпретации URI (`-32000 resource_read_denied`), как в UT-3b-allowlist.
- MCP-сервер Codex запускает вне sandbox, marker UT-3a создан вне cwd. Граница — только проверки сервера, sandbox `read-only` их не заменяет.
- `--ephemeral`: сессия не сохраняется, `resume` клиента не используется, каждая роль и попытка — новый процесс с чистым контекстом (правило 5). Прямой `spawn_agent` отвергнут (`unsupported call`), субагенты выключены, поэтому история родителя никуда не копируется и форк контекста невозможен.
- Неизвестная модель принимается Codex без fail-closed (набор не шире принятого). Допуск модели до запуска обеспечивает guard фабрики (UT-14, этап B для CLI-профилей). До подключения Codex список моделей проекта объявляется только для claude/claude, объявление codex/codex отвергается при загрузке политики (решение D1). Включение проверки модели Codex по списку проекта — критерий UT-11.

### API Reviewer (UT-12)

- `api_roles.toolset("reviewer", "review", ...)` вызывает общий `toolset` с allowlist из `review_allowlist` и получает те же две схемы. Вызов идёт прямым `dispatch` в tool loop, без MCP.
- Любая другая пара по-прежнему отказывает до просмотра корня и allowlist. Лимиты tool loop, протокол ответа и usage не меняются.

## 5. Что изменить в нормативных документах при принятии

Целевая модель уже внесена 2026-12-11 в спецификацию §5, §9, §10 (строка о журнале вызовов), §15, `docs/factory-rules.md` (правило 8), `docs/factory-workflow.md` §3 и `docs/architecture.md` с оговоркой о текущих файлах прав. Остальное ниже меняется вместе с реализацией.

- Спецификация §8, «Провайдеры ИИ»: общий модуль инструментов и разделение обязанностей с адаптером клиента.
- §9, вводный абзац: API Reviewer и CLI используют один `dispatch`.
- §9, «Агент на хосте»: новый эскиз запуска Claude, MCP-сервер у всех ролей, файлы прав больше не граница путей. Пункт о `developer_guard.py` относится только к устаревшему `/factory`.
- §9, «Рабочая папка и тесты»: пункт о `config/*-settings.json` заменить ссылкой на матрицу. Удаления у ролей нет, `deprecate_project_file` и список к ручному удалению в отчёте и PR (D3); перенос удалений обратно убрать (до UT-7 он действует, оговорка уже в спецификации).
- §9, «Поиск для PO»: блокировка этапа для клиента без механизма E2.
- §12 и §14: повторные `make selftest` и evals после UT-10/UT-11, `--bare` несовместим с подпиской (P4).
- `docs/factory-rules.md`: Isolation 8 (текущее состояние файлов прав исправлено по D4, при принятии — ссылка на матрицу), абзац о нескольких провайдерах, Guardrails 29.
- `docs/factory-workflow.md` §3: список к ручному удалению в итоговом отчёте (D3). Правило Q1 о чтении QA уже внесено.
- `docs/architecture.md`: «Agent configuration», «Package layers» (новая точка входа MCP или расширение `orchestrator/make_tests_server.py`, контракт `closed_packages`), «Prototype implementation».
- ADR 0001: обязанность адаптера «ограниченные инструменты» выполняется общим модулем, ссылка на ADR 0002.
- `AGENTS.md` проекта, `infrastructure/llm/README.md`, `context/`. Промпты ролей не называют native-инструменты, правка нужна только при изменении отчёта `make_tests`.

## 6. Решения

### Решения человека 2026-12-11

- **D1. Список моделей CLI.** До подключения Codex список моделей проекта объявляется только для claude/claude, объявление codex/codex по-прежнему отвергается при загрузке политики (UT-14, этап A). Включение проверки модели Codex по списку проекта — явный критерий UT-11, чтобы не забыть.
- **D2. Форма записи.** Как в Claude Code: `write_project_file` создаёт или полностью перезаписывает файл в пределах путей W, `edit_project_file` заменяет точное единственное вхождение. Ограничение «только создание» снято.
- **D3. Удаления нет.** `delete_project_file` и столбец D удалены. Вместо них `deprecate_project_file(path, reason)` для ролей и путей с W: файл не меняется, запись (path, role, stage, reason) попадает в список запуска и показывается человеку в итоговом отчёте и PR как TODO «удалить вручную». Место хранения списка — предложение (данные отчёта запуска).
- **D4. Правило 8 в `docs/factory-rules.md`.** Исправлено на текущее состояние: у каждой роли и у этапов QA свои файлы прав.

### Предложения P1–P4, подтверждены человеком 2026-12-11

- **P1. Чтение по ролям вместо общего запрета.** Принято. Роли читают то, что нужно для работы (столбец R матрицы). Секреты не читает никто: `.env`, `.env.*` кроме `.env.example` и `.env.sample`, `*.pem`, `*.key`, закрытые ключи `id_*`, хранилища учётных данных. `.git/` закрыт для всех, diff и историю даёт фабрика. API Reviewer без изменений: два инструмента и allowlist.
- **P2. Доступ QA к коду по этапу.** Заменено решением Q1 (2026-12-11): прежнее правило «QA читает production-код только на `qa/tests`» не действует.
- **P3. Журнал вызовов инструментов.** Принято. Одна структурированная запись на вызов: id запуска или thread, роль, этап, операция, аргументы без содержимого файлов (пути, усечённый текст поиска, размеры), код результата, очищенный текст ошибки, размеры, длительность, время. Место хранения и правила путей уточнены решением Q3. Содержимое файлов и секреты не пишутся никогда, это проверяют тесты конфиденциальности. Требование: по журналу человек или агент восстанавливает, что делала каждая роль и почему вызов отказал.
- **P4. Ранняя проверка `claude --bare` с подпиской.** Принято и выполнено 2026-12-11, Claude Code 2.1.326. Один реальный вызов `claude -p --bare --model haiku --output-format json "Reply with exactly: OK"` со входом по подписке claude.ai вернул `is_error=true`, результат `Not logged in · Please run /login`, код выхода 1, 0 входных и выходных токенов, стоимость 0. Контроль без вызова модели: `claude auth status` → `loggedIn: true`, `authMethod: claude.ai`. Вывод: `--bare` не использует OAuth подписки, профиль UT-2 (`--bare --restricted --tools "" --strict-mcp-config`) с подпиской в этом виде неприменим. UT-10 строит закрытие без `--bare`, его сначала проверяет UT-2b на локальной заглушке.

### Решения человека 2026-12-11, уточняющие P2 и P3

- **Q1. QA не читает production-файлы (заменяет P2).** Это сохраняет «тесты до кода» (спецификация §5) и правило «после Developer QA не читает код». `qa/tests`: спецификация, задачи, существующие тесты, конфигурация тестов и сводка интерфейсов от фабрики — сигнатуры без тел функций, как `context/signatures.md`. `qa/mutation`: тесты, спецификация, задачи и отчёт mutation от фабрики с фрагментами выживших мутантов и контекстом. `qa/acceptance`: тесты, спецификация, задачи и отчёты фабрики.
- **Q2. Порог mutation ниже 80%.** QA усиливает тесты, 3 попытки, затем эскалация человеку (как сейчас). Дополнительно QA может пометить мутант эквивалентным (семантически идентичен, убить нельзя) с обоснованием. Пометку одобряет человек, одобренные мутанты не считаются выжившими. Механизм — поле ответа QA на этапе mutation (id мутанта и обоснование) и гейт одобрения человека по образцу `already_implemented`, не операция инструментов (спецификация §5 и §8, «Ответ агента»). Реализуется в UT-6c.
- **Q3. Хранение журнала вызовов (уточняет P3).** Отдельный носитель `.runs/<id запуска>/tool-journal.jsonl`, не `logs/debug.log`. Пути относительно корня проекта, абсолютные пути маскируются, содержимого файлов и секретов нет никогда. Уточнение 2026-12-12 (UT-9): запись пишется до выполнения операции, поля исхода `null`, при сбое записи вызов отклоняется; текст поиска и причина логируются только длиной; список deprecate хранится в `.runs/<id запуска>/deprecations.jsonl`. Строгие правила спецификации §10 для `debug.log` и `errors.log` не меняются, журнал там упомянут как отдельный носитель со своими правилами.

### Решение человека 2026-12-11 после ревью UT-7

- **Q4. Пути записи QA (вариант B).** На всех этапах QA пишет только в файлы, первый сегмент пути которых точно `tests` или `test` и которые проходят `is_test_path`, плюс `tasks/*.md` на `qa/acceptance`. Примечание 2026-12-13: на `qa/acceptance` запись только `tasks/*.md`, тесты QA на приёмке не пишет и не правит (заменяет часть «на всех этапах QA пишет тесты»); дефект оформляется задачей `Bug`, красный тест пишет обычный этап `qa_tests` этой задачи. Отказ: корневые `conftest.py`, `pytest.ini`, `tox.ini`, тестоподобные файлы внутри production-пакетов (`app/conftest.py`, `app/test_x.py`, `pkg/tests.py`, `pkg/test/*`), регистровые варианты. Причина: такие файлы исполняются как production-код или вместе с ним и могут обезвредить тесты. Изменения конфигурации pytest оставлены человеку. Чтение QA не меняется.
