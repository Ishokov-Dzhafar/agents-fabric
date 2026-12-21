# Что нового в Python 3.15

**Редактор:**: Хьюго ван Кеменаде

В этой статье описаны новые возможности Python 3.15 по сравнению с 3.14. Python 3.15 была выпущена 9 октября 2026 года. Полные сведения см. в [журнале изменений](https://docs.python.org/3.15/changelog.html#changelog).

> См. также
>
> [**PEP 790**](https://peps.python.org/pep-0790/) – График выпуска Python 3.15

## Краткое описание – Основные изменения в выпуске

Python 3.15 является последней стабильной версией языка программирования Python, включающей в себя изменения в самом языке, в реализации и в стандартной библиотеке. К числу наиболее значительных изменений относятся [ленивые импорты](#whatsnew315-lazy-imports), встроенные типы [frozendict](#whatsnew315-frozendict) и [sentinel](#whatsnew315-sentinel), [UTF-8 в качестве кодировки по умолчанию](#whatsnew315-utf8-default), [распаковка в генераторах](#whatsnew315-unpacking-in-comprehensions), а также [стабильный ABI для сборок с поддержкой свободной потокобезопасности](#whatsnew315-abi3t).

Изменения в библиотеке включают новый [пакет для профилирования](#whatsnew315-profiling-package) с [Tachyon](#whatsnew315-sampling-profiler) — статистическим профилировщиком с высокой частотой выборки, [больше цвета](#whatsnew315-more-color) в выводе командной строки, а также стандартные отмены поддержки и удаления устаревших функций, а также улучшения в удобстве использования и корректности.

Данная статья не претендует на то, чтобы предоставить полную спецификацию всех новых возможностей, а вместо этого предлагает удобный обзор. Для получения полных подробностей обратитесь к документации, такой как [Справочник по библиотеке](https://docs.python.org/3.15/library/index.html#library-index) и [Справочник по языку](https://docs.python.org/3.15/reference/index.html#reference-index). Чтобы понять полную реализацию и обоснование дизайна изменения, обратитесь к PEP, описывающему конкретную новую возможность; однако имейте в виду, что PEP обычно не обновляются после того, как возможность была полностью реализована.

См. [Переход на Python 3.15](#porting-to-python-3-15) для получения рекомендаций по обновлению с более ранних версий Python.

---

Улучшения интерпретатора:

- [**PEP 661**](https://peps.python.org/pep-0661/): [Добавление встроенного типа sentinel](#whatsnew315-sentinel)
- [**PEP 686**](https://peps.python.org/pep-0686/): [Python теперь использует UTF-8 в качестве кодировки по умолчанию](#whatsnew315-utf8-default)
- [**PEP 798**](https://peps.python.org/pep-0798/): [Распаковка в генераторах](#whatsnew315-unpacking-in-comprehensions)
- [**PEP 810**](https://peps.python.org/pep-0810/): [Явные ленивые импорты для ускорения времени запуска](#whatsnew315-lazy-imports)
- [**PEP 814**](https://peps.python.org/pep-0814/): [Добавление встроенного типа frozendict](#whatsnew315-frozendict)
- [**PEP 829**](https://peps.python.org/pep-0829/): [Файлы конфигурации запуска пакетов](#whatsnew315-startup-files)
- [Экспериментальный JIT-компилятор был значительно улучшен](#whatsnew315-jit)
- [Улучшенные сообщения об ошибках](#whatsnew315-improved-error-messages)

Значительные улучшения в стандартной библиотеке:

- [**PEP 799**](https://peps.python.org/pep-0799/): [Выделенный пакет для профилирования для организации инструментов профилирования Python](#whatsnew315-profiling-package)
- [**PEP 799**](https://peps.python.org/pep-0799/): [Tachyon: статистический профилировщик с высокой частотой выборки](#whatsnew315-sampling-profiler)
- [Больше цвета](#whatsnew315-more-color)

Новые возможности типизации:

- [**PEP 728**](https://peps.python.org/pep-0728/): [TypedDict с типизированными дополнительными элементами](#whatsnew315-typeddict)
- [**PEP 747**](https://peps.python.org/pep-0747/): [Аннотирование форм типов с помощью TypeForm](#whatsnew315-typeform)
- [**PEP 800**](https://peps.python.org/pep-0800/): [Дисъюнктивные базовые классы в системе типов](#whatsnew315-disjoint-base)

Улучшения C API:

- [**PEP 782**](https://peps.python.org/pep-0782/): [Новый C API PyBytesWriter для создания объекта bytes в Python](#whatsnew315-pybyteswriter)
- [**PEP 788**](https://peps.python.org/pep-0788/): [Защита от финализации в C API](#whatsnew315-c-api-interpreter-finalization)
- [**PEP 803**](https://peps.python.org/pep-0803/), [**820**](https://peps.python.org/pep-0820/), [**793**](https://peps.python.org/pep-0793/): [Стабильный ABI для сборок с поддержкой свободной потокобезопасности](#whatsnew315-abi3t) и связанный C API

Изменения в сборке:

- [**PEP 831**](https://peps.python.org/pep-0831/): [Указатели кадров включены по умолчанию для улучшения наблюдаемости на системном уровне](#whatsnew315-frame-pointers)

Изменения в выпуске:

- [Официальные 64-битные бинарные файлы для Windows теперь используют интерпретатор с хвостовыми вызовами](#whatsnew315-windows-tail-calling-interpreter)
- Официальные бинарные файлы для macOS теперь по умолчанию устанавливают поддержку свободной потокобезопасности

## Новые возможности

### [**PEP 810**](https://peps.python.org/pep-0810/): Явные отложенные импорты

Крупные приложения на Python часто страдают от медленного времени запуска. Значительным фактором, способствующим этой проблеме, является система импорта: при импорте модуля Python должен найти файл, прочитать его с диска, скомпилировать в байт-код и выполнить весь код верхнего уровня. Для приложений с глубокими деревьями зависимостей этот процесс может занимать секунды, даже если большая часть импортированного кода фактически не используется в ходе конкретного запуска.

Разработчики обходили эту проблему, перемещая импорты внутрь функций, используя [`importlib`](https://docs.python.org/3.15/library/importlib.html#module-importlib) для загрузки модулей по требованию или перестраивая код, чтобы избежать ненужных зависимостей. Эти подходы работают, но делают код более сложным для чтения и поддержки, разбрасывают инструкции импорта по всему кодовой базе и требуют дисциплины для их последовательного применения.

Python теперь предлагает более чистое решение через явные [`lazy`](https://docs.python.org/3.15/reference/simple_stmts.html#lazy) импорты с использованием нового мягкого ключевого слова `lazy`. Когда вы помечаете импорт как отложенный, Python откладывает фактическую загрузку модуля до первого использования импортированного имени. Это позволяет получить организационные преимущества от объявления всех импортов в начале файла, при этом оплачивая стоимость загрузки только для тех модулей, которые вы действительно используете.

Ключевое слово `lazy` работает как с инструкциями `import`, так и с `from ... import`. Когда вы пишете `lazy import heavy_module`, Python не загружает модуль немедленно. Вместо этого он создает легкий прокси-объект. Фактическая загрузка модуля происходит прозрачно при первом обращении к имени:

```
lazy import json
lazy from pathlib import Path

print("Starting up...")  # json и pathlib еще не полностью импортированы

data = json.loads('{"key": "value"}')  # json полностью импортируется здесь
p = Path(".")  # pathlib полностью импортируется здесь
```

Этот механизм особенно полезен для приложений, которые импортируют множество модулей на верхнем уровне, но могут использовать лишь подмножество из них в ходе конкретного запуска. Отложенная загрузка снижает задержку запуска без необходимости перестройки кода или использования условных импортов, разбросанных по всей кодовой базе.

В случае, если загрузка отложенно импортированного модуля завершается ошибкой (например, если модуль не существует), Python вызывает исключение в точке первого использования, а не во время импорта. Соответствующий трассировочный стек (traceback) включает как место, где к имени было обращено, так и исходную инструкцию импорта, что упрощает диагностику и отладку сбоя.

Для случаев, когда вы хотите включить отложенную загрузку глобально без изменения исходного кода, Python предоставляет опцию командной строки [`-X lazy_imports`](https://docs.python.org/3.15/using/cmdline.html#cmdoption-X) и переменную окружения [`PYTHON_LAZY_IMPORTS`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHON_LAZY_IMPORTS). Обе принимают два значения: `all` делает допустимые импорты на уровне модуля отложенными по умолчанию, а `normal` (значение по умолчанию) учитывает [`lazy`](https://docs.python.org/3.15/reference/simple_stmts.html#lazy) и [`module.__lazy_modules__`](https://docs.python.org/3.15/reference/datamodel.html#module.__lazy_modules__). [Ограничения отложенных импортов](https://docs.python.org/3.15/reference/simple_stmts.html#lazy-imports) применяются в обоих режимах. Функции [`sys.set_lazy_imports()`](https://docs.python.org/3.15/library/sys.html#sys.set_lazy_imports) и [`sys.get_lazy_imports()`](https://docs.python.org/3.15/library/sys.html#sys.get_lazy_imports) позволяют изменять и запрашивать этот режим во время выполнения.

Для более избирательного управления функция [`sys.set_lazy_imports_filter()`](https://docs.python.org/3.15/library/sys.html#sys.set_lazy_imports_filter) принимает вызываемый объект, который определяет, следует ли загружать конкретный модуль отложенно. Фильтр получает три аргумента: имя импортирующего модуля (или `None`), имя импортируемого модуля и список импортируемых имен (fromlist, или `None` для обычных импортов). Он должен возвращать `True`, чтобы разрешить отложенный импорт, или `False`, чтобы принудительно выполнить немедленную загрузку. Это позволяет использовать такие паттерны, как отложенная загрузка только модулей вашего собственного приложения при сохранении немедленной загрузки сторонних зависимостей:

```
import sys

def myapp_filter(importing, imported, fromlist):
    return imported.startswith("myapp.")
sys.set_lazy_imports_filter(myapp_filter)
sys.set_lazy_imports("all")

import myapp.slow_module  # отложенный (совпадает с фильтром)
import json               # немедленный (не совпадает с фильтром)
```

Сам тип прокси доступен как [`types.LazyImportType`](https://docs.python.org/3.15/library/types.html#types.LazyImportType) для кода, которому необходимо программно обнаруживать отложенные импорты.

Существуют некоторые ограничения на то, где можно использовать ключевое слово `lazy`. Отложенные импорты разрешены только на уровне модуля; использование `lazy` внутри функции, тела класса или блока `try`/`except`/`finally` вызывает [`SyntaxError`](https://docs.python.org/3.15/builtins/exceptions.html#SyntaxError). Ни звездочные импорты, ни импорты из `__future__` не могут быть отложенными (`lazy from module import *` и `lazy from __future__ import ...` оба вызывают `SyntaxError`).

Для кода, который не может использовать ключевое слово `lazy` напрямую (например, при поддержке версий Python старше 3.15, но с использованием отложенных импортов в 3.15+), модуль может определить [`__lazy_modules__`](https://docs.python.org/3.15/reference/datamodel.html#module.__lazy_modules__) как контейнер строк с полными именами модулей. Обычные инструкции `import` для этих модулей затем рассматриваются как отложенные, с той же семантикой, что и у ключевого слова `lazy`:

```
__lazy_modules__ = ["json", "pathlib"]

import json     # отложенный
import os       # по-прежнему немедленный
```

(Внесено Pablo Galindo Salgado и Dino Viehland в [gh-142349](https://github.com/python/cpython/issues/142349).)

> См. также
>
> [**PEP 810**](https://peps.python.org/pep-0810/) для полной спецификации и обоснования.

### [**PEP 814**](https://peps.python.org/pep-0814/): Добавление встроенного типа frozendict

В модуль [`builtins`](https://docs.python.org/3.15/library/builtins.html#module-builtins) добавлен новый [неизменяемый](https://docs.python.org/3.15/glossary.html#term-immutable) тип [`frozendict`](https://docs.python.org/3.15/builtins/stdtypes.html#frozendict). Он не допускает изменений после создания. `frozendict` не является подклассом `dict`; он наследуется непосредственно от `object`. `frozendict` является [хэшируемым](https://docs.python.org/3.15/glossary.html#term-hashable), если все его ключи и значения хэшируемы. `frozendict` сохраняет порядок вставки, но при сравнении порядок не учитывается.

Например:

```
>>> a = frozendict(x=1, y=2)
>>> a
frozendict({'x': 1, 'y': 2})
>>> a['z'] = 3
Traceback (most recent call last):
  File "<python-input-2>", line 1, in <module>
    a['z'] = 3
    ~^^^^^
TypeError: 'frozendict' object does not support item assignment
>>> b = frozendict(y=2, x=1)
>>> hash(a) == hash(b)
True
>>> a == b
True
```

Следующие модули стандартной библиотеки были обновлены для поддержки `frozendict`: [`copy`](https://docs.python.org/3.15/library/copy.html#module-copy), [`decimal`](https://docs.python.org/3.15/library/decimal.html#module-decimal), [`json`](https://docs.python.org/3.15/library/json.html#module-json), [`marshal`](https://docs.python.org/3.15/library/marshal.html#module-marshal), [`plistlib`](https://docs.python.org/3.15/library/plistlib.html#module-plistlib) (только для сериализации), [`pickle`](https://docs.python.org/3.15/library/pickle.html#module-pickle), [`pprint`](https://docs.python.org/3.15/library/pprint.html#module-pprint) и [`xml.etree.ElementTree`](https://docs.python.org/3.15/library/xml.etree.elementtree.html#module-xml.etree.ElementTree).

Функции [`eval()`](https://docs.python.org/3.15/builtins/functions.html#eval) и [`exec()`](https://docs.python.org/3.15/builtins/functions.html#exec) принимают `frozendict` в качестве аргумента *globals*, а [`type()`](https://docs.python.org/3.15/builtins/functions.html#type) и [`str.maketrans()`](https://docs.python.org/3.15/builtins/stdtypes.html#str.maketrans) принимают `frozendict` в качестве аргумента *dict*.

Код, проверяющий тип [`dict`](https://docs.python.org/3.15/builtins/stdtypes.html#dict) с помощью `isinstance(arg, dict)`, можно обновить до `isinstance(arg, (dict, frozendict))`, чтобы также принимать тип `frozendict`, или до `isinstance(arg, collections.abc.Mapping)`, чтобы также принимать другие типы отображений, такие как [`MappingProxyType`](https://docs.python.org/3.15/library/types.html#types.MappingProxyType).

(Внесено Виктором Стиннером и Донхи На в [gh-141510](https://github.com/python/cpython/issues/141510).)

> См. также
>
> [**PEP 814**](https://peps.python.org/pep-0814/) для полной спецификации и обоснования.

### [**PEP 661**](https://peps.python.org/pep-0661/): Добавление встроенного типа-сентинела

В модуль [`builtins`](https://docs.python.org/3.15/library/builtins.html#module-builtins) добавлен новый тип [`sentinel`](https://docs.python.org/3.15/builtins/functions.html#sentinel) для создания уникальных значений-сентинелов с кратким представлением. Объекты-сентинелы сохраняют идентичность при копировании, поддерживают использование в выражениях типов с оператором `|` и могут быть сериализованы с помощью pickle, если они импортируемы по модулю и имени.

(Внесено Йелле Зильстром в [gh-148829](https://github.com/python/cpython/issues/148829); PEP 661 написан Талом Эйнатом.)

> См. также
>
> [**PEP 661**](https://peps.python.org/pep-0661/) для дополнительных деталей.

### [**PEP 799**](https://peps.python.org/pep-0799/): Отдельный пакет для профилирования

Добавлен новый модуль [`profiling`](https://docs.python.org/3.15/library/profiling.html#module-profiling) для организации встроенных инструментов профилирования Python в единое, согласованное пространство имен. Этот модуль содержит:

- [`profiling.tracing`](https://docs.python.org/3.15/library/profiling.tracing.html#module-profiling.tracing): детерминированное трассирование вызовов функций (перемещено из `cProfile`).
- [`profiling.sampling`](https://docs.python.org/3.15/library/profiling.sampling.html#module-profiling.sampling): новый статистический выборочный профилировщик (названный Tachyon).

Модуль `cProfile` остается в качестве псевдонима для обратной совместимости. Модуль [`profile`](https://docs.python.org/3.15/library/profile.html#module-profile) устарел и будет удален в Python 3.17.

(Внесено Пабло Галиндо и Ласло Кисом Колларом в [gh-138122](https://github.com/python/cpython/issues/138122).)

> См. также
>
> [**PEP 799**](https://peps.python.org/pep-0799/) для дополнительных деталей.

### Tachyon: Статистический выборочный профилировщик высокой частоты

Новый статистический выборочный профилировщик (Tachyon) добавлен как [`profiling.sampling`](https://docs.python.org/3.15/library/profiling.sampling.html#module-profiling.sampling). Этот профилировщик обеспечивает анализ производительности запущенных процессов Python с минимальными накладными расходами без необходимости изменения кода или перезапуска процесса.

Tachyon продолжает работу над внешними выборочными профилировщиками, такими как [Austin](https://github.com/P403n1x87/austin), [py-spy](https://github.com/benfred/py-spy), [Pyflame](https://github.com/uber-archive/pyflame) и [rbspy](https://github.com/rbspy/rbspy). Мы благодарим их авторов и более широкое сообщество профилирования за их работу и идеи.

В отличие от детерминированных профилировщиков (таких как [`profiling.tracing`](https://docs.python.org/3.15/library/profiling.tracing.html#module-profiling.tracing)), которые отслеживают каждый вызов функции, выборочный профилировщик периодически захватывает трассировки стека из запущенных процессов. Этот подход обеспечивает практически нулевые накладные расходы при достижении частоты выборки **до 1 000 000 Гц**, что делает его самым быстрым выборочным профилировщиком, доступным для Python (на момент его внесения), и идеальным для отладки проблем производительности в производственных средах. Эта возможность особенно ценна для отладки проблем производительности в производственных системах, где традиционные подходы к профилированию были бы слишком инвазивными.

Ключевые возможности включают:

- **Профилирование без накладных расходов**: Подключение к любому запущенному процессу Python без влияния на его производительность. Идеально подходит для отладки в продуктивной среде, где нельзя позволить себе перезапуск или замедление вашего приложения.
- **Не требуется изменение кода**: Профилирование существующих приложений без перезапуска. Просто укажите профилировщику PID запущенного процесса и начните сбор данных.
- **Гибкие режимы целевого объекта**:
    - Профилирование запущенных процессов по PID (`attach`) — подключение к уже запущенным приложениям
    - Запуск и профилирование скриптов напрямую (`run`) — профилирование с самого начала выполнения
    - Выполнение и профилирование модулей (`run -m`) — профилирование пакетов, запускаемых как `python -m module`
    - Получение одноразового снимка состояния запущенного процесса (`dump`) — вывод стека в стиле traceback для каждого потока (или всех задач asyncio с `--async-aware`). Полезно для исследования зависших процессов.
- **Несколько режимов профилирования**: Выберите, что измерять, в зависимости от характера вашего анализа производительности:
    - **Стенное время** (`--mode wall`, по умолчанию): Измеряет реальное прошедшее время, включая I/O, сетевые ожидания и блокирующие операции. Используйте это, чтобы понять, где ваша программа проводит календарное время, включая время ожидания внешних ресурсов.
    - **Время CPU** (`--mode cpu`): Измеряет только активное время выполнения на CPU, исключая ожидания I/O и блокировки. Используйте это, чтобы выявить узкие места, ограниченные CPU, и оптимизировать вычислительные задачи.
    - **Время удержания GIL** (`--mode gil`): Измеряет время, в течение которого удерживается Глобальная блокировка интерпретатора Python. Используйте это, чтобы определить, какие потоки доминируют в использовании GIL в многопоточных приложениях.
    - **Время обработки исключений** (`--mode exception`): Захватывает выборки только из потоков с активным исключением. Используйте это, чтобы проанализировать накладные расходы на обработку исключений.
- **Профилирование с учетом потоков**: Возможность профилировать все потоки (`-a`) или только главный поток, что необходимо для понимания поведения многопоточных приложений.
- **Несколько форматов вывода**: Выберите визуализацию, которая лучше всего подходит для вашего рабочего процесса:
    - `--pstats`: Подробная табличная статистика, совместимая с [`pstats`](https://docs.python.org/3.15/library/pstats.html#module-pstats). Показывает время выполнения на уровне функций с прямыми и накопленными выборками. Лучше всего подходит для детального анализа и интеграции с существующими инструментами профилирования Python.
    - `--collapsed`: Генерирует свертые трассировки стека (одна строка на стек). Этот формат специально разработан для создания графов пламени (flame graphs) с помощью внешних инструментов, таких как скрипты FlameGraph Брэндана Грегга или speedscope.
    - `--flamegraph`: Генерирует самодостаточный интерактивный HTML-график пламени с использованием D3.js. Открывается непосредственно в вашем браузере для немедленного визуального анализа. Графики пламени показывают иерархию вызовов, где ширина представляет время, затраченное на выполнение, что позволяет легко выявлять узкие места.
    - `--gecko`: Генерирует формат Gecko Profiler, совместимый с [Firefox Profiler](https://profiler.firefox.com). Загрузите вывод в Firefox Profiler для продвинутого анализа на основе временной шкалы с функциями, такими как диаграммы стеков, маркеры и сетевая активность.
    - `--heatmap`: Генерирует интерактивную визуализацию в виде тепловой карты с количеством выборок на уровне строк. Создает каталог с тепловыми картами для каждого файла, показывающими, где именно тратится время на уровне исходного кода.
- **Живой интерактивный режим**: Профилировщик TUI в реальном времени с интерфейсом, похожим на `top` (`--live`). Мониторинг производительности во время работы вашего приложения с интерактивной сортировкой и фильтрацией.
- **Профилирование с учетом асинхронности**: Профилирование кода async/await с восстановлением стека на основе задач (`--async-aware`). Позволяет увидеть, какие корутины потребляют время, с опциями для показа только выполняющихся задач или всех задач, включая ожидающие.
- **Профилирование на уровне опкодов**: Сбор информации об опкодах байткода для профилирования на уровне инструкций (`--opcodes`). Показывает, какие инструкции байткода выполняются, включая специализации из адаптивного интерпретатора.

См. [`profiling.sampling`](https://docs.python.org/3.15/library/profiling.sampling.html#module-profiling.sampling) для полной документации, включая все доступные форматы вывода, режимы профилирования и параметры конфигурации.

(Внесено Pablo Galindo и László Kiss Kollár в [gh-135953](https://github.com/python/cpython/issues/135953) и [gh-138122](https://github.com/python/cpython/issues/138122).)

### [**PEP 831**](https://peps.python.org/pep-0831/): Указатели кадров включены по умолчанию

Теперь CPython собирается с указателями кадров по умолчанию на платформах, которые их поддерживают. Для этого используются флаги компилятора `-fno-omit-frame-pointer` и `-mno-omit-leaf-frame-pointer`, что делает разворачивание нативного стека быстрее и надежнее для системных профилировщиков, отладчиков, инструментов анализа аварийных остановок и инструментов наблюдаемости на основе eBPF.

Эти флаги доступны через [`sysconfig`](https://docs.python.org/3.15/library/sysconfig.html#module-sysconfig), поэтому модули расширений, собираемые инструментами, использующими конфигурацию сборки Python, по умолчанию наследуют указатели кадров. Эта передача является намеренной: смешанное профилирование Python/нативного кода требует непрерывной цепочки указателей кадров через интерпретатор, модули расширений, приложения-хосты и нативные библиотеки.

> Важно
>
> Сторонние системы сборки и нативные системы сборки должны сохранять эти флаги при использовании значений [`sysconfig`](https://docs.python.org/3.15/library/sysconfig.html#module-sysconfig) Python. Системы сборки, компилирующие C, C++, Rust или другой нативный код без наследования флагов компилятора Python, должны сами включать эквивалентные флаги указателей кадров. Один нативный компонент, собранный без указателей кадров, может нарушить разворачивание стека для всего процесса Python.

(Внесено Pablo Galindo Salgado и Savannah Ostrowski в [gh-149201](https://github.com/python/cpython/issues/149201); PEP 831 написан Pablo Galindo Salgado, Ken Jin, Savannah Ostrowski и Diego Russo.)

> См. также
>
> [**PEP 831**](https://peps.python.org/pep-0831/) для получения дополнительных сведений.

### [**PEP 798**](https://peps.python.org/pep-0798/): Разупаковка в генераторах списков

Списки, множества и словари, создаваемые с помощью генераторов (comprehensions), а также выражения-генераторы теперь поддерживают распаковку с помощью `*` и `**`. Это расширяет синтаксис распаковки из [**PEP 448**](https://peps.python.org/pep-0448/) на конструкции comprehensions, предоставляя новый синтаксис для объединения произвольного количества итерируемых объектов или словарей в единую плоскую структуру. Этот новый синтаксис является прямой альтернативой вложенным comprehensions, [`itertools.chain()`](https://docs.python.org/3.15/library/itertools.html#itertools.chain) и [`itertools.chain.from_iterable()`](https://docs.python.org/3.15/library/itertools.html#itertools.chain.from_iterable). Например:

```
>>> lists = [[1, 2], [3, 4], [5]]
>>> [*L for L in lists]  # эквивалентно [x for L in lists for x in L]
[1, 2, 3, 4, 5]

>>> sets = [{1, 2}, {2, 3}, {3, 4}]
>>> {*s for s in sets}  # эквивалентно {x for s in sets for x in s}
{1, 2, 3, 4}

>>> dicts = [{'a': 1}, {'b': 2}, {'a': 3}]
>>> {**d for d in dicts}  # эквивалентно {k: v for d in dicts for k,v in d.items()}
{'a': 3, 'b': 2}
```

Выражения-генераторы аналогичным образом могут использовать распаковку для выдачи значений из нескольких итерируемых объектов:

```
>>> gen = (*L for L in lists)  # эквивалентно (x for L in lists for x in L)
>>> list(gen)
[1, 2, 3, 4, 5]
```

Это изменение также распространяется на асинхронные выражения-генераторы, так что, например, `(*a async for a in agen())` эквивалентно `(x async for a in agen() for x in a)`.

(Внесено Adam Hartz в [gh-143055](https://github.com/python/cpython/issues/143055).)

> См. также
>
> [**PEP 798**](https://peps.python.org/pep-0798/) для получения дополнительных сведений.

### [**PEP 829**](https://peps.python.org/pep-0829/): Файлы конфигурации запуска пакетов

Загружаемые модулем [`site`](https://docs.python.org/3.15/library/site.html#module-site), когда не указан флаг `-S`, [.pth файлы](https://docs.python.org/3.15/library/site.html#site-pth-files) могут содержать строки, которые как расширяют [`sys.path`](https://docs.python.org/3.15/library/sys.html#sys.path), так и выполняют произвольный код, если строка начинается с `import` (за которым следует пробел или табуляция). Последняя функциональность может быть проблематичной, поскольку сложно точно определить, какой код выполняется при запуске Python.

В качестве шага к улучшению возможности аудита исполняемого кода, запускаемого до инициализации, Python 3.15 вводит [.start файлы](https://docs.python.org/3.15/library/site.html#site-start-files), которые содержат спецификации точек входа в формате `pkg.mod:callable`, где `pkg.mod` — это путь импорта к указанной вызываемой функции. При запуске Python эта вызываемая функция находится и вызывается без аргументов.

Строки `import` в `.pth` файлах тихо устаревает. Когда находится соответствующий `.start` файл, строки `import` в `.pth` файлах игнорируются. Изменений в строках расширения [`sys.path`](https://docs.python.org/3.15/library/sys.html#sys.path) в `.pth` файлах не происходит.

Модуль [`site`](https://docs.python.org/3.15/library/site.html#module-site) также предоставляет [`site.StartupState`](https://docs.python.org/3.15/library/site.html#site.StartupState) для пакетной обработки запуска для нескольких каталогов site, обеспечивая применение всех статических расширений путей до выполнения какого-либо кода запуска. [`site.main()`](https://docs.python.org/3.15/library/site.html#site.main) неявно использует экземпляр этого класса для пакетной обработки всех файлов конфигурации запуска во время обычного запуска интерпретатора. Вызывающие стороны, которым требуется такое же поведение пакетной обработки, могут напрямую создать `StartupState` и управлять им с помощью [`addsitedir()`](https://docs.python.org/3.15/library/site.html#site.StartupState.addsitedir), [`addusersitepackages()`](https://docs.python.org/3.15/library/site.html#site.StartupState.addusersitepackages) и [`addsitepackages()`](https://docs.python.org/3.15/library/site.html#site.StartupState.addsitepackages), а затем вызвать [`process()`](https://docs.python.org/3.15/library/site.html#site.StartupState.process) один раз в конце пакета.

(Внесено Barry Warsaw в [gh-148641](https://github.com/python/cpython/issues/148641) и [gh-150228](https://github.com/python/cpython/issues/150228).)

### [**PEP 803**](https://peps.python.org/pep-0803/): Стабильный ABI для сборок без глобальной блокировки (free-threaded)

C-расширения, нацеленные на [Stable ABI](https://docs.python.org/3.15/c-api/stable.html#stable-abi), теперь могут быть скомпилированы для нового *Stable ABI for Free-Threaded Builds* (также известного как `abi3t`), что делает их совместимыми с [сборками без глобальной блокировки (free-threaded builds)](https://docs.python.org/3.15/glossary.html#term-free-threaded-build) CPython. Обычно это требует некоторых нетривиальных изменений в исходном коде; в частности:

- Переход на API, введенный в [**PEP 697**](https://peps.python.org/pep-0697/) (Python 3.12), такие как отрицательное значение [`basicsize`](https://docs.python.org/3.15/c-api/type.html#c.PyType_Spec.basicsize) и [`PyObject_GetTypeData()`](https://docs.python.org/3.15/c-api/object.html#c.PyObject_GetTypeData), вместо включения [`PyObject`](https://docs.python.org/3.15/c-api/structures.html#c.PyObject) в структуру экземпляра; и
- Переход от функции `PyInit_` к новому хуку экспорта, [`PyModExport_*`](https://docs.python.org/3.15/c-api/extension-modules.html#c.PyModExport_modulename), введенному для этой цели в [**PEP 793**](https://peps.python.org/pep-0793/), с новой структурой [`PySlot`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot), введенной в [**PEP 820**](https://peps.python.org/pep-0820/).

Обратите внимание, что Stable ABI не предоставляет всех возможностей, которые предлагает CPython. Расширения, которые не могут перейти на `abi3t`, должны продолжать компилироваться для существующего Stable ABI (`abi3`) и специфичного для версии ABI для free-threading (`cp315t`) отдельно.

Stable ABI for Free-Threaded Builds обычно должен выбираться в инструменте сборки. Инструменты с поддержкой `abi3t` включают meson-python, scikit-build-core и Maturin; см. [Настройка сборки](https://docs.python.org/3.15/howto/abi3t-migration.html#abi3t-migration-build) для ссылок на их документацию по сборкам `abi3t`. Если ваш инструмент сборки не поддерживает `abi3t`, компилируйте отдельно для `cp315t`. Если вы не используете инструмент сборки – или при написании такого инструмента – вы можете выбрать `abi3t`, задав макрос `Py_TARGET_ABI3T`, как обсуждается в [Компиляция для Stable ABI](https://docs.python.org/3.15/c-api/stable.html#abi3-compiling).

Практическое [руководство по миграции](https://docs.python.org/3.15/howto/abi3t-migration.html#abi3t-migration-howto) для перехода на `abi3t` доступно. Поддерживаемое сообществом [Python Free-Threading Guide](https://py-free-threading.github.io/abi3t/) содержит примеры сборки и тестирования колес `abi3t`.

> См. также
>
> [**PEP 803**](https://peps.python.org/pep-0803/) для получения дополнительных сведений.

### [**PEP 788**](https://peps.python.org/pep-0788/): Защита C API от финализации интерпретатора

В C API [финализация интерпретатора](https://docs.python.org/3.15/glossary.html#term-interpreter-shutdown) может вызывать проблемы для многих расширений, поскольку [привязка](https://docs.python.org/3.15/glossary.html#term-attached-thread-state) состояния потока навсегда блокирует поток, что приводит к взаимным блокировкам и другим ложным сбоям. Кроме того, исторически было невозможно безопасно проверить, активен ли интерпретатор, перед его использованием, что приводило к сбоям, когда один поток одновременно удаляет интерпретатор, в то время как другой поток пытается к нему привязаться.

Теперь доступны несколько новых наборов API для обхода этих проблем:

- [Охранники интерпретатора](https://docs.python.org/3.15/c-api/interp-lifecycle.html#interpreter-guards), которые предотвращают финализацию интерпретатора.
- [Представления интерпретатора](https://docs.python.org/3.15/c-api/interp-lifecycle.html#interpreter-views), которые обеспечивают потокобезопасный доступ к интерпретатору, который может одновременно подвергаться финализации или быть удаленным.
- [Новые API](https://docs.python.org/3.15/c-api/threads.html#c-api-attach-detach) для автоматической привязки и отсоединения состояний потоков, которые включают встроенную защиту от финализации.

Кроме того, API из семейства `PyGILState` (в частности, [`PyGILState_Ensure()`](https://docs.python.org/3.15/c-api/threads.html#c.PyGILState_Ensure) и [`PyGILState_Release()`](https://docs.python.org/3.15/c-api/threads.html#c.PyGILState_Release)) были [мягко устаревшими](https://docs.python.org/3.15/glossary.html#term-soft-deprecated). Планов по их удалению **нет**, и существующий код будет продолжать работать, но в будущих версиях Python не будет добавляться новых API `PyGILState`.

(Внесено Питером Бирмой в [gh-149101](https://github.com/python/cpython/issues/149101).)

> См. также
>
> [**PEP 788**](https://peps.python.org/pep-0788/) для получения дополнительных сведений.

### Улучшенные сообщения об ошибках

- Интерпретатор теперь предоставляет более полезные подсказки в исключениях [`AttributeError`](https://docs.python.org/3.15/builtins/exceptions.html#AttributeError) при обращении к атрибуту объекта, который не существует, но похожий атрибут доступен через один из его членов.
  Например, если у объекта есть атрибут, который сам по себе предоставляет запрашиваемое имя, сообщение об ошибке предложит обратиться к нему через этот внутренний атрибут:
  ```
  from dataclasses import dataclass
  from math import pi
  @dataclass
  class Circle:
     radius: float
     @property
     def area(self) -> float:
        return pi * self.radius**2
  class Container:
     def __init__(self, inner: Circle) -> None:
        self.inner = inner
  circle = Circle(radius=4.0)
  container = Container(circle)
  print(container.area)
  ```
  Запуск этого кода теперь дает более ясную подсказку:
  ```
  Traceback (most recent call last):
    File "example.py", line 18, in <module>
      print(container.area)
            ^^^^^^^^^^^^^^
  AttributeError: 'Container' object has no attribute 'area'. Did you mean '.inner.area' instead of '.area'?
  ```
- Когда [`AttributeError`](https://docs.python.org/3.15/builtins/exceptions.html#AttributeError) для встроенного типа не имеет близкого совпадения по расстоянию Левенштейна, сообщение об ошибке теперь проверяет статическую таблицу распространенных имен методов из других языков (JavaScript, Java, Ruby, C#) и предлагает эквивалент в Python:
  ```
  >>> [1, 2, 3].push(4)
  Traceback (most recent call last):
  ...
  AttributeError: 'list' object has no attribute 'push'. Did you mean '.append'?
  >>> 'hello'.toUpperCase()
  Traceback (most recent call last):
  ...
  AttributeError: 'str' object has no attribute 'toUpperCase'. Did you mean '.upper'?
  ```
  Когда эквивалент в Python является языковой конструкцией, а не методом, подсказка описывает эту конструкцию напрямую:
  ```
  >>> {}.put("a", 1)
  Traceback (most recent call last):
  ...
  AttributeError: 'dict' object has no attribute 'put'. Use d[k] = v.
  ```
  Когда изменяемый метод вызывается для неизменяемого типа, подсказка предлагает изменяемый аналог:
  ```
  >>> (1, 2, 3).append(4)
  Traceback (most recent call last):
  ...
  AttributeError: 'tuple' object has no attribute 'append'. Did you mean to use a 'list' object?
  ```
  Эти подсказки также работают для подклассов встроенных типов.
  (Внесено Мэттом Ван Хорном в [gh-146406](https://github.com/python/cpython/issues/146406).)
- Интерпретатор теперь пытается предоставить подсказку, когда [`delattr()`](https://docs.python.org/3.15/builtins/functions.html#delattr) завершается ошибкой из-за отсутствующего атрибута. Когда используется имя атрибута, которое сильно напоминает существующий атрибут, интерпретатор предложит правильное имя атрибута в сообщении об ошибке. Например:
  ```
  >>> class A:
  ...     pass
  >>> a = A()
  >>> a.abcde = 1
  >>> del a.abcdf
  Traceback (most recent call last):
  ...
  AttributeError: 'A' object has no attribute 'abcdf'. Did you mean: 'abcde'?
  ```
  (Внесено Никитой Соболевым и Пранджалом Праджапати в [gh-136588](https://github.com/python/cpython/issues/136588).)
- Несколько сообщений об ошибках, неверно использующих термин «argument» (аргумент), были исправлены. (Внесено Станом Ульбрихом в [gh-133382](https://github.com/python/cpython/issues/133382).)

## Изменения в языке

- Python теперь использует [UTF-8](https://en.wikipedia.org/wiki/UTF-8) в качестве кодировки по умолчанию, независимо от окружения системы. Это означает, что операции ввода/вывода без явной кодировки, например, `open('flying-circus.txt')`, будут использовать UTF-8. UTF-8 — это широко поддерживаемая кодировка символов [Unicode](https://home.unicode.org/), ставшая *de facto* стандартом для представления текста, включая почти каждую веб-страницу в интернете, многие распространенные форматы файлов, языки программирования и многое другое.
  Это применяется только в том случае, если аргумент `encoding` не указан. Для наилучшей совместимости между версиями Python убедитесь, что аргумент `encoding` всегда указывается явно. Предупреждение [об опциональной кодировке](https://docs.python.org/3.15/library/io.html#io-encoding-warning) можно использовать для выявления кода, который может быть затронут этим изменением. Специальный аргумент `encoding='locale'` использует текущую кодировку локали и поддерживается с Python 3.10.
  Для сохранения предыдущего поведения режим UTF-8 в Python может быть отключен с помощью переменной окружения [`PYTHONUTF8=0`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHONUTF8) или опции командной строки [`-X utf8=0`](https://docs.python.org/3.15/using/cmdline.html#cmdoption-X).
  (Внесено Adam Turner в [gh-133711](https://github.com/python/cpython/issues/133711); PEP 686 написан Inada Naoki.)
  > См. также
  >
  > [**PEP 686**](https://peps.python.org/pep-0686/) для получения дополнительных сведений.
- Справка интерпретатора (например, `python --help`) теперь отображается в цвете. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Hugo van Kemenade в [gh-148766](https://github.com/python/cpython/issues/148766).)
- Исключения, которые не могут быть обработаны (unraisable exceptions), теперь по умолчанию выделяются цветом. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Peter Bierma в [gh-134170](https://github.com/python/cpython/issues/134170).)
- Больше цвета в [argparse](#whatsnew315-color-argparse), [ast](#whatsnew315-color-ast), [calendar](#whatsnew315-color-calendar), [difflib](#whatsnew315-color-difflib), [http.server](#whatsnew315-color-http-server), [pickletools](#whatsnew315-color-pickletools), [автодополнении PyREPL](#whatsnew315-pyrepl-completion), [python –help](#whatsnew315-color-interpreter-help), [sqlite3](#whatsnew315-color-sqlite3), [timeit](#whatsnew315-color-timeit), [tokenize](#whatsnew315-color-tokenize), [исключениях, которые не могут быть обработаны](#whatsnew315-color-exceptions) и в справке командной строки [stdlib](https://docs.python.org/3.15/glossary.html#term-stdlib) (ast, compileall, doctest, gzip, inspect, json.tool, pdb, profiling.sampling, random, regrtest, sqlite3, timeit, tokenize, trace, unittest, uuid, zipapp, zipfile).
- Метод [`__repr__()`](https://docs.python.org/3.15/reference/datamodel.html#object.__repr__) для [`ImportError`](https://docs.python.org/3.15/builtins/exceptions.html#ImportError) и [`ModuleNotFoundError`](https://docs.python.org/3.15/builtins/exceptions.html#ModuleNotFoundError) теперь отображает «name» и «path» в виде `name=<name>` и `path=<path>`, если они были переданы как именованные аргументы при создании объекта. (Внесено Serhiy Storchaka, Oleg Iarygin и Yoav Nir в [gh-74185](https://github.com/python/cpython/issues/74185).)
- Дескрипторы [`__dict__`](https://docs.python.org/3.15/reference/datamodel.html#object.__dict__) и `__weakref__` теперь используют единый экземпляр дескриптора на интерпретатор, общий для всех типов, которым они нужны. Это ускоряет создание классов и помогает избежать циклических ссылок. (Внесено Petr Viktorin в [gh-135228](https://github.com/python/cpython/issues/135228).)
- Опция [`-W`](https://docs.python.org/3.15/using/cmdline.html#cmdoption-W) и переменная окружения [`PYTHONWARNINGS`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHONWARNINGS) теперь могут использовать регулярные выражения вместо литеральных строк для сопоставления с сообщением о предупреждении и именем модуля, если соответствующее поле начинается и заканывается прямой косой чертой (`/`). (Внесено Serhiy Storchaka в [gh-134716](https://github.com/python/cpython/issues/134716).)
- Функции, принимающие аргументы метки времени или тайм-аута, теперь принимают любые действительные числа (такие как [`Decimal`](https://docs.python.org/3.15/library/decimal.html#decimal.Decimal) и [`Fraction`](https://docs.python.org/3.15/library/fractions.html#fractions.Fraction)), а не только целые числа или числа с плавающей запятой, хотя это не улучшает точность. (Внесено Serhiy Storchaka в [gh-67795](https://github.com/python/cpython/issues/67795).)

- Добавлен метод [`bytearray.take_bytes(n=None, /)`](https://docs.python.org/3.15/builtins/stdtypes.html#bytearray.take_bytes) для извлечения байтов из объекта [`bytearray`](https://docs.python.org/3.15/builtins/stdtypes.html#bytearray) без копирования. Это позволяет оптимизировать код, который должен возвращать объект [`bytes`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes) после работы с изменяемым буфером байтов, например, при буферизации данных, разборе сетевых протоколов, кодировании, декодировании и сжатии. Ниже перечислены распространенные паттерны кода, которые можно оптимизировать с помощью [`take_bytes()`](https://docs.python.org/3.15/builtins/stdtypes.html#bytearray.take_bytes).
  | Описание | Старый вариант | Новый вариант |
  | Возврат объекта [`bytes`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes) после работы с объектом [`bytearray`](https://docs.python.org/3.15/builtins/stdtypes.html#bytearray) | def read() -> bytes: buffer = bytearray(1024) ... return bytes(buffer) | def read() -> bytes: buffer = bytearray(1024) ... return buffer.take_bytes() |
  | Очистка буфера с получением байтов | buffer = bytearray(1024) ... data = bytes(buffer) buffer.clear() | buffer = bytearray(1024) ... data = buffer.take_bytes() |
  | Разделение буфера по определенному разделителю | buffer = bytearray(b'abc\ndef') n = buffer.find(b'\n') data = bytes(buffer[:n + 1]) del buffer[:n + 1] assert data == b'abc\n' assert buffer == bytearray(b'def') | buffer = bytearray(b'abc\ndef') n = buffer.find(b'\n') data = buffer.take_bytes(n + 1) |
  | Разделение буфера по определенному разделителю; отбрасывание данных после разделителя | buffer = bytearray(b'abc\ndef') n = buffer.find(b'\n') data = bytes(buffer[:n]) buffer.clear() assert data == b'abc' assert len(buffer) == 0 | buffer = bytearray(b'abc\ndef') n = buffer.find(b'\n') buffer.resize(n) data = buffer.take_bytes() |
  (Внесено Кодим Мэлоуни в [gh-139871](https://github.com/python/cpython/issues/139871).)
- Многие функции, связанные с компиляцией или разбором кода Python, такие как [`compile()`](https://docs.python.org/3.15/builtins/functions.html#compile), [`ast.parse()`](https://docs.python.org/3.15/library/ast.html#ast.parse), [`symtable.symtable()`](https://docs.python.org/3.15/library/symtable.html#symtable.symtable) и [`importlib.abc.InspectLoader.source_to_code()`](https://docs.python.org/3.15/library/importlib.html#importlib.abc.InspectLoader.source_to_code), теперь позволяют передавать имя модуля. Это необходимо для однозначной [фильтрации](https://docs.python.org/3.15/library/warnings.html#warning-filter) синтаксических предупреждений по имени модуля. (Внесено Сергеем Сторчаком в [gh-135801](https://github.com/python/cpython/issues/135801).)
- Разрешено определять слоты [__slots__](https://docs.python.org/3.15/reference/datamodel.html#slots) `__dict__` и `__weakref__` для любого класса. (Внесено Сергеем Сторчаком в [gh-41779](https://github.com/python/cpython/issues/41779).)
- Разрешено определять любые [__slots__](https://docs.python.org/3.15/reference/datamodel.html#slots) для класса, производного от [`tuple`](https://docs.python.org/3.15/builtins/stdtypes.html#tuple) (включая классы, созданные с помощью [`collections.namedtuple()`](https://docs.python.org/3.15/library/collections.html#collections.namedtuple)). (Внесено Сергеем Сторчаком в [gh-41779](https://github.com/python/cpython/issues/41779).)
- Тип [`slice`](https://docs.python.org/3.15/builtins/functions.html#slice) теперь поддерживает индексацию, что делает его [общим типом](https://docs.python.org/3.15/glossary.html#term-generic-type). (Внесено Джеймсом Хилтоном-Бэлфом в [gh-128335](https://github.com/python/cpython/issues/128335).)
- Класс [`memoryview`](https://docs.python.org/3.15/builtins/stdtypes.html#memoryview) теперь поддерживает типы C float complex и double complex: символы форматирования `'Zf'` и `'Zd'` соответственно. (Внесено Виктором Стиннером в [gh-146151](https://github.com/python/cpython/issues/146151) и [gh-148675](https://github.com/python/cpython/issues/148675).)
- Аргумент *count* метода [`bytes.replace()`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes.replace) теперь может быть передан по имени. (Внесено Станом Ульбрихом в [gh-147856](https://github.com/python/cpython/issues/147856).)
- Унарный плюс теперь принимается в литеральных шаблонах конструкции [`match`](https://docs.python.org/3.15/reference/compound_stmts.html#match), аналогично существующей поддержке унарного минуса. (Внесено Бартошем Славецким в [gh-145239](https://github.com/python/cpython/issues/145239).)
- Система импорта теперь приобретает блокировки на уровне модулей в иерархическом порядке (родительские пакеты перед их подмодулями). Это устраняет давнюю проблему взаимной блокировки (deadlock), при которой один поток, импортирующий `pkg.sub`, и другой, импортирующий `pkg.sub.mod`, могли блокировать друг друга, если `pkg/sub/__init__.py` импортирует `pkg.sub.mod`. (Внесено Грегори П. Смитом в [gh-83065](https://github.com/python/cpython/issues/83065).)
- Имена файлов расширений Stable ABI, использующих суффикс `.so`, теперь могут включать многоархитектурный кортеж, например, `foo.abi3-x86-64-linux-gnu.so`. Это позволяет устанавливать расширения Stable ABI для нескольких архитектур в одну и ту же директорию без конфликтов между ними, в отличие от обычных динамических расширений. (Внесено Стефано Риверой в [gh-122931](https://github.com/python/cpython/issues/122931).)
- Атрибут `__cached__` модулей, который был устаревшим начиная с версии 3.13, больше не устанавливается и не учитывается системой импорта или стандартной библиотекой. Вместо него следует использовать [`__spec__.cached`](https://docs.python.org/3.15/library/importlib.html#importlib.machinery.ModuleSpec.cached). (Внесено Бреттом Канном в [gh-97879](https://github.com/python/cpython/issues/97879).)
  Обратите внимание, что атрибуты [`__loader__`](https://docs.python.org/3.15/reference/datamodel.html#module.__loader__) и [`__package__`](https://docs.python.org/3.15/reference/datamodel.html#module.__package__) также устарели и подлежат удалению.

## Интерактивная оболочка по умолчанию

- Автодополнение по клавише Tab теперь окрашивается в зависимости от типа объекта, на основе [fancycompleter](https://pypi.org/project/fancycompleter/). Для возврата к использованию [`rlcompleter`](https://docs.python.org/3.15/library/rlcompleter.html#module-rlcompleter) установите переменную окружения [`PYTHON_BASIC_COMPLETER`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHON_BASIC_COMPLETER). Цвет также можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Антонио Куни и Пабло Галиндо в [gh-130472](https://github.com/python/cpython/issues/130472).)
- Автодополнение по клавише Tab теперь предлагает атрибуты модулей в операторах `from ... import`. Атрибуты могут быть предложены только после импорта модуля, поэтому модули [стандартной библиотеки](https://docs.python.org/3.15/glossary.html#term-stdlib) импортируются автоматически, тогда как для других модулей автодополнитель предлагает импортировать их при повторном нажатии клавиши `Tab`. (Внесено Луа Симоном и Пабло Галиндо в [gh-140870](https://github.com/python/cpython/issues/140870).)

## Новые модули

### math.integer

Этот модуль предоставляет доступ к математическим функциям для целочисленных аргументов ([**PEP 791**](https://peps.python.org/pep-0791/)). (Внесено Сергеем Сторчаком в [gh-81313](https://github.com/python/cpython/issues/81313).)

## Улучшенные модули

### argparse

- Действие [`BooleanOptionalAction`](https://docs.python.org/3.15/library/argparse.html#argparse.BooleanOptionalAction) теперь поддерживает длинные опции с одним дефисом и альтернативные символы префикса. (Внесено Сергеем Сторчаком в [gh-138525](https://github.com/python/cpython/issues/138525).)
- Параметр *suggest_on_error* класса [`argparse.ArgumentParser`](https://docs.python.org/3.15/library/argparse.html#argparse.ArgumentParser) теперь по умолчанию принимает значение `True`. Это включает подсказки для опечаток в аргументах по умолчанию. (Внесено Якобом Шлюзе в [gh-140450](https://github.com/python/cpython/issues/140450).)
- Добавлена поддержка разметки с использованием обратных кавычек в тексте описания и эпилога класса [`ArgumentParser`](https://docs.python.org/3.15/library/argparse.html#argparse.ArgumentParser) для выделения встроенного кода при включенном цветном выводе. (Внесено Саванной Островски в [gh-142390](https://github.com/python/cpython/issues/142390).)
- Расширена поддержка разметки с использованием обратных кавычек для текста `help` аргументов и добавлена поддержка двойных обратных кавычек (в стиле встроенных литералов RST). (Внесено Юго ван Кеменаде в [gh-149375](https://github.com/python/cpython/issues/149375).)

### array

- Поддержка типов C float complex и double complex: символы форматирования `'Zf'` и `'Zd'` соответственно. (Внесено Виктором Стиннером в [gh-146151](https://github.com/python/cpython/issues/146151) и [gh-148675](https://github.com/python/cpython/issues/148675).)
- Поддержка половинно-точных чисел (16-битный двоичный формат обмена IEEE 754): символ форматирования `'e'`. (Внесено Сергеем Б. Кирпичевым в [gh-146238](https://github.com/python/cpython/issues/146238).)
- Тип [`array.typecodes`](https://docs.python.org/3.15/library/array.html#array.typecodes) изменен с [`str`](https://docs.python.org/3.15/builtins/stdtypes.html#str) на [`tuple`](https://docs.python.org/3.15/builtins/stdtypes.html#tuple) для поддержки кодов типов длиннее одного символа (`Zf` и `Zd`). (Внесено Виктором Стиннером в [gh-148675](https://github.com/python/cpython/issues/148675).)

### ast

- Добавлен параметр *color* в функцию [`dump()`](https://docs.python.org/3.15/library/ast.html#ast.dump). Если значение `True`, возвращаемая строка выделяется синтаксически с помощью ANSI-последовательностей. Если значение `False` (по умолчанию), цветной вывод всегда отключен. (Внесено Станом Ульбрихом в [gh-148981](https://github.com/python/cpython/issues/148981).)
- Вывод [командной строки](https://docs.python.org/3.15/library/ast.html#ast-cli) теперь по умолчанию выделяется синтаксически. Это можно [управлять с помощью переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Станом Ульбрихом в [gh-148981](https://github.com/python/cpython/issues/148981).)

### asyncio

- Добавлен метод [`TaskGroup.cancel`](https://docs.python.org/3.15/library/asyncio-task.html#asyncio.TaskGroup.cancel) для возможности раннего завершения группы задач, например, когда цель задач достигнута или их сервисы больше не нужны. Ранее это требовало неочевидного шаблонного кода, такого как дополнительная задача, вызывающая пользовательское исключение, которое затем подавляется при выходе из группы задач. (Внесено Джоном Белмонте в [gh-127214](https://github.com/python/cpython/issues/127214).)

### base64

- Добавлен параметр *pad* в [`z85encode()`](https://docs.python.org/3.15/library/base64.html#base64.z85encode). (Внесено Hauke Dämpfling в [gh-143103](https://github.com/python/cpython/issues/143103).)
- Добавлен параметр *padded* в [`b32encode()`](https://docs.python.org/3.15/library/base64.html#base64.b32encode), [`b32decode()`](https://docs.python.org/3.15/library/base64.html#base64.b32decode), [`b32hexencode()`](https://docs.python.org/3.15/library/base64.html#base64.b32hexencode), [`b32hexdecode()`](https://docs.python.org/3.15/library/base64.html#base64.b32hexdecode), [`b64encode()`](https://docs.python.org/3.15/library/base64.html#base64.b64encode), [`b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.b64decode), [`urlsafe_b64encode()`](https://docs.python.org/3.15/library/base64.html#base64.urlsafe_b64encode) и [`urlsafe_b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.urlsafe_b64decode). (Внесено Serhiy Storchaka в [gh-73613](https://github.com/python/cpython/issues/73613).)
- Добавлен параметр *wrapcol* в [`b16encode()`](https://docs.python.org/3.15/library/base64.html#base64.b16encode), [`b32encode()`](https://docs.python.org/3.15/library/base64.html#base64.b32encode), [`b32hexencode()`](https://docs.python.org/3.15/library/base64.html#base64.b32hexencode), [`b64encode()`](https://docs.python.org/3.15/library/base64.html#base64.b64encode), [`b85encode()`](https://docs.python.org/3.15/library/base64.html#base64.b85encode) и [`z85encode()`](https://docs.python.org/3.15/library/base64.html#base64.z85encode). (Внесено Serhiy Storchaka в [gh-143214](https://github.com/python/cpython/issues/143214) и [gh-146431](https://github.com/python/cpython/issues/146431).)
- Добавлен параметр *ignorechars* в [`b16decode()`](https://docs.python.org/3.15/library/base64.html#base64.b16decode), [`b32decode()`](https://docs.python.org/3.15/library/base64.html#base64.b32decode), [`b32hexdecode()`](https://docs.python.org/3.15/library/base64.html#base64.b32hexdecode), [`b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.b64decode), [`b85decode()`](https://docs.python.org/3.15/library/base64.html#base64.b85decode) и [`z85decode()`](https://docs.python.org/3.15/library/base64.html#base64.z85decode). (Внесено Serhiy Storchaka в [gh-144001](https://github.com/python/cpython/issues/144001) и [gh-146431](https://github.com/python/cpython/issues/146431).)
- Добавлен параметр *canonical* в [`b32decode()`](https://docs.python.org/3.15/library/base64.html#base64.b32decode), [`b32hexdecode()`](https://docs.python.org/3.15/library/base64.html#base64.b32hexdecode), [`b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.b64decode), [`a85decode()`](https://docs.python.org/3.15/library/base64.html#base64.a85decode), [`b85decode()`](https://docs.python.org/3.15/library/base64.html#base64.b85decode) и [`z85decode()`](https://docs.python.org/3.15/library/base64.html#base64.z85decode) для отклонения кодировок с ненулевыми битами выравнивания или другими неканоническими формами. (Внесено Gregory P. Smith в [gh-146311](https://github.com/python/cpython/issues/146311).)

### binascii

- Добавлены функции для кодирования Base32:
    - [`b2a_base32()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_base32) и [`a2b_base32()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base32)
  (Внесено James Seo в [gh-146192](https://github.com/python/cpython/issues/146192).)
- Добавлены функции для кодирования Ascii85, Base85 и Z85:
    - [`b2a_ascii85()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_ascii85) и [`a2b_ascii85()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_ascii85)
    - [`b2a_base85()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_base85) и [`a2b_base85()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base85)
  (Внесено James Seo и Serhiy Storchaka в [gh-101178](https://github.com/python/cpython/issues/101178).)
- Добавлен параметр *padded* в [`b2a_base32()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_base32), [`a2b_base32()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base32), [`b2a_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_base64) и [`a2b_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base64). (Внесено Serhiy Storchaka в [gh-73613](https://github.com/python/cpython/issues/73613).)
- Добавлен параметр *wrapcol* в [`b2a_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_base64). (Внесено Serhiy Storchaka в [gh-143214](https://github.com/python/cpython/issues/143214).)
- Добавлен параметр *alphabet* в [`b2a_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.b2a_base64) и [`a2b_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base64). (Внесено Serhiy Storchaka в [gh-145980](https://github.com/python/cpython/issues/145980).)
- Добавлен параметр *ignorechars* в [`a2b_hex()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_hex), [`unhexlify()`](https://docs.python.org/3.15/library/binascii.html#binascii.unhexlify) и [`a2b_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base64). (Внесено Serhiy Storchaka в [gh-144001](https://github.com/python/cpython/issues/144001) и [gh-146431](https://github.com/python/cpython/issues/146431).)
- Добавлен параметр *canonical* в [`a2b_base64()`](https://docs.python.org/3.15/library/binascii.html#binascii.a2b_base64) для отклонения кодировок с ненулевыми битами выравнивания. (Внесено Gregory P. Smith в [gh-146311](https://github.com/python/cpython/issues/146311).)

### calendar

- Текстовый вывод [командной строки](https://docs.python.org/3.15/library/calendar.html#calendar-cli) модуля [`calendar`](https://docs.python.org/3.15/library/calendar.html#module-calendar) теперь содержит больше цветов. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Хуго ван Кеменаде в [gh-148352](https://github.com/python/cpython/issues/148352).)
- HTML-вывод [командной строки](https://docs.python.org/3.15/library/calendar.html#calendar-cli) модуля [`calendar`](https://docs.python.org/3.15/library/calendar.html#module-calendar) теперь принимает опцию год-месяц: `python -m calendar -t html 2009 06`. (Внесено Палем Гронасом Дранге в [gh-140212](https://github.com/python/cpython/issues/140212).)
- Страницы календаря, генерируемые классом [`calendar.HTMLCalendar`](https://docs.python.org/3.15/library/calendar.html#calendar.HTMLCalendar), теперь поддерживают тёмный режим и были перенесены на стандарт HTML5 для улучшения доступности. (Внесено Цзяхао Ли и Хуго ван Кеменаде в [gh-137634](https://github.com/python/cpython/issues/137634).)

### collections

- Добавлены методы `collections.Counter.__xor__()` и `collections.Counter.__ixor__()` для вычисления симметрической разницы между объектами [`Counter`](https://docs.python.org/3.15/library/collections.html#collections.Counter). (Внесено Рэем Хеттингером в [gh-138682](https://github.com/python/cpython/issues/138682).)

### concurrent.futures

- Улучшено информирование об ошибках при внезапном завершении дочернего процесса в [`concurrent.futures.ProcessPoolExecutor`](https://docs.python.org/3.15/library/concurrent.futures.html#concurrent.futures.ProcessPoolExecutor). Теперь трассировка ошибки будет содержать PID и код выхода завершённого процесса. (Внесено Джонатаном Бергом в [gh-139486](https://github.com/python/cpython/issues/139486).)

### contextlib

- Добавлена поддержка произвольных дескрипторов `__enter__()`, `__exit__()`, `__aenter__()` и `__aexit__()` в [`ExitStack`](https://docs.python.org/3.15/library/contextlib.html#contextlib.ExitStack) и [`contextlib.AsyncExitStack`](https://docs.python.org/3.15/library/contextlib.html#contextlib.AsyncExitStack) для обеспечения согласованности с инструкциями [`with`](https://docs.python.org/3.15/reference/compound_stmts.html#with) и [`async with`](https://docs.python.org/3.15/reference/compound_stmts.html#async-with). (Внесено Сергеем Сторчаком в [gh-144386](https://github.com/python/cpython/issues/144386).)
- Классы [`ContextDecorator`](https://docs.python.org/3.15/library/contextlib.html#contextlib.ContextDecorator) и [`AsyncContextDecorator`](https://docs.python.org/3.15/library/contextlib.html#contextlib.AsyncContextDecorator) (а следовательно, и [`contextmanager()`](https://docs.python.org/3.15/library/contextlib.html#contextlib.contextmanager) и [`asynccontextmanager()`](https://docs.python.org/3.15/library/contextlib.html#contextlib.asynccontextmanager), используемые в качестве декораторов), теперь обнаруживают функции-генераторы, функции-корутины и асинхронные функции-генераторы и удерживают менеджер контекста открытым на протяжении итерации или ожидания. Ранее менеджер контекста завершал работу сразу после создания объекта-генератора или объекта-корутины. (Внесено Алексом Гронхольмом и Грегори П. Смитом в [gh-125862](https://github.com/python/cpython/issues/125862).)

### ctypes

- Значение атрибута [`_type_`](https://docs.python.org/3.15/library/ctypes.html#ctypes._SimpleCData._type_) для [`c_float_complex`](https://docs.python.org/3.15/library/ctypes.html#ctypes.c_float_complex), [`c_double_complex`](https://docs.python.org/3.15/library/ctypes.html#ctypes.c_double_complex) и [`c_longdouble_complex`](https://docs.python.org/3.15/library/ctypes.html#ctypes.c_longdouble_complex) изменено с `F`, `D` и `G` на `Zf`, `Zd` и `Zg` для обеспечения совместимости с NumPy. (Внесено Виктором Стиннером в [gh-148675](https://github.com/python/cpython/issues/148675).)

### dataclasses

- Аннотации для сгенерированных методов `__init__` больше не включают внутренние имена типов. (Внесено Дэвидом Эллисом в [gh-137530](https://github.com/python/cpython/issues/137530).)

### dbm

- Добавлены новые методы `reorganize()` в модули [`dbm.dumb`](https://docs.python.org/3.15/library/dbm.html#module-dbm.dumb) и [`dbm.sqlite3`](https://docs.python.org/3.15/library/dbm.html#module-dbm.sqlite3) для восстановления неиспользуемого свободного пространства, ранее занимаемого удалёнными записями. (Внесено Андреа Оливери в [gh-134004](https://github.com/python/cpython/issues/134004).)

### difflib

- Введён необязательный параметр *color* в функцию [`difflib.unified_diff()`](https://docs.python.org/3.15/library/difflib.html#difflib.unified_diff), обеспечивающий цветной вывод, аналогичный **git diff**. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Дугласом Тором в [gh-133725](https://github.com/python/cpython/issues/133725).)
- Улучшено оформление HTML-страниц с различиями, генерируемых классом [`difflib.HtmlDiff`](https://docs.python.org/3.15/library/difflib.html#difflib.HtmlDiff), и вывод перенесён на стандарт HTML5. (Внесено Цзяхао Ли в [gh-134580](https://github.com/python/cpython/issues/134580).)

### email

- Генераторы электронной почты теперь вызывают ошибку, если объект [`EmailMessage`](https://docs.python.org/3.15/library/email.message.html#email.message.EmailMessage) не может быть точно преобразован в плоскую структуру из-за не-ASCII адреса электронной почты (почтового ящика) в заголовке адреса. Варианты поддержки интернационализации адресов электронной почты (EAI) обсуждаются в разделе [`EmailPolicy.utf8`](https://docs.python.org/3.15/library/email.policy.html#email.policy.EmailPolicy.utf8). (Внесено Р. Дэвидом Мюрреем и Майком Эдмундсом в [gh-122540](https://github.com/python/cpython/issues/122540).)

### faulthandler

- Добавлен параметр *max_threads* в функции [`faulthandler.enable()`](https://docs.python.org/3.15/library/faulthandler.html#faulthandler.enable), [`faulthandler.dump_traceback()`](https://docs.python.org/3.15/library/faulthandler.html#faulthandler.dump_traceback), [`faulthandler.dump_traceback_later()`](https://docs.python.org/3.15/library/faulthandler.html#faulthandler.dump_traceback_later) и [`faulthandler.register()`](https://docs.python.org/3.15/library/faulthandler.html#faulthandler.register). (Внесено Эриком Фромлингом в [gh-149085](https://github.com/python/cpython/issues/149085).)

### functools

- [`singledispatchmethod()`](https://docs.python.org/3.15/library/functools.html#functools.singledispatchmethod) теперь поддерживает вызываемые объекты, не являющиеся [дескрипторами](https://docs.python.org/3.15/glossary.html#term-descriptor). (Внесено Сергеем Сторчаком в [gh-140873](https://github.com/python/cpython/issues/140873).)
- [`singledispatchmethod()`](https://docs.python.org/3.15/library/functools.html#functools.singledispatchmethod) теперь выполняет диспетчеризацию по второму аргументу, если он оборачивает обычный метод и вызывается как атрибут класса. (Внесено Бартошем Славецким в [gh-143535](https://github.com/python/cpython/issues/143535).)

### gc

- Python 3.14.0–3.14.4 поставлялся с новым инкрементальным сборщиком мусора. Однако из-за ряда [сообщений](https://github.com/python/cpython/issues/142516) о значительном давлении на память в производственных средах он был отменен, и вместо него снова используется поколенческий сборщик мусора из версии 3.13. Этот сборщик мусора теперь используется в Python 3.14.5 и более поздних версиях, а также в Python 3.15. (Внесено Сергеем Миряновым в [gh-148726](https://github.com/python/cpython/issues/148726).)

### hashlib

- Обеспечено, что хеш-функции, гарантированно всегда *доступные*, существуют в качестве атрибутов модуля [`hashlib`](https://docs.python.org/3.15/library/hashlib.html#module-hashlib), даже если они не будут работать во время выполнения из-за отсутствия реализаций бэкендов. Например, `hashlib.md5` больше не будет вызывать исключение [`AttributeError`](https://docs.python.org/3.15/builtins/exceptions.html#AttributeError), если OpenSSL недоступен и Python был собран без поддержки MD5. (Внесено Бенедиктом Траном в [gh-136929](https://github.com/python/cpython/issues/136929).)

### http.client

- В конструкторы [`HTTPConnection`](https://docs.python.org/3.15/library/http.client.html#http.client.HTTPConnection) и [`HTTPSConnection`](https://docs.python.org/3.15/library/http.client.html#http.client.HTTPSConnection) добавлен новый параметр только по ключевому слову *max_response_headers*. Этот параметр переопределяет значение по умолчанию для максимального количества разрешенных заголовков ответа. (Внесено Александром Энрике Урилесом Ньето в [gh-131724](https://github.com/python/cpython/issues/131724).)

### http.server

- Логирование [`BaseHTTPRequestHandler`](https://docs.python.org/3.15/library/http.server.html#http.server.BaseHTTPRequestHandler), используемое [интерфейсом командной строки](https://docs.python.org/3.15/library/http.server.html#http-server-cli), по умолчанию выполняется с цветовой разметкой. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Юго ван Кеменаде в [gh-146292](https://github.com/python/cpython/issues/146292).)
- Добавлены [`default_content_type`](https://docs.python.org/3.15/library/http.server.html#http.server.SimpleHTTPRequestHandler.default_content_type) и опция командной строки [`--content-type`](https://docs.python.org/3.15/library/http.server.html#cmdoption-http.server-content-type) для возможности настройки заголовка `Content-Type` по умолчанию для файлов с неизвестными расширениями. (Внесено Джоном Комау и Юго ван Кеменаде в [gh-113471](https://github.com/python/cpython/issues/113471).)
- Добавлен новый аргумент по ключевому слову `extra_response_headers` в [`SimpleHTTPRequestHandler`](https://docs.python.org/3.15/library/http.server.html#http.server.SimpleHTTPRequestHandler) для поддержки пользовательских заголовков в ответах HTTP. (Внесено Антоном И. Сипосом в [gh-135057](https://github.com/python/cpython/issues/135057).)
- Добавлена опция [`-H/--header`](https://docs.python.org/3.15/library/http.server.html#cmdoption-http.server-H) в интерфейс командной строки **python -m http.server** для поддержки пользовательских заголовков в ответах HTTP. (Внесено Антоном И. Сипосом в [gh-135057](https://github.com/python/cpython/issues/135057).)

### importlib.metadata

- Ранее, при обращении к каталогу метаданных дистрибутива, не содержащему файл метаданных, `metadata()` и `Distribution.metadata` возвращали пустой объект `PackageMetadata`, как если бы файл присутствовал, но был пуст. Теперь в этом случае вызывается исключение `MetadataNotFound`. См. [importlib_metadata#493](https://github.com/python/importlib_metadata/issues/493) для получения контекста и обоснования, а также [gh-143387](https://github.com/python/cpython/issues/143387) для обоснования вопросов совместимости. (Внесено Джейсоном Р. Кумбсом.)

### inspect

- Добавлены параметры *inherit_class_doc* и *fallback_to_class_doc* для [`getdoc()`](https://docs.python.org/3.15/library/inspect.html#inspect.getdoc). (Внесено Сергеем Сторчаком в [gh-132686](https://github.com/python/cpython/issues/132686).)

### json

- Добавлен параметр *array_hook* в функции [`load()`](https://docs.python.org/3.15/library/json.html#json.load) и [`loads()`](https://docs.python.org/3.15/library/json.html#json.loads): позволяет использовать обратный вызов для литеральных массивов JSON, чтобы кастомизировать списки Python в результирующем декодированном объекте. Передача объединенного [`frozendict`](https://docs.python.org/3.15/builtins/stdtypes.html#frozendict) в параметр *object_pairs_hook* и [`tuple`](https://docs.python.org/3.15/builtins/stdtypes.html#tuple) в *array_hook* приведет к созданию глубоко вложенной неизменяемой структуры Python, представляющей данные JSON. (Внесено Жоао С. О. Буэно в [gh-146440](https://github.com/python/cpython/issues/146440).)

### locale

- [`setlocale()`](https://docs.python.org/3.15/library/locale.html#locale.setlocale) теперь поддерживает коды языка с модификаторами `@`. Модификаторы `@` больше не удаляются молча в [`getlocale()`](https://docs.python.org/3.15/library/locale.html#locale.getlocale), а включаются в код языка. (Внесено Сергеем Сторчаком в [gh-137729](https://github.com/python/cpython/issues/137729).)
- Функция [`locale.getdefaultlocale()`](https://docs.python.org/3.15/library/locale.html#locale.getdefaultlocale) снова стала поддерживаемой (снята пометка о устаревании). (Внесено Виктором Стиннером в [gh-130796](https://github.com/python/cpython/issues/130796).)

### math

- Добавлены функции [`math.isnormal()`](https://docs.python.org/3.15/library/math.html#math.isnormal) и [`math.issubnormal()`](https://docs.python.org/3.15/library/math.html#math.issubnormal). (Внесено Sergey B Kirpichev в [gh-132908](https://github.com/python/cpython/issues/132908).)
- Добавлены функции [`math.fmax()`](https://docs.python.org/3.15/library/math.html#math.fmax), [`math.fmin()`](https://docs.python.org/3.15/library/math.html#math.fmin) и [`math.signbit()`](https://docs.python.org/3.15/library/math.html#math.signbit). (Внесено Bénédikt Tran в [gh-135853](https://github.com/python/cpython/issues/135853).)

### mimetypes

- Добавлено больше типов MIME. (Внесено Benedikt Johannes, Charlie Lin, Foolbar, Gil Forcada и John Franey в [gh-144217](https://github.com/python/cpython/issues/144217), [gh-145720](https://github.com/python/cpython/issues/145720), [gh-140937](https://github.com/python/cpython/issues/140937), [gh-139959](https://github.com/python/cpython/issues/139959), [gh-145698](https://github.com/python/cpython/issues/145698), [gh-145718](https://github.com/python/cpython/issues/145718), [gh-145918](https://github.com/python/cpython/issues/145918) и [gh-144213](https://github.com/python/cpython/issues/144213).)
- Переименован `application/x-texinfo` в `application/texinfo`. (Внесено Charlie Lin в [gh-140165](https://github.com/python/cpython/issues/140165).)
- Изменен тип MIME для файлов `.ai` на `application/pdf`. (Внесено Stan Ulbrych в [gh-141239](https://github.com/python/cpython/issues/141239).)

### mmap

- [`mmap.mmap`](https://docs.python.org/3.15/library/mmap.html#mmap.mmap) теперь имеет параметр *trackfd* в Windows; если он установлен в `False`, файловый дескриптор, соответствующий *fileno*, не будет дублироваться. (Внесено Serhiy Storchaka в [gh-78502](https://github.com/python/cpython/issues/78502).)
- Добавлен метод [`mmap.mmap.set_name()`](https://docs.python.org/3.15/library/mmap.html#mmap.mmap.set_name) для аннотирования анонимного отображения памяти, если ядро Linux поддерживает *[PR_SET_VMA_ANON_NAME](https://manpages.debian.org/PR_SET_VMA(2const))* (Linux 5.17 или новее). (Внесено Donghee Na в [gh-142419](https://github.com/python/cpython/issues/142419).)

### os

- Добавлена функция [`os.statx()`](https://docs.python.org/3.15/library/os.html#os.statx) для версий ядра Linux 4.11 и новее с версиями glibc 2.28 и новее. (Внесено Jeffrey Bosboom и Victor Stinner в [gh-83714](https://github.com/python/cpython/issues/83714).)
- Функция [`os.makedirs()`](https://docs.python.org/3.15/library/os.html#os.makedirs) теперь имеет параметр *parent_mode*, позволяющий задавать режим для промежуточных каталогов. Это можно использовать для соответствия поведению в Python 3.6 и более ранних версиях, передав `parent_mode=mode`. (Внесено Zackery Spytz и Gregory P. Smith в [gh-86533](https://github.com/python/cpython/issues/86533).)

### os.path

- Добавлена поддержка режима all-but-last в [`realpath()`](https://docs.python.org/3.15/library/os.path.html#os.path.realpath). (Внесено Serhiy Storchaka в [gh-71189](https://github.com/python/cpython/issues/71189).)
- Параметр *strict* функции [`os.path.realpath()`](https://docs.python.org/3.15/library/os.path.html#os.path.realpath) принимает новое значение, [`os.path.ALLOW_MISSING`](https://docs.python.org/3.15/library/os.path.html#os.path.ALLOW_MISSING). При использовании этого значения ошибки, отличные от [`FileNotFoundError`](https://docs.python.org/3.15/builtins/exceptions.html#FileNotFoundError), будут повторно возбуждены; результирующий путь может отсутствовать, но он будет свободен от символьных ссылок. (Внесено Petr Viktorin для [**CVE 2025-4517**](https://www.cve.org/CVERecord?id=CVE-2025-4517).)

### pathlib

- [`pathlib.Path.mkdir()`](https://docs.python.org/3.15/library/pathlib.html#pathlib.Path.mkdir) теперь имеет параметр *parent_mode*, позволяющий задавать режим для промежуточных каталогов при `parents=True`. (Внесено Gregory P. Smith в [gh-86533](https://github.com/python/cpython/issues/86533).)

### pdb

- Использовать новую интерактивную оболочку в качестве оболочки ввода по умолчанию для [`pdb`](https://docs.python.org/3.15/library/pdb.html#module-pdb). (Внесено Tian Gao в [gh-145379](https://github.com/python/cpython/issues/145379).)

### pickle

- Добавлена поддержка сериализации (pickling) приватных методов и вложенных классов. (Внесено Zackery Spytz и Serhiy Storchaka в [gh-77188](https://github.com/python/cpython/issues/77188).)

### pickletools

- Вывод командного интерфейса [`pickletools`](https://docs.python.org/3.15/library/pickletools.html#module-pickletools) по умолчанию цветной. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Hugo van Kemenade в [gh-149026](https://github.com/python/cpython/issues/149026).)

### pprint

- Добавлен именованный аргумент *expand* для [`pprint.pprint()`](https://docs.python.org/3.15/library/pprint.html#pprint.pprint), [`pprint.pformat()`](https://docs.python.org/3.15/library/pprint.html#pprint.pformat), [`pprint.pp()`](https://docs.python.org/3.15/library/pprint.html#pprint.pp). Если он установлен в `True`, вывод будет отформатирован аналогично красиво отформатированному выводу [`json.dumps()`](https://docs.python.org/3.15/library/json.html#json.dumps) при наличии параметра *indent*. (Внесено Stefan Todoran, Semyon Moroz и Hugo van Kemenade в [gh-112632](https://github.com/python/cpython/issues/112632).)
- Добавлена поддержка t-строк в [`pprint`](https://docs.python.org/3.15/library/pprint.html#module-pprint). (Внесено Loïc Simon и Hugo van Kemenade в [gh-134551](https://github.com/python/cpython/issues/134551).)

### re

- [`re.prefixmatch()`](https://docs.python.org/3.15/library/re.html#re.prefixmatch) и соответствующий [`re.Pattern.prefixmatch()`](https://docs.python.org/3.15/library/re.html#re.Pattern.prefixmatch) были добавлены в качестве альтернативных, более явных названий для существующих и теперь [мягко устаревших](https://docs.python.org/3.15/glossary.html#term-soft-deprecated) API [`re.match()`](https://docs.python.org/3.15/library/re.html#re.match) и [`re.Pattern.match()`](https://docs.python.org/3.15/library/re.html#re.Pattern.match). Они предназначены для использования с целью устранения путаницы относительно значения термина *match* (совпадение), следуя мантре «Явное лучше, чем неявное» из Zen of Python. Большинство других библиотек регулярных выражений в других языках используют API с именем *match* для обозначения того, что в Python всегда называлось *search*. (Внесено Грегори П. Смитом в [gh-86519](https://github.com/python/cpython/issues/86519).)

### resource

- Добавлены новые константы: [`RLIMIT_NTHR`](https://docs.python.org/3.15/library/resource.html#resource.RLIMIT_NTHR), [`RLIMIT_UMTXP`](https://docs.python.org/3.15/library/resource.html#resource.RLIMIT_UMTXP), [`RLIMIT_THREADS`](https://docs.python.org/3.15/library/resource.html#resource.RLIMIT_THREADS), [`RLIM_SAVED_CUR`](https://docs.python.org/3.15/library/resource.html#resource.RLIM_SAVED_CUR) и [`RLIM_SAVED_MAX`](https://docs.python.org/3.15/library/resource.html#resource.RLIM_SAVED_MAX). (Внесено Сергеем Сторчаком в [gh-137512](https://github.com/python/cpython/issues/137512).)

### shelve

- Добавлен новый метод `reorganize()` в модуль [`shelve`](https://docs.python.org/3.15/library/shelve.html#module-shelve), используемый для восстановления неиспользуемого свободного пространства, ранее занимаемого удаленными записями. (Внесено Андреа Оливери в [gh-134004](https://github.com/python/cpython/issues/134004).)
- Добавлена поддержка пользовательских функций сериализации и десериализации в модуле [`shelve`](https://docs.python.org/3.15/library/shelve.html#module-shelve). (Внесено Фурканом Ондером в [gh-99631](https://github.com/python/cpython/issues/99631).)

### socket

- Добавлены константы для протокола ISO-TP CAN. (Внесено Патриком Меншелем и Стефаном Татшнером в [gh-86819](https://github.com/python/cpython/issues/86819).)

### sqlite3

- [Интерфейс командной строки](https://docs.python.org/3.15/library/sqlite3.html#sqlite3-cli) получил несколько новых функций:
    - Автодополнение SQL-ключевых слов по нажатию `Tab`. (Внесено Лонгом Таном в [gh-133393](https://github.com/python/cpython/issues/133393).)
    - Промпты, сообщения об ошибках и справочный текст теперь отображаются цветным. Эта функция включена по умолчанию, подробности см. в разделе [Управление цветом](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Станом Ульбрихом и Лукашем Лангой в [gh-133461](https://github.com/python/cpython/issues/133461).)
    - Автодополнение таблиц, индексов, триггеров, представлений, столбцов, функций и схем по нажатию `Tab`. (Внесено Лонгом Таном в [gh-136101](https://github.com/python/cpython/issues/136101).)

### ssl

- Добавлен индикатор [`ssl.HAS_PSK_TLS13`](https://docs.python.org/3.15/library/ssl.html#ssl.HAS_PSK_TLS13), указывающий, поддерживает ли модуль [`ssl`](https://docs.python.org/3.15/library/ssl.html#module-ssl) «Внешние PSK» в TLSv1.3, как описано в [**RFC 9258**](https://datatracker.ietf.org/doc/html/rfc9258.html). (Внесено Уиллом Чилдсом-Клайном в [gh-133624](https://github.com/python/cpython/issues/133624).)
- Добавлены новые методы для управления группами, используемыми для согласования ключей SSL:
    - [`ssl.SSLContext.set_groups()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_groups) устанавливает группы, разрешенные для согласования ключей, расширяя возможности предыдущего метода [`ssl.SSLContext.set_ecdh_curve()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_ecdh_curve). Этот новый API позволяет указывать несколько групп и поддерживает группы конечных полей и постквантовые группы в дополнение к кривым ECDH. Этот метод также можно использовать для управления тем, какие общие ключи отправляются в рукопожатии TLS.
    - [`ssl.SSLSocket.group()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLSocket.group) возвращает группу, выбранную для согласования ключей на текущем соединении после завершения рукопожатия TLS. Для вызова этого метода требуется OpenSSL версии 3.2 или выше.
    - [`ssl.SSLContext.get_groups()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.get_groups) возвращает список всех доступных групп согласования ключей, совместимых с минимальной и максимальной версиями TLS, установленными в текущем контексте. Для вызова этого метода требуется OpenSSL версии 3.5 или выше.
  (Внесено Роном Фредериком в [gh-136306](https://github.com/python/cpython/issues/136306).)
- Добавлен новый метод [`ssl.SSLContext.set_ciphersuites()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_ciphersuites) для установки шифров TLS 1.3. Для TLS 1.2 или более ранних версий следует продолжать использовать [`ssl.SSLContext.set_ciphers()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_ciphers). Оба вызова могут быть выполнены в одном и том же контексте, и выбранный набор шифров будет зависеть от версии TLS, согласованной при установлении соединения. (Внесено Роном Фредериком в [gh-137197](https://github.com/python/cpython/issues/137197).)
- Добавлены новые методы для управления алгоритмами подписи:
    - [`ssl.get_sigalgs()`](https://docs.python.org/3.15/library/ssl.html#ssl.get_sigalgs) возвращает список всех доступных алгоритмов подписи TLS. Для вызова этого метода требуется OpenSSL версии 3.4 или выше.
    - [`ssl.SSLContext.set_client_sigalgs()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_client_sigalgs) устанавливает алгоритмы подписи, разрешенные для аутентификации клиента на основе сертификатов.
    - [`ssl.SSLContext.set_server_sigalgs()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_server_sigalgs) устанавливает алгоритмы подписи, разрешенные серверу для завершения рукопожатия TLS.
    - [`ssl.SSLSocket.client_sigalg()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLSocket.client_sigalg) возвращает алгоритм подписи, выбранный для аутентификации клиента на текущем соединении. Для вызова этого метода требуется OpenSSL версии 3.5 или выше.
    - [`ssl.SSLSocket.server_sigalg()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLSocket.server_sigalg) возвращает алгоритм подписи, выбранный сервером для завершения рукопожатия TLS на текущем соединении. Для вызова этого метода требуется OpenSSL версии 3.5 или выше.
  (Внесено Роном Фредериком в [gh-138252](https://github.com/python/cpython/issues/138252).)

### subprocess

- [`subprocess.Popen.wait()`](https://docs.python.org/3.15/library/subprocess.html#subprocess.Popen.wait): когда `timeout` не равен `None` и платформа поддерживает это, для ожидания завершения процесса используется эффективный механизм, основанный на событиях:
    - Linux >= 5.3 использует [`os.pidfd_open()`](https://docs.python.org/3.15/library/os.html#os.pidfd_open) + [`select.poll()`](https://docs.python.org/3.15/library/select.html#select.poll).
    - macOS и другие варианты BSD используют [`select.kqueue()`](https://docs.python.org/3.15/library/select.html#select.kqueue) + `KQ_FILTER_PROC` + `KQ_NOTE_EXIT`.
    - Windows по-прежнему использует `WaitForSingleObject` (без изменений).
  Если ни один из этих механизмов недоступен, функция переходит к традиционному циклу ожидания (неблокирующий вызов и короткие паузы). (Внесено Giampaolo Rodola в [gh-83069](https://github.com/python/cpython/issues/83069).)

### symtable

- Добавлены методы [`symtable.Function.get_cells()`](https://docs.python.org/3.15/library/symtable.html#symtable.Function.get_cells) и [`symtable.Symbol.is_cell()`](https://docs.python.org/3.15/library/symtable.html#symtable.Symbol.is_cell). (Внесено Yashp002 в [gh-143504](https://github.com/python/cpython/issues/143504).)

### sys

- Добавлено пространство имён [`sys.abi_info`](https://docs.python.org/3.15/library/sys.html#sys.abi_info) для улучшения доступа к информации об ABI. (Внесено Klaus Zimmermann в [gh-137476](https://github.com/python/cpython/issues/137476).)

### sys.monitoring

- Теперь [другие события](https://docs.python.org/3.15/library/sys.monitoring.html#monitoring-event-global) ([`PY_THROW`](https://docs.python.org/3.15/library/sys.monitoring.html#monitoring-event-PY_THROW), [`PY_UNWIND`](https://docs.python.org/3.15/library/sys.monitoring.html#monitoring-event-PY_UNWIND), [`RAISE`](https://docs.python.org/3.15/library/sys.monitoring.html#monitoring-event-RAISE), [`EXCEPTION_HANDLED`](https://docs.python.org/3.15/library/sys.monitoring.html#monitoring-event-EXCEPTION_HANDLED) и [`RERAISE`](https://docs.python.org/3.15/library/sys.monitoring.html#monitoring-event-RERAISE)) можно включать и отключать для каждого объекта кода отдельно. Возвращение значения [`DISABLE`](https://docs.python.org/3.15/library/sys.monitoring.html#sys.monitoring.DISABLE) из обратного вызова для одного из этих событий отключает событие для всего объекта кода (для текущего инструмента), а не вызывает исключение [`ValueError`](https://docs.python.org/3.15/builtins/exceptions.html#ValueError), как в предыдущих версиях. (Внесено Gabriele N. Tornetta в [gh-146182](https://github.com/python/cpython/issues/146182).)

### tarfile

- [`data_filter()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.data_filter) теперь нормализует цели символьных ссылок, чтобы предотвратить атаки на обход путей. (Внесено Petr Viktorin в [gh-127987](https://github.com/python/cpython/issues/127987) и [**CVE 2025-4138**](https://www.cve.org/CVERecord?id=CVE-2025-4138).)
- [`extractall()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extractall) теперь пропускает исправление атрибутов каталогов, если каталог был удалён или заменён другим типом файла. (Внесено Petr Viktorin в [gh-127987](https://github.com/python/cpython/issues/127987) и [**CVE 2024-12718**](https://www.cve.org/CVERecord?id=CVE-2024-12718).)
- [`extract()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extract) и [`extractall()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extractall) теперь (пере)применяют фильтр извлечения при замене ссылки (жёсткой или символьной) копией другого элемента архива, а также при исправлении атрибутов каталогов. Первый из этих случаев вызывает новое исключение, [`LinkFallbackError`](https://docs.python.org/3.15/library/tarfile.html#tarfile.LinkFallbackError). (Внесено Petr Viktorin для [**CVE 2025-4330**](https://www.cve.org/CVERecord?id=CVE-2025-4330) и [**CVE 2024-12718**](https://www.cve.org/CVERecord?id=CVE-2024-12718).)
- [`extract()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extract) и [`extractall()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extractall) больше не извлекают отклонённые элементы, когда [`errorlevel()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.errorlevel) равен нулю. (Внесено Matt Prodani и Petr Viktorin в [gh-112887](https://github.com/python/cpython/issues/112887) и [**CVE 2025-4435**](https://www.cve.org/CVERecord?id=CVE-2025-4435).)
- [`extract()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extract) и [`extractall()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.extractall) теперь заменяют косые черты на обратные в целях символьных ссылок в Windows, чтобы предотвратить создание повреждённых ссылок. (Внесено Christoph Walcher в [gh-57911](https://github.com/python/cpython/issues/57911).)
- [`gettarinfo()`](https://docs.python.org/3.15/library/tarfile.html#tarfile.TarFile.gettarinfo) теперь заменяет обратные косые черты на косые в целях символьных ссылок в Windows для соответствия стандарту формата tar. (Внесено Daniele Nicolodi в [gh-151669](https://github.com/python/cpython/issues/151669).)

### threading

- Добавлены [`serialize_iterator`](https://docs.python.org/3.15/library/threading.html#threading.serialize_iterator), [`synchronized_iterator()`](https://docs.python.org/3.15/library/threading.html#threading.synchronized_iterator) и [`concurrent_tee()`](https://docs.python.org/3.15/library/threading.html#threading.concurrent_tee) для поддержки одновременного доступа к генераторам и итераторам. (Внесено Raymond Hettinger в [gh-124397](https://github.com/python/cpython/issues/124397).)

### timeit

- Вывод командного интерфейса модуля [`timeit`](https://docs.python.org/3.15/library/timeit.html#module-timeit) по умолчанию окрашивается. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Хуго ван Кеменаде в [gh-146609](https://github.com/python/cpython/issues/146609).)
- Командный интерфейс теперь по умолчанию окрашивает трассировки ошибок. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено И Хонгом в [gh-139374](https://github.com/python/cpython/issues/139374).)
- Целевое время для метода [`timeit.Timer.autorange()`](https://docs.python.org/3.15/library/timeit.html#timeit.Timer.autorange) теперь настраивается, а в командный интерфейс добавлен параметр `--target-time`. (Внесено Алессандро Куччи и Микка Коскинен в [gh-80642](https://github.com/python/cpython/issues/80642).)

### tkinter

- Метод `tkinter.Text.search()` теперь поддерживает два дополнительных аргумента: *nolinestop*, который позволяет поиску продолжаться через границы строк; и *strictlimits*, который ограничивает поиск указанным диапазоном. (Внесено Риханом Мехером в [gh-130848](https://github.com/python/cpython/issues/130848).)
- Введен новый метод `tkinter.Text.search_all()`. Этот метод позволяет искать все совпадения с шаблоном, используя опции `-all` и `-overlap` Tcl. (Внесено Риханом Мехером в [gh-130848](https://github.com/python/cpython/issues/130848).)
- Добавлены новые методы `pack_content()`, `place_content()` и `grid_content()`, которые используют команды Tk с новыми именами (введенными в Tk 8.6) вместо методов `*_slaves()`, использующих команды Tk с устаревшими именами. (Внесено Сергеем Сторчаком в [gh-143754](https://github.com/python/cpython/issues/143754).)
- Добавлены атрибуты `Event`: `user_data` для виртуальных событий Tk и `detail` для событий `Enter`, `Leave`, `FocusIn`, `FocusOut` и `ConfigureRequest`. (Внесено Маттиасом Кивернагелем и Сергеем Сторчаком в [gh-47655](https://github.com/python/cpython/issues/47655).)

### tokenize

- Вывод [командного интерфейса](https://docs.python.org/3.15/library/tokenize.html#tokenize-cli) модуля [`tokenize`](https://docs.python.org/3.15/library/tokenize.html#module-tokenize) по умолчанию окрашивается. Это можно контролировать с помощью [переменных окружения](https://docs.python.org/3.15/using/cmdline.html#using-on-controlling-color). (Внесено Хуго ван Кеменаде в [gh-148991](https://github.com/python/cpython/issues/148991).)

### tomllib

- Модуль [`tomllib`](https://docs.python.org/3.15/library/tomllib.html#module-tomllib) теперь поддерживает TOML 1.1.0. Это обновление с обратной совместимостью, что означает, что все корректные документы TOML 1.0.0 анализируются так же, как и раньше.
  Согласно [официальному журналу изменений TOML](https://github.com/toml-lang/toml/blob/main/CHANGELOG.md), изменения состоят в следующем:
    - Разрешены переносы строк и завершающие запятые в встроенных таблицах.
      Ранее встроенная таблица должна была находиться в одной строке и не могла заканчиваться завершающей запятой. Теперь это ограничение снято, поэтому следующий пример является корректным:
      ```
      tbl = {
         key      = "a string",
         moar-tbl =  {
            key = 1,
         },
      }
      ```
    - В обычные строки добавлена нотация `\xHH` для кодовых точек менее 255, а также экранирующая последовательность `\e` для символа Escape:
      ```
      null = "null byte: \x00; letter a: \x61"
      csi = "\e["
      ```
    - Секунды в значениях даты и времени теперь являются необязательными. Теперь корректны следующие примеры:
      ```
      dt = 2010-02-03 14:15
      t  = 14:15
      ```
  (Внесено Таниели Хуккинен в [gh-142956](https://github.com/python/cpython/issues/142956).)

### types

- Прокси-тип write-through для [`locals()`](https://docs.python.org/3.15/builtins/functions.html#locals) теперь доступен как [`types.FrameLocalsProxyType`](https://docs.python.org/3.15/library/types.html#types.FrameLocalsProxyType). Этот тип представляет тип атрибута [`frame.f_locals`](https://docs.python.org/3.15/reference/datamodel.html#frame.f_locals), как описано в [**PEP 667**](https://peps.python.org/pep-0667/). (Внесено Питером Бирмой в [gh-136492](https://github.com/python/cpython/issues/136492).)

### typing

- [**PEP 747**](https://peps.python.org/pep-0747/): Добавлен [`TypeForm`](https://docs.python.org/3.15/library/typing.html#typing.TypeForm), новая специальная форма для аннотирования значений, которые сами являются выражениями типов. `TypeForm[T]` означает «объект формы типа, описывающий `T` (или тип, присваиваемый `T`)». Во время выполнения `TypeForm(x)` просто возвращает `x`, что позволяет явно аннотировать значения форм типов без изменения поведения.
  Это помогает библиотекам, принимающим выражения типов, предоставленные пользователем (например, `int`, `str | None`, классы [`TypedDict`](https://docs.python.org/3.15/library/typing.html#typing.TypedDict) или `list[int]`), объявлять точные сигнатуры:
  ```
  from typing import Any, TypeForm
  def cast[T](typ: TypeForm[T], value: Any) -> T: ...
  ```
  (Внесено Йелле Зильстра в [gh-145033](https://github.com/python/cpython/issues/145033).)

- [**PEP 728**](https://peps.python.org/pep-0728/): Добавлена поддержка в [`TypedDict`](https://docs.python.org/3.15/library/typing.html#typing.TypedDict) аргументов класса *closed* и *extra_items*. Закрытый `TypedDict` не допускает дополнительных ключей, выходящих за пределы тех, что указаны в теле класса, тогда как `TypedDict` с `extra_items` допускает произвольные дополнительные элементы, значения которых имеют указанный тип. (Внесено Анжелой Лисс в [gh-137840](https://github.com/python/cpython/issues/137840).)
- Код вида `class ExtraTypeVars(P1[S], Protocol[T, T2]): ...` теперь вызывает [`TypeError`](https://docs.python.org/3.15/builtins/exceptions.html#TypeError), поскольку `S` не указан в параметрах `Protocol`. (Внесено Никитой Соболевым в [gh-137191](https://github.com/python/cpython/issues/137191).)
- Код вида `class B2(A[T2], Protocol[T1, T2]): ...` теперь корректно обрабатывает порядок параметров типов: он составляет `(T1, T2)`, а не `(T2, T1)`, как это ошибочно выводилось во время выполнения ранее. (Внесено Никитой Соболевым в [gh-137191](https://github.com/python/cpython/issues/137191).)
- [**PEP 800**](https://peps.python.org/pep-0800/): Добавлен [`@typing.disjoint_base`](https://docs.python.org/3.15/library/typing.html#typing.disjoint_base), новый декоратор, отмечающий класс как непересекающийся базовый класс. Это продвинутая функция, предназначенная в первую очередь для того, чтобы позволить проверщикам типов точно отражать семантику типов, определенных как встроенные или в скомпилированных расширениях, во время выполнения. Если класс `C` является непересекающимся базовым классом, то дочерние классы этого класса не могут наследоваться от других непересекающихся базовых классов, которые не являются родительскими или дочерними классами `C`. (Внесено Йелле Зилстром в [gh-148639](https://github.com/python/cpython/issues/148639).)
- [`TypeVarTuple`](https://docs.python.org/3.15/library/typing.html#typing.TypeVarTuple) теперь принимает именованные аргументы `bound`, `covariant`, `contravariant` и `infer_variance`, что соответствует интерфейсу [`TypeVar`](https://docs.python.org/3.15/library/typing.html#typing.TypeVar) и [`ParamSpec`](https://docs.python.org/3.15/library/typing.html#typing.ParamSpec). Семантика `bound` остается неопределенной в спецификации.

### unicodedata

- База данных Unicode обновлена до версии Unicode 17.0.0. (Внесено Бенджамином Питерсоном в [gh-138706](https://github.com/python/cpython/issues/138706).)
- Добавлены функции [`unicodedata.isxidstart()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.isxidstart) и [`unicodedata.isxidcontinue()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.isxidcontinue) для проверки того, может ли символ начинать или продолжать идентификатор согласно [Unicode Standard Annex #31](https://www.unicode.org/reports/tr31/). (Внесено Станом Ульбрихом в [gh-129117](https://github.com/python/cpython/issues/129117).)
- Добавлена функция [`iter_graphemes()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.iter_graphemes) для итерации по графемным кластерам в соответствии с правилами, определенными в [Unicode Standard Annex #29, “Unicode Text Segmentation”](https://www.unicode.org/reports/tr29/). Добавлены функции [`grapheme_cluster_break()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.grapheme_cluster_break), [`indic_conjunct_break()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.indic_conjunct_break) и [`extended_pictographic()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.extended_pictographic) для получения свойств символов, связанных с вышеупомянутым алгоритмом. (Внесено Сергеем Сторчаком и Гийомом Санчесом в [gh-74902](https://github.com/python/cpython/issues/74902).)
- Добавлена функция [`block()`](https://docs.python.org/3.15/library/unicodedata.html#unicodedata.block) для возврата [блока Unicode](https://www.unicode.org/versions/Unicode17.0.0/core-spec/chapter-3/#G64189), назначенного символу. (Внесено Станом Ульбрихом в [gh-66802](https://github.com/python/cpython/issues/66802).)

### unittest

- [`unittest.TestCase.assertLogs()`](https://docs.python.org/3.15/library/unittest.html#unittest.TestCase.assertLogs) теперь принимает форматтер для управления способом форматирования сообщений. (Внесено Гэрри Кэрнсом в [gh-134567](https://github.com/python/cpython/issues/134567).)
- [`unittest.TestCase.assertWarns()`](https://docs.python.org/3.15/library/unittest.html#unittest.TestCase.assertWarns) и [`unittest.TestCase.assertWarnsRegex()`](https://docs.python.org/3.15/library/unittest.html#unittest.TestCase.assertWarnsRegex) больше не подавляют предупреждения, которые не соответствуют указанной категории или регулярному выражению. Теперь поддерживаются вложенные контекстные менеджеры. (Внесено Сергеем Сторчаком в [gh-143231](https://github.com/python/cpython/issues/143231).)

### urllib.parse

- Добавлен параметр *missing_as_none* к функциям [`urlsplit()`](https://docs.python.org/3.15/library/urllib.parse.html#urllib.parse.urlsplit), [`urlparse()`](https://docs.python.org/3.15/library/urllib.parse.html#urllib.parse.urlparse) и [`urldefrag()`](https://docs.python.org/3.15/library/urllib.parse.html#urllib.parse.urldefrag). Добавлен параметр *keep_empty* к функциям [`urlunsplit()`](https://docs.python.org/3.15/library/urllib.parse.html#urllib.parse.urlunsplit) и [`urlunparse()`](https://docs.python.org/3.15/library/urllib.parse.html#urllib.parse.urlunparse). Это позволяет различать пустые и неопределенные компоненты URI и сохранять пустые компоненты. (Внесено Сергеем Сторчаком в [gh-67041](https://github.com/python/cpython/issues/67041).)

### venv

- На платформах POSIX каталоги platlib будут создаваться при необходимости при создании виртуальных окружений, вместо использования символической ссылки `lib64 -> lib`. Это означает, что purelib и platlib виртуальных окружений больше не используют общий каталог `lib` на платформах, где [`sys.platlibdir`](https://docs.python.org/3.15/library/sys.html#sys.platlibdir) не равен `lib`. (Внесено Рюй Си в [gh-133951](https://github.com/python/cpython/issues/133951).)

### warnings

- Улучшена фильтрация по модулю в [`warnings.warn_explicit()`](https://docs.python.org/3.15/library/warnings.html#warnings.warn_explicit), если аргумент *module* не передан. Теперь регулярное выражение модуля в фильтре предупреждений проверяется не только против имени файла с удаленным суффиксом `.py`, но и против имен модулей, конструируемых на основе различных родительских каталогов имени файла (с удалением суффиксов `/__init__.py`, `.py` и, в Windows, `.pyw`). (Внесено Сергеем Сторчаком в [gh-135801](https://github.com/python/cpython/issues/135801).)

### wave

- Добавлена поддержка аудио WAVE с плавающей точкой IEEE (`WAVE_FORMAT_IEEE_FLOAT`) в модуле [`wave`](https://docs.python.org/3.15/library/wave.html#module-wave).
- Добавлены методы [`wave.Wave_read.getformat()`](https://docs.python.org/3.15/library/wave.html#wave.Wave_read.getformat), [`wave.Wave_write.getformat()`](https://docs.python.org/3.15/library/wave.html#wave.Wave_write.getformat) и [`wave.Wave_write.setformat()`](https://docs.python.org/3.15/library/wave.html#wave.Wave_write.setformat) для явного управления форматом кадров.
- Метод [`wave.Wave_write.setparams()`](https://docs.python.org/3.15/library/wave.html#wave.Wave_write.setparams) принимает как кортежи из 7 элементов, включающие `format`, так и кортежи из 6 элементов для обратной совместимости (по умолчанию используется `WAVE_FORMAT_PCM`).
- Вывод в формате `WAVE_FORMAT_IEEE_FLOAT` теперь включает чанк `fact`, что требуется для не-PCM форматов WAVE.

(Внесено Лионелем Кеноном и Михелем В. Бейеном в [gh-60729](https://github.com/python/cpython/issues/60729).)

### webbrowser

- На macOS новый класс `webbrowser.MacOS` открывает URL-адреса с помощью **/usr/bin/open**, вместо конструирования и выполнения AppleScript через **osascript**. Браузер по умолчанию определяется из файла предпочтений LaunchServices с использованием модуля [`plistlib`](https://docs.python.org/3.15/library/plistlib.html#module-plistlib), при этом в качестве резервного варианта на новых установках используется `com.apple.Safari`. Для URL-адресов, не являющихся HTTP(S), используется команда **open -b <bundle-id>** для маршрутизации URL-адреса через браузер, а не через обработчик файлов ОС, что предотвращает атаки инъекции файлов. (Внесено Джеффом Лионом в [gh-137586](https://github.com/python/cpython/issues/137586).)

### xml

- Добавлена функция [`xml.is_valid_name()`](https://docs.python.org/3.15/library/xml.html#xml.is_valid_name) для проверки, может ли строка использоваться в качестве имени элемента или атрибута в XML. (Внесено Сергеем Сторчаком в [gh-139489](https://github.com/python/cpython/issues/139489).)
- Добавлена функция [`xml.is_valid_text()`](https://docs.python.org/3.15/library/xml.html#xml.is_valid_text) для проверки, может ли строка использоваться в XML-документе. (Внесено Сергеем Сторчаком в [gh-139489](https://github.com/python/cpython/issues/139489).)

### xml.parsers.expat

- Добавлены методы [`SetAllocTrackerActivationThreshold()`](https://docs.python.org/3.15/library/pyexpat.html#xml.parsers.expat.xmlparser.SetAllocTrackerActivationThreshold) и [`SetAllocTrackerMaximumAmplification()`](https://docs.python.org/3.15/library/pyexpat.html#xml.parsers.expat.xmlparser.SetAllocTrackerMaximumAmplification) к объектам [xmlparser](https://docs.python.org/3.15/library/pyexpat.html#xmlparser-objects) для настройки защиты от непропорционального потребления динамической памяти внутри парсера Expat. (Внесено Бенедиктом Траном в [gh-90949](https://github.com/python/cpython/issues/90949).)
- Добавлены методы [`SetBillionLaughsAttackProtectionActivationThreshold()`](https://docs.python.org/3.15/library/pyexpat.html#xml.parsers.expat.xmlparser.SetBillionLaughsAttackProtectionActivationThreshold) и [`SetBillionLaughsAttackProtectionMaximumAmplification()`](https://docs.python.org/3.15/library/pyexpat.html#xml.parsers.expat.xmlparser.SetBillionLaughsAttackProtectionMaximumAmplification) к объектам [xmlparser](https://docs.python.org/3.15/library/pyexpat.html#xmlparser-objects) для настройки защиты от атак типа [billion laughs](https://en.wikipedia.org/wiki/Billion_laughs_attack). (Внесено Бенедиктом Траном в [gh-90949](https://github.com/python/cpython/issues/90949).)

### zlib

- Разрешено объединение двух контрольных сумм Adler-32 с помощью функции [`adler32_combine()`](https://docs.python.org/3.15/library/zlib.html#zlib.adler32_combine). (Внесено Каллумом Аттридом и Бенедиктом Траном в [gh-134635](https://github.com/python/cpython/issues/134635).)
- Разрешено объединение двух контрольных сумм CRC-32 с помощью функции [`crc32_combine()`](https://docs.python.org/3.15/library/zlib.html#zlib.crc32_combine). (Внесено Бенедиктом Траном в [gh-134635](https://github.com/python/cpython/issues/134635).)

