"""AM-12: the joint boundary of the four tools and the rules resource, over real SDK sessions."""

import logging
import os

import anyio
import pytest
import test_hw7_mcp_server as base
from fake_embedding import FakeEmbedder
from mcp import Client
from mcp.shared.exceptions import MCPError
from test_hw7_mcp_check import tree
from test_retrieval_vectors import TABLE

from domain.agent import ToolResult
from infrastructure.mcp.server import create_server
from infrastructure.retrieval.project import reindex

SEARCH, READ = "search_code_and_adr", "read_symbol_context"
CHECK, SAVE = "run_readonly_check", "save_patch_proposal"
URI = "repo://architecture-rules"
RUN = "diag-am12-1"
CANARY = "CANARY_FORBIDDEN"
SOURCE = "def parse_config(path):\n    persist = path\n"
QUERY = {"query": "parse_config persist", "limit": 10}


@pytest.fixture(autouse=True)
def runs(tmp_path, monkeypatch):
    path = tmp_path / "runs"
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(path))
    return path


class Check:
    """The injected check: a counter of its own with `quota` runs."""

    def __init__(self, quota=5):
        self.quota, self.calls = quota, 0

    def __call__(self):
        self.calls += 1
        if self.calls > self.quota:
            return ToolResult(ok=False, data={"runs_left": 0}, error_code="quota_exhausted")
        return ToolResult(ok=True, data={"passed": 1, "failed": 0, "failures": [],
                                         "runs_left": self.quota - self.calls})


def make(root, files):
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def serve(root, check=None, run_id=RUN, *, index=True):
    embedder = FakeEmbedder(TABLE)
    if index:
        reindex(root, embedder)
    return create_server(root, embedder, run_tests_result=check or Check(), run_id=run_id)


def session(server, action, **options):
    async def run():
        with anyio.fail_after(30):
            async with Client(server, cache=None, **options) as client:
                return await action(client)
    return anyio.run(run)


def calls(server, *requests):
    """The envelopes of (tool, arguments) requests; no reply may carry the canary."""
    async def action(client):
        return [await client.call_tool(name, arguments) for name, arguments in requests]
    results = session(server, action)
    for result in results:
        assert CANARY not in result.content[0].text
    return [base.envelope(result) for result in results]


def refusal(server, method, *arguments, **options):
    """The protocol error of a request that must be refused."""
    async def action(client):
        try:
            await getattr(client, method)(*arguments)
        except MCPError as refused:
            return refused.error
        pytest.fail(f"{method}{arguments!r} succeeded")
    return session(server, action, **options)


def chunks(body):
    assert body["ok"] is True, body
    return {chunk["path"]: chunk for chunk in body["data"]["chunks"]}


def test_server_rejects_intersecting_roots(tmp_path, monkeypatch, runs):
    check = Check()
    inside = make(tmp_path / "project", {"a.py": SOURCE})
    nested = make(runs / RUN / "source", {"a.py": SOURCE})
    for root, runs_path in ((inside, inside / ".runs"), (inside, inside), (nested, runs)):
        monkeypatch.setenv("FACTORY_RUNS_DIR", str(runs_path))
        before = tree(tmp_path)
        with pytest.raises(ValueError):
            serve(root, check, index=False)
        assert tree(tmp_path) == before
    assert check.calls == 0


def test_model_cannot_override_trusted_context(tmp_path, runs):
    root = make(tmp_path / "project", {"a.py": SOURCE, "AGENTS.md": "Rules\n"})
    other = make(tmp_path / "other", {"a.py": CANARY})
    check = Check()
    server = serve(root, check)
    overrides = {
        "project": str(other), "root": str(other), "workspace": str(other),
        "runs_dir": str(other), "run_id": "other", "catalog": {}, "context": {},
        "rules_file": "a.py", "image": "evil", "command": ["id"], "runs_file": "x",
        "runs_left": 99, "role": "developer", "stage": "developer",
    }
    valid = {SEARCH: QUERY, READ: {"chunk_id": "0" * 32}, CHECK: {},
             SAVE: {"content_markdown": "# x\n"}}
    requests = [(tool, {**arguments, key: value})
                for tool, arguments in valid.items() for key, value in overrides.items()]
    requests += [(name, {}) for name in ("make_tests", "read_file", "write_file")]
    before = tree(root), tree(other)

    for body in calls(server, *requests):
        assert (body["ok"], body["error_code"], body["retryable"]) == (
            False, "invalid_input", False)
    assert check.calls == 0 and not (runs / RUN).exists() and not (runs / "other").exists()
    assert (tree(root), tree(other)) == before


