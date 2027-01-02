"""Interactive terminal session for the codefab entry point."""
import asyncio
import io
import logging
import os
import select
import shlex
import sqlite3
import termios
import time
from contextlib import contextmanager, redirect_stderr, suppress
from functools import partial

from prompt_toolkit import PromptSession
from prompt_toolkit.application import run_in_terminal
from prompt_toolkit.application.current import get_app_session
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.input.typeahead import clear_typeahead
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.keys import Keys

from application.agent import AgentError
from application.model_options import UNCHECKED_LEVELS
from application.run_control import FORMS
from application.run_history import list_threads
from infrastructure import bootstrap, logs, model_options, run_control, start_wizard, terminal_theme
from infrastructure.console_worker import FAILED, INTERRUPTED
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
    "/cancel": "Cancel the pending model and effort",
    "/back": "Return to the previous view",
    "/quit": "Close the console",
}


# seconds Escape waits for the rest of an Alt key; the default, 1.5 s in all, delays a lone one
ESCAPE_WAIT = 0.1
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


def saved_snapshots(only=None):
    """The saved states by thread ID (of all, or of the one named), or None after saying why they
    cannot be read."""
    try:
        with bootstrap.one_thread(only):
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


@contextmanager
def key_by_key(fd):
    """Above the prompt the terminal is line buffered: it hides an unfinished line."""
    try:
        saved = termios.tcgetattr(fd)
    except termios.error:  # an input that is no terminal
        yield
        return
    mode = list(saved)
    mode[3] &= ~termios.ICANON
    termios.tcsetattr(fd, termios.TCSANOW, mode)
    try:
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, saved)


def typed_ahead(terminal):
    """Whether keys wait to be read."""
    try:
        with key_by_key(terminal.fileno()):
            return bool(select.select([terminal.fileno()], [], [], 0)[0])
    except (OSError, ValueError):  # an input that is no file
        return False


