"""The factory graph. Stage order is fixed here; every side effect goes through `ports`.

Agent nodes and gate nodes are separate: interrupt() re-runs its node from the top on
resume, so a gate node must never call an agent (design §8).
"""
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from orchestrator import replies
from orchestrator.state import State
from orchestrator.workspace import is_protected, is_test_path

LIMIT = 3
MUTATION_MIN = 0.80


def escalate(reason, **update):
    return Command(goto=END, update={**update, "status": "escalated", "reason": reason})


def attempt(state, stage, report=None, **update):
    """Start a new attempt of `stage` with a clean context, or escalate after LIMIT."""
    attempts = dict(state["attempts"])
    if attempts.get(stage, 0) >= LIMIT:
        return escalate(f"{stage}: {LIMIT} attempts exhausted", **update)
    attempts[stage] = attempts.get(stage, 0) + 1
    return Command(goto=stage, update={**update, "attempts": attempts, "report": report,
                                       "comment": None})


def build_graph(ports, checkpointer):
    def agent(state, role, stage, context):
        """Run a role and check its reply; a bad reply fails the node (CLI: retry)."""
        reply_format = replies.instructions(role, stage, state["feature"])
        result = ports.run_agent(role, stage, {"project": state["project"], **context,
                                                 "comment": state.get("comment"),
                                                 "reply_format": reply_format})
        paths = replies.check(role, stage, result.output, state["feature"])
        invalid = ports.invalid_files(state["project"], paths)
        if invalid:
            raise replies.ReplyError(role, stage, f"not a file in the project: {invalid}",
                                     result.output)
        usage = dict(state.get("usage") or {})
        usage[stage] = usage.get(stage, 0) + result.tokens
        return result.output, {"usage": usage, "comment": None, "summary": result.output,
                               "paths": None}

    def task_context(state):
        return {"spec_path": state["spec_path"], "task": state["current"],
                "report": state.get("report")}

    def po_spec(state):
        out, update = agent(state, "po", "spec",
                            {"request": state["request"], "answers": state.get("answers", [])})
        if out.get("questions"):
            return Command(goto="questions", update={**update, "questions": out["questions"]})
        return Command(goto="gate_spec", update={**update, "spec_path": out["spec_path"]})

    def questions(state):
        reply = interrupt({"gate": "questions", "task": None, "questions": state["questions"]})
        if "answer" not in reply:
            return Command(goto="questions")  # ask again; raising here would wedge the thread
        answer = {"questions": state["questions"], "answer": reply["answer"]}
        return Command(goto="po_spec", update={"answers": [*state.get("answers", []), answer]})

    def po_tasks(state):
        out, update = agent(state, "po", "tasks", {"spec_path": state["spec_path"]})
        return Command(goto="gate_tasks", update={**update, "tasks": out["tasks"], "merged": []})

    def next_task(state):
        merged = state["merged"]
        left = sorted((t for t in state["tasks"] if t["id"] not in merged), key=lambda t: t["id"])
        if not left:
            return Command(goto="acceptance", update={"current": None})
        ready = [t for t in left if all(b in merged for b in t.get("blocked_by", []))]
        if not ready:
            return escalate(f"no task is ready: {[t['id'] for t in left]} are blocked")
        task = ready[0]
        branch = f"factory/{state['feature']}-{task['id']}"
        ports.start_branch(state["project"], branch)
        committed = state.get("committed", [])
        docs = [p for p in [state["spec_path"], *(t["path"] for t in state["tasks"])]
                if p not in committed]
        if docs:
            ports.commit(state["project"], f"{state['feature']}: spec and tasks", docs)
        return attempt({"attempts": {}}, "qa_tests", current=task, branch=branch,
                       committed=[*committed, *docs], sources=[])

    def qa_tests(state):
        _, update = agent(state, "qa", "tests", task_context(state))
        ok, report = ports.check_new_tests_fail(state["project"], state["current"])
        if not ok:
            return attempt(state, "qa_tests", report, **update)
        return Command(goto="check_tests", update={**update, "summary": report})

    def developer(state):
        out, update = agent(state, "developer", "code", task_context(state))
        for key in ("dispute", "dependency"):
            if out.get(key):
                return escalate(f"developer {key}: {out[key]}", **update)
        if out.get("violations"):
            return attempt(state, "developer", {"violations": out["violations"]}, **update)
        ok, report = ports.verify_code(state["project"], state["current"])
        if not ok:
            return attempt(state, "developer", report, **update)
        return Command(goto="check_code", update={**update, "summary": report})

    def mutation(state):
        task = {**state["current"], "sources": state.get("sources", [])}
        score = ports.mutation_score(state["project"], task)
        if score >= MUTATION_MIN:
            return Command(goto="reviewer")
        survivors = ports.surviving_mutants(state["project"], task)  # for QA only
        return attempt(state, "qa_mutation", {"mutation_score": score, "survivors": survivors})

    def qa_mutation(state):
        _, update = agent(state, "qa", "mutation", task_context(state))
        ok, report = ports.verify_code(state["project"], state["current"])
        return Command(goto="check_mutation_tests", update={
            **update, "summary": report, "next": "mutation" if ok else "developer"})

    def after_mutation_tests(state):
        if state["next"] == "mutation":
            return Command(goto="mutation")
        return attempt(state, "developer", state["summary"])

    def reviewer(state):
        out, update = agent(state, "reviewer", "review", task_context(state))
        if out.get("blocking"):
            return attempt(state, "developer", {"blocking": out["blocking"]}, **update)
        return Command(goto="gate_review", update=update)

    def open_pr(state):
        url = ports.open_pr(state["project"], state["branch"], state["current"])
        return Command(goto="wait_merge", update={"pr": url})

    def wait_merge(state):
        task_id = state["current"]["id"]
        interrupt({"gate": "merge", "task": task_id, "pr": state["pr"]})
        status = ports.pr_status(state["project"], state["branch"])
        if status == "merged":
            return Command(goto="next_task", update={"merged": [*state["merged"], task_id]})
        if status == "ci_red":
            return attempt(state, "developer", {"ci": "red", "pr": state["pr"]})
        if status == "closed":
            return escalate(f"PR closed without merge: {state['pr']}")
        return Command(goto="wait_merge")

    def acceptance(state):
        _, update = agent(state, "qa", "acceptance",
                          {"spec_path": state["spec_path"], "tasks": state["tasks"]})
        return Command(goto="gate_acceptance", update=update)

    def after_acceptance(state):
        defects = state["summary"].get("defects") or []
        if not defects:
            return Command(goto=END, update={"status": "done"})
        last = max(int(t["id"]) for t in state["tasks"])
        new = [{**d, "id": f"{last + i:03d}"} for i, d in enumerate(defects, 1)]
        return Command(goto="next_task", update={"tasks": [*state["tasks"], *new]})

    def checker(stage, allowed, retry):
        """Before the gate: the stage may change all changed paths, and changed something."""
        def node(state):
            paths = ports.changed_paths(state["project"])
            bad = [p for p in paths if not allowed(p)]
            if bad or not paths:
                report = {"offending_paths": bad} if paths else {
                    "offending_paths": [], "error": "nothing was written"}
                return attempt(state, retry, report)
            return Command(goto=f"gate_{stage}", update={"paths": paths})
        return node

    def committer(message, then):
        """After the gate accept: commit exactly the checked paths, once."""
        def node(state):
            ports.commit(state["project"], f"{state['current']['id']}: {message}", state["paths"])
            return then(state)
        return node

    def gate(stage, rework_to, accept):
        def node(state):
            task = (state.get("current") or {}).get("id")
            reply = interrupt({"gate": stage, "task": task, "branch": state.get("branch"),
                               "paths": state.get("paths"), "summary": state.get("summary")})
            if reply.get("decision") == "rework":
                return Command(goto=rework_to, update={"comment": reply.get("comment", "")})
            if reply.get("decision") == "accept":
                return accept(state)
            return Command(goto=f"gate_{stage}")  # unknown reply: wait again, never raise
        return node

    builder = StateGraph(State)
    for node in (po_spec, questions, po_tasks, next_task, qa_tests, developer, mutation,
                 qa_mutation, reviewer, open_pr, wait_merge, acceptance):
        builder.add_node(node.__name__, node)
    # Gates only route. The path check runs before the gate, the commit once per accept.
    def code_path(path):
        return not (is_test_path(path) or is_protected(path))
    builder.add_node("check_tests", checker("tests", is_test_path, "qa_tests"))
    builder.add_node("check_code", checker("code", code_path, "developer"))
    builder.add_node("check_mutation_tests", checker("mutation_tests", is_test_path, "qa_mutation"))
    builder.add_node("commit_tests", committer("tests", lambda s: attempt(s, "developer")))
    builder.add_node("commit_code", committer("code", lambda s: Command(
        goto="mutation", update={"sources": sorted({*s.get("sources", []), *s["paths"]})})))
    builder.add_node("commit_mutation_tests", committer("mutation tests", after_mutation_tests))
    gates = {
        "spec": ("po_spec", "po_tasks"),
        "tasks": ("po_tasks", "next_task"),
        "tests": ("qa_tests", "commit_tests"),
        "code": ("developer", "commit_code"),
        "mutation_tests": ("qa_mutation", "commit_mutation_tests"),
        "review": ("reviewer", "gate_push"),
        "push": ("developer", "open_pr"),
        "acceptance": ("acceptance", after_acceptance),
    }
    for stage, (rework_to, accept) in gates.items():
        then = accept if callable(accept) else (lambda s, goto=accept: Command(goto=goto))
        builder.add_node(f"gate_{stage}", gate(stage, rework_to, then))
    builder.add_edge(START, "po_spec")
    return builder.compile(checkpointer=checkpointer)
