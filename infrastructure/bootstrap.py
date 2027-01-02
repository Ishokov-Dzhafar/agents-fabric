"""Wiring of the application: the real ports and the graph with its SQLite checkpoints."""
import json
import os
import sqlite3
import uuid
from contextlib import closing, contextmanager, suppress
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from application.agent import AgentError, ErrorCategory, RunProfile
from application.graph import build_graph
from infrastructure import process
from infrastructure.llm import codex, qualification
from infrastructure.llm.anthropic_messages import AnthropicMessagesAdapter
from infrastructure.llm.api_reviewer import ApiReviewerAgent
from infrastructure.llm.config import API_ROLE, check_cli_model, check_effort, denied
from infrastructure.llm.gemini_api import GeminiApiAdapter
from infrastructure.llm.openai_chat import OpenAIChatAdapter
from infrastructure.llm.transport import make_transport
from infrastructure.local_ports import LocalPorts
from infrastructure.paths import REPO_ROOT

ADAPTERS = ("claude", "codex")  # the providers that have an AgentPort implementation
# The providers with an API client (client "api") and the transport of each.
API_PROVIDERS = {"claude": "anthropic", "codex": "openai", "gemini": "gemini"}
API_ADAPTERS = {"anthropic": AnthropicMessagesAdapter, "openai": OpenAIChatAdapter,
                "gemini": GeminiApiAdapter}


def now():
    """The clock of the saved times: aware UTC."""
    return datetime.now(UTC)


def new_thread_id():
    return uuid.uuid4().hex[:8]


