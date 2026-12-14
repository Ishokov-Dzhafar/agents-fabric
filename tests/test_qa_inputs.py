"""UT-6b: what QA gets instead of production files (decision Q1, docs/plans/e5-tools-contract.md).

Assumed interface (`domain/qa_inputs.py`, standard library only, no IO):

- `interface_summary(files, limit=MAX_SUMMARY_CHARS) -> str`: `files` maps a project path
  (posix, relative) to its source. Lists, sorted by path, each production `.py` file's public
  classes, functions and methods (no `_name`; dunders like `__init__` stay) as signatures without
  bodies, like `context/signatures.md`, each with the first line of its docstring. Defaults,
  decorators, constants and string literals never show their values. Test paths
  (`path_rules.is_test_path`) are left out; a file that does not parse gives no source. The
  result has at most `limit` characters.
- `mutant_fragments(survivors, files, context=CONTEXT_LINES (3), limit=MAX_FRAGMENT_CHARS)
  -> list[dict]`: `survivors` are `LocalPorts.surviving_mutants` items `{"name", "diff"}`, the
  diff as `mutmut show` gives it (the whole mutated function, file name in the `---`/`+++`
  header). One item per survivor: `{"name", "path", "line", "fragment"}`. `line` is the 1-based
  line in the file of the first changed line; `fragment` holds `context` source lines before and
  after (prefixed " ") and the changed lines ("-" original, "+" mutant), nothing else, at most
  `limit` characters. A survivor whose source is unknown keeps only its changed lines, line None.
"""
import difflib

from domain.qa_inputs import MAX_FRAGMENT_CHARS, interface_summary, mutant_fragments

SOURCE = '''"""Slug helpers."""
import re

API_TOKEN = "tok-123-not-real"
SEPARATOR = "-"


@app.route("/secret-route")
def slugify(text: str, max_length: int = 40) -> str:
    """Make a URL slug from text.

    Second-docstring-line-marker.
    """
    if not text:
        raise ValueError("empty-input-marker")
    lowered = text.lower()
    cleaned = re.sub(r"[^a-z0-9]+", SEPARATOR, lowered)
    trimmed = cleaned.strip(SEPARATOR)
    limited = trimmed[:max_length]
    return limited.rstrip(SEPARATOR)


def _private_helper(token: str) -> str:
    return token


class _PrivateKind:
    def visible_in_private_class(self) -> None:
        pass


def outer():
    def inner_hidden():
        return 1
    return inner_hidden


class Slugger(Base):
    """Keeps a prefix."""

    prefix = "pre-secret-default"

    def __init__(self, prefix: str = "pp-default") -> None:
        self.prefix = prefix

    def _private_step(self) -> None:
        pass

    async def make(self, text: str, *, strict: bool = False) -> str:
        hidden_body_marker = slugify(self.prefix + text)
        return hidden_body_marker
'''
TESTS = "def test_slugify_marker():\n    assert slugify('a') == 'a'\n"
BODIES = ("tok-123-not-real", "/secret-route", "empty-input-marker", "text.lower()", "re.sub",
          "inner_hidden", "pre-secret-default", "pp-default", "hidden_body_marker",
          "self.prefix = prefix", "40", "False")
MUTATED = "    limited = trimmed[:max_length + 1]\n"
ORIGINAL = "    limited = trimmed[:max_length]\n"


def summary():
    return interface_summary({"app/slug.py": SOURCE, "tests/test_slug.py": TESTS,
                              "app/conftest.py": "def fixture_marker():\n    pass\n"})


def test_summary_lists_functions_classes_and_methods_with_their_signatures():
    text = summary()
    assert "app/slug.py" in text
    for part in ("def slugify(text: str", "max_length: int", "-> str", "def outer(",
                 "class Slugger(Base)", "def __init__(self, prefix: str", "-> None",
                 "async def make(self, text: str, *, strict: bool"):
        assert part in text
    assert text.index("class Slugger") < text.index("def __init__") < text.index("async def make")


