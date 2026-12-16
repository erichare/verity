"""The central scorer config + drift guard."""

from __future__ import annotations

import dataclasses

import pytest

from verity.decision.scorer_config import (
    DEFAULT_SCORER_CONFIG,
    ScorerConfig,
    ScorerConfigDrift,
    check_scorer_drift,
)


def test_default_matches_deployed_constants():
    c = DEFAULT_SCORER_CONFIG
    assert (c.lambda_s, c.lambda_c) == (4e-6, 250e-6)
    assert c.cmr_corr == 0.3 and tuple(c.cmr_tol) == (20.0, 20.0, 6.0)
    assert (c.cmr_1d_corr, c.cmr_1d_lag) == (0.5, 10.0)
    assert c.name == "bullet-contrast"


def test_config_hash_is_stable_and_sensitive():
    h = DEFAULT_SCORER_CONFIG.config_hash
    assert h == ScorerConfig().config_hash  # deterministic across instances
    assert dataclasses.replace(DEFAULT_SCORER_CONFIG, cmr_corr=0.31).config_hash != h
    assert dataclasses.replace(DEFAULT_SCORER_CONFIG, name="other").config_hash != h


def test_orientation_defaults_to_the_search_and_spectral_keeps_the_old_hash():
    # Every reference and published number from before December 2026 carries this hash.
    legacy = "ea4ddd513b57ce8a3dd117dabc6d539432f7ddfab382c425837ead8199a6e127"
    assert DEFAULT_SCORER_CONFIG.orientation == "search"
    assert ScorerConfig(orientation="spectral").config_hash == legacy
    assert DEFAULT_SCORER_CONFIG.config_hash != legacy
    assert ScorerConfig.from_overrides({"orientation": "spectral"}).config_hash == legacy


def test_orientation_is_validated():
    with pytest.raises(ValueError):
        ScorerConfig(orientation="sideways")
    with pytest.raises(ValueError, match="invalid scorer_config"):
        ScorerConfig.from_overrides({"orientation": "sideways"})


def test_to_dict_is_json_friendly():
    import json

    json.dumps(DEFAULT_SCORER_CONFIG.to_dict())  # must not raise
    assert DEFAULT_SCORER_CONFIG.to_dict()["cmr_tol"] == [20.0, 20.0, 6.0]


def test_drift_silent_when_absent_or_matching(recwarn):
    assert check_scorer_drift(None, reference_name="legacy") is True
    assert check_scorer_drift(DEFAULT_SCORER_CONFIG.config_hash, reference_name="ok") is True
    assert len(recwarn) == 0


def test_drift_warns_by_default():
    with pytest.warns(UserWarning):
        assert check_scorer_drift("deadbeef", reference_name="stale") is False


def test_drift_raises_under_strict(monkeypatch):
    monkeypatch.setenv("VERITY_STRICT_REFERENCE", "1")
    with pytest.raises(ScorerConfigDrift):
        check_scorer_drift("deadbeef", reference_name="stale")
