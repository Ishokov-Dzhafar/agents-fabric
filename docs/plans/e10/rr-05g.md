# RR-05g. Проверить и установить parser Kotlin

**Тип — человек.** Зависит от RR-01. Проверка и установка выполнены моделью с разрешения пользователя.

## Известно (pypi.org, проверено 2026-12-17)

- `tree-sitter-kotlin` 1.1.0 (2025-01-09), owner `amaanq`, MIT, wheels abi3 для macOS и Linux. Перед ней только 1.0.0 и 1.0.1 (2024-08-30).
- `tree-sitter~=0.22` указан только в optional extra `[core]`. Свежий `tree-sitter` — 0.27.0. Совместимость 1.1.0 с ним подтверждена на согласованной многострочной пробе ниже.

## Сделать

1. Ещё раз проверить имя, сопровождающего и релизы.
2. В отдельном временном venv поставить `tree-sitter-kotlin==1.1.0` и `tree-sitter`, выполнить:

```python
import tree_sitter_kotlin
from tree_sitter import Language, Parser
src = b'''@A
class C(val x: Int) {
  constructor() : this(0)
  companion object {
    fun make() = C()
  }
}
object O
fun String.ext(): Int {
  val s = "}"
  return 0
}
'''
tree = Parser(Language(tree_sitter_kotlin.language())).parse(src)
print(tree.root_node.has_error)
print(tree.root_node)
```

3. Если не работает — повторить с `tree-sitter~=0.22`.
4. Добавить в `dependencies` в `pyproject.toml` обе библиотеки с проверенными версиями, установить в `venv`.
5. Вставить в конец этой карточки: версии и весь вывод скрипта. Имена типов узлов нужны для RR-05b.

## Готово, когда

`has_error` = `False`, `make check` зелёный, вывод вставлен, задача отмечена.

## Квалификация 2026-12-17

Пользователь согласовал многострочное оформление приёмочной пробы из раздела «Сделать» и версии `tree-sitter-kotlin==1.1.0`, `tree-sitter==0.27.0`. Компактная исходная запись сохранена ниже как наблюдаемое ограничение грамматики. Пакеты установлены в основном `venv` и проверочном контейнере. `make check` прошёл в Linux dev-контейнере на Python 3.12.16.

Первичная проверка выполнена на Python 3.15 в отдельном временном venv. Проверенные версии добавлены в `pyproject.toml` и установлены в основном `venv` на Python 3.15. Квалификационная проба также прошла в Linux dev-контейнере на Python 3.12 в составе целевых тестов чанкинга и парсера. Итоговый целевой прогон — 21 тест прошёл, покрытие строк и ветвей `split.py` и `chunks_python.py` — 100%.

Повторно проверены имя и история `tree-sitter-kotlin`, сопровождающий `amaanq`, релизы 1.0.0 и 1.0.1 от 2024-08-30, 1.1.0 от 2025-01-09. У `tree-sitter` сопровождающий `ObserverOfTime`, версия 0.27.0 выпущена 2026-11-23. [tree-sitter-kotlin на PyPI](https://pypi.org/project/tree-sitter-kotlin/1.1.0/), [tree-sitter на PyPI](https://pypi.org/project/tree-sitter/).

### Историческая компактная проба

Исходный компактный текст

```python
src = b'''@A
class C(val x: Int) { constructor() : this(0)
  companion object { fun make() = C() } }
object O
fun String.ext(): Int { val s = "}"; return 0 }
'''
```

Версии `tree-sitter-kotlin==1.1.0`, `tree-sitter==0.27.0`. Полный вывод исходного скрипта

```text
True
(source_file (ERROR (modifiers (annotation (user_type (identifier)))) (identifier) (primary_constructor (class_parameters (class_parameter (identifier) (user_type (identifier))))) (secondary_constructor (function_value_parameters) (constructor_delegation_call (value_arguments (value_argument (number_literal))))) (function_declaration name: (identifier) (function_value_parameters) (function_body (call_expression (identifier) (value_arguments))))))
```

Повтор с `tree-sitter==0.22.3` завершился при `Language(tree_sitter_kotlin.language())` исключением `TypeError: an integer is required`. Во временном venv затем восстановлена версия 0.27.0.

### Согласованная многострочная проба

Те же объявления с переносами строк разобраны без ошибок на `tree-sitter-kotlin==1.1.0` и `tree-sitter==0.27.0`. Скрипт

```python
import tree_sitter_kotlin
from tree_sitter import Language, Parser
src = b'''@A
class C(val x: Int) {
  constructor() : this(0)
  companion object {
    fun make() = C()
  }
}
object O
fun String.ext(): Int {
  val s = "}"
  return 0
}
'''
tree = Parser(Language(tree_sitter_kotlin.language())).parse(src)
print(tree.root_node.has_error)
print(tree.root_node)
```

Полный вывод

```text
False
(source_file (class_declaration (modifiers (annotation (user_type (identifier)))) name: (identifier) (primary_constructor (class_parameters (class_parameter (identifier) (user_type (identifier))))) (class_body (secondary_constructor (function_value_parameters) (constructor_delegation_call (value_arguments (value_argument (number_literal))))) (companion_object (class_body (function_declaration name: (identifier) (function_value_parameters) (function_body (call_expression (identifier) (value_arguments)))))))) (object_declaration name: (identifier)) (function_declaration (user_type (identifier)) name: (identifier) (function_value_parameters) (user_type (identifier)) (function_body (block (property_declaration (variable_declaration (identifier)) (string_literal (string_content))) (return_expression (number_literal))))))
```

### Статус

Согласованная многострочная проба прошла критерий `has_error = False`. Ошибка на историческом компактном тексте остаётся известным ограничением грамматики 1.1.0; будущий Kotlin-чанкер должен применять предусмотренный RR-05b module fallback при `has_error`. Пользователь разрешил продолжение с указанными версиями. Установка и объявление зависимостей выполнены. Полный `make check` прошёл в Linux dev-контейнере на Python 3.12.16 под непривилегированным пользователем — 5762 теста прошли, 2 пропущены, покрытие графа 100% (358 строк, 110 ветвей); Bandit и проверки безопасности логов прошли. В основном `venv` проба API с согласованным текстом вернула `has_error = False`. RR-05g готова к проверке человеком. Галочку готовности ставит человек.
