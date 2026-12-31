<p align="center">
  <img src="docs/assets/codefab-logo-cyan.svg" alt="Codefab — Code Cube logo" width="480">
</p>

# Agents Fabric

Agents Fabric — мультиагентная фабрика разработки на Python и LangGraph. Она проводит запрос через спецификацию, задачи, тесты, реализацию, mutation testing и независимое ревью до pull request и приёмки фичи. Человек одобряет этапы, разрешает push и выполняет merge.

Управление идёт через CLI. Состояние сохраняется в SQLite, поэтому после остановки можно продолжить тот же запуск. Задачи выполняются последовательно, каждая в отдельной Git-ветке.

## Роли и возможности

| Роль | Ответственность |
|---|---|
| PO | Уточняет запрос, пишет спецификацию и разбивает её на задачи с зависимостями |
| QA | Пишет тесты по контракту, усиливает их после mutation testing и проводит итоговую приёмку |
| Developer | Реализует задачу и проверяет код через `make_tests` в рабочей копии без тестов и `.git` |
| Reviewer | Проверяет изменения по спецификации и возвращает вердикт с замечаниями |

Порядок этапов, проверки, повторы и остановки задаёт оркестратор. Файловые инструменты проверяют права роли на каждый вызов. Тесты, mutation testing и объявленный форматтер целевого проекта выполняются в Docker без сети и токенов.

Реализованы полный CLI-флоу с ручными гейтами, адаптеры Claude CLI и Codex CLI, API-клиенты Reviewer для Anthropic, OpenAI и Gemini, а также локальный поиск по репозиторию. Допуск модели требует успешных self-test и evals. Telegram и автоодобрение этапов остаются в планах. Статус реализации и доступность адаптера сами по себе не подтверждают успешное прохождение полного цикла на реальных агентах.

## Быстрый старт

### 1. Подготовить фабрику

Понадобятся Python 3.12+, Git, GitHub CLI `gh`, работающий Docker и авторизованный Claude CLI либо Codex CLI. Установку зависимостей и сборку образов выполняет человек с разрешением на изменение окружения. Команды ниже запускаются из каталога фабрики.

```bash
git clone https://github.com/Ishokov-Dzhafar/agents-fabric.git
cd agents-fabric
make install
source venv/bin/activate
```

Для первого запуска далее используется Claude CLI и модель `sonnet` из поставляемого списка. Авторизуйте CLI и `gh` под своей учётной записью до запуска фабрики.

### 2. Подготовить целевой проект

В примере фабрика и целевой проект находятся в отдельных репозиториях. Для примера целевой проект расположен в `/absolute/path/my-project`, код лежит в `app/`, тесты — в `tests/`.

- Настройте Git-репозиторий с начальным коммитом, remote `origin`, доступом на push и GitHub PR. У default-ветки должен быть upstream, а `origin/HEAD` должен указывать на неё. При необходимости выполните в целевом репозитории `git remote set-head origin --auto`.
- Добавьте в `pyproject.toml` сведения о Python, зависимости, настройки mutmut и разрешённых провайдеров. Если файл уже существует, дополните его таблицы.
- Опишите правила проекта в его `AGENTS.md`. Этот файл передаётся ролям вместе с общими правилами фабрики. Согласуйте правила с разделением обязанностей QA и Developer.

Минимальные настройки для проекта с пакетом `app/` выглядят так.

```toml
[project]
name = "my-project"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = []

[dependency-groups]
test = []

[tool.mutmut]
source_paths = ["app/"]
pytest_add_cli_args_test_selection = ["tests/"]

[tool.factory.llm]
providers = ["claude", "codex"]
```

Укажите реальные runtime-зависимости в `project.dependencies`, зависимости тестов — в группе `test`. Pytest и mutmut добавляются при сборке образа. Пути `app/` и `tests/` замените на пути своего проекта. Для контейнерного запуска поддерживается импорт кода от корня проекта, раскладка `src/` пока не поддерживается.

### 3. Собрать образы и допустить модель

Создайте тестовый образ целевого проекта. Его тег определяется именем каталога проекта.

