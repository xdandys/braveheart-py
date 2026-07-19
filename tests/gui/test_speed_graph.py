"""E3: the VCG-Speed page + graph (``SpeedGraph`` / ``Controller.speed_trace``).

The numeric oracle (``PORTING-GUI.md`` §6): the speed curve the graph draws must agree
with the already-golden ``VCGCalc`` scalars the D3 readouts show, so the GUI can never
drift from the CLI. Rendering is a headless no-crash check; the visual match is the
human eye-test.
"""

from __future__ import annotations

import math

from braveheart.gui.controller import Controller
from braveheart.gui.panels.speed_page import SpeedPage
from tests.golden import MUSE_DIR

_TOL = 1e-9


def _calculated() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    c.calculate()
    return c


def test_speed_trace_none_before_calculate(qapp: object) -> None:
    """No median beat yet → the graph has nothing to draw."""
    assert Controller().speed_trace(0.0, 20.0) is None


def test_speed_trace_matches_geh_readouts(qapp: object) -> None:
    """The QRS/T speed extrema equal the VCGCalc scalars the D3 readouts display."""
    c = _calculated()
    trace = c.speed_trace(0.0, 20.0)
    assert trace is not None
    geh = c.state.geh
    assert geh is not None
    assert math.isclose(trace.qrs_max.val, geh.speed_qrs_max, rel_tol=0.0, abs_tol=_TOL)
    assert math.isclose(trace.t_max.val, geh.speed_t_max, rel_tol=0.0, abs_tol=_TOL)


def test_page_defaults_and_renders(qapp: object) -> None:
    """Default T blanking is 20 ms (Annoparams); the graph draws after Calculate."""
    c = _calculated()
    page = SpeedPage(c)
    assert page.ton_blank_edit.text() == "20"
    assert page.qon_blank_edit.text() == "0"
    # Legend is on by default, and that state is pushed into the graph at construction.
    assert page.legend_check.isChecked()
    assert page.speed_graph._ax.get_legend() is not None
    # After Calculate the left axis carries the VM trace + the three fiducial verticals.
    assert page.speed_graph._ax.lines  # at least the VM trace
    assert page.speed_graph.export_name() == "example1_speed"


def test_accel_overlay_toggles_artists(qapp: object) -> None:
    """dV/dt adds the acceleration trace to the right axis; unchecking removes it."""
    c = _calculated()
    page = SpeedPage(c)
    page.accel_check.setChecked(True)
    page._apply_options()
    with_accel = len(page.speed_graph._ax_r.lines)
    page.accel_check.setChecked(False)
    page._apply_options()
    assert len(page.speed_graph._ax_r.lines) < with_accel


def test_blanking_edit_shifts_qrs_segment(qapp: object) -> None:
    """A wide QRS blanking excludes the fastest-QRS sample, relocating the segment."""
    c = _calculated()
    base = c.speed_trace(0.0, 20.0)
    widened = c.speed_trace(60.0, 20.0)
    assert base is not None and widened is not None
    # 60 ms past QRS-onset blanks out the early QRS peak, so the segment moves later.
    assert base.qrs_max.loc_samp != widened.qrs_max.loc_samp


def _legend_labels(page: SpeedPage) -> list[str]:
    legend = page.speed_graph._ax.get_legend()
    assert legend is not None
    return [t.get_text() for t in legend.get_texts()]


def test_legend_order_matches_matlab_no_accel(qapp: object) -> None:
    """Legend without dV/dt = MATLAB ``[s1 s2 sqon sqoff stoff s4 s4_m s5 s5_m]``.

    Each fastest segment contributes both a "Segment" (diamond) and a "Point (Mean)"
    (midpoint) entry; the green T markers use corrected "T" wording (§4 bug-fix over
    MATLAB's copy-pasted "Fastest QRS ..." labels).
    """
    c = _calculated()
    page = SpeedPage(c)
    page.legend_check.setChecked(True)
    page._apply_options()
    assert _legend_labels(page) == [
        "VCG VM",
        "VCG Speed",
        "QRS Start",
        "QRS End",
        "T End",
        "Fastest QRS Segment",
        "Fastest QRS Point (Mean)",
        "Fastest T Segment",
        "Fastest T Point (Mean)",
    ]


def test_legend_order_matches_matlab_with_accel(qapp: object) -> None:
    """dV/dt adds Acceleration after VCG Speed + the four Max Pos/Neg accel entries."""
    c = _calculated()
    page = SpeedPage(c)
    page.legend_check.setChecked(True)
    page.accel_check.setChecked(True)
    page._apply_options()
    assert _legend_labels(page) == [
        "VCG VM",
        "VCG Speed",
        "Acceleration",
        "QRS Start",
        "QRS End",
        "T End",
        "Fastest QRS Segment",
        "Fastest QRS Point (Mean)",
        "Fastest T Segment",
        "Fastest T Point (Mean)",
        "Max Pos Acceleration Segment",
        "Max Pos Acceleration Point (Mean)",
        "Max Neg Acceleration Segment",
        "Max Neg Acceleration Point (Mean)",
    ]


