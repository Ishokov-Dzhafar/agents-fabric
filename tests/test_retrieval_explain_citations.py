"""The explain reply cites retrieved chunks or says the evidence is insufficient."""

import json
import re

import pytest
from fake_agent import FakeAgent
from fake_embedding import FakeEmbedder
from fake_llm import FakeLLMAdapter
from test_retrieval_explain_api import explain_context, final
from test_retrieval_explain_cli import BEFORE, DIFF, MOVED, record_ports, run_explain

from application.agent import AgentError, ErrorCategory
from application.retrieval import unknown_citations
from domain import replies
from domain.retrieval import RetrievedChunk
from infrastructure.llm import review_reply
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.retrieval import commands

KEYS = ["summary", "insufficient_evidence", "citations", "observations", "hypotheses"]


def citation(chunk_id, quote="q"):
    return {"chunk_id": chunk_id, "quote": quote}


def note(*chunk_ids):
    return {"text": "t", "chunk_ids": list(chunk_ids)}


def answer(citations=(), observations=(), hypotheses=(), insufficient=False):
    return {"summary": "s", "insufficient_evidence": insufficient,
            "citations": list(citations), "observations": list(observations),
            "hypotheses": list(hypotheses)}


VALID = answer([citation("a")], [note("a")], [note()])
REFUSAL = answer(insufficient=True)
UNSAFE = ["\x7f", "\x9b", "\x85", "\u2028", "\u2029", "\u202e", "\u2066"]


# ---- the format ----

@pytest.mark.parametrize("reply", [
    VALID, REFUSAL, answer([citation("a", "q" * 300)]),
    answer([citation("a"), citation("a", "r")]),
], ids=["cited", "refusal", "quote_of_300", "same_chunk_twice"])
def test_a_consistent_reply_passes(reply):
    assert replies.check("reviewer", "explain", reply, "") == []


TRUE_BUT_CITED = '"insufficient_evidence" is true but "citations" or "observations" is not empty'
NOT_BOOL = 'wrong value of "insufficient_evidence"'
BAD_CITATIONS = 'wrong value of "citations"'


@pytest.mark.parametrize("reply, problem", [
    (answer([citation("a")], insufficient=True), TRUE_BUT_CITED),
    (answer(observations=[note("a")], insufficient=True), TRUE_BUT_CITED),
    (answer(), '"insufficient_evidence" is false but "citations" is empty'),
    ({**REFUSAL, "insufficient_evidence": 1}, NOT_BOOL),
    ({**VALID, "insufficient_evidence": "yes"}, NOT_BOOL),
    ({key: value for key, value in VALID.items() if key != "citations"},
     "missing keys ['citations']"),
    (answer([citation("a", "")]), BAD_CITATIONS),
    (answer([citation("a", "q" * 301)]), BAD_CITATIONS),
    (answer([{**citation("a"), "extra": 1}]), BAD_CITATIONS),
    (answer([citation("")]), BAD_CITATIONS),
    (answer([citation(f"c{i}") for i in range(21)]), BAD_CITATIONS),
], ids=["true_with_citations", "true_with_observations", "false_without_citations", "int_flag",
        "text_flag", "no_citations_key", "empty_quote", "long_quote", "extra_citation_key",
        "empty_chunk_id", "too_many_citations"])
def test_an_inconsistent_reply_is_rejected(reply, problem):
    with pytest.raises(replies.ReplyError, match=re.escape(f"explain: {problem}")):
        replies.check("reviewer", "explain", reply, "")


def test_the_agent_is_told_the_keys_in_order():
    assert list(replies.instructions("reviewer", "explain", "")["keys"]) == KEYS


def test_unknown_citations_are_sorted_and_unique_across_the_three_lists():
    chunks = [RetrievedChunk("known", "a.py", "x", 0.1, {})]
    assert unknown_citations(answer([citation("known")], [note("known")]), chunks) == []
    reply = answer([citation("mm")], [note("zz", "known")], [note("aa", "zz")])
    assert unknown_citations(reply, chunks) == ["aa", "mm", "zz"]


# ---- the command ----

