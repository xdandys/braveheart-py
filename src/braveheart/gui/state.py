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
    from braveheart.metrics import (
        BeatStats,
        GEHResult,
        LeadMorphology,
        Quality,
        VCGMorphology,
    )
    from braveheart.metrics.module_output import ModuleFlags
    from braveheart.metrics.qualparams import Qualparams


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

    # -- annotation / calculate results ----------------------------------------
    beats: Beats | None = None
    medianbeat: Beats | None = None
    median_vcg: VCG | None = None
    geh: GEHResult | None = None
    lead_morph: LeadMorphology | None = None
    vcg_morph: VCGMorphology | None = None
    beat_stats: BeatStats | None = None
    quality: Quality | None = None
    correlation_test: CorrelationTest | None = None

    # -- parameters ------------------------------------------------------------
    aps: Annoparams | None = None
    qps: Qualparams | None = None
    module_flags: ModuleFlags | None = None
    demographics: Demographics = field(default_factory=Demographics)

    # -- interaction -----------------------------------------------------------
    selection: int | None = None  # selected beat index
    note: str = ""

    @property
    def is_loaded(self) -> bool:
        """True once a file has been loaded (Sections 1-2 populated)."""
        return self.ecg is not None

    @property
    def is_calculated(self) -> bool:
        """True once Calculate has produced results (Sections 4/6/8 populated)."""
        return self.beats is not None


__all__ = ["AppState", "Demographics"]
