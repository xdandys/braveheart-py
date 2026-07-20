"""Baseline-wander removal (MATLAB parity).

Ports ``original/wander_remove.m``::

    max_lvl = wmaxlev(length(signal), wavelet_name_lf);
    [A,D]   = wavedec(signal, max_lvl, wavelet_name_lf);
    approx  = wrcoef('a', A, D, wavelet_name_lf, n);   % level-n approximation
    out     = signal - approx;

``wrcoef('a',A,D,wname,n)`` reconstructs the level-n approximation from a
max_lvl-deep decomposition. Since ``approx_n = approx_max + sum(details_{n+1..max})``,
we keep the level-max approximation and detail bands at levels n+1..max, zero the
detail bands at levels 1..n, and invert with ``pywt.waverec``.

MATLAB's default DWT extension mode 'sym' (half-point symmetric) == pywt
'symmetric'; ``wmaxlev(L,w)`` == ``pywt.dwt_max_level(L, filter_len)``.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pywt

from braveheart.math.arrays import middlethird, mirror


def wmaxlev(data_len: int, wavelet: str) -> int:
    """Match MATLAB ``wmaxlev``: maximum useful decomposition level."""
    w = pywt.Wavelet(wavelet)
    return int(pywt.dwt_max_level(data_len, w.dec_len))


def wander_remove(
    signal: npt.ArrayLike,
    wavelet_name_lf: str,
    n: int,
    *,
    freq: float | None = None,
    hr: float | None = None,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], int]:
    """Return ``(signal_nowander, approx_signal, max_lvl)``.

    ``n`` is the reconstruction (approximation) level used as the baseline
    estimate. Following ``wander_remove.m``, ``n == 0`` selects the level
    automatically from the heart-rate frequency so all content below the HR
    frequency is removed: ``n = ceil(log2((freq/2)/(hr/60)))``. The auto path
    requires ``freq`` and ``hr`` (used by ``ecgfilter`` LF pass with
    ``wavelet_level_lf == 0`` and by ``noise_test``'s LF branch, ``hr = 30``).

    The third return value is ``max_lvl`` (the ``wmaxlev`` decomposition depth),
    matching the Stage-2 golden — not MATLAB's ``lvl = n``. Callers that need the
    chosen reconstruction level (e.g. ``ecgfilter``) compute it themselves.
    """
    # MATLAB-parity: do not change without re-running the golden
    sig = np.asarray(signal, dtype=float).ravel()
    max_lvl = wmaxlev(sig.size, wavelet_name_lf)

    if n == 0:
        if freq is None or hr is None:
            raise ValueError("wander_remove: n == 0 (auto level) requires freq and hr")
        freq_c = hr / 60.0  # HR frequency cutoff
        n = int(np.ceil(np.log2((freq / 2.0) / freq_c)))
    if not 0 < n <= max_lvl:
        raise ValueError(
            f"wander_remove: reconstruction level {n} out of range 1..{max_lvl}"
        )

    coeffs = pywt.wavedec(sig, wavelet_name_lf, mode="symmetric", level=max_lvl)
    # coeffs = [cA_L, cD_L, cD_{L-1}, ..., cD_1]; details 1..n are the last n.
    kept = [coeffs[0]] + [np.array(c) for c in coeffs[1:]]
    for i in range(1, n + 1):
        kept[-i] = np.zeros_like(kept[-i])

    approx = pywt.waverec(kept, wavelet_name_lf, mode="symmetric")
    approx = approx[: sig.size]  # waverec can return one extra sample

    return sig - approx, approx, max_lvl


def baseline_wander_trend(
    leads: dict[str, npt.ArrayLike],
    hz: float,
    hr: float,
    wavelet_name: str,
    level: int,
) -> dict[str, npt.NDArray[np.float64]]:
    """Per-lead baseline-wander trend for the Noise Reduction figure.

    Ports the blue-dashed trend loop of ``noise_reduction_figure.m:109-163``: for
    each raw lead, ``middlethird(wander_remove(mirror(lead), wavelet_name, level,
    freq=hz, hr=hr)[approx])`` — i.e. mirror the lead to tame wavelet edge effects,
    keep the level-``level`` *approximation* (the low-frequency baseline estimate,
    ``wander_remove``'s 2nd return), then trim back to the central third.

    The figure drives this from ``aps.wavelet_name_highpass`` /
    ``aps.wavelet_level_highpass`` (the baseline-wander pass params; see the naming
    inversion note in :mod:`braveheart.signal.ecgfilter`) and ``handles.maxRR_hr``.
    This is *not* the same quantity as ``noise_test``'s LF component, which uses the
    auto level (``level == 0``) and ``hr = 30`` — hence a distinct function.

    ``level == 0`` selects the auto reconstruction level from ``hr`` (see
    :func:`wander_remove`); the input dict may be keyed by any lead names and the
    result reuses those same keys.
    """
    return {
        name: middlethird(
            wander_remove(
                mirror(np.asarray(sig, dtype=float).ravel()),
                wavelet_name,
                level,
                freq=hz,
                hr=hr,
            )[1]
        )
        for name, sig in leads.items()
    }
