from hypothesis import settings


def test_project_hypothesis_defaults_use_200_deterministic_examples():
    assert settings.default.max_examples == 200
    assert settings.default.derandomize is True


def test_local_example_limit_inherits_other_project_settings():
    local = settings(max_examples=10)
    assert local.max_examples == 10
    assert local.derandomize is True
    assert settings.default.max_examples == 200
