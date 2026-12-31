"""The project's policy on AI providers: `[tool.factory.llm]` in its pyproject.toml."""
import ipaddress
import json
import os
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from application.model_options import UNCHECKED_LEVELS, WORKFLOW_ROLES
from infrastructure.llm.gemini_api import SAFE_MODEL
from infrastructure.paths import REPO_ROOT

# Client settings that move a client to another endpoint, by provider.
OVERRIDES = {"claude": ("ANTHROPIC_BASE_URL",), "codex": ("OPENAI_BASE_URL",),
             "gemini": ("GOOGLE_GEMINI_BASE_URL", "GEMINI_BASE_URL"),
             "deepseek": ("DEEPSEEK_BASE_URL",), "ollama": ("OLLAMA_HOST",)}


# Clients of each provider, the usual one first. A provider is not its client.
CLIENTS = {"claude": ("claude", "api"), "codex": ("codex", "api"), "gemini": ("antigravity", "api"),
           "deepseek": ("dsh",), "ollama": ("ollama",)}

# The API clients with a structured driver, and the only role an API profile runs.
API_PROVIDERS = ("claude", "codex", "gemini")
API_ROLE = "reviewer"

# The caller identities a launching agent may declare, and the provider each one stands for.
CALLERS = {"claude": "claude", "codex": "codex", "gemini": "gemini", "deepseek": "deepseek"}


# The factory's own file with the models each CLI client may run. The project cannot set them.
FACTORY_MODELS = REPO_ROOT / "config" / "llm-models.toml"

# The profile of a thread saved before E5, which had no choice of provider.
LEGACY_PROFILE = RunProfile("claude", "claude", "e2-v1")

# The effort each CLI adapter runs when none is chosen; Claude gets none, so its level is unknown.
APPLIED_EFFORT = {"claude": None, "codex": "medium"}
# The `--effort` levels of the claude client (docs/plans/codefab/capabilities.md).
CLAUDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")


def denied(message):
    return AgentError(message, category=ErrorCategory.POLICY)


@dataclass(frozen=True)
class Policy:
    """Which providers a project allows. Without a declared policy only Claude is allowed."""

    providers: tuple[str, ...] = ("claude",)
    endpoints: tuple[str, ...] = ()
    declared: bool = False  # False: the project declares no policy, so nothing but the provider
    models: tuple[tuple[str, str], ...] = ()  # (provider, reviewer model) of the API clients
    cli_models: tuple[tuple[str, str, tuple[str, ...]], ...] = ()  # (provider, client, allowed)


def names(section, key, required):
    value = section.get(key, None if required else [])
    if not (isinstance(value, list) and all(isinstance(item, str) and item for item in value)):
        raise denied(f"the project's policy needs {key} as a list of strings")
    return tuple(value)


def declared_models(section):
    """The (provider, model) pairs of `[tool.factory.llm.models.<provider>.api]`, role reviewer."""
    models = section.get("models", {})
    if not isinstance(models, dict):
        raise denied("the project's policy models must be a table")
    found = []
    for provider, clients in models.items():
        if provider in ("claude", "codex") and isinstance(clients, dict) and provider in clients:
            raise denied("the CLI models are set by the factory, not by the project")
        if provider not in API_PROVIDERS or not isinstance(clients, dict):
            raise denied("the project's policy declares models for an unknown provider")
        for client, roles in clients.items():
            if client != "api" or not isinstance(roles, dict) or set(roles) - {API_ROLE}:
                raise denied("the project's policy declares models only for the api reviewer")
            for model in roles.values():
                if not isinstance(model, str) or not model:
                    raise denied("the project's policy needs each model as a non-empty string")
                if provider == "gemini" and not SAFE_MODEL.fullmatch(model):
                    raise denied("the project's policy needs a Gemini model name that is safe "
                                 "in a URL path")
                found.append((provider, model))
    return tuple(found)


