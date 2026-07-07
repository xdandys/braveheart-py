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

from PySide6.QtCore import QSize, Qt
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
from braveheart.gui.theme import Theme, apply_compact_chrome, apply_theme

# Fixed, non-resizable client size — mirrors the original MATLAB GUI, whose
# window the user likewise can't resize, and is sized to fit a FullHD screen with
# room for window chrome. It also serves as a dev-time layout budget: the test
# suite asserts the layout's content minimum fits inside it, so a change that
# would overflow a FullHD monitor fails the stage gate. (The check lives in the
# tests, not here, because minimumSizeHint varies with a platform's font metrics
# and must not gate a real user's launch.) Bump this — or relax the whole
# fixed-size policy — once the layout is finalised.
_FIXED_WINDOW_SIZE = QSize(1648, 1011)

# Minimum width for the left column (rhythm strip + median beats). The panels'
# own minimumSizeHint is tiny (~186 px), so without this the column width is left
# entirely to the root layout's stretch share and shrinks whenever a neighbour
# (e.g. the logo) does. Pinning a floor keeps it comfortably wide. Tweak freely.
_LEFT_COLUMN_MIN_WIDTH = 640

# Placement of the floating "Version x.y.z" label over the logo. MATLAB drops it
# into the whitespace to the right of the "Beth Israel Analysis of Vectors of the
# Heart Software" subtitle, right-aligned to the wordmark and on the subtitle's
# baseline. The subtitle occupies the bottom band of the 473×65 logo, so we anchor
# the label's vertical centre at ~82 % of the pixmap height and flush its right
# edge to the pixmap's right edge (less a hair of margin).
_VERSION_SUBTITLE_FRAC = 0.90
_VERSION_RIGHT_MARGIN = 2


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
        # Keep the two stacked center sections close (the group-box title-band top
        # margin already gives the lower panel visual separation); the reclaimed
        # vertical headroom is better spent as padding *inside* the crowded groups.
        center.setSpacing(2)
        root = QHBoxLayout()
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        root.addLayout(left, stretch=25)
        root.addLayout(center, stretch=46)
        root.addLayout(right, stretch=14)

        # Pin honest minimum widths on the widgets whose default minimumSizeHint
        # under-reports their true footprint — a pixmap QLabel and the sunken plot
        # frames both report ~0 min width, which would otherwise let the root
        # 3-column layout compute a minimum narrower than the controls need and
        # squeeze a column (and its labels) into clipping. With these pinned, the
        # dense control panels keep their full sizeHint width (measured under the
        # active font, so this self-adjusts to any platform's font metrics) and no
        # label can ever be clipped.
        self.load_panel.setMinimumWidth(self.load_panel.sizeHint().width())
        self.annotation_panel.setMinimumWidth(self.annotation_panel.sizeHint().width())

        # Give the left column a stable minimum width so it stays comfortably wide
        # regardless of the logo/header size (see _LEFT_COLUMN_MIN_WIDTH).
        self.rhythm_panel.setMinimumWidth(_LEFT_COLUMN_MIN_WIDTH)
        self.median_panel.setMinimumWidth(_LEFT_COLUMN_MIN_WIDTH)

        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        # Signals + initial paint (also pins the logo's minimum width).
        self.controller.theme_changed.connect(self._apply_theme)
        self._apply_theme()

        # Lock the window to the fixed, non-resizable budget (pins min == max),
        # matching the non-resizable MATLAB GUI. A test asserts the layout's
        # content minimum actually fits inside this budget (see the module comment
        # on _FIXED_WINDOW_SIZE); should content ever exceed it, the window stays
        # this size and clips rather than growing past a FullHD screen.
        self.setFixedSize(_FIXED_WINDOW_SIZE)

    # -- top-left logo / Help / About / theme cluster --------------------------

    def _build_header(self) -> QHBoxLayout:
        self._logo = QLabel()
        self._logo.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )

        # The version string floats *on* the logo (child of the pixmap label),
        # not in the button stack — matching MATLAB, where it sits in the
        # whitespace right of the subtitle. Positioned in _position_version().
        self._version_label = QLabel(f"Version {resources.app_version()}", self._logo)
        # Bold via QFont, not a stylesheet — a QSS rule would detach the label
        # from the palette and leave its text dark-on-dark in dark mode.
        bold = self._version_label.font()
        bold.setBold(True)
        self._version_label.setFont(bold)
        self._version_label.adjustSize()

        self.help_button = QPushButton("Help")
        self.about_button = QPushButton("About")
        self._theme_button = QPushButton()
        self._theme_button.setToolTip("Toggle light / dark mode")
        self._theme_button.clicked.connect(self.controller.toggle_theme)

        buttons = QVBoxLayout()
        buttons.addWidget(self.help_button)
        buttons.addWidget(self.about_button)
        buttons.addWidget(self._theme_button)
        buttons.addStretch(1)

        header = QHBoxLayout()
        header.addWidget(self._logo)
        header.addStretch(1)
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
            apply_theme(app, theme)
        pixmap = resources.logo_pixmap(theme)
        self._logo.setPixmap(pixmap)
        # Size the label exactly to the pixmap so the floating version label,
        # which is its child, positions against the wordmark's true bounds (a
        # stretched/undersized pixmap QLabel would otherwise report ~0 min width
        # and let the column crop the wordmark).
        self._logo.setFixedSize(pixmap.size())
        self._position_version(pixmap.width(), pixmap.height())
        # The button offers the *other* mode (like MATLAB's toggling label).
        self._theme_button.setText(
            "Dark Mode" if theme is Theme.LIGHT else "Light Mode"
        )

    def _position_version(self, logo_w: int, logo_h: int) -> None:
        """Float the version label bottom-right over the logo, at subtitle level."""
        vw = self._version_label.width()
        vh = self._version_label.height()
        x = logo_w - vw - _VERSION_RIGHT_MARGIN
        y = round(logo_h * _VERSION_SUBTITLE_FRAC - vh / 2)
        self._version_label.move(x, y)


__all__ = ["MainWindow"]
