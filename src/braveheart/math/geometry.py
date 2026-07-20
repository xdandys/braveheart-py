"""Geometry leaf utilities for VCG analysis (MATLAB parity).

Ports the pure-geometry leaf functions from ``original/``: ``azel2xyz``,
``xyz2azel``, ``vector``, ``dihedral``, ``center_of_mass``, ``ecg_axis`` and
``loop_rotation_dir``. All angle inputs/outputs are in **degrees**.

Note that ``vector`` uses an older azimuth/elevation convention (``atan``, no
quadrant disambiguation) distinct from ``xyz2azel`` (``atan2``); the two are kept
separate deliberately — do not unify them.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.math.rounding import matlab_round


def azel2xyz(r: float, az: float, el: float) -> tuple[float, float, float]:
    """Spherical (magnitude, azimuth, elevation in degrees) -> Cartesian.

    Non-standard convention: Y is the polar axis (``original/azel2xyz.m``).
    """
    az_r = np.deg2rad(az)
    el_r = np.deg2rad(el)
    x = r * np.sin(el_r) * np.cos(az_r)
    y = r * np.cos(el_r)
    z = r * np.sin(el_r) * np.sin(az_r)
    return float(x), float(y), float(z)


def xyz2azel(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Cartesian -> spherical ``(r, az, el)`` in degrees (inverse of :func:`azel2xyz`).

    ``el`` is elevation from the -Y axis (0=down, 180=up); ``az`` is the azimuth
    in the XZ plane (``original/xyz2azel.m``).
    """
    r = np.sqrt(x**2 + y**2 + z**2)
    el = np.rad2deg(np.arccos(y / r))
    az = np.rad2deg(np.arctan2(z, x))
    return float(r), float(az), float(el)


def vector(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Older elevation/azimuth/magnitude convention ``(el, az, mag)``.

    Uses ``atan`` (no quadrant info) — kept distinct from :func:`xyz2azel`
    (``original/vector.m``).
    """
    mag = np.sqrt(x**2 + y**2 + z**2)
    el = 90.0 - np.rad2deg(np.arctan(y / x))
    az = np.rad2deg(np.arctan(z / x))
    return float(el), float(az), float(mag)


def dihedral(n1: npt.ArrayLike, n2: npt.ArrayLike) -> float:
    """Acute angle (degrees) between two plane normals (``original/dihedral.m``)."""
    a = np.asarray(n1, dtype=float)
    b = np.asarray(n2, dtype=float)
    di = np.rad2deg(
        np.arccos(np.abs(np.dot(a, b)) / (np.linalg.norm(a) * np.linalg.norm(b)))
    )
    return float(di)


def spatial_angle(v1: npt.ArrayLike, v2: npt.ArrayLike) -> float:
    """Full angle (0-180 degrees) between two 3-vectors.

    The numerically-robust ``rad2deg(atan2(norm(cross), dot))`` form used by the
    GUI's spatial-angle converter (``braveheart_gui.m:5360``). Because it uses
    ``norm(cross(...))`` (always >= 0) the result spans the full ``[0, 180]``,
    unlike :func:`dihedral`, which takes ``abs(dot)`` and returns the acute angle.
    """
    a = np.asarray(v1, dtype=float)
    b = np.asarray(v2, dtype=float)
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b)), np.dot(a, b))))


def center_of_mass(signal: npt.ArrayLike) -> int:
    """1-based weighted centroid (center of voltage) of a signal, rounded.

    ``com = round(sum(i * signal(i)) / sum(signal))`` with 1-based weights
    ``i = 1..N`` (``original/center_of_mass.m``). Returns a 1-based sample index.
    """
    # MATLAB-parity: 1-based weights + round-half-away-from-zero
    sig = np.asarray(signal, dtype=float).ravel()
    weights = np.arange(1, sig.size + 1, dtype=float)
    com = np.sum(weights * sig) / np.sum(sig)
    return int(matlab_round(com))


def ecg_axis(r1: float, s1: float, rf: float, sf: float) -> float:
    """Frontal-plane QRS axis (degrees) from lead I and aVF net amplitudes.

    Includes the Novosel augmented-lead correction ``2/sqrt(3)``
    (``original/ecg_axis.m``).
    """
    rx = r1 - abs(s1)
    ry = (2.0 / np.sqrt(3.0)) * (rf - abs(sf))
    return float(np.rad2deg(np.arctan2(ry, rx)))


def loop_rotation_dir(
    x: npt.ArrayLike,
    y: npt.ArrayLike,
    z: npt.ArrayLike,
    normal: npt.ArrayLike,
    horizontal: npt.ArrayLike,
    vertical: npt.ArrayLike,
    threshold: float,
) -> tuple[str, float]:
    """VCG-loop rotation direction and signed area (``original/loop_rotation_dir.m``).

    Projects each 3-D point onto the plane perpendicular to ``normal``,
    re-expresses in the ``(horizontal, vertical)`` 2-D basis, and computes the
    closed Shoelace signed area (halved). ``signed_area > 0`` and ``|.| >
    threshold`` -> ``'CCW'``; ``< 0`` and ``|.| > threshold`` -> ``'CW'``; else
    ``'Indeterminate'``. Coordinate convention (+X left, +Y feet, +Z posterior)
    fixes the handedness — preserve exactly.
    """
    pts = np.column_stack(
        [
            np.asarray(x, dtype=float).ravel(),
            np.asarray(y, dtype=float).ravel(),
            np.asarray(z, dtype=float).ravel(),
        ]
    )
    n = np.asarray(normal, dtype=float)
    h = np.asarray(horizontal, dtype=float)
    v = np.asarray(vertical, dtype=float)

    # project each point onto the plane perpendicular to the normal
    projected = pts - np.outer(pts @ n, n)
    new_x = projected @ h
    new_y = projected @ v

    # Shoelace signed area, closing the loop
    area = float(
        np.sum(new_x[:-1] * new_y[1:] - new_x[1:] * new_y[:-1])
        + (new_x[-1] * new_y[0] - new_x[0] * new_y[-1])
    )
    signed_area = area / 2.0

    if signed_area > 0 and abs(signed_area) > threshold:
        direction = "CCW"
    elif signed_area < 0 and abs(signed_area) > threshold:
        direction = "CW"
    else:
        direction = "Indeterminate"
    return direction, signed_area