class Console:
    """The commands of one console and what it remembers between them."""

    def __init__(self, launch=None, discard_input=lambda: None, ask=None, change=None):
        self.launch = launch  # starts the worker of `resume`, `retry` or `start`
        self.running = {}  # thread ID: (its worker, (the selection before a `/start`,) or None)
        self.unseen = False  # the line being typed was begun before a card arrived
        self.change = change  # saves or cancels a model or effort choice of a shown card
        self.ask = ask  # reads one answer of the wizard
        self.discard_input = discard_input  # called after an action, and around `/start`
        self.shown = None  # the version of the selected thread's card
        self.revision = None  # the control revision of that card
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
        print("\n/start asks for provider, client and model and ignores FACTORY_MODEL.\n"
              "Example — provider claude, client claude, model sonnet.\n"
              "Models require successful self-test and evals qualification.\n"
              "Change a run with /threads, /status <row>, then /model <model>.\n"
              "During an agent call, changes apply from the next agent call.")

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
        self.show_card(self.selected)

    def show_card(self, thread):
        """Print the card of a thread. Only the card shown last can be acted on."""
        # read before the state: a choice saved in between then refuses a change of this card
        revision, pending = run_control.control_state(thread)
        generation = bootstrap.owner_generation(thread)  # likewise, of an executor since then
        snapshots = saved_snapshots(thread)  # read again: another process may have moved the run
        if snapshots is None:
            return
        if thread not in snapshots:
            state = ("is starting; /status reads it again" if thread in self.running
                     else "is not saved any more; see /threads")
            print(f"Thread {printable(thread)} {state}")
            return
        activity = run_control.activity(thread)
        snapshot = snapshots[thread]
        try:
            lines = card(thread, snapshot, activity, pending,
                         run_control.recorded_calls(thread))
        except Exception:  # a saved state of a shape this version does not write
            print(f"Thread {printable(thread)}: its saved run is damaged")
            return
        print("\n".join(lines))
        version = bootstrap.card_version(snapshot, generation)
        self.shown = version if thread == self.selected else None
        self.revision = revision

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

    def run_on_card(self, thread, shown, name, *reply):
        self.start_worker(thread, {"args": [name, thread, *reply], "shown": shown})

    def start_worker(self, thread, job, previous=None):
        self.running[thread] = self.launch(thread, job), previous
        if self.running[thread][0].poll() is not None:  # it has ended already
            self.finish(thread)

    def executing(self):
        """The threads whose worker has not ended."""
        return [thread for thread, (worker, _) in self.running.items() if worker.poll() is None]

    def finished(self):
        """The threads whose worker has ended and was not reported."""
        return [thread for thread in self.running if thread not in self.executing()]

    def pause_runs(self):
        """Ask every run of this console to stop at a safe boundary and wait until their
        executors are gone. False, saying why, if the request cannot be saved."""
        try:
            for thread in self.executing():
                self.running[thread][0].pause()
        except (OSError, sqlite3.Error):
            print("The pause request cannot be saved: the console stays open")
            return False
        print("Waiting for the running step to end. Ctrl+C does not withdraw the request.")
        while True:
            with suppress(KeyboardInterrupt):
                if not self.executing():
                    break
                time.sleep(0.1)
        for thread in self.finished():
            with suppress(KeyboardInterrupt):
                self.finish(thread)
        return True

    def finish(self, thread):
        """Print what the ended worker said, then the card of its thread."""
        worker, previous = self.running.pop(thread)
        code, errors = worker.result()
        for line in [*errors.splitlines(), *([FAILED] if code < 0 else [])]:
            print(printable(line))
        states = saved_snapshots(thread) if previous else None
        if states is not None and thread not in states:  # a refused start saved nothing
            if self.selected == thread:  # another card may have been printed since
                self.selected, self.shown = previous[0], None
            return
        self.show_card_after(thread)

    def show_card_after(self, thread):
        try:
            self.show_card(thread)
        except Exception:  # the command has ended: this is about the card only
            log_unexpected(thread)
            print(f"The card cannot be shown: {UNEXPECTED}. /status reads it again")

    def report_finished(self, unseen):
        """Report the ended workers above the prompt; `unseen`: a line is half typed."""
        for thread in self.finished():
            self.unseen = self.unseen or unseen
            self.finish(thread)

    def line_done(self):
        """What was queued with a line begun before a card has not seen the card either."""
        if self.unseen:
            self.discard_input()
        self.unseen = False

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
            project, feature, request, provider, client, settings = chosen
            thread = bootstrap.new_thread_id()
            previous = (self.selected,)
            self.selected, self.shown = thread, None
            self.start_worker(thread, {"thread": thread, "chosen": [
                project, feature, request, provider, client, settings.model, settings.effort]},
                              previous)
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
            self.show_options(lambda project, _: model_options.model_lines(project))

    def effort(self, argument):
        if argument in EFFORT_LEVELS and self.change:
            self.act(self.change, "effort", argument)
            return

        def lines(project, values):
            roles = values.get("profile", {}).get("roles", {})
            saved = (settings.get("model") for settings in roles.values())
            models = [argument] if argument else list(dict.fromkeys(filter(None, saved)))
            if not models:
                return ["The thread's model is unknown: name one, /effort <model> "
                        "(/model lists them)"]
            return [line for model in models
                    for line in model_options.effort_lines(project, model)]

        self.show_options(lines)

    def cancel(self, argument):
        self.act(self.change, "cancel", None)

    def show_options(self, query):
        """Print what `query` says of the choices in the project of the selected thread, given that
        project and its saved values."""
        if self.selected is None:
            print(NO_SELECTION)
            return
        snapshots = saved_snapshots(self.selected)
        if snapshots is None:
            return
        saved = snapshots.get(self.selected)
        project = str(saved.values.get("project", "")) if saved else ""
        if not (os.path.isabs(project) and os.path.isdir(project)):
            print("The project folder of the selected thread is unavailable")
            return
        try:
            lines = query(project, saved.values)
        except AgentError as exc:  # an unreadable policy
            lines = [str(exc)]
        for line in lines:
            print(printable(line))

    def act(self, action, *args):
        """Run an action on the selected thread and its shown card. A change of the profile is
        done at once, or saved as pending while a call runs; `resume` and `retry` go to a worker,
        which is reported when it ends."""
        if self.selected is None:
            print(NO_SELECTION)
            return
        # a change waits for the owner to be confirmed: a starting worker may hold no lock yet
        if self.selected in self.running and not (
                action == self.change and run_control.activity(self.selected) == "running"):
            print(f"thread {printable(self.selected)}: a command of this console is still "
                  "executing it. Nothing changed.")
            return
        if self.shown is None:
            print("The card of the selected thread is not the one shown last: /status shows it")
            return
        if self.unseen:
            print("This line was begun before the card appeared: read it, then enter the "
                  "command again. Nothing changed.")
            self.discard_input()  # what came with the line has not seen the card either
            return
        try:
            if action == self.change:
                self.report(partial(action, self.selected, self.shown, self.revision, *args))
                self.show_card_after(self.selected)
            else:
                action(self.selected, self.shown, *args)
        finally:
            self.discard_input()

    def report(self, action):
        """Run an action of the CLI and print its messages."""
        errors, note = io.StringIO(), None
        try:
            with redirect_stderr(errors):  # messages quote saved text: escaped below
                action()
        except KeyboardInterrupt:
            note = INTERRUPTED
        except Exception:
            note = FAILED
        for line in [*errors.getvalue().splitlines(), *([note] if note else [])]:
            print(printable(line))

    def run(self, command):
        name, _, argument = command.partition(" ")
        argument = argument.strip()
        bare = {"/help": self.help, "/threads": self.threads, "/back": self.back}
        takes_argument = {"/history": self.history, "/projects": self.projects,
                          "/status": self.status, "/retrieval": self.retrieval,
                          "/model": self.model, "/effort": self.effort}
        if self.launch:
            takes_argument["/resume"] = self.resume
            bare["/retry"] = self.retry
            bare["/start"] = self.new_run
        if self.change:
            bare["/cancel"] = self.cancel
        handler = takes_argument.get(name) or (None if argument else bare.get(name))
        if handler:
            try:
                handler(argument)
            except Exception:  # must not close the console
                log_unexpected(self.selected)
                print(f"{name} failed: {UNEXPECTED}")
        elif command.startswith("/"):
            print(f"{printable(command.split()[0])} is unavailable")