def test_legend_includes_blanking_only_when_qrs_blank_set(qapp: object) -> None:
    """ "Blanking Period" enters the legend only when QRS blank > 0 (MATLAB gate)."""
    c = _calculated()
    page = SpeedPage(c)
    page.legend_check.setChecked(True)
    page._apply_options()
    assert "Blanking Period" not in _legend_labels(page)  # default QRS blank = 0
    page.qon_blank_edit.setText("10")
    page._apply_options()
    labels = _legend_labels(page)
    assert "Blanking Period" in labels
    # It sits after "T End" and before the fastest-segment glyphs (MATLAB s_fill slot).
    assert labels.index("T End") < labels.index("Blanking Period")
    assert labels.index("Blanking Period") < labels.index("Fastest QRS Segment")


def test_popout_carries_current_options(qapp: object) -> None:
    """Pop-out inherits the page's blanking + dV/dt / Legend toggles (not defaults)."""
    c = _calculated()
    page = SpeedPage(c)
    page.qon_blank_edit.setText("15")
    page.accel_check.setChecked(True)
    page.legend_check.setChecked(True)
    page._apply_options()
    twin = page.speed_graph._make_twin()
    assert twin._popout is True
    assert twin._accel is True
    assert twin._legend is True
    assert twin._blank_q == 15.0
    # The toggles carry into the legend: dV/dt's 14 entries + a Blanking Period row
    # (QRS blank 15 > 0) = 15.
    legend = twin._ax.get_legend()
    assert legend is not None
    texts = [t.get_text() for t in legend.get_texts()]
    assert len(texts) == 15
    assert "Blanking Period" in texts
    assert "Acceleration" in texts


def test_popout_legend_sits_outside_axes(qapp: object) -> None:
    """The popped-out legend anchors just right of the axes, top-aligned to them."""
    c = _calculated()
    page = SpeedPage(c)
    page.legend_check.setChecked(True)
    page._apply_options()
    assert page.speed_graph._ax.get_legend() is not None  # embedded legend exists
    twin = page.speed_graph._make_twin()
    outside = twin._ax.get_legend()
    assert outside is not None
    anchor = outside.get_bbox_to_anchor().transformed(
        twin._figure.transFigure.inverted()
    )
    pos = twin._ax.get_position()
    # Its left edge sits to the right of the axes' right spine (beside the chart, not
    # inside), and it top-aligns with the axes rather than centering vertically.
    assert pos.x1 < anchor.x0 < 1.0
    assert anchor.y0 > 0.9


def test_popout_margins_are_pixel_constant(qapp: object) -> None:
    """Resizing the pop-out keeps margins a constant pixel size (plot fills the window),
    unlike the proportional margins that leave growing borders."""
    c = _calculated()
    page = SpeedPage(c)
    page.legend_check.setChecked(True)
    page._apply_options()
    twin = page.speed_graph._make_twin()

    def left_px() -> float:
        fw = twin._figure.get_size_inches()[0] * twin._figure.get_dpi()
        return twin._figure.subplotpars.left * fw

    twin._figure.set_size_inches(10, 6)
    twin._apply_margins()
    small = left_px()
    twin._figure.set_size_inches(20, 12)
    twin._apply_margins()
    large = left_px()
    assert abs(small - large) < 1.0  # same pixels at 2x the width


def test_right_axis_label_gains_acceleration_with_dvdt(qapp: object) -> None:
    """The right-axis label adds '& Acceleration ...' when dV/dt is on (else Speed)."""
    c = _calculated()
    page = SpeedPage(c)
    page.accel_check.setChecked(False)
    page._apply_options()
    assert "Acceleration" not in page.speed_graph._ax_r.get_ylabel()
    page.accel_check.setChecked(True)
    page._apply_options()
    label = page.speed_graph._ax_r.get_ylabel()
    assert "Speed (mV/ms)" in label
    assert "Acceleration" in label


def test_axis_colors_follow_the_signals(qapp: object) -> None:
    """Left axis = VM blue, right axis = speed red, top/bottom = theme foreground."""
    c = _calculated()
    g = SpeedPage(c).speed_graph
    pal = g.plot_palette
    assert g._ax.spines["left"].get_edgecolor()[:3] == pal.xyz_ecg
    assert g._ax.spines["right"].get_edgecolor()[:3] == pal.vm_ecg
    assert g._ax.spines["bottom"].get_edgecolor()[:3] == pal.vert_lines
    assert g._ax.spines["top"].get_edgecolor()[:3] == pal.vert_lines


def test_export_image_is_600dpi(qapp: object) -> None:
    """Right-click Save renders a large (600-DPI) image, not a screen-size grab."""
    c = _calculated()
    page = SpeedPage(c)
    image = page.speed_graph.export_image()
    assert image is not None and not image.isNull()
    # 600 DPI over a multi-inch figure => thousands of px wide, far past on-screen size.
    assert image.width() > 1500
