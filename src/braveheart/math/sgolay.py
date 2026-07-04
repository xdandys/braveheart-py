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


def sgolay_deriv1(
    x: npt.ArrayLike, order: int, framelen: int
) -> npt.NDArray[np.float64]:
    """1st derivative via ``conv(signal, -g[:,1], 'same')`` (as used in the code)."""
    g = matlab_sgolay(order, framelen)
    return np.convolve(np.asarray(x, dtype=float).ravel(), -g[:, 1], mode="same")


def matlab_polyfit(
    x: npt.ArrayLike, y: npt.ArrayLike, deg: int
) -> npt.NDArray[np.float64]:
    """MATLAB ``polyfit`` == ``numpy.polyfit`` (same high->low coefficient order)."""
    return np.polyfit(
        np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel(), deg
    )