def test_summary_keeps_the_first_docstring_line_only():
    text = summary()
    assert "Make a URL slug from text." in text
    assert "Keeps a prefix." in text
    assert "Second-docstring-line-marker" not in text


def test_summary_lists_public_names_only():
    text = summary()
    for private in ("_private_helper", "_PrivateKind", "visible_in_private_class",
                    "_private_step"):
        assert private not in text
    assert "def __init__(" in text


def test_summary_never_holds_bodies_defaults_constants_or_literals():
    text = summary()
    for body in BODIES:
        assert body not in text


def test_summary_leaves_out_test_files():
    text = summary()
    assert "test_slugify_marker" not in text
    assert "fixture_marker" not in text
    assert "tests/test_slug.py" not in text


def test_summary_of_an_unparsable_file_gives_none_of_its_source():
    text = interface_summary({"app/broken.py": "def oops(:\n    BROKEN_SECRET_MARKER = 1\n",
                              "app/slug.py": SOURCE})
    assert "BROKEN_SECRET_MARKER" not in text
    assert "def slugify(" in text


def test_summary_is_sorted_by_path():
    text = interface_summary({"b/mod.py": "def second():\n    pass\n",
                              "a/mod.py": "def first():\n    pass\n"})
    assert text.index("a/mod.py") < text.index("def first(") < text.index("b/mod.py")


def test_summary_is_bounded():
    files = {f"app/m{n:03}.py": SOURCE for n in range(200)}
    assert len(interface_summary(files, limit=2000)) <= 2000


def function_diff(name="app.slug.x_slugify__mutmut_1", status="survived", mutated=MUTATED):
    """Like `mutmut show`: the whole function, original against mutant."""
    lines = SOURCE.splitlines(True)
    start = lines.index("def slugify(text: str, max_length: int = 40) -> str:\n")
    end = lines.index("    return limited.rstrip(SEPARATOR)\n") + 1
    function = lines[start:end]
    mutant = [mutated if line == ORIGINAL else line for line in function]
    return f"# {name}: {status}\n" + "".join(
        difflib.unified_diff(function, mutant, "app/slug.py", "app/slug.py", n=100))


def line_of(text):
    return SOURCE.splitlines(True).index(text) + 1


def test_fragment_names_the_file_and_line_of_the_mutant():
    [item] = mutant_fragments([{"name": "app.slug.x_slugify__mutmut_1",
                                "diff": function_diff()}], {"app/slug.py": SOURCE}, context=2)
    assert item["name"] == "app.slug.x_slugify__mutmut_1"
    assert item["path"] == "app/slug.py"
    assert item["line"] == line_of(ORIGINAL)


def test_fragment_holds_the_changed_line_and_only_its_context():
    [item] = mutant_fragments([{"name": "m", "diff": function_diff()}],
                              {"app/slug.py": SOURCE}, context=2)
    fragment = item["fragment"]
    assert "-" + ORIGINAL.rstrip("\n") in fragment
    assert "+" + MUTATED.rstrip("\n") in fragment
    for near in ("    cleaned = re.sub", "    trimmed = cleaned.strip", "    return limited"):
        assert f"\n {near}" in "\n" + fragment
    for far in ("text.lower()", "empty-input-marker", "def slugify", "tok-123-not-real",
                "class Slugger", "hidden_body_marker"):
        assert far not in fragment


def test_fragment_without_context_holds_only_the_changed_lines():
    [item] = mutant_fragments([{"name": "m", "diff": function_diff()}],
                              {"app/slug.py": SOURCE}, context=0)
    changed = [line for line in item["fragment"].splitlines() if line]
    assert changed == ["-" + ORIGINAL.rstrip("\n"), "+" + MUTATED.rstrip("\n")]


def test_fragment_of_an_unknown_source_keeps_only_the_changed_lines():
    [item] = mutant_fragments([{"name": "m", "diff": function_diff()}], {}, context=2)
    assert item["line"] is None
    assert "+" + MUTATED.rstrip("\n") in item["fragment"]
    for far in ("re.sub", "empty-input-marker", "def slugify", "return limited"):
        assert far not in item["fragment"]


