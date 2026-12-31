"""The factory graph. Stage order is fixed here; every side effect goes through `ports`.

Agent nodes and gate nodes are separate: interrupt() re-runs its node from the top on
resume, so a gate node must never call an agent (design §8).
"""
import functools
from dataclasses import replace
from datetime import UTC, datetime

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from application.agent import AgentError, ErrorCategory
from application.ports import BranchSwitchError
from application.state import State
from domain import replies
from domain.path_rules import stage_allows

LIMIT = 3
MAX_QUESTION_ROUNDS = 3  # answered rounds of PO questions before the PO must write the spec
MUTATION_MIN = 0.80
WAITING_PROVIDER = "waiting_provider"  # status of a run paused until the human chooses a provider
PAUSING = (ErrorCategory.LIMIT, ErrorCategory.UNAVAILABLE)  # the only failures that pause a run
BASE_CHOICES = ("base", "main")  # the answers to the question of a project off its default branch
BASE_QUESTION = ("The project is not on its default branch. Answer base to branch from the "
                 "current branch, or main to branch from the default branch.")

SWITCH_REFUSED = ("Could not switch to the default branch and pull it (local changes or a diverged "
                  "history). Fix this in the project, then answer main again, or answer base.")


class StateError(Exception):
    """A stage found a state key it needs missing or blank. The node fails (CLI: retry)."""


def blank(value):
    return value is None or isinstance(value, str) and not value.strip()


def declare(*needs, takes=None):
    """Declare a stage next to its code: the state keys it reads with state[...] (the others
    are optional) and, if it waits for a human, the reply words it takes. The stage checks its
    keys before its body runs; `node.needs` and `node.takes` show the declaration."""
    def wrap(node):
        @functools.wraps(node)
        def checked(state):
            missing = [key for key in needs if blank(state.get(key))]
            if missing:
                raise StateError(f"stage {checked.__name__}: missing or blank state {missing}")
            return node(state)
        checked.needs, checked.takes = needs, takes
        return checked
    return wrap


def word(reply):
    """The word of a resume value: `answer` for an answer, else its decision."""
    return "answer" if "answer" in reply else reply.get("decision")


# Where `retry` continues an escalated thread, by the stage that escalated: (node, attempts the
# stage has used when it runs again). A stage entered by `attempt` runs once as attempt 1, so
# it keeps its LIMIT runs; `mutation` is no attempt of its own, so it starts at 0. Nodes that
# compare with a baseline are re-entered through their snapshot node.
CONTINUE = {
    "po_spec": ("snapshot_po_spec", None),  # also: PO questions over the limit
    "po_tasks": ("snapshot_po_tasks", None),
    "next_task": ("next_task", None),  # no task is ready
    "qa_tests": ("qa_tests", 1),
    "developer": ("developer", 1),  # also: dispute, dependency
    "qa_mutation": ("mutation", 0),  # mutation rebuilds the score and survivors for QA
    "reviewer": ("snapshot_reviewer", None),
    "wait_merge": ("open_pr", None),  # PR closed without merge
}


# (node, reply word) pairs after which a continued thread runs the target project's tests or
# mutation in the container. The word is None for a node that `retry` runs again: a node that
# fails, or where an escalated thread continues. A gate's word is the reply that leaves it.
SANDBOX_STAGES = frozenset({
    *((node, None) for node in ("next_task", "qa_tests", "developer", "mutation", "qa_mutation",
                                "commit_tests", "commit_code", "commit_mutation_tests")),
    *((gate, reply) for gate in ("gate_tests", "gate_code", "gate_mutation_tests",
                       "wait_merge")
      for reply in ("accept", "rework")),
    ("gate_mutation_gap", "rework"), ("gate_equivalent", "accept"), ("gate_equivalent", "reject"),
    ("gate_tasks", "accept"), ("gate_push", "rework"),
    ("acceptance", None), ("gate_acceptance", "rework")})


# The attempt counter of the stages that have one, by role and stage.
ATTEMPT_OF = {("qa", "tests"): "qa_tests", ("qa", "mutation"): "qa_mutation",
              ("developer", "code"): "developer"}


