"""Reading fiducial sample indices off a :class:`~braveheart.core.beats.Beats`.

``Beats`` stores its fiducials as float64 arrays (NaN = absent) and 0-based, so every
canvas that wants to place a marker has to do the same ravel/NaN/int dance. Shared here
so the median canvas and the VCG loop agree on it.
"""

from __future__ import annotations

import numpy as np


def fiducial(beats: object, name: str) -> int | None:
    """The 0-based sample index of a *single-beat* fiducial, or None if absent/NaN.

    Intended for the median beat, whose fiducial arrays hold exactly one element.
    """
    if beats is None:
        return None
    arr = np.asarray(getattr(beats, name), dtype=float).ravel()
    if arr.size == 0 or np.isnan(arr[0]):
        return None
    return int(arr[0])


__all__ = ["fiducial"]
