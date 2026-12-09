"""The run profile: which provider, client, models and restrictions a run uses."""
import json

import pytest

from application.agent import RoleSettings, RunProfile


def make_profile():
    return RunProfile(
        provider="gemini", client="api", endpoint="https://generativelanguage.googleapis.com",
        restrictions="e2-v1",
        roles={"po": RoleSettings("gemini-3.8-flash", "low"),
               "developer": RoleSettings("gemini-3.8-flash")})


def test_profile_converts_to_a_plain_json_dict():
    assert json.loads(json.dumps(make_profile().to_dict())) == {
        "provider": "gemini", "client": "api",
        "endpoint": "https://generativelanguage.googleapis.com", "restrictions": "e2-v1",
        "roles": {"po": {"model": "gemini-3.8-flash", "effort": "low"},
                  "developer": {"model": "gemini-3.8-flash", "effort": None}}}


def test_profile_survives_a_round_trip_through_json():
    profile = make_profile()

    assert RunProfile.from_dict(json.loads(json.dumps(profile.to_dict()))) == profile


def test_profile_without_an_endpoint_or_roles_is_valid():
    profile = RunProfile(provider="claude", client="claude", restrictions="e2-v1")

    assert profile.to_dict() == {"provider": "claude", "client": "claude", "endpoint": None,
                                 "restrictions": "e2-v1", "roles": {}}
    assert RunProfile.from_dict(profile.to_dict()) == profile


def test_profile_is_frozen():
    with pytest.raises(AttributeError):
        make_profile().provider = "codex"


def test_profile_does_not_mutate_when_the_source_dict_changes():
    data = make_profile().to_dict()
    profile = RunProfile.from_dict(data)
    data["roles"]["po"]["model"] = "other"

    assert profile.roles["po"].model == "gemini-3.8-flash"
