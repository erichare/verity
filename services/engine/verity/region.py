"""Stage-0 region extraction for striated marks.

A bullet land (or any striated mark) carries individualizing signal only in part
of the scan: the groove shoulders at the two ends of the across-striae axis are
~25x the amplitude of the striae and are common to every land, so they swamp the
cross-correlation; the striae themselves occupy only the inner ~40-60%. This
module isolates that band:

1. **Orient** the striae vertical. The 2-D power spectrum picks the axis they run
   along — striae are parallel lines whose energy concentrates *across* them in the
   FFT, and the low-frequency grooves and the rectangular-edge cross are excluded,
   so it is robust where a structure-tensor or unconstrained variance search is
   fooled (wide scans). The lean from that axis is then found directly.
2. **Collapse** along the striae to the across-striae profile.
3. **Crop** a fixed fraction off each end to remove both groove shoulders,
   keeping the inner striae band.

Replacing the structure-tensor orientation with this on the real data took the
barrel-disjoint ``Cllr`` from 0.60 to 0.11 on Hamby-252 and recovered the
wide-scan studies (Phoenix/Hamby-173) from chance to AUC ~0.96.

``orientation="search"`` is the default. It keeps the spectral estimate only to pick
the axis the striae run along (:func:`striae_axis`), then finds their lean within
15 degrees of that axis directly (:func:`striae_lean`). It collapses with a shear about
the middle row instead of a rotation, so the profile stays on the scan's own column
grid and nothing is cropped. :func:`bullet_orientation` gives every land of a bullet
one consensus lean. Because the axis comes from the spectrum, the search never has to
choose between the two axes, which is where a free variance search goes wrong on wide
scans.

``orientation="spectral"`` is the original path, kept so results built with it stay
reproducible. It does not straighten striae that lean off the array axis.
:func:`oriented_field` rotates by ``90 - striae_angle`` but ``scipy.ndimage.rotate``
turns the other way in row and column coordinates, so a lean is doubled rather than
removed. :func:`striae_angle` also takes its moments in FFT index units, which scales
the tangent of the lean it reads by the field's length along the striae over its width
across them. On a synthetic 1500 by 1300 land an 8 degree lean ends up 17.2 degrees
off vertical. References and published numbers from before December 2026 were built
with this path, under scorer config hash ``ea4ddd51``.
"""

from __future__ import annotations

import numpy as np
from scipy.ndimage import affine_transform, rotate

DEFAULT_KEEP = 0.5
ORIENTATIONS = ("spectral", "search")
DEFAULT_ORIENTATION = "search"
MAX_LEAN = 15.0  # degrees either side of the striae axis that the lean search covers
_COARSE_STEP = 0.25
_FINE_STEP = 0.05
# The lean search's first pass runs on the land with every 8 rows summed into one along
# the striae, at 1 degree steps. The 3 best peaks it finds go on to the full-resolution
# passes. A land with fewer than 16 binned rows skips the first pass.
_BIN_ROWS = 8
_FIRST_STEP = 1.0
_FIRST_PEAKS = 3
_MIN_BINNED_ROWS = 16


def striae_angle(z: np.ndarray, w: np.ndarray) -> float:
    """Direction (deg) the striae run, from the 2-D power spectrum. A Hann window
    suppresses the rectangular-edge cross and a mid-frequency band drops the DC
    term and the low-frequency grooves, leaving the striae periodicity."""
    g = np.nan_to_num(z) * w
    if (w > 0).any():
        g = g - g[w > 0].mean()
    g = g * np.outer(np.hanning(g.shape[0]), np.hanning(g.shape[1]))
    power = np.abs(np.fft.fftshift(np.fft.fft2(g))) ** 2
    cy, cx = np.array(power.shape) // 2
    yy, xx = np.mgrid[: power.shape[0], : power.shape[1]]
    yy, xx = yy - cy, xx - cx
    r = np.hypot(yy, xx)
    rmax = max(min(cy, cx), 1)
    band = (r > 0.04 * rmax) & (r < 0.5 * rmax)
    pm = power * band
    total = pm.sum() + 1e-12
    ixx = (pm * xx * xx).sum() / total
    iyy = (pm * yy * yy).sum() / total
    ixy = (pm * xx * yy).sum() / total
    across = 0.5 * np.degrees(np.arctan2(2.0 * ixy, ixx - iyy))  # dominant power dir
    return across + 90.0  # striae run perpendicular to the dominant frequency


def _collapse(z: np.ndarray, w: np.ndarray, axis: int) -> np.ndarray:
    num = (z * w).sum(axis)
    den = w.sum(axis)
    out = np.full(den.shape, np.nan)
    np.divide(num, den, out=out, where=den > 1e-9)  # skip empty columns, no warning
    return out


