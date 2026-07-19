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


def test_export_image_is_600dpi(qapp: object) -> None:
    """Right-click Save renders a large (600-DPI) image, not a screen-size grab."""
    c = _calculated()
    page = SpeedPage(c)
    image = page.speed_graph.export_image()
    assert image is not None and not image.isNull()
    # 600 DPI over a multi-inch figure => thousands of px wide, far past on-screen size.
    assert image.width() > 1500
