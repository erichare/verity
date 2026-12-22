"""Tests for the glass-box artifact store + step endpoints.

Store behaviour is unit-tested directly; the step endpoints are exercised by injecting
synthetic surfaces into the store (so they need no cached scans), with the upload +
areal path gated on the Fadul cache.
"""

from __future__ import annotations

import io
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from verity import bullet_traces
from verity.decision import DEFAULT_SCORER_CONFIG
from verity.surface import Surface
from verity_api import limits, steps
from verity_api.artifacts import STORE, ArtifactStore
from verity_api.decode import engine_version
from verity_api.main import app

client = TestClient(app)

_FADUL = Path.home() / ".cache" / "verity" / "cartridgeCaseScans" / "fadulMasked"


def _striated_surface(seed: int, nx: int = 256, ny: int = 256, dx: float = 1.5e-6) -> Surface:
    rng = np.random.default_rng(seed)
    x = np.arange(nx)
    stripes = 0.5e-6 * np.sin(2 * np.pi * x / 12.0 + seed * 0.1)
    z = np.tile(stripes, (ny, 1)) + rng.normal(scale=0.03e-6, size=(ny, nx))
    return Surface(heights=z, dx=dx, dy=dx)


def _store_surface(surface: Surface, store: ArtifactStore = STORE, **kw):
    return store.put_array(
        surface.heights,
        kind="surface",
        meta={"dx": surface.dx, "dy": surface.dy, "shape": list(surface.heights.shape)},
        produced_by={
            "step": "test",
            "code": "test",
            "inputs": [],
            "engine_version": engine_version(),
        },
        **kw,
    )


# --- store unit tests -------------------------------------------------------


def test_store_roundtrip():
    st = ArtifactStore()
    s = _striated_surface(0)
    art = _store_surface(s, st)
    assert art.handle.startswith("sha256:") and art.kind == "surface"
    got = st.surface(art.handle)
    assert got is not None and np.allclose(got.heights, s.heights) and got.dx == s.dx


def test_store_dedup_and_pitch_in_address():
    st = ArtifactStore()
    s = _striated_surface(0)
    assert _store_surface(s, st).handle == _store_surface(s, st).handle  # dedup
    other_pitch = Surface(heights=s.heights, dx=s.dx * 2, dy=s.dy)
    assert _store_surface(other_pitch, st).handle != _store_surface(s, st).handle  # pitch addressed


def test_store_ttl_eviction():
    st = ArtifactStore(ttl_s=10.0)
    a0 = _store_surface(_striated_surface(1), st, now=0.0)
    _store_surface(
        _striated_surface(2), st, now=100.0
    )  # a later put past the TTL evicts the stale one
    assert st.get(a0.handle) is None


def test_store_size_cap_lru():
    st = ArtifactStore(max_items=2)
    a = _store_surface(_striated_surface(1), st)
    _store_surface(_striated_surface(2), st)
    _store_surface(_striated_surface(3), st)  # evicts the least-recently-used (a)
    assert st.get(a.handle) is None


def test_store_expires_on_read_without_another_write(monkeypatch):
    from verity_api import artifacts

    st = ArtifactStore(ttl_s=10)
    a = _store_surface(_striated_surface(0), st, now=100)
    monkeypatch.setattr(artifacts.time, "time", lambda: 111)
    assert st.get(a.handle) is None
    assert st.array(a.handle) is None


def test_store_byte_limit_evicts_lru_and_dedup_does_not_double_count():
    st = ArtifactStore(max_bytes=450)

    def put(value):
        return st.put_array(np.full(8, value), kind="signature.1d", meta={}, produced_by={})

    a = put(1)
    b = put(2)
    assert st.get(a.handle) is not None  # a is now most recently used
    put(1)  # replace the same artifact without charging its bytes twice
    c = put(3)
    assert st.get(a.handle) is not None and st.get(c.handle) is not None
    assert st.get(b.handle) is None


