"""MODWT-based wavelet denoising — MATLAB ``wden(...,'modwtsqtwolog','s','mln',...)``.

Replicates ``original/ecgfilter.m:82`` (BraveHeart high-frequency wavelet
filter)::

    L1 = wden(L1, 'modwtsqtwolog', 's', 'mln', wavelet_level, wavelet_name);

with ``wavelet_level=10`` and ``wavelet_name='db4'``. Matches MATLAB to ~1e-11.

Algorithm:
  1. ``w = modwt(x, level, wname)`` — (level+1) x N.
  2. Universal ('sqtwolog') threshold ``THR = sqrt(2*log(N))``.
  3. 'mln' level-dependent noise rescaling: for each detail level ``j`` (1-based)
     ``sigma_j = (median(|w_j|) / 0.6745) * 2^(-(j-1)/2)``. The ``2^(-(j-1)/2)``
     factor converts the MODWT coefficient scale (energy grows by ``2^(j-1)``
     vs the orthonormal DWT) to the DWT-equivalent scale MATLAB estimates noise
     on. Per-level threshold ``t_j = THR * sigma_j``.
  4. Soft-threshold ('s') each detail level; the scaling row is left untouched.
  5. ``x_denoised = imodwt(w, wname)``.

The ``2^(-(j-1)/2)`` factor is the one detail not obvious from the MATLAB docs;
it was confirmed empirically against the ``wden_out`` golden.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.signal.modwt import imodwt, modwt


def _soft(x: npt.NDArray[np.float64], t: float) -> npt.NDArray[np.float64]:
    return np.sign(x) * np.maximum(np.abs(x) - t, 0.0)


def wden_modwtsqtwolog_mln(
    x: npt.ArrayLike, level: int, wname: str
) -> npt.NDArray[np.float64]:
    """Replicate ``wden(x, 'modwtsqtwolog', 's', 'mln', level, wname)``."""
    # MATLAB-parity: do not change without re-running the golden
    sig = np.asarray(x, dtype=float).ravel()
    n = sig.size
    w = modwt(sig, level, wname)
    thr = np.sqrt(2.0 * np.log(n))
    denoised = w.copy()
    for j in range(level):  # 0-based; MODWT level = j + 1
        sigma = (np.median(np.abs(w[j])) / 0.6745) * 2.0 ** (-j / 2.0)
        denoised[j] = _soft(w[j], thr * sigma)
    # scaling row denoised[level] left untouched
    return imodwt(denoised, wname)


def wden(
    x: npt.ArrayLike,
    tptr: str = "modwtsqtwolog",
    sorh: str = "s",
    scal: str = "mln",
    level: int = 10,
    wname: str = "db4",
) -> npt.NDArray[np.float64]:
    """Thin wrapper mirroring the MATLAB signature for BraveHeart's parameters."""
    if tptr != "modwtsqtwolog" or sorh != "s" or scal != "mln":
        raise NotImplementedError(
            "Only wden(x,'modwtsqtwolog','s','mln',level,wname) is ported."
        )
    return wden_modwtsqtwolog_mln(x, level, wname)
