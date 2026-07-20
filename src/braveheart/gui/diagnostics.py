"""View-model bundles for the H1 diagnostic popups (Qt-free).

Each dataclass holds the *already-computed* arrays a diagnostic popup renders. The
:class:`~braveheart.gui.controller.Controller` builds these by calling the golden
library (``noise_test``, ``baseline_wander_trend``, ``VCG.peaks``,
``VCG.remove_pacer_spikes``, ``findpeakswavelet``, ``find_outliers``) and the
canvases in :mod:`braveheart.gui.plots` read them — so this module sits between the
two and imports neither, keeping the "no computation in ``gui/``" boundary clean
(nothing here transforms signal data; it only carries results).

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
    "OutlierDiagnostics",
    "ThresholdDiagnostics",
]
