from pathlib import Path

PO = (Path(__file__).resolve().parent.parent / "agents" / "po.md").read_text(encoding="utf-8")


def test_the_reply_blockers_list_only_the_returned_tasks():
    # The graph never sees an existing task as merged, so it would block its dependants forever.
    assert "In the reply, `blocked_by` lists only the tasks you return now" in PO
