"""Whether OpenGL can actually run here — and what to show when it cannot.

``pyqtgraph.opengl`` needs a real GL context, and the ``offscreen`` Qt platform (which
every GUI test runs under) cannot make one: Qt logs *"QOpenGLWidget: No fbo, cannot
render"* and pyqtgraph's ``initializeGL`` then raises. Rather than let that surface as a
crash the moment a window is shown, the 3D views ask :func:`gl_available` first and fall
back to :class:`GLPlaceholder`.

Nothing here imports ``pyqtgraph.opengl`` at module scope, and neither may any other
module in ``plots/``: ``InfoStack`` builds all five center pages eagerly at startup,
so a
top-level GL import would drag OpenGL into every test process. The 3D views import it
inside their builder instead.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from braveheart.gui.theme import palette_for

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget

    from braveheart.gui.controller import Controller

#: Qt platforms with no usable GL context. `offscreen` is the one the test suite uses.
_NO_GL_PLATFORMS = frozenset({"offscreen", "minimal", "vnc", "webgl"})

#: Set to force the non-GL path (broken drivers; exercising the fallback by hand).
_DISABLE_ENV = "BRAVEHEART_NO_GL"


@lru_cache(maxsize=1)
def gl_available() -> bool:
    """True when a ``GLViewWidget`` can really be created and rendered.

    Cached: the answer depends on the Qt platform and the installed packages, neither of
    which changes within a process.
    """
    if os.environ.get(_DISABLE_ENV):
        return False
    if QGuiApplication.instance() is None:
        return False  # no platform chosen yet — assume the worst rather than guess
    if QGuiApplication.platformName() in _NO_GL_PLATFORMS:
        return False
    try:
        import pyqtgraph.opengl  # noqa: F401  (needs PyOpenGL, an optional gui dep)
    except ImportError:
        return False
    return True


class GLPlaceholder(QFrame):
    """The themed stand-in a 3D view shows when :func:`gl_available` is False.

    Same sunken, base-colored frame as ``panels._widgets.plot_placeholder``, plus a line
    of text saying why the plot is missing.
    """

    def __init__(
        self, controller: Controller, message: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setObjectName("plotPlaceholder")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFrameShadow(QFrame.Shadow.Sunken)
        self.setAutoFillBackground(True)

        layout = QVBoxLayout(self)
        self._label = QLabel(message)
        self._label.setWordWrap(True)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._label)
        self.retheme()

    def retheme(self) -> None:
        """Track the theme toggle, like the canvas it stands in for."""
        rgb = palette_for(self.controller.state.theme).fig_bg
        r, g, b = (int(round(v * 255)) for v in rgb)
        self.setStyleSheet(
            f"QFrame#plotPlaceholder {{ background-color: rgb({r},{g},{b}); }}"
        )


__all__ = ["GLPlaceholder", "gl_available"]
