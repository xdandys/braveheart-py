"""Rate-corrected and derived ECG intervals (JT, QTc Bazett, QTc Fridericia).

MATLAB computes these three inline in the GUI (``update_gui_values.m:126-135``) rather
than in a metrics module, so no ``VCGCalc`` field carries them. They are clinical
formulas, not presentation logic, so the port extracts them here (``PORTING-GUI.md`` §3
compute-escape) and the GUI merely calls this.

Do not confuse the ``jt`` here with :class:`~braveheart.metrics.beat_stats.BeatStats`'
``jt_median``/``jt_min``/… (per-beat JT across the rhythm strip) or ``VCGCalc``'s
``vm_tpeak_tend_jt_ratio`` (whose internal JT is Q-relative, in samples). This ``jt`` is
the median beat's ``qt_int - qrs_int``, in milliseconds.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class DerivedIntervals:
    """The three intervals derived from ``qt_int``/``qrs_int``/HR, in milliseconds."""

    jt: float
    qtc_bazett: float
    qtc_fridericia: float


def derived_intervals(qt_int: float, qrs_int: float, hr: float) -> DerivedIntervals:
    """Derive JT and the two rate-corrected QTs (``update_gui_values.m:126-135``).

    With RR (in seconds) taken as ``60 / hr``:

    - JT = ``qt_int - qrs_int``
    - QTc Bazett = ``qt_int / sqrt(RR)``
    - QTc Fridericia = ``qt_int / cbrt(RR)``

    ``qt_int``/``qrs_int`` are the median beat's intervals in ms
    (:class:`~braveheart.metrics.vcg_calc.VCGCalc`), and ``hr`` is the first-pass heart
    rate (``BatchOutput.hr_orig``) — the same pairing MATLAB uses.

    MATLAB-parity: **unguarded**. A zero HR gives an infinite RR and hence a QTc of 0;
    a NaN in any input propagates. Callers format the result, they do not sanitize it.
    """
    # MATLAB-parity: MATLAB's 60/0 is Inf, where Python's float division raises.
    rr = math.inf if hr == 0 else 60.0 / hr
    # MATLAB-parity: this is `nthroot(rr, 3)` spelled out — take the cube root of the
    # magnitude and restore the sign, so a negative RR stays real. `math.cbrt` would be
    # the obvious call but is one ulp off MATLAB; `abs(rr) ** (1/3)` agrees exactly.
    cube_root = math.copysign(abs(rr) ** (1 / 3), rr)
    return DerivedIntervals(
        jt=qt_int - qrs_int,
        qtc_bazett=qt_int / math.sqrt(rr),
        qtc_fridericia=qt_int / cube_root,
    )


__all__ = ["DerivedIntervals", "derived_intervals"]
