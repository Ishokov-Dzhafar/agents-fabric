"""UT-14 Stage B: the qualification record of a CLI profile is keyed by model and client version.

Design these tests pin (human-approved 2026-12-13):

- `record_path`, `record_result`, `admit`, `qualify_evals` and `qualify_self_test` take the
  optional keywords `model` and `version`. With both None the record is byte-for-byte the one of
  today (API records stay valid). With them, another model or another version is another record,
  so `admit` refuses it as not qualified. The record stores "model" and "client_version".
- Staleness (MAX_AGE) and both kinds (self_test, evals) are required as before.
- `qualified_models(profile, models, store, now, version)` returns the models that `admit`
  accepts at that version, in the given order.
"""
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest
from test_provider_qualification import FakeClient

from application.agent import AgentError, ErrorCategory, RoleSettings, RunProfile
from infrastructure.llm.qualification import (
    MAX_AGE,
    admit,
    build_fixture,
    qualified_models,
    qualify_evals,
    qualify_self_test,
    record_path,
    record_result,
)

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
PROFILE = RunProfile("claude", "claude", "e2-v1")
MODEL, OTHER, V1, V2 = "claude-fake-1", "claude-fake-2", "1.0.0", "1.1.0"


def qualify(store, model=MODEL, version=V1, at=NOW, profile=PROFILE):
    record_result(store, profile, "self_test", True, at, model=model, version=version)
    record_result(store, profile, "evals", True, at, model=model, version=version)


def denied(store, model=MODEL, version=V1, now=NOW):
    with pytest.raises(AgentError) as caught:
        admit(PROFILE, store, now, model=model, version=version)
    assert caught.value.category is ErrorCategory.POLICY
    return str(caught.value)


def test_the_same_model_and_version_are_admitted(tmp_path):
    qualify(tmp_path)

    admit(PROFILE, tmp_path, NOW + timedelta(minutes=1), model=MODEL, version=V1)


def test_another_model_is_not_admitted(tmp_path):
    qualify(tmp_path)

    assert "not qualified" in denied(tmp_path, model=OTHER)


def test_another_client_version_is_not_admitted(tmp_path):
    qualify(tmp_path)

    assert "not qualified" in denied(tmp_path, version=V2)


def test_a_record_with_model_does_not_admit_a_call_without_it(tmp_path):
    qualify(tmp_path)

    with pytest.raises(AgentError):
        admit(PROFILE, tmp_path, NOW)


def test_a_stale_record_is_not_admitted(tmp_path):
    qualify(tmp_path)

    denied(tmp_path, now=NOW + MAX_AGE + timedelta(seconds=1))


def test_both_kinds_are_required(tmp_path):
    record_result(tmp_path, PROFILE, "self_test", True, NOW, model=MODEL, version=V1)
    denied(tmp_path)
    record_result(tmp_path, PROFILE, "evals", False, NOW, model=MODEL, version=V1)
    denied(tmp_path)


def test_the_path_depends_on_model_and_version(tmp_path):
    paths = {record_path(tmp_path, PROFILE, model=m, version=v)
             for m, v in [(MODEL, V1), (OTHER, V1), (MODEL, V2)]}

    assert len(paths) == 3


def test_without_model_and_version_the_record_path_is_the_one_of_today(tmp_path):
    key = json.dumps(PROFILE.to_dict(), sort_keys=True).encode()
    legacy = tmp_path / f"{hashlib.sha256(key).hexdigest()[:24]}.json"

    assert record_path(tmp_path, PROFILE) == legacy
    assert record_path(tmp_path, PROFILE, model=None, version=None) == legacy


def test_without_model_and_version_the_record_has_no_such_fields(tmp_path):
    record_result(tmp_path, PROFILE, "self_test", True, NOW)
    record_result(tmp_path, PROFILE, "evals", True, NOW)

    data = json.loads(record_path(tmp_path, PROFILE).read_text())
    assert "model" not in data and "client_version" not in data
    admit(PROFILE, tmp_path, NOW)


def test_the_record_stores_the_model_and_the_client_version(tmp_path):
    qualify(tmp_path)

    data = json.loads(record_path(tmp_path, PROFILE, model=MODEL, version=V1).read_text())
    assert data["model"] == MODEL and data["client_version"] == V1


