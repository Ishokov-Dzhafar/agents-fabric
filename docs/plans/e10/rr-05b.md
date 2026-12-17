# RR-05b. Чанки Kotlin

**Тип — код.** Зависит от RR-05g и RR-07.

**Статус на 2026-12-17 — заблокирована, реализация не начата.** В `main` (`c2e6e58`) RR-04 уже доступна; отсутствуют RR-07 и её зависимость RR-06; `infrastructure/retrieval/project.py` и `reindex` ещё не созданы. RR-05g квалифицирована вместе с RR-05a и готова к проверке человеком. По решению пользователя RR-05b целиком отложена до устранения блокеров, включая реализацию самого чанкера.

## Цель

`.kt` и `.kts` делятся на функции, классы, конструкторы и объекты.

## Читать

`rr-05g.md` (вывод парсера в конце — источник имён узлов), `infrastructure/retrieval/split.py`, `chunks_python.py` (тот же принцип), `project.py`.

Если в конце `rr-05g.md` нет вывода парсера — остановись. Имена узлов не угадывать.

## Менять

Новые `infrastructure/retrieval/chunks_kotlin.py`, `tests/test_retrieval_chunks_kotlin.py`; в `project.py` добавить `.kt`, `.kts` в `chunk_file`.

## Контракт

```python
def kotlin_chunks(source: SourceFile) -> list[Chunk]: ...
```

- Определения: функции (включая extension), классы и интерфейсы, `object`, `companion object`, вторичные конструкторы. Первичный конструктор входит в чанк заголовка класса.
- Функции и конструкторы — kind `function`; классы и объекты — kind `class`.
- `symbol`: имена через точку; extension — `String.ext`; companion без имени — `C.Companion`; конструктор — `C.constructor`.
- Аннотации входят в диапазон определения.
- Рекурсия только в тела классов и объектов. Остальное — куски `module`/`class`, как в Python.
- `tree.root_node.has_error` → весь файл одним набором `make_chunks(source, 1, N, "", "module")`.
- Парсеру отдавать `source.text` после той же замены `\r\n` и `\r` на `\n`, что в `make_chunks`.
- Всегда `make_chunks`. Проект не компилировать и не исполнять. Регулярные выражения для разбора не использовать.

## Тесты

1. Текст из `rr-05g.md` → symbols `C`, `C.constructor`, `C.Companion`, `C.Companion.make`, `O`, `String.ext` с точными строками.
2. `}` в строке и в комментарии не обрывает функцию.
3. Многострочное объявление `fun f(\n a: Int,\n b: Int\n)` — один чанк с первой строки.
4. `fun broken( {` → один чанк `module`.
5. `.kts` с `println(1)` на верхнем уровне → чанк `module`.
6. `reindex` смешанного проекта: находятся и Python, и Kotlin, с верными строками.

## Проверка

```bash
venv/bin/pytest tests/test_retrieval_chunks_kotlin.py tests/test_retrieval_project.py
make check
```

## Открытый вопрос перед реализацией

В строке 3 исторического компактного примера RR-05g находятся и `companion object`, и `fun make()`. При выделении каждого символа через построчный `make_chunks` получаются одинаковые `start_line`, `content` и `part=0`. Поскольку `Chunk.chunk_id` не включает `symbol`, идентификаторы совпадут. До реализации требуется согласовать представление объявлений на общей строке, допустимость пересечения диапазонов и уникальность идентификаторов. Решение пока не принято.