@pytest.fixture
def project(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "README.md").write_text("# Storage\nPersistent notes\n")
    (folder / "a.py").write_text(BEFORE)
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    assert commands.main(["index", str(folder)], FakeEmbedder({})) == 0
    capsys.readouterr()
    return folder


@pytest.fixture
def found(project, tmp_path, capsys):
    """What the search returns for DIFF, in its order, as the sources of an explanation."""
    source = tmp_path / "diff.txt"
    source.write_text(DIFF)
    assert commands.main(["search", str(project), "--diff", str(source)], FakeEmbedder({})) == 0
    return [{key: chunk[key] for key in ("chunk_id", "path", "start_line", "end_line")}
            for chunk in json.loads(capsys.readouterr().out)["chunks"]]


def chunk_of(found, path):
    return next(chunk for chunk in found if chunk["path"] == path)


def run(project, tmp_path, monkeypatch, output, files=None, text=DIFF):
    agent = FakeAgent(output=output, files=files)
    record_ports(monkeypatch, agent)
    return run_explain(project, tmp_path, "--diff", text), agent


def test_a_cited_answer_prints_its_citations_and_sources(
        project, found, tmp_path, monkeypatch, capsys):
    code = chunk_of(found, "a.py")
    output = answer([citation(code["chunk_id"], "os.path.exists")])
    assert run(project, tmp_path, monkeypatch, output)[0] == 0
    payload = json.loads(capsys.readouterr().out)
    assert list(payload) == ["status", "snapshot_id", *KEYS[1:2], "summary", *KEYS[2:],
                             "sources"]
    assert payload["status"] == "ok"
    assert payload["insufficient_evidence"] is False
    assert payload["citations"] == output["citations"]
    assert payload["sources"] == [code]


@pytest.mark.parametrize("field", ["citations", "observations", "hypotheses"])
def test_an_invented_chunk_id_in_any_list_is_refused(
        project, found, tmp_path, monkeypatch, capsys, field):
    known = found[0]["chunk_id"]
    output = answer([citation(known)])
    invented = citation("f" * 32) if field == "citations" else note("f" * 32)
    output[field] = [*output[field], invented]
    assert run(project, tmp_path, monkeypatch, output)[0] == 2
    assert capsys.readouterr() == ("", "explain failed: unknown_citation\n")


def test_no_evidence_is_reported_without_calling_the_agent(
        project, tmp_path, monkeypatch, capsys):
    code, agent = run(project, tmp_path, monkeypatch, REFUSAL,
                      text=" context only\n unchanged line\n")
    assert code == 0
    assert agent.calls == []
    assert capsys.readouterr().out == (
        '{\n  "status": "no_evidence",\n  "insufficient_evidence": true\n}\n')


def test_a_refusal_with_citations_is_a_bad_reply(project, found, tmp_path, monkeypatch, capsys):
    output = answer([citation(found[0]["chunk_id"])], insufficient=True)
    assert run(project, tmp_path, monkeypatch, output)[0] == 2
    assert capsys.readouterr() == ("", "explain failed: bad_reply\n")


@pytest.mark.parametrize("guess", [False, True], ids=["plain", "with_hypothesis_on_a_changed_file"])
def test_a_refusal_has_no_sources_and_is_never_stale(
        project, found, tmp_path, monkeypatch, capsys, guess):
    hypotheses = [note(chunk_of(found, "a.py")["chunk_id"])] if guess else []
    output = answer(hypotheses=hypotheses, insufficient=True)
    files = {"a.py": MOVED} if guess else None
    assert run(project, tmp_path, monkeypatch, output, files)[0] == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["insufficient_evidence"] is True
    assert payload["citations"] == payload["observations"] == payload["sources"] == []
    assert (payload["summary"], payload["hypotheses"]) == ("s", hypotheses)


def test_an_agent_failure_is_reported(project, tmp_path, monkeypatch, capsys):
    record_ports(monkeypatch, FakeAgent(error=AgentError("x")))
    assert run_explain(project, tmp_path, "--diff", DIFF) == 2
    assert capsys.readouterr() == ("", "explain failed: agent\n")