def test_store_rejects_one_artifact_over_byte_cap_without_evicting_existing():
    from verity_api.limits import UploadTooLarge

    st = ArtifactStore(max_bytes=300)
    a = st.put_array(np.zeros(8), kind="signature.1d", meta={}, produced_by={})
    with pytest.raises(UploadTooLarge, match="artifact"):
        st.put_array(np.zeros(100), kind="signature.1d", meta={}, produced_by={})
    assert st.get(a.handle) is not None


# --- step endpoints (synthetic surfaces injected, no scans needed) ----------


def test_signature_align_features_chain():
    a = [_store_surface(_striated_surface(i)).handle for i in range(4)]
    b = [_store_surface(_striated_surface(i)).handle for i in range(4)]  # same generators
    sig = client.post("/v1/steps/signature", data={"surface": a[0]}).json()
    assert sig["kind"] == "signature.1d" and sig["handle"].startswith("sha256:")
    assert "signature" in sig["preview"]  # trace_dict preview (same as include=trace)

    sa = [client.post("/v1/steps/signature", data={"surface": h}).json()["handle"] for h in a]
    sb = [client.post("/v1/steps/signature", data={"surface": h}).json()["handle"] for h in b]

    al = client.post("/v1/steps/align", data={"a": sa[0], "b": sb[0]})
    assert al.status_code == 200 and "lag" in al.json() and -1.0 <= al.json()["ccf"] <= 1.0

    ft = client.post("/v1/steps/features", data={"a": ",".join(sa), "b": ",".join(sb)})
    assert ft.status_code == 200
    feats = ft.json()["features"]
    assert "diag_contrast" in feats and len(feats["land_ccf_matrix"]) == 4


def _leaning_surface(lean: float, seed: int, ny: int = 240, nx: int = 220) -> Surface:
    """Striae down the rows, drifting toward higher columns at ``lean`` degrees."""
    rng = np.random.default_rng(seed)
    base = np.convolve(rng.normal(size=3 * nx), np.ones(5) / 5, mode="same")
    yy, xx = np.mgrid[0:ny, 0:nx].astype(float)
    pos = xx - np.tan(np.radians(lean)) * (yy - (ny - 1) / 2.0) + nx
    z = np.interp(pos, np.arange(base.size), base) + 0.05 * rng.normal(size=(ny, nx))
    return Surface(heights=z * 1e-6, dx=1.5e-6, dy=1.5e-6)


def test_bullet_signature_step_orients_a_bullet_together():
    lands = [_leaning_surface(a, seed=i) for i, a in enumerate((4.0, 6.0, 8.5))]
    handles = [_store_surface(s).handle for s in lands]
    body = client.post("/v1/steps/bullet-signature", data={"surfaces": ",".join(handles)})
    assert body.status_code == 200
    bullet = body.json()["handles"]
    assert len({s["meta"]["tilt_deg"] for s in body.json()["signatures"]}) == 1
    cfg = DEFAULT_SCORER_CONFIG
    expected = bullet_traces(lands, lambda_s=cfg.lambda_s, lambda_c=cfg.lambda_c)
    for h, trace in zip(bullet, expected, strict=True):
        np.testing.assert_array_equal(STORE.array(h), trace.signature)

    together = {"a": ",".join(bullet), "b": ",".join(bullet)}
    good = client.post("/v1/steps/features", data=together).json()
    assert good["shared_lean"] and good["scorer_config_hash"] == cfg.config_hash
    assert "note" not in good

    # Lands searched one by one keep their own leans, so the score is not the bullet
    # scorer's and features withholds the config hash for calibrate.
    one_by_one = [client.post("/v1/steps/signature", data={"surface": h}).json() for h in handles]
    assert len({s["meta"]["tilt_deg"] for s in one_by_one}) > 1
    apart = {"a": ",".join(s["handle"] for s in one_by_one), "b": ",".join(bullet)}
    bad = client.post("/v1/steps/features", data=apart).json()
    assert not bad["shared_lean"] and bad["scorer_config_hash"] is None and "note" in bad

    assert client.post("/v1/steps/bullet-signature", data={"surfaces": " , "}).status_code == 400


