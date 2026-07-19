"""``BeatStats`` + ``HRVCalc`` -- beat-interval and HRV statistics.

Ports ``original/Beat_Stats.m`` and ``original/HRV_Calc.m``. Unlike the other
``metrics/`` containers (one scalar per field), several fields here are
**variable-length vectors** (``RR``, ``RR_n``, ``RR_pct``, ``RR_sd`` …), so
:meth:`values` cannot be a flat array and golden comparison is per-field.

MATLAB empty (``[]``) vs NaN is preserved: HRV fields that MATLAB leaves ``[]``
(the ``<= 1`` RR-interval case) become empty arrays -- or ``None`` for the scalar
``SDNN/SDRR/RMSSD_*`` -- here, not NaN, so ``cells()`` renders the MATLAB empty
cell (``writecell([])`` -> ``""``) rather than the string ``"NaN"``. A *real* NaN
(the distinct ``> 1`` RR case where ``RR_n`` collapses, ``std([]) = NaN``) is
kept as NaN and still renders ``"NaN"``. ``std`` uses the sample (``ddof=1``)
denominator and ``rms`` is ``sqrt(mean(x**2))``.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np
import numpy.typing as npt

from braveheart.core._export import format_cell_numeric
from braveheart.core.beats import Beats
from braveheart.math.quantile import matlab_median_omitnan, matlab_quantile
from braveheart.math.rounding import matlab_round


def _round3(x: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """MATLAB ``round(x, 3)`` (round-half-away-from-zero to 3 decimals)."""
    return matlab_round(x * 1000.0) / 1000.0


def _rms(x: npt.NDArray[np.float64]) -> float:
    """MATLAB ``rms(x)`` = ``sqrt(mean(x**2))``."""
    return float(np.sqrt(np.mean(x**2)))


def _std1(x: npt.NDArray[np.float64]) -> float:
    """MATLAB ``std(x)`` (sample std, ``ddof=1``).

    MATLAB-parity: ``std`` of a single observation is ``0`` (not ``0/0`` -> NaN);
    ``std([])`` is NaN. Matches ``std(RR_n)`` in ``HRV_Calc.m`` when only one
    normal-to-normal interval survives (e.g. a 3-beat record -> SDNN = 0).
    """
    if x.size == 0:
        return float("nan")
    if x.size == 1:
        return 0.0
    return float(np.std(x, ddof=1))


@dataclass(frozen=True)
class HRVCalc:
    """Basic HRV indices from a :class:`Beats` rhythm (``HRV_Calc.m`` order)."""

    RR_n: npt.NDArray[np.float64]
    RR: npt.NDArray[np.float64]
    RR_sd_n: npt.NDArray[np.float64]
    RR_sd: npt.NDArray[np.float64]
    RR_pct_n: npt.NDArray[np.float64]
    RR_pct: npt.NDArray[np.float64]
    SDNN: float | None
    SDRR: float | None
    RMSSD_n: float | None
    RMSSD_all: float | None

    @classmethod
    def from_beats(cls, beats: Beats, sample_time: float) -> HRVCalc:
        """Compute HRV indices (``HRV_Calc`` constructor).

        Rebuilds the full beat list from ``QRS`` plus the four ``QRS_rem_*``
        removal lists, marks removed beats, and derives RR (all beats) and RR_n
        (both neighbours kept). ``sample_time`` is ms/sample.
        """
        empty = np.array([], dtype=float)

        removed = np.concatenate(
            [
                np.asarray(beats.QRS_rem_outlier, dtype=float).ravel(),
                np.asarray(beats.QRS_rem_pvc, dtype=float).ravel(),
                np.asarray(beats.QRS_rem_manual, dtype=float).ravel(),
                np.asarray(beats.QRS_rem_bad, dtype=float).ravel(),
            ]
        )
        qrs = np.asarray(beats.QRS, dtype=float).ravel()
        all_beats = np.concatenate([qrs, removed])
        markers = np.concatenate([np.zeros(qrs.size), np.ones(removed.size)])
        srt = np.argsort(all_beats, kind="stable")
        all_beats = all_beats[srt]
        markers = markers[srt]

        rr = np.diff(all_beats) * sample_time

        # RR_n: only consecutive pairs where BOTH beats were kept.
        keep = (markers[:-1] == 0) & (markers[1:] == 0)
        rr_n_samp = np.diff(all_beats)[keep]
        rr_n = rr_n_samp * sample_time if rr_n_samp.size else empty

        if rr.size > 1:
            # A zero RR interval (two R-peaks on the same sample — e.g. a beat added
            # back onto its own QRS_rem_* removal marker) gives Inf here. That matches
            # MATLAB exactly; only numpy is loud about it, so silence the divide.
            with np.errstate(divide="ignore", invalid="ignore"):
                rr_pct = np.zeros(rr.size)
                rr_pct[1:] = 100.0 * (rr[1:] - rr[:-1]) / rr[:-1]
                rr_pct = _round3(rr_pct)

                if rr_n.size > 1:
                    rr_pct_n = np.zeros(rr_n.size)
                    rr_pct_n[1:] = 100.0 * (rr_n[1:] - rr_n[:-1]) / rr_n[:-1]
                    rr_pct_n = _round3(rr_pct_n)
                else:
                    rr_pct_n = empty

            rr_sd_n = np.concatenate([[0.0], np.diff(rr_n)]) if rr_n.size > 1 else empty
            rr_sd = np.concatenate([[0.0], np.diff(rr)])

            sdrr: float | None = _std1(rr)
            sdnn: float | None = _std1(rr_n)
            rmssd_all: float | None = _rms(np.diff(rr))
            rmssd_n: float | None = (
                _rms(np.diff(rr_n)) if rr_n.size > 1 else float("nan")
            )
        else:
            # <= 1 RR interval: MATLAB HRV_Calc leaves these []; render as the
            # empty cell (None -> "") rather than "NaN". Distinct from a real NaN
            # in the > 1 branch above (RR_n collapsed -> std([]) = NaN).
            rr_pct = empty
            rr_pct_n = empty
            rr_sd_n = empty
            rr_sd = empty
            sdrr = sdnn = rmssd_all = rmssd_n = None

        return cls(
            RR_n=rr_n, RR=rr, RR_sd_n=rr_sd_n, RR_sd=rr_sd,
            RR_pct_n=rr_pct_n, RR_pct=rr_pct, SDNN=sdnn, SDRR=sdrr,
            RMSSD_n=rmssd_n, RMSSD_all=rmssd_all,
        )  # fmt: skip

    @staticmethod
    def labels() -> list[str]:
        """The 10 HRV field names in order (``HRV_Calc`` properties)."""
        return [f.name for f in fields(HRVCalc)]


@dataclass(frozen=True)
class BeatStats:
    """QRS/JT/QT interval stats + embedded HRV (``Beat_Stats.m`` property order)."""

    qrs_median: float
    qrs_min: float
    qrs_max: float
    qrs_iqr: float
    jt_median: float
    jt_min: float
    jt_max: float
    jt_iqr: float
    qt_median: float
    qt_min: float
    qt_max: float
    qt_iqr: float
    RR_n: npt.NDArray[np.float64]
    RR_pct_n: npt.NDArray[np.float64]
    RR_sd_n: npt.NDArray[np.float64]
    RR: npt.NDArray[np.float64]
    RR_pct: npt.NDArray[np.float64]
    RR_sd: npt.NDArray[np.float64]
    SDNN: float | None
    SDRR: float | None
    RMSSD_n: float | None
    RMSSD_all: float | None

    @classmethod
    def from_beats(cls, beats: Beats, sample_time: float) -> BeatStats:
        """Compute interval stats + HRV (``Beat_Stats`` constructor).

        ``qrs = sample_time*(S-Q)``, ``jt = sample_time*(Tend-S)``, ``qt =
        sample_time*(Tend-Q)`` over all beats; each gets median (NaN-omitting),
        min, max, and IQR. Then embeds an :class:`HRVCalc` (note the re-grouped
        field order relative to ``HRVCalc``).
        """
        s = np.asarray(beats.S, dtype=float).ravel()
        q = np.asarray(beats.Q, dtype=float).ravel()
        tend = np.asarray(beats.Tend, dtype=float).ravel()
        qrs = sample_time * (s - q)
        jt = sample_time * (tend - s)
        qt = sample_time * (tend - q)

        hrv = HRVCalc.from_beats(beats, sample_time)

        return cls(
            qrs_median=matlab_median_omitnan(qrs),
            qrs_min=_nanmin(qrs), qrs_max=_nanmax(qrs), qrs_iqr=_iqr(qrs),
            jt_median=matlab_median_omitnan(jt),
            jt_min=_nanmin(jt), jt_max=_nanmax(jt), jt_iqr=_iqr(jt),
            qt_median=matlab_median_omitnan(qt),
            qt_min=_nanmin(qt), qt_max=_nanmax(qt), qt_iqr=_iqr(qt),
            RR_n=hrv.RR_n, RR_pct_n=hrv.RR_pct_n, RR_sd_n=hrv.RR_sd_n,
            RR=hrv.RR, RR_pct=hrv.RR_pct, RR_sd=hrv.RR_sd,
            SDNN=hrv.SDNN, SDRR=hrv.SDRR, RMSSD_n=hrv.RMSSD_n, RMSSD_all=hrv.RMSSD_all,
        )  # fmt: skip

    @staticmethod
    def labels() -> list[str]:
        """The 22 field names in order (``Beat_Stats`` properties)."""
        return [f.name for f in fields(BeatStats)]

    def cells(self) -> list[str]:
        """CSV cells (``Beat_Stats.cells``): every field ``mat2str(x')``-stripped.

        Scalar interval stats render as bare numbers; the variable-length RR/HRV
        vectors render space-joined (e.g. ``"936 936 938"``).
        """
        return [format_cell_numeric(getattr(self, n)) for n in self.labels()]


def _nanmin(x: npt.NDArray[np.float64]) -> float:
    """MATLAB ``min(x)`` (skips NaN); empty/all-NaN -> NaN."""
    return float(np.nanmin(x)) if x.size and not np.all(np.isnan(x)) else float("nan")


def _nanmax(x: npt.NDArray[np.float64]) -> float:
    """MATLAB ``max(x)`` (skips NaN); empty/all-NaN -> NaN."""
    return float(np.nanmax(x)) if x.size and not np.all(np.isnan(x)) else float("nan")


def _iqr(x: npt.NDArray[np.float64]) -> float:
    """MATLAB ``iqr(x)`` = 75th - 25th Hazen percentile (NaN-omitting via prctile)."""
    # MATLAB-parity: uses the Hazen-quantile prctile (NaN behaviour untested here;
    # the clean-sinus goldens have no NaN fiducials).
    lo, hi = matlab_quantile(x, np.array([0.25, 0.75]))
    return float(hi - lo)
