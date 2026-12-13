"""Stateful property test of the command line: a thread takes only the actions its state allows."""
import io
import json
import re
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)
from test_orchestrator_graph import FakePorts, asks, reply

from orchestrator import __main__ as cli

# The model, restated from design §3, §5, §8 and factory-workflow §1, §2, §4 on purpose: not read
# from the code under test. Where the documents are silent it records what the CLI does now: gate
# names, refusal texts of `resume` and `retry`, a PR still open leaving the merge gate waiting,
# and `retry` refused on a waiting or done thread.
# Attempt limits are modelled but not verified here: test_orchestrator_graph.py does that.
STAGE = ("accept", "rework")
TAKES = {"spec": STAGE, "questions": ("answer",), "tasks": STAGE, "tests": STAGE, "code": STAGE,
         "mutation_tests": STAGE, "review": STAGE, "push": STAGE, "merge": STAGE,
         "acceptance": STAGE}
FINISHED = ("done", "escalated")
FORMS = {"accept": "accept", "rework": "rework [comment]", "answer": 'answer "<text>"'}
OPERATIONS = ("snapshot", "run_agent", "invalid_files", "check_new_tests_fail", "verify_code",
              "mutation_score", "surviving_mutants", "start_branch", "changed_paths",
              "branch_diff", "commit", "open_pr", "pr_status", "switch_branch")


@dataclass(frozen=True)
class World:
    """What the agents and tools answer during one command."""
    asks: bool = False  # the PO has questions
    red: bool = True  # new tests fail before the code
    green: bool = True  # the code passes the tests
    strong: bool = True  # mutation score reaches 80%
    pr: str = "merged"


@dataclass(frozen=True)
class Model:
    gate: str  # a key of TAKES, or one of FINISHED
    developer: int = 0  # attempts used, 3 at most
    qa_mutation: int = 0
    after_mutation: str = ""  # where accepted mutation tests lead


def po_spec(model, world):
    return replace(model, gate="questions" if world.asks else "spec")


def qa_tests(model, world):
    return replace(model, gate="tests" if world.red else "escalated")


def developer(model, world):
    # A run that is never green spends every attempt left, then goes to the human.
    return replace(model, gate="code" if world.green else "escalated")


def developer_again(model, world):
    if model.developer == 3:
        return replace(model, gate="escalated")
    return developer(replace(model, developer=model.developer + 1), world)


def qa_mutation(model, world):
    return replace(model, gate="mutation_tests",
                   after_mutation="mutation" if world.green else "developer")


def mutation(model, world):
    if world.strong:
        return replace(model, gate="review")
    if model.qa_mutation == 3:
        return replace(model, gate="escalated")
    return qa_mutation(replace(model, qa_mutation=model.qa_mutation + 1), world)


def merge_check(model, world):
    if world.pr == "merged":  # the only task: next comes the feature acceptance
        return replace(model, gate="acceptance")
    if world.pr == "ci_red":
        return developer_again(model, world)
    return replace(model, gate="escalated" if world.pr == "closed" else "merge")


def after_reply(model, word, world):
    """The state after a reply that the gate takes."""
    gate = model.gate
    if gate == "questions":
        return po_spec(model, world)
    if gate == "merge":
        # Rework on a PR not yet merged or closed: the Developer, no attempt spent.
        if word == "rework" and world.pr in ("open", "ci_red"):
            return developer(model, world)
        return merge_check(model, world)
    if word == "rework":  # the same stage; the push gate sends it to the Developer
        stage = {"spec": po_spec, "tests": qa_tests, "code": developer, "push": developer,
                 "mutation_tests": qa_mutation}.get(gate)
        return stage(model, world) if stage else model
    if gate == "tests":
        return developer(replace(model, developer=1), world)
    if gate == "code":
        return mutation(model, world)
    if gate == "mutation_tests":
        if model.after_mutation == "mutation":
            return mutation(model, world)
        return developer_again(model, world)
    if gate == "tasks":
        return qa_tests(model, world)
    return replace(model, gate={"spec": "tasks", "review": "push", "push": "merge",
                                "acceptance": "done"}[gate])


class Boom(Exception):
    pass


