"""What `/model` and `/effort` of the console print: application/model_options.py with the real
policy, pinned catalog and qualification records, all read again on each call. No agent runs."""
import json
import os
from functools import cache

from application.agent import AgentError
from application.model_options import effort_choices, model_choices
from infrastructure import bootstrap
from infrastructure.llm import codex, config, qualification


def candidates(policy):
    """(provider, client, model) of the factory's CLI lists and the project's API reviewers."""
    cli = [(provider, client, model) for provider, client, allowed in policy.cli_models
           for model in allowed]
    return cli + [(provider, "api", model) for provider, model in policy.models]


def checks(policy):
    """The rules of a CLI model, in the order their reasons are reported."""
    version = cache(bootstrap.cli_version)  # one call of each client for this query

    def support(profile, model):
        bootstrap.check_adapter(profile.provider)
        if profile.provider == "codex":
            codex.read_catalog(model)

    def allowed(profile, model):
        config.check_run(policy, profile, {**os.environ, "FACTORY_MODEL": model})

    def admitted(profile, model):
        qualification.admit(profile, bootstrap.qualification_store(), bootstrap.now(),
                            model=model, version=version(profile.client))

    return support, allowed, admitted


def line(choice):
    name = f"{choice.provider}/{choice.client}  {choice.model}"
    if choice.effort:
        name += f"  {choice.effort}"
    state = "available" if choice.reason is None else f"unavailable: {choice.reason}"
    return f"{name}  {state}"


def model_lines(project):
    policy = config.load_policy(project)
    found = model_choices(candidates(policy), checks(policy))
    return [line(choice) for choice in found] or ["No model is declared for this project"]


def declared_levels(provider, client, model):
    """The effort levels of the claude client, or those the pinned Codex metadata declares;
    AgentError when support is unknown."""
    if client == "api":
        raise config.denied("the api client sends no effort")
    if provider == "claude":
        return list(config.CLAUDE_EFFORTS)
    if provider != "codex":
        raise config.denied(f"which levels the model takes in the {client} client is unknown")
    metadata = json.loads(codex.read_catalog(model))
    return [level["effort"] for level in metadata["supported_reasoning_levels"]]


def effort_lines(project, model):
    policy = config.load_policy(project)
    lines = []
    for candidate in candidates(policy):
        if candidate[2] != model:
            continue
        try:
            levels = declared_levels(*candidate)
        except AgentError as exc:
            lines.append(f"{candidate[0]}/{candidate[1]}  {model}  no effort can be chosen: {exc}")
            continue
        lines += map(line, effort_choices(candidate, levels, checks(policy)))
    return lines or [f"No effort level for {model}; /model lists the models"]
