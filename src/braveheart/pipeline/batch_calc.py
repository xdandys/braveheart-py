"""End-to-end compute orchestrator (``original/batch_calc.m``, Stage 8a).

:func:`batch_calc` takes a raw 12-lead :class:`~braveheart.core.ecg12.ECG12` and
runs the full headless pipeline — noise test, raw VCG, R-peak detection, optional
pacing-spike interpolation, filtering, baseline correction, beat annotation,
PVC/outlier removal, median-beat construction (VCG + 12L), NNetV2 median
re-annotation, beat/HR statistics, and quality scoring — returning a
:class:`BatchOutput` bundle mirroring the MATLAB ``batchout`` struct.

This is pure orchestration of already-ported, golden-tested units; it computes no
metrics itself. The three metric modules (GEH / lead- / VCG-morphology) are built
downstream by :func:`~braveheart.metrics.module_output` (Stage 8b ``AnnoResult``).

The ``save_figures`` plotting half of ``batch_calc.m`` (lines 345-507) and the GUI
median-override arguments (``ovrmedianbeat``/``ovrmedianvcg``/``ovrmedian12L``/
``ovrvcgbeatsig``/``other``) are intentionally not ported — they belong to the
Stage 9 GUI. Only the de-novo compute path (and the ``ovrbeats`` manual-annotation
override) is reproduced here.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import cast

import numpy as np
import numpy.typing as npt

from braveheart.annotate.median import CorrelationTest, median_fit
from braveheart.core import ECG12, VCG, Annoparams, Beats
from braveheart.math import matlab_round
from braveheart.metrics import BeatStats, Quality, Qualparams
from braveheart.signal.baseline import baseline_shift_hfs
from braveheart.signal.noise import noise_test
from braveheart.signal.pacing import find_and_interpolate_pacing_spikes_12L

_NAN = float("nan")


@dataclass(frozen=True)
class BatchOutput:
    """Result bundle from :func:`batch_calc` (MATLAB ``batchout`` struct).

    Field names mirror ``batch_calc.m``. ``pacer_spikes``/``lead_ispaced`` are
    ``None`` when pacing-spike detection is disabled (the default), or the CWT
    per-lead structures when enabled; ``lead_ispaced`` may also be an all-``-1``
    sentinel dict flagged by the legacy width filter.
    """

    ecg_raw: ECG12
    noise: npt.NDArray[np.float64]  # [hf_noise_min, lf_noise_max]
    vcg_raw: VCG
    ecg_raw_postinterp: ECG12
    pacer_spikes: dict[str, npt.NDArray[np.float64]] | None
    lead_ispaced: dict[str, int] | None
    filtered_ecg: ECG12
    filtered_vcg: VCG
    NQRS_orig: int  # noqa: N815 - MATLAB field name
    hr_orig: float
    beats_final: Beats
    medianvcg1: VCG
    beatsig_vcg: VCG
    median_12L: ECG12  # noqa: N815 - MATLAB field name
    beatsig_12L: ECG12  # noqa: N815 - MATLAB field name
    medianbeat: Beats
    correlation_test: CorrelationTest
    beat_stats: BeatStats
    quality: Quality


# All-`-1` sentinel: the legacy width filter detected pacing (distinct from the
# CWT boolean flags). AnnoResult (Stage 8b) interprets it as width-filter pacing.
_LEAD_ISPACED_WIDTH = {
    "I": -1, "II": -1, "III": -1, "avR": -1, "avL": -1, "avF": -1,
    "V1": -1, "V2": -1, "V3": -1, "V4": -1, "V5": -1, "V6": -1,
}  # fmt: skip


def batch_calc(
    ecg_raw: ECG12,
    aps: Annoparams,
    qps: Qualparams,
    *,
    ovrbeats: Beats | None = None,
) -> BatchOutput:
    """Filter, annotate, and build median beats for a raw ECG (``batch_calc.m``).

    ``ecg_raw`` is an unfiltered 12-lead ECG; ``aps``/``qps`` the annotation and
    quality parameters. ``ovrbeats`` supplies a manual annotation (GUI/``.anno``
    path) and, when given, replaces automatic beat detection/removal. Returns a
    :class:`BatchOutput` bundle.
    """
    hz = ecg_raw.hz

    # 1. Noise indices (noise_test(ecg_raw, 0, 0, ap); keep hf_min + lf_max).
    #    ECG12.leads is dict[str, NDArray]; the signal fns take the wider
    #    dict[str, ArrayLike] (dict is invariant, so cast at the boundary).
    nt = noise_test(cast("dict[str, npt.ArrayLike]", ecg_raw.leads), hz, 0, 0)
    noise = np.array(
        [
            float(cast("float", nt["hf_noise_min"])),
            float(cast("float", nt["lf_noise_max"])),
        ],
        dtype=np.float64,
    )

    # 2. Raw VCG from raw ECG.
    vcg_raw = VCG.from_ecg(ecg_raw, aps)

    # 3. R-peaks on the RAW VCG VM lead -- only used as the baseline-shift anchor
    #    (legacy, but load-bearing for baseline_shift_hfs).
    qrs_for_shift = vcg_raw.peaks(aps)

    # 4. Pacing-spike identification / interpolation / filtering -> filtered ECG,
    #    filtered VCG, and the working R-peak list qrs2.
    ecg_raw_postinterp = ecg_raw
    pacer_spikes: dict[str, npt.NDArray[np.float64]] | None = None
    lead_ispaced: dict[str, int] | None = None

    if aps.cwt_spike_removal == 1:
        # MATLAB-parity: CWT pacing-spike removal. Untested by the default/clean
        # example corpus (cwt_spike_removal defaults to 0). Do not change without
        # a paced golden.
        spikeless, spikes, ispaced = find_and_interpolate_pacing_spikes_12L(
            cast("dict[str, npt.ArrayLike]", ecg_raw.leads),
            hz, aps.pacer_zcut, aps.pacer_zpk, aps.pacer_maxscale,
        )  # fmt: skip
        pacer_spikes = spikes
        lead_ispaced = ispaced
        # Lead-count gate: require pacing in >= pacer_spike_num leads.
        if spikeless is not None and sum(ispaced.values()) >= aps.pacer_spike_num:
            ecg_raw_postinterp = ECG12.from_all(hz, ecg_raw.units, **spikeless)
            filtered_ecg = ecg_raw_postinterp.filter(_NAN, aps)[0]
            filtered_vcg = VCG.from_ecg(filtered_ecg, aps)
            qrs2 = filtered_vcg.peaks(aps)
            if aps.interpolate == 0:
                # MATLAB-parity: keep qrs2 (detected on the interpolated signal)
                # but restore the *non-interpolated* signals; do NOT re-detect
                # (would re-catch the pacing spikes). Untested here.
                ecg_raw_postinterp = ecg_raw
                filtered_ecg = ecg_raw_postinterp.filter(_NAN, aps)[0]
                filtered_vcg = VCG.from_ecg(filtered_ecg, aps)
        else:
            # No pacing detected -> treat as unpaced.
            ecg_raw_postinterp = ecg_raw
            filtered_ecg = ecg_raw_postinterp.filter(_NAN, aps)[0]
            filtered_vcg = VCG.from_ecg(filtered_ecg, aps)
            qrs2 = filtered_vcg.peaks(aps)
    else:
        # Spike detection disabled (default).
        filtered_ecg = ecg_raw_postinterp.filter(_NAN, aps)[0]
        filtered_vcg = VCG.from_ecg(filtered_ecg, aps)
        qrs2 = filtered_vcg.peaks(aps)

    # 5. Baseline correction of X/Y/Z (and the 12L ECG, needed for lead morphology).
    if aps.baseline_correct_flag:
        vcg2 = filtered_vcg.baseline_shift(aps)
        shifted_leads, _shifts = baseline_shift_hfs(
            cast("dict[str, npt.ArrayLike]", filtered_ecg.leads),
            filtered_ecg.hz, qrs_for_shift,
        )  # fmt: skip
        filtered_ecg = ECG12.from_all(hz, "", **shifted_leads)
    else:
        vcg2 = filtered_vcg  # vcg2 is the working VCG for everything downstream

    # 6. Original QRS count + HR from the initial peak detection.
    nqrs_orig = int(len(qrs2))
    hr_orig = 60000.0 / float(np.mean(np.diff(qrs2) * (1000.0 / hz)))

    # 7. Beat annotation.
    if ovrbeats is not None:
        # Manual annotation supplied (GUI/.anno) -- skip auto detection/removal.
        # Wired for Stage 9; not exercised by the Stage 8a corpus.
        beats_final = ovrbeats
    else:
        # Legacy width-based pacing-spike removal (default spike_removal == 1).
        if aps.spike_removal:
            vcg3, _ = vcg2.remove_pacer_spikes(qrs2, aps)
            qrs2 = vcg3.peaks(aps)
            # MATLAB-parity: if the R peaks changed, the width filter found pacing
            # -> flag with the all-`-1` sentinel. Untested (examples are unpaced,
            # so the peaks do not change).
            if not np.array_equal(vcg2.peaks(aps), vcg3.peaks(aps)):
                lead_ispaced = dict(_LEAD_ISPACED_WIDTH)

        # Annotate and fix intervals (Tend not NaN, beats do not overlap).
        beats3 = Beats.annotate(vcg2, qrs2, aps).fixTend(aps)

        # PVC removal (default pvc_removal == 1). find_pvcs/find_outliers store a
        # boolean mask (MATLAB logical); Beats.delete takes 0-based indices, so
        # convert the mask with flatnonzero (MATLAB's logical-index delete).
        if aps.pvc_removal:
            beats3 = beats3.find_pvcs(vcg2, aps)
            beats4 = beats3.delete(np.flatnonzero(beats3.pvc), "pvc")
        else:
            beats4 = beats3

        # Outlier removal (default outlier_removal == 1).
        if aps.outlier_removal:
            beats4 = beats4.find_outliers(vcg2, aps)
            beats_final = beats4.delete(np.flatnonzero(beats4.outlier), "outlier")
        else:
            beats_final = beats4

    # 8. Median-beat window + median VCG (use vcg2 -- the original working VCG).
    startb, endb, *_ = beats_final.medianloc(vcg2, aps)
    med_rr = float(np.median(np.diff(beats_final.QRS)))
    medianvcg1, beatsig_vcg = vcg2.medianbeat(startb, endb)

    # 9. Median R peak + optional pacer-spike adjustment of the median beat.
    median_qrs1 = int(np.argmax(medianvcg1.VM))
    if aps.spike_removal:
        medianvcg2, medianvcg1 = medianvcg1.remove_pacer_spikes([median_qrs1], aps)
    else:
        medianvcg2 = medianvcg1
    median_qrs2 = int(np.nanargmax(medianvcg2.VM))

    # 10. STend scaling seam + median-beat re-annotation (NNetV2 by default).
    #     MATLAB-parity: for a single (median) beat STend is an interval in
    #     samples, not a %-of-RR, so scale it first. Beats.annotate does NOT do
    #     this itself. No-op for NNetV2 (which computes Tend); load-bearing for
    #     the Std single-beat path. Never mutate the shared aps -- clone it.
    ap_med = replace(aps, STend=float(matlab_round(aps.STend * med_rr / 100.0)))
    medianbeat = Beats.annotate(medianvcg1, [median_qrs2], ap_med)

    # 11. Correlation test, 12L median beat, beat statistics.
    correlation_test = median_fit(
        {"X": beatsig_vcg.X, "Y": beatsig_vcg.Y, "Z": beatsig_vcg.Z},
        float(medianbeat.Q[0]),
        float(medianbeat.S[0]),
        float(medianbeat.Tend[0]),
    )
    median_12l, beatsig_12l = filtered_ecg.medianbeat(startb, endb)
    beat_stats = BeatStats.from_beats(beats_final, 1000.0 / hz)

    filtered_vcg = vcg2  # final overwrite (batch_calc.m:302)

    # 12. Quality scoring.
    quality = Quality.from_beats(
        medianvcg1, ecg_raw, beats_final, medianbeat,
        hr_orig, nqrs_orig, correlation_test, noise, aps, qps,
    )  # fmt: skip

    return BatchOutput(
        ecg_raw=ecg_raw,
        noise=noise,
        vcg_raw=vcg_raw,
        ecg_raw_postinterp=ecg_raw_postinterp,
        pacer_spikes=pacer_spikes,
        lead_ispaced=lead_ispaced,
        filtered_ecg=filtered_ecg,
        filtered_vcg=filtered_vcg,
        NQRS_orig=nqrs_orig,
        hr_orig=hr_orig,
        beats_final=beats_final,
        medianvcg1=medianvcg1,
        beatsig_vcg=beatsig_vcg,
        median_12L=median_12l,
        beatsig_12L=beatsig_12l,
        medianbeat=medianbeat,
        correlation_test=correlation_test,
        beat_stats=beat_stats,
        quality=quality,
    )
