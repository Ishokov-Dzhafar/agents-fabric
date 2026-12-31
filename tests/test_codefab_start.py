"""CF-16, EC-02, EC-08, EC-16: `/start` collects the task and a profile, then creates a run.

Every wizard step is one line read by the console prompt, whose message starts with the step's name:
Project, Feature, Request, Provider, Client, Model, Effort, Start. A saved project is chosen by its
number, a new one by its path; the others by name; `Start` takes `yes` or `no`. The console is
entered through `codefab_main`; its ports are fakes, the catalog and qualification records too.
"""
import sys
from types import SimpleNamespace

import pytest
import test_codefab_entrypoint as entrypoint
from prompt_toolkit import PromptSession
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from test_codefab_history import project_dir, started
from test_codefab_model_options import VERSION, factory, offered, pinned, qualify, refused
from test_codefab_terminal import ENTER, PROMPT, Console
from test_codefab_thread_card import field
from test_orchestrator_graph import FakePorts

from application.ports import SandboxError
from infrastructure import bootstrap
from orchestrator.__main__ import codefab_main

installed_codefab = entrypoint.installed_codefab

ROLES = ("po", "qa", "developer", "reviewer")
STEPS = ("Project", "Feature", "Request", "Provider", "Client", "Model", "Effort", "Start")
REQUEST = "sort invoices by date"
CANCEL = KeyboardInterrupt  # Ctrl+C at a prompt


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch, factory_models):
    """claude-good is qualified, claude-new is not; codex-a is qualified alone and at `high`, its
    `low` is only declared."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kwargs: VERSION)
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # no `codex` process
    factory(factory_models, claude=["claude-good", "claude-new"], codex_models=["codex-a"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "high"]})
    qualify("claude", "claude-good")
    qualify("codex", "codex-a")
    qualify("codex", "codex-a", effort="high")


def policy(project, *providers):
    listed = ", ".join(f'"{name}"' for name in providers)
    (project / "pyproject.toml").write_text(f"[tool.factory.llm]\nproviders = [{listed}]\n")


@pytest.fixture
def project(tmp_path):
    folder = project_dir(tmp_path / "new")
    policy(folder, "claude", "codex")
    return folder


class Ports(FakePorts):
    """Fake ports that note the run profile they were built for and the settings of each call."""

    def __init__(self):
        super().__init__()
        self.profile, self.made, self.broken = None, [], False

    def check_sandbox(self, project):
        super().check_sandbox(project)
        if self.broken:
            raise SandboxError("the test sandbox is unavailable")

    def run_agent(self, role, stage, context):
        self.made.append((f"{role}/{stage}", self.profile.roles.get(role)))
        return super().run_agent(role, stage, context)


def wizard(capsys, monkeypatch, ports, answers, commands=("/start",)):
    """Type the commands into one console and answer each wizard prompt from `answers`, by the
    step its message starts with. An item may be an exception to raise (Ctrl+C) or a function of
    the output so far that returns the line; a step with no answer left is cancelled with Ctrl+C.
    Returns [(prompt, what was printed since the previous one)]."""
    def build(profile=None, *args, **kwargs):
        ports.profile = profile
        return ports

    monkeypatch.setattr(bootstrap, "local_ports", build)
    queues = {step: list(items) for step, items in answers.items()}
    pending, seen = [*commands, "/quit"], []

    def prompt(session, message="", *args, **kwargs):
        seen.append((str(message), capsys.readouterr().out))
        assert len(seen) < 40, f"the wizard does not end: {seen[-3:]}"
        if str(message).startswith("codefab>"):
            return pending.pop(0)
        step = next((name for name in STEPS if str(message).startswith(name)), None)
        assert step, f"unknown wizard prompt: {message!r}"
        item = queues[step].pop(0) if queues.get(step) else CANCEL
        if item is CANCEL:
            raise KeyboardInterrupt
        return item(seen[-1][1]) if callable(item) else item

    with monkeypatch.context() as patch, create_pipe_input() as pipe, create_app_session(
            input=pipe, output=DummyOutput()):
        patch.setattr(PromptSession, "prompt", prompt)
        patch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
        patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        assert codefab_main([]) == 0
    assert not pending, f"the console closed before the last command: {seen}"
    return seen


def claude(project, **changes):
    return {"Project": [str(project)], "Feature": ["short"], "Request": [REQUEST],
            "Provider": ["claude"], "Client": ["claude"], "Model": ["claude-good"],
            "Start": ["yes"]} | changes


def codex(project, **changes):
    return claude(project, **{"Provider": ["codex"], "Client": ["codex"], "Model": ["codex-a"],
                              "Effort": ["high"]} | changes)


def before(seen, step):
    """What was printed just before the first prompt of the step."""
    found = [output for message, output in seen if message.startswith(step)]
    assert found, f"no {step} prompt; prompts: {[message for message, _ in seen]}"
    return found[0]


def printed(seen):
    return "".join(output for _, output in seen)


def nothing_started(ports):
    assert ports.calls == [] and ports.made == []
    assert bootstrap.saved_states() == {}


def test_start_runs_to_the_first_gate_and_shows_the_new_card(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project), commands=("/start", "/status"))

    [(thread, snapshot)] = bootstrap.saved_states().items()
    assert snapshot.interrupts[0].value["gate"] == "spec"
    assert snapshot.values["project"] == str(project)
    assert snapshot.values["feature"] == "short"
    assert snapshot.values["request"] == REQUEST
    assert [call for call, _ in ports.made] == ["po/spec"]
    *_, (_, created), (_, again) = seen  # before the second command, and after it
    for shown in (created, again):  # the new run is shown and stays selected
        assert field(shown, "Thread") == thread
        assert "spec" in field(shown, "Stage")


def test_the_chosen_profile_is_saved_for_every_role_and_used(project, capsys, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "claude-new")  # the wizard's choice wins
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, codex(project))

    [snapshot] = bootstrap.saved_states().values()
    profile = snapshot.values["profile"]
    assert (profile["provider"], profile["client"]) == ("codex", "codex"), printed(seen)
    assert profile["roles"] == {role: {"model": "codex-a", "effort": "high"} for role in ROLES}
    [(_, settings)] = ports.made
    assert (settings.model, settings.effort) == ("codex-a", "high")


def test_a_saved_project_is_chosen_by_its_number(tmp_path, capsys, monkeypatch):
    saved = project_dir(tmp_path / "saved")
    with monkeypatch.context() as patch:  # the CLI's `start` needs a model, the wizard none
        patch.setenv("FACTORY_MODEL", "claude-good")
        first = started(capsys, saved)
    ports = Ports()

    def number(output):
        [line] = [line for line in output.splitlines() if str(saved) in line]
        return line.split()[0]

    seen = wizard(capsys, monkeypatch, ports, claude(saved, Project=[number]))

    states = bootstrap.saved_states()
    assert len(states) == 2, printed(seen)
    assert {state.values["project"] for thread, state in states.items() if thread != first} == {
        str(saved)}


def test_the_choices_say_why_some_cannot_be_chosen(project, capsys, monkeypatch):
    seen = wizard(capsys, monkeypatch, Ports(), codex(project, Start=["no"]))

    models = before(seen, "Model")
    offered(models, "codex-a")
    levels = before(seen, "Effort")
    offered(levels, "high")
    refused(levels, "low", "qualif")


@pytest.mark.parametrize("answers, expected", [
    (codex, {"Provider": "codex", "Client": "codex", "Model": "codex-a", "Effort": "high"}),
    (claude, {"Provider": "claude", "Client": "claude", "Model": "claude-good"}),
])
def test_the_summary_shows_the_choices_before_anything_starts(project, capsys, monkeypatch,
                                                              answers, expected):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, answers(project, Start=[CANCEL]))

    summary = before(seen, "Start")
    assert str(project) in field(summary, "Project")
    assert field(summary, "Feature") == "short"
    assert field(summary, "Request") == REQUEST
    for label, value in expected.items():
        assert value in field(summary, label), summary
    nothing_started(ports)


def test_a_model_without_known_effort_asks_for_none(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project))

    assert not [message for message, _ in seen if message.startswith("Effort")]
    effort = field(before(seen, "Start"), "Effort").lower()
    assert "unknown" in effort or "not supported" in effort, effort
    [(_, settings)] = ports.made
    assert (settings.model, settings.effort) == ("claude-good", None)


@pytest.mark.parametrize("step", STEPS)
def test_ctrl_c_at_any_step_creates_nothing_and_keeps_the_console(project, capsys, monkeypatch,
                                                                  step):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, codex(project, **{step: [CANCEL]}),
                  commands=("/start", "/help"))

    before(seen, step)  # the step was reached
    assert "/quit" in seen[-1][1], "the console does not take commands any more"
    nothing_started(ports)


def test_declining_the_summary_creates_nothing(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project, Start=["no"]))

    before(seen, "Start")
    assert ports.sandbox_checks == []
    nothing_started(ports)


@pytest.mark.parametrize("answers, changes, reason", [
    (claude, {"Model": ["claude-new"]}, "qualif"),
    (codex, {"Effort": ["low"]}, "qualif"),
])
def test_an_unqualified_choice_is_refused_before_any_agent_call(project, capsys, monkeypatch,
                                                                answers, changes, reason):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, answers(project, **changes))

    assert reason in printed(seen).lower()
    nothing_started(ports)


def test_a_provider_the_project_forbids_cannot_be_started(project, capsys, monkeypatch):
    policy(project, "claude")
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, codex(project))

    assert "policy" in printed(seen).lower()
    nothing_started(ports)


@pytest.mark.parametrize("revoke, reason", [
    (lambda project: qualify("claude", "claude-good", passed=False), "qualif"),
    (lambda project: policy(project, "codex"), "policy"),
])
def test_the_checks_run_again_when_the_start_is_confirmed(project, capsys, monkeypatch, revoke,
                                                          reason):
    ports = Ports()

    def confirm(output):
        revoke(project)
        return "yes"

    seen = wizard(capsys, monkeypatch, ports, claude(project, Start=[confirm]))

    assert reason in seen[-1][1].lower(), printed(seen)
    nothing_started(ports)


def test_a_broken_sandbox_refuses_the_start_without_an_agent_call(project, capsys, monkeypatch):
    ports = Ports()
    ports.broken = True

    seen = wizard(capsys, monkeypatch, ports, claude(project), commands=("/start", "/help"))

    assert ports.sandbox_checks == [str(project)], printed(seen)
    assert "the test sandbox is unavailable" in printed(seen)
    assert "/quit" in seen[-1][1]
    nothing_started(ports)


def test_a_feature_that_is_not_a_plain_name_is_not_started(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project, Feature=["../escape"]))

    assert "feature" in printed(seen).lower()
    nothing_started(ports)


@pytest.mark.parametrize("step", ["Project", "Feature", "Request"])
def test_an_empty_answer_does_not_start_a_run(project, capsys, monkeypatch, step):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project, **{step: ["  "]}))

    before(seen, step)  # the step was reached
    nothing_started(ports)


def test_start_in_a_terminal_asks_for_the_project_and_ctrl_c_returns(installed_codefab, tmp_path):
    with Console(installed_codefab, tmp_path) as console:
        console.send(b"/start" + ENTER)
        console.wait(lambda: console.screen.input_line().startswith("Project"),
                     "the project step of the wizard")
        console.send(b"\x03")
        console.wait_for_input(PROMPT)
        console.quit()
    assert bootstrap.saved_states() == {}
