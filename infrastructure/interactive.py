"""Interactive terminal session for the codefab entry point."""
import io
import logging
import os
import shlex
import termios
from contextlib import redirect_stderr, suppress
from functools import partial

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.input.typeahead import clear_typeahead
from prompt_toolkit.key_binding import KeyBindings

from application.agent import AgentError
from application.model_options import UNCHECKED_LEVELS
from application.run_control import FORMS
from application.run_history import list_threads
from infrastructure import bootstrap, logs, model_options, run_control, start_wizard
from infrastructure.interactive_views import card, printable, row, shown_path
from infrastructure.llm import config as llm_config
from infrastructure.retrieval import commands as retrieval_commands

COMMANDS = {
    "/help": "Show the commands",
    "/projects": "List projects and choose a filter",
    "/threads": "List runs",
    "/history": "Show the run history",
    "/start": "Start a new run",
    "/resume": "Answer the selected thread",
    "/retry": "Retry the unfinished step",
    "/status": "Show the selected thread",
    "/retrieval": "Index, search or explain a project",
    "/model": "Show the models of the thread, or choose one",
    "/effort": "Show the effort levels of a model, or choose one",
    "/back": "Return to the previous view",
    "/quit": "Close the console",
}


NO_SELECTION = "No thread is selected: list the runs with /threads, then /status <row>"
UNEXPECTED = "unexpected error; see the diagnostic logs"
log = logging.getLogger("orchestrator.console")
RETRIEVAL_FORMS = """/retrieval index
/retrieval search (--diff|--error) <file> [--doc-type code|doc|adr]... [--component <folder>]
/retrieval explain (--diff <file>|--error <file>) [--provider <name>] [--client <name>]"""


class SlashCompleter(Completer):
    def get_completions(self, document, complete_event):
        typed = document.text_before_cursor
        if typed.startswith("/"):
            for name, description in COMMANDS.items():
                if name.startswith(typed):
                    yield Completion(name, start_position=-len(typed), display_meta=description)


# What `/effort` takes as a level to choose; any other word names a model to list the levels of.
EFFORT_LEVELS = {*llm_config.CLAUDE_EFFORTS, *UNCHECKED_LEVELS}


def saved_snapshots():
    """The saved states by thread ID, or None after saying why they cannot be read."""
    try:
        return bootstrap.saved_states()
    except Exception as exc:  # a locked or damaged store must not close the console
        print(f"Cannot read the saved runs: {printable(str(exc))}")
        return None


def log_unexpected(thread):
    """Record the exception being handled, without its text."""
    with logs.to_files(thread or "-"):
        logs.event(log, "unhandled_error", level=logging.ERROR)


def discard_typed_ahead(terminal):
    """Drop what was typed or pasted during a command: it would answer a card not yet seen."""
    clear_typeahead(terminal)  # what prompt_toolkit read beyond the submitted line
    with suppress(termios.error, OSError):  # an input that is no terminal
        termios.tcflush(terminal.fileno(), termios.TCIFLUSH)


