from hypothesis import settings


def test_project_hypothesis_defaults_use_150_randomized_examples():
    assert settings.default.max_examples == 150
    assert settings.default.derandomize is False


def test_local_example_limit_inherits_other_project_settings():
    local = settings(max_examples=10)
    assert local.max_examples == 10
    assert local.derandomize is False
    assert settings.default.max_examples == 150