```bash
venv/bin/python scripts/build_image.py /absolute/path/my-project \
  --image factory-test:my-project
make selftest-container PROJECT=/absolute/path/my-project
```

Сборщик показывает базовый образ и устанавливаемые пакеты, затем ждёт ввода `yes` в терминале. Он скачивает зависимости. Базовый Python-образ закреплён digest в `docker/test.Dockerfile`. После изменения зависимостей или Dockerfile образ нужно пересобрать.

Для допуска CLI-модели дополнительно нужен образ фикстуры evals с тегом `factory-test:project`. Выберите свободный каталог для фикстуры.

```bash
venv/bin/python scripts/role_evals.py --fixture-dir /tmp/factory-evals-fixture
venv/bin/python scripts/build_image.py /tmp/factory-evals-fixture/project \
  --image factory-test:project

export FACTORY_MODEL=sonnet
export FACTORY_SELFTEST_MODEL="$FACTORY_MODEL"
make selftest
make evals PROVIDER=claude
```

**Self-test CLI и evals вызывают реальные модели и расходуют токены.** Оба прогона должны завершиться успешно для одной модели и версии клиента. Записи допуска хранятся в `.runs/qualification/` и действуют 30 дней. После обновления клиента потребуется новый допуск. Для Codex используйте `PROVIDER=codex` и `FACTORY_MODEL=gpt-6.1-sol`, сохранив равенство `FACTORY_SELFTEST_MODEL` и `FACTORY_MODEL`.

### 4. Запустить фичу

```bash
export FACTORY_MODEL=sonnet
venv/bin/python -m orchestrator start --provider claude \
  /absolute/path/my-project notes-api \
  "Добавить создание и получение заметки через API"
```

Команда выполняет шаги до первой остановки и печатает JSON с `thread`, `status`, `reason` и `interrupt`. Сохраните идентификатор `thread`. В следующих примерах замените `THREAD_ID` своим значением.

```bash
venv/bin/python -m orchestrator status THREAD_ID
venv/bin/python -m orchestrator resume THREAD_ID answer "Ответ на вопрос PO"
venv/bin/python -m orchestrator resume THREAD_ID accept
venv/bin/python -m orchestrator resume THREAD_ID rework "Уточнить обработку ошибок"
```

На каждом гейте смотрите `interrupt.gate` и `interrupt.takes`. После одобрения push фабрика отправляет ветку и создаёт PR. Выполните merge на GitHub и ответьте `accept` на гейте merge, чтобы перейти к следующей задаче. После последней задачи фабрика запускает приёмку фичи.

## Как устроен флоу

Фабрика проходит цикл ниже. Каждая задача получает свою ветку и PR. Ромб с `✋` означает решение человека через `resume`.

```mermaid
flowchart LR
    PO["PO — спецификация и задачи"] --> TASK["Цикл задачи"]
    TASK -->|есть следующая задача| TASK
    TASK -->|все задачи выполнены| ACCEPT["Приёмка фичи"]
    ACCEPT -->|Bug-задачи| TASK
    ACCEPT -->|принято| DONE["Готово"]
```

Цикл задачи включает тесты QA, реализацию Developer, mutation testing, Reviewer и PR. Из очереди выбирается задача с минимальным id среди тех, чьи зависимости выполнены. Если оставшиеся задачи заблокированы, запуск эскалируется человеку. При создании ветки оркестратор коммитит спецификацию и задачи, если эти документы ещё не закоммичены.

Подробности каждого участка можно раскрыть отдельно. Источник переходов — граф оркестратора. [Реализация workflow](application/graph.py).

<details>
<summary><strong>1. Подготовка и PO</strong> — основа веток, вопросы, спецификация и задачи</summary>

```mermaid
flowchart TD
    START["start — проверить Docker и образ"] --> BASE{"На default-ветке?"}
    BASE -->|да| PO["PO — спецификация"]
    BASE -->|нет| BG{"✋ Выбрать основу"}
    BG -->|answer base| PO
    BG -->|answer main — переключение успешно| PO
    BG -->|переключение не удалось| BG
    PO -->|есть вопросы| Q{"✋ answer"}
    Q -->|ответ сохранён| PO
    PO -->|вопросы после 3 раундов| ESC["Эскалация"]
    PO -->|готово| SG{"✋ spec"}
    SG -->|rework| PO
    SG -->|accept| TASKS["PO — задачи и зависимости"]
    TASKS --> TG{"✋ tasks"}
    TG -->|rework| TASKS
    TG -->|accept| QUEUE["В очередь задач"]
```

