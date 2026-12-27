"""Where the factory graph goes with a role's reply: stub ports, no model, no side effects."""
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from application.graph import build_graph
from infrastructure.local_ports import AgentResult

FEATURE = "slug"
# (role, stage) of a case: the node that runs it.
NODES = {("po", "spec"): "po_spec", ("po", "tasks"): "po_tasks", ("qa", "tests"): "qa_tests",
         ("qa", "mutation"): "qa_mutation", ("qa", "acceptance"): "acceptance",
         ("developer", "code"): "developer", ("reviewer", "review"): "reviewer"}
# The next agent node: the gate its work stops at. The graph is halted before it runs.
AGENT_GATES = {"po_spec": "spec", "po_tasks": "tasks", "qa_tests": "tests",
               "qa_mutation": "mutation_tests", "developer": "code", "reviewer": "review",
               "acceptance": "acceptance"}
# What a stage may write, so that the path check before its gate accepts it.
WRITTEN = {"qa_tests": "tests/test_slug.py", "qa_mutation": "tests/test_slug.py",
           "developer": "app/slug.py"}


class StubPorts:
    """Answers the one agent call with `output`; everything else succeeds and does nothing."""

    def __init__(self, node, output):
        self.node, self.output = node, output

    def run_agent(self, role, stage, context):
        return AgentResult(output=self.output, tokens=0)

    def invalid_files(self, project, paths):
        return []

    def snapshot(self, project):
        return {}

    def changed_paths(self, project):
        return [WRITTEN[self.node]] if self.node in WRITTEN else []

    def check_new_tests_fail(self, project, task):
        return True, {"failed": 1}

    def verify_code(self, project, task, stage):
        return True, {"passed": 1}

    def commit(self, project, message, paths):
        pass

    def acceptance_report(self, project):
        return {"passed": 1, "failed": 0, "failures": []}

    def branch_diff(self, project, branch, base=None):
        return {"changed_files": [], "diff": ""}


def state_for(context):
    """The graph state a stage starts from, out of the context the graph gave the role."""
    state = {"project": "eval", "feature": FEATURE, "attempts": {}, **{
        key: context[key] for key in ("request", "answers", "spec_path", "tasks", "report",
                                      "mutation_score", "equivalent_mutants")
        if context.get(key) is not None}}
    if task := context.get("task"):
        state |= {"current": task, "tasks": [task], "branch": f"factory/{FEATURE}-{task['id']}",
                  "code_report_task": task["id"], "code_report": context.get("report") or {}}
    return state


def gate_after(case, output):
    """The first gate after `output`, the reply of `case`, or "escalated:<code>"."""
    node = NODES[case.role, case.stage]
    graph = build_graph(StubPorts(node, output), InMemorySaver())
    config = {"configurable": {"thread_id": case.name}}
    # A thread that has ended, as `retry` finds it: a new one would also run from START.
    graph.update_state(config, state_for(case.context), as_node=node)
    step = Command(goto=node)
    while True:
        events = list(graph.stream(step, config, stream_mode="custom", interrupt_after=[node]))
        following = graph.get_state(config).next
        if not following:
            code = next(e["reason"] for e in events if e["event"] == "escalated")
            return f"escalated:{code}"
        node, step = following[0], None
        if node == "questions" or node.startswith("gate_"):
            return node.removeprefix("gate_")
        if node in AGENT_GATES:
            return AGENT_GATES[node]
