"""CF-28: one user's way through the installed `codefab`, on a fake model and offline.

Start, project filter, a finished step, a change of model and effort, a gate, the exit during a
call and the recovery in a new console, all typed into a pseudo-terminal. The console and its
workers are the installed package. A `.pth` file of the test's environment fakes the agent call
and every other port of `LocalPorts` (sandbox check, path snapshots and changes, git, GitHub, test
runs), the client version and the Codex catalog. The real CLI adapters, sandbox and path rules are
not exercised. Admission, call records and the pause are the real ones.
"""
import json
import os
import re
import subprocess
import sysconfig
from pathlib import Path

import test_codefab_background as background
import test_codefab_entrypoint as entrypoint
from test_codefab_history import project_dir, started
from test_codefab_model_options import VERSION, factory, pinned, qualify
from test_codefab_quit import Held as Quitting
from test_codefab_quit import field
from test_codefab_terminal import ENTER, PROMPT, Console

from infrastructure import bootstrap, run_control
from infrastructure.llm import codex

installed_codefab = entrypoint.installed_codefab

# Imported by every process of the installed environment: the console and each worker.
FAKES = """
import json, os, sys, time
from pathlib import Path

if os.environ.get("CODEFAB_FAKES"):
    fakes = json.loads(Path(os.environ["CODEFAB_FAKES"]).read_text())
    sys.path.append(fakes["tests"])
    from test_orchestrator_graph import FakePorts
    from infrastructure import bootstrap
    from infrastructure.llm import codex, config
    from infrastructure.local_ports import LocalPorts

    HERE = Path(fakes["here"])
    config.FACTORY_MODELS = Path(fakes["models"])
    codex.CATALOG_DIR, codex.CATALOGS = Path(fakes["catalog"]), fakes["digests"]
    bootstrap.cli_version = lambda *args, **kwargs: fakes["version"]
    bootstrap.codex_catalog = lambda: None

    class Model:
        def __init__(self, ports, profile):
            self.ports, self.profile = ports, profile

        def run_agent(self, role, stage, context):
            settings = self.profile.roles[role]
            with (HERE / "calls").open("a") as calls:
                calls.write(f"{role}/{stage} {settings.model} {settings.effort}\\n")
            deadline = time.monotonic() + 30  # no process is left waiting for ever
            while ((HERE / "hold").exists() and not (HERE / "release").exists()
                   and time.monotonic() < deadline):
                time.sleep(0.02)
            return self.ports.run_agent(role, stage, context)

    def local_ports(profile=None, *args, **kwargs):
        fake = FakePorts()
        ports = LocalPorts(agent=Model(fake, profile), profile=profile)
        for name in vars(FakePorts):
            if not name.startswith("_") and name != "run_agent":
                setattr(ports, name, getattr(fake, name))
        return ports

    bootstrap.local_ports = local_ports
"""


class Terminal(Quitting):
    """The installed console; the steps of Quitting and Background on its screen."""

    def __init__(self, executable, folder):
        Console.__init__(self, executable, folder)
        self.release = self.go = folder / "release"
        self.log = folder / "calls"

    def answer(self, step, line):
        self.wait(lambda: self.screen.input_line().startswith(step), f"the {step} step",
                  timeout=background.WAIT)
        self.send(line.encode() + ENTER)

    def show(self, line, expected):
        """Run a command and return what it printed."""
        before = len(self.text())
        self.type(line)
        self.send(ENTER)
        self.wait(lambda: expected in self.text()[before:] and self.screen.input_line() == PROMPT,
                  f"{expected!r}, then an empty prompt", timeout=background.WAIT)
        self.settle()
        return self.text()[before:]


def install_fakes(executable, folder, monkeypatch):
    environment = executable.parents[1]
    packages = environment / Path(sysconfig.get_path("purelib")).relative_to(
        sysconfig.get_path("data"))
    (packages / "codefab_fakes.py").write_text(FAKES)
    (packages / "zz_codefab_fakes.pth").write_text("import codefab_fakes\n")
    (folder / "fakes.json").write_text(json.dumps({
        "here": str(folder), "tests": str(Path(__file__).resolve().parent),
        "models": str(folder / "factory-models.toml"), "catalog": str(codex.CATALOG_DIR),
        "digests": codex.CATALOGS, "version": VERSION}))
    monkeypatch.setenv("CODEFAB_FAKES", str(folder / "fakes.json"))
    # a `.pth` that fails is only reported by Python: the console would start without the fakes
    seen = subprocess.run(
        [str(executable.parent / "python"), "-P", "-c",
         "from infrastructure import bootstrap; "
         "print(bootstrap.local_ports.__module__, bootstrap.__file__)"],
        capture_output=True, text=True, check=True, cwd=folder, timeout=30,
        env=os.environ | {"PYTHONPATH": ""}).stdout.split()
    assert seen[0] == "codefab_fakes" and Path(seen[1]).is_relative_to(environment), seen


def shown_profile(card):
    return field(card, "Model"), field(card, "Effort")


def every_role(value):
    return ", ".join(f"{role}={value}" for role in ("po", "qa", "developer", "reviewer"))


