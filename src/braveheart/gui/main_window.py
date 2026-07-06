"""The main application window.

Stage A1 is the shell only: the title bar + version, the BRAVEHEART logo banner,
a working Dark/Light toggle, and an empty central area. The ten Sections that fill
that area arrive in Stages A2/A3. The window owns a :class:`Controller` and reacts
to its ``theme_changed`` signal by re-applying the Qt chrome palette, swapping the
logo bitmap, and relabeling the toggle — the whole "dark mode" behaviour that
MATLAB's ``darkmode.m`` implements with a 400-line per-widget walk.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui import resources
from braveheart.gui.controller import Controller
from braveheart.gui.theme import Theme, qt_palette


class MainWindow(QMainWindow):
    """BraveHeart's top-level window (A1 shell)."""

    def __init__(self, controller: Controller | None = None) -> None:
        super().__init__()
        self.controller = controller if controller is not None else Controller(self)

        version = resources.app_version()
        self.setWindowTitle(f"BRAVEHEART GUI v{version}")
        self.setWindowIcon(resources.app_icon())

        # -- banner: logo (left) + version, toggle button (right) --------------
        self._logo = QLabel()
        self._logo.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        version_label = QLabel(f"Version {version}")
        # Bold via QFont, not a stylesheet — a QSS rule would detach the label
        # from the palette and leave its text dark-on-dark in dark mode.
        bold = version_label.font()
        bold.setBold(True)
        version_label.setFont(bold)

        self._theme_button = QPushButton()
        self._theme_button.setToolTip("Toggle light / dark mode")
        self._theme_button.clicked.connect(self.controller.toggle_theme)

        banner = QHBoxLayout()
        banner.addWidget(self._logo)
        banner.addWidget(version_label)
        banner.addStretch(1)
        banner.addWidget(self._theme_button)

        # -- central placeholder (Sections 1-10 land in A2/A3) -----------------
        placeholder = QLabel("Sections 1–10 arrive in Stage A2/A3.")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setStyleSheet("color: palette(mid); font-size: 14px;")
        placeholder.setMinimumSize(900, 560)

        root = QVBoxLayout()
        root.addLayout(banner)
        root.addWidget(placeholder, stretch=1)

        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        # Signals + initial paint.
        self.controller.theme_changed.connect(self._apply_theme)
        self._apply_theme()

    def _apply_theme(self) -> None:
        """Re-apply the current theme to chrome, logo, and toggle label."""
        theme = self.controller.state.theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setPalette(qt_palette(theme))
        self._logo.setPixmap(resources.logo_pixmap(theme))
        # The button offers the *other* mode (like MATLAB's toggling label).
        self._theme_button.setText(
            "Dark Mode" if theme is Theme.LIGHT else "Light Mode"
        )


__all__ = ["MainWindow"]
