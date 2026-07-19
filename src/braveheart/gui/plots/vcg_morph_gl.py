"""``VcgMorphView`` — the Section-6.4 VCG-Morphology best-fit-plane figure (E4).

The 3D half of the VCG Morphology page (= ``vcg_loop_fig_GUI.m``): a green translucent
best-fit plane, the black main loop, the gray secondary loop, the red projected loop,
and the optional RGB basis vectors. It is a thin subclass of
:class:`~braveheart.gui.plots.vcg_loop_gl.VcgLoopView` — the whole GL/camera/axes/
chart-menu stack (E1/E2) is inherited; only the *scene* differs, so this overrides
:meth:`_build_scene` (the ``_FullVcgView`` pattern) to call
:func:`~braveheart.gui.plots.vcg_scene.build_morph_scene`.

The two View buttons choose which physiological loop is the plane-fitted *main* loop
(``set_loop``); ``Show Basis`` toggles the basis vectors (``set_show_basis``); the
``Legend`` and ``Square Axes`` boxes reuse the inherited setters.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from braveheart.gui.plots.vcg_loop_gl import VcgLoopView, _LoopWindow
from braveheart.gui.plots.vcg_scene import build_morph_scene

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller
    from braveheart.gui.plots.vcg_scene import LoopScene


class VcgMorphView(VcgLoopView):
    """The VCG-morphology plane figure — a :class:`VcgLoopView` fed the plane scene."""

    def __init__(self, controller: Controller, parent: object | None = None) -> None:
        # Set before super().__init__: its constructor calls refresh() -> _build_scene,
        # which reads these. Defaults match braveheart_gui.fig (_MORPH_OPTIONS_CHECKED):
        # Legend + Show Basis on, Square Axes off.
        self._loop: Literal["qrs", "t"] = "qrs"
        self._show_basis = True
        super().__init__(controller, parent)  # type: ignore[arg-type]
        # Square Axes defaults OFF here (base defaults it on); rebuild if data was
        # already present at construction so the first scene isn't left square. (Pre-
        # Calculate no refresh is needed: the scene is None until state_changed fires.)
        self._square_axes = False
        if self._had_data:
            self.refresh()

    def _build_scene(self) -> LoopScene | None:
        state = self.controller.state
        return build_morph_scene(
            state.median_vcg,
            state.medianbeat,
            self.plot_palette,
            loop=self._loop,
            square_axes=self._square_axes,
            show_basis=self._show_basis,
        )

    # -- morphology-specific toggles --------------------------------------------------

    def set_loop(self, loop: Literal["qrs", "t"]) -> None:
        """The View-QRS / View-T buttons — which loop is the plane-fitted main loop."""
        if loop == self._loop:
            return
        self._loop = loop
        self.refresh()

    def set_show_basis(self, enabled: bool) -> None:
        """The Show-Basis checkbox — the RGB basis vectors (rebuilds the scene)."""
        self._show_basis = enabled
        self.refresh()

    # -- the chart-interaction contract -----------------------------------------------

    def export_name(self) -> str:
        return super().export_name().replace("_vcg_loop", "_vcg_morph")

    def pop_out(self) -> None:
        """Reopen the plane figure in its own resizable window (same menu, bigger)."""
        window = _LoopWindow(self.controller, "VCG Morphology", source=self)
        window.show()
        self._popped = window  # keep it alive

    def adopt_state(self, source: VcgLoopView) -> None:
        # Set loop/basis before super().adopt_state, which does the single rebuild.
        if isinstance(source, VcgMorphView):
            self._loop = source._loop
            self._show_basis = source._show_basis
        super().adopt_state(source)


__all__ = ["VcgMorphView"]
