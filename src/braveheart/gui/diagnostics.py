"""View-model bundles for the H1 diagnostic popups (Qt-free).

Each dataclass holds the *already-computed* arrays a diagnostic popup renders. The
:class:`~braveheart.gui.controller.Controller` builds these by calling the golden
library (``noise_test``, ``baseline_wander_trend``, ``VCG.peaks``,
``VCG.remove_pacer_spikes``, ``findpeakswavelet``, ``find_outliers``, ``VCG.from_ecg``,
``xyz_beat_stats``, ``com_or_rpeak`` + ``pvc_stats``) and the canvases in
:mod:`braveheart.gui.plots` read them — so this module sits between the two and imports
neither, keeping the "no computation in ``gui/``" boundary clean (nothing here
transforms signal data; it only carries results).

The Quality dashboard needs no bundle: it reads ``state.quality`` + ``state.aps``
directly (a pure snapshot of the already-computed :class:`Quality` object).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

#: Per-lead array order returned by ``signal.noise_test`` (its ``_NOISE_ORDER``);
#: the noise-bar canvas labels its bars with this.
NOISE_LEAD_ORDER: tuple[str, ...] = (
    "I", "II", "III", "avR", "avL", "avF",
    "V1", "V2", "V3", "V4", "V5", "V6",
)  # fmt: skip


@dataclass(frozen=True)
class NoiseDiagnostics:
    """Inputs for the Noise Reduction popup (``noise_reduction_figure.m``).

    ``raw`` / ``filtered`` / ``wander`` are name-keyed lead dicts; ``wander`` is
    ``None`` when the baseline-wander (highpass) filter is off, so the overlay draws
    no blue-dashed trend. The remaining arrays are the ``noise_test`` outputs, each
    ordered per :data:`NOISE_LEAD_ORDER`.
    """

    raw: dict[str, npt.NDArray[np.float64]]
    filtered: dict[str, npt.NDArray[np.float64]]
    wander: dict[str, npt.NDArray[np.float64]] | None
    hz: float
    sig_noise_ratio: npt.NDArray[np.float64]
    hf_noise_matrix: npt.NDArray[np.float64]
    lf_noise_var: npt.NDArray[np.float64]
    lf_noise_matrix: npt.NDArray[np.float64]
    hf_thresh: float
    lf_thresh: float


@dataclass(frozen=True)
class ThresholdDiagnostics:
    """Inputs for the Threshold tuner popup (``threshold_figure_gui.m``).

    All fiducial indices are 0-based samples. ``vm`` is the raw VM; ``vm_filt`` is
    the wavelet-filtered VM (``findpeakswavelet``'s reconstruction) normalised to the
    raw VM's amplitude. ``locs`` / ``locs_filt`` are the R-peaks detected on the
    unfiltered / filtered path (after optional pacer-spike removal); ``qrs_filt_raw``
    are ``findpeakswavelet``'s own peaks. ``d`` is the refractory half-window
    (samples); ``thresh`` / ``thresh_filt`` are the ``pkthresh``-percentile guide
    lines on each panel.
    """

    vm: npt.NDArray[np.float64]
    vm_filt: npt.NDArray[np.float64]
    locs: npt.NDArray[np.intp]
    locs_filt: npt.NDArray[np.intp]
    qrs_filt_raw: npt.NDArray[np.intp]
    d: int
    thresh: float
    thresh_filt: float
    pkthresh: int
    maxbpm: float


@dataclass(frozen=True)
class OffsetDiagnostics:
    """Inputs for the Offsets popup (``median_offset_measure_GUI.m``).

    Raw (uncorrected) vs. baseline-corrected traces, per lead. ``raw_12l`` /
    ``corr_12l`` are the 12 ECG leads keyed by name (ECG12 order); ``raw_vcg`` /
    ``corr_vcg`` are the X/Y/Z/VM VCG leads. ``raw_vcg`` is derived from ``ecg_raw``
    (``VCG.from_ecg``, the uncorrected VCG the figure re-derives); everything else is
    read from state. ``baseline_on`` drives the "Baseline Correction Off" note.
    """

    raw_12l: dict[str, npt.NDArray[np.float64]]
    corr_12l: dict[str, npt.NDArray[np.float64]]
    raw_vcg: dict[str, npt.NDArray[np.float64]]
    corr_vcg: dict[str, npt.NDArray[np.float64]]
    hz: float
    baseline_on: bool


@dataclass(frozen=True)
class XyzStatsDiagnostics:
    """Inputs for the X/Y/Z Stats popup (``xyz_stats.m``), for one lead.

    ``svg`` / ``sai`` / ``qrs_dur`` / ``qt_int`` are per-beat arrays (the four small
    panels): SVG/SAI come from the golden :func:`~braveheart.metrics.xyz_beat_stats`,
    the durations are ``sample_time`` × fiducial differences (ms). The overlay panel
    reads ``median_trace`` (the median-beat lead), ``beat_traces`` (the constituent
    beats, one row each), the median fiducials ``q`` / ``s`` / ``tend`` (0-based
    samples), and the per-lead ``xcorr`` (from the computed ``correlation_test``).
    """

    lead: str
    svg: npt.NDArray[np.float64]
    sai: npt.NDArray[np.float64]
    qrs_dur: npt.NDArray[np.float64]
    qt_int: npt.NDArray[np.float64]
    median_trace: npt.NDArray[np.float64]
    beat_traces: npt.NDArray[np.float64]
    q: int
    s: int
    tend: int
    xcorr: float


@dataclass(frozen=True)
class PvcLeadStats:
    """One lead's PVC-detection row for :class:`PvcDiagnostics`.

    ``corr_row`` / ``rmse_row`` are the reference-beat rows of ``pvc_stats``'s N×N
    normalized cross-correlation / RMSE matrices (``[ind, :]``); ``marker`` is the raw
    per-beat PVC flag; ``ind`` is the 1-based reference-beat number shown in titles.
    """

    name: str
    ind: int
    corr_row: npt.NDArray[np.float64]
    rmse_row: npt.NDArray[np.float64]
    marker: npt.NDArray[np.float64]


@dataclass(frozen=True)
class PvcDiagnostics:
    """Inputs for the PVC Data popup (``pvc_data_visualization.m``).

    One :class:`PvcLeadStats` per X/Y/Z lead plus the ``final`` ≥2-of-3-lead consensus
    marker. ``corr_thresh`` / ``rmse_thresh`` are the ``aps.pvcthresh`` /
    ``aps.rmse_pvcthresh`` guides (a corr value above / an RMSE value at-or-below flags
    a beat, printed bold-red); ``n_beats`` is N.
    """

    leads: tuple[PvcLeadStats, ...]
    final: npt.NDArray[np.float64]
    corr_thresh: float
    rmse_thresh: float
    n_beats: int


@dataclass(frozen=True)
class PacingDetectionDiagnostics:
    """Inputs for the Pacemaker Spike Detection (Z-cutoff) popup — the ``debug`` figure
    of ``pacer_interpolation_button_Callback`` (shown whenever CWT spike removal is on,
    independent of interpolation).

    Name-keyed lead dicts (ECG12 fieldname order): ``ecg`` is the raw signal (black,
    right axis) and ``z`` the |mod-Z| trace (red, left axis). ``starts`` / ``ends`` are
    the 0-based sample positions of each spike's on/off crossings (blue markers on the
    ECG; empty for unpaced leads). ``pacer_zcut`` is the |mod-Z| cutoff (dashed guide +
    title); ``pacer_zpk`` / ``pacer_maxscale`` / ``cutfreq`` complete the title.
    """

    ecg: dict[str, npt.NDArray[np.float64]]
    z: dict[str, npt.NDArray[np.float64]]
    starts: dict[str, list[int]]
    ends: dict[str, list[int]]
    pacer_zcut: float
    pacer_zpk: float
    pacer_maxscale: int
    cutfreq: float


@dataclass(frozen=True)
class PacingInterpDiagnostics:
    """Inputs for the Pacing Spike Interpolation popup (``pacer_interpolation_button``).

    Name-keyed lead dicts (ECG12 fieldname order): ``prespike`` is the original signal
    (red), ``postspike`` the cosh-interpolated signal (black), and ``pacer_spikes`` the
    NaN-everywhere-except-at-removed-samples mask (its non-NaN indices mark the
    interpolated segments, drawn green from ``postspike``). ``lead_ispaced`` maps each
    lead name to its 0/1 CWT pacing flag (title color); ``hz`` is the sampling rate.
    """

    prespike: dict[str, npt.NDArray[np.float64]]
    postspike: dict[str, npt.NDArray[np.float64]]
    pacer_spikes: dict[str, npt.NDArray[np.float64]]
    lead_ispaced: dict[str, int]
    hz: float


@dataclass(frozen=True)
class OutlierDiagnostics:
    """Inputs for the Outlier popup (``outlier_figure.m``).

    ``outlier_matrix`` is the ``6 x N`` ``find_outliers`` result (rows QR, RS, JT, RT,
    QT, Area). The interval arrays are per-beat sample counts (``QRS-Q`` etc.) and
    ``area`` is ``round(trapz(VM[Q:Tend]))`` per beat — the numbers printed over the
    bars. ``cutpt`` is the modified-Z cutoff shown in the title.
    """

    outlier_matrix: npt.NDArray[np.int_]
    qr: npt.NDArray[np.float64]
    rs: npt.NDArray[np.float64]
    jt: npt.NDArray[np.float64]
    rt: npt.NDArray[np.float64]
    qt: npt.NDArray[np.float64]
    area: npt.NDArray[np.float64]
    cutpt: float


__all__ = [
    "NOISE_LEAD_ORDER",
    "NoiseDiagnostics",
    "OffsetDiagnostics",
    "OutlierDiagnostics",
    "PacingDetectionDiagnostics",
    "PacingInterpDiagnostics",
    "PvcDiagnostics",
    "PvcLeadStats",
    "ThresholdDiagnostics",
    "XyzStatsDiagnostics",
]
