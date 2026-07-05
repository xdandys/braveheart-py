"""Savitzky-Golay differentiation + ``polyfit`` (MATLAB parity).

Ports the ``sgolay`` usage in ``original/baseline_shift_hfs.m`` and
``original/VCG.m`` and the ``polyfit`` usage in ``original/findTGauss.m``.
(``medfilt1``, the third ``misc_signal`` straggler, lives in
``braveheart.signal.medfilt`` since it is a filtering op.)
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt


def matlab_sgolay(order: int, framelen: int) -> npt.NDArray[np.float64]:
    """MATLAB ``sgolay`` differentiation matrix ``g`` (framelen x order+1).

    Column ``p`` of ``g`` is the FIR filter whose dot product with a length-
    ``framelen`` window yields the p-th least-squares polynomial coefficient.
    The code uses ``conv(x, -g[:,1], 'same')`` for the 1st derivative (MATLAB's
    ``factorial(1)/(-dt)^1 * g(:,2)`` with dt=1).
    """
    # MATLAB-parity: do not change without re-running the golden
    half = (framelen - 1) / 2.0
    s = np.arange(-half, half + 1.0)
    vander = np.vander(s, order + 1, increasing=True)  # columns s^0 .. s^order
    return np.asarray(vander @ np.linalg.inv(vander.T @ vander), dtype=float)


def _conv_same_matlab(
    x: npt.NDArray[np.float64], k: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """MATLAB ``conv(x, k, 'same')`` — central part sized to ``x`` (the first arg).

    NumPy's ``convolve(mode="same")`` returns ``max(len(x), len(k))`` samples, so a
    kernel longer than the signal yields an oversized result. MATLAB always returns
    ``len(x)`` samples centred on the full convolution. This matters in
    ``baseline_shift_hfs`` where ``framelen`` (kernel length) can exceed the inter-QRS
    ``seg`` length on short/low-rate records.
    """
    # MATLAB-parity: slice the 'full' convolution to len(x) centred on x. Identical
    # to numpy mode="same" when len(k) <= len(x); do not change without re-running
    # the golden.
    full = np.convolve(x, k, mode="full")
    start = (len(k) - 1) // 2
    return full[start : start + len(x)]


def sgolay_deriv1(
    x: npt.ArrayLike, order: int, framelen: int
) -> npt.NDArray[np.float64]:
    """1st derivative via ``conv(signal, -g[:,1], 'same')`` (as used in the code)."""
    g = matlab_sgolay(order, framelen)
    return _conv_same_matlab(np.asarray(x, dtype=float).ravel(), -g[:, 1])


def matlab_polyfit(
    x: npt.ArrayLike, y: npt.ArrayLike, deg: int
) -> npt.NDArray[np.float64]:
    """MATLAB ``polyfit`` == ``numpy.polyfit`` (same high->low coefficient order)."""
    return np.polyfit(
        np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel(), deg
    )
