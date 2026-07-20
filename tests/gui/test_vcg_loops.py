"""G5: the VCG Loops figure = ``view_vcgloops.m``.

Pure view canvas over already-golden ``AppState`` data. Checks: (1) structure — the 2×3
layout (3 plane projections + 3 median traces), loop line + start/S/end markers +
progression scatter, the QRSon/QRSoff/Toff legend on the Z trace; (2) **auto parity** —
each plane's title carries the CW/CCW direction that ``loop_rotation_dir`` returns over
``median_vcg[Q:S]`` with the ``view_vcgloops.m`` plane bases; (3) the "Toggle Color"
progression toggle; (4) chart contract + FigureBar wiring. The visual match is the human
eye-test.
"""

from __future__ import annotations

from braveheart.gui.controller import Controller
from braveheart.gui.panels.figure_bar import FigureBar
from braveheart.gui.plots._fiducials import fiducial
from braveheart.gui.plots.vcg_loops import _ROT_BASES, _ROT_THRESHOLD, VcgLoopsCanvas
from braveheart.math import loop_rotation_dir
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
    canvas = VcgLoopsCanvas(_loaded())
    for ax in (*canvas._loop_axes, *canvas._trace_axes):
        assert len(ax.lines) == 0
        assert len(ax.collections) == 0


def test_populated_after_calculate(qapp: object) -> None:
    canvas = VcgLoopsCanvas(_calculated())
    for ax in canvas._loop_axes:
        assert len(ax.lines) > 0  # loop line + zero-reference lines
        assert len(ax.collections) > 0  # progression + fiducial markers
    for ax in canvas._trace_axes:
        assert len(ax.lines) > 0
        assert len(ax.collections) == 3  # Q / S / Tend markers


# -- structure ---------------------------------------------------------------------


def test_layout(qapp: object) -> None:
    """Three loop-projection axes over three median-trace axes."""
    canvas = VcgLoopsCanvas(_calculated())
    assert len(canvas._loop_axes) == 3
    assert len(canvas._trace_axes) == 3
    assert [ax.get_title() for ax in canvas._trace_axes] == [
        "Median X", "Median Y", "Median Z",
    ]  # fmt: skip


def test_plane_titles_name_the_planes(qapp: object) -> None:
    canvas = VcgLoopsCanvas(_calculated())
    titles = [ax.get_title() for ax in canvas._loop_axes]
    assert titles[0].startswith("Frontal - ")
    assert titles[1].startswith("Transverse - ")
    assert titles[2].startswith("Left Sagittal - ")
    for title in titles:
        assert title.endswith(" QRS Rotation")


def test_z_trace_has_legend(qapp: object) -> None:
    canvas = VcgLoopsCanvas(_calculated())
    legend = canvas._trace_axes[2].get_legend()
    assert legend is not None
    assert [t.get_text() for t in legend.get_texts()] == ["QRSon", "QRSoff", "Toff"]
    # Only the Z panel carries a legend.
    assert canvas._trace_axes[0].get_legend() is None
    assert canvas._trace_axes[1].get_legend() is None


# -- auto parity -------------------------------------------------------------------


def test_rotation_labels_match_library(qapp: object) -> None:
    """Each plane title's CW/CCW token equals loop_rotation_dir over median_vcg[Q:S]."""
    c = _calculated()
    vcg = c.state.median_vcg
    beat = c.state.medianbeat
    assert vcg is not None
    q = fiducial(beat, "Q")
    s = fiducial(beat, "S")
    assert q is not None and s is not None
    rx, ry, rz = (
        vcg.X.ravel()[q : s + 1], vcg.Y.ravel()[q : s + 1], vcg.Z.ravel()[q : s + 1],
    )  # fmt: skip

    canvas = VcgLoopsCanvas(c)
    for ax, (plane, nrm, hor, ver) in zip(canvas._loop_axes, _ROT_BASES, strict=True):
        direction, _ = loop_rotation_dir(rx, ry, rz, nrm, hor, ver, _ROT_THRESHOLD)
        assert ax.get_title() == f"{plane} - {direction} QRS Rotation"


# -- progression toggle ------------------------------------------------------------


def test_toggle_color_hides_progression(qapp: object) -> None:
    canvas = VcgLoopsCanvas(_calculated())
    assert len(canvas._progression) == 3
    assert all(coll.get_visible() for coll in canvas._progression)  # default on
    canvas._set_progression(False)
    assert all(not coll.get_visible() for coll in canvas._progression)
    canvas._set_progression(True)
    assert all(coll.get_visible() for coll in canvas._progression)


# -- chart contract ----------------------------------------------------------------


def test_export_name_and_title(qapp: object) -> None:
    canvas = VcgLoopsCanvas(_calculated())
    assert canvas.export_name() == "example1_vcg_loops"
    assert canvas.window_title() == "example1 — VCG Loops"
    assert canvas.preferred_window_size() == (1300, 800)


def test_export_image_is_600dpi(qapp: object) -> None:
    image = VcgLoopsCanvas(_calculated()).export_image()
    assert image is not None and not image.isNull()
    assert image.width() > 1500


def test_make_twin_carries_toggle(qapp: object) -> None:
    canvas = VcgLoopsCanvas(_calculated())
    canvas._set_progression(False)
    twin = canvas._make_twin()
    assert isinstance(twin, VcgLoopsCanvas)
    assert twin._show_progression is False
    assert all(not coll.get_visible() for coll in twin._progression)


# -- FigureBar wiring --------------------------------------------------------------


def test_figure_bar_vcgloops_gating(qapp: object) -> None:
    c = Controller()
    bar = FigureBar(c)
    assert not bar.view_vcgloops_button.isEnabled()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml")
    assert not bar.view_vcgloops_button.isEnabled()
    c.calculate()
    assert bar.view_vcgloops_button.isEnabled()


def test_figure_bar_vcgloops_opens(qapp: object) -> None:
    bar = FigureBar(_calculated())
    bar.view_vcgloops_button.click()
    assert len(bar._figure_windows) == 1
    assert bar._figure_windows[0].findChild(VcgLoopsCanvas) is not None