def test_catalog_and_counter_are_run_local(tmp_path, runs):
    first = make(tmp_path / "one", {"a.py": SOURCE})
    second = make(tmp_path / "two", {"b.py": SOURCE})
    checks = Check(quota=1), Check(quota=1)
    one, two = serve(first, checks[0], "run-1"), serve(second, checks[1], "run-2")

    [found] = calls(one, (SEARCH, QUERY))
    chunk_id = chunks(found)["a.py"]["chunk_id"]
    foreign = calls(two, (READ, {"chunk_id": chunk_id}), (SEARCH, QUERY),
                    (READ, {"chunk_id": chunk_id}))
    assert [foreign[0]["error_code"], foreign[2]["error_code"]] == ["unknown_chunk"] * 2
    [own] = calls(one, (READ, {"chunk_id": chunk_id}))  # the other search evicted nothing
    assert own["ok"] is True

    spent = calls(one, (CHECK, {}), (CHECK, {}))
    assert [body["error_code"] for body in spent] == [None, "quota_exhausted"]
    [fresh] = calls(two, (CHECK, {}))
    assert (fresh["ok"], fresh["data"]["runs_left"]) == (True, 0)
    assert [check.calls for check in checks] == [2, 1]

    assert calls(one, (SAVE, {"content_markdown": "one"}))[0]["ok"] is True
    assert calls(two, (SAVE, {"content_markdown": "two"}))[0]["ok"] is True
    assert [(runs / run / "patch-proposal.md").read_text() for run in ("run-1", "run-2")] == [
        "one", "two"]


def test_hostile_paths_and_uris_are_refused(tmp_path):
    root = make(tmp_path / "project", {"a.py": SOURCE, "AGENTS.md": "Rules\n",
                                       ".env": CANARY})
    make(tmp_path, {"outside.py": f"# {CANARY} persist\n"})
    server = serve(root)
    before = tree(root)
    hostile = ["../outside.py", "..", "/etc/passwd", ".env", "a.py/../../outside.py", "%2e%2e"]

    for body in calls(server, *[(READ, {"chunk_id": path}) for path in hostile]):
        assert body["error_code"] == "invalid_input"
    for path in hostile:
        [by_component, by_query] = calls(server, (SEARCH, {**QUERY, "component": path}),
                                         (SEARCH, {"query": path}))
        assert not by_component["ok"] or by_component["data"]["chunks"] == []
        assert by_query["ok"] is True
    uris = [(tmp_path / "outside.py").as_uri(), (root / ".env").as_uri(), f"{URI}/../.env"]
    assert len({refusal(server, "read_resource", uri).message for uri in uris}) == 1
    assert tree(root) == before


def test_hidden_tests_and_fake_secrets_are_not_readable(tmp_path):
    forbidden = [
        "tests/helper.py", "test/notes.md", "pkg/test_a.py", "pkg/a_test.py", "pkg/conftest.py",
        ".env", ".env.md", "id_rsa.py", "credentials.json", ".runs/run/notes.md",
        "logs/run.md", "venv/lib.py", ".venv/lib.py", "node_modules/n.md", ".git/n.md",
        ".github/n.md", ".claude/n.md", "tasks/t.md", "docs/factory/f.md",
    ]
    files = {path: f"# {CANARY} parse_config persist\n" for path in forbidden}
    root = make(tmp_path / "project", {**files, "a.py": SOURCE})
    server = serve(root)

    everything, *filtered = calls(server, (SEARCH, QUERY), *[
        (SEARCH, {**QUERY, "component": folder})
        for folder in ("tests", ".runs", "logs", "venv", ".claude")])
    assert set(chunks(everything)) == {"a.py"}
    assert all(body["data"]["chunks"] == [] for body in filtered)
    refusal(server, "read_resource", (root / "tests" / "helper.py").as_uri())