class WorldPorts(FakePorts):
    """FakePorts that answers from a World and can raise at the n-th operation of a command."""

    def __init__(self):
        super().__init__()
        self.world, self.fail_at, self.fired = World(), None, None
        for name in OPERATIONS:
            setattr(self, name, self._failing(name, getattr(self, name)))

    def _failing(self, name, operation):
        def call(*args, **kwargs):
            if self.fail_at is not None:
                if self.fail_at == 0:
                    self.fail_at, self.fired = None, name
                    self.calls.append(f"boom {name}")
                    raise Boom(name)
                self.fail_at -= 1
            return operation(*args, **kwargs)
        return call

    def run_agent(self, role, stage, context):
        result = super().run_agent(role, stage, context)
        if (role, stage) == ("po", "spec"):
            result.output = asks("DB?") if self.world.asks else reply("po", "spec")
        return result

    def check_new_tests_fail(self, project, task):
        self.calls.append("check")
        # not red because of an error: a clean green run is no longer a spent attempt
        return self.world.red, {"failed": 1} if self.world.red else {"failed": 0, "error": "x"}

    def verify_code(self, project, task, stage):
        self.calls.append("verify")
        return self.world.green, {"passed": int(self.world.green)}

    def mutation_score(self, project, task):
        self.calls.append("mutation")
        return 0.9 if self.world.strong else 0.5

    def pr_status(self, project, branch):
        self.calls.append("pr_status")
        return self.world.pr


@dataclass
class Thread:
    ports: WorldPorts
    model: Model
    # (model, world) a retry leads to, if the last step failed.
    pending: tuple = None
    # The merge gate's own step failed: the gate still waits, so `resume` works as well as `retry`.
    at_gate: bool = False


# Mostly the happy answer, so that examples get deep into the flow.
mostly = st.sampled_from([True] * 7 + [False])
worlds = st.builds(World, asks=st.sampled_from([False, False, True]), red=mostly, green=mostly,
                   strong=st.sampled_from([True, True, False]),
                   pr=st.sampled_from(["merged"] * 4 + ["open", "ci_red", "closed"]))
failures = st.sampled_from([None] * 24 + [0, 0, 0, 1, 2, 3, 4])
words = st.sampled_from(["accept", "rework", "answer"])


class FactoryMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        # pytest's fixtures are shared by all examples, so each makes its own directory.
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = pytest.MonkeyPatch()
        self.patch.setenv("FACTORY_RUNS_DIR", str(Path(self.tmp.name) / "runs"))
        self.patch.setenv("FACTORY_LOGS_DIR", str(Path(self.tmp.name) / "logs"))
        self.threads = {}

    def teardown(self):
        self.patch.undo()
        self.tmp.cleanup()

    def cli(self, ports, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = cli.main(list(argv), ports=ports)
            except Boom:
                code = "failed"
        return code, out.getvalue(), err.getvalue()

    def saved(self, name):
        """The persisted state of a thread."""
        with cli.open_graph(FakePorts()) as graph:
            snapshot = graph.get_state({"configurable": {"thread_id": name}})
        return (snapshot.values, snapshot.next, snapshot.interrupts,
                [task.error for task in snapshot.tasks], snapshot.config)

    def ports_of(self, name):
        return self.threads[name].ports if name in self.threads else WorldPorts()

    def check_status(self, name):
        thread = self.threads.get(name)
        if thread is None:
            self.refused(name, f"thread {name}: not found", "status", name)
            return
        ports = thread.ports
        calls = list(ports.calls)
        code, out, err = self.cli(ports, "status", name)
        assert (code, err) == (0, "")
        shown = json.loads(out)
        gate = (shown["interrupt"] or {}).get("gate")
        if thread.pending and not thread.at_gate:
            assert (shown["status"], gate) == ("running", None)
        elif thread.model.gate in FINISHED:
            assert (shown["status"], gate) == (thread.model.gate, None)
            assert bool(shown["reason"]) == (thread.model.gate == "escalated")
        else:
            assert (shown["status"], gate) == ("running", thread.model.gate)
        assert ports.calls == calls

    def refused(self, name, message, *argv):
        ports = self.ports_of(name)
        before, calls = self.saved(name), list(ports.calls)
        assert self.cli(ports, *argv) == (2, "", message + "\n")
        assert ports.calls == calls
        assert self.saved(name) == before

    def run(self, thread, world, fail_at, *argv):
        """A command the state allows. Returns the operation that failed, if any, and output."""
        ports = thread.ports
        ports.world, ports.fail_at, ports.fired = world, fail_at, None
        code, out, err = self.cli(ports, *argv)
        ports.fail_at = None
        if ports.fired:
            assert code == "failed", (argv, code, err)
            assert "python -m orchestrator retry" in err
        else:
            assert (code, err) == (0, ""), (argv, code, err)
        return ports.fired, out + err

    def settle(self, name, failed, model, world):
        """Move the model after a command that ran, and compare it with `status`."""
        thread = self.threads[name]
        if failed:
            thread.pending = (model, world)
            thread.at_gate = failed in ("pr_status", "switch_branch")
        else:
            thread.model, thread.pending, thread.at_gate = model, None, False
        self.check_status(name)

    def pick(self, data):
        return data.draw(st.sampled_from([*self.threads, "unknown"]), label="thread")

    @initialize(world=worlds, fail_at=failures)
    def first(self, world, fail_at):
        self.begin(world, fail_at)

    @precondition(lambda self: len(self.threads) < 3)
    @rule(world=worlds, fail_at=failures)
    def start(self, world, fail_at):
        self.begin(world, fail_at)

    def begin(self, world, fail_at):
        thread = Thread(WorldPorts(), Model("new"))
        failed, output = self.run(thread, world, fail_at, "start", "/p", "short", "make it")
        name = re.search(r'thread"?:? "?([0-9a-f]{8})', output)[1]
        assert name not in self.threads
        self.threads[name] = thread
        self.settle(name, failed, po_spec(thread.model, world), world)

    def answer(self, name, word, world, fail_at):
        thread = self.threads.get(name)
        argv = ["resume", name, word, *([] if word == "accept" else ["text"])]
        if thread is None or not thread.pending and thread.model.gate in FINISHED:
            self.refused(name, f"thread {name}: nothing to resume (unknown or finished thread)",
                         *argv)
        elif thread.pending and not thread.at_gate:
            self.refused(name, f"thread {name}: nothing waits for a reply, the last step did not "
                         f"finish. Run: python -m orchestrator retry {name}", *argv)
        elif word not in TAKES[thread.model.gate]:
            gate = thread.model.gate
            forms = " | ".join(FORMS[w] for w in TAKES[gate])
            self.refused(name, f"thread {name}: gate {gate} takes only {forms}. Nothing changed.",
                         *argv)
        else:
            # After a failed merge check `retry` repeats the reply and `resume` applies the new
            # one (design §8).
            model = after_reply(thread.model, word, world)
            failed, _ = self.run(thread, world, fail_at, *argv)
            self.settle(name, failed, model, world)

    @rule(data=st.data(), word=words, world=worlds, fail_at=failures)
    def resume_any(self, data, word, world, fail_at):
        self.answer(self.pick(data), word, world, fail_at)

    @rule(data=st.data(), fail_at=failures)
    def retry(self, data, fail_at):
        self.again(self.pick(data), fail_at)

    def again(self, name, fail_at):
        thread = self.threads.get(name)
        if thread and thread.pending:
            model, world = thread.pending
            failed, _ = self.run(thread, world, fail_at, "retry", name)
            self.settle(name, failed, model, world)
        elif thread and thread.model.gate == "escalated":
            return  # `retry` continues it: test_orchestrator_replay.py and the CLI tests cover it
        elif thread is None or thread.model.gate in FINISHED:
            self.refused(name, f"thread {name}: nothing to retry (unknown or finished thread)",
                         "retry", name)
        else:
            self.refused(name, f"thread {name}: nothing failed, it waits for you. Use resume "
                         "(see status)", "retry", name)

    def live(self):
        return [name for name, t in self.threads.items()
                if t.pending or t.model.gate not in FINISHED]

    @precondition(live)
    @rule(data=st.data(), steps=st.integers(1, 8))
    def move_on(self, data, steps):
        """Several allowed actions in a row, so that examples get to the later gates."""
        name = data.draw(st.sampled_from(self.live()), label="thread")
        for _ in range(steps):
            thread = self.threads[name]
            if thread.pending and not thread.at_gate:
                self.again(name, data.draw(failures))
            elif thread.model.gate not in FINISHED:
                takes = TAKES[thread.model.gate]
                last = data.draw(st.sampled_from([False] * 5 + [True]), label="rework")
                self.answer(name, takes[-1] if last else takes[0], data.draw(worlds),
                            data.draw(failures))

    @invariant()
    def every_thread_keeps_the_profile_it_started_with(self):
        for name in self.threads:
            assert self.saved(name)[0]["profile"] == {
                "provider": "claude", "client": "claude", "endpoint": None,
                "restrictions": "e2-v1", "roles": {}}

    @rule(data=st.data())
    def status(self, data):
        name = self.pick(data)
        before = self.saved(name)
        self.check_status(name)
        assert self.saved(name) == before


def test_a_thread_takes_only_the_actions_its_state_allows():
    # derandomize and deadline: as in test_orchestrator_cli_properties.py.
    run_state_machine_as_test(FactoryMachine, settings=settings(
        derandomize=True, deadline=None, max_examples=50, stateful_step_count=30))


# The machine meets rare situations only by chance, so these walk to them with the same checks.


@pytest.fixture
def machine():
    machine = FactoryMachine()
    yield machine
    machine.teardown()


def probe(machine, name):
    """Every action the state of `name` does not allow."""
    thread = machine.threads.get(name)
    waits = thread and (not thread.pending or thread.at_gate)
    for word in FORMS:
        if not (waits and word in TAKES.get(thread.model.gate, ())):
            machine.answer(name, word, World(), None)
    if not (thread and thread.pending):
        machine.again(name, None)


def walk(machine, name, *steps):
    """Probe, then reply, at each step: (word, world). Returns the states passed through."""
    thread = machine.threads[name]
    states = [thread.model.gate]
    for word, world in steps:
        probe(machine, name)
        machine.answer(name, word, world, None)
        states.append(thread.model.gate)
    probe(machine, name)
    return states


def start(machine, world=World(), fail_at=None):
    machine.begin(world, fail_at)
    return list(machine.threads)[-1]


ACCEPT = ("accept", World())
TO_MERGE = [ACCEPT] * 6  # from the spec gate


def test_every_gate_refuses_what_it_does_not_take(machine):
    name = start(machine, World(asks=True))
    states = walk(machine, name, ("answer", World()), *[ACCEPT] * 3,
                  ("accept", World(strong=False)), *[ACCEPT] * 3,
                  ("accept", World(pr="open")), ACCEPT, ACCEPT)
    assert states == ["questions", "spec", "tasks", "tests", "code", "mutation_tests", "review",
                      "push", "merge", "merge", "acceptance", "done"]


def test_escalated_and_unknown_threads_take_nothing(machine):
    name = start(machine)
    states = walk(machine, name, ACCEPT, ("accept", World(red=False)))
    assert states == ["spec", "tasks", "escalated"]
    probe(machine, "unknown")
    machine.check_status("unknown")


def test_a_failed_step_takes_only_retry(machine):
    name = start(machine, fail_at=0)
    assert machine.threads[name].pending
    probe(machine, name)
    machine.again(name, None)
    assert walk(machine, name) == ["spec"]


def test_a_failed_merge_check_takes_accept_and_retry(machine):
    name = start(machine)
    assert walk(machine, name, *TO_MERGE)[-1] == "merge"
    thread = machine.threads[name]
    machine.answer(name, "accept", World(), 0)
    assert thread.at_gate
    probe(machine, name)
    machine.answer(name, "accept", World(pr="open"), None)
    assert (thread.model.gate, thread.pending) == ("merge", None)
    machine.answer(name, "accept", World(), 0)
    machine.again(name, None)
    assert walk(machine, name) == ["acceptance"]


@pytest.mark.parametrize("fail_at", [0, 1])  # reading the PR state, switching the branch
def test_rework_at_merge_returns_to_the_developer_even_after_a_failure(machine, fail_at):
    name = start(machine)
    assert walk(machine, name, *TO_MERGE)[-1] == "merge"
    thread = machine.threads[name]
    machine.answer(name, "rework", World(pr="open"), fail_at)
    assert thread.at_gate
    probe(machine, name)
    machine.answer(name, "rework", World(pr="open"), None)
    assert (thread.model.gate, thread.model.developer) == ("code", 1)
    assert walk(machine, name, *[ACCEPT] * 4)[-1] == "acceptance"


@pytest.mark.parametrize("between", ["resume", "retry"])
def test_the_merge_gate_survives_repeated_failures(machine, between):
    name = start(machine)
    assert walk(machine, name, *TO_MERGE)[-1] == "merge"
    thread = machine.threads[name]
    machine.answer(name, "accept", World(), 0)
    if between == "retry":
        machine.again(name, 0)
    else:
        machine.answer(name, "accept", World(), 0)
    machine.check_status(name)
    assert thread.at_gate
    probe(machine, name)
    machine.answer(name, "accept", World(), 0)
    machine.again(name, None)
    assert walk(machine, name) == ["acceptance"]
