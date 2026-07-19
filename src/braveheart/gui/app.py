"""Application entry point for the ``braveheart-gui`` console script.

PySide6 and the rest of the GUI stack live in the optional ``[gui]`` extra, so
everything Qt is imported **inside** :func:`main` — importing this module must not
drag Qt into the base ``braveheart`` install or the ``braveheart`` CLI import
graph. Mirrors the shape of ``braveheart.cli.main``.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the BraveHeart GUI. Returns the Qt event-loop exit code."""
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication
    except ModuleNotFoundError as exc:  # pragma: no cover - install-time guard
        raise SystemExit(
            "The BraveHeart GUI requires the optional 'gui' extra. "
            "Install it with:  pip install 'braveheart[gui]'"
        ) from exc

    from braveheart.gui import resources
    from braveheart.gui.controller import Controller
    from braveheart.gui.main_window import MainWindow
    from braveheart.gui.theme import apply_theme, system_theme

    # Every pop-out 3D figure is a *second* GLViewWidget with its own GL context.
    # pyqtgraph caches compiled shader programs (and VBOs) per context as class
    # attributes, built in whichever view painted first; a second, unshared context
    # then can't use them and every GL item fails to draw ("Error while drawing item",
    # only the QPainter text survives). Sharing contexts puts them in one resource group
    # so the programs are valid in every window. Must be set before the QApplication.
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName("BraveHeart")
    app.setApplicationDisplayName("BraveHeart")
    app.setStyle("Fusion")  # respects our QPalette on every platform
    initial = system_theme(app)  # read the OS scheme BEFORE apply_theme pins it
    apply_theme(app, initial)  # launch matching the desktop; toggle overrides later
    app.setWindowIcon(resources.app_icon())

    window = MainWindow(Controller(theme=initial))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