def load_factory_models(path=None):
    """The (provider, client, allowed) lists of the factory file `[claude.claude]` and
    `[codex.codex]` (default `FACTORY_MODELS`). A missing file declares none."""
    path = FACTORY_MODELS if path is None else Path(path)
    try:
        data = tomllib.loads(path.read_bytes().decode())
    except FileNotFoundError:
        return ()
    except (OSError, ValueError):  # a TOML or UTF-8 error is a ValueError
        raise denied("cannot read the factory's model file") from None
    found = []
    for provider, clients in data.items():
        cli = clients.get(provider) if isinstance(clients, dict) else None
        if (provider not in ("claude", "codex") or set(clients) != {provider}
                or not isinstance(cli, dict) or set(cli) != {"allowed"} or not cli["allowed"]):
            raise denied("the factory's model file declares only [claude.claude] and "
                         "[codex.codex], each with a list allowed")
        found.append((provider, provider, names(cli, "allowed", True)))
    return tuple(found)


def load_policy(project):
    cli_models = load_factory_models()
    try:
        data = tomllib.loads((Path(project) / "pyproject.toml").read_text())
    except FileNotFoundError:
        return Policy(cli_models=cli_models)
    except (OSError, ValueError):  # a TOML or UTF-8 error is a ValueError
        raise denied("cannot read the project's pyproject.toml for its provider policy") from None
    section = data.get("tool", {}).get("factory", {}).get("llm")
    if section is None:
        return Policy(cli_models=cli_models)
    if not isinstance(section, dict):
        raise denied("the project's policy [tool.factory.llm] must be a table")
    return Policy(names(section, "providers", True), names(section, "endpoints", False), True,
                  declared_models(section), cli_models)


