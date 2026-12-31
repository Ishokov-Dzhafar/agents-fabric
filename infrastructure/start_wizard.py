"""The questions of the console's `/start`: the task and the profile of a new run.

It only reads and prints; the start itself, with all its checks, is the caller's."""
import os
from pathlib import Path

from application.agent import AgentError, RoleSettings
from application.model_options import REVIEWER_ONLY
from infrastructure import model_options
from infrastructure.interactive_views import printable, shown_path
from infrastructure.llm import config as llm_config


def show(lines):
    for line in lines:
        print(printable(line))


def collect(ask, projects, discard_input):
    """The chosen (project, feature, request, provider, client, RoleSettings), or None when there
    is nothing to start. `ask(message)` reads one line; `projects` are the saved project paths.
    `discard_input()` drops what was typed ahead, so only an answer to the summary starts.
    AgentError: the policy or the model lists cannot be read."""
    def answer(message):
        return ask(f"{message}: ").strip()

    numbers = {str(number): path for number, path in enumerate(projects, 2)}  # as `/projects`
    for number, path in numbers.items():
        print(f"{number}  {shown_path(path)}")
    if not (chosen := answer("Project (number or path)")):
        return None
    project = str(Path(numbers.get(chosen, os.path.expanduser(chosen))).resolve())
    if not (feature := answer("Feature")) or not (request := answer("Request")):
        return None
    policy = llm_config.load_policy(project)
    if not (provider := answer(f"Provider ({printable(', '.join(policy.providers))})")):
        return None
    clients = ", ".join(llm_config.CLIENTS.get(provider, ()))
    if not (client := answer(f"Client ({clients})" if clients else "Client")):
        return None
    if client == "api":
        print(REVIEWER_ONLY)
        return None
    show(model_options.model_lines(project))
    if not (model := answer("Model")):
        return None
    try:
        model_options.declared_levels(provider, client, model)
    except AgentError as exc:  # no level to choose: what the adapter applies is saved
        effort = llm_config.APPLIED_EFFORT.get(provider)
        shown_effort = effort or f"unknown: {exc}"
    else:
        show(model_options.effort_lines(project, model))
        if not (effort := answer("Effort")):
            return None
        shown_effort = effort
    print(f"Project: {shown_path(project)}")
    show([f"Feature: {feature}", f"Request: {request}", f"Provider: {provider}",
          f"Client: {client}", f"Model: {model}", f"Effort: {shown_effort}"])
    discard_input()
    if answer("Start (yes|no)") != "yes":
        return None
    return project, feature, request, provider, client, RoleSettings(model, effort)