def rows(listing):
    """The short thread IDs of a list, by row."""
    return re.findall(r"^\d+  (\w{8})", listing, re.MULTILINE)


def test_the_way_from_a_start_to_a_recovered_run(installed_codefab, tmp_path, monkeypatch,
                                                 capsys, factory_models):
    monkeypatch.setenv("FACTORY_RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.delenv("FACTORY_MODEL", raising=False)
    monkeypatch.delenv("FACTORY_CALLER", raising=False)
    monkeypatch.setattr(bootstrap, "cli_version", lambda client, **kwargs: VERSION)
    factory(factory_models, codex_models=["codex-a", "codex-b"])
    pinned(tmp_path, monkeypatch, **{"codex-a": ["low", "high"], "codex-b": ["low", "high"]})
    qualify("codex", "codex-a", effort="high")
    qualify("codex", "codex-b", effort="high")
    qualify("codex", "codex-b", effort="low")
    project, other = project_dir(tmp_path / "mine"), project_dir(tmp_path / "other")
    (project / "pyproject.toml").write_text('[tool.factory.llm]\nproviders = ["codex"]\n')
    (project / "docs" / "factory" / "short").mkdir(parents=True)  # QA's summary goes here
    install_fakes(installed_codefab, tmp_path, monkeypatch)

    def calls():
        return (tmp_path / "calls").read_text().splitlines()

    with Terminal(installed_codefab, tmp_path) as terminal:
        # start
        terminal.type("/start")
        terminal.send(ENTER)
        for step, line in (("Project", str(project)), ("Feature", "short"),
                           ("Request", "sort invoices"), ("Provider", "codex"),
                           ("Client", "codex"), ("Model", "codex-a"), ("Effort", "high"),
                           ("Start", "yes")):
            terminal.answer(step, line)
        terminal.wait(lambda: terminal.count("Stage:") == 1 and terminal.screen.input_line()
                      == PROMPT, "the card of the new run", timeout=background.WAIT)
        terminal.settle()
        [(thread, snapshot)] = bootstrap.saved_states().items()
        assert snapshot.interrupts[0].value["gate"] == "spec", terminal.text()

        # project filter
        with monkeypatch.context() as patch:  # the CLI's `start` of another project
            patch.setenv("FACTORY_MODEL", "claude-good")
            elsewhere = started(capsys, other)
        assert rows(terminal.show("/threads", "1  ")) == [elsewhere[:8], thread[:8]]
        projects = terminal.show("/projects", "All projects")
        [number] = [line.split()[0] for line in projects.splitlines()
                    if line.endswith(str(project))]
        terminal.show(f"/projects {number}", "Filter:")
        assert rows(terminal.show("/history", "1  ")) == [thread[:8]]

        # a finished step, after which the filter still holds
        assert "Stage: spec" in terminal.status("1")
        terminal.act("/resume accept")
        card = terminal.status()
        assert "Stage: tasks" in card, card
        assert rows(terminal.show("/back", "1  ")) == [thread[:8]]

        # model and effort, at the gate
        terminal.status("1")
        terminal.show("/model codex-b", "Stage:")
        card = terminal.show("/effort low", "Stage:")
        assert shown_profile(card) == (every_role("codex-b"), every_role("low")), card
        assert field(card, "Stage") == "tasks", card
        assert calls() == ["po/spec codex-a high", "po/tasks codex-a high"]

        # the gate, then the exit during the call it leads to
        (tmp_path / "hold").touch()
        terminal.type("/resume accept")
        terminal.send(ENTER)
        terminal.wait(lambda: len(calls()) == 3, "the held agent call", timeout=background.WAIT)
        terminal.settle()
        terminal.ask_to_quit()
        terminal.confirm()
        terminal.wait(lambda: "Waiting for the running step to end" in terminal.text(),
                      "the console waiting for the held call", timeout=background.WAIT)
        assert terminal.process.poll() is None, terminal.text()  # the call is still held
        terminal.release.touch()
        terminal.exited()

    snapshot = bootstrap.saved_states()[thread]
    assert snapshot.next == ("check_tests",) and not snapshot.interrupts, snapshot
    assert run_control.activity(thread) is None

    # recovery in a new console
    (tmp_path / "hold").unlink()
    with Terminal(installed_codefab, tmp_path) as terminal:
        assert rows(terminal.show("/threads", "1  ")) == [thread[:8], elsewhere[:8]]
        card = terminal.status("1")
        assert "paused" in field(card, "Status"), card
        assert re.search(r"^/retry$", card, re.MULTILINE), card

        terminal.act("/retry")

        card = terminal.status()
        assert field(card, "Status") == "waiting at tests", card
        assert shown_profile(card) == (every_role("codex-b"), every_role("low")), card
        history = re.sub(r"\s+", "", card)  # a long line wraps
        for call, profile in (("po/spec", "model=codex-aeffort=high"),
                              ("po/tasks", "model=codex-aeffort=high"),
                              ("qa/tests", "model=codex-beffort=low")):
            assert len(re.findall(f":{call}provider=codexclient=codex{profile}", history)) == 1, \
                card
        terminal.quit()

    assert calls() == ["po/spec codex-a high", "po/tasks codex-a high",  # no call was repeated
                       "qa/tests codex-b low"]