`answer base` сохраняет текущую ветку как основу. `answer main` переключает проект на default-ветку и обновляет её. Если Git отказал в переключении, устраните причину и ответьте на гейте снова.

</details>

<details>
<summary><strong>2. QA пишет тесты</strong> — красные тесты, уже готовое поведение и пропуск задачи</summary>

```mermaid
flowchart TD
    QA["QA — тесты и проверка в Docker"] --> RESULT{"Результат"}
    RESULT -->|ошибка проверки| QA
    RESULT -->|зелёные, изменений нет| DOCS{"Есть новый коммит документов?"}
    DOCS -->|да — повтор QA| QA
    DOCS -->|нет| NEXT["Следующая задача"]
    RESULT -->|красные или зелёные с изменениями| PATHS{"Пути разрешены и есть изменения?"}
    PATHS -->|нет — повтор QA| QA
    PATHS -->|да| GATE{"✋ tests"}
    GATE -->|rework| QA
    GATE -->|accept — коммит тестов| GREEN{"Тесты уже были зелёными?"}
    GREEN -->|да| MUT["К mutation — Developer пропущен"]
    GREEN -->|нет| DEV["К Developer"]
```

Ошибка сбора, импорта или синтаксиса возвращает тесты QA. Успешный красный прогон подтверждает падение на поведении. Пропуск без PR допустим только при зелёных тестах, отсутствии изменений и нового коммита документов.

</details>

<details>
<summary><strong>3. Developer и Reviewer</strong> — реализация, проверка отчёта и независимое ревью</summary>

```mermaid
flowchart TD
    DEV["Developer — код и проверки"] --> RESULT{"Результат"}
    RESULT -->|проверки не прошли| RETRY["Повтор Developer"]
    RESULT -->|нужно вмешательство| ESC["Эскалация"]
    RESULT -->|успех| CODE{"✋ code"}
    CODE -->|rework| RETRY
    CODE -->|accept — коммит кода| MUT["К mutation"]
```

Провал проверок или запрещённые пути возвращают работу Developer с отчётом. Спор с задачей и новая зависимость приводят к эскалации.

```mermaid
flowchart TD
    REPORT{"После mutation<br/>Есть отчёт задачи?"} -->|да| REVIEW["Reviewer"]
    REPORT -->|нет| TESTS["Свежие тесты в Docker"]
    TESTS -->|провал| DEV["Повтор Developer"]
    TESTS -->|успех| REVIEW
    REVIEW -->|изменены файлы| ESC["Эскалация"]
    REVIEW -->|блокирующие замечания| DEV
    REVIEW -->|одобрено| RG{"✋ review"}
    RG -->|rework| RETRY["Повтор Reviewer"]
    RG -->|accept| PUSH["К разрешению push"]
```

При повторе Developer получает отчёт проверки или замечания Reviewer. Старый checkpoint без отчёта текущей задачи требует свежего прогона тестов. Ошибка Docker при обновлении отчёта сохраняет этап для `retry`. Источник отчёта привязан к текущей задаче, включая случаи, когда Developer был пропущен.

</details>

<details>
<summary><strong>4. Mutation testing</strong> — покрытие мутантами, усиление тестов и эквивалентность</summary>

```mermaid
flowchart TD
    MUT["Mutation testing"] -->|score ≥ 80%| REVIEW["К Reviewer"]
    MUT -->|нет мутантов| GAP{"✋ mutation_gap"}
    GAP -->|accept — без score| REVIEW
    GAP -->|rework| DEV["К Developer"]
    MUT -->|score < 80%| QA["К QA mutation"]
```

Гейт `mutation_gap` появляется, если изменённый непустой Python-код не покрыт запущенными мутантами. Перед Reviewer проверяется актуальность отчёта тестов, как показано выше.

