"""H4b: the Show-body orientation-avatar inset (``face_figure.m``).

The inset is pure decorative chrome (``PORTING-GUI.md`` §3 view-layer), GL-only, and it
degrades to nothing under the ``offscreen`` platform the suite runs on — so these tests
assert on toggle **state** and page wiring, not on rendered pixels (the 3D avatar is the
human eye-test). The mesh *geometry* is checked for existence only (item count), and the
real camera-slaving path is a single ``gl_available``-guarded smoke test, mirroring
``test_vcg_loop.py``'s guarded GL test.
"""

from __future__ import annotations

import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.panels.vcg_page import VectorcardiogramPage
from braveheart.gui.plots import gl_available
from braveheart.gui.plots.animated_vcg import AnimatedVcgWindow
from braveheart.gui.plots.vcg_loop_gl import VcgLoopView
from tests.golden import MUSE_DIR

_ECG = "example2.xml"  # the ECG the MATLAB GUI references were captured on


def _loaded() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    return c


def _calculated() -> Controller:
    c = _loaded()
    c.calculate()
    return c


# -- toggle state on the fallback path -----------------------------------------------


def test_show_body_defaults_off(qapp: object) -> None:
    """MATLAB ``face_flag = 0`` — the avatar starts hidden."""
    view = VcgLoopView(_calculated())
    assert view._show_body is False
    assert view._face is None  # offscreen: no GL, so no inset built


def test_set_show_body_flips_state_without_crashing(qapp: object) -> None:
    """The toggle is a no-op on the no-GL fallback, but must not raise (no _face)."""
    view = VcgLoopView(_calculated())
    view.set_show_body(True)
    assert view._show_body is True
    view.set_show_body(False)
    assert view._show_body is False


# -- page + window wiring ------------------------------------------------------------


def test_show_body_button_toggles_the_loop(qapp: object) -> None:
    """The VCG page's Show-body button drives ``VcgLoopView.set_show_body``."""
    page = VectorcardiogramPage(_calculated())
    assert page.show_body_button.isCheckable()
    assert page.loop_view._show_body is False
    page.show_body_button.setChecked(True)
    assert page.loop_view._show_body is True
    page.show_body_button.setChecked(False)
    assert page.loop_view._show_body is False


def test_animation_window_enables_the_inset(qapp: object) -> None:
    """MATLAB draws the inset inline in ``plot_animated_VCG.m`` — always on here."""
    window = AnimatedVcgWindow(_calculated())
    assert window.gl_view._show_body is True


def test_pop_out_keeps_the_avatar(qapp: object) -> None:
    """A popped-out loop inherits the live view's Show-body state (``adopt_state``)."""
    source = VcgLoopView(_calculated())
    source.set_show_body(True)
    popped = VcgLoopView(source.controller)
    popped.adopt_state(source)
    assert popped._show_body is True


# -- geometry (existence only, no pixels) --------------------------------------------


def test_build_face_items_returns_the_seven_meshes(qapp: object) -> None:
    """head + 2 eyes + nose + mouth + cylinder + cap = 7 (build needs no GL context)."""
    pytest.importorskip("pyqtgraph.opengl")
    from braveheart.gui.plots.face_inset import build_face_items

    items = build_face_items()
    assert len(items) == 7
    assert all(item.opts.get("meshdata") is not None for item in items)


# -- the real GL path (skipped without a display) ------------------------------------


@pytest.mark.skipif(not gl_available(), reason="needs a real display with OpenGL")
def test_inset_builds_and_slaves_the_camera(qapp: object) -> None:
    """With real GL the inset appears on Show-body and tracks the host rotation."""
    from PySide6.QtTest import QTest

    view = VcgLoopView(_calculated())
    view.resize(600, 600)
    view.show()
    assert view._face is not None
    view.set_show_body(True)
    QTest.qWait(50)
    assert view._face._view.isVisible()
    # Rotation is copied from the host — equal right after a sync.
    assert view._face._view.opts["rotation"] == view._gl.opts["rotation"]
    # Orbiting the loop moves the inset too (after the coalescing camera_changed fires).
    view.orbit(30.0, 15.0)
    QTest.qWait(50)
    assert view._face._view.opts["rotation"] == view._gl.opts["rotation"]
    view.set_show_body(False)
    assert not view._face._view.isVisible()
