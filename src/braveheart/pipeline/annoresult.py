"""``AnnoResult`` -- one batch output row + the header/row table assembler.

Ports ``original/AnnoResult.m``. Each :class:`AnnoResult` holds the exported cells
for one processed ECG: 23 fixed *info* columns (``AnnoResult.m`` properties
``filename``..``missing_lead``) followed by the six metric/param blocks in MATLAB
column order (``geh`` / ``ap`` / ``beat_stats`` / ``beats`` / ``lead_morph`` /
``vcg_morph``). :func:`export_table` stacks a list of rows under
:func:`build_header` for ``writecell``-equivalent CSV output.

The block cells come from each class's ``cells()`` (Stage-8b parity glue); the
header from each class's ``labels()``. See :mod:`braveheart.core._export` for the
vector-cell formatting and the documented ``num2str`` deviation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

import numpy as np

from braveheart.core import Annoparams, Beats
from braveheart.metrics import BeatStats, LeadMorphology, VCGCalc, VCGMorphology

if TYPE_CHECKING:
    from braveheart.annotate.median import CorrelationTest
    from braveheart.core import ECG12
    from braveheart.metrics import Quality
    from braveheart.pipeline.batch_calc import BatchOutput

# BRAVEHEART version stamped into the ``version`` column (``AnnoResult.m:29``).
VERSION = "1.8.1"

# The 23 fixed info column headers (``AnnoResult.m:172-173``). Note three differ
# from the property names: date->proc_date, time->proc_time, qual_prob->quality_prob.
_INFO_LABELS = [
    "filename", "version", "note", "proc_date", "proc_time", "source", "freq",
    "num_samples", "num_beats", "initial_num_beats", "num_pvcs_removed",
    "num_outliers_removed", "num_manual_removed", "num_bad_removed",
    "pacing_detected", "num_paced_leads", "hr", "cross_corr", "noise_hf",
    "noise_lf", "quality_prob", "sum_se", "missing_lead",
]  # fmt: skip


def _isblank(x: float | None) -> bool:
    """MATLAB ``isempty`` for a scalar-or-empty: ``None`` or ``NaN`` -> blank."""
    return x is None or (isinstance(x, float) and np.isnan(x))


def _pacing_cells(
    lead_ispaced: dict[str, int] | None, aps: Annoparams
) -> tuple[int | str, int | str]:
    """(pacing_detected, num_paced_leads) cells (``AnnoResult.m:104-143``).

    # MATLAB-parity: empty ``lead_ispaced`` (detection off / no spikes) -> ``''``
    # iff neither spike filter ran, else ``0``; ``num_paced_leads`` always ``''``.
    # Positive sum (CWT filter) -> ``sign(sum)`` gated by ``pacer_spike_num``, with
    # ``num_paced_leads = sum``. Negative sum (legacy width filter, the all-``-1``
    # sentinel) -> detected=1, leads ``''``.
    """
    if not lead_ispaced:  # None or empty dict
        detected: int | str = (
            "" if aps.cwt_spike_removal == 0 and aps.spike_removal == 0 else 0
        )
        return detected, ""

    total = int(sum(lead_ispaced.values()))
    if total > 0:
        detected = int(np.sign(total)) if total >= aps.pacer_spike_num else 0
        return detected, total
    if total < 0:
        return 1, ""
    return 0, ""


@dataclass(frozen=True)
class AnnoResult:
    """The exported cells for one processed ECG (one row of the batch table)."""

    info: list[Any]  # the 23 fixed info cells, in _INFO_LABELS order
    geh_cells: list[float]
    ap_cells: list[Any]
    beat_stats_cells: list[str]
    beats_cells: list[str]
    lead_morph_cells: list[float]
    vcg_morph_cells: list[str]

    @classmethod
    def from_result(
        cls,
        *,
        filename: str,
        note: str,
        source: str,
        aps: Annoparams,
        ecg_raw: ECG12,
        batchout: BatchOutput,
        geh: VCGCalc,
        lead_morph: LeadMorphology,
        vcg_morph: VCGMorphology,
        now: datetime | None = None,
    ) -> AnnoResult:
        """Assemble a row from a :class:`BatchOutput` + its three metric modules.

        Mirrors the ``AnnoResult.m`` ``case 18`` constructor as called by
        ``braveheart_batch.m:361``. ``now`` (injectable for tests) stamps the
        ``proc_date``/``proc_time`` columns.
        """
        beats: Beats = batchout.beats_final
        ct: CorrelationTest = batchout.correlation_test
        q: Quality = batchout.quality
        stamp = now if now is not None else datetime.now()

        pacing_detected, num_paced_leads = _pacing_cells(batchout.lead_ispaced, aps)
        cross_corr = float(np.nanmin([ct.x, ct.y, ct.z]))
        sum_se: Any = "" if _isblank(q.sum_se) else float(q.sum_se)

        info: list[Any] = [
            filename,
            VERSION,
            note,
            stamp.strftime("%m/%d/%Y"),
            stamp.strftime("%H:%M"),
            source,
            ecg_raw.hz,
            len(ecg_raw.leads["I"]),
            beats.length(),
            int(batchout.NQRS_orig),
            len(beats.QRS_rem_pvc),
            len(beats.QRS_rem_outlier),
            len(beats.QRS_rem_manual),
            len(beats.QRS_rem_bad),
            pacing_detected,
            num_paced_leads,
            float(batchout.hr_orig),
            cross_corr,
            float(batchout.noise[0]),
            float(batchout.noise[1]),
            float(q.prob_value),
            sum_se,
            float(q.missing_lead),
        ]

        return cls(
            info=info,
            geh_cells=geh.cells(),
            ap_cells=aps.cells(),
            beat_stats_cells=batchout.beat_stats.cells(),
            beats_cells=beats.cells(),
            lead_morph_cells=lead_morph.cells(),
            vcg_morph_cells=vcg_morph.cells(),
        )

    def row(self) -> list[Any]:
        """The full data row (info + the six blocks) in header order."""
        return [
            *self.info,
            *self.geh_cells,
            *self.ap_cells,
            *self.beat_stats_cells,
            *self.beats_cells,
            *self.lead_morph_cells,
            *self.vcg_morph_cells,
        ]


def build_header() -> list[str]:
    """The full export header (``AnnoResult.export_data``): 23 info cols + 6 blocks.

    Order: info + ``VCG_Calc`` + ``Annoparams`` + ``Beat_Stats`` + ``Beats`` +
    ``Lead_Morphology`` + ``VCG_Morphology`` labels.
    """
    return [
        *_INFO_LABELS,
        *VCGCalc.labels(),
        *Annoparams().labels(),
        *BeatStats.labels(),
        *Beats().labels(),
        *LeadMorphology.labels(),
        *VCGMorphology.labels(),
    ]


def export_table(results: list[AnnoResult]) -> tuple[list[str], list[list[Any]]]:
    """Return ``(header, rows)`` for a list of :class:`AnnoResult` (``export_data``)."""
    return build_header(), [r.row() for r in results]
