"""The manual live eval workflow (EV-09): a public repository on a personal self-hosted runner.

The workflow is read as text: the project declares no YAML parser.
"""
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / ".github" / "workflows" / "evals.yml"
INPUTS = {"max_cases", "max_tokens", "model", "judge_model"}
INPUT_REF = re.compile(r"\$\{\{[^}]*\binputs\b[^}]*\}\}")


def lines():
    """The lines of the workflow without blank and comment-only ones."""
    text = WORKFLOW.read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def indent(line):
    return len(line) - len(line.lstrip(" "))


def below(source, index):
    """The lines nested under `source[index]`; a list item key starts after its dash."""
    column = indent(source[index])
    if source[index].lstrip().startswith("- "):
        column += 2
    nested = []
    for line in source[index + 1:]:
        if indent(line) <= column:
            break
        nested.append(line)
    return nested


def block(source, key):
    """The lines nested under the only `key:` line of `source`."""
    found = [i for i, line in enumerate(source) if line.strip() == f"{key}:"]
    assert len(found) == 1, f"expected one `{key}:` block"
    return below(source, found[0])


def child_keys(nested):
    assert nested
    column = min(map(indent, nested))
    return [line.strip().split(":")[0] for line in nested if indent(line) == column]


def steps():
    nested = block(lines(), "steps")
    column = min(map(indent, nested))
    found = []
    for line in nested:
        if indent(line) == column and line.lstrip().startswith("- "):
            found.append([line])
        else:
            found[-1].append(line)
    return found


def run_text(step):
    """The shell text of a step's `run:`, inline or block scalar."""
    for index, line in enumerate(step):
        match = re.match(r"\s*(?:- )?run:\s*(.*)$", line)
        if match:
            head = "" if match[1][:1] in ("|", ">") else match[1]
            return "\n".join([head, *(nested.strip() for nested in below(step, index))])
    return ""


def step_with(needle, text=run_text):
    found = [i for i, step in enumerate(steps()) if needle in text(step)]
    assert len(found) == 1, f"expected one step with {needle!r}"
    return found[0]


def env_inputs():
    """{input name: variable} for every `env:` entry that takes one input."""
    source, found = lines(), {}
    for index, line in enumerate(source):
        if re.match(r"\s*(?:- )?env:\s*$", line):
            for entry in below(source, index):
                match = re.match(r"\s*(\w+):\s*\$\{\{\s*inputs\.(\w+)\s*\}\}\s*$", entry)
                if match:
                    found[match[2]] = match[1]
    return found


def evals_command():
    """The `make evals` command with its continuation lines joined."""
    text = run_text(steps()[step_with("make evals")]).replace("\\\n", " ")
    return next(line for line in text.splitlines() if "make evals" in line)


def test_the_only_trigger_is_workflow_dispatch():
    assert child_keys(block(lines(), "on")) == ["workflow_dispatch"]


@pytest.mark.parametrize("trigger", ["pull_request", "pull_request_target", "push", "schedule"])
def test_forbidden_triggers_are_absent(trigger):
    assert not re.search(rf"\b{trigger}\b", "\n".join(block(lines(), "on")))


def test_the_inputs_are_the_four_of_the_contract():
    assert set(child_keys(block(lines(), "inputs"))) == INPUTS


def test_the_job_runs_on_the_evals_runner_only():
    runs_on = [line.strip() for line in lines() if line.strip().startswith("runs-on:")]
    assert runs_on == ["runs-on: [self-hosted, macOS, evals]"]


def test_the_token_can_only_read_contents():
    source = lines()
    assert [line.strip() for line in block(source, "permissions")] == ["contents: read"]
    assert sum("permissions" in line for line in source) == 1


def test_the_job_times_out_after_an_hour():
    found = [line.strip() for line in lines() if "timeout-minutes" in line]
    assert found == ["timeout-minutes: 60"]


def test_inputs_reach_the_job_only_through_env():
    references = [line for line in lines() if INPUT_REF.search(line)]
    assert set(env_inputs()) == INPUTS
    assert len(references) == len(INPUTS)


def test_no_input_is_interpolated_into_a_run_script():
    scripts = [run_text(step) for step in steps()]
    assert any(scripts)
    assert not [script for script in scripts if INPUT_REF.search(script)]


def test_the_models_are_passed_under_the_names_role_evals_reads():
    names = env_inputs()
    assert names.get("model") == "FACTORY_MODEL"
    assert names.get("judge_model") == "FACTORY_JUDGE_MODEL"


@pytest.mark.parametrize("flag, name", [("--max-cases", "max_cases"),
                                        ("--max-tokens", "max_tokens")])
def test_the_limits_reach_make_evals_from_env(flag, name):
    script = run_text(steps()[step_with("make evals")])
    variable = env_inputs()[name]
    assert flag in script
    assert re.search(rf"\$\{{?{variable}\b", script)


def test_the_steps_are_checkout_install_evals_upload():
    order = [step_with("actions/checkout@", "\n".join), step_with("make install"),
             step_with("make evals"), step_with("actions/upload-artifact@", "\n".join)]
    assert order == sorted(order)


def test_make_evals_compares_with_the_live_baseline_and_writes_a_report():
    script = run_text(steps()[step_with("make evals")])
    assert "ARGS=" in evals_command()
    assert "--compare evals/baseline.live.json" in script
    assert re.search(r"--report[ =]|\bREPORT=", script)


def test_the_report_is_uploaded_even_when_the_run_fails():
    script = run_text(steps()[step_with("make evals")])
    report = re.search(r"(?:--report[ =]|\bREPORT=)[\"']?([^\s\"']+)", script)
    assert report
    upload = steps()[step_with("actions/upload-artifact@", "\n".join)]
    stripped = [line.strip().removeprefix("- ") for line in upload]
    assert "if: always()" in stripped or "if: ${{ always() }}" in stripped
    path = next(line for line in stripped if line.startswith("path:"))
    assert Path(report[1]).name in path


