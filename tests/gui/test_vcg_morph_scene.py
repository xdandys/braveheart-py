"""E4: the pure-numpy VCG-morphology plane scene builder (``build_morph_scene``).

No Qt, no OpenGL. The oracle is the library's own golden ``plane_svd`` (validated vs
MATLAB R2026a) applied to the raw median loop, sliced at the median beat's Q/S/Tend
fiducials exactly as ``VCG_Morphology`` does. The scene's plane, projected loop, and
basis vectors must be exactly what that fit implies — the projection re-derivation
(``vcg_loop_fig_GUI.m`` does the same locally) is what this test pins.
"""

from __future__ import annotations

import numpy as np

from braveheart.gui.controller import Controller
from braveheart.gui.plots.vcg_scene import build_morph_scene
from braveheart.gui.theme import Theme, palette_for
from braveheart.metrics import plane_svd
from tests.golden import MUSE_DIR

# The GUI reference screenshots were captured on example2.xml (see
# port_feasibility/gui_reference/PROVENANCE.md), so the eye-test and these tests agree.
_ECG = "example2.xml"


def _calculated() -> Controller:
    c = Controller()
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    c.calculate()
    return c


def _qst(controller: Controller) -> tuple[int, int, int]:
    mb = controller.state.medianbeat
    assert mb is not None
    return (
        int(np.asarray(mb.Q).ravel()[0]),
        int(np.asarray(mb.S).ravel()[0]),
        int(np.asarray(mb.Tend).ravel()[0]),
    )


def _raw_pts(controller: Controller) -> np.ndarray:
    v = controller.state.median_vcg
    assert v is not None
    return np.column_stack((v.X, v.Y, v.Z))


def _scene(controller: Controller, *, loop: str = "qrs", **kw):
    state = controller.state
    return build_morph_scene(
        state.median_vcg,
        state.medianbeat,
        palette_for(kw.pop("theme", Theme.LIGHT)),
        loop=loop,  # type: ignore[arg-type]
        **kw,
    )


# -- the guards --------------------------------------------------------------------


def test_none_before_calculate() -> None:
    c = Controller()
    assert _scene(c) is None
    c.load(str(MUSE_DIR / _ECG), "muse_xml")
    assert _scene(c) is None  # Load fills the rhythm strip, not the median loop


# -- geometry vs the plane_svd oracle ----------------------------------------------


def test_main_loop_sliced_and_plane_matches_plane_svd() -> None:
    c = _calculated()
    q, s, tend = _qst(c)
    pts = _raw_pts(c)
    main = pts[q : s + 1]  # QRS loop = [Qon, Qoff]

    scene = _scene(c, loop="qrs", square_axes=True)
    assert scene is not None
    # main loop drawn first, black, filled markers
    np.testing.assert_allclose(scene.polylines[0].points, main)
    assert scene.polylines[0].name == "QRS Loop"

    res = plane_svd(main[:, 0], main[:, 1], main[:, 2])
    surf = scene.surfaces[0]
    # every plane vertex satisfies z = A*x + B*y + C (still on the best-fit plane, even
    # though the mesh is now parameterised by the in-plane basis, not z=f(x,y))
    np.testing.assert_allclose(
        surf.verts[:, 2], res.A * surf.verts[:, 0] + res.B * surf.verts[:, 1] + res.C
    )


def test_plane_patch_hugs_the_loop_not_an_exploded_sheet() -> None:
    """A near-vertical best-fit plane must not blow up to a huge Z sheet (the z=Ax+By+C
    parameterisation does; the in-plane-basis patch does not). The patch's extent stays
    within a small multiple of the loop's own diagonal, in every axis."""
    c = _calculated()
    q, s, _ = _qst(c)
    main = _raw_pts(c)[q : s + 1]
    loop_diag = float(np.linalg.norm(main.max(0) - main.min(0)))

    scene = _scene(c, loop="qrs", square_axes=True)
    assert scene is not None
    plane_span = scene.surfaces[0].verts.max(0) - scene.surfaces[0].verts.min(0)
    assert plane_span.max() < 1.5 * loop_diag  # would be ~25x for z=Ax+By+C


