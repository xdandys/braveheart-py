"""Baseline correction (MATLAB parity for ``baseline_shift_hfs.m`` /
``baseline_voltage.m``).

``baseline_shift_hfs`` estimates a per-lead DC shift from the low-slope regions
of the signal (where a Savitzky-Golay first derivative is small) and subtracts
it. ``baseline_voltage`` measures the residual VM voltage just after the T wave
for quality metrics.

Both are pure-array here; the Stage-5 ``ECG12`` / ``VCG`` classes wrap them.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from braveheart.math.rounding import matlab_round
from braveheart.math.sgolay import sgolay_deriv1

# baseline_shift_hfs stacking order (== ECG12 constructor order).
LEAD_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avR", "avF", "avL",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


def baseline_shift_hfs(
    leads: dict[str, npt.ArrayLike],
    freq: float,
    qrs: npt.ArrayLike,
) -> tuple[dict[str, npt.NDArray[np.float64]], npt.NDArray[np.float64]]:
    """Return ``(shifted_leads, shifts)`` (shifts in :data:`LEAD_ORDER`).

    ``qrs`` are 0-based R-peak sample indices. The low-slope median is measured
    over the span between the first and last R peak; the resulting shift is
    subtracted from the whole lead.
    """
    ecg = np.vstack(
        [np.asarray(leads[name], dtype=float).ravel() for name in LEAD_ORDER]
    )
    n = ecg.shape[1]  # MATLAB max(size(ECG)) == signal length for real signals
    qrs = np.asarray(qrs).astype(int).ravel()
    nqrs = qrs.size

    # Savitzky-Golay differentiation filter; framelen must be odd.
    framelen = int(matlab_round(0.1 * n / nqrs))
    if framelen % 2 == 0:
        framelen += 1
    order = 4

    lo, hi = int(qrs[0]), int(qrs[-1])  # inclusive span
    shifts = np.zeros(12, dtype=float)
    for k in range(12):
        seg = ecg[k, lo : hi + 1]
        dx = np.abs(sgolay_deriv1(seg, order, framelen))
        small = dx.max() / 50.0
        ind = dx < small
        shifts[k] = float(np.median(seg[ind]))

    out = {name: ecg[k] - shifts[k] for k, name in enumerate(LEAD_ORDER)}
    return out, shifts


def baseline_voltage(vm: npt.ArrayLike, hz: float, tend: int) -> float:
    """Median VM voltage in the 30 ms after T-end (``baseline_voltage.m``).

    ``tend`` is the 0-based index of the T-wave-end sample. The window is the
    ``round(30*hz/1000)`` samples immediately after it, clamped to the signal end.
    """
    vm = np.asarray(vm, dtype=float).ravel()
    extra = int(matlab_round(30 * hz / 1000.0))
    leftover = vm.size - (tend + 1)
    if leftover >= extra:
        seg = vm[tend + 1 : tend + 1 + extra]
    else:
        seg = vm[tend + 1 :]
    return float(np.median(seg))
