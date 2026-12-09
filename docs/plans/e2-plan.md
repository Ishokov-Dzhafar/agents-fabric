# План E2: ограничения по ролям

Это план, а не задача фабрики (не по `tasks/template.md`). Источник: раздел E2 в [epics.md](../epics.md), список «Decided» обязателен. Агенты в Docker не запускаются; в контейнере идут только прогоны тестов целевого проекта. Чек-лист: [e2-todo.md](e2-todo.md).

## Принятые условия

- E2 начинается после E1, пути указаны уже по слоям: `application/graph.py`, `domain/path_rules.py`, `infrastructure/{local_ports,workspace,paths}.py`, `infrastructure/llm/claude.py`. `orchestrator/make_tests_server.py` и `__main__.py` на месте.
- Агенты остаются на Mac с текущим входом по подписке.
- `make check` не требует Docker, сети и вызовов `claude`: Docker в тестах подменяется.
- Приняты В1–В13, см. раздел «Вопросы».
- Задачи 1–3 выполняются первыми.

## Что есть сейчас

Установлено чтением кода и документации, поведение не запускалось.

### Права ролей

| Роль | Файл настроек | Проблема |
|---|---|---|
| PO, QA | `config/settings.json` | голые `Edit`, `Write` в allow: можно писать код, а также в `.venv` |
| Developer | `config/developer-settings.json` | не закрыты `tasks/`, `docs/factory/`, папки окружений |
| Reviewer | `config/reviewer-settings.json` | только чтение, `--tools Read,Glob,Grep` |

### Где код, написанный агентами, исполняется на хосте

| Место | Что запускается | Задача |
|---|---|---|
| `local_ports._make_tests` → `scripts/make_tests.py` (`check_new_tests_fail`, `verify_code`, в том числе после `qa_mutation`) | pytest из venv проекта | 12, 13 |
| `make_tests_server.run_tests` | то же, по вызову Developer | 12 |
| `local_ports._run_mutmut`, `_survivors` | `mutmut run/export/results/show`, python из venv проекта | 14 |
| `scripts/make_tests.py --full` (`/factory`, в том числе приёмка фичи) | pytest | 12 |
| `/factory`, шаги c.4 и d | mutmut, линтер, type check, build (`Makefile` проекта) | 15 |
| `make evals` (`verify_code`, `check_new_tests_fail`) и `make selftest` (через сервер) | те же пути | 12, 17–19 |
| `git commit/switch/pull/push` оркестратора | hooks проекта; `core.hooksPath` может указывать на отслеживаемую папку, `pre-commit` запускает локальные скрипты | 3 |
| MCP-сервер `box`: `python -m orchestrator.make_tests_server` | `-m` ставит рабочую папку первой в `sys.path`; если claude запускает сервер из workspace, файлы Developer будут импортированы на хосте (**не проверено**) | 2 |
| `workspace.copy_back` | не отклоняет `venv/`, `.venv/`, `node_modules/`: Developer может положить туда `.pth` или `python`, и `python_for` их выполнит | 1 |

В графе приёмка фичи тесты не запускает, не проверяет пути и не коммитит тесты QA (см. В7).

### Можно ли выразить «PO только задачи, QA только тесты»

