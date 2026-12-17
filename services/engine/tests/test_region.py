"""Tests for the striae lean search in verity.region, the default orientation."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter1d

from verity import Surface, bullet_signatures, bullet_traces, land_trace, striation_signature
from verity.compare import _bullet_fields, compare_bullets, comparison_score
from verity.decision import DEFAULT_SCORER_CONFIG, ScorerConfig
from verity.region import (
    bullet_orientation,
    extract_region,
    region_signature,
    striae_axis,
    striae_lean,
)


def _leaning(ny: int, nx: int, lean: float, seed: int = 0, noise: float = 0.05):
    """Striae running down the rows, drifting toward higher columns at ``lean`` degrees.
    Returns the field and the profile the striae carry at the middle row."""
    rng = np.random.default_rng(seed)
    base = gaussian_filter1d(rng.normal(size=3 * nx), 2.5)
    yy, xx = np.mgrid[0:ny, 0:nx].astype(float)
    pos = xx - np.tan(np.radians(lean)) * (yy - (ny - 1) / 2.0) + nx
    z = np.interp(pos, np.arange(base.size), base) + noise * rng.normal(size=(ny, nx))
    return z, base[nx : 2 * nx]


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


@pytest.mark.parametrize("lean", [-13.4, -8.0, 0.0, 2.6, 5.5, 12.0, 14.6])
def test_search_recovers_lean_and_profile(lean):
    z, profile = _leaning(320, 260, lean)
    w = np.ones_like(z)
    assert striae_axis(z, w) == 0
    found, coherence = striae_lean(z, w)
    assert abs(found - lean) <= 0.1
    assert coherence > 0.8
    _, _, prof, (lo, hi), tilt = extract_region(z, w, orientation="search")
    assert tilt == found
    assert _corr(prof[lo:hi], profile[lo:hi]) > 0.99


def test_search_handles_striae_along_axis_one():
    z, profile = _leaning(320, 260, 7.0)
    zt, wt = z.T.copy(), np.ones_like(z.T)
    assert striae_axis(zt, wt) == 1
    _, _, prof, (lo, hi), tilt = extract_region(zt, wt, orientation="search")
    assert abs(tilt - 7.0) <= 0.1
    assert _corr(prof[lo:hi], profile[lo:hi]) > 0.99


def test_search_ignores_masked_samples():
    z, profile = _leaning(320, 260, -6.0, seed=3)
    w = np.ones_like(z)
    w[40:90, 100:150] = 0.0
    z[40:90, 100:150] = np.nan
    found, _ = striae_lean(z, w)
    assert abs(found + 6.0) <= 0.1
    sig = region_signature(z, w, orientation="search")
    _, _, _, (lo, hi), _ = extract_region(z, w, orientation="search")
    assert _corr(sig, profile[lo:hi]) > 0.99


def test_lean_beyond_the_bound_pins_at_the_bound():
    z, _ = _leaning(320, 260, 20.0)
    found, _ = striae_lean(z, np.ones_like(z), max_lean=15.0)
    assert found == 15.0


def test_bullet_orientation_takes_the_median_lean():
    leans = [7.6, 7.9, 8.0, 8.1, 8.4, 2.0]
    fields = [
        (z, np.ones_like(z))
        for z, _ in (_leaning(320, 260, a, seed=i) for i, a in enumerate(leans))
    ]
    axis, lean = bullet_orientation(fields)
    assert axis == 0
    assert abs(lean - float(np.median(leans))) <= 0.1


def test_bullet_signatures_share_one_lean():
    lands = [_leaning(320, 260, 8.0 + d, seed=i) for i, d in enumerate([-0.3, 0.0, 0.2, 0.4])]
    surfaces = [Surface(heights=z, dx=1e-6, dy=1e-6) for z, _ in lands]
    sigs = bullet_signatures(surfaces, orientation="search")
    assert len(sigs) == len(lands)
    for sig, (_, profile) in zip(sigs, lands, strict=True):
        lo = (len(profile) - len(sig)) // 2
        assert _corr(sig, profile[lo : lo + len(sig)]) > 0.97


def test_default_orientation_is_the_search():
    assert DEFAULT_SCORER_CONFIG.orientation == "search"
    z, _ = _leaning(200, 180, 4.0)
    w = np.ones_like(z)
    default = extract_region(z, w)
    searched = extract_region(z, w, orientation="search")
    for a, b in zip(default[:3], searched[:3], strict=True):
        np.testing.assert_array_equal(a, b)
    assert default[3:] == searched[3:]
    s = Surface(heights=z, dx=1e-6, dy=1e-6)
    np.testing.assert_array_equal(
        striation_signature(s), striation_signature(s, orientation="search")
    )
    consensus = bullet_signatures([s, s], orientation="search")
    assert [x.tolist() for x in bullet_signatures([s, s])] == [x.tolist() for x in consensus]


def test_spectral_orientation_is_still_available():
    z, _ = _leaning(200, 180, 4.0)
    s = Surface(heights=z, dx=1e-6, dy=1e-6)
    spectral = striation_signature(s, orientation="spectral")
    per_land = bullet_signatures([s, s], orientation="spectral")
    assert [x.tolist() for x in per_land] == [spectral.tolist()] * 2


def test_traces_match_the_signatures_they_report():
    lands = [_leaning(240, 220, 6.0 + d, seed=i)[0] for i, d in enumerate([-0.4, 0.0, 0.5])]
    bullet = [Surface(heights=z, dx=1e-6, dy=1e-6) for z in lands]
    traces = bullet_traces(bullet)
    for trace, sig in zip(traces, bullet_signatures(bullet), strict=True):
        np.testing.assert_array_equal(trace.signature, sig)
    assert len({t.tilt_deg for t in traces}) == 1  # one consensus lean for the bullet
    assert abs(traces[0].striae_angle_deg - (90.0 - traces[0].tilt_deg)) < 1e-12
    single = land_trace(bullet[0])
    np.testing.assert_array_equal(single.signature, striation_signature(bullet[0]))


def test_bad_orientation_arguments_raise():
    z, _ = _leaning(120, 100, 0.0)
    w = np.ones_like(z)
    with pytest.raises(ValueError):
        extract_region(z, w, orientation="sideways")
    with pytest.raises(ValueError):
        extract_region(z, w, orientation="spectral", lean=3.0)
    with pytest.raises(ValueError):
        striae_lean(z, w, axis=2)
    with pytest.raises(ValueError):
        bullet_orientation([])


def test_compare_bullets_follows_and_records_the_config_orientation():
    lands = [_leaning(240, 220, 6.0, seed=i)[0] for i in range(3)]
    bullet = [Surface(heights=z, dx=1e-6, dy=1e-6) for z in lands]
    ref = dict(
        reference_scores=np.r_[np.full(20, 0.6), np.full(60, 0.05)],
        reference_labels=np.r_[np.ones(20), np.zeros(60)],
        reference_name="synthetic",
    )
    default = compare_bullets(bullet, bullet, **ref)
    spectral = compare_bullets(bullet, bullet, config=ScorerConfig(orientation="spectral"), **ref)
    assert default.provenance["orientation"] == "search"
    assert spectral.provenance["orientation"] == "spectral"


def test_toolmark_scoring_ignores_the_orientation():
    z_a, _ = _leaning(200, 260, 5.0, seed=1)
    z_b, _ = _leaning(200, 260, 5.0, seed=1, noise=0.08)
    a, b = (Surface(heights=z, dx=1e-6, dy=1e-6) for z in (z_a, z_b))
    spectral = ScorerConfig(orientation="spectral")
    searched = comparison_score(a, b, domain="toolmark")
    assert searched == comparison_score(a, b, domain="toolmark", config=spectral)


def test_small_land_skips_the_binned_pass():
    z, _ = _leaning(60, 140, -4.3)  # under 128 rows, so no binned pass
    found, _ = striae_lean(z, np.ones_like(z))
    assert abs(found + 4.3) <= 0.1


def test_traces_reuse_the_lean_the_bullet_comparison_found(monkeypatch):
    import verity.region
    import verity.trace

    lands = [_leaning(240, 220, 6.0 + d, seed=i)[0] for i, d in enumerate([-0.4, 0.0, 0.5])]
    bullet = [Surface(heights=z, dx=1e-6, dy=1e-6) for z in lands]
    report = compare_bullets(
        bullet,
        bullet,
        reference_scores=np.r_[np.full(20, 0.6), np.full(60, 0.05)],
        reference_labels=np.r_[np.ones(20), np.zeros(60)],
        reference_name="synthetic",
    )
    found = report.provenance["bullet_orientation"]["a"]
    assert found == report.provenance["bullet_orientation"]["b"]
    scored = [sig for sig, _ in _bullet_fields(bullet, DEFAULT_SCORER_CONFIG)]

    def no_search(*args, **kwargs):
        raise AssertionError("the lean was searched again")

    monkeypatch.setattr(verity.region, "striae_lean", no_search)
    monkeypatch.setattr(verity.trace, "striae_lean", no_search)
    cfg = DEFAULT_SCORER_CONFIG
    traces = bullet_traces(
        bullet,
        lambda_s=cfg.lambda_s,
        lambda_c=cfg.lambda_c,
        axis=found["axis"],
        lean=found["lean_deg"],
    )
    for trace, sig in zip(traces, scored, strict=True):
        np.testing.assert_array_equal(trace.signature, sig)
    with pytest.raises(ValueError):
        bullet_traces(bullet, lean=found["lean_deg"])
