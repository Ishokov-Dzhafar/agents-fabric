"""Interactive terminal session for the codefab entry point."""
import os

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.key_binding import KeyBindings

from application.run_history import list_threads
from infrastructure import bootstrap

REQUEST_WIDTH = 60  # of the request fragment in the list; the card shows it whole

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
    "/model": "Show or change the model",
    "/effort": "Show or change the effort",
    "/back": "Return to the previous view",
    "/quit": "Close the console",
}


class SlashCompleter(Completer):
    def get_completions(self, document, complete_event):
        typed = document.text_before_cursor
        if typed.startswith("/"):
            for name, description in COMMANDS.items():
                if name.startswith(typed):
                    yield Completion(name, start_position=-len(typed), display_meta=description)


def printable(text):
    """Saved text with control and format characters escaped: it must not drive the terminal."""
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode()
                   for char in text)


def saved_runs(project=None, search=""):
    """The saved runs, or None after saying why they cannot be read."""
    try:
        return list_threads(bootstrap.saved_states(), project, search)
    except Exception as exc:  # a locked or damaged store must not close the console
        print(f"Cannot read the saved runs: {printable(str(exc))}")
        return None


def shown_path(path):
    return printable(path) + ("" if os.path.isdir(path) else " (unavailable)")


def show_threads(project=None, search=""):
    threads = saved_runs(project, search)
    if threads is None:
        return
    if not threads:
        if project is None and not search:
            print("No saved runs")
        else:
            where = "All projects" if project is None else printable(project)
            what = f', search "{printable(search)}"' if search else ""
            print(f"No runs for {where}{what}")
    for run in threads:
        request = printable(run.request)
        if len(request) > REQUEST_WIDTH:
            request = request[:REQUEST_WIDTH] + "..."
        print(f"{printable(run.thread[:8])}  {printable(run.state)}  {shown_path(run.project)}  "
              f"{printable(run.feature)}  {request}")


def project_choices():
    """The filters `/projects` numbers from 1 (None: all projects), or None: cannot be read."""
    runs = saved_runs()
    if runs is None:
        return None
    return [None, *sorted({run.project for run in runs if os.path.isabs(run.project)})]


def run_console():
    bindings = KeyBindings()

    @bindings.add("escape", eager=True)
    def cancel_input(event):
        event.current_buffer.reset()

    session = PromptSession(completer=SlashCompleter(), complete_while_typing=True,
                            key_bindings=bindings)
    print("Codefab\nType /help for the commands, /quit to exit.")
    project, search, offered = None, "", None  # of this console only
    while True:
        try:
            command = session.prompt("codefab> ").strip()
        except KeyboardInterrupt:
            continue
        except EOFError:
            return 0
        name, _, argument = command.partition(" ")
        argument = argument.strip()
        if command == "/quit":
            return 0
        if command == "/help":
            for listed, description in COMMANDS.items():
                print(f"{listed:<12}{description}")
        elif command == "/threads":
            show_threads()
        elif name == "/history":
            if argument:
                search = "" if argument == "--clear" else argument
            show_threads(project, search)
        elif name == "/projects" and not argument:
            offered = project_choices()
            for number, path in enumerate(offered or [], 1):
                print(f"{number}  {'All projects' if path is None else shown_path(path)}")
        elif name == "/projects":
            choices = offered or project_choices()  # the numbers the user has seen
            if choices is None:
                continue
            numbers = {str(number): path for number, path in enumerate(choices, 1)}
            if argument not in numbers:
                print(f"No project {printable(argument)}; /projects lists the choices")
                continue
            project = numbers[argument]
            print(f"Filter: {'All projects' if project is None else printable(project)}")
        elif command.startswith("/"):
            print(f"{command.split()[0]} is unavailable")