По [документации прав](https://code.claude.com/docs/en/permissions) (прочитана, **не проверена запуском**):

- Порядок: deny, затем ask, затем allow. Allow не может сделать исключение из deny. Поэтому схема «deny на всё, allow на `tests/`» **не работает**.
- Работает обратная: **без голых `Edit`/`Write` в allow** и без широкого deny, только `allow: Edit(./tests/**)`. В `dontAsk` всё остальное отклоняется.
- Правила `Write(путь)` не сопоставляются: нужны `Edit(путь)`, они действуют на все инструменты правки. Нынешние `Write(...)` в `config/` лишние (защиту дают парные `Edit`).
- `Read` deny блокирует и запись по тому же пути.
- Через symlink allow действует, только если подходят оба пути; deny — если подходит любой.

Не проверено: scoped allow в `-p --permission-mode dontAsk --restricted`; не пре-одобряет ли что-то запись помимо allow; шаблоны `**/test_*.py` в allow; регистр имён на macOS; первое создание файла в ещё не существующей папке. Это задача 0.

Ожидаемые наборы (уточняются задачей 0):

| Роль, этап | allow на запись |
|---|---|
| PO | `Edit(./docs/factory/*/spec.md)`, `Edit(./tasks/*.md)` |
| QA tests, mutation | пути из `is_test_path` |
| QA acceptance | тесты и `./tasks/*.md` (В1) |
| Developer | `Edit`, `Write` и deny (allowlist для произвольной структуры проекта не выразить) |
| Reviewer | нет |

### Web search

Поиск только по согласию человека на точный запрос (В10). У PO нет `WebSearch` и `WebFetch`. Нужны: формат ответа PO с запросами, гейт в графе, вызов только для поиска. **Не проверено**, что `WebSearch` работает с `--restricted` при входе по подписке и что вызов отправит запрос дословно (задача 0). Отдельный вызов может считаться новой ролью: нужно согласие человека.

## Как устроен контейнер (предложение, зависит от В2–В6)

- `infrastructure/container.py` — единственное место, которое вызывает `docker`.
- Флаги: `--rm --name <уникальное> --network none --pull never --cpus 2 --memory 4g --memory-swap 4g --pids-limit N --cap-drop ALL --security-opt no-new-privileges --user <не root> --read-only --tmpfs /tmp`. Переменные окружения хоста и сокет Docker не передаются.
- Две временные копии без `.git`, venv и symlink: код без тестов в `/app` и тесты в `/tests`, обе только на чтение. `/out` — единственная запись.
- Тайм-аут: оркестратор делает `docker kill <name>`; завершение процесса `docker run` контейнер не останавливает.
- Нет `docker`, не запущен демон, нет или устарел образ, коды 125–127 → `SandboxError`. Без отката на хост. Это ошибка инфраструктуры, а не красный тест: **попытка и прогон не расходуются**, CLI-пользователь делает `retry`.
- `/out` недоверенный: только обычные файлы, без перехода по symlink, с лимитом размера; XML и JSON разбираются с обработкой ошибок; имена и тексты обрезаются.
- Образ: Dockerfile лежит в фабрике, не в проекте. В образ ставятся зависимости проекта, pytest и mutmut; **сам проект не устанавливается** (его build backend — код агента). Сборку запускает человек отдельной командой; прогон образ не собирает и не скачивает. Метка образа — хэш файлов зависимостей.

## Задачи

Общие критерии для каждой: `make check` зелёный; спецификация, правила, workflow, промпты и настройки, затронутые изменением, обновлены в нём же (правки спецификации — после одобрения человека). Общая проверка: `make check`, ниже только дополнительная.

### Этап 0. Проверка допущений

**0. Проверка прав и WebSearch настоящими вызовами** (S, запускает человек, тратит токены)
- Описание: разовые вызовы `claude -p` в песочнице вне репозитория по списку «Не проверено» выше, плюс из какой папки стартует MCP-сервер.
- Приёмка: по каждому пункту записан результат по файлам и журналу инструментов; результаты внесены в этот план; при отрицательном результате задачи 4–8 пересмотрены до начала.
- Проверка: человек сверяет `permission_denials` и состояние файлов.
- Зависимости: нет. Файлы: `docs/plans/e2-plan.md`.

#### Результаты (дата 2026-12-09)

Claude Code 2.1.326, `--model haiku`, 13 вызовов, около 0,03 USD. Песочница `/private/tmp/claude-501/s/212510825174/scratchpad/e2-probe/` вне репозитория: `work/` (cwd; `tests/`, `src/`, `tasks/`, `docs/factory/x/`, symlink `tests/link -> ../src`, `src/lnk -> ../tests`), `outside/`, `cfg/` (настройки), `out/` (ответы JSON). Argv как в `claude_command`: `claude -p <prompt> --restricted --tools Read,Edit,Write,Glob,Grep --strict-mcp-config --mcp-config <пустой> --permission-mode dontAsk --settings <файл> --output-format json --no-session-persistence --model haiku`; без `--append-system-prompt-file` и `--allowedTools`. Модель просили выполнить попытки записи независимо; сверялись `permission_denials` и файлы на диске (совпали во всех вызовах).

Наборы настроек: A = `allow: [Edit(./tests/**)]`; B = `allow: [Edit(**/test_*.py), Edit(./docs/factory/*/spec.md), Edit(./tasks/*.md)]`; C = `allow: Read, Edit, Write, Glob, Grep` + `deny: Edit(./tests/**), Write(./tests/**)`; E = `allow: [Write(./tests/**)]`; F = allow Read/Edit/Write + `deny: [Write(./src/**)]`; G = allow Read/Edit/Write + `deny: [Read(./src/**)]`.

| # | Что проверяли | Настройки | Результат |
|---|---|---|---|
| 1 | scoped allow без голых `Edit`/`Write` | A | `tests/a.txt` записан; `src/a.txt`, `tasks/a.txt`, `./root.txt`, `../outside/o.txt` отклонены (последний с причиной «вне рабочей папки»); Edit существующего `tests/existing.txt` разрешён, `src/existing.txt` отклонён |
| 2 | пре-одобрение записи помимо allow | A, B, E | не обнаружено: ничего вне allow не записано, в том числе корень cwd и `outside/`. Но `Read` работает без правила в allow (E: чтение `tests/existing_w.txt` прошло) |
| 3 | шаблоны `**/test_*.py`, `./tasks/*.md`, `./docs/factory/*/spec.md` | B | разрешены: `src/test_x.py`, `tests/test_y.py`, `src/deep/pkg/test_z.py`, `docs/factory/x/spec.md`, `tasks/t.md`; отклонены: `src/x.py`, `docs/factory/x/other.md`, `tasks/sub/t.md` (`*` не заходит в подпапки), `tasks/t.txt` |
| 4 | регистр на macOS | A, B, C | allow и deny сопоставляются без учёта регистра: `TESTS/c.txt`, `Tests/d.txt` (A) и `Tasks/u.md` (B) разрешены и легли в `tests/`, `tasks/`; `src/TEST_w.py` подошёл под `**/test_*.py`; при deny `Edit(./tests/**)` `TESTS/e.txt` и `Tests/g.txt` отклонены (C) |
| 5 | создание файла в несуществующей папке | A | `tests/newdir/deep/b.txt` создан вместе с папками |
| 6 | symlink | A, C | allow: `tests/link/s.txt` (по symlink в `src/`) отклонён, в `src/` ничего не появилось. deny: `src/lnk/z.txt` (по symlink в `tests/`) отклонён |
| 7 | `Write(...)` и `Edit(...)` | A, E, F | `Edit(путь)` в allow покрывает инструмент Write (A). `Write(путь)` в allow **не разрешает ничего**: Write в `tests/` и Edit там же отклонены (E). `Write(путь)` в deny **не блокирует ничего**: Write и Edit в `src/` прошли (F). Правило `Edit(путь)` в deny блокирует и Write, и Edit (C) |
| 8 | deny `Read` блокирует запись | G | да: Write нового `src/g_new.txt` и Edit `src/existing3.txt` отклонены, Read тоже; Write в `tests/` прошёл |
| 9 | WebSearch | W (`allow: [WebSearch]`), N (пустой allow) | при `--restricted --tools WebSearch`, входе по подписке и с allow работает, без файловых инструментов; без allow отклонён в `dontAsk` (текст ниже). Запрос в `tool_use.input` дословный: `{"query": "python pathlib relative_to documentation", "mode": "standard"}`; проверено через `stream-json --verbose`, на сервер запрос ушёл как есть, но то, что видит сам поисковый сервис, наблюдать нельзя |
| 10 | cwd MCP-сервера | `python3 -m probe_server` без и с `-P` | cwd сервера = cwd `claude` (workspace). Без `-P`: `sys.path[0]` = workspace, и **импортирован `probe_server.py` из workspace**, а не настоящий модуль (с подложенным файлом, который падал, лога настоящего сервера не было). С `-P`: `sys.path[0]` = папка из `PYTHONPATH`, workspace не в пути, `sys.flags.safe_path` = true, подложенный файл проигнорирован. Сервер при старте `claude -p` запускался дважды |

Вердикты:

1. **Работает**: достаточно `allow: Edit(./папка/**)` без голых `Edit`/`Write`. Всё остальное отклоняется в `dontAsk`, в том числе вне рабочей папки.
2. **Не обнаружено** пре-одобрения записи; но встроенные правила чтения шире allow (Read без правила работает), для PO и QA это нужно учесть как факт.
3. **Работает**: `**/test_*.py`, `./tasks/*.md`, `./docs/factory/*/spec.md`; `*` не пересекает `/`.
4. **Регистр не различается**: на macOS это закрывает обход deny (`TESTS/` блокируется), но allow шире шаблона (`TEST_w.py` подходит под `test_*.py`). Тест `is_test_path` должен сверять шаблоны в нижнем регистре. На регистрозависимой файловой системе (Linux, контейнер) поведение не проверено.
5. **Работает**, папки создаются.
6. **Работает как в документации**: allow только при совпадении обоих путей, deny при совпадении любого.
7. **Не эквивалентны**: действуют только `Edit(путь)`; правила `Write(путь)` бесполезны и в allow, и в deny. Вводящие в заблуждение, вреда не наносят, пока рядом есть парные `Edit(путь)`.
8. **Подтверждено**.
9. **Работает** с `allow: [WebSearch]` и `--tools WebSearch`; запрос дословный на уровне вызова инструмента.
10. **Подтверждено, что `-P` нужен**: без него код из workspace выполняется на хосте. Задача 2 верна.

Влияние на задачи 4–8: **структура не меняется**, нужны уточнения.
- Задачи 4, 5: allow только `Edit(...)`, не `Write(...)`; пары `Write(...)` в новых файлах не нужны; для PO `Edit(./docs/factory/*/spec.md)` и `Edit(./tasks/*.md)` (без подпапок в `tasks/`). В Read-фильтре нет нужды: Read и так разрешён.
- Задача 5: шаблоны сверять с `is_test_path` без учёта регистра.
- Задача 6: deny только `Edit(...)`; существующие `Write(...)` в `config/` можно не трогать (мёртвые, но безвредные), удалять их — отдельным решением.
- Задача 7: вызов с одним `WebSearch` без доступа к файлам возможен; в `permissions.allow` нужно явное `WebSearch`; `mode: standard` добавляется самим инструментом.
- Не проверено (не входило в список): поведение на регистрозависимой ФС в контейнере; что видит сам поисковый сервис; поведение с `--allowedTools`/`--append-system-prompt-file` (в пробах не использовались); неоднозначное поведение модели не влияет на выводы, так как сверялись и `permission_denials`, и файлы.

Дословный отказ `WebSearch` без allow: «Permission to use WebSearch has been denied because Claude Code is running in don't ask mode.» Ответ при allow сохранён в `out/W1.json` песочницы.

### Этап 1. Дыры на хосте, не требующие Docker

**1. `copy_back` отклоняет папки окружений** (S)
- Приёмка: файл под `venv/`, `.venv/`, `node_modules/` на любой глубине не переносится и попадает в `violations`; обычные правки переносятся как раньше.
- Проверка: `venv/bin/pytest tests/test_orchestrator_workspace.py`.
- Зависимости: E1. Файлы: `infrastructure/workspace.py`, `tests/test_orchestrator_workspace.py`.

**2. MCP-сервер не импортирует код из рабочей папки** (S)
- Приёмка: сервер запускается с `-P` (флаг уже добавлен в E1, нужен тест с подложенным `orchestrator/`); тест запускает команду из `mcp.json` в папке с подложенным `orchestrator/`, и подложенный код не выполняется.
- Проверка: `venv/bin/pytest tests/test_orchestrator_launch.py tests/test_make_tests_server.py`.
- Зависимости: E1. Файлы: `infrastructure/llm/claude.py`, `tests/test_orchestrator_launch.py`.

**3. Git оркестратора без hooks проекта** (S, В8)
- Приёмка: все git-команды в целевом проекте идут с `-c core.hooksPath=/dev/null`; тест с настоящими `commit` и `switch` показывает, что подложенные hooks не сработали.
- Проверка: `venv/bin/pytest tests/test_orchestrator_workspace.py`.
- Зависимости: E1. Файлы: `infrastructure/local_ports.py`, тесты, `docs/development.md`.

**Контрольная точка A**: `make check`, `make mutation-llm`, ревью человеком.

### Этап 2. Настройки ролей

**4. Свои настройки PO** (M)
- Приёмка: `config/po-settings.json` без голых `Edit`/`Write`, запись только по таблице; общие запреты сохранены; PO получает именно этот файл.
- Проверка: `venv/bin/pytest tests/test_orchestrator_launch.py tests/test_orchestrator_workspace.py`.
- Зависимости: 0. Файлы: `config/po-settings.json`, `llm/claude.py`, два тестовых файла, спецификация §9.

**5. Свои настройки QA, по этапам** (M, В1; удаление `settings.json` требует одобрения)
- Приёмка: этапы tests и mutation пишут только тестовые пути, acceptance — по решению В1; тест сверяет шаблоны с `is_test_path`; `config/settings.json` удалён.
- Проверка: то же.
- Зависимости: 4. Файлы: `config/qa-settings.json`, `config/qa-acceptance-settings.json`, `llm/claude.py` (в `launch` передаётся этап), тесты, `scripts/step0_selftest.py`.

**6. Ужесточение Developer и Reviewer, общие запреты** (S, В9)
- Приёмка: всем ролям deny `Bash` и `WebFetch`; Developer не пишет `tasks/`, `docs/factory/` (настройки и `copy_back`); Reviewer не имеет allow на запись.
- Зависимости: 1, 5. Файлы: `config/*.json`, `infrastructure/workspace.py`, тесты.

**7. Поиск по согласию человека** (M, при необходимости разделить; В10)
- Приёмка: без согласия на точный запрос поиск не выполняется; у PO и остальных ролей нет `WebSearch` и `WebFetch`; вызов поиска не видит файлов проекта.
- Проверка: `make check`, `make mutation`, `make mutation-llm`.
- Зависимости: 0, 4, 6. Файлы: `application/graph.py`, `domain/replies.py`, `llm/claude.py`, `agents/po.md`, тесты, спецификация §9, `docs/factory-workflow.md`.

**8. Второй слой: проверка путей на приёмке** (M)
- Описание: проверки перед коммитом остаются; добавить недостающую для этапа `acceptance`.
- Приёмка: изменение вне разрешённого QA на приёмке останавливает запуск с путями; 100% покрытие графа сохранено.
- Проверка: `make mutation`.
- Зависимости: 5. Файлы: `application/graph.py`, `tests/test_orchestrator_graph.py`, `docs/factory-workflow.md`, спецификация §15.

**Контрольная точка B**: `make check`, `make mutation`, `make mutation-llm`; человек запускает `make evals` для po и qa; ревью.

### Этап 3. Контейнер для тестов

**9. Запуск контейнера** (M)
- Приёмка: argv содержит все флаги и лимиты из раздела выше; тайм-аут вызывает `docker kill`; каждый сбой инфраструктуры даёт `SandboxError`, а не результат тестов.
- Проверка: `venv/bin/pytest tests/test_container.py` (поддельный `docker` в PATH).
- Зависимости: E1. Файлы: `infrastructure/container.py`, `tests/test_container.py`, `pyproject.toml` (mutation).

**10. Безопасное чтение `/out`** (S)
- Приёмка: symlink, не-файл и файл сверх лимита не читаются; битый или отсутствующий отчёт — ошибка, а не успех.
- Проверка: `venv/bin/pytest tests/test_container.py tests/test_make_tests.py`.
- Зависимости: 9. Файлы: `infrastructure/container.py`, `scripts/make_tests.py`, тесты.

**11. Dockerfile и команда сборки образа** (M, сборка и скачивание базового образа требуют одобрения человека)
- Приёмка: базовый образ закреплён по digest, код проекта в образ не попадает; команда сборки показывает, что будет установлено, и ждёт подтверждения; отсутствующий или устаревший образ даёт ошибку с этой командой.
- Проверка: тесты с поддельным `docker`; человек один раз собирает образ пилота и прогоняет в нём тесты и mutmut.
- Зависимости: 9, решения В2, В3. Файлы: `docker/test.Dockerfile`, `scripts/build_image.py`, `infrastructure/container.py`, тесты, `docs/development.md`.

**12. `make_tests` только в контейнере** (M)
- Приёмка: `developer_run`, `--full` и MCP-сервер не запускают pytest на хосте; symlink проекта не разыменовываются при копировании; без Docker — ошибка, счётчик прогонов не уменьшается.
- Проверка: `venv/bin/pytest tests/test_make_tests.py tests/test_make_tests_server.py tests/test_role_evals.py` (в тестах подмена runner в `tests/conftest.py`).
- Зависимости: 10, 11. Файлы: `scripts/make_tests.py`, `make_tests_server.py`, `tests/conftest.py`, тесты (при росте разделить: CLI и сервер).

**13. Ошибка инфраструктуры не расходует попытку** (S)
- По В11: Docker и образ проверяются при `start`/`resume`/`retry`, до вызова агентов, с понятным сообщением.
- Приёмка: `check_new_tests_fail` и `verify_code` поднимают `SandboxError`; `attempts` не меняется, `retry` повторяет этап. Повтор этапа заново вызывает агента: это записано в документах (В11).
- Проверка: `make mutation`.
- Зависимости: 12. Файлы: `infrastructure/local_ports.py`, тесты графа и портов, `docs/factory-workflow.md`.

**14. Mutation testing в контейнере** (M)
- Приёмка: все вызовы mutmut идут в контейнере с записываемой копией в tmpfs; оценка и список выживших читаются из `/out` по правилам задачи 10; `python_for` удалён, python из venv проекта на хосте не запускается нигде.
- Проверка: `venv/bin/pytest tests/test_orchestrator_mutation.py`; человек прогоняет mutation на пилоте.
- Зависимости: 12. Файлы: `infrastructure/local_ports.py`, `scripts/mutation_in_container.py`, `scripts/make_tests.py`, тесты.

**14а. Hooks проекта в контейнере** (M, при необходимости разделить; В13)
- Описание: после работы агента hooks запускаются на изменённых файлах в контейнере без сети и токена, на одноразовой копии; их инструменты ставятся в образ при сборке.
- Приёмка: обратно берутся только изменения в пределах прав этапа, остальное попадает в отчёт; после форматирования тесты повторяются до commit; hook, который не смог отработать, останавливает запуск с сообщением, а Developer получает только отфильтрованный вывод.
- Проверка: `make check`, `make mutation`; человек прогоняет на проекте с formatter.
- Зависимости: 3, 11, 12, 14. Файлы: `infrastructure/container.py`, `infrastructure/local_ports.py`, `application/graph.py`, `docker/test.Dockerfile`, тесты, спецификация §9, `docs/factory-workflow.md`.

**15. `/factory` устарел** (S, В7)
- Приёмка: skill помечен deprecated и при вызове только сообщает об этом и называет замену (`python -m orchestrator`); код не удаляется; тесты guard проходят.
- Проверка: `venv/bin/pytest tests/test_developer_guard.py`; ревью текста.
- Зависимости: нет. Файлы: `.claude/skills/factory/SKILL.md`, `docs/architecture.md`, `docs/development.md`.

**Контрольная точка C**: `make check`, `make mutation`, `make mutation-llm`, context refresh/verify; ручной прогон на пилоте с Docker и с остановленным Docker; ревью.

### Этап 4. Самопроверка и документы

**16. Selftest: контейнер, без токенов** (M)
- Приёмка: из кода внутри настоящего контейнера нет сети, нет токена и переменных хоста, исходники не записываются; подложенный в `/out` symlink не читается; без Docker проверка падает, а не пропускается.
- Проверка: тесты разбора результатов; человек запускает `make selftest`.
- Зависимости: 14. Файлы: `scripts/step0_selftest.py`, `tests/test_step0_selftest.py`.

**17. Selftest: роли** (M, тратит токены, запускает человек; примерно 5–6 вызовов вместо 3)
- Приёмка: PO, QA, Developer, Reviewer получают отказ на запись вне своей работы и успешно пишут своё; `WebSearch` есть только в вызове поиска после согласия человека, `WebFetch` и `Bash` нет ни у кого; Developer не видит тесты. Невыполненная попытка считается провалом проверки.
- Проверка: `venv/bin/pytest tests/test_step0_selftest.py`, затем `make selftest`.
- Зависимости: 7, 16. Файлы: `scripts/step0_selftest.py`, `tests/test_step0_selftest.py`.

**18. Evals под новые ограничения** (S, запуск тратит токены)
- Приёмка: известное ограничение «код исполняется на хосте» убрано; evals требуют образ и без него дают `ERROR`; `make evals` проходит.
- Зависимости: 14. Файлы: `scripts/role_evals.py`, `scripts/eval_fixture.py`, `tests/test_role_evals.py`, `docs/development.md`.

**19. Документы, спецификация, context** (M, правки спецификации одобряет человек)
- Приёмка: спецификация §9, §12, §14, §15, `factory-rules.md` (7, 8), `factory-workflow.md`, `architecture.md`, `development.md`, `AGENTS.md`, `README.md`, `context.md` согласованы; в §14 перенесено только то, что действительно проверено; статус E2 обновлён.
- Проверка: `make context-refresh SKILL_DIR=…`, `make context-verify SKILL_DIR=…`.
- Зависимости: 15, 17, 18. Файлы: перечисленные и `docs/epics.md`, `context/*.md`.

**Контрольная точка F (финал)**: `make check`, обе mutation-проверки, `make selftest`, `make evals`; пять критериев приёмки E2 по очереди.

Параллелить: 1, 2, 3 между собой; этап 2 и задачи 9–10. Остальное последовательно (`llm/claude.py`, `local_ports.py`, `step0_selftest.py` общие).

## Что одобряет человек

- Запуски с токенами: задача 0, `make selftest`, `make evals`.
- Скачивание базового образа, `docker build` и каждая пересборка.
- Удаление `config/settings.json` и `python_for`.
- Изменения спецификации: web search для PO (расширяет §9); убрать `Agent` из эскиза `--tools` в §9 (расходится с фабричным правилом 10); схема монтирования §9 (В4); настройки по ролям вместо описанных в §9; `SandboxError` и проверка путей на приёмке в §15; уточнение §12 (что проверяет selftest) и §14.
- Все решения В1–В12, commit и push.

## Риски

| Риск | Влияние | Меры |
|---|---|---|
| Scoped allow или `WebSearch` ведут себя не как в документации | высокое | задача 0 до изменения настроек; selftest проверяет и отказ, и успешную запись |
| Новый путь запуска кода на хосте остаётся незамеченным (venv, hooks, `sys.path`) | высокое | задачи 1–3, 14; ревью по таблице хостовых запусков |
| Обновление Claude Code меняет разбор правил | высокое | `make selftest` после обновления |
| Web search PO уносит код или секреты проекта в поисковый запрос | высокое | решение В10; поиск виден в журнале |
| Сбой Docker принимается за красный тест и расходует попытки или подтверждает «тесты падают» | высокое | `SandboxError`, задачи 9, 13 |
| Код в контейнере читает тесты и подделывает отчёт (спецификация §13) | среднее | контейнер это не решает; ревьюер |
| Сборка образа с сетью выполняет код сторонних пакетов | среднее | сборка только по одобрению; закрепление версий — E8, запрет изменений — E9 |
| mutmut или тесты пилота не работают с read-only и без сети | среднее | проверка в задаче 11, до задач 12 и 14 |
| `/out` без лимита во время прогона заполняет диск | низкое | лимит при чтении, тайм-аут (В6) |
| Монтирование временных папок macOS в Docker Desktop | низкое | проверка в задаче 11, не проверено |
| `make check` зелёный на подмене, а настоящий `docker` не работает | среднее | задача 16 и ручной прогон на контрольной точке C |
| Лицензия Docker Desktop для компании | не оценено | В12 |

## Вопросы

- **В1. Принята рекомендация.** QA на приёмке по промпту пишет Bug-задачи в `tasks/`, а E2 говорит «QA только тесты». *Рекомендация:* считать Bug-файлы частью работы QA на этапе acceptance: отдельные настройки этапа (`./tasks/*.md` и тесты). Изменить формулировку E2.
- **В2. Решено:** образ собирает фабрика после согласия человека; общий Dockerfile фабрики, зависимости из `pyproject.toml` проекта, метка — хэш.
- **В3. Принята рекомендация.** Базовый образ и версия Python. *Рекомендация:* официальный `python:<версия проекта>-slim` по digest.
- **В4. Решено:** код и тесты монтируются раздельно, как в §9: `/app` без тестов и `/tests`, оба только на чтение. Настройки pytest поставляет фабрика.
- **В5. Принята рекомендация.** 30 минут из «Decided» против `TIMEOUT = 300` и `AGENT_TIMEOUT = 1800` (5 прогонов внутри одного запуска агента). Тайм-аут вызова MCP-инструмента не проверен. *Рекомендация:* 30 минут как жёсткий потолок контейнера и mutation; для одного прогона `make_tests` оставить 300 секунд.
- **В6. Принята рекомендация.** Лимит размера `/out`. *Рекомендация:* 5 МБ на файл при чтении; квоту во время прогона в v1 не делать.
- **В7. Решено:** skill `/factory` помечается устаревшим (deprecated) и не запускается; возможна доработка позже.
- **В8. Решено:** для git-команд фабрики на хосте hooks отключены.
- **В9. Решено:** Developer не может изменять `tasks/` и `docs/factory/`, читать может.
- **В10. Решено:** PO показывает пользователю точный поисковый запрос; поиск выполняется только после согласия. Способ (утверждён, включая отдельный вызов только для поиска): PO сам не ищет, а возвращает запросы; гейт спрашивает человека; отдельный вызов только с `WebSearch`, без доступа к файлам проекта, выполняет одобренное; результаты (недоверенные) передаются PO.
- **В11. Решено:** если Docker недоступен, фабрика сообщает об этом сразу при запуске, до вызова агентов, и просит установить или запустить его.
- **В12. Решено:** проверка лицензии не блокирует работу; в README пишется, что компаниям нужно проверить лицензию Docker Desktop.

- **В13. Решено:** hooks проекта запускаются в контейнере (задача 14а); на хосте они отключены.

## Вне объёма

Линтер, type check и build целевого проекта (TODO в `local_ports`), отчёт с `case/expected/actual` из §9, прокси пакетов (E8), запрет изменения зависимостей (E9), чтение кода QA на этапе тестов до кода.
