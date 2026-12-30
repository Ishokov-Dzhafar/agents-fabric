"""Interactive terminal session for the codefab entry point."""
from prompt_toolkit import PromptSession


def run_console():
    session = PromptSession()
    print("Codefab\nType /quit to exit.")
    while True:
        try:
            command = session.prompt("codefab> ")
        except KeyboardInterrupt:
            continue
        except EOFError:
            return 0
        if command.strip() == "/quit":
            return 0
