"""``Quality`` -- ECG/annotation quality flags (``original/Quality.m``).

Flags median-beat annotations that are suspicious or unlikely to be correct. Of
the 18 properties, the first 12 plus ``missing_lead``/``nnet_flag``/``nnet_nan``/
``nnet_se`` are **0/1 flags** (1 = out of range / suspicious), while
``prob_value`` (the logistic-regression good-quality probability) and ``sum_se``
(the NNetV2 Shannon entropy) store actual values.

All 18 fields are stored as ``float`` so :meth:`values` is a uniform array (the
golden ``obj2struct`` likewise casts every property to double). Flag polarity and
the flag-vs-value split follow ``Quality.m`` exactly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

import numpy as np
import numpy.typing as npt

from braveheart.annotate.median import CorrelationTest
from braveheart.core.beats import Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG
from braveheart.metrics.qualparams import QUALITY_ONLY_FIELDS, Qualparams
from braveheart.metrics.vcg_calc import tpeak_loc
from braveheart.signal.baseline import baseline_voltage
from braveheart.signal.noise import missing_leads


def _isblank(x: float | None) -> bool:
    """MATLAB ``isempty(x) || isnan(x)`` for a scalar (None = empty)."""
    return x is None or (isinstance(x, float) and math.isnan(x))


def _flag(val: float | None, lo: float, hi: float) -> float:
    """1.0 if ``val`` is empty/NaN or outside ``[lo, hi]``; else 0.0 (bounds OK)."""
    if _isblank(val):
        return 1.0
    assert val is not None
    return 1.0 if (val < lo or val > hi) else 0.0


@dataclass(frozen=True)
class Quality:
    """The 18 quality flags/values of a median beat (fields in ``Quality.m`` order)."""

    qt: float
    qrs: float
    tpqt: float
    t_mag: float
    hr: float
    num_beats: float
    pct_beats_removed: float
    corr: float
    baseline: float
    hf_noise: float
    lf_noise: float
    prob: float
    missing_lead: float
    prob_value: float
    nnet_flag: float
    nnet_nan: float
    nnet_se: float
    sum_se: float

    @classmethod
    def from_beats(
        cls,
        med_vcg: VCG,
        ecg_raw: ECG12,
        beats: Beats,
        medianbeat: Beats,
        hr: float,
        num_initial_beats: int,
        corr: CorrelationTest,
        noise: npt.ArrayLike,
        aps: object,  # noqa: ARG003 - Annoparams; maxBPM/pkthresh are vestigial
        qps: Qualparams,
    ) -> Quality:
        """Assess quality (``Quality`` constructor).

        ``med_vcg`` is the median VCG, ``ecg_raw`` the unfiltered 12-lead ECG,
        ``beats`` the post-removal rhythm, ``medianbeat`` the single median beat's
        fiducials (0-based). If any median fiducial is NaN, returns a
        :meth:`zero` object with the NNet/prob flags set (mirrors the early-out).
        """
        # Assert Quality has exactly 5 more fields than Qualparams (the flags
        # with no range). Kept from Quality.m:188.
        assert len(qps.labels()) == len(cls.labels()) - len(QUALITY_ONLY_FIELDS)

        sum_se = medianbeat.sum_se  # float or None (empty)

        # Early-out: a missing median fiducial => bad quality.
        if np.isnan(medianbeat.beatmatrix()).any():
            zvals = dict.fromkeys(cls.labels(), 0.0)
            zvals["nnet_flag"] = 1.0
            zvals["nnet_nan"] = 1.0
            zvals["prob"] = 1.0
            zvals["prob_value"] = float("nan")
            if not _isblank(sum_se):
                assert sum_se is not None
                zvals["nnet_se"] = 1.0
                zvals["sum_se"] = float(sum_se)
            else:
                zvals["nnet_se"] = 0.0
                zvals["sum_se"] = float("nan")
            return cls(**zvals)

        q0 = float(medianbeat.Q.item())
        s0 = float(medianbeat.S.item())
        t0 = float(medianbeat.T.item())
        tend0 = float(medianbeat.Tend.item())
        sample_time = med_vcg.sample_time()
        vm = np.asarray(med_vcg.VM, dtype=float)

        # tpqt: 3rd return of tpeak_loc (already a ratio in samples). tpeak_loc is
        # 1-based, so lift the 0-based fiducials with +1.
        _, _, tpqt, _ = tpeak_loc(q0 + 1.0, s0 + 1.0, t0 + 1.0, tend0 + 1.0)

        qrs = sample_time * (s0 - q0)
        qt = sample_time * (tend0 - q0)
        # MATLAB VM(S+1:Tend) 1-based inclusive -> 0-based VM[s0+1 : tend0+1].
        # MATLAB-parity: on a degenerate median beat with Tend <= S the slice is
        # empty; MATLAB max([]) returns [] (undefined), so map the empty slice to
        # NaN. Downstream the NaN forces prob_value = NaN and flags t_mag as bad,
        # and the file still gets a row (only VCG-morph later NaNs) -- matching
        # MATLAB rather than aborting batch_calc.
        seg = vm[int(s0) + 1 : int(tend0) + 1]
        t_mag = float(np.max(seg)) if seg.size else float("nan")

        num_beats = beats.length()
        pct_beats_removed = 100.0 * (num_initial_beats - num_beats) / num_initial_beats

        baseline = baseline_voltage(vm, med_vcg.hz, int(tend0))

        missing_lead, _ = missing_leads(ecg_raw.leads)

        nnet_flag = 0.0 if medianbeat.nnet_flag is None else float(medianbeat.nnet_flag)
        nnet_nan = 0.0 if medianbeat.nnet_nan is None else float(medianbeat.nnet_nan)

        corr_min = float(min(corr.x, corr.y, corr.z))
        noise = np.asarray(noise, dtype=float).ravel()
        hf_noise = float(noise[0])
        lf_noise = float(noise[1])

        # Logistic-regression good-quality probability.
        if (
            nnet_flag == 1.0
            or nnet_nan == 1.0
            or missing_lead == 1
            or math.isnan(corr_min)
            or math.isnan(baseline)
            or math.isnan(t_mag)
            or math.isnan(tpqt)
        ):
            prob_value = float("nan")
        else:
            # MATLAB-parity: logistic coefficients from Quality.m:162-166; do not
            # change without re-running the golden.
            p = (
                -22.56276
                + (18.21152 * corr_min)
                + (-87.59086 * baseline)
                + (9.061254 * t_mag)
                + (11.1939 * tpqt)
            )
            prob_value = math.exp(p) / (1.0 + math.exp(p))

        # nnet_se range-check uses the raw sum_se value (empty -> flagged, then
        # forced to 0 below because it was not computed).
        nnet_se_val: float | None = sum_se

        # Flag each Qualparams-ranged metric (1 = out of range / suspicious).
        wksp: dict[str, float | None] = {
            "qrs": qrs,
            "qt": qt,
            "tpqt": tpqt,
            "t_mag": t_mag,
            "hr": hr,
            "num_beats": float(num_beats),
            "pct_beats_removed": pct_beats_removed,
            "corr": corr_min,
            "baseline": baseline,
            "hf_noise": hf_noise,
            "lf_noise": lf_noise,
            "prob": prob_value,
            "nnet_se": nnet_se_val,
        }
        vals: dict[str, float] = {}
        for name in qps.labels():
            lo, hi = getattr(qps, name)
            vals[name] = _flag(wksp[name], lo, hi)

        vals["missing_lead"] = float(missing_lead)
        vals["prob_value"] = prob_value
        vals["nnet_flag"] = nnet_flag
        vals["nnet_nan"] = nnet_nan
        vals["sum_se"] = float("nan") if _isblank(sum_se) else float(sum_se)  # type: ignore[arg-type]

        # If sum_se was not computed, don't flag nnet_se (Quality.m:210-212).
        if _isblank(sum_se):
            vals["nnet_se"] = 0.0

        return cls(**vals)

    @staticmethod
    def zero() -> Quality:
        """A Quality with every field 0 (``Quality.zero``)."""
        return Quality(**dict.fromkeys(Quality.labels(), 0.0))

    @staticmethod
    def labels() -> list[str]:
        """The 18 field names in order (``Quality`` properties)."""
        return [f.name for f in fields(Quality)]

    def values(self) -> npt.NDArray[np.float64]:
        """The 18 fields as an array in :meth:`labels` order."""
        return np.array([getattr(self, name) for name in self.labels()], dtype=float)

    def vector(self) -> npt.NDArray[np.float64]:
        """The 16-element flag vector (``Quality.vector``).

        Order differs from property order: ``missing_lead`` is placed after
        ``corr``, and ``prob_value``/``sum_se`` are excluded.
        """
        # MATLAB-parity: this order is Quality.m:237-238, NOT property order.
        order = [
            "qt", "qrs", "tpqt", "t_mag", "hr", "num_beats", "pct_beats_removed",
            "corr", "baseline", "missing_lead", "hf_noise", "lf_noise", "prob",
            "nnet_se", "nnet_flag", "nnet_nan",
        ]  # fmt: skip
        return np.array([getattr(self, name) for name in order], dtype=float)

    def counter(self) -> float:
        """Total number of triggered flags (``Quality.counter``)."""
        return float(np.sum(self.vector()))
