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


def show_threads():
    try:
        threads = list_threads(bootstrap.saved_states())
    except Exception as exc:  # a locked or damaged store must not close the console
        print(f"Cannot read the saved runs: {printable(str(exc))}")
        return
    if not threads:
        print("No saved runs")
    for run in threads:
        project, request = printable(run.project), printable(run.request)
        if not os.path.isdir(run.project):
            project += " (unavailable)"
        if len(request) > REQUEST_WIDTH:
            request = request[:REQUEST_WIDTH] + "..."
        print(f"{printable(run.thread[:8])}  {printable(run.state)}  {project}  "
              f"{printable(run.feature)}  {request}")


def run_console():
    bindings = KeyBindings()

    @bindings.add("escape", eager=True)
    def cancel_input(event):
        event.current_buffer.reset()

    session = PromptSession(completer=SlashCompleter(), complete_while_typing=True,
                            key_bindings=bindings)
    print("Codefab\nType /help for the commands, /quit to exit.")
    while True:
        try:
            command = session.prompt("codefab> ").strip()
        except KeyboardInterrupt:
            continue
        except EOFError:
            return 0
        if command == "/quit":
            return 0
        if command == "/help":
            for name, description in COMMANDS.items():
                print(f"{name:<12}{description}")
        elif command == "/threads":
            show_threads()
        elif command.startswith("/"):
            print(f"{command.split()[0]} is unavailable")
