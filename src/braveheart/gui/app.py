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
        from PySide6.QtWidgets import QApplication
    except ModuleNotFoundError as exc:  # pragma: no cover - install-time guard
        raise SystemExit(
            "The BraveHeart GUI requires the optional 'gui' extra. "
            "Install it with:  pip install 'braveheart[gui]'"
        ) from exc

    from braveheart.gui import resources
    from braveheart.gui.main_window import MainWindow
    from braveheart.gui.theme import Theme, qt_palette

    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName("BraveHeart")
    app.setApplicationDisplayName("BraveHeart")
    app.setStyle("Fusion")  # respects our QPalette on every platform
    app.setPalette(qt_palette(Theme.LIGHT))  # launch in light mode, like MATLAB
    app.setWindowIcon(resources.app_icon())

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
