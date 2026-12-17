"""Per-land algorithmic trace — every intermediate the signature pipeline produces.

:func:`verity.signature.striation_signature` runs raw → form-removed → bandpassed
→ FFT-oriented → groove-cropped → 1-D signature and returns only the last step;
:func:`verity.region.extract_region` computes all the intermediates and discards
them. This module keeps them, in one :class:`LandTrace`, so the whole pipeline can
be *seen* (rendered to PNGs, stored in the catalog) and used to diagnose where
discrimination is won or lost on a given land.

The trace reuses the exact production transforms, so ``land_trace(...).signature``
is byte-identical to ``striation_signature(..., orient=True)`` — the trace cannot
drift from what the engine actually scores.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .preprocess import isolate_roughness, remove_form
from .region import (
    DEFAULT_KEEP,
    DEFAULT_ORIENTATION,
    bullet_orientation,
    extract_region,
    striae_axis,
    striae_lean,
)
from .surface import Surface


@dataclass(frozen=True, eq=False)
class LandTrace:
    """The pipeline stages for one land. Arrays are 2-D heightmaps unless noted.

    * ``raw`` — heights as read (``dx``/``dy`` are the SI-metre pixel pitches)
    * ``bandpassed`` — after form removal + the ISO 16610 roughness band
    * ``rotated`` / ``rotated_mask`` — striae made vertical (``zr``, ``wr``). Under the
      search orientation this is the land sheared, after a transpose if the striae ran
      along the rows
    * ``profile_full`` — 1-D across-striae profile before the groove crop
    * ``crop`` — ``(lo, hi)`` kept column range (groove shoulders removed)
    * ``signature`` — 1-D ``profile_full[lo:hi]``; the comparison object
    * ``tilt_deg`` — rotation applied, or the searched lean under the search
      orientation; ``striae_angle_deg`` — detected striae run
    """

    raw: np.ndarray
    dx: float
    dy: float
    bandpassed: np.ndarray
    rotated: np.ndarray
    rotated_mask: np.ndarray
    profile_full: np.ndarray
    crop: tuple[int, int]
    signature: np.ndarray
    tilt_deg: float
    striae_angle_deg: float


def land_trace(
    surface: Surface,
    *,
    lambda_s: float | None = None,
    lambda_c: float | None = None,
    degree: int = 2,
    keep: float = DEFAULT_KEEP,
    orientation: str = DEFAULT_ORIENTATION,
    axis: int | None = None,
    lean: float | None = None,
) -> LandTrace:
    """Run the production signature pipeline, keeping every intermediate.

    Same arguments as :func:`verity.signature.striation_signature` (the
    ``orient=True`` path). ``signature`` is identical to that function's output.
    Under the search orientation ``axis`` and ``lean`` fix the orientation instead of
    detecting it, which is how :func:`bullet_traces` applies a bullet's consensus."""
    z, w = _bandpassed(surface, lambda_s, lambda_c, degree)
    return _trace(surface, z, w, keep=keep, orientation=orientation, axis=axis, lean=lean)


def _trace(
    surface: Surface,
    z: np.ndarray,
    w: np.ndarray,
    *,
    keep: float,
    orientation: str,
    axis: int | None,
    lean: float | None,
) -> LandTrace:
    """:func:`land_trace` from the land's bandpassed ``(z, w)``."""
    if orientation == "search":
        # The search reports a lean from the striae axis, so the axis is needed here too.
        if axis is None:
            axis = striae_axis(z, w)
        if lean is None:
            lean, _ = striae_lean(z, w, axis=axis, keep=keep)
        zr, wr, prof, (lo, hi), tilt = extract_region(
            z, w, keep=keep, orientation="search", axis=axis, lean=lean
        )
        angle = 90.0 - tilt if axis == 0 else tilt
    else:
        zr, wr, prof, (lo, hi), tilt = extract_region(
            z, w, keep=keep, orientation=orientation, axis=axis, lean=lean
        )
        angle = 90.0 - tilt  # extract_region rotated by 90 - striae_angle
    return LandTrace(
        raw=surface.heights,
        dx=surface.dx,
        dy=surface.dy,
        bandpassed=z,
        rotated=zr,
        rotated_mask=wr,
        profile_full=prof,
        crop=(lo, hi),
        signature=prof[lo:hi],
        tilt_deg=tilt,
        striae_angle_deg=angle,
    )


def _bandpassed(
    surface: Surface, lambda_s: float | None, lambda_c: float | None, degree: int
) -> tuple[np.ndarray, np.ndarray]:
    s = remove_form(surface, degree=degree)
    if lambda_s is not None and lambda_c is not None:
        s = isolate_roughness(s, lambda_s, lambda_c)
    z = s.heights
    return z, (~np.isnan(z)).astype(np.float64)


def bullet_traces(
    surfaces: list[Surface],
    *,
    lambda_s: float | None = None,
    lambda_c: float | None = None,
    degree: int = 2,
    keep: float = DEFAULT_KEEP,
    orientation: str = DEFAULT_ORIENTATION,
    axis: int | None = None,
    lean: float | None = None,
) -> list[LandTrace]:
    """:func:`land_trace` for every land of a bullet, oriented the way
    :func:`verity.compare_bullets` orients them. Under the search orientation all lands
    share one consensus lean (:func:`verity.region.bullet_orientation`), so each
    ``signature`` matches what the bullet comparison scores. Pass the ``axis`` and
    ``lean`` a bullet comparison already found (its provenance records them) to skip
    the search."""
    if (axis is None) != (lean is None):
        raise ValueError("pass both axis and lean, or neither")
    kw = {"lambda_s": lambda_s, "lambda_c": lambda_c, "degree": degree, "keep": keep}
    if orientation != "search":
        kw.update(orientation=orientation, axis=axis, lean=lean)  # spectral refuses axis and lean
        return [land_trace(s, **kw) for s in surfaces]
    fields = [_bandpassed(s, lambda_s, lambda_c, degree) for s in surfaces]
    if lean is None:
        axis, lean = bullet_orientation(fields, keep=keep)
    return [
        _trace(s, z, w, keep=keep, orientation="search", axis=axis, lean=lean)
        for s, (z, w) in zip(surfaces, fields, strict=True)
    ]
