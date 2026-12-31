"""The boundary between two agent calls: the pending profile of a thread (control.sqlite) is
admitted again and saved as the thread's profile before the next call is made."""
import os
from functools import partial

from application.agent import AgentError, ErrorCategory, RunProfile
from infrastructure import bootstrap, run_control
from infrastructure.llm import config


class ProfileBlocked(AgentError):
    """The pending profile may not be used: no call is made until the human changes something."""


def admit(project, profile):
    """Raise unless the project's policy and the factory admit the profile now."""
    policy = config.load_policy(project)
    config.check_run(policy, profile)
    bootstrap.check_cli_admission(policy, profile, os.environ, catalog=bootstrap.codex_catalog)
    bootstrap.check_adapter(profile.provider)


def take_pending(thread, project, role):
    """(profile, agent) of the pending choice, which the thread has from now on; None without
    one. A choice accepted during the admission is admitted instead of the one it replaced."""
    while True:
        revision, pending = run_control.control_state(thread)
        if not pending:
            return None
        profile = RunProfile.from_dict(pending)
        try:
            if profile.client == "api" or role not in profile.roles:
                raise config.denied(f"it does not run the role {role}")
            admit(project, profile)
        except AgentError as exc:  # also an outage: a pause would leave the choice unexplained
            raise ProfileBlocked(f"the pending profile is not applied: {exc}",
                                 category=ErrorCategory.POLICY) from None
        agent = bootstrap.local_ports(profile).agent
        save = partial(bootstrap.save_profile, thread, pending)
        if run_control.clear_pending(thread, revision, apply=save):
            return profile, agent
