## Оптимизации

- `mimalloc` теперь используется в качестве аллокатора по умолчанию для выделений сырой памяти, например, через [`PyMem_RawMalloc()`](https://docs.python.org/3.15/c-api/memory.html#c.PyMem_RawMalloc), для повышения производительности в [сборках без блокировки потока (free-threaded builds)](https://docs.python.org/3.15/glossary.html#term-free-threaded-build). (Внесено Kumar Aditya в [gh-144914](https://github.com/python/cpython/issues/144914).)

### base64 & binascii

- Базовая реализация base64 в CPython теперь кодирует в 2 раза быстрее и декодирует в 3 раза быстрее благодаря простым оптимизациям конвейерной обработки на уровне процессора. (Внесено Gregory P. Smith и Serhiy Storchaka в [gh-143262](https://github.com/python/cpython/issues/143262).)
- Реализация кодирования Ascii85, Base85 и Z85 переписана на C. Кодирование и декодирование теперь в два порядка быстрее и потребляет в два порядка меньше памяти. (Внесено James Seo и Serhiy Storchaka в [gh-101178](https://github.com/python/cpython/issues/101178).)
- Реализация Base32 переписана на C. Кодирование и декодирование теперь в два порядка быстрее. (Внесено James Seo в [gh-146192](https://github.com/python/cpython/issues/146192).)

### csv

- Определение разделителя в [`csv.Sniffer.sniff()`](https://docs.python.org/3.15/library/csv.html#csv.Sniffer.sniff) теперь выполняется в 1,6 раза быстрее. (Внесено Maurycy Pawłowski-Wieroński в [gh-137628](https://github.com/python/cpython/issues/137628).)

### Обновленный экспериментальный JIT-компилятор

Результаты из набора бенчмарков [pyperformance](https://github.com/python/pyperformance) показывают [7-8%](https://www.doesjitgobrrr.com/run/2026-09-25) геометрическое среднее улучшение производительности JIT по сравнению со стандартным интерпретатором CPython, собранным со всеми включенными оптимизациями, на x86-64 Linux. На AArch64 macOS JIT обеспечивает ускорение на [11-12%](https://www.doesjitgobrrr.com/run/2026-09-25) по сравнению с [интерпретатором с хвостовыми вызовами (tail calling interpreter)](3.14.html#whatsnew314-tail-call-interpreter) при включенных всех оптимизациях. Ускорение для сборок с JIT по сравнению со сборками без JIT варьируется от замедления примерно на 15% до ускорения более чем на 100% (игнорируя микробенчмарк `unpack_sequence`) на системах x86-64 Linux и AArch64 macOS.

Основные улучшения JIT-компилятора:

- Зависимость от LLVM 21 на этапе сборки
- Новый трассирующий фронтенд
- Базовое распределение регистров в JIT
- Дополнительные оптимизации JIT
- Поддержка разворачивания стека (unwinding) в GDB и GNU `backtrace()`
- Улучшенная генерация машинного кода

Зависимость от LLVM 21 на этапе сборки

JIT-компилятор теперь использует LLVM 21 для генерации шаблонов (stencils) на этапе сборки. Как и прежде, LLVM необходим только при сборке CPython с включенным JIT; конечным пользователям, запускающим Python, установка LLVM не требуется. Инструкции по установке LLVM можно найти в [документации JIT-компилятора](https://github.com/python/cpython/blob/main/Tools/jit/README.md) для всех поддерживаемых платформ. (Внесено Savannah Ostrowski в [gh-140973](https://github.com/python/cpython/issues/140973).)

Новый трассирующий фронтенд

JIT-компилятор теперь поддерживает значительно больше операций байткода и потоков управления, чем в Python 3.14, что позволяет ускорять работу более широкого спектра кода. Например, простое создание объектов Python теперь распознается JIT-компилятором 3.15. Перегруженные операции и генераторы также частично поддерживаются. Это стало возможным благодаря переработанному трассирующему фронтенду JIT, который записывает фактические пути выполнения через код, а не оценивает их, как это делала предыдущая реализация. (Внесено Ken Jin в [gh-139109](https://github.com/python/cpython/issues/139109). Поддержка Windows добавлена Mark Shannon в [gh-141703](https://github.com/python/cpython/issues/141703).)

Базовое распределение регистров в JIT

В оптимизатор JIT-компилятора добавлена базовая форма распределения регистров. Это позволяет JIT-компилятору полностью избегать определенных операций со стеком и вместо этого работать с регистрами. Это позволяет JIT создавать более эффективные трассы, избегая операций чтения и записи в память. (Внесено Mark Shannon в [gh-135379](https://github.com/python/cpython/issues/135379).)

Дополнительные оптимизации JIT

Теперь выполняется больше [пропагации констант (constant-propagation)](https://en.wikipedia.org/wiki/Constant_folding). Это означает, что когда JIT-компилятор обнаруживает, что определенные участки пользовательского кода приводят к константам, код может быть упрощен JIT. (Внесено Ken Jin и Savannah Ostrowski в [gh-132732](https://github.com/python/cpython/issues/132732).)

[Счетчики ссылок (Reference counts)](https://docs.python.org/3.15/glossary.html#term-reference-count) избегаются всякий раз, когда это безопасно. Это, как правило, снижает стоимость большинства операций в Python. (Внесено Ken Jin, Donghee Na, Zheao Li, Hai Zhu, Savannah Ostrowski, Reiden Ong, Noam Cohen, Tomas Roun, PuQing, Cajetan Rodrigues и Sacul в [gh-134584](https://github.com/python/cpython/issues/134584).)

Отслеживая уникальные ссылки на объекты, оптимизатор JIT теперь может устранять обновления счетчиков ссылок и выполнять операции in-place над целыми числами и числами с плавающей точкой. (Внесено Reiden Ong и Pieter Eendebak в [gh-143414](https://github.com/python/cpython/issues/143414) и [gh-146306](https://github.com/python/cpython/issues/146306).)

Оптимизатор JIT теперь поддерживает значительно больше операций, чем в 3.14. (Внесено Kumar Aditya, Ken Jin, Jiahao Li и Sacul в [gh-131798](https://github.com/python/cpython/issues/131798).)

Поддержка разворачивания стека (unwinding) в GDB и GNU `backtrace()`

JIT-компилятор теперь публикует информацию о разворачивании стека (unwind information) для сгенерированного машинного кода в интерфейс GDB на поддерживаемых платформах Linux ELF. Когда доступна регистрация кадров libgcc, та же информация о разворачивании стека также регистрируется для обходчиков стека GNU `backtrace()`. Это позволяет нативным отладчикам, обработчикам аварий и диагностическим инструментам, использующим эти механизмы, разворачивать стек через кадры JIT, а не останавливаться на сгенерированном коде. (Внесено Diego Russo и Pablo Galindo Salgado в [gh-146071](https://github.com/python/cpython/issues/146071) и [gh-149104](https://github.com/python/cpython/issues/149104).)

Улучшенная генерация машинного кода

Генератор машинного кода JIT-компилятора теперь производит более качественный машинный код для целей x86-64 и AArch64 macOS и Linux. В целом, пользователи должны наблюдать меньшее потребление памяти для сгенерированного машинного кода и более эффективный машинный код по сравнению с 3.14. (Внесено Brandt Bucher в [gh-136528](https://github.com/python/cpython/issues/136528) и [gh-135905](https://github.com/python/cpython/issues/135905). Реализация для AArch64 внесена Mark Shannon в [gh-139855](https://github.com/python/cpython/issues/139855). Дополнительные оптимизации для AArch64 внесены Mark Shannon и Diego Russo в [gh-140683](https://github.com/python/cpython/issues/140683) и [gh-142305](https://github.com/python/cpython/issues/142305).)

Поддерживаемость

Операции оптимизатора JIT были упрощены. Это стало возможным благодаря рефакторингу структур данных JIT. (Внесено Zhongtian Zheng в [gh-148211](https://github.com/python/cpython/issues/148211) и Hai Zhu в [gh-143421](https://github.com/python/cpython/issues/143421).)

## Удалено

### ast

- Конструкторы [узлов AST](https://docs.python.org/3.15/library/ast.html#ast-nodes) теперь вызывают [`TypeError`](https://docs.python.org/3.15/builtins/exceptions.html#TypeError), если пропущен обязательный аргумент или передан именованный аргумент, который не соответствует полю узла AST. Ранее эти случаи вызывали [`DeprecationWarning`](https://docs.python.org/3.15/builtins/exceptions.html#DeprecationWarning) начиная с Python 3.13. (Внесено Brian Schubert и Jelle Zijlstra в [gh-137600](https://github.com/python/cpython/issues/137600) и [gh-105858](https://github.com/python/cpython/issues/105858).)

### collections.abc

- [`collections.abc.ByteString`](https://docs.python.org/3.15/library/collections.abc.html#collections.abc.ByteString) удалён из `collections.abc.__all__`. `collections.abc.ByteString` был устаревшим начиная с Python 3.12, и его удаление запланировано на Python 3.17. (Внесено Alex Waygood в [gh-118803](https://github.com/python/cpython/issues/118803).)

### ctypes

- Удалена не задокументированная функция `ctypes.SetPointerType()`, которая была устаревшей начиная с Python 3.13. (Внесено Bénédikt Tran в [gh-133866](https://github.com/python/cpython/issues/133866).)

### datetime

- [`strptime()`](https://docs.python.org/3.15/library/datetime.html#datetime.datetime.strptime) теперь вызывает [`ValueError`](https://docs.python.org/3.15/builtins/exceptions.html#ValueError), если строка формата содержит `%d` (день месяца) без директивы года. Это было устаревшим начиная с Python 3.13. (Внесено Stan Ulbrych и Gregory P. Smith в [gh-70647](https://github.com/python/cpython/issues/70647).)

### glob

- Удалены не задокументированные функции `glob.glob0()` и `glob.glob1()`, которые были устаревшими начиная с Python 3.13. Вместо этого используйте [`glob.glob()`](https://docs.python.org/3.15/library/glob.html#glob.glob) и передавайте каталог в аргумент *root_dir*. (Внесено Barney Gale в [gh-137466](https://github.com/python/cpython/issues/137466).)

### http.server

- Удален класс `CGIHTTPRequestHandler` и флаг `--cgi` из командной строки **python -m http.server**. Они были устаревшими в Python 3.13. (Внесено Bénédikt Tran в [gh-133810](https://github.com/python/cpython/issues/133810).)

### importlib

- Методы `load_module()` класса [`Loader`](https://docs.python.org/3.15/library/importlib.html#importlib.abc.Loader) и его подклассов удалены. Система импорта больше не будет вызывать этот метод, если он определен в пользовательских подклассах. Этот метод был устаревшим в пользу [`exec_module()`](https://docs.python.org/3.15/library/importlib.html#importlib.abc.Loader.exec_module) начиная с Python 3.4. (Внесено Brett Cannon в [gh-97850](https://github.com/python/cpython/issues/97850).)

### importlib.resources

- Удален устаревший параметр `package` из функции [`importlib.resources.files()`](https://docs.python.org/3.15/library/importlib.resources.html#importlib.resources.files). (Внесено Semyon Moroz в [gh-138044](https://github.com/python/cpython/issues/138044).)

### pathlib

- Удален устаревший `pathlib.PurePath.is_reserved()`. Используйте [`os.path.isreserved()`](https://docs.python.org/3.15/library/os.path.html#os.path.isreserved) для обнаружения зарезервированных путей в Windows. (Внесено Nikita Sobolev в [gh-133875](https://github.com/python/cpython/issues/133875).)

### platform

- Удалена функция `platform.java_ver()`, которая была устаревшей начиная с Python 3.13. (Внесено Alexey Makridenko в [gh-133604](https://github.com/python/cpython/issues/133604).)

### sre_*

- Удалены модули `sre_compile`, `sre_constants` и `sre_parse`. (Внесено Stan Ulbrych в [gh-135994](https://github.com/python/cpython/issues/135994).)

### sysconfig

- Удален параметр *check_home* из [`sysconfig.is_python_build()`](https://docs.python.org/3.15/library/sysconfig.html#sysconfig.is_python_build). (Внесено Filipe Laíns в [gh-92897](https://github.com/python/cpython/issues/92897).)

### threading

- Удалена поддержка произвольных позиционных или именованных аргументов в C-реализации объектов [`RLock`](https://docs.python.org/3.15/library/threading.html#threading.RLock). Это было устаревшим в Python 3.14. (Внесено Bénédikt Tran в [gh-134087](https://github.com/python/cpython/issues/134087).)

### types

- Удален `codeobject.co_lnotab` из [`types.CodeType`](https://docs.python.org/3.15/library/types.html#types.CodeType), который был устаревшим начиная с Python 3.12 согласно [**PEP 626**](https://peps.python.org/pep-0626/). (Внесено Nikita Sobolev в [gh-134690](https://github.com/python/cpython/issues/134690).)

### typing

- [`typing.ByteString`](https://docs.python.org/3.15/library/typing.html#typing.ByteString) удален из `typing.__all__`. `typing.ByteString` был устаревшим начиная с Python 3.9, и его удаление запланировано на Python 3.17. (Внесено Alex Waygood в [gh-118803](https://github.com/python/cpython/issues/118803).)
- Не задокументированный синтаксис именованных аргументов для создания классов [`NamedTuple`](https://docs.python.org/3.15/library/typing.html#typing.NamedTuple) (например, `Point = NamedTuple("Point", x=int, y=int)`) больше не поддерживается. Используйте вместо этого синтаксис на основе классов или функциональный синтаксис. (Внесено Bénédikt Tran в [gh-133817](https://github.com/python/cpython/issues/133817).)
- Использование `TD = TypedDict("TD")` или `TD = TypedDict("TD", None)` для создания типа [`TypedDict`](https://docs.python.org/3.15/library/typing.html#typing.TypedDict) с нулевым количеством полей больше не поддерживается. Используйте вместо этого `class TD(TypedDict): pass` или `TD = TypedDict("TD", {})`. (Внесено Bénédikt Tran в [gh-133823](https://github.com/python/cpython/issues/133823).)
- Устаревший `typing.no_type_check_decorator` удален. (Внесено Nikita Sobolev в [gh-133601](https://github.com/python/cpython/issues/133601).)

### wave

- Удалены методы `getmark()`, `setmark()` и `getmarkers()` классов [`Wave_read`](https://docs.python.org/3.15/library/wave.html#wave.Wave_read) и [`Wave_write`](https://docs.python.org/3.15/library/wave.html#wave.Wave_write), которые были устаревшими начиная с Python 3.13. (Внесено Bénédikt Tran в [gh-133873](https://github.com/python/cpython/issues/133873).)

### zipimport

- Удален устаревший `zipimport.zipimporter.load_module()`. Используйте вместо этого [`zipimport.zipimporter.exec_module()`](https://docs.python.org/3.15/library/zipimport.html#zipimport.zipimporter.exec_module). (Внесено Jiahao Li в [gh-133656](https://github.com/python/cpython/issues/133656).)

## Устаревшие функции

### Новые устаревания

- [`ast`](https://docs.python.org/3.15/library/ast.html#module-ast):
    - Создание экземпляров абстрактных узлов AST (таких как [`ast.AST`](https://docs.python.org/3.15/library/ast.html#ast.AST) или `ast.expr`) устарело и будет вызывать ошибку в Python 3.20.
      (Внесено Brian Schubert в [gh-116021](https://github.com/python/cpython/issues/116021).)
- [`base64`](https://docs.python.org/3.15/library/base64.html#module-base64):
    - Принятие символов `+` и `/` с альтернативным алфавитом в [`b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.b64decode) и [`urlsafe_b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.urlsafe_b64decode) теперь устарело. В будущих версиях Python они будут вызывать ошибки в строгом режиме и игнорироваться в нестрогом режиме. (Внесено Serhiy Storchaka в [gh-125346](https://github.com/python/cpython/issues/125346).)
- CLI:
    - Опции командной строки [`-b`](https://docs.python.org/3.15/using/cmdline.html#cmdoption-b) и `-bb` устарели и запланированы к отключению (становлению no-ops) в Python 3.17. Эти опции в основном служили помощниками для перехода с Python 2 на 3. Начиная с Python 3.17, для этих случаев не будет вызываться [`BytesWarning`](https://docs.python.org/3.15/builtins/exceptions.html#BytesWarning); вместо этого следует использовать проверщик типов.
      (Внесено Nikita Sobolev в [gh-136355](https://github.com/python/cpython/issues/136355).)
- [`collections.abc`](https://docs.python.org/3.15/library/collections.abc.html#module-collections.abc):
    - Следующие утверждения теперь вызывают выдачу `DeprecationWarning` во время выполнения:
          - `from collections.abc import ByteString`
          - `import collections.abc; collections.abc.ByteString`.
      Предупреждения `DeprecationWarning` уже выдавались, если [`collections.abc.ByteString`](https://docs.python.org/3.15/library/collections.abc.html#collections.abc.ByteString) наследовался или использовался в качестве второго аргумента для [`isinstance()`](https://docs.python.org/3.15/builtins/functions.html#isinstance) или [`issubclass()`](https://docs.python.org/3.15/builtins/functions.html#issubclass), но ранее предупреждения не выдавались, если он просто импортировался или обращался из модуля `collections.abc`. (Внесено Alex Waygood в [gh-118803](https://github.com/python/cpython/issues/118803).)
- [`hashlib`](https://docs.python.org/3.15/library/hashlib.html#module-hashlib):
    - В конструкторах функций хеширования, таких как [`new()`](https://docs.python.org/3.15/library/hashlib.html#hashlib.new) или конструкторы с прямым названием хеша, такие как [`md5()`](https://docs.python.org/3.15/library/hashlib.html#hashlib.md5) и [`sha256()`](https://docs.python.org/3.15/library/hashlib.html#hashlib.sha256), необязательный параметр начальных данных также мог передаваться как именованный аргумент с именем `data=` или `string=` в различных реализациях [`hashlib`](https://docs.python.org/3.15/library/hashlib.html#module-hashlib).
      Поддержка именованного аргумента `string` теперь устарела и запланирована к удалению в Python 3.19. Для максимальной обратной совместимости предпочтительно передавать начальные данные как позиционный аргумент.
      (Внесено Bénédikt Tran в [gh-134978](https://github.com/python/cpython/issues/134978).)
- [`http.cookies`](https://docs.python.org/3.15/library/http.cookies.html#module-http.cookies):
    - [`Morsel.js_output`](https://docs.python.org/3.15/library/http.cookies.html#http.cookies.Morsel.js_output) и [`BaseCookie.js_output`](https://docs.python.org/3.15/library/http.cookies.html#http.cookies.BaseCookie.js_output) устарели и будут удалены в Python 3.19. Вместо них используйте [`Morsel.output`](https://docs.python.org/3.15/library/http.cookies.html#http.cookies.Morsel.output) или [`BaseCookie.output`](https://docs.python.org/3.15/library/http.cookies.html#http.cookies.BaseCookie.output). (Внесено kishorhange111 в [gh-148849](https://github.com/python/cpython/issues/148849).)
- [`imaplib`](https://docs.python.org/3.15/library/imaplib.html#module-imaplib):
    - Изменение [`IMAP4.file`](https://docs.python.org/3.15/library/imaplib.html#imaplib.IMAP4.file) теперь устарело и запланировано к удалению в Python 3.19. Это свойство теперь не используется, и изменение его значения *не* приводит к явному закрытию текущего файла. (Внесено Bénédikt Tran в [gh-142307](https://github.com/python/cpython/issues/142307).)
- [`profile`](https://docs.python.org/3.15/library/profile.html#module-profile):
    - Модуль `profile` устарел и будет удален в Python 3.17. Вместо него используйте [`profiling.tracing`](https://docs.python.org/3.15/library/profiling.tracing.html#module-profiling.tracing), который предоставляет совместимый API. Подробности смотрите в [**PEP 799**](https://peps.python.org/pep-0799/). (Внесено Pablo Galindo и László Kiss Kollár в [gh-138122](https://github.com/python/cpython/issues/138122).)
- [`re`](https://docs.python.org/3.15/library/re.html#module-re):
    - [`re.match()`](https://docs.python.org/3.15/library/re.html#re.match) и [`re.Pattern.match()`](https://docs.python.org/3.15/library/re.html#re.Pattern.match) теперь [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated) в пользу новых API [`re.prefixmatch()`](https://docs.python.org/3.15/library/re.html#re.prefixmatch) и [`re.Pattern.prefixmatch()`](https://docs.python.org/3.15/library/re.html#re.Pattern.prefixmatch), которые были добавлены как альтернативные, более явные имена. Они предназначены для использования, чтобы снять путаницу относительно того, что означает *match*, следуя мантре «Явное лучше, чем неявное» из Zen of Python. Большинство других библиотек регулярных выражений в других языках используют API с именем *match* для обозначения того, что в Python всегда называлось *search*.
      Мы **не** планируем удалять старое имя `match()`, так как оно использовалось в коде более 30 лет. Код, поддерживающий старые версии Python, должен продолжать использовать `match()`, тогда как новый код должен предпочитать `prefixmatch()`. Смотрите [prefixmatch() vs. match()](https://docs.python.org/3.15/library/re.html#prefixmatch-vs-match).
      (Внесено Gregory P. Smith в [gh-86519](https://github.com/python/cpython/issues/86519) и Hugo van Kemenade в [gh-148100](https://github.com/python/cpython/issues/148100).)
- [`struct`](https://docs.python.org/3.15/library/struct.html#module-struct):
    - Вызов `Struct.__new__()` без обязательного аргумента теперь устарел и будет удален в Python 3.20. Вызов метода [`__init__()`](https://docs.python.org/3.15/reference/datamodel.html#object.__init__) на инициализированном объекте [`Struct`](https://docs.python.org/3.15/library/struct.html#struct.Struct) устарел и будет удален в Python 3.20.
      (Внесено Sergey B Kirpichev и Serhiy Storchaka в [gh-143715](https://github.com/python/cpython/issues/143715).)
    - Коды типов `'F'` и `'D'` теперь [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated) в пользу двухбуквенных форм `'Zf'` и `'Zd'`. (Внесено Sergey B Kirpichev в [gh-121249](https://github.com/python/cpython/issues/121249).)
- [`typing`](https://docs.python.org/3.15/library/typing.html#module-typing):
    - Следующие утверждения теперь вызывают выдачу `DeprecationWarning` во время выполнения:
          - `from typing import ByteString`
          - `import typing; typing.ByteString`.
      Предупреждения `DeprecationWarning` уже выдавались, если [`typing.ByteString`](https://docs.python.org/3.15/library/typing.html#typing.ByteString) наследовался или использовался в качестве второго аргумента для [`isinstance()`](https://docs.python.org/3.15/builtins/functions.html#isinstance) или [`issubclass()`](https://docs.python.org/3.15/builtins/functions.html#issubclass), но ранее предупреждения не выдавались, если он просто импортировался или обращался из модуля `typing`. (Внесено Alex Waygood в [gh-118803](https://github.com/python/cpython/issues/118803).)
    - Устарело вызовы проверок [`isinstance()`](https://docs.python.org/3.15/builtins/functions.html#isinstance) и [`issubclass()`](https://docs.python.org/3.15/builtins/functions.html#issubclass) для классов протоколов, которые не были явно декорированы `runtime_checkable()`, но наследуются от класса протокола, поддерживающего проверку во время выполнения. В Python 3.20 это будет вызывать [`TypeError`](https://docs.python.org/3.15/builtins/exceptions.html#TypeError).
      (Внесено Bartosz Sławecki в [gh-132604](https://github.com/python/cpython/issues/132604).)
- [`webbrowser`](https://docs.python.org/3.15/library/webbrowser.html#module-webbrowser):
    - `webbrowser.MacOSXOSAScript` устарел в пользу `webbrowser.MacOS` и запланирован к удалению в Python 3.17. (Внесено Jeff Lyon в [gh-137586](https://github.com/python/cpython/issues/137586).)
- `__version__`:
    - Атрибуты `__version__`, `version` и `VERSION` устарели в этих модулях стандартной библиотеки и будут удалены в Python 3.20. Вместо них используйте [`sys.version_info`](https://docs.python.org/3.15/library/sys.html#sys.version_info).
          - [`argparse`](https://docs.python.org/3.15/library/argparse.html#module-argparse)
          - [`csv`](https://docs.python.org/3.15/library/csv.html#module-csv)
          - [`ctypes`](https://docs.python.org/3.15/library/ctypes.html#module-ctypes)
          - `ctypes.macholib`
          - [`decimal`](https://docs.python.org/3.15/library/decimal.html#module-decimal) (вместо этого используйте [`decimal.SPEC_VERSION`](https://docs.python.org/3.15/library/decimal.html#decimal.SPEC_VERSION))
          - [`http.server`](https://docs.python.org/3.15/library/http.server.html#module-http.server)
          - [`imaplib`](https://docs.python.org/3.15/library/imaplib.html#module-imaplib)
          - [`ipaddress`](https://docs.python.org/3.15/library/ipaddress.html#module-ipaddress)
          - [`json`](https://docs.python.org/3.15/library/json.html#module-json)
          - [`logging`](https://docs.python.org/3.15/library/logging.html#module-logging) (также устарел `__date__`)
          - [`optparse`](https://docs.python.org/3.15/library/optparse.html#module-optparse)
          - [`pickle`](https://docs.python.org/3.15/library/pickle.html#module-pickle)
          - [`platform`](https://docs.python.org/3.15/library/platform.html#module-platform)
          - [`re`](https://docs.python.org/3.15/library/re.html#module-re)
          - [`socketserver`](https://docs.python.org/3.15/library/socketserver.html#module-socketserver)
          - [`tabnanny`](https://docs.python.org/3.15/library/tabnanny.html#module-tabnanny)
          - [`tarfile`](https://docs.python.org/3.15/library/tarfile.html#module-tarfile)
          - [`tkinter.font`](https://docs.python.org/3.15/library/tkinter.font.html#module-tkinter.font)
          - [`tkinter.ttk`](https://docs.python.org/3.15/library/tkinter.ttk.html#module-tkinter.ttk)
          - [`wsgiref.simple_server`](https://docs.python.org/3.15/library/wsgiref.html#module-wsgiref.simple_server)
          - [`xml.etree.ElementTree`](https://docs.python.org/3.15/library/xml.etree.elementtree.html#module-xml.etree.ElementTree)
          - `xml.sax.expatreader`
          - [`xml.sax.handler`](https://docs.python.org/3.15/library/xml.sax.handler.html#module-xml.sax.handler)
          - [`zlib`](https://docs.python.org/3.15/library/zlib.html#module-zlib)
      (Внесено Hugo van Kemenade и Stan Ulbrych в [gh-76007](https://github.com/python/cpython/issues/76007).)

### Предстоит удаление в Python 3.16

- Система импорта:
    - Установка атрибута [`__loader__`](https://docs.python.org/3.15/reference/datamodel.html#module.__loader__) на модуль при одновременном неустановлении атрибута [`__spec__.loader`](https://docs.python.org/3.15/library/importlib.html#importlib.machinery.ModuleSpec.loader) устарела. В Python 3.16 атрибут `__loader__` перестанет устанавливаться или учитываться системой импорта или стандартной библиотекой.
- [`array`](https://docs.python.org/3.15/library/array.html#module-array):
    - Код формата `'u'` (`wchar_t`) устарел в документации с Python 3.3 и во время выполнения с Python 3.13. Вместо этого используйте код формата `'w'` ([`Py_UCS4`](https://docs.python.org/3.15/c-api/unicode.html#c.Py_UCS4)) для символов Unicode.
- [`asyncio`](https://docs.python.org/3.15/library/asyncio.html#module-asyncio):
    - `asyncio.iscoroutinefunction()` устарел и будет удален в Python 3.16; вместо этого используйте [`inspect.iscoroutinefunction()`](https://docs.python.org/3.15/library/inspect.html#inspect.iscoroutinefunction). (Внесено Jiahao Li и Kumar Aditya в [gh-122875](https://github.com/python/cpython/issues/122875).)
    - Система политик [`asyncio`](https://docs.python.org/3.15/library/asyncio.html#module-asyncio) устарела и будет удалена в Python 3.16. В частности, устарели следующие классы и функции:
          - [`asyncio.AbstractEventLoopPolicy`](https://docs.python.org/3.15/library/asyncio-policy.html#asyncio.AbstractEventLoopPolicy)
          - [`asyncio.DefaultEventLoopPolicy`](https://docs.python.org/3.15/library/asyncio-policy.html#asyncio.DefaultEventLoopPolicy)
          - [`asyncio.WindowsSelectorEventLoopPolicy`](https://docs.python.org/3.15/library/asyncio-policy.html#asyncio.WindowsSelectorEventLoopPolicy)
          - [`asyncio.WindowsProactorEventLoopPolicy`](https://docs.python.org/3.15/library/asyncio-policy.html#asyncio.WindowsProactorEventLoopPolicy)
          - [`asyncio.get_event_loop_policy()`](https://docs.python.org/3.15/library/asyncio-policy.html#asyncio.get_event_loop_policy)
          - [`asyncio.set_event_loop_policy()`](https://docs.python.org/3.15/library/asyncio-policy.html#asyncio.set_event_loop_policy)
      Пользователям следует использовать [`asyncio.run()`](https://docs.python.org/3.15/library/asyncio-runner.html#asyncio.run) или [`asyncio.Runner`](https://docs.python.org/3.15/library/asyncio-runner.html#asyncio.Runner) с параметром *loop_factory* для использования желаемой реализации цикла событий.
      Например, чтобы использовать [`asyncio.SelectorEventLoop`](https://docs.python.org/3.15/library/asyncio-eventloop.html#asyncio.SelectorEventLoop) в Windows:
      ```
      import asyncio
      async def main():
          ...
      asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
      ```
      (Внесено Kumar Aditya в [gh-127949](https://github.com/python/cpython/issues/127949).)
- [`builtins`](https://docs.python.org/3.15/library/builtins.html#module-builtins):
    - Побитовое инвертирование для логических типов, `~True` или `~False`, устарело с Python 3.12, поскольку оно дает неожиданные и неинтуитивные результаты (`-2` и `-1`). Для логического отрицания булева значения используйте `not x`. В редких случаях, когда необходимо побитовое инвертирование базового целого числа, явно преобразуйте значение в `int` (`~int(x)`).
- [`functools`](https://docs.python.org/3.15/library/functools.html#module-functools):
    - Вызов Python-реализации [`functools.reduce()`](https://docs.python.org/3.15/library/functools.html#functools.reduce) с *function* или *sequence* в качестве именованных аргументов устарел с Python 3.14.
- [`logging`](https://docs.python.org/3.15/library/logging.html#module-logging):
    - Поддержка пользовательских обработчиков журналов с аргументом *strm* устарела и запланирована к удалению в Python 3.16. Вместо этого определяйте обработчики с аргументом *stream*. (Внесено Mariusz Felisiak в [gh-115032](https://github.com/python/cpython/issues/115032).)
- [`mimetypes`](https://docs.python.org/3.15/library/mimetypes.html#module-mimetypes):
    - Корректные расширения начинаются с символа ‘.’ или являются пустыми для [`mimetypes.MimeTypes.add_type()`](https://docs.python.org/3.15/library/mimetypes.html#mimetypes.MimeTypes.add_type). Расширения без точки устарели и будут вызывать исключение [`ValueError`](https://docs.python.org/3.15/builtins/exceptions.html#ValueError) в Python 3.16. (Внесено Hugo van Kemenade в [gh-75223](https://github.com/python/cpython/issues/75223).)
- [`shutil`](https://docs.python.org/3.15/library/shutil.html#module-shutil):
    - Исключение `ExecError` устарело с Python 3.14. Оно не использовалось ни одной функцией в `shutil` с Python 3.4 и теперь является псевдонимом для [`RuntimeError`](https://docs.python.org/3.15/builtins/exceptions.html#RuntimeError).
- [`symtable`](https://docs.python.org/3.15/library/symtable.html#module-symtable):
    - Метод [`Class.get_methods`](https://docs.python.org/3.15/library/symtable.html#symtable.Class.get_methods) устарел с Python 3.14.
- [`sys`](https://docs.python.org/3.15/library/sys.html#module-sys):
    - Функция [`_enablelegacywindowsfsencoding()`](https://docs.python.org/3.15/library/sys.html#sys._enablelegacywindowsfsencoding) устарела с Python 3.13. Вместо этого используйте переменную окружения [`PYTHONLEGACYWINDOWSFSENCODING`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHONLEGACYWINDOWSFSENCODING).
- [`sysconfig`](https://docs.python.org/3.15/library/sysconfig.html#module-sysconfig):
    - Функция `sysconfig.expand_makefile_vars()` устарела с Python 3.14. Вместо этого используйте аргумент `vars` функции [`sysconfig.get_paths()`](https://docs.python.org/3.15/library/sysconfig.html#sysconfig.get_paths).
- [`tarfile`](https://docs.python.org/3.15/library/tarfile.html#module-tarfile):
    - Не документированный и неиспользуемый атрибут `TarFile.tarfile` устарел с Python 3.13.

### Предстоит удаление в Python 3.17

- [`datetime`](https://docs.python.org/3.15/library/datetime.html#module-datetime):
    - Вызовы [`strptime()`](https://docs.python.org/3.15/library/datetime.html#datetime.datetime.strptime) с использованием строки формата, содержащей `%e` (день месяца), без указания года. Это было объявлено устаревшим начиная с Python 3.15. (Внесено Станом Ульбрихом в [gh-70647](https://github.com/python/cpython/issues/70647).)
- [`collections.abc`](https://docs.python.org/3.15/library/collections.abc.html#module-collections.abc):
    - [`collections.abc.ByteString`](https://docs.python.org/3.15/library/collections.abc.html#collections.abc.ByteString) запланировано к удалению в Python 3.17.
      Используйте `isinstance(obj, collections.abc.Buffer)` для проверки того, реализует ли `obj` [протокол буфера](https://docs.python.org/3.15/c-api/buffer.html#bufferobjects) во время выполнения. Для использования в аннотациях типов используйте либо [`Buffer`](https://docs.python.org/3.15/library/collections.abc.html#collections.abc.Buffer), либо объединение, явно указывающее типы, поддерживаемые вашим кодом (например, `bytes | bytearray | memoryview`).
      Изначально `ByteString` предназначалась для того, чтобы быть абстрактным классом, служащим супертипом как для [`bytes`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes), так и для [`bytearray`](https://docs.python.org/3.15/builtins/stdtypes.html#bytearray). Однако, поскольку этот абстрактный класс никогда не содержал методов, знание о том, что объект является экземпляром `ByteString`, никогда не давало никакой полезной информации об объекте. Другие распространенные типы буферов, такие как [`memoryview`](https://docs.python.org/3.15/builtins/stdtypes.html#memoryview), также никогда не рассматривались как подтипы `ByteString` (ни во время выполнения, ни статическими проверщиками типов).
      Дополнительные сведения см. в [**PEP 688**](https://peps.python.org/pep-0688/#current-options). (Внесено Шантану Джином в [gh-91896](https://github.com/python/cpython/issues/91896).)
- [`encodings`](https://docs.python.org/3.15/library/codecs.html#module-encodings):
    - Передача не-ASCII-имен кодировок в [`encodings.normalize_encoding()`](https://docs.python.org/3.15/library/codecs.html#encodings.normalize_encoding) объявлено устаревшим и запланировано к удалению в Python 3.17. (Внесено Станом Ульбрихом в [gh-136702](https://github.com/python/cpython/issues/136702).)
- [`profile`](https://docs.python.org/3.15/library/profile.html#module-profile):
    - Модуль `profile` объявлен устаревшим и будет удален в Python 3.17. Вместо него используйте [`profiling.tracing`](https://docs.python.org/3.15/library/profiling.tracing.html#module-profiling.tracing), который предоставляет совместимый API. Подробности см. в [**PEP 799**](https://peps.python.org/pep-0799/). (Внесено Пабло Галиндо и Ласло Кисом Колларом в [gh-138122](https://github.com/python/cpython/issues/138122).)
- [`webbrowser`](https://docs.python.org/3.15/library/webbrowser.html#module-webbrowser):
    - `webbrowser.MacOSXOSAScript` объявлен устаревшим в пользу `webbrowser.MacOS`. ([gh-137586](https://github.com/python/cpython/issues/137586))
- [`typing`](https://docs.python.org/3.15/library/typing.html#module-typing):
    - До Python 3.14 объединения старого стиля реализовывались с помощью частного класса `typing._UnionGenericAlias`. Этот класс больше не нужен для реализации, но был сохранен для обратной совместимости, с запланированным удалением в Python 3.17. Пользователям следует использовать документированные вспомогательные средства интроспекции, такие как [`typing.get_origin()`](https://docs.python.org/3.15/library/typing.html#typing.get_origin) и [`typing.get_args()`](https://docs.python.org/3.15/library/typing.html#typing.get_args), вместо того чтобы полагаться на детали частной реализации.
    - [`typing.ByteString`](https://docs.python.org/3.15/library/typing.html#typing.ByteString), объявленный устаревшим начиная с Python 3.9, запланирован к удалению в Python 3.17.
      Используйте `isinstance(obj, collections.abc.Buffer)` для проверки того, реализует ли `obj` [протокол буфера](https://docs.python.org/3.15/c-api/buffer.html#bufferobjects) во время выполнения. Для использования в аннотациях типов используйте либо [`Buffer`](https://docs.python.org/3.15/library/collections.abc.html#collections.abc.Buffer), либо объединение, явно указывающее типы, поддерживаемые вашим кодом (например, `bytes | bytearray | memoryview`).
      Изначально `ByteString` предназначалась для того, чтобы быть абстрактным классом, служащим супертипом как для [`bytes`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes), так и для [`bytearray`](https://docs.python.org/3.15/builtins/stdtypes.html#bytearray). Однако, поскольку этот абстрактный класс никогда не содержал методов, знание о том, что объект является экземпляром `ByteString`, никогда не давало никакой полезной информации об объекте. Другие распространенные типы буферов, такие как [`memoryview`](https://docs.python.org/3.15/builtins/stdtypes.html#memoryview), также никогда не рассматривались как подтипы `ByteString` (ни во время выполнения, ни статическими проверщиками типов).
      Дополнительные сведения см. в [**PEP 688**](https://peps.python.org/pep-0688/#current-options). (Внесено Шантану Джином в [gh-91896](https://github.com/python/cpython/issues/91896).)
- [`tkinter`](https://docs.python.org/3.15/library/tkinter.html#module-tkinter):
    - Методы `tkinter.Variable` `trace_variable()`, `trace()` (псевдоним `trace_variable()`), `trace_vdelete()` и `trace_vinfo()`, объявленные устаревшими начиная с Python 3.14, запланированы к удалению в Python 3.17. Вместо них используйте `trace_add()`, `trace_remove()` и `trace_info()`. (Внесено Сергеем Сторчаком в [gh-120220](https://github.com/python/cpython/issues/120220).)

### Ожидаемое удаление в Python 3.18

- Больше не принимать булево значение, когда ожидается дескриптор файла. (Внесено Сергеем Сторчаком в [gh-82626](https://github.com/python/cpython/issues/82626).)
- [`decimal`](https://docs.python.org/3.15/library/decimal.html#module-decimal):
    - Нестандартный и не документированный спецификатор формата [`Decimal`](https://docs.python.org/3.15/library/decimal.html#decimal.Decimal) `'N'`, поддерживаемый только в C-реализации модуля `decimal`, объявлен устаревшим начиная с Python 3.13. (Внесено Сергеем Сторчаком в [gh-89902](https://github.com/python/cpython/issues/89902).)
- Устаревания, определенные в [**PEP 829**](https://peps.python.org/pep-0829/):
    - Строки `import` в файлах `*name*.pth` игнорируются без предупреждений.
  (Внесено Барри Уорсоном в [gh-148641](https://github.com/python/cpython/issues/148641).)

### Ожидаемое удаление в Python 3.19

- [`ctypes`](https://docs.python.org/3.15/library/ctypes.html#module-ctypes):
    - Имплицитное переключение на структуру данных, совместимую с MSVC, путём установки атрибута [`_pack_`](https://docs.python.org/3.15/library/ctypes.html#ctypes.Structure._pack_) без установки атрибута [`_layout_`](https://docs.python.org/3.15/library/ctypes.html#ctypes.Structure._layout_) на платформах, отличных от Windows.
- [`hashlib`](https://docs.python.org/3.15/library/hashlib.html#module-hashlib):
    - В конструкторах функций хеширования, таких как [`new()`](https://docs.python.org/3.15/library/hashlib.html#hashlib.new) или конструкторы с прямым указанием имени хеш-функции, такие как [`md5()`](https://docs.python.org/3.15/library/hashlib.html#hashlib.md5) и [`sha256()`](https://docs.python.org/3.15/library/hashlib.html#hashlib.sha256), необязательный параметр начальных данных также мог передаваться как именованный аргумент с именем `data=` или `string=` в различных реализациях `hashlib`.
      Поддержка именованного аргумента `string` теперь устарела и будет удалена в Python 3.19.
      До Python 3.13 именованный параметр `string` не поддерживался корректно в зависимости от реализации backend-функций хеширования. Для максимальной обратной совместимости рекомендуется передавать начальные данные как позиционный аргумент.
- [`http.cookies`](https://docs.python.org/3.15/library/http.cookies.html#module-http.cookies):
    - Метод [`http.cookies.Morsel.js_output()`](https://docs.python.org/3.15/library/http.cookies.html#http.cookies.Morsel.js_output) устарел и будет удалён в Python 3.19.
    - Метод [`http.cookies.BaseCookie.js_output()`](https://docs.python.org/3.15/library/http.cookies.html#http.cookies.BaseCookie.js_output) устарел и будет удалён в Python 3.19.
- [`imaplib`](https://docs.python.org/3.15/library/imaplib.html#module-imaplib):
    - Изменение атрибута [`IMAP4.file`](https://docs.python.org/3.15/library/imaplib.html#imaplib.IMAP4.file) теперь устарело и будет удалено в Python 3.19. Этот атрибут больше не используется, и изменение его значения не приводит к автоматическому закрытию текущего файла.
      До Python 3.14 этот атрибут использовался для реализации соответствующих методов `read()` и `readline()` для класса [`IMAP4`](https://docs.python.org/3.15/library/imaplib.html#imaplib.IMAP4), но с тех пор это больше не так.

### Предстоит удаление в Python 3.20

- Вызов метода `__new__()` класса [`struct.Struct`](https://docs.python.org/3.15/library/struct.html#struct.Struct) без аргумента *format* устарел и будет удалён в Python 3.20. Вызов метода [`__init__()`](https://docs.python.org/3.15/reference/datamodel.html#object.__init__) для уже инициализированных объектов `Struct` устарел и будет удалён в Python 3.20.
  (Внесено Sergey B Kirpichev и Serhiy Storchaka в [gh-143715](https://github.com/python/cpython/issues/143715).)
- Атрибуты `__version__`, `version` и `VERSION` устарели в следующих модулях стандартной библиотеки и будут удалены в Python 3.20. Вместо них следует использовать [`sys.version_info`](https://docs.python.org/3.15/library/sys.html#sys.version_info).
    - [`argparse`](https://docs.python.org/3.15/library/argparse.html#module-argparse)
    - [`csv`](https://docs.python.org/3.15/library/csv.html#module-csv)
    - [`ctypes`](https://docs.python.org/3.15/library/ctypes.html#module-ctypes)
    - `ctypes.macholib`
    - [`decimal`](https://docs.python.org/3.15/library/decimal.html#module-decimal) (вместо них используйте [`decimal.SPEC_VERSION`](https://docs.python.org/3.15/library/decimal.html#decimal.SPEC_VERSION))
    - [`http.server`](https://docs.python.org/3.15/library/http.server.html#module-http.server)
    - [`imaplib`](https://docs.python.org/3.15/library/imaplib.html#module-imaplib)
    - [`ipaddress`](https://docs.python.org/3.15/library/ipaddress.html#module-ipaddress)
    - [`json`](https://docs.python.org/3.15/library/json.html#module-json)
    - [`logging`](https://docs.python.org/3.15/library/logging.html#module-logging) (также устарел `__date__`)
    - [`optparse`](https://docs.python.org/3.15/library/optparse.html#module-optparse)
    - [`pickle`](https://docs.python.org/3.15/library/pickle.html#module-pickle)
    - [`platform`](https://docs.python.org/3.15/library/platform.html#module-platform)
    - [`re`](https://docs.python.org/3.15/library/re.html#module-re)
    - [`socketserver`](https://docs.python.org/3.15/library/socketserver.html#module-socketserver)
    - [`tabnanny`](https://docs.python.org/3.15/library/tabnanny.html#module-tabnanny)
    - [`tarfile`](https://docs.python.org/3.15/library/tarfile.html#module-tarfile)
    - [`tkinter.font`](https://docs.python.org/3.15/library/tkinter.font.html#module-tkinter.font)
    - [`tkinter.ttk`](https://docs.python.org/3.15/library/tkinter.ttk.html#module-tkinter.ttk)
    - [`wsgiref.simple_server`](https://docs.python.org/3.15/library/wsgiref.html#module-wsgiref.simple_server)
    - [`xml.etree.ElementTree`](https://docs.python.org/3.15/library/xml.etree.elementtree.html#module-xml.etree.ElementTree)
    - `xml.sax.expatreader`
    - [`xml.sax.handler`](https://docs.python.org/3.15/library/xml.sax.handler.html#module-xml.sax.handler)
    - [`zlib`](https://docs.python.org/3.15/library/zlib.html#module-zlib)
  (Внесено Hugo van Kemenade и Stan Ulbrych в [gh-76007](https://github.com/python/cpython/issues/76007).)
- Устаревания, определённые в [**PEP 829**](https://peps.python.org/pep-0829/):
    - Генерируются предупреждения для строк `import`, обнаруженных в файлах `*name*.pth`.
    - Файлы `*name*.pth` по умолчанию больше не декодируются в кодировке локали. Они **ДОЛЖНЫ** быть закодированы в `utf-8-sig`.
  (Внесено Barry Warsaw в [gh-148641](https://github.com/python/cpython/issues/148641).)
- [`ast`](https://docs.python.org/3.15/library/ast.html#module-ast):
    - Создание экземпляров абстрактных узлов AST (таких как [`ast.AST`](https://docs.python.org/3.15/library/ast.html#ast.AST) или `ast.expr`) устарело и будет вызывать ошибку в Python 3.20.
- [`typing`](https://docs.python.org/3.15/library/typing.html#module-typing):
    - Устарело использование проверок [`isinstance()`](https://docs.python.org/3.15/builtins/functions.html#isinstance) и [`issubclass()`](https://docs.python.org/3.15/builtins/functions.html#issubclass) для классов протоколов, которые не были явно декорированы `runtime_checkable()`, но наследуются от класса протокола, поддерживающего проверку во время выполнения. В Python 3.20 это будет вызывать [`TypeError`](https://docs.python.org/3.15/builtins/exceptions.html#TypeError).
      (Внесено Bartosz Sławecki в [gh-132604](https://github.com/python/cpython/issues/132604).)

### Ожидаемое удаление в будущих версиях

Следующие API будут удалены в будущем, хотя на данный момент дата их удаления не запланирована.

- [`argparse`](https://docs.python.org/3.15/library/argparse.html#module-argparse):
    - Вложенные группы аргументов и вложенные взаимоисключающие группы устарели.
    - Передача не задокументированного именованного аргумента *prefix_chars* в [`add_argument_group()`](https://docs.python.org/3.15/library/argparse.html#argparse.ArgumentParser.add_argument_group) теперь устарела.
    - Преобразователь типов [`argparse.FileType`](https://docs.python.org/3.15/library/argparse.html#argparse.FileType) устарел.
- [`builtins`](https://docs.python.org/3.15/library/builtins.html#module-builtins):
    - Генераторы: сигнатуры `throw(type, exc, tb)` и `athrow(type, exc, tb)` устарели: используйте вместо них `throw(exc)` и `athrow(exc)`, то есть сигнатуры с одним аргументом.
    - В настоящее время Python принимает числовые литералы, непосредственно за которыми следуют ключевые слова, например `0in x`, `1or x`, `0if 1else 2`. Это позволяет создавать запутанные и неоднозначные выражения, такие как `[0x1for x in y]` (которое можно интерпретировать как `[0x1 for x in y]` или как `[0x1f or x in y]`). Предупреждение о синтаксисе выдается, если числовой литерал непосредственно предшествует одному из ключевых слов [`and`](https://docs.python.org/3.15/reference/expressions.html#and), [`else`](https://docs.python.org/3.15/reference/compound_stmts.html#else), [`for`](https://docs.python.org/3.15/reference/compound_stmts.html#for), [`if`](https://docs.python.org/3.15/reference/compound_stmts.html#if), [`in`](https://docs.python.org/3.15/reference/expressions.html#in), [`is`](https://docs.python.org/3.15/reference/expressions.html#is) и [`or`](https://docs.python.org/3.15/reference/expressions.html#or). В будущей версии это будет изменено на ошибку синтаксиса. ([gh-87999](https://github.com/python/cpython/issues/87999))
    - Поддержка возврата типа, отличного от int, методами `__index__()` и `__int__()`: эти методы должны будут возвращать экземпляр строгого подкласса [`int`](https://docs.python.org/3.15/builtins/functions.html#int).
    - Поддержка возврата строгого подкласса [`float`](https://docs.python.org/3.15/builtins/functions.html#float) методом `__float__()`: эти методы должны будут возвращать экземпляр `float`.
    - Поддержка возврата строгого подкласса [`complex`](https://docs.python.org/3.15/builtins/functions.html#complex) методом `__complex__()`: эти методы должны будут возвращать экземпляр `complex`.
    - Передача комплексного числа в качестве аргумента *real* или *imag* в конструкторе [`complex()`](https://docs.python.org/3.15/builtins/functions.html#complex) теперь устарела; его следует передавать только как единственный позиционный аргумент. (Внесено Сергеем Сторчаком в [gh-109218](https://github.com/python/cpython/issues/109218).)
- [`calendar`](https://docs.python.org/3.15/library/calendar.html#module-calendar): константы `calendar.January` и `calendar.February` устарели и заменены на [`calendar.JANUARY`](https://docs.python.org/3.15/library/calendar.html#calendar.JANUARY) и [`calendar.FEBRUARY`](https://docs.python.org/3.15/library/calendar.html#calendar.FEBRUARY). (Внесено Prince Roshan в [gh-103636](https://github.com/python/cpython/issues/103636).)
- [`codecs`](https://docs.python.org/3.15/library/codecs.html#module-codecs): используйте [`open()`](https://docs.python.org/3.15/builtins/functions.html#open) вместо [`codecs.open()`](https://docs.python.org/3.15/library/codecs.html#codecs.open). ([gh-133038](https://github.com/python/cpython/issues/133038))
- `codeobject.co_lnotab`: используйте метод [`codeobject.co_lines()`](https://docs.python.org/3.15/reference/datamodel.html#codeobject.co_lines) вместо него.
- [`datetime`](https://docs.python.org/3.15/library/datetime.html#module-datetime):
    - [`utcnow()`](https://docs.python.org/3.15/library/datetime.html#datetime.datetime.utcnow): используйте `datetime.datetime.now(tz=datetime.UTC)`.
    - [`utcfromtimestamp()`](https://docs.python.org/3.15/library/datetime.html#datetime.datetime.utcfromtimestamp): используйте `datetime.datetime.fromtimestamp(timestamp, tz=datetime.UTC)`.
- [`gettext`](https://docs.python.org/3.15/library/gettext.html#module-gettext): Значение множественного числа должно быть целым числом.
- [`importlib`](https://docs.python.org/3.15/library/importlib.html#module-importlib):
    - Параметр *debug_override* в [`cache_from_source()`](https://docs.python.org/3.15/library/importlib.html#importlib.util.cache_from_source) устарел: используйте вместо него параметр *optimization*.
- [`importlib.metadata`](https://docs.python.org/3.15/library/importlib.metadata.html#module-importlib.metadata):
    - Кортежный интерфейс `EntryPoints`.
    - Имплицитное значение `None` в возвращаемых значениях.
- [`logging`](https://docs.python.org/3.15/library/logging.html#module-logging): метод `warn()` устарел начиная с Python 3.3, используйте [`warning()`](https://docs.python.org/3.15/library/logging.html#logging.warning) вместо него.
- [`mailbox`](https://docs.python.org/3.15/library/mailbox.html#module-mailbox): Использование ввода StringIO и текстового режима устарело, используйте вместо них BytesIO и двоичный режим.
- [`os`](https://docs.python.org/3.15/library/os.html#module-os): Вызов [`os.register_at_fork()`](https://docs.python.org/3.15/library/os.html#os.register_at_fork) в многопоточном процессе.
- [`os.path`](https://docs.python.org/3.15/library/os.path.html#module-os.path): [`os.path.commonprefix()`](https://docs.python.org/3.15/library/os.path.html#os.path.commonprefix) устарел, используйте [`os.path.commonpath()`](https://docs.python.org/3.15/library/os.path.html#os.path.commonpath) для префиксов путей. Функция `os.path.commonprefix()` устаревает из-за вводящего в заблуждение имени и модуля. Функция небезопасна для использования с префиксами путей, несмотря на то, что она включена в модуль, связанный с манипуляцией путями, что означает, что использование этой функции может случайно привести к появлению уязвимостей обхода путей в программах на Python.
- `pydoc.ErrorDuringImport`: Кортежное значение для параметра *exc_info* устарело, используйте экземпляр исключения.
- [`re`](https://docs.python.org/3.15/library/re.html#module-re): Теперь применяются более строгие правила для числовых ссылок на группы и имен групп в регулярных выражениях. В качестве числовой ссылки теперь принимается только последовательность цифр ASCII. Имя группы в шаблонах байтов и строках замены теперь может содержать только буквы и цифры ASCII, а также знак подчеркивания. (Внесено Сергеем Сторчаком в [gh-91760](https://github.com/python/cpython/issues/91760).)
- [`shutil`](https://docs.python.org/3.15/library/shutil.html#module-shutil): параметр *onerror* в [`rmtree()`](https://docs.python.org/3.15/library/shutil.html#shutil.rmtree) устарел в Python 3.12; используйте вместо него параметр *onexc*.
- Опции и протоколы [`ssl`](https://docs.python.org/3.15/library/ssl.html#module-ssl):
    - [`ssl.SSLContext`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext) без аргумента протокола устарел.
    - [`ssl.SSLContext`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext): [`set_npn_protocols()`](https://docs.python.org/3.15/library/ssl.html#ssl.SSLContext.set_npn_protocols) и `selected_npn_protocol()` устарели: используйте ALPN вместо них.
    - Опции `ssl.OP_NO_SSL*`
    - Опции `ssl.OP_NO_TLS*`
    - `ssl.PROTOCOL_SSLv3`
    - `ssl.PROTOCOL_TLS`
    - `ssl.PROTOCOL_TLSv1`
    - `ssl.PROTOCOL_TLSv1_1`
    - `ssl.PROTOCOL_TLSv1_2`
    - `ssl.TLSVersion.SSLv3`
    - `ssl.TLSVersion.TLSv1`
    - `ssl.TLSVersion.TLSv1_1`
- Методы [`threading`](https://docs.python.org/3.15/library/threading.html#module-threading):
    - `threading.Condition.notifyAll()`: используйте [`notify_all()`](https://docs.python.org/3.15/library/threading.html#threading.Condition.notify_all).
    - `threading.Event.isSet()`: используйте [`is_set()`](https://docs.python.org/3.15/library/threading.html#threading.Event.is_set).
    - `threading.Thread.isDaemon()`, [`threading.Thread.setDaemon()`](https://docs.python.org/3.15/library/threading.html#threading.Thread.setDaemon): используйте атрибут [`threading.Thread.daemon`](https://docs.python.org/3.15/library/threading.html#threading.Thread.daemon).
    - `threading.Thread.getName()`, [`threading.Thread.setName()`](https://docs.python.org/3.15/library/threading.html#threading.Thread.setName): используйте атрибут [`threading.Thread.name`](https://docs.python.org/3.15/library/threading.html#threading.Thread.name).
    - `threading.currentThread()`: используйте [`threading.current_thread()`](https://docs.python.org/3.15/library/threading.html#threading.current_thread).
    - `threading.activeCount()`: используйте [`threading.active_count()`](https://docs.python.org/3.15/library/threading.html#threading.active_count).
- [`typing.Text`](https://docs.python.org/3.15/library/typing.html#typing.Text) ([gh-92332](https://github.com/python/cpython/issues/92332)).
- Внутренний класс `typing._UnionGenericAlias` больше не используется для реализации [`typing.Union`](https://docs.python.org/3.15/library/typing.html#typing.Union). Для сохранения совместимости с пользователями, использующими этот приватный класс, будет предоставлен совместимый слой (shim) как минимум до Python 3.17. (Внесено Jelle Zijlstra в [gh-105499](https://github.com/python/cpython/issues/105499).)
- [`unittest.IsolatedAsyncioTestCase`](https://docs.python.org/3.15/library/unittest.html#unittest.IsolatedAsyncioTestCase): устарело возвращать значение, отличное от `None`, из тестового случая.
- Устаревшие функции [`urllib.parse`](https://docs.python.org/3.15/library/urllib.parse.html#module-urllib.parse): используйте [`urlparse()`](https://docs.python.org/3.15/library/urllib.parse.html#urllib.parse.urlparse) вместо них
    - `splitattr()`
    - `splithost()`
    - `splitnport()`
    - `splitpasswd()`
    - `splitport()`
    - `splitquery()`
    - `splittag()`
    - `splittype()`
    - `splituser()`
    - `splitvalue()`
    - `to_bytes()`
- [`wsgiref`](https://docs.python.org/3.15/library/wsgiref.html#module-wsgiref): `SimpleHandler.stdout.write()` не должен выполнять частичные записи.
- [`xml.etree.ElementTree`](https://docs.python.org/3.15/library/xml.etree.elementtree.html#module-xml.etree.ElementTree): Проверка истинности значения [`Element`](https://docs.python.org/3.15/library/xml.etree.elementtree.html#xml.etree.ElementTree.Element) устарела. В будущей версии она всегда будет возвращать `True`. Предпочтительно использовать явные проверки `len(elem)` или `elem is not None`.
- [`sys._clear_type_cache()`](https://docs.python.org/3.15/library/sys.html#sys._clear_type_cache) устарел: используйте [`sys._clear_internal_caches()`](https://docs.python.org/3.15/library/sys.html#sys._clear_internal_caches) вместо него.

### Мягкое устаревание

Не планируется удаление [мягко устаревших](https://docs.python.org/3.15/glossary.html#term-soft-deprecated) API.

- [`re.match()`](https://docs.python.org/3.15/library/re.html#re.match) и [`re.Pattern.match()`](https://docs.python.org/3.15/library/re.html#re.Pattern.match) теперь [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated) в пользу новых API [`re.prefixmatch()`](https://docs.python.org/3.15/library/re.html#re.prefixmatch) и [`re.Pattern.prefixmatch()`](https://docs.python.org/3.15/library/re.html#re.Pattern.prefixmatch), которые были добавлены в качестве альтернативных, более явных названий. Они предназначены для использования с целью устранения путаницы относительно значения термина *match* в соответствии с мантрой Zen of Python *«Явное лучше, чем неявное»*. Большинство других библиотек регулярных выражений в других языках используют API с названием *match* для обозначения того, что в Python всегда называлось *search*.
  Мы **не** планируем удалять старое имя `match()`, поскольку оно используется в коде более 30 лет. Код, поддерживающий старые версии Python, должен продолжать использовать `match()`, тогда как в новом коде следует отдавать предпочтение `prefixmatch()`. См. [prefixmatch() vs. match()](https://docs.python.org/3.15/library/re.html#prefixmatch-vs-match).
  (Внесено Грегори П. Смитом в [gh-86519](https://github.com/python/cpython/issues/86519) и Юго ван Кеменаде в [gh-148100](https://github.com/python/cpython/issues/148100).)
- Использование кодов типов формата `'F'` и `'D'` модуля [`struct`](https://docs.python.org/3.15/library/struct.html#module-struct) теперь [мягко устарело](https://docs.python.org/3.15/glossary.html#term-soft-deprecated) в пользу двухбуквенных форм `'Zf'` и `'Zd'`. (Внесено Сергеем Б. Кирпичевым в [gh-121249](https://github.com/python/cpython/issues/121249).)

## Изменения в C API

### Новые возможности

- Добавлены функции [`PyArg_ParseArray()`](https://docs.python.org/3.15/c-api/arg.html#c.PyArg_ParseArray) и [`PyArg_ParseArrayAndKeywords()`](https://docs.python.org/3.15/c-api/arg.html#c.PyArg_ParseArrayAndKeywords) для разбора аргументов функций, использующих соглашение о вызовах [`METH_FASTCALL`](https://docs.python.org/3.15/c-api/structures.html#c.METH_FASTCALL). (Внесено Виктором Стиннером в [gh-144175](https://github.com/python/cpython/issues/144175).)
- Добавлены следующие функции для нового типа [`frozendict`](https://docs.python.org/3.15/builtins/stdtypes.html#frozendict):
    - [`PyAnyDict_Check()`](https://docs.python.org/3.15/c-api/dict.html#c.PyAnyDict_Check)
    - [`PyAnyDict_CheckExact()`](https://docs.python.org/3.15/c-api/dict.html#c.PyAnyDict_CheckExact)
    - [`PyFrozenDict_Check()`](https://docs.python.org/3.15/c-api/dict.html#c.PyFrozenDict_Check)
    - [`PyFrozenDict_CheckExact()`](https://docs.python.org/3.15/c-api/dict.html#c.PyFrozenDict_CheckExact)
    - [`PyFrozenDict_New()`](https://docs.python.org/3.15/c-api/dict.html#c.PyFrozenDict_New)
  (Внесено Виктором Стиннером в [gh-141510](https://github.com/python/cpython/issues/141510).)
- Добавлены функции экспорта/импорта [**PEP 757**](https://peps.python.org/pep-0757/) в ограниченный C API:
    - [`PyLong_GetNativeLayout()`](https://docs.python.org/3.15/c-api/long.html#c.PyLong_GetNativeLayout)
    - [`PyLong_Export()`](https://docs.python.org/3.15/c-api/long.html#c.PyLong_Export)
    - [`PyLong_FreeExport()`](https://docs.python.org/3.15/c-api/long.html#c.PyLong_FreeExport)
    - [`PyLongWriter_Create()`](https://docs.python.org/3.15/c-api/long.html#c.PyLongWriter_Create)
    - [`PyLongWriter_Finish()`](https://docs.python.org/3.15/c-api/long.html#c.PyLongWriter_Finish)
    - [`PyLongWriter_Discard()`](https://docs.python.org/3.15/c-api/long.html#c.PyLongWriter_Discard)
  (Внесено Сергеем Кирпичевым в [gh-143869](https://github.com/python/cpython/issues/143869).)
- Добавлена функция [`PyObject_CallFinalizerFromDealloc()`](https://docs.python.org/3.15/c-api/lifecycle.html#c.PyObject_CallFinalizerFromDealloc) в ограниченный C API. (Внесено Виктором Стиннером в [gh-146063](https://github.com/python/cpython/issues/146063).)
- Добавлены функции [`PySys_GetAttr()`](https://docs.python.org/3.15/c-api/sys.html#c.PySys_GetAttr), [`PySys_GetAttrString()`](https://docs.python.org/3.15/c-api/sys.html#c.PySys_GetAttrString), [`PySys_GetOptionalAttr()`](https://docs.python.org/3.15/c-api/sys.html#c.PySys_GetOptionalAttr) и [`PySys_GetOptionalAttrString()`](https://docs.python.org/3.15/c-api/sys.html#c.PySys_GetOptionalAttrString) в качестве замен для [`PySys_GetObject()`](https://docs.python.org/3.15/c-api/sys.html#c.PySys_GetObject). (Внесено Сергеем Сторчаком в [gh-108512](https://github.com/python/cpython/issues/108512).)
- Добавлена функция [`PyUnstable_Unicode_GET_CACHED_HASH()`](https://docs.python.org/3.15/c-api/unicode.html#c.PyUnstable_Unicode_GET_CACHED_HASH) для получения кэшированного хэша строки. См. документацию для описания ограничений. (Внесено Петром Викторином в [gh-131510](https://github.com/python/cpython/issues/131510).)
- Добавлен API для проверки совместимости ABI модуля расширения: [`Py_mod_abi`](https://docs.python.org/3.15/c-api/module.html#c.Py_mod_abi), [`PyABIInfo_Check()`](https://docs.python.org/3.15/c-api/stable.html#c.PyABIInfo_Check) и [`PyABIInfo_VAR`](https://docs.python.org/3.15/c-api/stable.html#c.PyABIInfo_VAR). (Внесено Петром Викторином в [gh-137210](https://github.com/python/cpython/issues/137210).)

- Реализовать [**PEP 782**](https://peps.python.org/pep-0782/), [API PyBytesWriter](https://docs.python.org/3.15/c-api/bytes.html#pybyteswriter). Добавлены функции:
    - [`PyBytesWriter_Create()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_Create)
    - [`PyBytesWriter_Discard()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_Discard)
    - [`PyBytesWriter_Finish()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_Finish)
    - [`PyBytesWriter_FinishWithPointer()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_FinishWithPointer)
    - [`PyBytesWriter_FinishWithSize()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_FinishWithSize)
    - [`PyBytesWriter_Format()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_Format)
    - [`PyBytesWriter_GetData()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_GetData)
    - [`PyBytesWriter_GetSize()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_GetSize)
    - [`PyBytesWriter_Grow()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_Grow)
    - [`PyBytesWriter_GrowAndUpdatePointer()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_GrowAndUpdatePointer)
    - [`PyBytesWriter_Resize()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_Resize)
    - [`PyBytesWriter_WriteBytes()`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter_WriteBytes)
  (Внесено Виктором Стиннером в [gh-129813](https://github.com/python/cpython/issues/129813).)
- [`PyCriticalSection`](https://docs.python.org/3.15/c-api/synchronization.html#c.PyCriticalSection) и связанные с ним функции добавлены в Стабильный ABI. (Внесено Петром Викторином в [gh-149225](https://github.com/python/cpython/issues/149225).)
- Добавлен новый C API [`PyImport_CreateModuleFromInitfunc()`](https://docs.python.org/3.15/c-api/import.html#c.PyImport_CreateModuleFromInitfunc) для создания модуля из *spec* и *initfunc*. (Внесено Итамаром Ореном в [gh-116146](https://github.com/python/cpython/issues/116146).)
- Добавлена функция [`PyTuple_FromArray()`](https://docs.python.org/3.15/c-api/tuple.html#c.PyTuple_FromArray) для создания [`tuple`](https://docs.python.org/3.15/builtins/stdtypes.html#tuple) из массива. (Внесено Виктором Стиннером в [gh-111489](https://github.com/python/cpython/issues/111489).)
- Добавлен новый хук экспорта модулей, [`PyModExport_*`](https://docs.python.org/3.15/c-api/extension-modules.html#c.PyModExport_modulename).
  (Внесено Петром Викторином в [**PEP 793**](https://peps.python.org/pep-0793/) и [gh-140550](https://github.com/python/cpython/issues/140550).)
- Добавлены функции, гарантированно безопасные для использования в обработчиках [`tp_traverse`](https://docs.python.org/3.15/c-api/typeobj.html#c.PyTypeObject.tp_traverse): [`PyObject_GetTypeData_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyObject_GetTypeData_DuringGC), [`PyObject_GetItemData_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyObject_GetItemData_DuringGC), [`PyType_GetModuleState_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyType_GetModuleState_DuringGC), [`PyModule_GetState_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyModule_GetState_DuringGC), [`PyModule_GetToken_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyModule_GetToken_DuringGC), [`PyType_GetBaseByToken_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyType_GetBaseByToken_DuringGC), [`PyType_GetModule_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyType_GetModule_DuringGC), [`PyType_GetModuleByToken_DuringGC()`](https://docs.python.org/3.15/c-api/gcsupport.html#c.PyType_GetModuleByToken_DuringGC). (Внесено Петром Викторином в [gh-145925](https://github.com/python/cpython/issues/145925).)
- Добавлена функция [`PyObject_Dump()`](https://docs.python.org/3.15/c-api/object.html#c.PyObject_Dump) для выгрузки объекта в `stderr`. Она должна использоваться только для отладки. (Внесено Виктором Стиннером в [gh-141070](https://github.com/python/cpython/issues/141070).)
- Реализован [**PEP 820**](https://peps.python.org/pep-0820/): `PySlot` – единая система слотов для C API. См. [Definition slots](https://docs.python.org/3.15/c-api/slots.html#capi-slots) для документации.
  Это добавляет:
    - Структуру [`PySlot`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot);
    - Функцию [`PyType_FromSlots()`](https://docs.python.org/3.15/c-api/type.html#c.PyType_FromSlots);
    - Новые идентификаторы слотов: [`Py_slot_end`](https://docs.python.org/3.15/c-api/slots.html#c.Py_slot_end), [`Py_slot_invalid`](https://docs.python.org/3.15/c-api/slots.html#c.Py_slot_invalid); [`Py_slot_subslots`](https://docs.python.org/3.15/c-api/slots.html#c.Py_slot_subslots), [`Py_tp_slots`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_slots), [`Py_mod_slots`](https://docs.python.org/3.15/c-api/module.html#c.Py_mod_slots); [`Py_tp_name`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_name), [`Py_tp_basicsize`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_basicsize), [`Py_tp_extra_basicsize`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_extra_basicsize), [`Py_tp_itemsize`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_itemsize), [`Py_tp_flags`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_flags), [`Py_tp_metaclass`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_metaclass), [`Py_tp_module`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_module);
    - Удобные макросы: [`PySlot_DATA`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_DATA), [`PySlot_FUNC`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_FUNC), [`PySlot_SIZE`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_SIZE), [`PySlot_INT64`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_INT64), [`PySlot_UINT64`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_UINT64), [`PySlot_STATIC_DATA`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_STATIC_DATA), [`PySlot_END`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_END), [`PySlot_PTR`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_PTR), [`PySlot_PTR_STATIC`](https://docs.python.org/3.15/c-api/slots.html#c.PySlot_PTR_STATIC).
  Функция [`PyModule_FromSlotsAndSpec()`](https://docs.python.org/3.15/c-api/module.html#c.PyModule_FromSlotsAndSpec) и хук экспорта модулей `PyModExport` [module export hook](https://docs.python.org/3.15/c-api/extension-modules.html#extension-export-hook) также используют новую структуру `PySlot`.
  Следующие функции [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated):
    - [`PyType_FromSpec()`](https://docs.python.org/3.15/c-api/type.html#c.PyType_FromSpec)
    - [`PyType_FromSpecWithBases()`](https://docs.python.org/3.15/c-api/type.html#c.PyType_FromSpecWithBases)
    - [`PyType_FromModuleAndSpec()`](https://docs.python.org/3.15/c-api/type.html#c.PyType_FromModuleAndSpec)
    - [`PyType_FromMetaclass()`](https://docs.python.org/3.15/c-api/type.html#c.PyType_FromMetaclass)
    - [`PyModule_FromDefAndSpec()`](https://docs.python.org/3.15/c-api/module.html#c.PyModule_FromDefAndSpec)
    - [`PyModule_FromDefAndSpec2()`](https://docs.python.org/3.15/c-api/module.html#c.PyModule_FromDefAndSpec2)
    - [`PyModule_ExecDef()`](https://docs.python.org/3.15/c-api/module.html#c.PyModule_ExecDef)
  Слоты [`Py_tp_bases`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_bases) и [`Py_tp_base`](https://docs.python.org/3.15/c-api/type.html#c.Py_tp_base) теперь эквивалентны: их можно установить либо в один тип, либо в кортеж типов. Предпочтителен слот `Py_tp_bases`; если указаны оба, второй игнорируется.
  (Внесено Петром Викторином в [gh-149044](https://github.com/python/cpython/issues/149044).)
- Добавлены функции [`PyUnstable_ThreadState_SetStackProtection()`](https://docs.python.org/3.15/c-api/threads.html#c.PyUnstable_ThreadState_SetStackProtection) и [`PyUnstable_ThreadState_ResetStackProtection()`](https://docs.python.org/3.15/c-api/threads.html#c.PyUnstable_ThreadState_ResetStackProtection) для установки базового адреса защиты стека и размера защиты стека состояния потока Python. (Внесено Виктором Стиннером в [gh-139653](https://github.com/python/cpython/issues/139653).)
- Добавлена функция C API [`PyUnstable_SetImmortal()`](https://docs.python.org/3.15/c-api/object.html#c.PyUnstable_SetImmortal) для пометки объектов как [бессмертных](https://docs.python.org/3.15/glossary.html#term-immortal). (Внесено Кумаром Адитой в [gh-143300](https://github.com/python/cpython/issues/143300).)
- Восстановлена приватная провизорная функция `_Py_InitializeMain()`, удаленная в Python 3.14. (Внесено Виктором Стиннером в [gh-142417](https://github.com/python/cpython/issues/142417).)
- Добавлены функции [`PyUnstable_DumpTraceback()`](https://docs.python.org/3.15/c-api/exceptions.html#c.PyUnstable_DumpTraceback) и [`PyUnstable_DumpTracebackThreads()`](https://docs.python.org/3.15/c-api/exceptions.html#c.PyUnstable_DumpTracebackThreads) для вывода трассировок стека Python. (Внесено Алексеем Малышевым в [gh-145559](https://github.com/python/cpython/issues/145559).)

### Изменённые C API

- Если установлен флаг [`Py_TPFLAGS_MANAGED_DICT`](https://docs.python.org/3.15/c-api/typeobj.html#c.Py_TPFLAGS_MANAGED_DICT) или [`Py_TPFLAGS_MANAGED_WEAKREF`](https://docs.python.org/3.15/c-api/typeobj.html#c.Py_TPFLAGS_MANAGED_WEAKREF), то должен быть установлен и флаг [`Py_TPFLAGS_HAVE_GC`](https://docs.python.org/3.15/c-api/typeobj.html#c.Py_TPFLAGS_HAVE_GC). (Внесено Sergey Miryanov в [gh-134786](https://github.com/python/cpython/issues/134786).)
- [`PyDateTime_IMPORT`](https://docs.python.org/3.15/c-api/datetime.html#c.PyDateTime_IMPORT) теперь потокобезопасен. Код, который напрямую проверяет `PyDateTimeAPI` на `NULL`, должен быть обновлен для вызова `PyDateTime_IMPORT`. (Внесено Kumar Aditya в [gh-141563](https://github.com/python/cpython/issues/141563).)

### Удалённые C API

- Удалены устаревшие функции `PyUnicode`:
    - `PyUnicode_AsDecodedObject()`: используйте [`PyCodec_Decode()`](https://docs.python.org/3.15/c-api/codec.html#c.PyCodec_Decode) вместо неё.
    - `PyUnicode_AsDecodedUnicode()`: используйте [`PyCodec_Decode()`](https://docs.python.org/3.15/c-api/codec.html#c.PyCodec_Decode) вместо неё; обратите внимание, что некоторые кодировщики (например, «base64») могут возвращать тип, отличный от [`str`](https://docs.python.org/3.15/builtins/stdtypes.html#str), например [`bytes`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes).
    - `PyUnicode_AsEncodedObject()`: используйте [`PyCodec_Encode()`](https://docs.python.org/3.15/c-api/codec.html#c.PyCodec_Encode) вместо неё.
    - `PyUnicode_AsEncodedUnicode()`: используйте [`PyCodec_Encode()`](https://docs.python.org/3.15/c-api/codec.html#c.PyCodec_Encode) вместо неё; обратите внимание, что некоторые кодировщики (например, «base64») могут возвращать тип, отличный от [`bytes`](https://docs.python.org/3.15/builtins/stdtypes.html#bytes), например [`str`](https://docs.python.org/3.15/builtins/stdtypes.html#str).
  (Внесено Stan Ulbrych в [gh-133612](https://github.com/python/cpython/issues/133612).)
- `PyImport_ImportModuleNoBlock()`: устаревший псевдоним [`PyImport_ImportModule()`](https://docs.python.org/3.15/c-api/import.html#c.PyImport_ImportModule). (Внесено Bénédikt Tran в [gh-133644](https://github.com/python/cpython/issues/133644).)
- `PyWeakref_GetObject()` и `PyWeakref_GET_OBJECT`: используйте [`PyWeakref_GetRef()`](https://docs.python.org/3.15/c-api/weakref.html#c.PyWeakref_GetRef) вместо них. Проект [pythoncapi-compat](https://github.com/python/pythoncapi-compat) можно использовать для получения `PyWeakref_GetRef()` в Python 3.12 и более ранних версиях. (Внесено Bénédikt Tran в [gh-133644](https://github.com/python/cpython/issues/133644).)
- Удалена устаревшая функция `PySys_ResetWarnOptions()`. Вместо этого очищайте [`sys.warnoptions`](https://docs.python.org/3.15/library/sys.html#sys.warnoptions) и `warnings.filters`.
  (Внесено Nikita Sobolev в [gh-138886](https://github.com/python/cpython/issues/138886).)

Следующие функции удалены в пользу [`PyConfig_Get()`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get). Проект [pythoncapi-compat](https://github.com/python/pythoncapi-compat) можно использовать для получения `PyConfig_Get()` в Python 3.13 и более ранних версиях.

- Функции инициализации Python:
    - `Py_GetExecPrefix()`: используйте [`PyConfig_Get("base_exec_prefix")`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get) ([`sys.base_exec_prefix`](https://docs.python.org/3.15/library/sys.html#sys.base_exec_prefix)) вместо неё. Используйте `PyConfig_Get("exec_prefix")` ([`sys.exec_prefix`](https://docs.python.org/3.15/library/sys.html#sys.exec_prefix)), если необходимо обрабатывать [виртуальные окружения](https://docs.python.org/3.15/library/venv.html#venv-def).
    - `Py_GetPath()`: используйте [`PyConfig_Get("module_search_paths")`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get) ([`sys.path`](https://docs.python.org/3.15/library/sys.html#sys.path)) вместо неё.
    - `Py_GetPrefix()`: используйте [`PyConfig_Get("base_prefix")`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get) ([`sys.base_prefix`](https://docs.python.org/3.15/library/sys.html#sys.base_prefix)) вместо неё. Используйте `PyConfig_Get("prefix")` ([`sys.prefix`](https://docs.python.org/3.15/library/sys.html#sys.prefix)), если необходимо обрабатывать [виртуальные окружения](https://docs.python.org/3.15/library/venv.html#venv-def).
    - `Py_GetProgramFullPath()`: используйте [`PyConfig_Get("executable")`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get) ([`sys.executable`](https://docs.python.org/3.15/library/sys.html#sys.executable)) вместо неё.
    - `Py_GetProgramName()`: используйте [`PyConfig_Get("executable")`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get) ([`sys.executable`](https://docs.python.org/3.15/library/sys.html#sys.executable)) вместо неё.
    - `Py_GetPythonHome()`: используйте [`PyConfig_Get("home")`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig_Get) или переменную окружения [`PYTHONHOME`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHONHOME) вместо неё.
  (Внесено Bénédikt Tran в [gh-133644](https://github.com/python/cpython/issues/133644).)

### Устаревшие C API

- Поддержка [**PEP 456**](https://peps.python.org/pep-0456/) для предоставления внешнего определения схемы хеширования строк объявлена устаревшей. Удаление запланировано на Python 3.19.
  Ранее встраивающие приложения могли определить [`Py_HASH_ALGORITHM`](https://docs.python.org/3.15/c-api/hash.html#c.Py_HASH_ALGORITHM) как `Py_HASH_EXTERNAL`, чтобы указать, что схема хеширования предоставляется извне, однако эта функция была не задокументирована, не протестирована и, скорее всего, не использовалась.
  (Внесено Bénédikt Tran в [gh-141226](https://github.com/python/cpython/issues/141226).)
- Для форматов беззнаковых целых чисел в [`PyArg_ParseTuple()`](https://docs.python.org/3.15/c-api/arg.html#c.PyArg_ParseTuple) теперь объявлено устаревшим принятие целых чисел Python со значением, превышающим максимальное значение для соответствующего типа C, или меньшим минимального значения для соответствующего знакового целочисленного типа того же размера. (Внесено Serhiy Storchaka в [gh-132629](https://github.com/python/cpython/issues/132629).)
- [`PyBytes_FromStringAndSize(NULL, len)`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytes_FromStringAndSize) и [`_PyBytes_Resize()`](https://docs.python.org/3.15/c-api/bytes.html#c._PyBytes_Resize) [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated), вместо них следует использовать API [`PyBytesWriter`](https://docs.python.org/3.15/c-api/bytes.html#c.PyBytesWriter). (Внесено Victor Stinner в [gh-129813](https://github.com/python/cpython/issues/129813).)
- `_PyObject_CallMethodId()`, `_PyObject_GetAttrId()` и `_PyUnicode_FromId()` устарели начиная с Python 3.15 и будут удалены в Python 3.20. Вместо них следует использовать [`PyUnicode_InternFromString()`](https://docs.python.org/3.15/c-api/unicode.html#c.PyUnicode_InternFromString) и кэшировать результат в состоянии модуля, а затем вызывать [`PyObject_CallMethod()`](https://docs.python.org/3.15/c-api/call.html#c.PyObject_CallMethod) или [`PyObject_GetAttr()`](https://docs.python.org/3.15/c-api/object.html#c.PyObject_GetAttr). (Внесено Victor Stinner в [gh-141049](https://github.com/python/cpython/issues/141049).)
- Поле [`cval`](https://docs.python.org/3.15/c-api/complex.html#c.PyComplexObject.cval) типа [`PyComplexObject`](https://docs.python.org/3.15/c-api/complex.html#c.PyComplexObject) объявлено устаревшим. Для преобразования комплексного числа Python в представление C [`Py_complex`](https://docs.python.org/3.15/c-api/complex.html#c.Py_complex) и обратно следует использовать [`PyComplex_AsCComplex()`](https://docs.python.org/3.15/c-api/complex.html#c.PyComplex_AsCComplex) и [`PyComplex_FromCComplex()`](https://docs.python.org/3.15/c-api/complex.html#c.PyComplex_FromCComplex). (Внесено Sergey B Kirpichev в [gh-128813](https://github.com/python/cpython/issues/128813).)
- Функции [`_Py_c_sum()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_sum), [`_Py_c_diff()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_diff), [`_Py_c_neg()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_neg), [`_Py_c_prod()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_prod), [`_Py_c_quot()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_quot), [`_Py_c_pow()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_pow) и [`_Py_c_abs()`](https://docs.python.org/3.15/c-api/complex.html#c._Py_c_abs) [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated). (Внесено Sergey B Kirpichev в [gh-128813](https://github.com/python/cpython/issues/128813).)
- [`bytes_warning`](https://docs.python.org/3.15/c-api/init_config.html#c.PyConfig.bytes_warning) устарел начиная с Python 3.15 и будет удален в Python 3.17. (Внесено Nikita Sobolev в [gh-136355](https://github.com/python/cpython/issues/136355).)
- Макрос `Py_INFINITY` [мягко устарел](https://docs.python.org/3.15/glossary.html#term-soft-deprecated), вместо него следует использовать `INFINITY` из стандартной библиотеки C11 `<math.h>`. (Внесено Sergey B Kirpichev в [gh-141004](https://github.com/python/cpython/issues/141004).)
- Следующие макросы [мягко устарели](https://docs.python.org/3.15/glossary.html#term-soft-deprecated):
    - [`Py_ALIGNED`](https://docs.python.org/3.15/c-api/intro.html#c.Py_ALIGNED): Предпочтительно использовать `alignas`.
    - [`PY_FORMAT_SIZE_T`](https://docs.python.org/3.15/c-api/intro.html#c.PY_FORMAT_SIZE_T): Используйте `"z"` напрямую.
    - [`Py_LL`](https://docs.python.org/3.15/c-api/intro.html#c.Py_LL) и [`Py_ULL`](https://docs.python.org/3.15/c-api/intro.html#c.Py_ULL): Используйте стандартные суффиксы `LL` и `ULL`.
    - [`PY_LONG_LONG`](https://docs.python.org/3.15/c-api/intro.html#c.PY_LONG_LONG), [`PY_LLONG_MIN`](https://docs.python.org/3.15/c-api/intro.html#c.PY_LLONG_MIN), [`PY_LLONG_MAX`](https://docs.python.org/3.15/c-api/intro.html#c.PY_LLONG_MAX), [`PY_ULLONG_MAX`](https://docs.python.org/3.15/c-api/intro.html#c.PY_ULLONG_MAX), [`PY_INT32_T`](https://docs.python.org/3.15/c-api/intro.html#c.PY_INT32_T), [`PY_UINT32_T`](https://docs.python.org/3.15/c-api/intro.html#c.PY_UINT32_T), [`PY_INT64_T`](https://docs.python.org/3.15/c-api/intro.html#c.PY_INT64_T), [`PY_UINT64_T`](https://docs.python.org/3.15/c-api/intro.html#c.PY_UINT64_T), [`PY_SIZE_MAX`](https://docs.python.org/3.15/c-api/intro.html#c.PY_SIZE_MAX): Используйте типы и пределы C99.
    - [`Py_UNICODE_SIZE`](https://docs.python.org/3.15/c-api/intro.html#c.Py_UNICODE_SIZE): Используйте `sizeof(wchar_t)` напрямую.
    - [`Py_VA_COPY`](https://docs.python.org/3.15/c-api/intro.html#c.Py_VA_COPY): Используйте `va_copy` напрямую.
  Макрос [`Py_UNICODE_WIDE`](https://docs.python.org/3.15/c-api/intro.html#c.Py_UNICODE_WIDE), который был запланирован к удалению, теперь [мягко устарел](https://docs.python.org/3.15/glossary.html#term-soft-deprecated).
  (Внесено Petr Viktorin в [gh-146175](https://github.com/python/cpython/issues/146175).)
- `Py_MATH_El` и `Py_MATH_PIl` устарели начиная с Python 3.15 и будут удалены в Python 3.20. (Внесено Sergey B Kirpichev в [gh-141004](https://github.com/python/cpython/issues/141004).)

## Изменения в сборке

- Убрано неявное переключение на встроенную копию библиотеки `libmpdec`. Теперь это должно быть явно включено путём установки [`--with-system-libmpdec`](https://docs.python.org/3.15/using/configure.html#cmdoption-with-system-libmpdec) в значение `no` или использования `--without-system-libmpdec`. (Внесено Sergey B Kirpichev в [gh-115119](https://github.com/python/cpython/issues/115119).)
- Новый параметр конфигурации [`--with-missing-stdlib-config=FILE`](https://docs.python.org/3.15/using/configure.html#cmdoption-with-missing-stdlib-config) позволяет дистрибьюторам передавать файл конфигурации в формате [JSON](https://www.json.org/json-en.html), содержащий пользовательские сообщения об ошибках для модулей [стандартной библиотеки](https://docs.python.org/3.15/glossary.html#term-standard-library), которые отсутствуют или упакованы отдельно. (Внесено Stan Ulbrych и Petr Viktorin в [gh-139707](https://github.com/python/cpython/issues/139707).)
- Новый параметр конфигурации [`--with-pymalloc-hugepages`](https://docs.python.org/3.15/using/configure.html#cmdoption-with-pymalloc-hugepages) включает поддержку больших страниц для арен [pymalloc](https://docs.python.org/3.15/c-api/memory.html#pymalloc). При включении размер арены увеличивается до 2 МБ, а выделение памяти использует `MAP_HUGETLB` (Linux) или `MEM_LARGE_PAGES` (Windows) с автоматическим переключением на обычные страницы. На Windows используйте `build.bat --pymalloc-hugepages`. Во время выполнения большие страницы должны быть явно включены путём установки переменной окружения [`PYTHON_PYMALLOC_HUGEPAGES`](https://docs.python.org/3.15/using/cmdline.html#envvar-PYTHON_PYMALLOC_HUGEPAGES) в значение `1`. (Внесено Pablo Galindo Salgado в [gh-144319](https://github.com/python/cpython/issues/144319).)
- Теперь поддерживается аннотирование использования анонимных mmap, если ядро Linux поддерживает *[PR_SET_VMA_ANON_NAME](https://manpages.debian.org/PR_SET_VMA(2const))* (Linux 5.17 или новее). Аннотации видны в `/proc/<pid>/maps`, если ядро поддерживает эту функцию и Python запускается с параметром [`-X dev`](https://docs.python.org/3.15/using/cmdline.html#cmdoption-X), либо Python собран в [режиме отладки](https://docs.python.org/3.15/using/configure.html#debug-build). (Внесено Donghee Na в [gh-141770](https://github.com/python/cpython/issues/141770).)
- Теперь CPython собирается с включенными указателями кадров (frame pointers) по умолчанию ([**PEP 831**](https://peps.python.org/pep-0831/)). Для отключения используйте [`--without-frame-pointers`](https://docs.python.org/3.15/using/configure.html#cmdoption-without-frame-pointers).
  Авторам C-расширений и нативных библиотек, собираемых с помощью пользовательских систем сборки, следует убедиться, что цепочка разворачивания стека (unwind chain) сохранена. Обычно это делается добавлением флагов `-fno-omit-frame-pointer` и аналогичных в `CFLAGS`. См. документацию к [`--without-frame-pointers`](https://docs.python.org/3.15/using/configure.html#cmdoption-without-frame-pointers) для получения информации о конкретных флагах, используемых Python.
  (Внесено Pablo Galindo Salgado и Savannah Ostrowski в [gh-149201](https://github.com/python/cpython/issues/149201).)

- 64-битные сборки с использованием Visual Studio 2026 (MSVC 18) теперь могут использовать новый [интерпретатор с хвостовыми вызовами](3.14.html#whatsnew314-tail-call-interpreter). Результаты на Visual Studio 18.1.1 показывают ускорение на [15–20%](https://github.com/faster-cpython/ideas/blob/main/results/5800X-msvc.pgo2-vs-msvc.pgo.tc.svg) по геометрическому среднему pyperformance на Windows x86-64 по сравнению с интерпретатором switch-case на процессоре AMD Ryzen 7 5800X. Мы наблюдали ускорение от 14% для крупных чисто-Python библиотек до 40% для долго работающих небольших чисто-Python скриптов на Windows. Это стало возможным благодаря новой функции, введенной в MSVC 18, которую теперь используют официальные 64-битные бинарные файлы Windows на [python.org](https://www.python.org/downloads/windows/). (Внесено Chris Eibl, Ken Jin и Brandt Bucher в [gh-143068](https://github.com/python/cpython/issues/143068). Особая благодарность Steve Dower и команде MSVC, включая Hulon Jenkins.)

## Перенос на Python 3.15

В этом разделе перечислены ранее описанные изменения и другие исправления ошибок, которые могут потребовать внесения изменений в ваш код.

- API [`sqlite3.Connection`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.Connection) были приведены в порядок.
    - Все параметры [`sqlite3.connect()`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.connect), кроме *database*, теперь являются только именованными (keyword-only).
    - Первые три параметра методов [`create_function()`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.Connection.create_function) и [`create_aggregate()`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.Connection.create_aggregate) теперь являются только позиционными (positional-only).
    - Первый параметр методов [`set_authorizer()`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.Connection.set_authorizer), [`set_progress_handler()`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.Connection.set_progress_handler) и [`set_trace_callback()`](https://docs.python.org/3.15/library/sqlite3.html#sqlite3.Connection.set_trace_callback) теперь является только позиционным (positional-only).
  (Внесено Сергеем Сторчаком в [gh-133595](https://github.com/python/cpython/issues/133595).)
- [`resource.RLIM_INFINITY`](https://docs.python.org/3.15/library/resource.html#resource.RLIM_INFINITY) теперь всегда положительное. Передача отрицательного целочисленного значения, соответствовавшего его старому значению (например, `-1` или `-3`, в зависимости от платформы), в [`resource.setrlimit()`](https://docs.python.org/3.15/library/resource.html#resource.setrlimit) и [`resource.prlimit()`](https://docs.python.org/3.15/library/resource.html#resource.prlimit) теперь устарела. (Внесено Сергеем Сторчаком в [gh-137044](https://github.com/python/cpython/issues/137044).)
- [`mmap.mmap.resize()`](https://docs.python.org/3.15/library/mmap.html#mmap.mmap.resize) был удален на платформах, не поддерживающих соответствующий системный вызов, вместо того чтобы вызывать исключение [`SystemError`](https://docs.python.org/3.15/builtins/exceptions.html#SystemError). (Внесено An Long в [gh-138205](https://github.com/python/cpython/issues/138205).)
- Теперь выводится предупреждение о ресурсе (resource warning) для незакрытого итератора [`xml.etree.ElementTree.iterparse()`](https://docs.python.org/3.15/library/xml.etree.elementtree.html#xml.etree.ElementTree.iterparse), если он открыл файл. Используйте его метод `close()` или менеджер контекста [`contextlib.closing()`](https://docs.python.org/3.15/library/contextlib.html#contextlib.closing), чтобы закрыть его. (Внесено Osama Abdelkader и Сергеем Сторчаком в [gh-140601](https://github.com/python/cpython/issues/140601).)
- Если в [`argparse.ArgumentParser.add_argument()`](https://docs.python.org/3.15/library/argparse.html#argparse.ArgumentParser.add_argument) переданы короткий вариант и длинный вариант с одним дефисом, *dest* теперь выводится из длинного варианта с одним дефисом. Например, в `add_argument('-f', '-foo')` *dest* теперь равен `'foo'`, а не `'f'`. Передайте явный аргумент *dest*, чтобы сохранить старое поведение. (Внесено Сергеем Сторчаком в [gh-138697](https://github.com/python/cpython/issues/138697).)
- Выравнивание (padding) входных данных больше не требуется в [`base64.urlsafe_b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.urlsafe_b64decode). Передайте новый аргумент `padded=True` или используйте [`base64.b64decode()`](https://docs.python.org/3.15/library/base64.html#base64.b64decode) с аргументом `altchars=b'-_'` (это работает в более старых версиях Python), чтобы сделать выравнивание обязательным. (Внесено Сергеем Сторчаком в [gh-73613](https://github.com/python/cpython/issues/73613).)
- Поскольку [`unittest.TestCase.assertWarns()`](https://docs.python.org/3.15/library/unittest.html#unittest.TestCase.assertWarns) и [`unittest.TestCase.assertWarnsRegex()`](https://docs.python.org/3.15/library/unittest.html#unittest.TestCase.assertWarnsRegex) больше не подавляют предупреждения, не соответствующие указанной категории или регулярному выражению, ваши тесты могут начать «утекать» некоторые предупреждения, которые ранее были скрыты. Используйте фильтры предупреждений, чтобы заглушить их, или дополнительные вызовы `assertWarns*()`, чтобы перехватить и проверить их. (Внесено Сергеем Сторчаком в [gh-143231](https://github.com/python/cpython/issues/143231).)

## Значимые изменения в версии 3.15.2

### importlib

- Потоки, одновременно выполняющие первичный импорт в формате `import package.submodule`, больше не подвержены риску возникновения взаимной блокировки (deadlock) или ложных ошибок импорта. Эта регрессия была введена в версии 3.15.0 в результате исправления проблемы [gh-83065](https://github.com/python/cpython/issues/83065). Теперь блокировка импорта пакета освобождается сразу после возврата из его модуля `__init__`. Функция [`importlib.import_module()`](https://docs.python.org/3.15/library/importlib.html#importlib.import_module) теперь возвращает частично инициализированный модуль в случае циклического импорта, распределенного между потоками, как это уже делала инструкция [`import`](https://docs.python.org/3.15/reference/simple_stmts.html#import), вместо того чтобы вызывать исключение `_DeadlockError`. (Внесено Грегори П. Смитом в [gh-159963](https://github.com/python/cpython/issues/159963).)

### ssl

- Модуль [`ssl`](https://docs.python.org/3.15/library/ssl.html#module-ssl) теперь отклоняет цепочки сертификатов TLS, содержащие один из набора скомпрометированных промежуточных сертификатов CA eMudhra. Затронутые сертификаты идентифицируются по их открытому ключу, поэтому блокируются также перекрестно подписанные копии, повторно использующие тот же ключ. Это механизм защиты в глубину (defense-in-depth), который действует даже в том случае, если приложение предоставляет собственный набор корневых сертификатов CA, независимо от того, удалено ли доверие в хранилище доверия платформы. (Внесено Кристианом Хаймсом в [gh-160040](https://github.com/python/cpython/issues/160040) для [**CVE 2026-115557**](https://www.cve.org/CVERecord?id=CVE-2026-115557).)

## Значимые изменения в 3.15.3

### Изменения в C API

- [`Py_INCREF()`](https://docs.python.org/3.15/c-api/refcounting.html#c.Py_INCREF), [`Py_XINCREF()`](https://docs.python.org/3.15/c-api/refcounting.html#c.Py_XINCREF), [`Py_DECREF()`](https://docs.python.org/3.15/c-api/refcounting.html#c.Py_DECREF) и [`Py_XDECREF()`](https://docs.python.org/3.15/c-api/refcounting.html#c.Py_XDECREF) теперь реализованы в виде вызовов функций во всех версиях ограниченного C API. Ранее они реализовывались в виде вызовов функций только в ограниченной версии C API 3.12 и новее. Патч от Виктора Стиннера: (Внесено Виктором Стиннером в [gh-158401](https://github.com/python/cpython/issues/158401).)

## Значимые изменения в 3.15.4

### Изменения в сборке

- Добавлен флаг конфигурации [`--with-build-details-suffix`](https://docs.python.org/3.15/using/configure.html#cmdoption-with-build-details-suffix), позволяющий дистрибутивам Linux, устанавливающим несколько версий Python в одно дерево каталогов, избегать конфликтов с файлом `build-details.json`. (Внесено Стефано Риверой в [gh-131372](https://github.com/python/cpython/issues/131372).)
