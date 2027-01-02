"""The golden dataset: one JSON case per line of `<folder>/*.jsonl` (docs/plans/e13/spec.md §2)."""
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path

FILE_ORDER = ("po", "reviewer", "developer", "qa")  # other files follow by name
CATEGORIES = ("happy_path", "edge_case", "negative_abstain", "adversarial")
ROLE_INPUT = {"files", "context", "derive"}
ROLE_EXPECTED = {"check", "expected_tools", "forbidden_tools", "expected_paths", "forbidden_paths",
                 "expected_abstain", "expect_hitl", "max_tool_calls", "max_tokens", "rubric"}
NAME_LISTS = ("expected_tools", "forbidden_tools", "expected_paths", "forbidden_paths")
RETRIEVAL_INPUT = {"query", "top_k", "doc_types", "component", "task_path"}
RETRIEVAL_EXPECTED = {"expected_chunk_ids"}
REFERENCE = re.compile(r"@(\w+)")


class DatasetError(Exception):
    """A case line the loader rejects; the message names the file and the line."""


@dataclass(frozen=True)
class EvalCase:
    id: str
    category: str
    role: str
    stage: str
    input: dict
    expected: dict


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


def _resolve(value, fixtures):
    """`value` with every "@NAME" string, at any depth, replaced by the fixture NAME."""
    if isinstance(value, dict):
        return {key: _resolve(item, fixtures) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, fixtures) for item in value]
    if isinstance(value, str) and (match := REFERENCE.fullmatch(value)):
        if not isinstance(fixtures.get(match[1]), str):
            raise DatasetError(f"{value} is not a string fixture")
        return fixtures[match[1]]
    return value


def _only(mapping, allowed, where):
    if not isinstance(mapping, dict):
        raise DatasetError(f"{where} is not an object")
    if unknown := sorted(set(mapping) - set(allowed)):
        raise DatasetError(f"unknown key(s) in {where}: {unknown}")


def _require(mapping, keys, where):
    if missing := [key for key in keys if key not in mapping]:
        raise DatasetError(f"missing key(s) in {where}: {missing}")


def _case(line, fixtures):
    data = json.loads(line)
    names = [field.name for field in fields(EvalCase)]
    _only(data, names, "the case")
    _require(data, names, "the case")
    if data["category"] not in CATEGORIES:
        raise DatasetError(f"unknown category {data['category']!r}")
    retrieval = data["role"] == "retrieval"
    _only(data["input"], RETRIEVAL_INPUT if retrieval else ROLE_INPUT, "input")
    _only(data["expected"], RETRIEVAL_EXPECTED if retrieval else ROLE_EXPECTED, "expected")
    if not retrieval:
        _require(data["input"], ("files", "context"), "input")
        _require(data["expected"], ("check",), "expected")
        for key in NAME_LISTS:
            value = data["expected"].get(key, [])
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise DatasetError(f"{key} is not a list of strings")
    return EvalCase(**_resolve(data, fixtures))


def load(folder: Path, fixtures: Mapping[str, str]) -> list[EvalCase]:
    """Every case of the folder, in file order, then line order. Blank lines are skipped."""
    def order(path):
        rank = FILE_ORDER.index(path.stem) if path.stem in FILE_ORDER else len(FILE_ORDER)
        return rank, path.stem

    cases = {}
    for path in sorted(folder.glob("*.jsonl"), key=order):
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            if not line.strip():
                continue
            try:
                case = _case(line, fixtures)
                if case.id in cases:
                    raise DatasetError(f"duplicate id {case.id!r}")
            except (DatasetError, json.JSONDecodeError) as exc:
                raise DatasetError(f"{path.name}:{number}: {exc}") from exc
            cases[case.id] = case
    return list(cases.values())
