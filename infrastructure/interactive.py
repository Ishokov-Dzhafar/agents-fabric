"""Interactive terminal session for the codefab entry point."""
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.key_binding import KeyBindings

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
        elif command.startswith("/"):
            print(f"{command.split()[0]} is unavailable")