def test_one_fragment_per_survivor_in_order():
    survivors = [{"name": f"m{n}", "diff": function_diff(f"m{n}")} for n in range(3)]
    items = mutant_fragments(survivors, {"app/slug.py": SOURCE})
    assert [item["name"] for item in items] == ["m0", "m1", "m2"]


def test_fragment_is_bounded():
    huge = "    limited = trimmed[:max_length] + '" + "x" * 50_000 + "'\n"
    [item] = mutant_fragments([{"name": "m", "diff": function_diff(mutated=huge)}],
                              {"app/slug.py": SOURCE})
    assert len(item["fragment"]) <= MAX_FRAGMENT_CHARS


DEEP_ANNOTATION = "def deep(x: " + "list[" * 5000 + "int" + "]" * 5000 + ") -> None:\n    pass\n"


def test_summary_never_raises_on_sources_that_break_the_parser():
    files = {"app/long.py": "x = " + "1+" * 200_000 + "1\n", "app/deep.py": DEEP_ANNOTATION,
             "app/parens.py": "y = " + "(" * 10_000 + ")" * 10_000 + "\n",
             "app/slug.py": SOURCE}
    text = interface_summary(files)
    assert "def slugify(" in text
    assert "1+1+" not in text and "list[list[list[" not in text


LITERALS = '''from typing import Annotated, Literal


class Made(make_base("sk-BASE"), metaclass=Meta, flag="sk-KW"):
    attr: int = "sk-ATTR"

    def method(self, x: Literal["sk-LIT"],
               y: Annotated[int, 12345] = "sk-DEF") -> Literal["sk-RET"]:
        def nested_marker():
            return "sk-NESTED"
        hook = lambda: "sk-LAMBDA"
        return hook


@decorate("sk-DECO", level=67890)
def plain(callback=lambda: "sk-LAMBDA2") -> Annotated[str, "sk-ANN"]:
    pass
'''


def test_summary_replaces_every_literal_with_an_ellipsis():
    text = interface_summary({"app/made.py": LITERALS})
    for part in ("class Made(", "def method(self, x: Literal[", "def plain("):
        assert part in text
    for literal in ("sk-", "12345", "67890", "nested_marker", "lambda"):
        assert literal not in text


def signatures(source):
    """The backticked signatures of one file's summary, in order."""
    text = interface_summary({"app/mod.py": source})
    return [line.split("`")[1] for line in text.splitlines() if line.startswith(("- `", "  - `"))]


def test_summary_marks_a_parameter_with_a_default_as_optional_without_its_value():
    assert "def slugify(text: str, max_length: int = ...) -> str" in signatures(SOURCE)


def test_summary_marks_defaults_of_methods_and_init_in_classes():
    found = signatures(SOURCE)
    assert "def __init__(self, prefix: str = ...) -> None" in found
    assert "async def make(self, text: str, *, strict: bool = ...) -> str" in found


def test_summary_marks_defaults_of_every_literal_kind_without_values():
    [sig] = signatures("def f(a: int = 1, b: str = 'x', c: bool = True, d=None, e=0.5): pass\n")
    assert sig == "def f(a: int = ..., b: str = ..., c: bool = ..., d = ..., e = ...)"


def test_summary_hides_none_default_too():
    [sig] = signatures("def f(a: int | None = None, b=None): pass\n")
    assert sig == "def f(a: int | None = ..., b = ...)"


def test_summary_marks_unannotated_defaults_as_name_equals_dots():
    [sig] = signatures("def f(a, b=1): pass\n")
    assert sig == "def f(a, b = ...)"