```mermaid
flowchart TD
    QA["QA mutation"] --> CHECK{"Результат QA"}
    CHECK -->|некорректный| RETRY["Повтор QA"]
    CHECK -->|только claims| EQ{"✋ equivalent"}
    CHECK -->|тесты изменены| GATE{"✋ mutation_tests"}
    GATE -->|rework| RETRY
    GATE -->|accept — коммит тестов| TESTS{"Тесты прошли?"}
    TESTS -->|нет| DEV["К Developer"]
    TESTS -->|да, claims нет| MUT["К mutation"]
    TESTS -->|да, есть claims| EQ
    EQ -->|accept всех или выбранных| MUT
    EQ -->|reject| MUT
```

Запрещённые пути и отсутствие изменений и допустимых claims означают повтор QA. Ветка «только claims» доступна при зелёных тестах. QA получает фрагменты surviving mutants и обосновывает claims эквивалентности. При частичном `accept` остальные claims отклоняются. Одобрение учитывается, когда убит хотя бы один мутант и доля эквивалентных не превышает 30% всех мутантов. Возврат к Developer сбрасывает прежние одобрения.

Узлы «Повтор QA», «Повтор Developer», «Повтор Reviewer» и «К mutation» завершают показанный участок и передают управление указанному этапу. Общие лимиты попыток действуют и для этих переходов.

</details>

<details>
<summary><strong>5. Push, PR и merge</strong> — разрешение публикации и состояния pull request</summary>

```mermaid
flowchart TD
    PUSH{"✋ push"} -->|rework| DEV["К Developer"]
    PUSH -->|accept| PR["Push и создание или обновление PR"]
    PR --> MERGE{"✋ merge"}
    MERGE -->|merged| NEXT["Следующая задача"]
    MERGE -->|open и accept| MERGE
    MERGE -->|open или CI red и rework| DEV
    MERGE -->|CI red и accept| RETRY["Повтор Developer с отчётом CI"]
    MERGE -->|closed без merge| ESC["Эскалация"]
```

Фабрика публикует историю Reviewer вместе с PR. Merge выполняет человек на GitHub. После его ответа на гейте фабрика проверяет состояние PR. `rework` возвращает работу в ту же ветку и обновляет тот же PR.

</details>

<details>
<summary><strong>6. Приёмка фичи</strong> — повтор проверки и новые Bug-задачи</summary>

```mermaid
flowchart TD
    CHECK["Все тесты в Docker → QA-приёмка"] --> GATE{"✋ acceptance"}
    GATE -->|rework| CHECK
    GATE -->|accept| BUGS{"Есть Bug-задачи?"}
    BUGS -->|да| QUEUE["Добавить в очередь задач"]
    BUGS -->|нет| DONE["done"]
```

После выполнения новых Bug-задач фабрика снова переходит к приёмке.

</details>

<details>
<summary><strong>7. Остановки и восстановление</strong> — ошибки, лимиты и смена провайдера</summary>

```mermaid
flowchart TD
    RUN["Текущий этап"] -->|лимит или недоступность провайдера| WAIT["waiting_provider"]
    RUN -->|ошибка выполнения| FAIL["Checkpoint ошибки"]
    RUN -->|исчерпаны попытки или нужно вмешательство| ESC["escalated"]
    WAIT -->|resume или retry| REPEAT["Повтор сохранённого этапа"]
    WAIT -->|resume или retry с --provider| SWITCH["Проверить нового провайдера"]
    FAIL -->|устранить причину и retry| REPEAT
    ESC -->|устранить причину и retry| REPEAT
    ESC -->|retry с --provider и сохранённым resume_at| SWITCH
    SWITCH -->|разрешён и квалифицирован| REPEAT
    REPEAT --> RUN
```