def note(event, **fields):
    """Tell the CLI a fact for the log: an event of the closed vocabulary and numbers only."""
    get_stream_writer()({"event": event, **fields})


def escalate(state, stage, code, reason, report=None, **update):
    """End the thread and record where `retry` continues it (CONTINUE[stage]).

    `code` is the cause as a closed word for the log; `reason` is free text, only for the state.
    `report` is what the stage last handed on: its score and survivors go to the log.
    """
    node, used = CONTINUE[stage]
    facts = {}
    if stage == "qa_mutation":
        facts = {"score": round(report["mutation_score"], 2),
                 "survivors": len(report["survivors"])}
    note("escalated", node=stage, reason=code, attempts=state.get("attempts", {}).get(stage, 0),
         **facts)
    attempts = dict(state.get("attempts", {}))
    if used is not None:
        attempts[stage] = used
    return Command(goto=END, update={**update, "attempts": attempts, "status": "escalated",
                                     "reason": reason, "resume_at": node})


def replay_command(state, profile=None):
    """The step that continues an escalated or paused thread at the node it recorded. `profile`
    (a RunProfile.to_dict()) replaces the saved run profile: the human's explicit switch."""
    return Command(goto=state["resume_at"],
                   update={"status": "running", "reason": None, "resume_at": None,
                           **({"profile": profile} if profile else {})})


def attempt(state, stage, report=None, **update):
    """Start a new attempt of `stage` with a clean context, or escalate after LIMIT."""
    attempts = dict(state["attempts"])
    if attempts.get(stage, 0) >= LIMIT:
        return escalate(state, stage, "attempts_exhausted", f"{stage}: {LIMIT} attempts exhausted",
                        report, **update)
    attempts[stage] = attempts.get(stage, 0) + 1
    return Command(goto=stage, update={**update, "attempts": attempts, "report": report,
                                       "comment": None})


def add_usage(detail, stage, provider, model, usage):
    """`detail` with the call added to the stage's entry of this provider and model."""
    detail = {key: [dict(item) for item in items] for key, items in (detail or {}).items()}
    entries = detail.setdefault(stage, [])
    match = next((e for e in entries if (e["provider"], e["model"]) == (provider, model)), None)
    if match is None:
        entries.append({"provider": provider, "model": model, "input_tokens": usage.input_tokens,
                        "output_tokens": usage.output_tokens})
        return detail
    for key, value in (("input_tokens", usage.input_tokens),
                       ("output_tokens", usage.output_tokens)):
        match[key] = None if None in (match[key], value) else match[key] + value
    return detail


def survivors_of(state):
    return (state.get("report") or {}).get("survivors") or []


