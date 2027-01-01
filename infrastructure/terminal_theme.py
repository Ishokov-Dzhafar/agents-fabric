"""Session-local Codefab colors and terminal-compatible startup branding."""
import os
import sys
from contextlib import contextmanager

from prompt_toolkit import print_formatted_text
from prompt_toolkit.application.current import create_app_session, get_app_session
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.output import ColorDepth
from prompt_toolkit.output.plain_text import PlainTextOutput
from prompt_toolkit.output.vt100 import Vt100_Output
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import is_dumb_terminal

STYLE = Style.from_dict({
    "": "fg:#e6edf3 bg:#161b22", "logo": "fg:#06b6d4", "muted": "fg:#9da7b3",
    "completion-menu.completion": "fg:#e6edf3 bg:#161b22",
    "completion-menu.completion.current": "fg:#161b22 bg:#06b6d4 noreverse",
    "completion-menu.meta.completion": "fg:#9da7b3 bg:#161b22",
    "completion-menu.meta.completion.current": "fg:#161b22 bg:#06b6d4 noreverse",
    "scrollbar.background": "bg:#161b22",
    "scrollbar.button": "bg:#06b6d4",
})


class ThemedOutput(Vt100_Output):
    """Keep the application's colors when the inline renderer resets and erases cells."""

    def reset_attributes(self):
        super().reset_attributes()
        self.set_attributes(STYLE.get_attrs_for_style_str(""), self.get_default_color_depth())

    def preserve_viewport(self):
        rows = self.get_size().rows
        self.cursor_goto(rows)
        self.write_raw("\r\n" * rows)

    def fill_viewport(self):
        self.preserve_viewport()
        self.erase_screen()
        self.cursor_goto()
        self.flush()

    def repaint(self, app):
        size = self.get_size()
        if size != self.size:
            self.size = size
            self.reset_attributes()
            self.fill_viewport()
            app.renderer.reset()

    def restore(self):
        self.preserve_viewport()
        super().reset_attributes()
        self.erase_screen()
        self.cursor_goto()
        self.reset_cursor_key_mode()
        self.reset_cursor_shape()
        self.show_cursor()
        self.flush()


@contextmanager
def session():
    current = get_app_session()
    output = current.output
    if not isinstance(output, Vt100_Output):
        yield
        return
    term = os.environ.get("TERM", "")
    depth = ColorDepth.from_env()
    if is_dumb_terminal(term):
        with create_app_session(input=current.input, output=PlainTextOutput(sys.stdout)):
            yield
        return
    if "NO_COLOR" in os.environ or depth == ColorDepth.DEPTH_1_BIT:
        monochrome = Vt100_Output.from_pty(sys.stdout, term=term,
                                         default_color_depth=ColorDepth.DEPTH_1_BIT)
        with create_app_session(input=current.input, output=monochrome):
            yield
        return
    if not term.startswith(("xterm", "screen", "tmux", "rxvt")):
        yield
        return
    depth = depth or (ColorDepth.DEPTH_24_BIT if os.environ.get("COLORTERM") in
                     {"truecolor", "24bit"} else ColorDepth.DEPTH_8_BIT)
    themed = ThemedOutput.from_pty(sys.stdout, term=term, default_color_depth=depth)
    themed.size = themed.get_size()
    try:
        themed.reset_attributes()
        themed.fill_viewport()
        with create_app_session(input=current.input, output=themed):
            yield
    finally:
        themed.restore()


def banner():
    output = get_app_session().output
    columns = (os.get_terminal_size(sys.stdout.fileno()).columns
               if isinstance(output, PlainTextOutput) else output.get_size().columns)
    logo = ["Codefab"] if columns < 24 else [
        "  +----+", " / CF /|", "+----+ |  Codefab", "|    | +", "+----+/"]
    guidance = "Type /help for the commands, /quit to exit."
    if isinstance(output, ThemedOutput):
        print_formatted_text(FormattedText([("class:logo", "\n".join(logo)),
                                           ("class:muted", "\n" + guidance)]),
                             style=STYLE)
    else:
        print("\n".join(logo))
        print(guidance)
