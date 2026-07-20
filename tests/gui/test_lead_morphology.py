"""G4: the Lead Morphology pop-out = ``view_lead_morph_fig.m`` + ``lead_morph_uitable``.

Pure view figures/table over already-golden ``AppState`` data. Checks: (1) structure —
the 4×4 grid, the superimposed overlay + legend, the frontal polar axis; (2) **auto
parity** — the panel R/S/Δ text, the frontal-axis title, and the table cells carry the
``state.lead_morph`` / ``state.geh`` values verbatim; (3) the Fixed-Y toggle, the chart
contract, and the Section-5 button wiring. The visual match is the human eye-test.
"""

from __future__ import annotations

from braveheart.gui.controller import Controller
from braveheart.gui.dialogs import LeadMorphTableDialog
from braveheart.gui.panels.display_selector import DisplaySelector
from braveheart.gui.plots.lead_morphology import (
    FrontalAxisCanvas,
    LeadMorphologyCanvas,
    SuperimposedLeadsCanvas,
    _axis_deviation,
)
from braveheart.gui.readouts import format_matlab
from tests.golden import MUSE_DIR


def _loaded() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    return c


def _calculated() -> Controller:
    c = _loaded()
    c.calculate()
    return c


# -- blank state -------------------------------------------------------------------


def test_blank_before_calculate(qapp: object) -> None:
    lm = LeadMorphologyCanvas(_loaded())
    assert all(len(ax.lines) == 0 for ax in lm._axes)
    assert len(SuperimposedLeadsCanvas(_loaded())._ax.lines) == 0
    assert len(FrontalAxisCanvas(_loaded())._ax.lines) == 0


def test_populated_after_calculate(qapp: object) -> None:
    lm = LeadMorphologyCanvas(_calculated())
    assert all(len(ax.lines) > 0 for ax in lm._axes)
    assert len(SuperimposedLeadsCanvas(_calculated())._ax.lines) > 0
    assert len(FrontalAxisCanvas(_calculated())._ax.lines) > 0


# -- structure ---------------------------------------------------------------------


def test_grid_has_16_titled_panels(qapp: object) -> None:
    lm = LeadMorphologyCanvas(_calculated())
    assert len(lm._axes) == 16
    titles = [ax.get_title() for ax in lm._axes]
    assert titles == [
        "I", "II", "III", "avF", "avL", "avR",
        "V1", "V2", "V3", "V4", "V5", "V6",
        "X", "Y", "Z", "VM",
    ]  # fmt: skip


def test_superimposed_legend(qapp: object) -> None:
    canvas = SuperimposedLeadsCanvas(_calculated())
    legend = canvas._ax.get_legend()
    assert legend is not None
    labels = [t.get_text() for t in legend.get_texts()]
    assert labels == ["Medians", "Median VM", "Fiducial Pts", "Zero Line"]


def test_frontal_is_polar(qapp: object) -> None:
    canvas = FrontalAxisCanvas(_calculated())
    assert canvas._ax.name == "polar"
    assert canvas._ax.get_title().startswith("QRS Axis =")


def test_frontal_is_full_circle(qapp: object) -> None:
    """The polar axis must span the full 360° (regression: it clipped to a half)."""
    canvas = FrontalAxisCanvas(_calculated())
    span = canvas._ax.get_thetamax() - canvas._ax.get_thetamin()
    assert abs(span) == 360.0


def test_axis_deviation_classification() -> None:
    assert _axis_deviation(20.0) == "Normal Axis"
    assert _axis_deviation(-60.0) == "Left Axis Deviation"
    assert _axis_deviation(-120.0) == "Extreme Axis Deviation"
    assert _axis_deviation(120.0) == "Right Axis Deviation"
    assert _axis_deviation(float("nan")) == "Normal Axis"


# -- auto parity -------------------------------------------------------------------


def test_panel_rs_text_matches_library(qapp: object) -> None:
    """Panel 0 (lead I / L1) carries the R/S/Δ amplitudes from lead_morph."""
    c = _calculated()
    lm = c.state.lead_morph
    assert lm is not None
    canvas = LeadMorphologyCanvas(c)
    texts = {t.get_text() for t in canvas._axes[0].texts}
    assert f"R = {format_matlab(lm.L1_r_wave, 2)}" in texts
    assert f"S = {format_matlab(lm.L1_s_wave, 2)}" in texts
    assert f"Δ = {format_matlab(lm.L1_rs_wave, 2)}" in texts


def test_frontal_title_matches_axis(qapp: object) -> None:
    c = _calculated()
    lm = c.state.lead_morph
    assert lm is not None
    axis = lm.qrs_frontal_axis
    canvas = FrontalAxisCanvas(c)
    expected = f"QRS Axis = {axis:3.0f}° -- {_axis_deviation(axis)}"
    assert canvas._ax.get_title() == expected


