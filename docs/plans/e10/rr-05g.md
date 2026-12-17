# RR-05g. Проверить и установить parser Kotlin

**Тип — человек.** Установка пакетов модели запрещена. Зависит от RR-01.

## Известно (pypi.org, проверено 2026-12-17)

- `tree-sitter-kotlin` 1.1.0 (2025-01-09), owner `amaanq`, MIT, wheels abi3 для macOS и Linux. Перед ней только 1.0.0 и 1.0.1 (2024-08-30).
- `tree-sitter~=0.22` указан только в optional extra `[core]`. Свежий `tree-sitter` — 0.27.0. **Совместимость 1.1.0 с ним не проверена.**

## Сделать

1. Ещё раз проверить имя, сопровождающего и релизы.
2. В отдельном временном venv поставить `tree-sitter-kotlin==1.1.0` и `tree-sitter`, выполнить:

```python
import tree_sitter_kotlin
from tree_sitter import Language, Parser
src = b'''@A
class C(val x: Int) { constructor() : this(0)
  companion object { fun make() = C() } }
object O
fun String.ext(): Int { val s = "}"; return 0 }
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
