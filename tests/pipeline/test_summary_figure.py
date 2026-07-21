"""Headless summary-figure renderer (H5, shared by G2 SummaryCanvas + batch Figs).

The Qt-free renderer must produce a non-empty PNG straight off a ``batch_calc``
output, with no QApplication (it runs in batch worker processes). The visual match to
MATLAB is the G2 eye-test; here we only check it renders headlessly.
"""

from __future__ import annotations

from pathlib import Path

from braveheart.core import ECG12, Annoparams
from braveheart.metrics import Qualparams
from braveheart.pipeline import batch_calc
from braveheart.pipeline.summary_figure import (
    LIGHT,
    build_summary_axes,
    render_summary_figure,
    save_summary_png,
)
from tests.golden import MUSE_DIR


def _batchout():  # noqa: ANN202
    ecg = ECG12.from_file(MUSE_DIR / "example1.xml", "muse_xml")
    return batch_calc(ecg, Annoparams(), Qualparams())


def test_save_summary_png(tmp_path: Path) -> None:
    bo = _batchout()
    out = save_summary_png(bo, "example1.xml", tmp_path / "example1.png")
    assert out.exists()
    assert out.stat().st_size > 0


def test_render_onto_figure() -> None:
    from matplotlib.figure import Figure

    bo = _batchout()
    fig = Figure()
    render_summary_figure(
        fig,
        median_vcg=bo.medianvcg1,
        medianbeat=bo.medianbeat,
        vcg=bo.filtered_vcg,
        beats=bo.beats_final,
        correlation_test=bo.correlation_test,
        quality=bo.quality,
        title="t",
        colors=LIGHT,
    )
    # ax_top + 4 strips.
    assert len(fig.axes) == 5
    assert len(fig.axes[0].lines) == 10  # 4 traces + 3 ref lines + 3 fiducials


def test_build_summary_axes() -> None:
    from matplotlib.figure import Figure

    ax_top, strips = build_summary_axes(Figure())
    assert ax_top is not None
    assert len(strips) == 4