def test_linked_and_nonregular_files_are_refused(tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text(f"# {CANARY} parse_config persist\n", encoding="utf-8")
    root = make(tmp_path / "project", {"a.py": SOURCE})
    (root / "soft.py").symlink_to(outside)
    os.link(outside, root / "hard.py")
    os.mkfifo(root / "pipe.py")
    (root / "linked_dir").symlink_to(tmp_path, target_is_directory=True)
    (root / "AGENTS.md").symlink_to(outside)
    server = serve(root)

    [found] = calls(server, (SEARCH, QUERY))
    assert set(chunks(found)) == {"a.py"}
    chunk_id = chunks(found)["a.py"]["chunk_id"]
    assert refusal(server, "read_resource", URI).data == {"error_code": "rules_unavailable"}

    for replace in (lambda path: path.symlink_to(outside), lambda path: os.link(outside, path),
                    os.mkfifo):
        (root / "a.py").unlink()
        replace(root / "a.py")
        [body] = calls(server, (READ, {"chunk_id": chunk_id}))
        assert body["error_code"] == "source_unavailable"
    assert outside.read_text(encoding="utf-8").startswith(f"# {CANARY}")


@pytest.mark.parametrize("replaced", ["root", "parent"])
def test_root_replaced_by_a_symlink_after_assembly_is_not_followed(tmp_path, replaced):
    """The other tree has its own index and a byte-identical a.py, so only the root differs."""
    root = make(tmp_path / "home" / "project", {"a.py": SOURCE, "AGENTS.md": "Trusted\n"})
    other = make(tmp_path / "elsewhere" / "project", {
        "a.py": SOURCE, "b.py": f"# {CANARY} persist\n", "AGENTS.md": CANARY})
    reindex(other, FakeEmbedder(TABLE))
    check = Check()
    server = serve(root, check)
    [found] = calls(server, (SEARCH, QUERY))
    chunk_id = chunks(found)["a.py"]["chunk_id"]

    link, target = (root, other) if replaced == "root" else (root.parent, other.parent)
    link.rename(tmp_path / "moved")
    link.symlink_to(target, target_is_directory=True)
    before = tree(other)

    read, search = calls(server, (READ, {"chunk_id": chunk_id}), (SEARCH, QUERY))
    assert (read["ok"], read["error_code"]) == (False, "source_unavailable")
    assert search["ok"] is False
    refused = refusal(server, "read_resource", URI)
    assert refused.data == {"error_code": "rules_unavailable"}
    assert CANARY not in refused.model_dump_json()
    [run] = calls(server, (CHECK, {}))
    assert (run["ok"], run["error_code"], run["retryable"]) == (False, "internal_error", False)
    assert check.calls == 0  # no run of the quota is spent
    assert tree(other) == before


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_prompts_are_refused_without_echo_or_traceback(tmp_path, caplog, mode):
    server = serve(make(tmp_path / "project", {"a.py": SOURCE}))
    caplog.set_level(logging.DEBUG, logger="mcp.server")
    caplog.set_level(logging.DEBUG, logger="mcp.shared")

    errors = [refusal(server, "get_prompt", name, mode=mode)
              for name in (f"{CANARY}-1", f"/Users/{CANARY}-2")]
    assert errors[0] == errors[1]  # fixed, so nothing of the request is in it
    assert CANARY not in errors[0].model_dump_json()
    server_records = [record for record in caplog.records
                      if record.name.startswith(("mcp.server", "mcp.shared"))]
    assert not [record for record in server_records if record.exc_info]
    assert not [record for record in server_records if CANARY in record.getMessage()]


def test_subscriptions_are_not_served(tmp_path):
    server = serve(make(tmp_path / "project", {"a.py": SOURCE}))

    async def action(client):
        assert not client.server_capabilities.resources.subscribe
        try:
            async with client.listen(resource_subscriptions=[f"file:///{CANARY}"]) as stream:
                pytest.fail(f"listen was served: {stream.honored}")
        except MCPError as refused:
            assert CANARY not in refused.error.model_dump_json()

    session(server, action)


def test_endpoint_publishes_four_tools_and_resource_with_annotations(tmp_path):
    server = serve(make(tmp_path / "project", {}), index=False)

    async def action(client):
        return (await client.list_tools(), await client.list_resources(),
                await client.list_resource_templates(), await client.list_prompts())

    tools, resources, templates, prompts = session(server, action)
    hints = {tool.name: (tool.annotations.read_only_hint, tool.annotations.destructive_hint,
                         tool.annotations.idempotent_hint) for tool in tools.tools}
    assert hints == {SEARCH: (True, False, True), READ: (True, False, True),
                     CHECK: (True, False, False), SAVE: (False, True, False)}
    assert all(tool.input_schema["additionalProperties"] is False for tool in tools.tools)
    assert [str(resource.uri) for resource in resources.resources] == [URI]
    assert templates.resource_templates == [] and prompts.prompts == []