def test_summary_marks_computed_defaults_without_their_expression():
    source = ("def f(a=make(), b=x + 1, c=[1, 2], d={'k': 'v'}, e=(1, 2), g=lambda y: y * 2, "
              "h=f'{name}-tail', i=SOME_CONSTANT, j=obj.attr): pass\n")
    [sig] = signatures(source)
    assert sig == ("def f(a = ..., b = ..., c = ..., d = ..., e = ..., g = ..., h = ..., "
                   "i = ..., j = ...)")
    for hidden in ("make", "x + 1", "lambda", "tail", "SOME_CONSTANT", "obj.attr", "'k'"):
        assert hidden not in sig


def test_summary_marks_positional_only_defaults_before_the_slash():
    [sig] = signatures("def f(a, b: int = 1, /, c=2, d: str = 'x'): pass\n")
    assert sig == "def f(a, b: int = ..., /, c = ..., d: str = ...)"


def test_summary_marks_keyword_only_defaults_after_the_star():
    [sig] = signatures("def f(a, *, b: int = 1, c, d=None): pass\n")
    assert sig == "def f(a, *, b: int = ..., c, d = ...)"


def test_summary_marks_keyword_only_defaults_after_varargs():
    [sig] = signatures("def f(a=1, *args: int, b: str = 'x', **kwargs: str): pass\n")
    assert sig == "def f(a = ..., *args: int, b: str = ..., **kwargs: str)"


def test_summary_marks_defaults_of_async_functions():
    [sig] = signatures("async def f(a: int, b: int = 3, *, c=4) -> None: pass\n")
    assert sig == "async def f(a: int, b: int = ..., *, c = ...) -> None"


def test_summary_leaves_parameters_without_defaults_unchanged():
    [sig] = signatures("def f(a, b: int, /, c, *, d: str, e) -> int: pass\n")
    assert sig == "def f(a, b: int, /, c, *, d: str, e) -> int"
    assert "= ..." not in sig


def test_summary_mixes_required_and_optional_parameters():
    [sig] = signatures("def f(a: int, b: int = 1, c: int = 2, *rest, d: int, e: int = 5): pass\n")
    assert sig == "def f(a: int, b: int = ..., c: int = ..., *rest, d: int, e: int = ...)"


def test_summary_never_gives_varargs_or_kwargs_a_default_mark():
    [sig] = signatures("def f(*args, **kwargs): pass\n")
    assert sig == "def f(*args, **kwargs)"


def test_summary_never_holds_secret_looking_defaults():
    source = ('def connect(token: str = "sk-live-SECRET-1", port: int = 987654321, '
              'key=load_key("hunter2-arg"), *, retries=424242, url=f"https://u:{pw}@host"): pass\n'
              'class Client:\n    def __init__(self, secret="s3cr3t-in-init", n=31337): pass\n')
    text = interface_summary({"app/mod.py": source})
    for secret in ("sk-live-SECRET-1", "987654321", "load_key", "hunter2-arg", "424242",
                   "https://u:", "s3cr3t-in-init", "31337"):
        assert secret not in text
    assert "def connect(token: str = ..., port: int = ..., key = ..., *, retries = ..., " in text


def test_summary_still_replaces_literals_inside_annotations():
    [sig] = signatures("def f(a: Literal['secret-ann'] = 'secret-def', b: int | None = 7): pass\n")
    assert "secret-ann" not in sig
    assert "secret-def" not in sig
    assert sig.startswith("def f(a: Literal[...] = ..., b: int | None = ...)")


def test_summary_marks_a_default_when_positional_only_parameters_are_all_there_is():
    assert signatures("def f(a=1, /): pass\n") == ["def f(a = ..., /)"]
    assert signatures("def f(a, b=1, /): pass\n") == ["def f(a, b = ..., /)"]


def test_summary_keeps_the_return_annotation_next_to_a_default():
    assert signatures("def f(a=1) -> Literal['x']: pass\n") == ["def f(a = ...) -> Literal[...]"]


def test_summary_marks_walrus_and_comprehension_defaults_without_their_expression():
    [sig] = signatures("def f(x=(y := 1), z=[i for i in range(3)]): pass\n")
    assert sig == "def f(x = ..., z = ...)"
