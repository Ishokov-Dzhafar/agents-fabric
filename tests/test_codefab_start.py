"""CF-16, EC-02, EC-08, EC-16: `/start` collects the task and a profile, then creates a run.

Every wizard step is one line read by the console prompt, whose message starts with the step's name:
Project, Feature, Request, Provider, Client, Model, Effort, Start. A saved project is chosen by its
number, a new one by its path; the others by name; `Start` takes `yes` or `no`. The console is
entered through `codefab_main`; its ports are fakes, the catalog and qualification records too.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_codefab_entrypoint as entrypoint
from prompt_toolkit import PromptSession
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from test_codefab_console_review import DRIVER
from test_codefab_history import project_dir, started
from test_codefab_model_options import VERSION, factory, offered, pinned, qualify, refused
from test_codefab_resume import inline_worker
from test_codefab_terminal import ENTER, PROMPT, Console
from test_codefab_thread_card import field
from test_orchestrator_graph import FakePorts

from application.model_options import REVIEWER_ONLY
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
    """claude-good and codex-a are qualified, which covers their every effort; claude-new and
    codex-b are not."""
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kwargs: VERSION)
    monkeypatch.setattr(bootstrap, "codex_catalog", lambda: None)  # no `codex` process
    factory(factory_models, claude=["claude-good", "claude-new"],
            codex_models=["codex-a", "codex-b"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "high"], "codex-b": ["high"]})
    qualify("claude", "claude-good")
    qualify("codex", "codex-a")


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
        inline_worker(patch)
        patch.setattr(PromptSession, "prompt", prompt)
        patch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
        patch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
        assert codefab_main([]) == 0
    assert not pending, f"the console closed before the last command: {seen}"
    return seen


def claude(project, **changes):
    return {"Project": [str(project)], "Feature": ["short"], "Request": [REQUEST],
            "Provider": ["claude"], "Client": ["claude"], "Model": ["claude-good"],
            "Effort": ["high"], "Start": ["yes"]} | changes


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


def test_the_saved_projects_are_numbered_as_by_projects(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("FACTORY_MODEL", "claude-good")
    folders = [project_dir(tmp_path / name) for name in ("one", "two")]
    for folder in folders:
        started(capsys, folder)

    seen = wizard(capsys, monkeypatch, Ports(), {}, commands=("/projects", "/start"))

    def numbered(output):
        return [line for line in output.splitlines() if str(tmp_path) in line]

    listed = numbered(seen[1][1])  # what `/projects` printed
    assert len(listed) == 2, printed(seen)
    assert numbered(before(seen, "Project")) == listed


def test_the_choices_say_why_some_cannot_be_chosen(project, capsys, monkeypatch):
    seen = wizard(capsys, monkeypatch, Ports(), codex(project, Start=["no"]))

    models = before(seen, "Model")
    offered(models, "codex-a")
    refused(models, "codex-b", "qualif")
    levels = before(seen, "Effort")
    offered(levels, "high")
    offered(levels, "low")


@pytest.mark.parametrize("answers, expected", [
    (codex, {"Provider": "codex", "Client": "codex", "Model": "codex-a", "Effort": "high"}),
    (claude, {"Provider": "claude", "Client": "claude", "Model": "claude-good",
              "Effort": "high"}),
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


def test_a_claude_effort_is_asked_saved_and_used(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project, Effort=["max"]))

    levels = before(seen, "Effort")
    for level in ("low", "medium", "high", "xhigh", "max"):
        offered(levels, level)
    [snapshot] = bootstrap.saved_states().values()
    assert snapshot.values["profile"]["roles"] == {
        role: {"model": "claude-good", "effort": "max"} for role in ROLES}
    [(_, settings)] = ports.made
    assert (settings.model, settings.effort) == ("claude-good", "max")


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
    (codex, {"Model": ["codex-b"]}, "qualif"),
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


def test_the_reviewer_only_api_client_is_refused(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project, Client=["api"]))

    assert REVIEWER_ONLY in printed(seen)
    assert not [message for message, _ in seen if message.startswith("Model")]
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


@pytest.fixture
def terminal(installed_codefab, tmp_path):
    """The real console in its own process; an agent call waits for the file `go`."""
    tests = Path(__file__).resolve().parent
    driver = tmp_path / "codefab"
    driver.write_text(DRIVER.format(python=sys.executable, root=str(tests.parent),
                                    tests=str(tests), busy=str(tmp_path / "busy"),
                                    go=str(tmp_path / "go")))
    driver.chmod(0o700)
    with Console(driver, tmp_path) as console:
        yield console


def answer_up_to_effort(console, project):
    console.send(b"/start" + ENTER)
    for step, line in (("Project", str(project)), ("Feature", "short"), ("Request", REQUEST),
                       ("Provider", "claude"), ("Client", "claude"), ("Model", "claude-good"),
                       ("Effort", None)):
        console.wait(lambda: console.screen.input_line().startswith(step), f"the {step} step")
        if line:
            console.send(line.encode() + ENTER)


def test_input_typed_ahead_does_not_confirm_the_start(terminal, project):
    answer_up_to_effort(terminal, project)
    terminal.send(b"high" + ENTER + b"yes" + ENTER)  # before the summary is shown

    terminal.settle()

    assert terminal.screen.input_line().startswith("Start"), "\n".join(terminal.screen.lines())
    terminal.send(b"\x03")
    terminal.wait_for_input(PROMPT)
    terminal.quit()
    assert bootstrap.saved_states() == {}


def test_input_typed_ahead_of_an_early_end_is_not_run_as_a_command(terminal):
    terminal.send(b"/start" + ENTER)
    terminal.wait(lambda: terminal.screen.input_line().startswith("Project"), "the Project step")

    terminal.send(ENTER + b"/help" + ENTER)  # an empty project ends the wizard
    terminal.settle()

    terminal.wait_for_input(PROMPT)
    assert not terminal.rows_describing("/history"), "\n".join(terminal.screen.lines())
    terminal.quit()


def test_a_reply_typed_while_the_new_run_works_does_not_answer_its_first_gate(terminal, project,
                                                                              tmp_path):
    answer_up_to_effort(terminal, project)
    terminal.send(b"high" + ENTER)
    terminal.wait(lambda: terminal.screen.input_line().startswith("Start"), "the Start step")
    terminal.send(b"yes" + ENTER)
    terminal.wait((tmp_path / "busy").exists, "the run working", timeout=15)
    terminal.wait_for_input(PROMPT)

    terminal.send(b"/resume accept")
    terminal.wait_for_input(f"{PROMPT} /resume accept")
    terminal.send(ENTER)  # the card of the first gate does not exist yet
    terminal.wait(lambda: any("still executing" in line for line in terminal.screen.lines()),
                  "a refusal of the typed line")
    (tmp_path / "go").touch()
    terminal.wait(lambda: any(line.startswith("Stage: spec") for line in terminal.screen.lines()),
                  "the card of the new run", timeout=15)
    terminal.settle()

    terminal.wait_for_input(PROMPT)
    terminal.quit()
    [snapshot] = bootstrap.saved_states().values()
    assert snapshot.interrupts[0].value["gate"] == "spec"


def test_home_relative_project_requires_confirmation_before_start(tmp_path, capsys, monkeypatch):
    home, working = tmp_path / "home", tmp_path / "factory"
    project = home / "Documents/projects/notes-backend"
    project.mkdir(parents=True)
    working.mkdir()
    policy(project, "claude")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(working)
    ports = Ports()

    def confirm_home(output):
        assert str(project) in output
        nothing_started(ports)
        return "yes"

    seen = wizard(capsys, monkeypatch, ports,
                  claude(project, Project=["Documents/projects/notes-backend", confirm_home]))

    [snapshot] = bootstrap.saved_states().values()
    assert snapshot.values["project"] == str(project)
    assert str(project) in field(before(seen, "Start"), "Project")


@pytest.mark.parametrize("selection", ["1", "2"])
def test_ambiguous_relative_project_requires_a_choice(tmp_path, capsys, monkeypatch, selection):
    home, working = tmp_path / "home", tmp_path / "factory"
    projects = [working / "project", home / "project"]
    for project in projects:
        project.mkdir(parents=True)
        policy(project, "claude")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(working)
    ports = Ports()

    def choose(output):
        assert all(str(project) in output for project in projects)
        nothing_started(ports)
        return selection

    seen = wizard(capsys, monkeypatch, ports, claude(projects[0], Project=["project", choose]))

    assert sum(message.startswith("Project") for message, _ in seen) == 2
    [snapshot] = bootstrap.saved_states().values()
    assert snapshot.values["project"] == str(projects[int(selection) - 1])


def test_missing_project_can_be_corrected_before_the_other_questions(project, capsys, monkeypatch):
    ports = Ports()
    missing = project.parent / "missing"

    def correct(output):
        assert str(missing) in output and "unavailable" in output
        nothing_started(ports)
        return str(project)

    seen = wizard(capsys, monkeypatch, ports, claude(project, Project=[str(missing), correct]))

    [snapshot] = bootstrap.saved_states().values()
    assert snapshot.values["project"] == str(project)
    assert sum(message.startswith("Project") for message, _ in seen) == 2


@pytest.mark.parametrize("form", ["absolute", "tilde", "relative", "same-directory", "symlink"])
def test_existing_project_path_forms_keep_their_meaning(tmp_path, capsys, monkeypatch, form):
    home, working = tmp_path / "home", tmp_path / "factory"
    home.mkdir()
    working.mkdir()
    project = working / "project"
    project.mkdir()
    if form in {"tilde", "same-directory"}:
        project = home / "project"
        project.mkdir()
    if form == "same-directory":
        working = home
    if form == "symlink":
        (home / "project").symlink_to(project, target_is_directory=True)
    policy(project, "claude")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(working)
    chosen = {"absolute": str(project), "tilde": "~/project"}.get(form, "project")

    seen = wizard(capsys, monkeypatch, Ports(), claude(project, Project=[chosen]))

    [snapshot] = bootstrap.saved_states().values()
    assert snapshot.values["project"] == str(project)
    assert sum(message.startswith("Project") for message, _ in seen) == 1


@pytest.mark.parametrize("mode", ["home", "ambiguous", "missing"])
@pytest.mark.parametrize("selection", ["", "no", CANCEL])
def test_project_selection_cancellation_never_starts(tmp_path, capsys, monkeypatch, mode,
                                                     selection):
    home, working = tmp_path / "home", tmp_path / "factory"
    home.mkdir()
    working.mkdir()
    if mode != "missing":
        (home / "project").mkdir()
    if mode == "ambiguous":
        (working / "project").mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(working)
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, {"Project": ["project", selection]})

    assert sum(message.startswith("Project") for message, _ in seen) >= 2
    assert not any(message.startswith("Feature") for message, _ in seen)
    nothing_started(ports)


def test_home_path_confirmation_does_not_replace_final_confirmation(tmp_path, capsys, monkeypatch):
    home, working = tmp_path / "home", tmp_path / "factory"
    project = home / "project"
    project.mkdir(parents=True)
    working.mkdir()
    policy(project, "claude")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(working)
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports,
                  claude(project, Project=["project", "yes"], Start=["no"]))

    assert str(project) in field(before(seen, "Start"), "Project")
    nothing_started(ports)


def test_start_explains_project_feature_and_request_inputs(project, capsys, monkeypatch):
    policy(project, "claude")
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, claude(project, Start=["no"]))

    prompts = [message for message, _ in seen]
    assert "Project (saved number or path, e.g. ~/Documents/projects/notes-backend): " in prompts
    assert ("Use an absolute path, ~/path, or a path relative to the current directory."
            in before(seen, "Project").splitlines())
    assert "Feature (branch slug, e.g. add-health-endpoint): " in prompts
    assert "Request (desired result, e.g. Add GET /health returning JSON): " in prompts
    assert "Provider (model service, choose claude): " in prompts
    assert "Client (invocation method, claude, api. API is Reviewer-only): " in prompts
    nothing_started(ports)


def test_start_explains_profile_choices_and_final_confirmation(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports, codex(project, Start=["no"]))

    prompts = [message for message, _ in seen]
    assert "Provider (model service, choose claude, codex): " in prompts
    assert "Client (invocation method, codex, api. API is Reviewer-only): " in prompts
    assert "Model (qualified name for this provider/client from the list above): " in prompts
    assert "Effort (reasoning level, choose an available level listed above): " in prompts
    assert "Start (yes launches this run, any other answer cancels): " in prompts
    nothing_started(ports)


def test_start_explains_when_a_provider_has_no_cli_launcher(project, capsys, monkeypatch):
    ports = Ports()

    seen = wizard(capsys, monkeypatch, ports,
                  claude(project, Provider=["unknown"], Client=[CANCEL]))

    assert ("Client (no CLI launcher for this provider. API is Reviewer-only): "
            in [message for message, _ in seen])
    nothing_started(ports)
