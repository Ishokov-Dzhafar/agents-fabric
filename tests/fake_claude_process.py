"""Offline stand-ins for `ClaudeStepAdapter`: clock, CLI process, process factory, usage journal.

The stream events follow docs/plans/e12/qualification-claude-cli.md. Nothing here sleeps or
starts a process: a "hang" advances the fake clock by the timeout it was given.
"""

import json
from pathlib import Path

MODEL = "claude-sonnet-5-5"


def model_counts(new=10, output=4, read=0, created=0):
    """One `modelUsage` entry, with the extra fields that must not be added to the counters."""
    return {"inputTokens": new, "outputTokens": output, "cacheReadInputTokens": read,
            "cacheCreationInputTokens": created, "cacheCreationEphemeral5mInputTokens": created,
            "cacheCreationEphemeral1hInputTokens": 0, "thinkingTokens": 3, "costUSD": 0.01}


def aggregate(new=10, output=4, read=0, created=0):
    return {"input_tokens": new, "output_tokens": output, "cache_read_input_tokens": read,
            "cache_creation_input_tokens": created}


def init_event():
    return json.dumps({"type": "system", "subtype": "init", "tools": [], "mcp_servers": [],
                       "permissionMode": "dontAsk"})


def assistant_event(text="partial", output=5):
    """Intermediate usage: never a complete source."""
    return json.dumps({"type": "assistant", "message": {
        "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": 999, "output_tokens": output}}})


_DEFAULT = object()


def result_event(text="", *, subtype="success", is_error=False, model_usage=_DEFAULT,
                 usage=_DEFAULT, structured_output=_DEFAULT):
    """The terminal event; pass `None` for `model_usage` or `usage` to leave the field out.

    `structured_output` defaults to `text` itself when that looks like a JSON object, spliced in
    unparsed (NaN, deep nesting and huge integers reach the adapter as written), and is left out
    otherwise. An explicit value, `None` included, is sent as it is.
    """
    event = {"type": "result", "subtype": subtype, "is_error": is_error, "result": text,
             "num_turns": 1,
             "usage": aggregate() if usage is _DEFAULT else usage,
             "modelUsage": {MODEL: model_counts()} if model_usage is _DEFAULT else model_usage}
    line = json.dumps({key: value for key, value in event.items()
                       if value is not None or key == "result"})
    if structured_output is not _DEFAULT:
        return json.dumps(json.loads(line) | {"structured_output": structured_output})
    if isinstance(text, str) and text.startswith("{") and text.endswith("}"):
        return f'{line[:-1]}, "structured_output": {text}}}'
    return line


def final_text(text="done"):
    return json.dumps({"kind": "final", "text": text})


def calls_text(*calls):
    return json.dumps({"kind": "tool_calls", "tool_calls": list(calls)})


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeProcess:
    """A scripted CLI process.

    `script` holds stdout lines and exceptions (raised once each). After it: EOF, or with
    `hang=True` silence. `interrupt()` ends the silence only when `on_interrupt` is not None:
    those items follow and then the process exits. `kill()` always ends it. `line_time` is how
    far each read line moves the clock. `stuck_after_eof` closes stdout but stays alive.
    """

    def __init__(self, *script, hang=False, on_interrupt=None, line_time=0.0, returncode=0,
                 stuck_after_eof=False):
        self.script = list(script)
        self.hang = hang
        self.on_interrupt = on_interrupt
        self.line_time = line_time
        self.returncode = returncode
        self.stuck_after_eof = stuck_after_eof
        self.clock = None  # set by the factory
        self.log = None  # set by the factory
        self.exited = False
        self.killed = False
        self.reaped = False
        self.interrupts = 0
        self.reads = 0

    def read_line(self, timeout):
        assert timeout is not None and timeout > 0, "every read is bounded"
        self.reads += 1
        assert self.reads < 10_000, "the adapter keeps reading a dead or silent process"
        if self.killed:
            return ""
        if self.script:
            item = self.script.pop(0)
            if isinstance(item, BaseException):
                self.log.append(("raised", type(item).__name__))
                raise item
            self.clock.now += self.line_time
            self.log.append(("line", item[:80]))
            return item + "\n"
        if self.hang:
            self.clock.now += timeout
            self.log.append(("silence", timeout))
            raise TimeoutError
        if not self.stuck_after_eof:
            self.exited = True
        return ""

    def interrupt(self):
        self.interrupts += 1
        self.log.append(("interrupt", self.clock.now))
        if self.on_interrupt is not None:
            self.script = list(self.on_interrupt)
            self.hang = False
            self.stuck_after_eof = False

    def kill(self):
        self.log.append(("kill", self.clock.now))
        self.killed = True
        self.exited = True
        self.returncode = -9

    def wait(self, timeout):
        assert timeout is not None and timeout >= 0, "every wait is bounded"
        if not self.exited:
            self.clock.now += timeout
            raise TimeoutError
        self.reaped = True
        self.log.append(("wait",))
        return self.returncode


class FakeFactory:
    """`process_factory(argv, *, cwd, env)`: hands out the scripted processes in order.

    What a launch could see (cwd listing, files named in argv) is captured at spawn time,
    because the adapter may delete its temporary files afterwards.
    """

    FILE_FLAGS = ("--mcp-config", "--settings", "--system-prompt-file")

    def __init__(self, clock, *processes, error=None):
        self.clock = clock
        self.processes = list(processes)
        self.error = error
        self.spawns = []
        self.log = []

    def __call__(self, argv, *, cwd, env):
        files = {}
        for flag in self.FILE_FLAGS:
            if flag in argv:
                files[flag] = Path(argv[argv.index(flag) + 1]).read_text(encoding="utf-8")
        self.spawns.append({"argv": argv, "cwd": Path(cwd), "env": dict(env), "files": files,
                            "cwd_entries": [p.name for p in Path(cwd).iterdir()]})
        self.log.append(("spawn",))
        if self.error is not None:
            raise self.error
        assert self.processes, "a second CLI process was started"
        process = self.processes.pop(0)
        process.clock, process.log = self.clock, self.log
        return process


class FakeJournal:
    """The usage sink: `reserve()`, then `record(usage)` or `recover(invocation_id, captured)`."""

    def __init__(self, log, recovered=None, record_error=None, recover_error=None):
        self.log = log
        self.recovered = recovered
        self.record_error = record_error
        self.recover_error = recover_error
        self.reserved = []
        self.records = []
        self.recoveries = []

    def reserve(self):
        self.reserved.append(len(self.reserved) + 1)
        self.log.append(("reserve",))
        return self.reserved[-1]

    def record(self, usage):
        self.log.append(("record", usage))
        if self.record_error is not None:
            raise self.record_error
        self.records.append(usage)
        return self.reserved[-1]

    def recover(self, invocation_id, captured=None):
        self.log.append(("recover", invocation_id))
        self.recoveries.append((invocation_id, captured))
        if self.recover_error is not None:
            raise self.recover_error
        return self.recovered
