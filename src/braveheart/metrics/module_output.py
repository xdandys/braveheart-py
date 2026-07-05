"""``module_output`` -- assemble the three metric modules (``module_output.m``).

The try/except dispatcher that builds :class:`~braveheart.metrics.vcg_calc.VCGCalc`,
:class:`~braveheart.metrics.lead_morphology.LeadMorphology`, and
:class:`~braveheart.metrics.vcg_morphology.VCGMorphology` from a median beat. Each
module is either computed (if its flag is set) or replaced by its ``allnan()``
fallback; any exception during computation also yields the all-NaN object, so a
single bad metric never aborts the batch (principle #5).
"""

from __future__ import annotations

from dataclasses import dataclass

from braveheart.core.annoparams import Annoparams
from braveheart.core.beats import Beats
from braveheart.core.ecg12 import ECG12
from braveheart.core.vcg import VCG
from braveheart.metrics.lead_morphology import LeadMorphology
from braveheart.metrics.vcg_calc import VCGCalc
from braveheart.metrics.vcg_morphology import VCGMorphology


@dataclass(frozen=True)
class ModuleFlags:
    """Which metric modules to compute (``flags`` struct in ``module_output.m``)."""

    vcg_calc_flag: bool = True
    lead_morph_flag: bool = True
    vcg_morph_flag: bool = True


def module_output(
    median_12L: ECG12,  # noqa: N803 - MATLAB name
    median_vcg: VCG,
    medianbeat: Beats,
    aps: Annoparams,
    flags: ModuleFlags,
) -> tuple[VCGCalc, LeadMorphology, VCGMorphology]:
    """Return ``(geh, lead_morph, vcg_morph)`` with per-module NaN fallbacks.

    Each module is computed only if its flag is set and its constructor does not
    raise; otherwise the module's ``allnan()`` instance is returned. Note
    ``VCGMorphology.from_beats`` takes no ``aps``.
    """
    if flags.vcg_calc_flag:
        try:
            geh = VCGCalc.from_beat(median_vcg, medianbeat, aps)
        except Exception:
            geh = VCGCalc.allnan()
    else:
        geh = VCGCalc.allnan()

    if flags.lead_morph_flag:
        try:
            lead_morph = LeadMorphology.from_beat(
                median_12L, median_vcg, medianbeat, aps
            )
        except Exception:
            lead_morph = LeadMorphology.allnan()
    else:
        lead_morph = LeadMorphology.allnan()

    if flags.vcg_morph_flag:
        try:
            vcg_morph = VCGMorphology.from_beats(median_12L, median_vcg, medianbeat)
        except Exception:
            vcg_morph = VCGMorphology.allnan()
    else:
        vcg_morph = VCGMorphology.allnan()

    return geh, lead_morph, vcg_morph