@pytest.mark.parametrize("secret", [r"\bsecrets\b", r"github\.token", "GITHUB_TOKEN",
                                    "API_KEY", "OAUTH_TOKEN"])
def test_the_workflow_uses_no_secrets(secret):
    assert not re.search(secret, "\n".join(lines()), re.IGNORECASE)


@pytest.mark.parametrize("bypass", [r"build_image", r"docker\s+(buildx\s+)?build",
                                    r"\byes\s*\|", r"(echo|printf)\s+[\"']?yes\b", r"<<<",
                                    r"\bexpect\b"])
def test_the_workflow_does_not_build_the_image_or_answer_its_prompt(bypass):
    assert not re.search(bypass, "\n".join(lines()))


def dry_run(*assignments):
    """The command `make evals` would run; nothing is executed."""
    dropped = {"MAKEFLAGS", "MAKEOVERRIDES", "MFLAGS", "MAKELEVEL", "ARGS", "CASE", "REPORT",
               "PROVIDER", "CLIENT"}
    env = {key: value for key, value in os.environ.items() if key not in dropped}
    done = subprocess.run(["make", "--no-print-directory", "-n", "evals", *assignments],
                          cwd=REPO, env=env, capture_output=True, text=True, check=True)
    return done.stdout.split()


def test_make_evals_forwards_args_before_the_case_names():
    words = dry_run("ARGS=--max-cases 2 --compare base.json", "REPORT=out.json", "CASE=po-case")
    assert words[1:] == ["scripts/role_evals.py", "--report", "out.json", "--max-cases", "2",
                         "--compare", "base.json", "po-case"]


@pytest.mark.parametrize("document", ["docs/development.md", "docs/security/threat-model.md"])
def test_the_workflow_and_its_runner_are_documented(document):
    text = (REPO / document).read_text(encoding="utf-8")
    assert "evals.yml" in text
    assert "self-hosted" in text


def run_evals_step(tmp_path, max_cases, max_tokens):
    """Run the evals step's script as the runner does, with a `make` that only records its call.

    Returns the exit code and the arguments `make` got, or None when it was not called.
    """
    step = steps()[step_with("make evals")]
    assert not any(re.match(r"\s*(?:- )?run:\s*>", line) for line in step), "use `run: |`"
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "make"
    fake.write_text('#!/bin/sh\nprintf "%s\\0" "$@" > "$MAKE_CALL"\n', encoding="utf-8")
    fake.chmod(0o755)
    names = env_inputs()
    called = tmp_path / "make-call"
    env = {"PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}",
           "MAKE_CALL": str(called), "RUNNER_TEMP": str(tmp_path),
           names["max_cases"]: max_cases, names["max_tokens"]: max_tokens,
           names["model"]: "fake-model", names["judge_model"]: "fake-judge"}
    done = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-c", run_text(step)],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    if not called.exists():
        return done.returncode, None
    return done.returncode, called.read_text(encoding="utf-8").split("\0")[:-1]


@pytest.mark.parametrize("name", ["max_cases", "max_tokens"])
@pytest.mark.parametrize("value", ["$(shell id)", "$(id)", "1; id", "5 --record x", "-1", "1.5",
                                   "abc", " ", "1\n2"])
def test_a_limit_that_is_not_digits_stops_the_run_before_make(tmp_path, name, value):
    limits = {"max_cases": "", "max_tokens": "", name: value}
    code, call = run_evals_step(tmp_path, **limits)
    assert call is None
    assert code != 0


@pytest.mark.parametrize("max_cases, max_tokens", [("", ""), ("5", ""), ("", "1000"),
                                                   ("5", "1000")])
def test_each_limit_flag_is_passed_only_with_a_value(tmp_path, max_cases, max_tokens):
    code, call = run_evals_step(tmp_path, max_cases, max_tokens)
    assert code == 0
    assert call is not None and "evals" in call
    args = next(word for word in call if word.startswith("ARGS=")).removeprefix("ARGS=").split()
    assert "--compare" in args
    for flag, value in (("--max-cases", max_cases), ("--max-tokens", max_tokens)):
        if value:
            assert args.count(flag) == 1
            assert args[args.index(flag) + 1] == value
        else:
            assert flag not in args


def model_input():
    """{key: value} of the `model` input; a block list value becomes a list."""
    nested = block(block(lines(), "inputs"), "model")
    column = min(map(indent, nested))
    found = {}
    for index, line in enumerate(nested):
        if indent(line) == column:
            key, _, value = line.strip().partition(":")
            value = value.strip()
            if value.startswith("["):
                value = [item.strip(" \"'") for item in value.strip("[]").split(",")]
            found[key] = value or [item.strip().removeprefix("- ").strip(" \"'")
                                   for item in below(nested, index)]
    return found


def test_the_model_is_a_required_choice():
    model = model_input()
    assert model.get("required") == "true"
    assert model.get("type") == "choice"


def test_the_model_options_are_the_allowed_claude_cli_models():
    with (REPO / "config" / "llm-models.toml").open("rb") as file:
        allowed = tomllib.load(file)["claude"]["claude"]["allowed"]
    options = model_input().get("options")
    assert isinstance(options, list)
    assert sorted(options) == sorted(allowed)


def test_the_report_artifact_is_kept_for_a_week():
    upload = steps()[step_with("actions/upload-artifact@", "\n".join)]
    assert [line.strip() for line in block(upload, "with")
            if "retention-days" in line] == ["retention-days: 7"]