| Общая ситуация | Поведение |
|---|---|
| Docker или образ недоступен до этапа | Команда завершается с кодом 2. Исправьте окружение и повторите команду |
| Повтор QA tests, Developer или QA mutation | До 3 автоматических попыток на соответствующий счётчик, затем эскалация |
| Человек отвечает `rework` | Сам ответ не расходует попытку |
| Лимит или недоступность провайдера | Сохраняется незавершённый этап, повторный вызов получает чистый контекст |
| Смена провайдера не прошла проверки | Команда завершается без смены профиля |
| Некорректный ответ на гейте | Выполнение остаётся на том же гейте |

На обычном ручном гейте используется `resume` с ответом из `interrupt.takes`. При технической ошибке сохраняется состояние для `retry`.

</details>

## Управление запуском

Все команды выполняются из каталога фабрики с теми же настройками каталогов состояния.

| Ситуация | Команда или действие |
|---|---|
| Узнать текущий гейт | `python -m orchestrator status THREAD_ID` |
| Принять этап или разрешить push | `python -m orchestrator resume THREAD_ID accept` |
| Вернуть этап на доработку | `python -m orchestrator resume THREAD_ID rework "Комментарий"` |
| Ответить на вопросы PO | `python -m orchestrator resume THREAD_ID answer "Ответ"` |
| Выбрать основу веток при запуске вне default-ветки | `resume THREAD_ID answer base` для текущей ветки или `resume THREAD_ID answer main` для default-ветки |
| Одобрить эквивалентных мутантов | `resume THREAD_ID accept` для всех или `resume THREAD_ID accept MUTANT_ID ...` для выбранных |
| Отклонить эквивалентность | `resume THREAD_ID reject` |
| Повторить незавершённый шаг после устранения ошибки | `python -m orchestrator retry THREAD_ID` |
| Продолжить после эскалации | Устранить причину и выполнить `retry THREAD_ID`, этап получит новый бюджет попыток |
| Повторить вызов после лимита или недоступности провайдера | `python -m orchestrator retry THREAD_ID` |
| Явно сменить провайдера на паузе `waiting_provider` или после эскалации с сохранённым `resume_at` | `python -m orchestrator retry --provider codex THREAD_ID` с разрешённой и квалифицированной моделью в `FACTORY_MODEL` |

`accept`, `answer` и `reject` принимают аргументы только в форме, предусмотренной конкретным гейтом. На обычном гейте `accept` пишется без комментария. `retry` применяется к ошибке, эскалации или паузе провайдера. На ручном гейте используется `resume`.

Состояние находится в `.runs/orchestrator.sqlite`, технические журналы — в `logs/debug.log` и `logs/errors.log`. Переменные `FACTORY_RUNS_DIR`, `FACTORY_QUALIFICATION_DIR` и `FACTORY_LOGS_DIR` задают другие каталоги. Checkpoint, временный контекст и отчёты могут содержать конфиденциальные данные. Когда целевой проект — сама фабрика, задайте `FACTORY_LOGS_DIR` вне репозитория.

## Где задаются модели

### Claude CLI и Codex CLI

Список разрешённых моделей принадлежит фабрике и хранится в `config/llm-models.toml`. Поставляемые настройки выглядят так.

```toml
[claude.claude]
allowed = ["haiku", "sonnet", "opus"]

[codex.codex]
allowed = ["gpt-6.1-sol"]
```

Конкретную модель выбирает `FACTORY_MODEL` в окружении процесса фабрики.

```bash
export FACTORY_MODEL=sonnet
```

Значение должно точно совпадать с элементом `allowed` и иметь действующий допуск self-test + evals для текущей версии клиента. Добавление имени в список само по себе не даёт допуск. Отсутствующий список или переменная, пустая либо запрещённая модель останавливают запуск.

В основном CLI-флоу (`start`, `resume`, `retry`) `FACTORY_MODEL` применяется ко всем ролям. Значение читается из окружения и при продолжении сохранённого запуска, поэтому смена переменной меняет используемую модель. Ролевая настройка моделей и effort описана в дизайне как целевая возможность. Для Codex дополнительно нужен закреплённый каталог `config/codex/<model>.json`, проверяемый по хешу. Сейчас закреплена `gpt-6.1-sol`, effort по умолчанию `medium`; сохранённый уровень из этого каталога (кроме `ultra`) передаётся вместо него.

### Политика целевого проекта