def oriented_field(z: np.ndarray, w: np.ndarray):
    """Rotate so the striae are vertical (long axis horizontal) and crop to the
    full-validity interior. Returns ``(zr, wr, tilt_deg)``."""
    tilt = 90.0 - striae_angle(z, w)
    zr = rotate(np.nan_to_num(z), tilt, reshape=True, order=1, cval=0.0)
    wr = rotate(w, tilt, reshape=True, order=1, cval=0.0)
    rows = np.where(wr.mean(1) > 0.85)[0]
    cols = np.where(wr.mean(0) > 0.85)[0]
    if len(rows) and len(cols):
        zr = zr[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
        wr = wr[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
    return zr, wr, tilt


def _keep_band(n: int, keep: float) -> tuple[int, int]:
    """Column range of the inner ``keep`` fraction of an ``n``-sample profile."""
    m = int((1.0 - keep) / 2.0 * n)
    return (m, n - m) if n - 2 * m > 10 else (0, n)


def striae_axis(z: np.ndarray, w: np.ndarray) -> int:
    """The array axis the striae run closer to, 0 (down the rows) or 1 (along them).
    Read from :func:`striae_angle`, whose axis is reliable even where its angle is not."""
    a = striae_angle(z, w) % 180.0
    return 0 if 45.0 <= a < 135.0 else 1


def _shear(field: np.ndarray, lean: float, cols: tuple[int, int] | None = None) -> np.ndarray:
    """Shear so that lines leaning ``lean`` degrees off axis 0 stand vertical. Output
    ``(y, x)`` samples input ``(y, x + tan(lean) * (y - yc))`` about the middle row
    ``yc``, so a positive lean drifts toward higher columns down the rows. ``cols``
    limits the output to that column range."""
    ny, nx = field.shape
    t = float(np.tan(np.radians(lean)))
    lo, hi = cols if cols is not None else (0, nx)
    return affine_transform(
        field,
        np.array([[1.0, 0.0], [t, 1.0]]),
        offset=(0.0, lo - t * (ny - 1) / 2.0),
        output_shape=(ny, hi - lo),
        order=1,
        cval=0.0,
    )


def _binned_rows(field: np.ndarray) -> np.ndarray:
    """Sums of every ``_BIN_ROWS`` rows, dropping the ragged end. Columns are kept, so
    the fine striae survive."""
    ny = field.shape[0] // _BIN_ROWS * _BIN_ROWS
    return field[:ny].reshape(ny // _BIN_ROWS, _BIN_ROWS, field.shape[1]).sum(axis=1)


def _top_peaks(values: list[float], k: int) -> np.ndarray:
    """Indices of the ``k`` highest local maxima of ``values``, ends included."""
    v = np.asarray(values)
    up = np.r_[True, v[1:] >= v[:-1]] & np.r_[v[:-1] >= v[1:], True]
    idx = np.flatnonzero(up)
    return idx[np.argsort(v[idx], kind="stable")[::-1][:k]]


def striae_lean(
    z: np.ndarray,
    w: np.ndarray,
    *,
    axis: int = 0,
    keep: float = DEFAULT_KEEP,
    max_lean: float = MAX_LEAN,
) -> tuple[float, float]:
    """Lean of the striae off ``axis`` in degrees, found by direct search, and its
    coherence.

    Each candidate lean shears the field and collapses it along the striae. The lean that
    keeps the most variance in the inner ``keep`` band wins, the same band
    :func:`extract_region` keeps. The search runs in three passes. The first sums every 8
    rows into one along the striae and tries every lean from ``-max_lean`` to
    ``max_lean`` in 1 degree steps. The second runs on the full land in 0.25 degree steps
    within 1 degree of the first pass's 3 best peaks, and the third in 0.05 degree steps
    around the second's best. A land under 128 rows long skips the first pass and gets the
    0.25 degree steps across the whole range. On the 744 lands of Hamby-252, Hamby-173,
    PGPD and Phoenix this finds the same lean as a 0.25 degree pass over the whole range
    at full resolution, the search before December 17, 2026, at about a third of the
    cost.

    Coherence is the kept variance over the mean row variance in the band. It is near 1
    for straight clean striae and near ``1 / rows`` for noise. A lean of ``+-max_lean``
    means the search hit its bound."""
    if axis not in (0, 1):
        raise ValueError(f"axis must be 0 or 1, got {axis!r}")
    if axis == 1:
        z, w = z.T, w.T
    g = np.nan_to_num(z) * w
    lo, hi = _keep_band(g.shape[1], keep)

    def kept_variance(g: np.ndarray, w: np.ndarray, lean: float) -> float:
        num = _shear(g, lean, (lo, hi)).sum(0)
        den = _shear(w, lean, (lo, hi)).sum(0)
        ok = den > 1e-9
        return float(np.var(num[ok] / den[ok])) if ok.sum() > 1 else 0.0

    def around(center: float, step: float, width: float) -> np.ndarray:
        leans = np.round(center + np.arange(-width, width + 1e-9, step), 6)
        return leans[np.abs(leans) <= max_lean + 1e-9]

    if g.shape[0] >= _BIN_ROWS * _MIN_BINNED_ROWS:
        gb, wb = _binned_rows(g), _binned_rows(w)
        first = around(0.0, _FIRST_STEP, max_lean)
        # Summing rows squeezes the field along the striae, so a lean of a degrees on the
        # land is a lean of atan(8 tan a) on the binned field.
        binned = [
            kept_variance(gb, wb, float(np.degrees(np.arctan(_BIN_ROWS * np.tan(np.radians(a))))))
            for a in first
        ]
        peaks = _top_peaks(binned, _FIRST_PEAKS)
        coarse = np.unique(
            np.concatenate([around(first[i], _COARSE_STEP, _FIRST_STEP) for i in peaks])
        )
    else:
        coarse = around(0.0, _COARSE_STEP, max_lean)
    best = coarse[int(np.argmax([kept_variance(g, w, a) for a in coarse]))]
    fine = around(best, _FINE_STEP, _COARSE_STEP)
    kept = [kept_variance(g, w, a) for a in fine]
    k = int(np.argmax(kept))

    rows = np.where(w[:, lo:hi] > 0, g[:, lo:hi], np.nan)
    rows = rows[np.isfinite(rows).sum(1) > 1]
    row_var = float(np.nanvar(rows, axis=1).mean()) if len(rows) else 0.0
    coherence = kept[k] / row_var if row_var > 0 else 0.0
    return float(fine[k]), float(coherence)


def bullet_orientation(fields, *, keep: float = DEFAULT_KEEP) -> tuple[int, float]:
    """One ``(axis, lean)`` for every land of a bullet, for ``orientation="search"``.

    ``fields`` holds each land's ``(z, w)``. The lands of a bullet share one twist, so
    one lean suits all of them, and the median of their own searches is steadier than
    any single land. The axis is the one most lands run along (axis 0 on a tie) and
    the lean is the median of the lands' searched leans off it."""
    fields = list(fields)
    if not fields:
        raise ValueError("bullet_orientation needs at least one land")
    axes = [striae_axis(z, w) for z, w in fields]
    axis = int(2 * sum(axes) > len(axes))
    leans = [striae_lean(z, w, axis=axis, keep=keep)[0] for z, w in fields]
    return axis, float(np.median(leans))


def extract_region(
    z: np.ndarray,
    w: np.ndarray,
    *,
    keep: float = DEFAULT_KEEP,
    orientation: str = DEFAULT_ORIENTATION,
    axis: int | None = None,
    lean: float | None = None,
):
    """Full Stage-0 extraction. Returns ``(zr, wr, profile, (lo, hi), tilt)`` —
    the oriented field, its validity, the across-striae profile, the kept column
    range (grooves cropped), and the rotation applied.

    With ``orientation="search"`` the field is sheared rather than rotated, after a
    transpose when the striae run along axis 1, and ``tilt`` is the lean of the shear.
    Pass ``axis`` and ``lean`` to skip the search, for example to give every land of a
    bullet the consensus from :func:`bullet_orientation`."""
    if orientation == "spectral":
        if axis is not None or lean is not None:
            raise ValueError("axis and lean apply only to orientation='search'")
        zr, wr, tilt = oriented_field(z, w)
    elif orientation == "search":
        if axis is None:
            axis = striae_axis(z, w)
        if lean is None:
            lean, _ = striae_lean(z, w, axis=axis, keep=keep)
        if axis == 1:
            z, w = z.T, w.T
        zr, wr, tilt = _shear(np.nan_to_num(z), lean), _shear(w, lean), float(lean)
    else:
        raise ValueError(f"orientation must be one of {ORIENTATIONS}, got {orientation!r}")
    prof = _collapse(zr, wr, axis=0)
    lo, hi = _keep_band(len(prof), keep)
    return zr, wr, prof, (lo, hi), tilt


def region_signature(
    z: np.ndarray,
    w: np.ndarray,
    *,
    keep: float = DEFAULT_KEEP,
    orientation: str = DEFAULT_ORIENTATION,
) -> np.ndarray:
    """The groove-cropped across-striae signature (the comparison object)."""
    _, _, prof, (lo, hi), _ = extract_region(z, w, keep=keep, orientation=orientation)
    return prof[lo:hi]
