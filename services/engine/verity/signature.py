"""Striation signature extraction for striated marks (bullet lands).

Turns a 2-D land surface into the 1-D striation profile that is the comparison
object: remove form, isolate the roughness band, then (when ``orient``) run the
Stage-0 region extraction — FFT-orient the striae vertical, collapse along them,
and crop the groove shoulders — leaving the across-striae striae signature. See
:mod:`verity.region`.
"""

from __future__ import annotations

import numpy as np

from .preprocess import isolate_roughness, remove_form
from .region import (
    DEFAULT_KEEP,
    DEFAULT_ORIENTATION,
    bullet_orientation,
    extract_region,
    region_signature,
)
from .surface import Surface


def _bandpassed(
    surface: Surface, lambda_s: float | None, lambda_c: float | None, degree: int
) -> np.ndarray:
    s = remove_form(surface, degree=degree)
    if lambda_s is not None and lambda_c is not None:
        s = isolate_roughness(s, lambda_s, lambda_c)
    return s.heights


def striation_signature(
    surface: Surface,
    *,
    lambda_s: float | None = None,
    lambda_c: float | None = None,
    degree: int = 2,
    orient: bool = True,
    keep: float = DEFAULT_KEEP,
    orientation: str = DEFAULT_ORIENTATION,
) -> np.ndarray:
    """Extract the 1-D striation signature.

    With ``lambda_s``/``lambda_c`` set, the surface is bandpassed to the
    individualizing roughness band first. When ``orient`` is true the Stage-0
    region extraction (:func:`verity.region.region_signature`) FFT-orients the
    striae vertical, collapses along them, and crops the groove shoulders to the
    inner ``keep`` fraction. ``orientation="search"`` swaps the FFT angle for the
    direct lean search in :mod:`verity.region`. With ``orient`` false the rows are
    simply averaged (assumes vertical striae, no cropping). Returns a 1-D array."""
    z = _bandpassed(surface, lambda_s, lambda_c, degree)

    if orient:
        w = (~np.isnan(z)).astype(np.float64)
        return region_signature(z, w, keep=keep, orientation=orientation)

    return np.nanmean(z, axis=0)


def bullet_signatures(
    surfaces: list[Surface],
    *,
    lambda_s: float | None = None,
    lambda_c: float | None = None,
    degree: int = 2,
    keep: float = DEFAULT_KEEP,
    orientation: str = DEFAULT_ORIENTATION,
) -> list[np.ndarray]:
    """:func:`striation_signature` for every land of one bullet.

    With the default orientation each land is oriented on its own, exactly as
    :func:`striation_signature` does it. With ``orientation="search"`` every land
    is sheared by one consensus lean from :func:`verity.region.bullet_orientation`."""
    zs = [_bandpassed(s, lambda_s, lambda_c, degree) for s in surfaces]
    fields = [(z, (~np.isnan(z)).astype(np.float64)) for z in zs]
    if orientation != "search":
        return [region_signature(z, w, keep=keep, orientation=orientation) for z, w in fields]
    axis, lean = bullet_orientation(fields, keep=keep)
    sigs = []
    for z, w in fields:
        _, _, prof, (lo, hi), _ = extract_region(
            z, w, keep=keep, orientation="search", axis=axis, lean=lean
        )
        sigs.append(prof[lo:hi])
    return sigs