def test_focus_bounds_frame_the_main_loop_not_the_secondary() -> None:
    """The camera frames on the main loop + plane + basis, not the big secondary loop —
    so ``focus_bounds`` is tighter than ``data_bounds`` when the secondary loop is the
    larger one (the T view, where QRS is the secondary)."""
    c = _calculated()
    scene = _scene(c, loop="t", show_basis=True)  # secondary = large QRS loop
    assert scene is not None and scene.focus_bounds is not None
    focus_r = np.linalg.norm(scene.focus_bounds[1] - scene.focus_bounds[0])
    data_r = np.linalg.norm(scene.data_bounds[1] - scene.data_bounds[0])
    assert focus_r < data_r  # the secondary QRS loop is excluded from the framing
    # and the focus bounds actually contain the main (T) loop
    main = scene.polylines[0].points
    assert (main.min(0) >= scene.focus_bounds[0] - 1e-9).all()
    assert (main.max(0) <= scene.focus_bounds[1] + 1e-9).all()


def test_projected_loop_lies_in_the_plane() -> None:
    c = _calculated()
    q, s, _ = _qst(c)
    main = _raw_pts(c)[q : s + 1]
    res = plane_svd(main[:, 0], main[:, 1], main[:, 2])
    cent = main.mean(axis=0)
    n = res.normal
    q_proj = main - np.outer((main - cent) @ n, n)

    scene = _scene(c, loop="qrs", square_axes=True)
    assert scene is not None
    projected = scene.polylines[2]
    assert projected.name == "Projected to Best-fit Plane"
    np.testing.assert_allclose(projected.points, q_proj)
    # residual of every projected point onto the plane normal is ~0
    assert np.abs((q_proj - cent) @ n).max() < 1e-9


def test_basis_vectors_are_the_svd_columns_from_the_centroid() -> None:
    c = _calculated()
    q, s, _ = _qst(c)
    main = _raw_pts(c)[q : s + 1]
    res = plane_svd(main[:, 0], main[:, 1], main[:, 2])
    cent = main.mean(axis=0)

    scene = _scene(c, loop="qrs", show_basis=True, square_axes=True)
    assert scene is not None
    assert [v.name for v in scene.vectors] == ["V1", "V2", "V3 (Normal)"]
    for i, vec in enumerate(scene.vectors):
        assert vec.tail is not None
        np.testing.assert_allclose(vec.tail, cent)
        np.testing.assert_allclose(vec.tip, cent + res.V[:, i])


def test_show_basis_false_drops_the_vectors() -> None:
    c = _calculated()
    scene = _scene(c, loop="qrs", show_basis=False)
    assert scene is not None
    assert scene.vectors == ()
    assert not any(e.label.startswith("V") for e in scene.legend)


def test_view_t_swaps_main_and_secondary() -> None:
    c = _calculated()
    q, s, tend = _qst(c)
    pts = _raw_pts(c)
    t_loop = pts[s : tend + 1]

    scene = _scene(c, loop="t", square_axes=True)
    assert scene is not None
    assert scene.polylines[0].name == "T Loop"
    assert scene.polylines[1].name == "QRS Loop"
    np.testing.assert_allclose(scene.polylines[0].points, t_loop)
    # the plane is now fit to the T loop
    res = plane_svd(t_loop[:, 0], t_loop[:, 1], t_loop[:, 2])
    surf = scene.surfaces[0]
    np.testing.assert_allclose(
        surf.verts[:, 2], res.A * surf.verts[:, 0] + res.B * surf.verts[:, 1] + res.C
    )


# -- legend + theme ----------------------------------------------------------------


def test_legend_lists_loops_basis_and_plane() -> None:
    c = _calculated()
    scene = _scene(c, loop="qrs", show_basis=True)
    assert scene is not None
    labels = [e.label for e in scene.legend]
    assert labels == [
        "QRS Loop",
        "T Loop",
        "Projected to Best-fit Plane",
        "V1",
        "V2",
        "V3 (Normal)",
        "Best-fit Plane",
    ]
    assert scene.legend[-1].glyph == "patch"  # the plane swatch


def test_square_axes_off_stretches_the_scene() -> None:
    c = _calculated()
    square = _scene(c, square_axes=True)
    auto = _scene(c, square_axes=False)
    assert square is not None and auto is not None
    np.testing.assert_array_equal(square.scale, np.ones(3))
    assert not np.allclose(auto.scale, 1.0)


def test_theme_sets_the_background() -> None:
    c = _calculated()
    light = _scene(c, theme=Theme.LIGHT)
    dark = _scene(c, theme=Theme.DARK)
    assert light is not None and dark is not None
    assert light.bg == palette_for(Theme.LIGHT).fig_bg
    assert dark.bg == palette_for(Theme.DARK).fig_bg
