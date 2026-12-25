# RR-05a. Чанки Python

**Тип — код.** Зависит от RR-02b.

## Цель

Python-файл делится на функции, классы, методы и остальной код с точными строками.

## Читать

`domain/retrieval.py`.

## Менять

Новые `infrastructure/retrieval/split.py`, `infrastructure/retrieval/chunks_python.py`, `tests/test_retrieval_chunks_python.py`.

## Контракт

```python
# split.py — общий для всех языков
def make_chunks(source: SourceFile, start_line: int, end_line: int,
                symbol: str, kind: str) -> list[Chunk]: ...
# chunks_python.py
def python_chunks(source: SourceFile) -> list[Chunk]: ...   # по (start_line, part)
```

Концы строк: и `make_chunks`, и `python_chunks` сначала делают `text = source.text.replace("\r\n", "\n").replace("\r", "\n")` и дальше работают только с `text` (иначе номера строк `ast` и `split` расходятся на одиночном `\r`). `file_sha` не меняется.

`make_chunks`: берёт строки `text.split("\n")[start_line-1:end_line]`. Только пробелы → `[]`. Если текст не длиннее `MAX_TEXT_BYTES` → один чанк. Иначе копит целые строки до лимита; строка длиннее лимита режется по символам (символ UTF-8 не разрывается). `part` = 0, 1, 2…; у каждого куска свои `start_line`/`end_line`; куски без перекрытия.

`python_chunks` (только `ast.parse`, ничего не исполнять):

- Определения — `FunctionDef`, `AsyncFunctionDef` (kind `function`), `ClassDef` (kind `class`).
- Начало определения = минимум из `node.lineno` и строк декораторов; конец = `node.end_lineno`.
- Рекурсия только в тела модуля и классов. Вложенная в функцию функция остаётся внутри родителя.
- `symbol` = имена через точку: `Class.method`.
- Строки модуля, не занятые определениями, → непрерывные куски kind `module`, symbol `""`. Строки класса, не занятые его методами и вложенными классами, → непрерывные куски kind `class`, symbol класса.
- `SyntaxError` или `ValueError` при разборе → весь файл: `make_chunks(source, 1, N, "", "module")`.

## Тесты

1. Файл: `import os` / пустая / `@dec` / `def f():` / `    return 1` / пустая / `async def g():` / `    pass` → чанки `(1,2,"","module")`, `(3,5,"f","function")`, `(7,8,"g","function")`.
2. `class A:` / `    x = 1` / `    def m(self):` / `        def inner(): pass` / `        return inner` / `    y = 2` → `(1,2,"A","class")`, `(3,5,"A.m","function")`, `(6,6,"A","class")`; чанка `inner` нет.
3. Функция из 300 строк `    x = "` + 30 букв + `"` → несколько чанков, каждый ≤ 3000 байт, `part` 0..n-1, диапазоны подряд без дыр и пересечений, `chunk_id` разные.
4. Одна строка из 5000 букв `я` → куски ≤ 3000 байт, склейка равна исходной строке.
5. `def broken(:` → один чанк `("", "module")`.
6. Пустой файл → `[]`. Два вызова на одном входе дают равные списки.
7. Файл с `raise SystemExit` на верхнем уровне разбирается без выхода.
8. Текст `"x = 1\rdef f():\r\n    pass\n"` → чанки `(1,1,"","module")`, `(2,3,"f","function")`; content второго — `"def f():\n    pass"`.

## Проверка

```bash
venv/bin/pytest tests/test_retrieval_chunks_python.py
make check
```

## Не делать

Markdown, Kotlin, чтение файлов с диска.

## Результат реализации 2026-12-17

Готова к проверке человеком. Реализованы общий UTF-8 splitter и AST-чанкер Python. В Linux dev-контейнере Python 3.12.16 прошёл 21 целевой тест чанкинга и квалификации парсера; покрытие строк и ветвей `split.py` и `chunks_python.py` — 100%. Полный `make check` прошёл — 5762 теста, 2 пропуска, покрытие графа 100%, Bandit и проверки безопасности логов прошли.