def test_the_refusal_does_not_name_the_model_or_version(tmp_path):
    message = denied(tmp_path, model="requested-private-model", version="9.9.9")

    assert "requested-private-model" not in message and "9.9.9" not in message


def test_qualify_evals_records_under_model_and_version(tmp_path):
    qualify_evals(PROFILE, ["PASS", "PASS"], tmp_path, NOW, model=MODEL, version=V1)

    data = json.loads(record_path(tmp_path, PROFILE, model=MODEL, version=V1).read_text())
    assert data["evals"]["passed"] is True and data["model"] == MODEL
    assert not record_path(tmp_path, PROFILE).exists()


def test_qualify_self_test_records_under_model_and_version(tmp_path):
    fixture = build_fixture(tmp_path / "sandbox")
    store = tmp_path / "store"

    result = qualify_self_test(PROFILE, FakeClient(fixture), fixture, store, NOW,
                               model=MODEL, version=V1)

    assert result.passed
    data = json.loads(record_path(store, PROFILE, model=MODEL, version=V1).read_text())
    assert data["self_test"]["passed"] is True and data["client_version"] == V1
    assert not record_path(store, PROFILE).exists()


def test_qualified_models_keeps_the_order_and_only_the_admitted(tmp_path):
    qualify(tmp_path, model="m3")
    qualify(tmp_path, model="m1")
    qualify(tmp_path, model="m2", version=V2)

    found = qualified_models(PROFILE, ["m1", "m2", "m3", "m4"], tmp_path, NOW, V1)

    assert found == ["m1", "m3"]


def test_qualified_models_is_empty_when_nothing_is_qualified(tmp_path):
    assert list(qualified_models(PROFILE, ["m1", "m2"], tmp_path, NOW, V1)) == []


def test_qualified_models_skips_a_stale_model(tmp_path):
    qualify(tmp_path, model="m1", at=NOW - MAX_AGE - timedelta(days=1))
    qualify(tmp_path, model="m2")

    assert list(qualified_models(PROFILE, ["m1", "m2"], tmp_path, NOW, V1)) == ["m2"]


@pytest.mark.parametrize("keys", [{"model": MODEL}, {"version": V1}])
def test_a_half_key_is_a_programming_error(tmp_path, keys):
    with pytest.raises(ValueError):
        record_path(tmp_path, PROFILE, **keys)
    with pytest.raises(ValueError):
        admit(PROFILE, tmp_path, NOW, **keys)


def with_efforts(provider, efforts, model=MODEL):
    roles = {role: RoleSettings(model, effort) for role, effort in efforts.items()}
    return RunProfile(provider, provider, "e2-v1", None, roles)


def refusal(store, profile):
    with pytest.raises(AgentError) as caught:
        admit(profile, store, NOW, model=MODEL, version=V1)
    assert caught.value.category is ErrorCategory.POLICY
    return str(caught.value)


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_a_record_without_roles_admits_the_model_at_any_effort(tmp_path, provider, effort):
    qualify(tmp_path, profile=RunProfile(provider, provider, "e2-v1"))

    admit(with_efforts(provider, {"po": effort, "qa": "low"}), tmp_path, NOW,
          model=MODEL, version=V1)


def test_a_record_without_roles_admits_no_other_model(tmp_path):
    qualify(tmp_path)

    assert refusal(tmp_path, with_efforts("claude", {"po": "high"}, "other-model"))


def test_a_failed_record_without_roles_admits_no_effort(tmp_path):
    for kind, passed in (("self_test", True), ("evals", False)):
        record_result(tmp_path, PROFILE, kind, passed, NOW,
                                    model=MODEL, version=V1)

    assert refusal(tmp_path, with_efforts("claude", {"po": "high"}))


def test_a_record_of_an_effort_admits_neither_the_model_alone_nor_another_level(tmp_path):
    qualify(tmp_path, profile=with_efforts("claude", {"po": "high"}))

    admit(with_efforts("claude", {"po": "high"}), tmp_path, NOW, model=MODEL, version=V1)
    assert denied(tmp_path)
    assert refusal(tmp_path, with_efforts("claude", {"po": "low"}))
