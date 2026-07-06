"""The main application window.

Stage A2 fills the left and center of the window with the real static layout of
**Sections 1-4**: the top-left logo/Help/About/theme cluster, Section 2 (rhythm
strip) and Section 4 (median beats) down the left column, and Section 1 (load bar)
+ Section 3 (annotation controls) down the center column. Every control is present
but **inert** — no analysis is wired. Sections 5-10 (center selector + right
column) arrive in Stage A3; the right column and the space below Section 3 are
placeholders until then.

The window owns a :class:`Controller` and reacts to its ``theme_changed`` signal
by re-applying the Qt chrome palette, swapping the logo bitmap, and relabeling the
toggle — the whole "dark mode" behaviour that MATLAB's ``darkmode.m`` implements
with a 400-line per-widget walk.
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
from braveheart.gui.panels import AnnotationPanel, LoadPanel, MedianPanel, RhythmPanel
from braveheart.gui.theme import Theme, apply_compact_chrome, qt_palette


class MainWindow(QMainWindow):
    """BraveHeart's top-level window (A2: Sections 1-4 static shell)."""

    def __init__(self, controller: Controller | None = None) -> None:
        super().__init__()
        self.controller = controller if controller is not None else Controller(self)

        # MATLAB-like compact density (single revert lever — see theme.py).
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_compact_chrome(app)

        version = resources.app_version()
        self.setWindowTitle(f"BRAVEHEART GUI v{version}")
        self.setWindowIcon(resources.app_icon())

        # -- the four Section panels -------------------------------------------
        self.rhythm_panel = RhythmPanel(self.controller)
        self.median_panel = MedianPanel(self.controller)
        self.load_panel = LoadPanel(self.controller)
        self.annotation_panel = AnnotationPanel(self.controller)

        # -- three-column assembly ---------------------------------------------
        left = QVBoxLayout()
        left.addLayout(self._build_header())
        left.addWidget(self.rhythm_panel, stretch=1)
        left.addWidget(self.median_panel, stretch=1)

        center = QVBoxLayout()
        center.addWidget(self.load_panel)
        center.addWidget(self.annotation_panel)
        center.addWidget(
            self._placeholder("Sections 5–6 arrive in Stage A3"), stretch=1
        )

        right = QVBoxLayout()
        right.addWidget(
            self._placeholder("Sections 7–10 arrive in Stage A3"), stretch=1
        )

        for col in (left, center, right):
            col.setSpacing(4)
        root = QHBoxLayout()
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        root.addLayout(left, stretch=40)
        root.addLayout(center, stretch=46)
        root.addLayout(right, stretch=14)

        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)
        self.setMinimumSize(1200, 780)

        # Signals + initial paint.
        self.controller.theme_changed.connect(self._apply_theme)
        self._apply_theme()

    # -- top-left logo / Help / About / theme cluster --------------------------

    def _build_header(self) -> QHBoxLayout:
        self._logo = QLabel()
        self._logo.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        version_label = QLabel(f"Version {resources.app_version()}")
        # Bold via QFont, not a stylesheet — a QSS rule would detach the label
        # from the palette and leave its text dark-on-dark in dark mode.
        bold = version_label.font()
        bold.setBold(True)
        version_label.setFont(bold)

        self.help_button = QPushButton("Help")
        self.about_button = QPushButton("About")
        self._theme_button = QPushButton()
        self._theme_button.setToolTip("Toggle light / dark mode")
        self._theme_button.clicked.connect(self.controller.toggle_theme)

        buttons = QVBoxLayout()
        buttons.addWidget(self.help_button)
        buttons.addWidget(self.about_button)
        buttons.addWidget(version_label)
        buttons.addWidget(self._theme_button)
        buttons.addStretch(1)

        header = QHBoxLayout()
        header.addWidget(self._logo, stretch=1)
        header.addLayout(buttons)
        return header

    @staticmethod
    def _placeholder(text: str) -> QLabel:
        label = QLabel(text)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: palette(mid); font-size: 12px;")
        return label

    # -- theming ---------------------------------------------------------------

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