def test_table_cells_match_library(qapp: object) -> None:
    c = _calculated()
    lm = c.state.lead_morph
    geh = c.state.geh
    assert lm is not None and geh is not None
    dialog = LeadMorphTableDialog(c)  # keep a ref so Qt doesn't delete the C++ table
    table = dialog.table

    # Row 0 = L1 (lead I). Col 1 = r_wave (3 dp); col 2 = r_wave_loc (1 dp, time col).
    assert table.item(0, 0).text() == "L1"
    assert table.item(0, 1).text() == f"{lm.L1_r_wave:.3f}"
    assert table.item(0, 2).text() == f"{lm.L1_r_wave_loc:.1f}"

    # VCG-row area/SVG cells come from GEH, not lead_morph (which has no VCG areas).
    # Row 12 = X: qrs_area (col 10) = geh.XQ_area; qrst_area (col 12) = geh.svg_x.
    assert table.item(12, 0).text() == "X"
    assert table.item(12, 10).text() == f"{geh.XQ_area:.3f}"
    assert table.item(12, 12).text() == f"{geh.svg_x:.3f}"
    # Row 15 = VM: qrst_area = VMQ_area + VMT_area.
    assert table.item(15, 12).text() == f"{geh.VMQ_area + geh.VMT_area:.3f}"


def test_table_copy_as_csv(qapp: object) -> None:
    """Right-click 'Copy to clipboard as CSV' → whole table + header row."""
    from PySide6.QtGui import QGuiApplication

    c = _calculated()
    lm = c.state.lead_morph
    assert lm is not None
    dialog = LeadMorphTableDialog(c)
    dialog._copy_all_csv()
    lines = QGuiApplication.clipboard().text().splitlines()
    assert len(lines) == 17  # header + 16 leads
    assert lines[0].startswith("Lead,r_wave (mV),")
    assert lines[1].split(",")[0] == "L1"
    assert lines[1].split(",")[1] == f"{lm.L1_r_wave:.3f}"


def test_table_copy_selection(qapp: object) -> None:
    """Select-all + Ctrl+C copies every cell, not just one (the reported bug)."""
    from PySide6.QtGui import QGuiApplication

    dialog = LeadMorphTableDialog(_calculated())
    dialog.table.selectAll()
    dialog._copy_selection()
    lines = QGuiApplication.clipboard().text().splitlines()
    assert len(lines) == 16  # no header, one row per lead
    assert all(len(line.split(",")) == 15 for line in lines)


# -- Fixed-Y toggle ----------------------------------------------------------------


def test_fixed_y_changes_ylim(qapp: object) -> None:
    canvas = LeadMorphologyCanvas(_calculated())
    before = canvas._axes[0].get_ylim()
    canvas._set_fixed_y(True)
    assert canvas._axes[0].get_ylim() != before


def test_make_twin_carries_fixed_y(qapp: object) -> None:
    canvas = LeadMorphologyCanvas(_calculated())
    canvas._set_fixed_y(True)
    twin = canvas._make_twin()
    assert isinstance(twin, LeadMorphologyCanvas)
    assert twin._fixed_y is True


# -- chart contract ----------------------------------------------------------------


def test_export_names_and_titles(qapp: object) -> None:
    c = _calculated()
    assert LeadMorphologyCanvas(c).export_name() == "example1_lead_morph_ecg"
    assert SuperimposedLeadsCanvas(c).export_name() == "example1_leads_superimposed"
    assert FrontalAxisCanvas(c).export_name() == "example1_frontal_axis"
    assert LeadMorphologyCanvas(c).window_title() == "example1 — Lead Morphology"


def test_export_image_is_600dpi(qapp: object) -> None:
    for cls in (LeadMorphologyCanvas, SuperimposedLeadsCanvas, FrontalAxisCanvas):
        image = cls(_calculated()).export_image()
        assert image is not None and not image.isNull()
        assert image.width() > 1500


# -- Section-5 button wiring -------------------------------------------------------


def test_selector_gating(qapp: object) -> None:
    c = Controller()
    selector = DisplaySelector(c)
    assert not selector.lead_morph_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert not selector.lead_morph_button.isEnabled()
    c.calculate()
    assert selector.lead_morph_button.isEnabled()


def test_selector_opens_four_windows(qapp: object) -> None:
    selector = DisplaySelector(_calculated())
    selector.lead_morph_button.click()
    assert len(selector._figure_windows) == 4
    windows = selector._figure_windows
    assert any(w.findChild(LeadMorphologyCanvas) is not None for w in windows)
    assert any(w.findChild(SuperimposedLeadsCanvas) is not None for w in windows)
    assert any(w.findChild(FrontalAxisCanvas) is not None for w in windows)
    assert any(isinstance(w, LeadMorphTableDialog) for w in windows)