def _features(a: list[str], b: list[str]) -> dict:
    return client.post("/v1/steps/features", data={"a": ",".join(a), "b": ",".join(b)}).json()


def test_features_certifies_only_all_lands_of_a_bullet():
    # The four lands share a lean near 0, but the first two on their own share one near -6.
    lands = [_leaning_surface(a, seed=i) for i, a in enumerate((-8.0, -4.0, 4.0, 8.0))]
    surfaces = [_store_surface(s).handle for s in lands]

    def bullet(handles):
        body = client.post("/v1/steps/bullet-signature", data={"surfaces": ",".join(handles)})
        return body.json()["handles"]

    whole, half = bullet(surfaces), bullet(surfaces[:2])
    want = DEFAULT_SCORER_CONFIG.config_hash
    assert _features(whole, whole)["scorer_config_hash"] == want
    assert _features(half, whole)["scorer_config_hash"] == want
    for side in (whole[:2], whole[:1]):
        cut = _features(side, whole)
        assert not cut["shared_lean"] and cut["scorer_config_hash"] is None and "note" in cut


def test_features_still_certifies_a_bullet_whose_land_was_also_searched_alone():
    # The middle land's own lean is the bullet's median, so searching it alone makes the same
    # signature and replaces that artifact's record.
    lands = [_leaning_surface(a, seed=i) for i, a in enumerate((4.0, 6.0, 8.5))]
    surfaces = [_store_surface(s).handle for s in lands]
    body = client.post("/v1/steps/bullet-signature", data={"surfaces": ",".join(surfaces)})
    bullet = body.json()["handles"]
    alone = client.post("/v1/steps/signature", data={"surface": surfaces[1]}).json()
    assert alone["handle"] == bullet[1]
    assert STORE.get(bullet[1]).produced_by["step"] == "signature"
    assert _features(bullet, bullet)["scorer_config_hash"] == DEFAULT_SCORER_CONFIG.config_hash


def test_bullet_signature_step_bounds_its_lands_before_loading_any(monkeypatch):
    art = _store_surface(_leaning_surface(5.0, seed=0))

    def post(n):
        return client.post(
            "/v1/steps/bullet-signature", data={"surfaces": ",".join([art.handle] * n)}
        )

    two_lands = replace(limits.LIMITS, max_total_bytes=2 * len(art.data))
    monkeypatch.setattr(limits, "LIMITS", two_lands)
    assert post(2).status_code == 200

    def load(handle):
        raise AssertionError("loaded a land of a request over the limit")

    monkeypatch.setattr(steps, "_surface_or_400", load)
    assert post(3).status_code == 413  # too many bytes
    monkeypatch.setattr(limits, "LIMITS", replace(two_lands, max_files=1))
    assert post(2).status_code == 413  # too many lands
    many = ",".join([art.handle] * 2)
    assert client.post("/v1/steps/features", data={"a": many, "b": many}).status_code == 413


def test_preprocess_step_and_bad_cutoffs():
    h = _store_surface(_striated_surface(0)).handle
    body = client.post("/v1/steps/preprocess", data={"surface": h}).json()
    assert body["kind"] == "surface.bandpassed" and "grid" in body["preview"]
    bad = client.post(
        "/v1/steps/preprocess", data={"surface": h, "lambda_s": 1e-3, "lambda_c": 1e-6}
    )
    assert bad.status_code == 400  # require lambda_s < lambda_c


def test_artifact_404_and_wrong_kind():
    assert client.get("/v1/artifacts/sha256:deadbeef").status_code == 404
    h = _store_surface(_striated_surface(0)).handle  # a surface, not a signature
    assert client.post("/v1/steps/align", data={"a": h, "b": h}).status_code == 400


def test_get_artifact_metadata_data_preview():
    h = _store_surface(_striated_surface(0)).handle
    meta = client.get(f"/v1/artifacts/{h}")
    assert meta.status_code == 200 and meta.json()["kind"] == "surface"
    data = client.get(f"/v1/artifacts/{h}/data")
    assert data.status_code == 200 and data.headers["etag"] == h
    arr = np.load(io.BytesIO(data.content), allow_pickle=False)
    assert arr.shape == (256, 256)
    prev = client.get(f"/v1/artifacts/{h}/preview")
    assert prev.status_code == 200 and "grid" in prev.json()