class Console:
    """The commands of one console and what it remembers between them."""

    def __init__(self, execute=None, discard_input=lambda: None, start=None, ask=None,
                 change=None):
        self.execute = execute  # runs `resume` or `retry` on the state of a shown card
        self.change = change  # saves a model or effort on the state of a shown card
        self.start, self.ask = start, ask  # runs a new thread; reads one answer of the wizard
        self.discard_input = discard_input  # called after an action, and around `/start`
        self.shown = None  # the version of the selected thread's card
        self.project, self.search = None, ""  # of the history
        self.offered = None  # the filters /projects has numbered
        self.listed = []  # thread IDs of the last list, by row number
        self.selected = None  # the thread whose card was opened

    def show_threads(self, project=None, search=""):
        snapshots = saved_snapshots()
        if snapshots is None:
            return
        threads = list_threads(snapshots, project, search)
        self.listed = [run.thread for run in threads]
        if not threads:
            if project is None and not search:
                print("No saved runs")
            else:
                where = "All projects" if project is None else printable(project)
                what = f', search "{printable(search)}"' if search else ""
                print(f"No runs for {where}{what}")
        for number, run in enumerate(threads, 1):
            print(row(number, run))

    def help(self, argument):
        for listed, description in COMMANDS.items():
            print(f"{listed:<12}{description}")

    def threads(self, argument):
        self.show_threads()

    def history(self, argument):
        if argument:
            self.search = "" if argument == "--clear" else argument
        self.show_threads(self.project, self.search)

    def back(self, argument):
        self.show_threads(self.project, self.search)

    def project_choices(self):
        """The filters `/projects` numbers from 1 (None: all), or None: cannot be read."""
        snapshots = saved_snapshots()
        if snapshots is None:
            return None
        paths = {run.project for run in list_threads(snapshots) if os.path.isabs(run.project)}
        return [None, *sorted(paths)]

    def projects(self, argument):
        if not argument:
            self.offered = self.project_choices()
            for number, path in enumerate(self.offered or [], 1):
                print(f"{number}  {'All projects' if path is None else shown_path(path)}")
            return
        choices = self.offered or self.project_choices()  # the numbers the user has seen
        if choices is None:
            return
        numbers = {str(number): path for number, path in enumerate(choices, 1)}
        if argument not in numbers:
            print(f"No project {printable(argument)}; /projects lists the choices")
            return
        self.project = numbers[argument]
        print(f"Filter: {'All projects' if self.project is None else printable(self.project)}")

    def status(self, argument):
        if argument:
            numbers = {str(number): thread for number, thread in enumerate(self.listed, 1)}
            if argument not in numbers:
                print(f"No row {printable(argument)}; /threads lists the runs")
                return
            self.selected, self.shown = numbers[argument], None
        if self.selected is None:
            print(NO_SELECTION)
            return
        snapshots = saved_snapshots()  # read again: another process may have moved the run
        if snapshots is None:
            return
        if self.selected not in snapshots:
            print(f"Thread {printable(self.selected)} is not saved any more; see /threads")
            return
        activity = run_control.activity(self.selected)
        snapshot = snapshots[self.selected]
        try:
            lines = card(self.selected, snapshot, activity)
        except Exception:  # a saved state of a shape this version does not write
            print(f"Thread {printable(self.selected)}: its saved run is damaged")
            return
        print("\n".join(lines))
        self.shown = bootstrap.card_version(snapshot)

    def resume(self, argument):
        word, _, rest = argument.partition(" ")
        rest = rest.strip()
        if word == "answer" and len(rest) > 1 and rest[0] == rest[-1] == '"':
            rest = rest[1:-1].strip()  # the card writes the text in quotes
        if word not in FORMS or word == "answer" and not rest:
            print("Reply with " + " | ".join(f"/resume {form}" for form in FORMS.values()))
            return
        comment = [rest] if rest else []
        self.act(self.run_on_card, "resume", word,
                 *(rest.split() if word == "accept" else comment))

    def retry(self, argument):
        self.act(self.run_on_card, "retry")

    def new_run(self, argument):
        """`/start`: ask for the task and the profile, start the run and select its thread."""
        choices = self.project_choices()
        if choices is None:
            return
        try:
            try:
                chosen = start_wizard.collect(self.ask, choices[1:], self.discard_input)
            except (KeyboardInterrupt, EOFError):
                chosen = None
            except AgentError as exc:
                print(printable(str(exc)))
                chosen = None
            if chosen is None:
                print("Nothing was started")
                return
            thread = bootstrap.new_thread_id()
            self.report(partial(self.start, thread, *chosen))
            if thread in (saved_snapshots() or {}):  # a refused start saved nothing
                self.selected, self.shown = thread, None
                self.show_card()
        finally:
            self.discard_input()

    def retrieval(self, argument):
        """Run a `retrieval` command of the CLI on the project chosen with /projects."""
        try:
            words = shlex.split(argument)
        except ValueError:  # an unclosed quote
            words = []
        if not words:
            print(RETRIEVAL_FORMS)
            return
        if self.project is None:
            print("No project is chosen: list them with /projects, then /projects <n>")
            return
        operation, *rest = words
        errors = io.StringIO()
        try:
            with redirect_stderr(errors):  # messages may quote project text: escaped below
                retrieval_commands.main([operation, self.project, *rest])
        finally:
            self.discard_input()
        if errors.getvalue().strip() == retrieval_commands.USAGE:
            print(RETRIEVAL_FORMS)
            return
        for line in errors.getvalue().splitlines():
            print(printable(line))

    def model(self, argument):
        if argument and self.change:
            self.act(self.change, "model", argument)
        elif argument:
            print("/model is unavailable")
        else:
            self.show_options(model_options.model_lines)

    def effort(self, argument):
        if argument in EFFORT_LEVELS and self.change:
            self.act(self.change, "effort", argument)
            return
        if not argument:
            print("The thread's model is unknown: name one, /effort <model> "
                  "(/model lists them)")
            return
        self.show_options(model_options.effort_lines, argument)

    def show_options(self, query, *args):
        """Print what `query` says of the choices in the project of the selected thread."""
        if self.selected is None:
            print(NO_SELECTION)
            return
        snapshots = saved_snapshots()
        if snapshots is None:
            return
        saved = snapshots.get(self.selected)
        project = str(saved.values.get("project", "")) if saved else ""
        if not (os.path.isabs(project) and os.path.isdir(project)):
            print("The project folder of the selected thread is unavailable")
            return
        try:
            lines = query(project, *args)
        except AgentError as exc:  # an unreadable policy
            lines = [str(exc)]
        for line in lines:
            print(printable(line))

    def act(self, action, *args):
        """Run an action on the selected thread and its shown card, then show the card again."""
        if self.selected is None or self.shown is None:
            print(NO_SELECTION)
            return
        try:
            self.report(partial(action, self.selected, self.shown, *args))
            self.show_card()
        finally:
            self.discard_input()

    def run_on_card(self, thread, shown, name, *reply):
        self.execute([name, thread, *reply], shown)

    def report(self, action):
        """Run an action of the CLI and print its messages."""
        errors, note = io.StringIO(), None
        try:
            with redirect_stderr(errors):  # messages quote saved text: escaped below
                action()
        except KeyboardInterrupt:
            note = ("Interrupted: the saved steps are kept. A test container the command started "
                    "may still run, check with: docker ps")
        except Exception:
            note = "The command failed; see the diagnostic logs"
        for line in [*errors.getvalue().splitlines(), *([note] if note else [])]:
            print(printable(line))

    def show_card(self):
        try:
            self.status("")
        except Exception:  # the command has ended: this is about the card only
            log_unexpected(self.selected)
            print(f"The card cannot be shown: {UNEXPECTED}. /status reads it again")

    def run(self, command):
        name, _, argument = command.partition(" ")
        argument = argument.strip()
        bare = {"/help": self.help, "/threads": self.threads, "/back": self.back}
        takes_argument = {"/history": self.history, "/projects": self.projects,
                          "/status": self.status, "/retrieval": self.retrieval,
                          "/model": self.model, "/effort": self.effort}
        if self.execute:
            takes_argument["/resume"] = self.resume
            bare["/retry"] = self.retry
        if self.start:
            bare["/start"] = self.new_run
        handler = takes_argument.get(name) or (None if argument else bare.get(name))
        if handler:
            try:
                handler(argument)
            except Exception:  # must not close the console
                log_unexpected(self.selected)
                print(f"{name} failed: {UNEXPECTED}")
        elif command.startswith("/"):
            print(f"{command.split()[0]} is unavailable")


def run_console(execute=None, start=None, change=None):
    bindings = KeyBindings()

    @bindings.add("escape", eager=True)
    def cancel_input(event):
        event.current_buffer.reset()

    session = PromptSession(completer=SlashCompleter(), complete_while_typing=True,
                            key_bindings=bindings)
    print("Codefab\nType /help for the commands, /quit to exit.")
    def ask(message):  # a session of its own: answers stay out of the command history
        return PromptSession(key_bindings=bindings).prompt(message)

    console = Console(execute, partial(discard_typed_ahead, session.input), start, ask, change)
    while True:
        try:
            command = session.prompt("codefab> ").strip()
        except KeyboardInterrupt:
            continue
        except EOFError:
            return 0
        if command == "/quit":
            return 0
        try:
            console.run(command)
        except KeyboardInterrupt:  # also a second one, while an interrupted command is reported
            print("Interrupted")