@terminal_theme.session()
def run_console(launch=None, change=None):
    bindings = KeyBindings()

    @bindings.add("escape")  # not eager: an Alt key arrives as a sequence that starts with it
    def cancel_input(event):
        event.current_buffer.reset()

    @bindings.add("escape", Keys.Any)  # an Alt key with no binding of its own does nothing
    def ignore_alt_key(event):
        pass

    def new_session(**options):
        output = get_app_session().output
        style = terminal_theme.STYLE if isinstance(output, terminal_theme.ThemedOutput) else None
        session = PromptSession(key_bindings=bindings, style=style, **options)
        session.app.ttimeoutlen = session.app.timeoutlen = ESCAPE_WAIT
        if isinstance(output, terminal_theme.ThemedOutput):
            session.app.before_render += output.repaint
        return session

    session = new_session(completer=SlashCompleter(), complete_while_typing=True)
    terminal_theme.banner()
    def ask(message):  # a session of its own: answers stay out of the command history
        return new_session().prompt(message)

    console = Console(launch, partial(discard_typed_ahead, session.input), ask, change)

    def report():
        console.report_finished(
            bool(session.default_buffer.text) or typed_ahead(session.input))
        console.unseen = console.unseen or typed_ahead(session.input)  # typed during the print

    async def watch():  # the prompt cancels it when a line is entered
        while True:
            if console.finished():
                await run_in_terminal(report)  # above the prompt, the typed line kept
            await asyncio.sleep(0.1)

    def leaves():
        """Whether `/quit` ends the console: at once, or after a confirmed pause of its runs."""
        running = ", ".join(printable(thread[:8]) for thread in console.executing())
        if not running:
            return True
        discard_typed_ahead(session.input)  # only what is typed at the question answers it
        # one prompt: the question shows only once the terminal reads the answer key by key
        try:
            answer = ask(f"Still executing: {running}\n"
                         "Stop at the nearest safe boundary and exit? The running step ends,\n"
                         "the next one does not start, and /retry continues the run later.\n"
                         "  yes: stop and exit\n"
                         "  no: return to the console\n"
                         "Answer (yes/no): ")
        except (KeyboardInterrupt, EOFError):
            answer = ""
        return answer == "yes" and console.pause_runs()

    while True:
        try:
            command = session.prompt(
                "codefab> ", pre_run=lambda: session.app.create_background_task(watch())).strip()
        except KeyboardInterrupt:  # cancels the line only: a run goes on
            console.line_done()
            continue
        except EOFError:
            if session.input.closed or leaves():  # a lost terminal pauses the runs too
                return 0
            continue
        if command == "/quit":
            if leaves():
                return 0
            continue
        try:
            console.run(command)
        except KeyboardInterrupt:  # also a second one, while an interrupted command is reported
            print("Interrupted")
        console.line_done()