def test_calibrate_emits_lr_against_reference():
    from verity.decision import DEFAULT_SCORER_CONFIG

    r = client.post(
        "/v1/steps/calibrate", data={"score": 5.0, "reference": "impressed", "ci": "false"}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["calibrated"] is True
    assert body["likelihood_ratio"] > 0 and "log10_lr" in body
    assert body["lr_bound_log10"] is not None and isinstance(body["lr_bound_hit"], bool)
    assert body["reference"]["scorer_config_hash"]
    assert "calibration" in body and "tippett" in body["calibration"]
    # matching hash → config_verified true
    matched = client.post(
        "/v1/steps/calibrate",
        data={
            "score": 5.0,
            "reference": "impressed",
            "scorer_config_hash": DEFAULT_SCORER_CONFIG.config_hash,
            "ci": "false",
        },
    ).json()
    assert matched["config_verified"] is True


def test_calibrate_reports_when_the_lr_is_bound_limited():
    from verity.decision import ScoreLRModel
    from verity_api.references import load_reference_by_id

    # An absurdly high score saturates the calibration: the pre-cap LR exceeds the
    # ELUB bound, the emitted LR is clipped to it, and the payload must say so.
    hi = client.post(
        "/v1/steps/calibrate", data={"score": 1e9, "reference": "impressed", "ci": "false"}
    ).json()
    assert hi["lr_bound_hit"] is True
    assert abs(abs(hi["log10_lr"]) - hi["lr_bound_log10"]) < 1e-9  # sits exactly AT the cap

    # A score where the calibration crosses LR = 1 is measured, not bound-limited.
    bundle = load_reference_by_id("impressed")
    scores = np.asarray(bundle.scores, dtype=np.float64)
    model = ScoreLRModel(lr_bound="auto").fit(scores, np.asarray(bundle.labels))
    grid = np.linspace(float(scores.min()), float(scores.max()), 201)
    mid_score = float(grid[np.argmin(np.abs(np.log10(model.predict_lr(grid))))])
    mid = client.post(
        "/v1/steps/calibrate", data={"score": mid_score, "reference": "impressed", "ci": "false"}
    ).json()
    assert mid["lr_bound_hit"] is False
    assert abs(mid["log10_lr"]) < mid["lr_bound_log10"]


def test_calibrate_firewall_refuses_off_config():
    # THE FIREWALL: a declared config that doesn't match the reference's must NOT yield a
    # calibrated LR — raw score passed through, calibrated=false, with a structured reason.
    r = client.post(
        "/v1/steps/calibrate",
        data={"score": 5.0, "reference": "impressed", "scorer_config_hash": "deadbeef" * 8},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["calibrated"] is False
    assert "likelihood_ratio" not in body
    assert body["score"] == 5.0
    assert body["requested_scorer_config_hash"] == "deadbeef" * 8
    assert body["reference_scorer_config_hash"] and "scale" in body["reason"]


def test_calibrate_unknown_reference_404():
    assert (
        client.post("/v1/steps/calibrate", data={"score": 1.0, "reference": "nope"}).status_code
        == 404
    )


@pytest.mark.skipif(not _FADUL.exists(), reason="Fadul scans not cached locally")
def test_upload_then_areal_signature():
    with (_FADUL / "Fadul 1-1.x3p").open("rb") as f:
        up = client.post(
            "/v1/artifacts", files={"scan": ("a.x3p", f.read(), "application/octet-stream")}
        )
    assert up.status_code == 200
    body = up.json()
    assert body["kind"] == "surface" and body["meta"]["source_sha256"]
    areal = client.post("/v1/steps/areal-signature", data={"surface": body["handle"]})
    assert areal.status_code == 200 and areal.json()["kind"] == "signature.2d"