Разрешённых провайдеров задаёт человек в `pyproject.toml` целевого проекта.

```toml
[tool.factory.llm]
providers = ["claude", "codex"]
```

Без этой секции разрешён только Claude. `--provider` выбирает провайдера запуска, `--client` — его клиент. Если провайдер явно не указан, используется `FACTORY_CALLER`, а при отсутствии этой переменной — Claude. Текст задачи и файлы проекта не выбирают провайдера. Подмена endpoint проверяется по списку `endpoints` политики проекта.

### API-клиенты Reviewer

API-модель задаётся в `pyproject.toml` целевого проекта отдельно для провайдера.

```toml
[tool.factory.llm]
providers = ["claude", "codex", "gemini"]

[tool.factory.llm.models.codex.api]
reviewer = "<доступная вам модель с поддержкой structured output>"
```

| Профиль | Ключ в окружении фабрики |
|---|---|
| `--provider claude --client api` | `ANTHROPIC_API_KEY` |
| `--provider codex --client api` | `OPENAI_API_KEY` |
| `--provider gemini --client api` | `GEMINI_API_KEY` |

Для Anthropic и Gemini используются аналогичные таблицы `models.claude.api` и `models.gemini.api`. API-профили поддерживают только роль Reviewer на этапе `review`. Полный цикл с PO, QA и Developer требует CLI-профиля. Ключи передаются через окружение процесса фабрики. API-профилю тоже нужны self-test и evals, его self-test детерминированный и без вызова модели. Подробности квалификации доступны в руководстве разработки.

## Ограничения

- **Стек целевого проекта.** Исполняемые проверки ориентированы на Python, pytest и mutmut. Индекс репозитория поддерживает Python, Kotlin и Markdown, при этом Kotlin-поиск не добавляет поддержку выполнения Kotlin-тестов.
- **Контейнер.** Готовый актуальный образ обязателен до `start`. Код проекта не устанавливается как пакет. Настройки pytest проекта отключены, импорт идёт из `/app`. Сеть и внешние сервисы в тестовом контейнере недоступны. Зависимости образа принимаются как обычные требования пакетов, без URL, локальных путей, markers и `include-group`.
- **Попытки.** Developer получает 3 попытки, до 5 вызовов `make_tests` на каждую. У QA 3 попытки на проверку. PO может провести до 3 раундов уточнений. Исчерпание бюджета приводит к эскалации человеку.
- **Время.** Тестовый прогон ограничен 300 секундами, mutation testing и вызов CLI-агента — 30 минутами. Инфраструктурная ошибка Docker сохраняет состояние без расхода попытки.
- **Mutation testing.** Порог составляет 80% на изменённом коде. Для изменённых непустых Python-файлов без запущенных мутантов появляется гейт `mutation_gap`. Эквивалентность утверждает человек, она учитывается при наличии хотя бы одного убитого мутанта и доле утверждённых не более 30%.
- **Права ролей.** Developer работает без исходников тестов и Git-истории. QA получает контракт, интерфейсы и фрагменты мутантов. Агентам закрыты shell, удаление файлов, секреты и защищённые настройки. Новая зависимость и спор Developer с тестами требуют участия человека.
- **Git и GitHub.** Задачи идут по одной. Push требует одобрения, merge выполняет человек. Хуки целевого проекта отключены. Конфликты, diverged-ветки и восстановление после некоторых изменений PR требуют ручных действий.
- **Проверки качества.** Автоматические lint, type-check и build целевого проекта ещё не подключены. Объявленный форматтер выполняется в контейнере через `[tool.factory].format`. Полная машинная проверка DoR/DoD остаётся в планах.
- **Провайдеры.** Полный цикл реализован для Claude CLI и Codex CLI при успешном допуске. Gemini CLI, DeepSeek и Ollama как агенты фабрики пока не имеют адаптеров. Автоматическое переключение провайдера и отдельные провайдеры по ролям остаются за рамками текущего флоу.
- **Зрелость.** Telegram и накопительное автоодобрение пока не реализованы. Тесты с фальшивыми портами и квалификация отдельных ролей дают ограниченную оценку полного реального запуска.