def runs_dir():
    """The trusted folder of the saved runs."""
    runs = Path(os.environ.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs"))
    runs.mkdir(parents=True, exist_ok=True)
    return runs


FAILURES = "CREATE TABLE IF NOT EXISTS failures (thread TEXT PRIMARY KEY, updated_at TEXT NOT NULL)"


def record_failure(thread):
    """Save when a node of the thread failed: the graph wrote no state for it (control.sqlite).
    The time never goes back. A store that cannot be written must not replace the failure."""
    at = now().isoformat(timespec="microseconds")
    with suppress(sqlite3.Error), closing(sqlite3.connect(runs_dir() / "control.sqlite")) as db, db:
        db.execute(FAILURES)
        db.execute("INSERT INTO failures VALUES (?, ?) ON CONFLICT (thread) DO UPDATE SET "
                   "updated_at = max(updated_at, excluded.updated_at)", (thread, at))


def control_rows(table, query, args=()):
    """Rows of a table of control.sqlite, none while it does not exist; reading creates nothing."""
    store = runs_dir() / "control.sqlite"
    if not store.exists():
        return []
    with closing(sqlite3.connect(store)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (table,)).fetchone():
            return []
        return db.execute(query, args).fetchall()


def failure_times():
    """The time of the latest failure by thread ID."""
    return dict(control_rows("failures", "SELECT thread, updated_at FROM failures"))


def request_times():
    """The time of the latest accepted control request by thread ID."""
    return dict(control_rows(
        "profiles", "SELECT thread, updated_at FROM profiles WHERE updated_at IS NOT NULL"))


@contextmanager
def checkpoints():
    """The SQLite checkpoint saver, .runs/orchestrator.sqlite."""
    runs = runs_dir()
    with SqliteSaver.from_conn_string(str(runs / "orchestrator.sqlite")) as saver:
        yield saver


@contextmanager
def open_graph(ports=None):
    """The graph on `ports` (default: LocalPorts), its state in .runs/orchestrator.sqlite."""
    ports = ports or LocalPorts()
    with checkpoints() as saver:
        yield build_graph(ports, saver, clock=now)


def saved_snapshot(thread):
    """The latest checkpoint of a thread as the graph reads it. No port is built or used."""
    with checkpoints() as saver:
        return build_graph(None, saver).get_state({"configurable": {"thread_id": thread}})


def saved_state(thread):
    """The saved state of a thread; empty for an unknown one. No port is built or used."""
    return saved_snapshot(thread).values


def owner_generation(thread):
    """How many times an executor has recorded itself for the thread (control.sqlite)."""
    rows = control_rows(
        "generations", "SELECT generation FROM generations WHERE thread = ?", (thread,))
    return rows[0][0] if rows else 0


def card_version(snapshot, generation=None):
    """What must be unchanged to act on a shown card. A profile is saved into its checkpoint
    (`save_profile`), so the checkpoint id alone does not tell; an executor that was lost may
    have saved neither, only its owner generation (default: the current one)."""
    config = snapshot.config["configurable"]
    if generation is None:
        generation = owner_generation(config["thread_id"])
    return config["checkpoint_id"], snapshot.values.get("profile"), generation


def save_profile(thread, profile):
    """Replace the run profile and `updated_at` in the latest checkpoint of a thread, in one
    transaction. The checkpoint keeps its id, so the waiting gate, the task error and the human's
    reply saved against it stay: `update_state` would start a new checkpoint without them."""
    config = {"configurable": {"thread_id": thread, "checkpoint_ns": ""}}
    with checkpoints() as saver:
        saved = saver.get_tuple(config)
        checkpoint = saved.checkpoint
        values, versions = checkpoint["channel_values"], checkpoint["channel_versions"]
        values["profile"] = profile
        values["updated_at"] = max(now().isoformat(timespec="microseconds"),
                                   values.get("updated_at") or "")
        for key in ("profile", "updated_at"):
            # the next step drops a value without a version (a thread saved before the key)
            versions.setdefault(key, max(versions.values()))
            # a step that crashed leaves its update pending, applied over the saved value
            saver.conn.execute(
                "UPDATE writes SET type = ?, value = ? WHERE thread_id = ? AND "
                "checkpoint_ns = '' AND checkpoint_id = ? AND channel = ?",
                (*saver.serde.dumps_typed(values[key]), thread, checkpoint["id"], key))
        saver.put(saved.parent_config or config, checkpoint, saved.metadata, {})  # commits


# a context, not a parameter: tests replace `saved_states` with functions that take none
ONLY_THREAD = ContextVar("only_thread", default=None)


@contextmanager
def one_thread(thread):
    """Inside the block `saved_states` reads only this thread; None reads every one."""
    token = ONLY_THREAD.set(thread)
    try:
        yield
    finally:
        ONLY_THREAD.reset(token)


class SavedStates(dict):
    """Saved states by thread ID. One left out by `one_thread` is read when it is asked for."""

    def __missing__(self, thread):
        found = read_states(thread)
        if thread not in found:
            raise KeyError(thread)
        return found[thread]


def saved_states():
    """The latest saved state of every thread (see `one_thread`), by thread ID, its
    `updated_at` the latest of the workflow's, the last failure's and the last control request's;
    `paused` is set for a thread stopped at a safe boundary. No port is built or used."""
    return read_states(ONLY_THREAD.get())


def read_states(only):
    """`saved_states` of the thread `only`, of every thread if it is None."""
    with checkpoints() as saver:
        graph = build_graph(None, saver)
        with saver.cursor(transaction=False) as cursor:  # saver.list reads every checkpoint
            cursor.execute("SELECT DISTINCT thread_id FROM checkpoints "
                           "WHERE ?1 IS NULL OR thread_id = ?1", (only,))
            threads = [thread for (thread,) in cursor.fetchall()]
        states = SavedStates((thread, graph.get_state({"configurable": {"thread_id": thread}}))
                             for thread in threads)
    for thread, at in [*failure_times().items(), *request_times().items()]:
        if thread in states:
            values = states[thread].values
            states[thread] = states[thread]._replace(
                values={**values, "updated_at": max(at, values.get("updated_at") or "")})
    for (thread,) in control_rows("paused", "SELECT thread FROM paused"):
        if thread in states and states[thread].next and not states[thread].interrupts:
            states[thread] = states[thread]._replace(
                values={**states[thread].values, "paused": True})
    return states


def check_adapter(provider):
    """Raise unless the provider has an AgentPort implementation."""
    if provider not in ADAPTERS:
        raise AgentError(f"no adapter for provider {provider!r} yet",
                         category=ErrorCategory.UNAVAILABLE)


def qualification_store(env=None):
    """Where the qualification records live: never inside a role workspace."""
    env = os.environ if env is None else env
    if env.get("FACTORY_QUALIFICATION_DIR"):
        return Path(env["FACTORY_QUALIFICATION_DIR"])
    return Path(env.get("FACTORY_RUNS_DIR", REPO_ROOT / ".runs")) / "qualification"


def is_qualified(profile, env=None, now=None):
    """Whether the profile is admitted by its qualification record; never raises."""
    try:
        qualification.admit(profile, qualification_store(env), now or datetime.now(UTC))
    except AgentError:
        return False
    return True


def cli_version(client, run=process.run):
    """The version a CLI client reports, as the key of its qualification. Fails closed."""
    try:
        version = run([client, "--version"], timeout=30).stdout.strip()
    except (OSError, process.CalledProcessError, process.TimeoutExpired):
        raise denied("the client version cannot be determined") from None
    if not version:
        raise denied("the client version cannot be determined")
    return version


def codex_catalog(run=process.run):
    """The model slugs the Codex client bundles, or None if they cannot be read."""
    try:
        models = json.loads(run(["codex", "debug", "models", "--bundled"], timeout=30).stdout)
        return {entry["slug"] for entry in models["models"]}
    except (OSError, process.CalledProcessError, process.TimeoutExpired, ValueError, TypeError,
            KeyError):
        return None


def check_cli_admission(policy, profile, env, now=None, store=None, version=None, catalog=None):
    """Raise a policy AgentError unless the model saved in the profile, else
    `env["FACTORY_MODEL"]`, is qualified for the CLI client at its current version, if the project
    declares a model list for it, and the saved effort is one the client runs. The message never
    names the requested model; it lists up to 5 qualified models of the list, or says none is."""
    check_cli_model(policy, profile, env)
    for provider, client, allowed in policy.cli_models:
        if (provider, client) == (profile.provider, profile.client):
            break
    else:
        return
    now = now or datetime.now(UTC)
    store = store or qualification_store(env)
    for settings in profile.roles.values():
        check_effort(profile.provider, settings)
    version = version or cli_version(profile.client)
    saved = sorted({settings.model for settings in profile.roles.values()})
    for model in saved or [env["FACTORY_MODEL"]]:
        try:
            qualification.admit(profile, store, now, model=model, version=version)
        except AgentError:
            break
    else:
        return
    bare = replace(profile, roles={})  # each other model would be launched with its own settings
    found = qualification.qualified_models(bare, allowed, store, now, version)[:5]
    message = ("the model is not qualified for this client version; "
               + (f"qualified models: {', '.join(found)}" if found
                  else "none of the allowed models is qualified"))
    try:
        known = catalog() if profile.provider == "codex" and catalog else None
    except Exception:
        known = None
    if known is not None and model not in known:
        message += "; the model is not in the client's catalog"
    raise denied(message)


def available_models(policy, env=None, now=None, store=None, versions=None, catalog=None):
    """For each (provider, client) with a factory list: what is allowed, what is qualified at the
    client version (None if it cannot be read, then nothing is qualified) and, for Codex, the
    sorted catalog of the client (information only, it never qualifies)."""
    now = now or datetime.now(UTC)
    store = store or qualification_store(env)
    versions = versions or cli_version
    found = {}
    for provider, client, allowed in policy.cli_models:
        try:
            version = versions(client)
        except AgentError:
            version = None
        qualified = []
        if version is not None:
            profile = RunProfile(provider, client, "e2-v1")
            qualified = qualification.qualified_models(profile, allowed, store, now, version)
        known = None
        if provider == "codex" and catalog:
            try:
                known = catalog()
            except Exception:
                known = None
        found[provider, client] = {"allowed": list(allowed), "qualified": qualified,
                                   "version": version,
                                   "catalog": None if known is None else sorted(known)}
    return found


def check_profile(profile, env=None, now=None, admit=True):
    """Raise unless the profile can run: a CLI profile needs an adapter, an API profile a
    provider with a driver, a reviewer model and, unless `admit` is false (the evals that
    qualify it), a current qualification."""
    if profile.client != "api":
        return check_adapter(profile.provider)
    if profile.provider not in API_PROVIDERS:
        raise AgentError(f"no adapter for provider {profile.provider!r} yet",
                         category=ErrorCategory.UNAVAILABLE)
    if API_ROLE not in profile.roles:
        raise denied("the api profile has no reviewer model")
    if admit:
        qualification.admit(profile, qualification_store(env), now or datetime.now(UTC))


def local_ports(profile=None, env=None, now=None, admit=True):
    """The real ports for the run profile of a `start`, or the defaults without one. Only
    providers with an adapter are served; an API profile must be qualified first, unless
    `admit` is false (its evals)."""
    if profile is None:
        return LocalPorts()
    check_profile(profile, env, now, admit)
    if profile.client != "api":
        if profile.provider == "codex":
            agent = codex.CodexAgent(profile.roles) if profile.roles else codex.CodexAgent()
            return LocalPorts(agent=agent, profile=profile)
        return LocalPorts(profile=profile)
    transport = make_transport(API_PROVIDERS[profile.provider],
                               os.environ if env is None else env)
    adapter = API_ADAPTERS[API_PROVIDERS[profile.provider]](profile.roles[API_ROLE].model,
                                                           transport)
    return LocalPorts(ApiReviewerAgent(adapter), profile)
