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


def project_candidates(chosen, numbers):
    path = Path(os.path.expanduser(numbers.get(chosen, chosen)))
    project = path.resolve()
    candidates = [project]
    if not path.is_absolute():
        home_project = (Path.home() / path).resolve()
        if home_project != project:
            candidates.append(home_project)
    return project, [candidate for candidate in candidates if candidate.is_dir()]


def project_path(answer, numbers):
    show(["Use an absolute path, ~/path, or a path relative to the current directory."])
    while chosen := answer(
            "Project (saved number or path, e.g. ~/Documents/projects/notes-backend)"):
        project, candidates = project_candidates(chosen, numbers)
        if not candidates:
            show([f"Project unavailable: {project}. Enter another path or leave empty to cancel."])
            continue
        if len(candidates) == 1:
            candidate = candidates[0]
            if candidate == project:
                return str(candidate)
            show([f"Home-relative project: {candidate}"])
            if answer("Project — use this home-relative path? (yes|no)") == "yes":
                return str(candidate)
            return None
        choices = {str(number): str(path) for number, path in enumerate(candidates, 1)}
        show([f"{number}  {location}" for number, location in choices.items()])
        return choices.get(answer("Project — choose working-directory (1) or home (2)"))
    return None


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
    if not (project := project_path(answer, numbers)):
        return None
    if not (feature := answer("Feature (branch slug, e.g. add-health-endpoint)")) or not (
            request := answer("Request (desired result, e.g. Add GET /health returning JSON)")):
        return None
    policy = llm_config.load_policy(project)
    if not (provider := answer(
            f"Provider (model service, choose {printable(', '.join(policy.providers))})")):
        return None
    clients = ", ".join(llm_config.CLIENTS.get(provider, ()))
    if not (client := answer(
            f"Client (invocation method, {clients}. API is Reviewer-only)" if clients else
            "Client (no CLI launcher for this provider. API is Reviewer-only)")):
        return None
    if client == "api":
        print(REVIEWER_ONLY)
        return None
    show(model_options.model_lines(project))
    if not (model := answer("Model (qualified name for this provider/client from the list above)")):
        return None
    try:
        model_options.declared_levels(provider, client, model)
    except AgentError as exc:  # no level to choose: what the adapter applies is saved
        effort = llm_config.APPLIED_EFFORT.get(provider)
        shown_effort = effort or f"unknown: {exc}"
    else:
        show(model_options.effort_lines(project, model))
        if not (effort := answer(
                "Effort (reasoning level, choose an available level listed above)")):
            return None
        shown_effort = effort
    print(f"Project: {shown_path(project)}")
    show([f"Feature: {feature}", f"Request: {request}", f"Provider: {provider}",
          f"Client: {client}", f"Model: {model}", f"Effort: {shown_effort}"])
    discard_input()
    if answer("Start (yes launches this run, any other answer cancels)") != "yes":
        return None
    return project, feature, request, provider, client, RoleSettings(model, effort)
