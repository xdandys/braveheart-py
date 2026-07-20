"""``AppState`` — the GUI view-model.

The MATLAB GUI stashes everything in one ``handles`` struct that every callback
rewrites. The port replaces that with an explicit view-model (this module) that
the :class:`~braveheart.gui.controller.Controller` owns and mutates, plus Qt
signals panels subscribe to. ``AppState`` holds *only data* — no widgets, no Qt
types, no computation — so the whole app is testable headlessly by driving the
controller and asserting on the state.

Everything is ``None`` until a file is loaded / calculated, except the always-present
view settings (``theme``). Field types are the already-ported library value classes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from braveheart.gui.theme import Theme

if TYPE_CHECKING:
    import numpy as np
    import numpy.typing as npt

    from braveheart.annotate.median import CorrelationTest
    from braveheart.core import ECG12, VCG, Annoparams, Beats
    from braveheart.io import EcgDemographics
    from braveheart.metrics import (
        AbnormalVals,
        BeatStats,
        LeadMorphology,
        NormalVals,
        Quality,
        VCGCalc,
        VCGMorphology,
    )
    from braveheart.metrics.module_output import ModuleFlags
    from braveheart.metrics.qualparams import Qualparams
    from braveheart.pipeline import BatchOutput


@dataclass
class Demographics:
    """Patient covariates used for normal-range comparison.

    Mirrors the ``handles`` demographic fields; ``male``/``white`` are 0/1 flags as
    the library's normal-range functions expect.
    """

    age: float | None = None
    male: float | None = None
    white: float | None = None
    bmi: float | None = None


@dataclass
class AppState:
    """All data the GUI displays. ``None`` until loaded/calculated."""

    # -- view settings (always present) ----------------------------------------
    theme: Theme = Theme.LIGHT

    # -- loaded signal ---------------------------------------------------------
    filename: str | None = None
    ecg_raw: ECG12 | None = None  # as read from disk
    ecg: ECG12 | None = None  # filtered
    vcg: VCG | None = None
    qrs: npt.NDArray[np.intp] | None = None  # 0-based R-peak sample indices
    #: Per-lead pacing flags from CWT spike detection. ``None`` when detection
    #: did not run (CWT off / Safe Mode); an all-zero dict when it ran but found
    #: nothing paced. Feeds the Section-1 pacing indicator (B2).
    lead_ispaced: dict[str, int] | None = None
    #: Loader key of the last load, so ``reload()`` can reprocess headlessly.
    ecg_format: str | None = None
    #: Age/sex/race read from the loaded file (``io.load_demographics``); ``None``
    #: before any load. Auto-fills the Utilities-page demographics widgets (C2). The
    #: numeric ``demographics`` covariates below are a separate widgets→flags pull (D3).
    file_demographics: EcgDemographics | None = None
    #: First-pass heart rate (``batchout.hr_orig``) computed at Load. Stored for
    #: later phases only; MATLAB's ``hr_txt`` is a hidden ``.fig`` control the live
    #: app never renders, so there is no visible HR readout (B3).
    hr: float | None = None
    #: Number of initial beats (``batchout.NQRS_orig``) and the ``[hf, lf]`` noise
    #: pair (``batchout.noise``), stashed at Calculate so F3's median-mode shift can
    #: reconstruct ``Quality.from_beats`` without re-running ``batch_calc``.
    nqrs_orig: int | None = None
    noise: npt.NDArray[np.float64] | None = None

    # -- directory browsing (Load-Dir / arrows) --------------------------------
    file_list: list[str] = field(default_factory=list)
    file_index: int = 0  # 0-based internal; displayed as index + 1

    # -- annotation / calculate results ----------------------------------------
    beats: Beats | None = None
    medianbeat: Beats | None = None
    median_vcg: VCG | None = None
    #: The 12-lead median beat (``batchout.median_12L``). Kept alongside
    #: ``median_vcg`` because ``module_output`` needs it, and F3's median-mode
    #: shift recomputes the metric modules directly (no ``batch_calc``).
    median_12l: ECG12 | None = None
    #: Constituent-beat stacks (N beats × M samples per lead) that the median was
    #: averaged from; drawn dotted behind each median and used for its y-scale
    #: (display_medianbeats.m). ``None`` until Calculate.
    beatsig_vcg: VCG | None = None
    geh: VCGCalc | None = None
    lead_morph: LeadMorphology | None = None
    vcg_morph: VCGMorphology | None = None
    beat_stats: BeatStats | None = None
    quality: Quality | None = None
    correlation_test: CorrelationTest | None = None
    #: The full post-removal :class:`BatchOutput` from the last Calculate/edit pass,
    #: retained so Export can rebuild a CLI-identical ``AnnoResult`` row (via
    #: ``AnnoResult.from_result(batchout=...)``) and reach the raw signals
    #: (``vcg_raw``/``ecg_raw_postinterp``/``pacer_spikes``/``beatsig_12L``) the
    #: ``_data.mat`` bundle needs, without recomputing (H2).
    batchout: BatchOutput | None = None
    #: Per-patient normal ranges for the 10 comparable GEH metrics, built at Calculate
    #: from ``demographics`` + ``hr``. Reused by the normal-ranges figure (G3).
    normal_vals: NormalVals | None = None
    #: The same 10 metrics classified against ``normal_vals``: 0 in range, +1 above the
    #: ULN, -1 below the LLN. Drives the VCG-Calculations page's ↑/↓ arrows (D3).
    abnormal_vals: AbnormalVals | None = None

    # -- parameters ------------------------------------------------------------
    aps: Annoparams | None = None
    qps: Qualparams | None = None
    module_flags: ModuleFlags | None = None
    #: The numeric covariates pulled off the Utilities widgets at Calculate (D3, =
    #: ``pull_gui_demographics.m``) and fed to ``normal_vals``. Distinct from
    #: ``file_demographics``, which is the raw strings the *file* carried.
    demographics: Demographics = field(default_factory=Demographics)

    # -- interaction -----------------------------------------------------------
    selection: int | None = None  # selected beat index
    note: str = ""
    #: Safe Mode (Utilities page): filter + visualize only, skip the full
    #: computation. Persists across loads; consumed at load/reload time (B2).
    safe_mode: bool = False

    @property
    def is_loaded(self) -> bool:
        """True once a file has been loaded (Sections 1-2 populated)."""
        return self.ecg is not None

    @property
    def is_calculated(self) -> bool:
        """True once Calculate has produced results (Sections 4/6/8 populated)."""
        return self.beats is not None


__all__ = ["AppState", "Demographics"]
