"""UT-6c: QA marks surviving mutants as equivalent in its mutation reply, the human approves.

Reply: qa/mutation has the key "equivalent", a list of {"id", "reason"} (id: the `name` of a
current survivor, reason: printable text of at most MAX_REASON characters). The graph shows the
claims at its own gate, `equivalent` (takes accept and reject; accept may name a subset in "ids"),
and passes the approved names to the ports as task["equivalent"].
"""
import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from test_orchestrator_graph import ACCEPT, FakePorts, count, reply, run, two_tasks

from application.graph import build_graph
from domain import replies
from domain.replies import ReplyError

FEATURE = "short"
MAX_REASON = 500
NAMES = ["m_1", "m_2", "m_3"]
SURVIVORS = [{"name": name, "path": "app/m.py", "line": n, "fragment": f"-a{n}\n+b{n}"}
             for n, name in enumerate(NAMES, 1)]
REJECT = {"decision": "reject", "comment": "kill it"}
LOW_THEN_OK = [0.5, 0.9]


def claim(*ids, reason="only changes a log message"):
    return reply("qa", "mutation",
                 equivalent=[{"id": name, "reason": f"{name}: {reason}"} for name in ids])


class Ports(FakePorts):
    """Three survivors below the threshold; the tasks given to the mutation ports are kept."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.survivor_tasks = []

    def surviving_mutants(self, project, task):
        self.survivor_tasks.append(task)
        self.calls.append("survivors")
        return [dict(s) for s in SURVIVORS]


def equivalent_payloads(ports):
    return [p for p in ports.payloads if p["gate"] == "equivalent"]


# ---- the reply format ---------------------------------------------------------------------


def check(output, survivors=NAMES):
    return replies.check("qa", "mutation", output, FEATURE, survivors=survivors)


def test_the_mutation_format_has_the_equivalent_key_with_a_description():
    keys = replies.instructions("qa", "mutation", FEATURE)["keys"]
    assert set(keys) == {"summary", "equivalent"}
    assert "id" in keys["equivalent"] and "reason" in keys["equivalent"]


@pytest.mark.parametrize("ids", [[], ["m_1"], ["m_1", "m_3"], NAMES])
def test_valid_claims_pass_and_name_no_project_path(ids):
    assert check(claim(*ids)) == []


def test_a_reason_of_the_maximum_length_passes():
    output = reply("qa", "mutation", equivalent=[{"id": "m_1", "reason": "x" * MAX_REASON}])
    assert check(output) == []


def test_a_reason_with_a_space_inside_and_non_ascii_letters_passes():
    output = reply("qa", "mutation", equivalent=[{"id": "m_1", "reason": "тот же результат"}])
    assert check(output) == []


def item(**changes):
    return {"id": "m_1", "reason": "same result", **changes}


def without_key(key):
    return {k: v for k, v in item().items() if k != key}


BAD_CLAIMS = {
    "key-missing": None,  # the reply has no "equivalent"
    "not-a-list": "m_1",
    "null": None,
    "dict": {"id": "m_1", "reason": "x"},
    "item-string": ["m_1"],
    "item-null": [None],
    "missing-id": [without_key("id")],
    "missing-reason": [without_key("reason")],
    "extra-key": [item(note="x")],
    "id-int": [item(id=1)],
    "id-null": [item(id=None)],
    "id-empty": [item(id="")],
    "id-blank": [item(id="  ")],
    "id-list": [item(id=["m_1"])],
    "reason-int": [item(reason=1)],
    "reason-null": [item(reason=None)],
    "reason-empty": [item(reason="")],
    "reason-blank": [item(reason="   ")],
    "reason-too-long": [item(reason="x" * (MAX_REASON + 1))],
    "reason-newline": [item(reason="a\nb")],
    "reason-tab": [item(reason="a\tb")],
    "reason-control": [item(reason="a\x00b")],
    "reason-escape": [item(reason="\x1b[31mred")],
    "reason-bidi": [item(reason="a‮b")],
    "duplicate-id": [item(), item(reason="again")],
    "unknown-id": [item(id="m_9")],
    "one-unknown-of-two": [item(), item(id="m_9")],
    "id-case": [item(id="M_1")],
    "id-padded": [item(id=" m_1")],
}


@pytest.mark.parametrize("name", BAD_CLAIMS)
def test_a_bad_claim_is_a_reply_error_with_the_reply_text(name):
    output = reply("qa", "mutation")
    if name == "key-missing":
        del output["equivalent"]
    else:
        output["equivalent"] = BAD_CLAIMS[name]
    with pytest.raises(ReplyError) as info:
        check(output)
    assert "qa/mutation" in str(info.value)
    assert json.dumps(output, ensure_ascii=False) in str(info.value)


def test_an_unknown_top_level_key_is_still_rejected():
    with pytest.raises(ReplyError, match="unknown keys"):
        check({**claim(), "defects": []})


def test_the_ids_are_checked_against_the_given_survivors_only():
    check(claim("m_1"), survivors=["m_1"])
    with pytest.raises(ReplyError):
        check(claim("m_2"), survivors=["m_1"])


def test_without_survivors_any_claim_is_unknown():
    with pytest.raises(ReplyError):
        replies.check("qa", "mutation", claim("m_1"), FEATURE)
    assert replies.check("qa", "mutation", claim(), FEATURE) == []


@pytest.mark.parametrize("role, stage", [("qa", "tests"), ("qa", "acceptance"),
                                         ("developer", "code"), ("reviewer", "review"),
                                         ("po", "tasks")])
def test_other_stages_do_not_take_the_equivalent_key(role, stage):
    output = {**reply(role, stage), "equivalent": []}
    with pytest.raises(ReplyError, match="unknown keys"):
        replies.check(role, stage, output, FEATURE)


def test_other_replies_are_unchanged():
    for role, stage in [("qa", "tests"), ("qa", "acceptance"), ("developer", "code"),
                        ("reviewer", "review"), ("po", "spec"), ("po", "tasks")]:
        assert "equivalent" not in replies.instructions(role, stage, FEATURE)["keys"]
        replies.check(role, stage, reply(role, stage), FEATURE)


# ---- the graph ----------------------------------------------------------------------------


def test_no_claim_means_no_gate_and_an_empty_approved_list():
    ports = Ports(mutation=LOW_THEN_OK)
    state, gates = run(ports)
    assert "equivalent" not in gates
    assert gates == ["spec", "tasks", "tests", "code", "mutation_tests", "review", "push",
                     "merge", "acceptance"]
    assert [t["equivalent"] for t in ports.mutation_tasks] == [[], []]
    assert not state.get("equivalent")


def test_a_claim_opens_the_gate_after_the_mutation_tests_gate():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=LOW_THEN_OK)
    state, gates = run(ports)
    at = gates.index("mutation_tests")
    assert gates[at:at + 2] == ["mutation_tests", "equivalent"]
    assert state["status"] == "done"


def test_the_gate_shows_the_claims_with_their_fragments_and_takes_accept_and_reject():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_3")]}, mutation=LOW_THEN_OK)
    run(ports)
    (payload,) = equivalent_payloads(ports)
    assert payload["gate"] == "equivalent"
    assert payload["task"] == "001"
    assert payload["takes"] == ["accept", "reject"]
    assert payload["claims"] == [
        {"id": "m_1", "reason": "m_1: only changes a log message", "fragment": "-a1\n+b1"},
        {"id": "m_3", "reason": "m_3: only changes a log message", "fragment": "-a3\n+b3"}]


def test_approving_passes_the_names_to_the_next_mutation_run_and_the_survivor_list():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=[0.5, 0.5, 0.9])
    state, _ = run(ports)
    assert ports.mutation_tasks[0]["equivalent"] == []
    assert ports.mutation_tasks[1]["equivalent"] == ["m_1", "m_2"]
    assert state["equivalent"] == ["m_1", "m_2"]
    assert state["status"] == "done"


def test_approved_mutants_leave_the_survivors_asked_for_in_the_next_round():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2")]},
                  mutation=[0.5, 0.5, 0.9])
    run(ports)
    assert [t["equivalent"] for t in ports.survivor_tasks] == [[], ["m_1"]]


def test_the_score_that_passes_after_an_approval_goes_on_to_the_reviewer():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK)
    _, gates = run(ports)
    assert count(ports, "qa/mutation") == 1
    assert count(ports, "mutation") == 2
    assert count(ports, "reviewer/review") == 1
    assert gates.index("equivalent") < gates.index("review")


def test_rejecting_keeps_every_claimed_mutant_a_survivor():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=LOW_THEN_OK)
    state, _ = run(ports, {"equivalent": [REJECT]})
    assert ports.mutation_tasks[1]["equivalent"] == []
    assert not state.get("equivalent")
    assert state["status"] == "done"


def test_after_a_rejection_qa_sees_all_survivors_again_and_the_next_attempt_is_counted():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim()]},
                  mutation=[0.5, 0.5, 0.9])
    state, _ = run(ports, {"equivalent": [REJECT]})
    first, second = ports.contexts["qa/mutation"]
    assert [s["name"] for s in second["report"]["survivors"]] == NAMES
    assert second["report"]["survivors"] == first["report"]["survivors"]
    assert state["attempts"]["qa_mutation"] == 2


def test_approving_a_subset_excludes_only_that_subset():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2", "m_3")]},
                  mutation=LOW_THEN_OK)
    state, _ = run(ports, {"equivalent": [{"decision": "accept", "ids": ["m_2"]}]})
    assert ports.mutation_tasks[1]["equivalent"] == ["m_2"]
    assert state["equivalent"] == ["m_2"]


def test_an_accept_with_ids_in_another_order_gives_a_sorted_list():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2", "m_3")]},
                  mutation=LOW_THEN_OK)
    run(ports, {"equivalent": [{"decision": "accept", "ids": ["m_3", "m_1"]}]})
    assert ports.mutation_tasks[1]["equivalent"] == ["m_1", "m_3"]


@pytest.mark.parametrize("answer", [
    {"decision": "maybe"},
    {"comment": "no decision"},
    {"answer": "yes"},
    {"decision": "rework"},
    {"decision": "accept", "ids": ["m_9"]},
    {"decision": "accept", "ids": ["m_1", "m_9"]},
    {"decision": "accept", "ids": "m_1"},
    {"decision": "accept", "ids": [1]},
    {"decision": "accept", "ids": []},
    {"decision": "accept", "ids": ["m_1", "m_1"]},
])
def test_a_reply_the_gate_does_not_understand_asks_again_and_never_raises(answer):
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=LOW_THEN_OK)
    state, gates = run(ports, {"equivalent": [answer, ACCEPT]})
    assert gates.count("equivalent") == 2
    assert ports.mutation_tasks[1]["equivalent"] == ["m_1", "m_2"]
    assert state["status"] == "done"


def test_the_gate_never_calls_an_agent_however_often_it_is_asked():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK)
    run(ports, {"equivalent": [{"decision": "maybe"}, {"decision": "maybe"}, ACCEPT]})
    assert count(ports, "qa/mutation") == 1


def test_the_gate_resumes_in_a_rebuilt_graph_without_asking_qa_again():
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "t"}}
    first = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=LOW_THEN_OK)
    graph = build_graph(first, saver)
    result = graph.invoke({"project": "/p", "feature": FEATURE, "request": "make it"}, config)
    while result["__interrupt__"][0].value["gate"] != "equivalent":
        result = graph.invoke(Command(resume=ACCEPT), config)
    second = Ports(mutation=[0.9])
    graph = build_graph(second, saver)
    result = graph.invoke(Command(resume={"decision": "accept", "ids": ["m_2"]}), config)
    while "__interrupt__" in result:
        result = graph.invoke(Command(resume=ACCEPT), config)
    assert result["status"] == "done"
    assert "qa/mutation" not in second.calls
    assert second.mutation_tasks[0]["equivalent"] == ["m_2"]


def test_approvals_of_several_rounds_add_up():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_3")]},
                  mutation=[0.5, 0.5, 0.9])
    state, gates = run(ports)
    assert gates.count("equivalent") == 2
    assert [t["equivalent"] for t in ports.mutation_tasks] == [[], ["m_1"], ["m_1", "m_3"]]
    assert state["equivalent"] == ["m_1", "m_3"]


def test_a_rejected_round_does_not_drop_what_an_earlier_round_approved():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2")]},
                  mutation=[0.5, 0.5, 0.9])
    run(ports, {"equivalent": [ACCEPT, REJECT]})
    assert [t["equivalent"] for t in ports.mutation_tasks] == [[], ["m_1"], ["m_1"]]


def test_a_claim_of_an_already_approved_mutant_is_a_bad_reply():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_1")]},
                  mutation=[0.5, 0.5, 0.9])
    with pytest.raises(ReplyError) as info:
        run(ports)
    assert "unknown keys" not in str(info.value)  # the format is known; the id is not valid
    assert ports.calls[-1] == "qa/mutation"
    assert count(ports, "qa/mutation") == 2


def test_an_unknown_id_in_the_graph_stops_the_node_before_any_gate():
    ports = Ports(agents={("qa", "mutation"): [claim("m_9")]}, mutation=LOW_THEN_OK)
    with pytest.raises(ReplyError, match="m_9") as info:
        run(ports)
    assert "unknown keys" not in str(info.value)
    assert ports.calls[-1] == "qa/mutation"
    assert not equivalent_payloads(ports)


def test_a_claim_needs_survivors_to_point_at():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK)
    ports.surviving_mutants = lambda project, task: []
    with pytest.raises(ReplyError) as info:
        run(ports)
    assert "unknown keys" not in str(info.value)


def test_the_attempts_stay_bounded_when_every_round_claims_something():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2"), claim("m_3")]},
                  mutation=[0.1] * 4)
    state, gates = run(ports)
    assert state["status"] == "escalated"
    assert "qa_mutation" in state["reason"]
    assert count(ports, "qa/mutation") == 3
    assert gates.count("equivalent") == 3


def test_rejections_do_not_extend_the_attempts():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2"), claim("m_3")]},
                  mutation=[0.1] * 6)
    state, _ = run(ports, {"equivalent": [REJECT] * 5})
    assert state["status"] == "escalated"
    assert count(ports, "qa/mutation") == 3


def test_claims_of_an_attempt_that_wrote_forbidden_paths_never_reach_the_gate():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2")]},
                  mutation=LOW_THEN_OK,
                  changed=[["tests/test_app.py"], ["app.py"], ["tests/test_app.py", "app.py"],
                           ["tests/test_app.py"]])
    run(ports)
    (payload,) = equivalent_payloads(ports)
    assert [c["id"] for c in payload["claims"]] == ["m_2"]
    assert ports.mutation_tasks[1]["equivalent"] == ["m_2"]


def test_a_rework_of_the_mutation_tests_drops_the_claims_of_that_attempt():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2")]},
                  mutation=LOW_THEN_OK)
    rework = {"decision": "rework", "comment": "again"}
    run(ports, {"mutation_tests": [rework]})
    (payload,) = equivalent_payloads(ports)
    assert [c["id"] for c in payload["claims"]] == ["m_2"]


def test_claims_of_tests_that_fail_on_the_code_are_dropped_with_the_detour_to_the_developer():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK,
                  verify=[(True, {}), (False, {"failed": 1}), (True, {})])
    state, gates = run(ports)
    assert "equivalent" not in gates
    assert ports.mutation_tasks[1]["equivalent"] == []
    assert state["status"] == "done"


def test_the_claim_reply_does_not_reach_the_developer():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK)
    run(ports)
    for context in ports.contexts["developer/code"]:
        assert "m_1" not in json.dumps(context)


def test_approved_mutants_are_reset_for_the_next_task():
    ports = Ports(agents={("po", "tasks"): [two_tasks()], ("qa", "mutation"): [claim("m_1")]},
                  mutation=[0.5, 0.9, 0.9])
    state, _ = run(ports)
    assert [t["id"] for t in ports.mutation_tasks] == ["001", "001", "002"]
    assert ports.mutation_tasks[1]["equivalent"] == ["m_1"]
    assert ports.mutation_tasks[2]["equivalent"] == []
    assert state["status"] == "done"


# ---- L3: at most 20 claims per reply --------------------------------------------------------


def many(count):
    return [f"m_{n}" for n in range(count)]


def test_twenty_claims_pass_and_twenty_one_do_not():
    names = many(21)
    assert check(claim(*names[:20]), survivors=names) == []
    with pytest.raises(ReplyError) as info:
        check(claim(*names), survivors=names)
    assert "unknown keys" not in str(info.value)


# ---- M4: claims need no written files ---------------------------------------------------------

NO_FILES = [["tests/test_app.py"], ["app.py"], []]


def test_claims_without_written_files_go_straight_to_the_equivalent_gate():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK,
                  changed=NO_FILES)
    state, gates = run(ports)
    assert "mutation_tests" not in gates
    assert gates.count("equivalent") == 1
    assert count(ports, "qa/mutation") == 1
    assert state["attempts"]["qa_mutation"] == 1
    assert ports.mutation_tasks[1]["equivalent"] == ["m_1"]
    assert state["status"] == "done"


def test_claims_without_files_commit_nothing():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK,
                  changed=NO_FILES)
    run(ports)
    assert "commit 001: mutation tests" not in ports.calls
    assert not [paths for _, paths in ports.commits if not paths]


def test_rejected_claims_without_files_cost_no_attempt_of_their_own():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim()]},
                  mutation=[0.5, 0.5, 0.9], changed=[*NO_FILES, ["tests/test_app.py"]])
    state, gates = run(ports, {"equivalent": [REJECT]})
    assert gates.count("equivalent") == 1
    assert state["attempts"]["qa_mutation"] == 2  # only the next QA run is counted
    assert state["status"] == "done"


def test_an_empty_equivalent_with_no_files_is_still_a_failed_attempt():
    ports = Ports(mutation=LOW_THEN_OK, changed=[*NO_FILES, ["tests/test_app.py"]])
    _, gates = run(ports)
    assert "equivalent" not in gates
    assert count(ports, "qa/mutation") == 2
    assert ports.contexts["qa/mutation"][1]["report"]["error"] == "nothing was written"


def test_claims_with_files_still_go_through_the_mutation_tests_gate_first():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1")]}, mutation=LOW_THEN_OK)
    _, gates = run(ports)
    at = gates.index("mutation_tests")
    assert gates[at:at + 2] == ["mutation_tests", "equivalent"]


# ---- M5: rejected ids are remembered until the task ends --------------------------------------


def test_a_rejected_id_cannot_be_claimed_again():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_1")]},
                  mutation=[0.5, 0.5, 0.9])
    with pytest.raises(ReplyError) as info:
        run(ports, {"equivalent": [REJECT]})
    assert "unknown keys" not in str(info.value)
    assert count(ports, "qa/mutation") == 2


def test_another_id_can_be_claimed_after_a_rejection():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim("m_2")]},
                  mutation=[0.5, 0.5, 0.9])
    state, _ = run(ports, {"equivalent": [REJECT, ACCEPT]})
    assert state["equivalent"] == ["m_2"]


def test_the_claims_a_partial_approval_left_out_count_as_rejected():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1", "m_2"), claim("m_2")]},
                  mutation=[0.5, 0.5, 0.9])
    with pytest.raises(ReplyError):
        run(ports, {"equivalent": [{"decision": "accept", "ids": ["m_1"]}]})


def test_replies_check_refuses_a_rejected_id():
    output = claim("m_1")
    assert replies.check("qa", "mutation", output, FEATURE, NAMES, rejected=[]) == []
    with pytest.raises(ReplyError):
        replies.check("qa", "mutation", output, FEATURE, NAMES, rejected=["m_1"])
    assert replies.check("qa", "mutation", claim("m_2"), FEATURE, NAMES,
                         rejected=["m_1"]) == []


def test_rejected_ids_are_forgotten_when_the_task_goes_through_the_developer():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim(), claim("m_1")]},
                  mutation=[0.5, 0.5, 0.5, 0.9],
                  verify=[(True, {}), (True, {}), (False, {"failed": 1}), (True, {}), (True, {})])
    state, gates = run(ports, {"equivalent": [REJECT, ACCEPT]})
    assert gates.count("equivalent") == 2
    assert state["equivalent"] == ["m_1"]


def test_rejected_ids_are_forgotten_for_the_next_task():
    ports = Ports(agents={("po", "tasks"): [two_tasks()],
                          ("qa", "mutation"): [claim("m_1"), claim(), claim("m_1")]},
                  mutation=[0.5, 0.5, 0.9, 0.5, 0.9])
    state, gates = run(ports, {"equivalent": [REJECT, ACCEPT]})
    assert gates.count("equivalent") == 2
    assert state["status"] == "done"


def test_the_reject_comment_reaches_the_next_qa_attempt():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim()]},
                  mutation=[0.5, 0.5, 0.9])
    run(ports, {"equivalent": [{"decision": "reject", "comment": "it changes the output"}]})
    assert ports.contexts["qa/mutation"][0]["comment"] is None
    assert ports.contexts["qa/mutation"][1]["comment"] == "it changes the output"


def test_a_reject_without_a_comment_gives_the_next_attempt_no_comment():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim()]},
                  mutation=[0.5, 0.5, 0.9])
    run(ports, {"equivalent": [{"decision": "reject"}]})
    assert not ports.contexts["qa/mutation"][1]["comment"]


def test_the_reject_comment_is_not_kept_for_later_attempts():
    ports = Ports(agents={("qa", "mutation"): [claim("m_1"), claim(), claim()]},
                  mutation=[0.5, 0.5, 0.5, 0.9])
    run(ports, {"equivalent": [{"decision": "reject", "comment": "no"}]})
    assert ports.contexts["qa/mutation"][1]["comment"] == "no"
    assert not ports.contexts["qa/mutation"][2]["comment"]


# ---- M-B: an approval the port does not honour is not an approval ------------------------------


def disputed(honoured, agents, mutation):
    """Ports whose mutation runs honour only the scripted approvals, one list per run."""
    ports = Ports(agents={("qa", "mutation"): agents}, mutation=mutation)
    ports.queues["honoured"] = list(honoured)
    return ports


def test_approvals_the_port_did_not_honour_leave_the_state_and_the_reviewer_context():
    ports = disputed([[], []], [claim("m_1", "m_2")], [0.5, 0.9])
    state, _ = run(ports)
    assert not state.get("equivalent")
    assert ports.contexts["reviewer/review"][0]["equivalent_mutants"] == []


def test_only_the_honoured_approvals_stay():
    ports = disputed([[], ["m_1"]], [claim("m_1", "m_2")], [0.5, 0.9])
    state, _ = run(ports)
    assert state["equivalent"] == ["m_1"]
    assert ports.contexts["reviewer/review"][0]["equivalent_mutants"] == [
        {"id": "m_1", "reason": "m_1: only changes a log message"}]


class Recording(Ports):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.opened = []

    def open_pr(self, project, branch, task, base=None):
        self.opened.append(task)
        return super().open_pr(project, branch, task, base)


def test_the_pr_port_gets_only_the_honoured_ones():
    ports = Recording(agents={("qa", "mutation"): [claim("m_1", "m_2")]}, mutation=[0.5, 0.9])
    ports.queues["honoured"] = [[], ["m_2"]]
    run(ports)
    assert ports.opened[0]["equivalent_mutants"] == [
        {"id": "m_2", "reason": "m_2: only changes a log message"}]


def test_no_pr_list_when_nothing_was_honoured():
    ports = Recording(agents={("qa", "mutation"): [claim("m_1")]}, mutation=[0.5, 0.9])
    ports.queues["honoured"] = [[], []]
    run(ports)
    assert "equivalent_mutants" not in ports.opened[0]


def test_a_dishonoured_id_can_be_claimed_again_and_is_not_a_rejected_one():
    ports = disputed([[], [], ["m_1"]], [claim("m_1"), claim("m_1")], [0.5, 0.5, 0.9])
    state, gates = run(ports)
    assert gates.count("equivalent") == 2
    assert state["equivalent"] == ["m_1"]
    assert state["status"] == "done"