def test_sources_are_the_union_of_the_three_lists_in_search_order(
        project, found, tmp_path, monkeypatch, capsys):
    code, readme = chunk_of(found, "a.py"), chunk_of(found, "README.md")
    output = answer([citation(readme["chunk_id"])], hypotheses=[note(code["chunk_id"])])
    assert run(project, tmp_path, monkeypatch, output, {"a.py": MOVED})[0] == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "stale"
    assert payload["sources"] == [chunk for chunk in found if chunk in (code, readme)]


# ---- the API profile ----

@pytest.fixture
def api_project(tmp_path, monkeypatch):
    (tmp_path / "global.md").write_text("G-RULES")
    monkeypatch.setenv("FACTORY_GLOBAL_AGENTS", str(tmp_path / "global.md"))
    folder = tmp_path / "proj"
    (folder / "app").mkdir(parents=True)
    (folder / "AGENTS.md").write_text("P-RULES")
    (folder / "app" / "core.py").write_text("def f():\n    return 1\n")
    return folder


def ask_api(folder, reply):
    """The same reply twice: a format error gets one repair."""
    adapter = FakeLLMAdapter([final(json.dumps(reply)), final(json.dumps(reply))])
    agent = ApiReviewerAgent(adapter)
    return adapter, lambda: agent.run_agent("reviewer", "explain", explain_context(folder))


def test_the_api_profile_returns_the_five_keys(api_project):
    adapter, call = ask_api(api_project, VALID)
    output = call().output
    assert output == VALID
    assert list(output) == KEYS
    schema = adapter.requests[0]["response_schema"]
    assert schema == review_reply.EXPLAIN_REPLY_SCHEMA
    assert schema["required"] == KEYS


@pytest.mark.parametrize("reply", [
    {key: value for key, value in VALID.items() if key != "citations"},
    answer([citation("a")], insufficient=True),
], ids=["no_citations", "refusal_with_citations"])
def test_the_api_profile_rejects_a_bad_reply_as_a_format_error(api_project, reply):
    _, call = ask_api(api_project, reply)
    with pytest.raises(AgentError) as raised:
        call()
    assert raised.value.category is ErrorCategory.FORMAT


def test_explain_json_is_indented_and_keeps_cyrillic_readable(
        project, tmp_path, monkeypatch, capsys):
    (project / "заметки.md").write_text("# Заметки\nПривет, мир\n")
    assert commands.main(["index", str(project)], FakeEmbedder({})) == 0
    capsys.readouterr()
    source = tmp_path / "query.txt"
    source.write_text("Привет, мир")
    assert commands.main(["search", str(project), "--error", str(source)],
                         FakeEmbedder({})) == 0
    chunk = next(chunk for chunk in json.loads(capsys.readouterr().out)["chunks"]
                 if chunk["path"] == "заметки.md")
    output = answer([citation(chunk["chunk_id"], "Привет")])
    output["summary"] = "Проверил заметки"
    record_ports(monkeypatch, FakeAgent(output=output))
    assert run_explain(project, tmp_path, "--error", "Привет, мир") == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "ok" and payload["summary"] == "Проверил заметки"
    assert out == json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    assert "Проверил заметки" in out and "заметки.md" in out and "\\u" not in out


def test_a_lone_surrogate_in_the_summary_is_printed_as_an_escape(
        project, found, tmp_path, monkeypatch, capsys):
    output = answer([citation(found[0]["chunk_id"])])
    output["summary"] = "Проверил \ud800"
    assert run(project, tmp_path, monkeypatch, output)[0] == 0
    out = capsys.readouterr().out
    assert "Проверил \\ud800" in out
    assert json.loads(out)["summary"] == "Проверил \ud800"


def test_unsafe_characters_in_a_quote_are_printed_as_escapes(
        project, found, tmp_path, monkeypatch, capsys):
    quote = "Привет " + " ".join(UNSAFE) + " мир"
    output = answer([citation(found[0]["chunk_id"], quote)])
    assert run(project, tmp_path, monkeypatch, output)[0] == 0
    out = capsys.readouterr().out
    assert [char for char in UNSAFE if char in out] == []
    assert all(f"\\u{ord(char):04x}" in out for char in UNSAFE)
    assert "Привет" in out and "мир" in out
    assert json.loads(out)["citations"][0]["quote"] == quote
