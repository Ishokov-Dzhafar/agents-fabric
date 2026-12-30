from pathlib import Path

PO = (Path(__file__).resolve().parent.parent / "agents" / "po.md").read_text(encoding="utf-8")


def test_the_reply_blockers_list_only_the_returned_tasks():
    # The graph never sees an existing task as merged, so it would block its dependants forever.
    assert "In the reply, `blocked_by` lists only the tasks you return now" in PO


def test_the_po_never_invents_a_non_functional_limit():
    # A live run showed the PO making up a latency figure "because the template asks for numbers".
    assert ("**Non-functional constraints**: only limits the request or the project states, "
            "with their numbers; never your own.") in PO


def test_every_edge_case_is_a_concrete_example():
    # Live runs showed edge cases written as general rules, without an input or a result.
    assert "a concrete input and its expected result, never a general rule" in PO