## Поиск по репозиторию

Локальный индекс объединяет BM25 и векторный поиск в SQLite. Embeddings по умолчанию получает локальная Ollama с моделью `nomic-embed-text:latest` по адресу `127.0.0.1:11434`. После подготовки Ollama можно выполнить следующие команды.

```bash
venv/bin/python -m orchestrator retrieval index /absolute/path/my-project
venv/bin/python -m orchestrator retrieval search /absolute/path/my-project --diff /tmp/change.diff
venv/bin/python -m orchestrator retrieval explain /absolute/path/my-project \
  --error /tmp/error.txt --provider claude
```

`search` возвращает релевантные фрагменты, `explain` дополнительно вызывает Reviewer и расходует токены. При наличии индекса Developer автоматически получает до 8 фрагментов на этапе реализации. Отсутствие индекса или ошибка поиска позволяют продолжить разработку.

## Диагностика через `diagnose`

Команда запускает отдельный агентный цикл исследования ошибки или diff через Claude CLI и расходует токены подписки. Модель закреплена как `sonnet` в `infrastructure/agent/claude_step.py`, `FACTORY_MODEL` для этой команды не применяется. Политика проекта должна разрешать Claude, а список фабрики — `sonnet`. Проверка допуска self-test и evals в этой команде отсутствует.

```bash
export FACTORY_RUNS_DIR=/absolute/path/factory-diagnostic-runs
venv/bin/python -m orchestrator diagnose --max-total-tokens 300000 \
  /absolute/path/my-project --error-file /tmp/error.txt
```

Вместо `--error-file` можно передать `--diff-file`. Входной файл должен быть непустым обычным UTF-8-файлом размером до 64 КиБ. Каталог диагностического запуска и целевой проект должны находиться вне друг друга. До запуска подготовьте индекс через `retrieval index`, Ollama для векторного поиска и тестовый образ проекта. Индекс и образ не проверяются перед первым вызовом модели.

Агент выбирает действия из четырёх MCP-инструментов — `search_code_and_adr`, `read_symbol_context`, `run_readonly_check` и `save_patch_proposal`. Лимиты составляют 50 шагов и 300 000 токенов по умолчанию, бюджет токенов меняется через `--max-total-tokens` сразу после `diagnose`. Один вызов модели ограничен 300 секундами. Если полный расход токенов недоступен, цикл останавливается.

Перед сохранением предложения команда останавливается со статусом `awaiting_approval`. JSON-результат содержит причину остановки, число шагов, расход токенов, каталог `run` и ожидающий вызов `pending_call`. Журнал расхода находится в `usage.jsonl` внутри каталога запуска. Продолжение через `resume` не реализовано, предложение из `pending_call` человек сохраняет самостоятельно. Дополнительные ограничения описаны в руководстве. [Диагностическая команда](docs/development.md#diagnostic-command).

## Разработка фабрики и документация

Проверки и форматтер запускаются в Docker согласно правилам репозитория. `make check` объединяет ruff, проверку границ импортов, полный pytest с 100% line/branch coverage для `application/graph.py` и security-проверки. `make mutation` и `make mutation-llm` запускаются по условиям, установленным правилами репозитория. Реальные вызовы моделей в эти проверки не входят. [Когда запускать mutation testing](AGENTS.md#mutation-testing).

- [Спецификация и целевой дизайн](docs/dark-factory-design.md) — источник требований.
- [Руководство разработки](docs/development.md) — установка, образы, квалификация, CLI, диагностика и восстановление.
- [Правила фабрики](docs/factory-rules.md) и [описание workflow](docs/factory-workflow.md) — ограничения и переходы этапов.
- [Архитектура](docs/architecture.md) и [ADR](docs/adr/) — слои, интерфейсы и принятые решения.
- [Модель угроз](docs/security/threat-model.md) — изоляция и границы доверия.
- [Промпты ролей](agents/) и [шаблон задачи](tasks/template.md) — входные материалы агентов.
- [Индекс контекста кода](context/index.md) — навигация по реализации.
- [Эпики проекта](docs/epics.md) — статус и дальнейшие работы.
