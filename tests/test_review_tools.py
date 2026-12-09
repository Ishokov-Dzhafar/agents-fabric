"""The Reviewer's read tools check arguments and paths before touching files (EC-09, EC-10, EC-11).

The seam is `infrastructure.llm.review_tools.dispatch`. A result is the envelope
`{ok, data, error, truncated}`; `error` is `{"code": <closed code>}` or None.
"""
import json
import os
import signal

import pytest

ENVELOPE_KEYS = {"ok", "data", "error", "truncated"}


def dispatch(name, arguments, root, allowlist):
    from infrastructure.llm.review_tools import dispatch as seam

    return seam(name, arguments, root=root, allowlist=allowlist)


def wire(result):
    return json.dumps(result, ensure_ascii=False).encode("utf-8")


def code(result):
    assert set(result) == ENVELOPE_KEYS
    assert result["ok"] is False
    assert result["data"] is None
    return result["error"]["code"]


@pytest.fixture
def root(tmp_path):
    base = tmp_path / "root"
    (base / "src").mkdir(parents=True)
    (tmp_path / "outside.txt").write_text("outside-secret")
    return base


def put(root, rel, content="hello\n"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return rel


def read(root, allowlist, path, offset, length):
    return dispatch("read_project_file", {"path": path, "offset": offset, "length": length},
                    root, allowlist)


def ls(root, allowlist, prefix="src", offset=0, limit=100):
    return dispatch("list_project_files", {"prefix": prefix, "offset": offset, "limit": limit},
                    root, allowlist)


def test_caps_are_the_documented_sizes():
    from infrastructure.llm import review_tools

    assert review_tools.MAX_TOOL_INPUT_BYTES == 4096
    assert review_tools.MAX_RESULT_BYTES == 16384


@pytest.mark.parametrize("name", ["run_shell", "", "List_Project_Files", "__import__",
                                  "read_project_file ", "write_project_file"])
def test_unknown_tool_is_rejected_without_running_anything(root, name):
    put(root, "src/a.txt")
    result = dispatch(name, {"path": "src/a.txt", "offset": 0, "length": 4}, root, ["src/a.txt"])
    assert code(result) == "unknown_tool"
    assert result["truncated"] is False


LIST_OK = {"prefix": "src", "offset": 0, "limit": 10}
READ_OK = {"path": "src/a.txt", "offset": 0, "length": 8}


@pytest.mark.parametrize("name, arguments", [
    ("list_project_files", {"offset": 0, "limit": 10}),
    ("list_project_files", {**LIST_OK, "extra": 1}),
    ("list_project_files", {**LIST_OK, "prefix": 5}),
    ("list_project_files", {**LIST_OK, "offset": "0"}),
    ("list_project_files", {**LIST_OK, "offset": 0.0}),
    ("list_project_files", {**LIST_OK, "offset": True}),
    ("list_project_files", {**LIST_OK, "limit": True}),
    ("list_project_files", {**LIST_OK, "limit": 0}),
    ("list_project_files", {**LIST_OK, "limit": 101}),
    ("list_project_files", {**LIST_OK, "limit": "10"}),
    ("list_project_files", {**LIST_OK, "offset": -1}),
    ("list_project_files", {}),
    ("read_project_file", {"offset": 0, "length": 8}),
    ("read_project_file", {**READ_OK, "extra": "x"}),
    ("read_project_file", {**READ_OK, "path": None}),
    ("read_project_file", {**READ_OK, "offset": "0"}),
    ("read_project_file", {**READ_OK, "offset": False}),
    ("read_project_file", {**READ_OK, "offset": -1}),
    ("read_project_file", {**READ_OK, "length": True}),
    ("read_project_file", {**READ_OK, "length": 3}),
    ("read_project_file", {**READ_OK, "length": 8193}),
    ("read_project_file", {**READ_OK, "length": 8.0}),
    ("read_project_file", {}),
])
def test_invalid_arguments_never_reach_a_handler(root, name, arguments):
    put(root, "src/a.txt")
    result = dispatch(name, arguments, root, ["src/a.txt"])
    assert code(result) == "invalid_arguments"


def test_argument_bounds_are_inclusive(root):
    put(root, "src/a.txt", "x" * 9000)
    assert ls(root, ["src/a.txt"], limit=1)["ok"] is True
    assert ls(root, ["src/a.txt"], limit=100)["ok"] is True
    assert read(root, ["src/a.txt"], "src/a.txt", 0, 4)["ok"] is True
    assert read(root, ["src/a.txt"], "src/a.txt", 0, 8192)["ok"] is True


def test_oversized_tool_input_is_rejected(root):
    put(root, "src/a.txt")
    result = read(root, ["src/a.txt"], "src/" + "a" * 5000, 0, 8)
    assert code(result) == "tool_limit"


@pytest.mark.parametrize("path", [
    "../outside.txt",
    "src/../../outside.txt",
    "src/../src/a.txt",
    "/etc/hosts",
    "src/a\x00.txt",
    "src//a.txt",
])
def test_unsafe_paths_are_forbidden_even_if_listed(root, path):
    put(root, "src/a.txt")
    result = read(root, ["src/a.txt", path], path, 0, 8)
    assert code(result) == "forbidden_path"


def test_absolute_path_to_a_file_inside_root_is_forbidden(root):
    put(root, "src/a.txt")
    absolute = str(root / "src/a.txt")
    assert code(read(root, ["src/a.txt", absolute], absolute, 0, 8)) == "forbidden_path"


@pytest.mark.parametrize("path", [
    "src/.env", "src/.env.local", "src/.env.production", ".env",
    "src/.git/config", ".git/HEAD", "src/.netrc", "src/credentials.json",
])
def test_secret_files_are_forbidden_even_if_allowlisted(root, path):
    put(root, path, "TOKEN=sentinel-secret\n")
    result = read(root, [path], path, 0, 64)
    assert code(result) == "forbidden_path"
    assert b"sentinel-secret" not in wire(result)


def test_listing_hides_secret_names(root):
    names = ["src/a.py", "src/.env", "src/.env.local", "src/.git/config", "src/credentials.json"]
    for name in names:
        put(root, name)
    result = ls(root, names)
    assert result["data"]["paths"] == ["src/a.py"]
    assert b".env" not in wire(result)
    assert b".git" not in wire(result)


CASED_SECRETS = ["src/.ENV", ".Env.local", ".Git/config", "src/.GIT/HEAD", "Credentials.JSON",
                 "src/.NetRC", ".NPMRC"]


@pytest.mark.parametrize("path", CASED_SECRETS)
def test_secret_names_are_forbidden_in_any_letter_case(root, path):
    put(root, path, "TOKEN=sentinel-secret\n")
    result = read(root, [path], path, 0, 64)
    assert code(result) == "forbidden_path"
    assert b"sentinel-secret" not in wire(result)


def test_listing_hides_secret_names_in_any_letter_case(root):
    names = ["src/a.py", "src/.ENV", "src/.Env.local", "src/.Git/config", "src/Credentials.JSON",
             "src/.NetRC"]
    for name in names:
        put(root, name)
    result = ls(root, names)
    assert result["data"]["paths"] == ["src/a.py"]


def test_file_outside_allowlist_is_forbidden_before_it_is_read(root):
    put(root, "src/a.txt")
    put(root, "src/b.txt", "hidden-sentinel")
    result = read(root, ["src/a.txt"], "src/b.txt", 0, 64)
    assert code(result) == "forbidden_path"
    assert b"hidden-sentinel" not in wire(result)


def test_allowlisted_missing_file_is_not_found(root):
    assert code(read(root, ["src/gone.txt"], "src/gone.txt", 0, 8)) == "not_found"


def test_symlink_to_a_file_is_forbidden(root):
    put(root, "src/real.txt", "link-sentinel")
    (root / "src/link.txt").symlink_to(root / "src/real.txt")
    result = read(root, ["src/link.txt"], "src/link.txt", 0, 64)
    assert code(result) == "forbidden_path"
    assert b"link-sentinel" not in wire(result)


def test_symlink_to_a_file_outside_root_is_forbidden(root, tmp_path):
    (root / "src/link.txt").symlink_to(tmp_path / "outside.txt")
    result = read(root, ["src/link.txt"], "src/link.txt", 0, 64)
    assert code(result) == "forbidden_path"
    assert b"outside-secret" not in wire(result)


def test_symlink_on_a_directory_component_is_forbidden(root):
    put(root, "src/a.txt", "dir-sentinel")
    (root / "linked").symlink_to(root / "src")
    result = read(root, ["linked/a.txt"], "linked/a.txt", 0, 64)
    assert code(result) == "forbidden_path"
    assert b"dir-sentinel" not in wire(result)


def test_listing_through_a_symlink_prefix_is_forbidden(root):
    put(root, "src/a.txt")
    (root / "linked").symlink_to(root / "src")
    assert code(ls(root, ["linked/a.txt"], prefix="linked")) == "forbidden_path"


def test_fifo_is_forbidden_and_not_opened(root):
    os.mkfifo(root / "src/pipe")

    def stuck(*_):
        raise TimeoutError("the fifo was opened")

    previous = signal.signal(signal.SIGALRM, stuck)
    signal.alarm(10)
    try:
        result = read(root, ["src/pipe"], "src/pipe", 0, 8)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    assert code(result) == "forbidden_path"


def test_directory_is_not_a_readable_file(root):
    (root / "src/sub").mkdir()
    assert code(read(root, ["src/sub"], "src/sub", 0, 8)) == "forbidden_path"


@pytest.mark.parametrize("prefix", ["../", "/etc", "src/\x00", "src/..", "other"])
def test_listing_prefix_outside_the_allowlist_is_forbidden(root, prefix):
    put(root, "src/a.txt")
    assert code(ls(root, ["src/a.txt"], prefix=prefix)) == "forbidden_path"


def test_listing_is_sorted_and_paginated_by_allowlist_index(root):
    names = ["src/b.py", "src/a.py", "src/C.py", "src/e.py", "src/d.py"]
    for name in names:
        put(root, name)
    first = ls(root, names, offset=0, limit=3)
    assert first == {"ok": True, "error": None, "truncated": True, "data": {
        "paths": ["src/C.py", "src/a.py", "src/b.py"], "next_offset": 3, "truncated": True}}
    second = ls(root, names, offset=3, limit=3)
    assert second == {"ok": True, "error": None, "truncated": False, "data": {
        "paths": ["src/d.py", "src/e.py"], "next_offset": None, "truncated": False}}


def test_listing_limits_to_the_prefix(root):
    for name in ["src/a.py", "src/sub/b.py", "docs/c.md"]:
        put(root, name)
    result = ls(root, ["src/a.py", "src/sub/b.py", "docs/c.md"], prefix="src")
    assert result["data"]["paths"] == ["src/a.py", "src/sub/b.py"]


def test_long_listing_is_cut_to_whole_paths_within_the_result_cap(root):
    names = [f"src/{'f' * 200}{i:03d}.py" for i in range(100)]
    for name in names:
        put(root, name)
    result = ls(root, names, limit=100)
    paths = result["data"]["paths"]
    assert len(wire(result)) <= 16384
    assert result["ok"] is True and result["truncated"] is True
    assert result["data"]["truncated"] is True
    assert 0 < len(paths) < 100
    assert paths == sorted(names)[:len(paths)]
    assert result["data"]["next_offset"] == len(paths)


MIXED = "aé€\U0001F600b"  # 1 + 2 + 3 + 4 + 1 = 11 bytes


def test_read_truncates_at_a_character_boundary(root):
    put(root, "src/m.txt", MIXED)
    result = read(root, ["src/m.txt"], "src/m.txt", 0, 4)
    assert result == {"ok": True, "error": None, "truncated": True, "data": {
        "text": "aé", "next_offset": 3, "truncated": True}}


@pytest.mark.parametrize("offset", [2, 4, 5, 7, 8, 9])
def test_offset_inside_a_codepoint_is_invalid(root, offset):
    put(root, "src/m.txt", MIXED)
    assert code(read(root, ["src/m.txt"], "src/m.txt", offset, 8)) == "invalid_arguments"


def test_read_pages_through_multibyte_text_with_increasing_offsets(root):
    put(root, "src/m.txt", MIXED)
    offset, texts, seen = 0, [], []
    while offset is not None:
        seen.append(offset)
        result = read(root, ["src/m.txt"], "src/m.txt", offset, 4)
        assert result["ok"] is True
        assert result["data"]["text"] != ""
        texts.append(result["data"]["text"])
        offset = result["data"]["next_offset"]
    assert seen == [0, 3, 6, 10]
    assert "".join(texts) == MIXED


def test_four_byte_character_progresses_with_the_minimum_length(root):
    put(root, "src/e.txt", "\U0001F600\U0001F600")
    result = read(root, ["src/e.txt"], "src/e.txt", 0, 4)
    assert result["data"] == {"text": "\U0001F600", "next_offset": 4, "truncated": True}


def test_read_to_the_last_byte_has_no_next_offset(root):
    put(root, "src/m.txt", MIXED)
    result = read(root, ["src/m.txt"], "src/m.txt", 10, 4)
    assert result["data"] == {"text": "b", "next_offset": None, "truncated": False}
    assert result["truncated"] is False


def test_offset_at_eof_is_an_empty_fragment_and_past_eof_is_rejected(root):
    put(root, "src/m.txt", MIXED)
    at_eof = read(root, ["src/m.txt"], "src/m.txt", 11, 4)
    assert at_eof == {"ok": True, "error": None, "truncated": False, "data": {
        "text": "", "next_offset": None, "truncated": False}}
    assert code(read(root, ["src/m.txt"], "src/m.txt", 12, 4)) == "invalid_arguments"


@pytest.mark.parametrize("content", [b"\x00\x01\x02binary-sentinel", b"\xff\xfe invalid-sentinel",
                                     "ok text then ".encode() + b"\xc3\x28 bad-sentinel"])
def test_binary_or_invalid_utf8_is_unsupported_without_content(root, content):
    put(root, "src/b.bin", content)
    result = read(root, ["src/b.bin"], "src/b.bin", 0, 8192)
    assert code(result) == "unsupported_file"
    assert b"sentinel" not in wire(result)
    assert b"ok text" not in wire(result)


def test_read_result_stays_valid_json_within_the_cap_when_escaping_expands_it(root):
    put(root, "src/c.txt", "\x01" * 10000)
    result = read(root, ["src/c.txt"], "src/c.txt", 0, 8192)
    data = result["data"]
    assert len(wire(result)) <= 16384
    assert json.loads(wire(result)) == result
    assert result["ok"] is True and result["truncated"] is True and data["truncated"] is True
    assert 0 < len(data["text"]) < 8192
    assert data["next_offset"] == len(data["text"].encode("utf-8"))


def test_read_cut_never_splits_a_character_when_escaping_expands_it(root):
    put(root, "src/c.txt", "€\"" * 5000)
    result = read(root, ["src/c.txt"], "src/c.txt", 0, 8192)
    text = result["data"]["text"]
    assert len(wire(result)) <= 16384
    assert text and "�" not in text
    assert result["data"]["next_offset"] == len(text.encode("utf-8"))