def parse_endpoint(url):
    """(scheme, host, port, path) of an http(s) endpoint without credentials, query or fragment,
    or None for anything else."""
    if any(ord(char) <= 32 or char in "\\%" for char in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    path = parts.path.rstrip("/")
    if (parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc
            or parts.query or parts.fragment or {".", ".."} & set(path.split("/"))):
        return None
    default_port = 80 if parts.scheme == "http" else 443
    return parts.scheme, parts.hostname.rstrip("."), port or default_port, path


def check_endpoint(policy, url):
    """Raise a policy AgentError unless `url` lies at an allowed endpoint: the same scheme, host
    and port, and the same path or one below it. Also meant for every redirect target."""
    found = parse_endpoint(url)
    if found is not None:
        for allowed in map(parse_endpoint, policy.endpoints):
            if (allowed and found[:3] == allowed[:3]
                    and (found[3] == allowed[3] or found[3].startswith(allowed[3] + "/"))):
                return
    raise denied("the endpoint is not allowed by the project's policy")


def is_local(url):
    found = parse_endpoint(url)
    if found is None:
        return False
    try:
        return ipaddress.ip_address(found[1]).is_loopback
    except ValueError:
        return found[1] == "localhost"


def check_ollama(profile):
    """Ollama may serve cloud models through the local route, so only a local model is allowed."""
    if profile.endpoint is None or not is_local(profile.endpoint):
        raise denied("ollama needs an explicit local endpoint")
    for settings in profile.roles.values():
        if settings.model.endswith(("-cloud", ":cloud")):
            raise denied("ollama model is routed to the cloud, only local models are allowed")


def check_run(policy, profile, env=None):
    """Raise a policy AgentError unless the run profile is allowed, with the client settings of
    `env` (default: the process environment). Call it before any context is read or any process
    is started."""
    if profile.provider not in policy.providers:
        raise denied(f"provider {profile.provider!r} is not allowed by the project's policy")
    if profile.provider == "ollama":
        check_ollama(profile)
    if profile.client == "api" and profile.provider in API_PROVIDERS:
        if set(profile.roles) != {API_ROLE}:
            raise denied("the api profile must carry exactly the reviewer role")
        check_capability(profile, API_ROLE, set(policy.models))
    env = os.environ if env is None else env
    check_cli_model(policy, profile, env)
    if not policy.declared:
        return
    endpoint = profile.endpoint
    for name in OVERRIDES.get(profile.provider, ()):
        override = env.get(name)
        if override:
            override = override if "://" in override else f"http://{override}"
            if endpoint is not None and parse_endpoint(override) != parse_endpoint(endpoint):
                raise denied(f"{name} differs from the endpoint of the run profile")
            endpoint = override
    if endpoint is not None:
        check_endpoint(policy, endpoint)


def pin_model(profile, model):
    """A Claude or Codex CLI profile without role settings, with `model` and the applied effort
    saved for every workflow role. Any other profile, or no model, stays as it is."""
    if (profile.provider not in APPLIED_EFFORT or profile.client != profile.provider
            or profile.roles or not model):
        return profile
    settings = RoleSettings(model, APPLIED_EFFORT[profile.provider])
    return replace(profile, roles=dict.fromkeys(WORKFLOW_ROLES, settings))


def check_effort(provider, settings):
    """Raise a policy AgentError for a saved effort the adapter would not run."""
    if settings.effort is None:
        return
    if provider == "claude":
        runs = CLAUDE_EFFORTS
    elif settings.effort == APPLIED_EFFORT[provider]:
        return
    else:
        from infrastructure.llm.codex import read_catalog  # codex imports this module

        declared = json.loads(read_catalog(settings.model))["supported_reasoning_levels"]
        runs = {level["effort"] for level in declared} - UNCHECKED_LEVELS.keys()
    if settings.effort not in runs:
        raise denied("the effort level of the run profile is not applied by the client yet")


def launch_model(provider, roles, role):
    """The model an adapter launches for `role`: the one saved in the profile's `roles`, else
    FACTORY_MODEL. A profile with settings for other roles only is refused."""
    if not roles:
        return os.environ.get("FACTORY_MODEL", "")
    if role not in roles:
        raise denied("the run profile has no model for this role")
    check_effort(provider, roles[role])
    return roles[role].model


def check_cli_model(policy, profile, env):
    """Raise a policy AgentError unless each model saved in the profile, else
    `env["FACTORY_MODEL"]`, is one the factory allows for the CLI client of the profile. A claude
    or codex CLI profile without a factory list is refused (fail closed). The message never names
    the model."""
    if profile.provider not in ("claude", "codex") or profile.client != profile.provider:
        return
    for provider, client, allowed in policy.cli_models:
        if (provider, client) == (profile.provider, profile.client):
            saved = {settings.model for settings in profile.roles.values()}
            if not (saved or {env.get("FACTORY_MODEL")}) <= set(allowed):
                problem = ("the model of the run (saved from FACTORY_MODEL) is not one the factory "
                           "allows; allowed: " if saved
                           else "set FACTORY_MODEL to a model the factory allows: ")
                raise denied(problem + ", ".join(allowed[:5]))
            return
    raise denied(f"no model list for {profile.provider}: create config/llm-models.toml with the "
                 f"table [{profile.provider}.{profile.provider}] and the key allowed, "
                 "a list of model names")


def check_capability(profile, role, supported):
    """Raise a policy AgentError unless the provider and the model of `role` are one of the
    `supported` (provider, model) pairs. The message never names the model or the endpoint."""
    settings = profile.roles.get(role)
    if settings is None or (profile.provider, settings.model) not in supported:
        raise denied("the provider or model has no structured output support")


def resolve_profile(policy, provider=None, client=None, caller=None):
    """The run profile a `start` asks for. The provider is the explicit `provider`, else the
    one of the `caller` (the identity the launching agent declares), else Claude if the project
    allows it. The client is the explicit `client` or the usual one of the provider."""
    if caller is not None and caller not in CALLERS:
        raise denied("unknown caller identity")
    if provider is None:
        provider = CALLERS[caller] if caller is not None else "claude"
        if caller is None and "claude" not in policy.providers:
            raise denied("claude is not allowed by the project's policy "
                         f"(allowed: {', '.join(policy.providers)}); choose one with --provider")
    if provider not in CLIENTS:
        raise denied("unknown provider")
    if client is not None and client not in CLIENTS[provider]:
        raise denied("unknown client for this provider")
    client = client or CLIENTS[provider][0]
    roles = {}
    if client == "api" and provider in API_PROVIDERS:
        declared = [model for name, model in policy.models if name == provider]
        if not declared:
            raise denied("the api client has no model declared by the project's policy")
        roles = {API_ROLE: RoleSettings(declared[0])}
    return RunProfile(provider, client, "e2-v1", None, roles)