def build_graph(ports, checkpointer, clock=lambda: datetime.now(UTC)):
    # optional: ports that never change the profile need no such method
    applied_profile = getattr(ports, "applied_profile", lambda: None)

    def agent(state, role, stage, context):
        """Run a role and check its reply; a bad reply fails the node (CLI: retry)."""
        reply_format = replies.instructions(role, stage, state["feature"])
        if counter := ATTEMPT_OF.get((role, stage)):
            seen = {"survivors_seen": len((state.get("report") or {}).get("survivors") or [])}
            note("agent_attempt", role=role, stage=stage,
                 attempt=state.get("attempts", {}).get(counter, 0),
                 **(seen if counter == "qa_mutation" else {}))
        result = ports.run_agent(role, stage, {"project": state["project"], **context,
                                                 "comment": state.get("comment"),
                                                 "reply_format": reply_format})
        names = [s["name"] for s in survivors_of(state)
                 if s["name"] not in state.get("equivalent", [])]
        paths = replies.check(role, stage, result.output, state["feature"], names,
                              rejected=state.get("rejected", []))
        invalid = ports.invalid_files(state["project"], paths)
        if invalid:
            raise replies.ReplyError(role, stage, f"not a file in the project: {invalid}",
                                     result.output)
        usage = dict(state.get("usage") or {})
        usage[stage] = usage.get(stage, 0) + result.tokens
        profile = applied_profile() or state.get("profile") or {}  # of this call
        model = (profile.get("roles", {}).get(role) or {}).get("model")
        return result.output, {"usage": usage,
                               "usage_detail": add_usage(state.get("usage_detail"), stage,
                                                         profile.get("provider"), model,
                                                         result.usage),
                               "comment": None, "summary": result.output,
                               "paths": None}

    def tree_before(state):
        """The baseline of stray_paths. A thread saved by older code has none, so take it now."""
        before = state.get("baseline")
        return ports.snapshot(state["project"]) if before is None else before

    def stray_paths(state, before, allowed=lambda path: False):
        """What a stage without a path check before a gate (PO, Reviewer) changed."""
        after = ports.snapshot(state["project"])
        return sorted(p for p in before.keys() | after.keys()
                      if before.get(p, "") != after.get(p, "") and not allowed(p))

    def po_paths(state):
        spec = replies.SPEC_PATH.format(feature=state["feature"])
        return lambda path: path == spec or bool(replies.TASK_PATH.fullmatch(path))

    def task_context(state):
        return {"spec_path": state["spec_path"], "task": state["current"],
                "report": state.get("report")}

    @declare("project")
    def check_branch(state):
        """A project off its default branch: ask which base the task branches start from."""
        current = ports.off_default_branch(state["project"])
        if current is None:
            return Command(goto="snapshot_po_spec")
        return Command(goto="gate_base", update={"base": current})

    @declare("base", takes=("answer",))
    def gate_base(state):
        payload = {"gate": "base", "task": None, "takes": list(gate_base.takes),
                   "choices": list(BASE_CHOICES), "question": BASE_QUESTION}
        if state.get("base_error"):  # kept in state: the node replays from the top on resume
            payload["error"] = state["base_error"]
        reply = interrupt(payload)
        if word(reply) not in gate_base.takes or reply["answer"] not in BASE_CHOICES:
            return Command(goto="gate_base")  # ask again; raising here would wedge the thread
        if reply["answer"] == "base":
            return Command(goto="snapshot_po_spec", update={"base_error": None})
        try:
            ports.switch_to_default(state["project"])
        except BranchSwitchError:  # git's own text stays out of the payload
            return Command(goto="gate_base", update={"base_error": SWITCH_REFUSED})
        return Command(goto="snapshot_po_spec", update={"base": None, "base_error": None})

    @declare("project", "feature", "request")
    def po_spec(state):
        before = tree_before(state)
        out, update = agent(state, "po", "spec",
                            {"request": state["request"], "answers": state.get("answers", [])})
        if bad := stray_paths(state, before, po_paths(state)):
            return escalate(state, "po_spec", "forbidden_files",
                            f"po changed other files: {bad}", **update)
        if out.get("questions"):
            if len(state.get("answers", [])) >= MAX_QUESTION_ROUNDS:
                return escalate(state, "po_spec", "questions_limit", f"po_spec: still asking "
                                f"after {MAX_QUESTION_ROUNDS} rounds of questions", **update)
            return Command(goto="questions", update={**update, "questions": out["questions"]})
        return Command(goto="gate_spec", update={**update, "spec_path": out["spec_path"]})

    @declare("questions", takes=("answer",))
    def questions(state):
        reply = interrupt({"gate": "questions", "task": None, "questions": state["questions"],
                           "takes": list(questions.takes)})
        if word(reply) not in questions.takes:
            return Command(goto="questions")  # ask again; raising here would wedge the thread
        answer = {"questions": state["questions"], "answer": reply["answer"]}
        answers = [*state.get("answers", []), answer]
        return Command(goto="snapshot_po_spec", update={"answers": answers})

    @declare("project", "feature", "spec_path")
    def po_tasks(state):
        before = tree_before(state)
        out, update = agent(state, "po", "tasks", {"spec_path": state["spec_path"]})
        if bad := stray_paths(state, before, po_paths(state)):
            return escalate(state, "po_tasks", "forbidden_files",
                            f"po changed other files: {bad}", **update)
        return Command(goto="gate_tasks", update={**update, "tasks": out["tasks"], "merged": []})

    @declare("project", "feature", "spec_path", "tasks", "merged")
    def next_task(state):
        merged = state["merged"]
        left = sorted((t for t in state["tasks"] if t["id"] not in merged), key=lambda t: t["id"])
        if not left:
            return Command(goto="acceptance", update={"current": None})
        ready = [t for t in left if all(b in merged for b in t.get("blocked_by", []))]
        if not ready:
            return escalate(state, "next_task", "no_task_ready",
                            f"no task is ready: {[t['id'] for t in left]} are blocked")
        task = ready[0]
        branch = f"factory/{state['feature']}-{task['id']}"
        ports.start_branch(state["project"], branch, base=state.get("base"))
        committed = state.get("committed", [])
        docs = [p for p in [state["spec_path"], *(t["path"] for t in state["tasks"])]
                if p not in committed]
        if docs:
            ports.commit(state["project"], f"{state['feature']}: spec and tasks", docs)
        return attempt({"attempts": {}}, "qa_tests", current=task, branch=branch,
                       already_green=False, docs_on_branch=bool(docs),
                       committed=[*committed, *docs], sources=[], claims=None,
                       equivalent=[], equivalent_mutants=[], rejected=[], reject_comment=None)

    @declare("project", "feature", "spec_path", "current", "attempts")
    def qa_tests(state):
        _, update = agent(state, "qa", "tests", task_context(state))
        ok, report = ports.check_new_tests_fail(state["project"], state["current"])
        if ok:
            return Command(goto="check_tests",
                           update={**update, "summary": report, "already_green": False})
        green = (report.get("failed") == 0 and "error" not in report
                 and not report.get("hooks", {}).get("failed"))
        if not green:
            return attempt(state, "qa_tests", report, **update)
        if not ports.changed_paths(state["project"]):  # QA wrote nothing: an earlier task built it
            if state.get("docs_on_branch"):  # the docs commit makes the branch no skip
                return attempt(state, "qa_tests", report, **update)
            note("task_skipped", reason="no_new_tests")
            task = state["current"]["id"]
            return Command(goto="next_task", update={
                **update, "merged": [*state.get("merged", []), task],
                "skipped": [*state.get("skipped", []), task]})
        text = ("The new tests were already green before any code: all "
                f"{report.get('passed', 0)} passed. "
                "accept commits them and skips the Developer; rework asks QA for tests that fail.")
        return Command(goto="check_tests", update={
            **update, "summary": {**report, "already_green": text},
            "already_green": True, "code_report": report,
            "code_report_task": state["current"]["id"]})

    @declare("project", "feature", "spec_path", "current", "attempts")
    def developer(state):
        out, update = agent(state, "developer", "code", task_context(state))
        update = {**update, "already_green": False, "claims": None, "equivalent": [],
                  "equivalent_mutants": [], "rejected": [],
                  "reject_comment": None}  # approvals are for the old code
        for key in ("dispute", "dependency"):
            if out.get(key):
                return escalate(state, "developer", f"developer_{key}",
                                f"developer {key}: {out[key]}", **update)
        if out.get("violations"):
            return attempt(state, "developer", {"violations": out["violations"]}, **update)
        ok, report = ports.verify_code(state["project"], state["current"], "developer")
        if not ok:
            return attempt(state, "developer", report, **update)
        return Command(goto="check_code",
                       update={**update, "summary": report, "code_report": report,
                               "code_report_task": state["current"]["id"]})

    @declare("project", "current", "attempts")
    def mutation(state):
        task = {**state["current"], "sources": state.get("sources", []),
                "equivalent": state.get("equivalent", []),
                "attempt": state["attempts"].get("qa_mutation", 0)}
        score = ports.mutation_score(state["project"], task)
        # An approval the port did not honour (the 30% rule) is no approval: drop it.
        honoured = set(ports.honoured_equivalents(state["project"], task))
        kept = [name for name in task["equivalent"] if name in honoured]
        update = {}
        if len(kept) != len(task["equivalent"]):
            note("equivalent_dishonoured", count=len(task["equivalent"]) - len(kept))
            update = {"equivalent": kept, "equivalent_mutants": [
                item for item in state.get("equivalent_mutants", []) if item["id"] in kept]}
        gap = ports.mutation_gap(state["project"], task)
        if gap:  # changed code no mutant covered: the score says nothing, no attempt is spent
            return Command(goto="gate_mutation_gap", update={**update, "summary": gap})
        if score >= MUTATION_MIN:
            return Command(goto="snapshot_reviewer", update={**update, "mutation_score": score})
        survivors = ports.surviving_mutants(state["project"], task)  # for QA only
        return attempt(state, "qa_mutation", {"mutation_score": score, "survivors": survivors},
                       **update)

    @declare("project", "feature", "spec_path", "current")
    def qa_mutation(state):
        asked = {**state, "comment": state.get("reject_comment") or state.get("comment")}
        out, update = agent(asked, "qa", "mutation", task_context(state))
        fragments = {s["name"]: s["fragment"] for s in survivors_of(state)}
        claims = [{**claim, "fragment": fragments[claim["id"]]} for claim in out["equivalent"]]
        ok, report = ports.verify_code(state["project"], state["current"], "qa_mutation")
        return Command(goto="check_mutation_tests", update={
            **update, "summary": report, "code_report": report,
            "code_report_task": state["current"]["id"], "claims": claims,
            "reject_comment": None,
            "next": "mutation" if ok else "developer"})

    def after_mutation_tests(state):
        if state["next"] == "mutation":
            return Command(goto="gate_equivalent" if state.get("claims") else "mutation")
        return attempt(state, "developer", state["summary"])

    @declare("current", "claims", takes=("accept", "reject"))
    def gate_equivalent(state):
        """The human approves QA's claims of equivalent mutants. A rejected claim stays a
        survivor, so the next mutation run counts it and a low score costs a QA attempt."""
        claimed = [claim["id"] for claim in state["claims"]]
        reply = interrupt({"gate": "equivalent", "task": state["current"]["id"],
                           "takes": list(gate_equivalent.takes), "claims": state["claims"]})
        if not isinstance(reply, dict):
            return Command(goto="gate_equivalent")  # nothing to read: wait again, never raise
        ids = reply.get("ids", claimed)
        if word(reply) not in gate_equivalent.takes or (
                reply["decision"] == "accept"
                and not (isinstance(ids, list) and ids and all(i in claimed for i in ids)
                         and len(set(ids)) == len(ids))):
            return Command(goto="gate_equivalent")  # unknown reply: wait again, never raise
        approved = ids if reply["decision"] == "accept" else []
        if approved:
            note("equivalent_approved", count=len(approved))
        found = [{"id": c["id"], "reason": c["reason"]} for c in state["claims"]
                 if c["id"] in approved]
        return Command(goto="mutation", update={
            "claims": None, "equivalent": sorted({*state.get("equivalent", []), *approved}),
            "equivalent_mutants": sorted([*state.get("equivalent_mutants", []), *found],
                                         key=lambda item: item["id"]),
            "rejected": [*state.get("rejected", []), *(i for i in claimed if i not in approved)],
            "reject_comment": reply.get("comment") if reply["decision"] == "reject" else None})

    @declare("project", "feature", "spec_path", "current", "branch", "attempts")
    def reviewer(state):
        report = state.get("code_report")
        if state.get("code_report_task") != state["current"]["id"]:
            # Older checkpoints cannot identify which task produced their saved evidence.
            report = ports.acceptance_report(state["project"])
            if report.get("failed") or "error" in report:
                return attempt(state, "developer", report)
        before = tree_before(state)
        context = {**task_context(state), "report": report,
                   "mutation_score": state.get("mutation_score"),
                   "equivalent_mutants": state.get("equivalent_mutants", []),
                   **ports.branch_diff(state["project"], state["branch"],
                                         base=state.get("base"))}
        out, update = agent(state, "reviewer", "review", context)
        if bad := stray_paths(state, before):
            return escalate(state, "reviewer", "forbidden_files",
                            f"reviewer changed files: {bad}", **update)
        update = {**update, "code_report": report, "code_report_task": state["current"]["id"],
                  "reviews": [*state.get("reviews", []), out]}
        if out.get("blocking"):
            return attempt(state, "developer", {"blocking": out["blocking"]}, **update)
        return Command(goto="gate_review", update=update)

    @declare("project", "branch", "current")
    def open_pr(state):
        task = {**state["current"], "reviews": state.get("reviews") or []}
        if state.get("equivalent_mutants"):
            task = {**task, "equivalent_mutants": state["equivalent_mutants"]}
        url = ports.open_pr(state["project"], state["branch"], task, base=state.get("base"))
        return Command(goto="wait_merge", update={"pr": url, "reviews": []})

    @declare("project", "branch", "current", "pr", "merged", "attempts",
             takes=("accept", "rework"))
    def wait_merge(state):
        task_id = state["current"]["id"]
        reply = interrupt({"gate": "merge", "task": task_id, "pr": state["pr"],
                           "takes": list(wait_merge.takes)})
        if word(reply) not in wait_merge.takes:
            return Command(goto="wait_merge")
        status = ports.pr_status(state["project"], state["branch"])
        ci_report = {"ci": "red", "pr": state["pr"]} if status == "ci_red" else None
        if reply["decision"] == "rework" and status in ("open", "ci_red"):
            ports.switch_branch(state["project"], state["branch"])
            return Command(goto="developer", update={"report": ci_report,
                                                     "comment": reply.get("comment", "")})
        if status == "merged":
            return Command(goto="next_task", update={"merged": [*state["merged"], task_id]})
        if status == "ci_red":
            return attempt(state, "developer", ci_report)
        if status == "closed":
            return escalate(state, "wait_merge", "pr_closed",
                            f"PR closed without merge: {state['pr']}")
        return Command(goto="wait_merge")

    def defect_tasks(state, summary):
        last = max((int(t["id"]) for t in state["tasks"]), default=0)
        new = [{**d, "id": f"{last + i:03d}"}
               for i, d in enumerate(summary.get("defects") or [], 1)]
        if any(t["id"] != replies.TASK_PATH.fullmatch(t["path"])[1] for t in new):
            raise replies.ReplyError("qa", "acceptance",
                                     "number defect files consecutively after the highest task id",
                                     summary)
        return new

    @declare("project", "feature", "spec_path", "tasks")
    def acceptance(state):
        report = ports.acceptance_report(state["project"])
        out, update = agent(state, "qa", "acceptance",
                            {"spec_path": state["spec_path"], "tasks": state["tasks"],
                             "report": report})
        defect_tasks(state, out)
        return Command(goto="gate_acceptance", update=update)

    def after_acceptance(state):
        try:
            new = defect_tasks(state, state["summary"])
        except replies.ReplyError as exc:
            return Command(goto="acceptance", update={"comment": str(exc)})
        if not new:
            return Command(goto=END, update={"status": "done"})
        return Command(goto="next_task", update={"tasks": [*state["tasks"], *new]})

    def checker(stage, allowed, retry):
        """Before the gate: the stage may change all changed paths, and changed something."""
        @declare("project", "attempts")
        def node(state):
            paths = ports.changed_paths(state["project"])
            bad = [p for p in paths if not allowed(p)]
            if retry == "qa_mutation":
                note("mutation_check",
                     outcome="forbidden_paths" if bad else "ok" if paths else "nothing_written",
                     paths=len(paths), attempt=state["attempts"].get(retry, 0), wrote=len(paths))
            if (retry == "qa_mutation" and not paths and state.get("claims")
                    and state["next"] == "mutation"):
                return Command(goto="gate_equivalent")  # claims need no file: no attempt is spent
            if bad or not paths:
                report = {"offending_paths": bad} if paths else {
                    "offending_paths": [], "error": "nothing was written"}
                if retry == "qa_mutation":  # QA sees the survivors only through the report
                    old = state.get("report") or {}
                    report = {**{k: old[k] for k in ("mutation_score", "survivors") if k in old},
                              **report}
                return attempt(state, retry, report)
            return Command(goto=f"gate_{stage}", update={"paths": paths})
        return node

    def snapshotter(stage):
        """Its own node, so that a retry of `stage` compares with the tree before attempt one."""
        @declare("project")
        def node(state):
            return Command(goto=stage, update={"baseline": ports.snapshot(state["project"])})
        return node

    def committer(message, then, *needs):
        """After the gate accept: commit exactly the checked paths, once. `needs`: what `then`
        reads."""
        @declare("project", "current", "paths", *needs)
        def node(state):
            ports.commit(state["project"], f"{state['current']['id']}: {message}", state["paths"])
            return then(state)
        return node

    def gate(stage, rework_to, accept, *needs):
        """`needs`: what `accept` reads."""
        @declare(*needs, takes=("accept", "rework"))
        def node(state):
            task = (state.get("current") or {}).get("id")
            reply = interrupt({"gate": stage, "task": task, "branch": state.get("branch"),
                               "paths": state.get("paths"), "summary": state.get("summary"),
                               "takes": list(node.takes)})
            if word(reply) not in node.takes:
                return Command(goto=f"gate_{stage}")  # unknown reply: wait again, never raise
            if reply["decision"] == "rework":
                return Command(goto=rework_to, update={"comment": reply.get("comment", "")})
            return accept(state)
        return node

    builder = StateGraph(State)
    gates = set()  # the nodes that wait for a human: those that declare the replies they take

    def timed(name, command):
        """`command` with the time of the change, in the same checkpoint as the node's result,
        and with the profile applied since the run started, which the state does not have yet.
        A node that only asks or polls again changes nothing."""
        if command.goto == name and not command.update:
            return command
        at = clock().isoformat(timespec="microseconds")
        update = {**(command.update or {}), "updated_at": at}
        if profile := applied_profile():
            update["profile"] = profile
        return replace(command, update=update)

    def pausing(name, node):
        """A provider limit or outage ends the thread at this node: the human waits or switches
        (`retry`). Only the category is kept, never the client's text. No attempt is spent."""
        @functools.wraps(node)
        def paused(state):
            try:
                command = node(state)
            except AgentError as exc:
                if exc.category not in PAUSING:
                    raise
                command = Command(goto=END, update={
                    "status": WAITING_PROVIDER, "reason": f"provider {exc.category}",
                    "pause_category": exc.category.value, "resume_at": name})
            return timed(name, command)
        return paused

    def add(name, node):
        node.__name__ = name  # a StateError names the stage as the graph does
        if getattr(node, "takes", None):
            gates.add(name)
        builder.add_node(name, pausing(name, node))

    for node in (check_branch, gate_base, po_spec, questions, po_tasks, next_task, qa_tests,
                 developer, mutation, qa_mutation, gate_equivalent, reviewer, open_pr, wait_merge,
                 acceptance):
        add(node.__name__, node)
    for stage in ("po_spec", "po_tasks", "reviewer"):
        add(f"snapshot_{stage}", snapshotter(stage))
    # Gates only route. The path check runs before the gate, the commit once per accept.
    add("check_tests", checker("tests", functools.partial(stage_allows, "qa_tests"), "qa_tests"))
    add("check_code", checker("code", functools.partial(stage_allows, "developer"), "developer"))
    add("check_mutation_tests",
        checker("mutation_tests", functools.partial(stage_allows, "qa_mutation"), "qa_mutation"))
    add("commit_tests", committer(
        "tests", lambda s: Command(goto="mutation") if s.get("already_green")
        else attempt(s, "developer"), "attempts"))
    add("commit_code", committer("code", lambda s: Command(
        goto="mutation", update={"sources": sorted({*s.get("sources", []), *s["paths"]})})))
    add("commit_mutation_tests", committer("mutation tests", after_mutation_tests,
                                           "attempts", "next", "summary"))
    role_gates = {
        "spec": ("snapshot_po_spec", "snapshot_po_tasks"),
        "tasks": ("snapshot_po_tasks", "next_task"),
        "tests": ("qa_tests", "commit_tests"),
        "code": ("developer", "commit_code"),
        "mutation_tests": ("qa_mutation", "commit_mutation_tests"),
        "mutation_gap": ("developer", lambda s: Command(
            goto="snapshot_reviewer", update={"mutation_score": None})),
        "review": ("snapshot_reviewer", "gate_push"),
        "push": ("developer", "open_pr"),
        "acceptance": ("acceptance", after_acceptance, "summary", "tasks"),
    }
    for stage, (rework_to, accept, *needs) in role_gates.items():
        then = accept if callable(accept) else (lambda s, goto=accept: Command(goto=goto))
        add(f"gate_{stage}", gate(stage, rework_to, then, *needs))
    builder.add_edge(START, "check_branch")
    graph = builder.compile(checkpointer=checkpointer)
    graph.gates = frozenset(gates)
    return graph
