"""Property-based tests of the command line: only the forms in USAGE get past the format check."""
import io
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from infrastructure import bootstrap
from infrastructure.llm.config import Policy
from orchestrator import __main__ as cli

# The grammar, restated from USAGE and design §12 on purpose: not read from the code under test.
COMMANDS = ["start", "resume", "retry", "status"]
REPLIES = ["accept", "reject", "rework", "answer"]
# Every character str.isspace() takes: Unicode White_Space and the separators U+001C..U+001F.
SPACES = ("\t\n\v\f\r\x1c\x1d\x1e\x1f \x85\xa0       "
          "         　")

# derandomize: the same code and versions try the same inputs, so a red build can be repeated.
# deadline=None: a slow disk must not fail a test.
SETTINGS = settings(derandomize=True, deadline=None)

anything = st.text(max_size=8)
blank = st.text(alphabet=SPACES, max_size=4)
# A non-blank argument: at least one letter, digit, punctuation mark or symbol.
word = st.builds("{}{}{}".format, anything,
                 st.characters(categories=("L", "N", "P", "S")), anything)


def not_one_of(words):
    """Any argument but these words, their wrong-case and padded spellings included."""
    near = [changed for w in words
            for changed in (w.upper(), w.title(), f" {w}", f"{w} ", f"{w}\n", f"{w}\0",
                            w[:-1], w + w[-1], f"--{w}")]
    return st.one_of(st.sampled_from(near), anything).filter(lambda s: s not in words)


def form(*parts):
    return st.tuples(*(st.just(p) if isinstance(p, str) else p for p in parts)).map(list)


# The feature slug of `start` must be a plain branch name (domain.guards).
slug = st.from_regex(r"[A-Za-z0-9][A-Za-z0-9._-]{0,20}", fullmatch=True).filter(
    lambda text: not text.endswith(".lock") and ".." not in text)
fixed_length = st.one_of(  # forms that take no further words
    form("start", word, slug, word),
    form("resume", word, "accept"),
    form("resume", word, "answer", word),
    form(st.sampled_from(["retry", "status"]), word),
)
rework = st.builds(lambda thread, comment: ["resume", thread, "rework", *comment],
                   word, st.lists(anything, max_size=4))
reject = st.builds(lambda thread, comment: ["resume", thread, "reject", *comment],
                   word, st.lists(anything, max_size=4))
accept_ids = st.builds(lambda thread, ids: ["resume", thread, "accept", *ids],
                       word, st.lists(word, min_size=1, max_size=3))
well_formed = st.one_of(fixed_length, rework, reject, accept_ids)


@st.composite
def blanked(draw):
    """A well-formed command with one required argument blank."""
    argv = draw(well_formed)
    if argv[0] == "start":
        required = [1, 2, 3]
    elif argv[0] == "resume" and argv[2] == "answer":
        required = [1, 3]
    else:
        required = [1]
    argv[draw(st.sampled_from(required))] = draw(blank)
    return argv


@st.composite
def truncated(draw):
    """A well-formed command cut short of its required arguments."""
    argv = draw(well_formed)
    cuts = range(len(argv))
    if argv[0] == "resume":  # `resume <thread>` alone is the paused-run form, not malformed
        cuts = [n for n in range(3 if argv[2] != "answer" else 4) if n != 2]
    return argv[:draw(st.sampled_from(cuts))]


malformed = st.one_of(
    st.just([]),
    st.builds(lambda first, rest: [first, *rest],
              not_one_of(COMMANDS), st.lists(anything, max_size=5)),
    well_formed.flatmap(lambda argv: not_one_of(COMMANDS).map(lambda c: [c, *argv[1:]])),
    st.builds(lambda thread, reply, rest: ["resume", thread, reply, *rest],
              word, not_one_of(REPLIES), st.lists(anything, max_size=3)),
    st.builds(lambda argv, extra: argv + extra,
              fixed_length.filter(lambda argv: argv[2:3] != ["accept"]),
              st.lists(anything, min_size=1, max_size=3)),
    truncated(),
    blanked(),
)


class UntouchablePorts:
    """Records every use: a rejected command must not get as far as asking for a method."""

    def __init__(self):
        self.used = []

    def __getattr__(self, name):
        self.used.append(name)
        raise AssertionError(f"ports.{name} used")


def run(argv, ports):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv, ports=ports)
    return code, out.getvalue(), err.getvalue()


# pytest's function-scoped fixtures are shared by all examples of a test, so each example makes
# its own directory and patches instead of using tmp_path, monkeypatch and capsys.
@settings(SETTINGS, max_examples=500)
@given(argv=malformed, pass_ports=st.booleans())
def test_malformed_command_prints_usage_and_does_nothing(argv, pass_ports):
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
        root = Path(tmp)
        cwd = root / "cwd"
        cwd.mkdir()
        patch.chdir(cwd)
        patch.setenv("FACTORY_RUNS_DIR", str(root / "runs"))
        patch.setenv("FACTORY_LOGS_DIR", str(root / "logs"))
        ports, built = UntouchablePorts(), []
        patch.setattr(bootstrap, "LocalPorts", lambda: built.append(True) or ports)

        result = run(argv, ports if pass_ports else None)

        assert result == (2, "", cli.USAGE + "\n")
        assert list(root.iterdir()) == [cwd]  # neither the runs nor the logs directory
        assert list(cwd.iterdir()) == []
        assert built == []
        assert ports.used == []


@SETTINGS
@given(argv=well_formed)
def test_well_formed_command_passes_the_format_check(argv):
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
        patch.setenv("FACTORY_RUNS_DIR", str(Path(tmp) / "runs"))
        patch.setenv("FACTORY_LOGS_DIR", str(Path(tmp) / "logs"))
        reached = []
        # The project is a random word here: the choice of the provider is tested elsewhere.
        patch.setattr(cli.llm_config, "load_policy", lambda project: Policy())
        # Stop right after the check: what a command then does is tested elsewhere.
        patch.setattr(cli, "execute",
                      lambda args, thread, graph, ports, profile: reached.append(args) or 0)

        result = run(argv, object())

        assert result == (0, "", "")
        assert reached == [argv]


KNOWN_PROVIDERS = ["claude", "codex", "gemini", "deepseek", "ollama"]


@settings(SETTINGS, max_examples=300)
@given(name=anything.filter(lambda text: text not in KNOWN_PROVIDERS), pass_ports=st.booleans())
def test_an_unknown_provider_is_refused_before_anything_is_used(name, pass_ports):
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as patch:
        root = Path(tmp)
        patch.setenv("FACTORY_RUNS_DIR", str(root / "runs"))
        patch.setenv("FACTORY_LOGS_DIR", str(root / "logs"))
        patch.delenv("FACTORY_CALLER", raising=False)
        ports, built = UntouchablePorts(), []
        patch.setattr(bootstrap, "LocalPorts", lambda **kwargs: built.append(True) or ports)

        code, out, err = run(["start", "--provider", name, str(root), "slug", "request"],
                             ports if pass_ports else None)

        assert (code, out) == (2, "")
        assert err == "unknown provider\n"
        assert list(root.iterdir()) == []
        assert built == [] and ports.used == []
