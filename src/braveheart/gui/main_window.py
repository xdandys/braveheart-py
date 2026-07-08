"""The main application window.

Stage A2 fills the left and center of the window with the real static layout of
**Sections 1-4**: the top-left logo/Help/About/theme cluster, Section 2 (rhythm
strip) and Section 4 (median beats) down the left column, and Section 1 (load bar)
+ Section 3 (annotation controls) down the center column. Stage A3a adds the **right
column, Sections 7-9**: the figure-launch bar (Section 7), the annotated-beat editor
(Section 8), and the outlier/PVC removal controls (Section 9). Every control is
present but **inert** — no analysis is wired. The center selector + swappable stack
(Sections 5-6) arrive in Stage A3b; that space below Section 3 is a placeholder until
then. Section 10 (MATLAB's global figure toolbar) is intentionally dropped — chart
pan/zoom/cursor comes from each matplotlib canvas (and pyqtgraph's native 3D rotate)
in Phases B1/D1, matching Qt's one-toolbar-per-canvas model.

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
from braveheart.gui.panels import (
    AnnotationPanel,
    BeatEditor,
    DisplaySelector,
    FigureBar,
    InfoStack,
    LoadPanel,
    MedianPanel,
    RemovalPanel,
    RhythmPanel,
)
from braveheart.gui.theme import Theme, apply_compact_chrome, apply_theme

# Fixed, non-resizable client size — mirrors the non-resizable MATLAB GUI, sized
# to fit a FullHD screen. HARD LIMIT: this must not grow. It is also a dev-time
# layout budget — a test asserts the layout's content minimum fits inside it (kept
# in the tests, not here, because minimumSizeHint varies with font metrics and must
# not gate a real launch). If a new Section's controls don't fit, tighten the
# layout; do not raise this.
_FIXED_WINDOW_SIZE = QSize(1648, 1011)

# Floor for the left column (rhythm + median). The panels' own minimumSizeHint is
# tiny (~186 px), so without this the column shrinks with its neighbours.
_LEFT_COLUMN_MIN_WIDTH = 640

# Placement of the floating "Version x.y.z" label over the logo — right-aligned to
# the wordmark, on the subtitle's baseline in the bottom band of the pixmap.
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

        # -- the Section panels ------------------------------------------------
        self.rhythm_panel = RhythmPanel(self.controller)
        self.median_panel = MedianPanel(self.controller)
        self.load_panel = LoadPanel(self.controller)
        self.annotation_panel = AnnotationPanel(self.controller)
        # A3a: the right column (Sections 7-9).
        self.figure_bar = FigureBar(self.controller)
        self.beat_editor = BeatEditor(self.controller)
        self.removal_panel = RemovalPanel(self.controller)
        # A3b-1: the center selector (Section 5) + swappable stack (Section 6).
        self.display_selector = DisplaySelector(self.controller)
        self.info_stack = InfoStack(self.controller)
        self.display_selector.page_selected.connect(self.info_stack.show_page)

        # -- three-column assembly ---------------------------------------------
        left = QVBoxLayout()
        left.addLayout(self._build_header())
        left.addWidget(self.rhythm_panel, stretch=1)
        left.addWidget(self.median_panel, stretch=1)

        center = QVBoxLayout()
        center.addWidget(self.load_panel)
        center.addWidget(self.annotation_panel)
        center.addWidget(self.display_selector)
        center.addWidget(self.info_stack, stretch=1)

        right = QVBoxLayout()
        right.addWidget(self.figure_bar)
        right.addWidget(self.beat_editor, stretch=1)  # tall; fills remaining height
        right.addWidget(self.removal_panel)

        for col in (left, center, right):
            col.setSpacing(4)
        # Keep the two stacked center sections close — the group-box title band
        # already separates them, and the headroom is better spent inside the groups.
        center.setSpacing(2)
        root = QHBoxLayout()
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        root.addLayout(left, stretch=25)
        root.addLayout(center, stretch=46)
        root.addLayout(right, stretch=14)

        # Pin the dense control panels to their full sizeHint width. Their default
        # minimumSizeHint under-reports (the plot frames report ~0), which would let
        # the 3-column layout squeeze a column into clipping. Measured under the
        # active font, so this self-adjusts to the platform's metrics.
        self.load_panel.setMinimumWidth(self.load_panel.sizeHint().width())
        self.annotation_panel.setMinimumWidth(self.annotation_panel.sizeHint().width())

        # The right column's dense control panels under-report their minimum the same
        # way (the beat list + plot placeholder report ~0), so pin them to sizeHint
        # too. The widest of the three fixes the right column's horizontal budget.
        for panel in (self.figure_bar, self.beat_editor, self.removal_panel):
            panel.setMinimumWidth(panel.sizeHint().width())

        # Keep the left column comfortably wide regardless of the header size.
        self.rhythm_panel.setMinimumWidth(_LEFT_COLUMN_MIN_WIDTH)
        self.median_panel.setMinimumWidth(_LEFT_COLUMN_MIN_WIDTH)

        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        # Signals + initial paint (also pins the logo's minimum width).
        self.controller.theme_changed.connect(self._apply_theme)
        self._apply_theme()

        # Lock the window non-resizable at the fixed budget (min == max), matching
        # the MATLAB GUI (see _FIXED_WINDOW_SIZE).
        self.setFixedSize(_FIXED_WINDOW_SIZE)

    # -- top-left logo / Help / About / theme cluster --------------------------

    def _build_header(self) -> QHBoxLayout:
        self._logo = QLabel()
        self._logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        # The version string floats on the logo (child of the pixmap label), as in
        # MATLAB; positioned in _position_version().
        self._version_label = QLabel(f"Version {resources.app_version()}", self._logo)
        # Bold via QFont, not QSS — a QSS rule would detach the label from the
        # palette and leave its text dark-on-dark in dark mode.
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

    # -- theming ---------------------------------------------------------------

    def _apply_theme(self) -> None:
        """Re-apply the current theme to chrome, logo, and toggle label."""
        theme = self.controller.state.theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, theme)
        self.beat_editor.retheme()  # recolor theme-variant fiducial buttons
        self.info_stack.retheme()  # recolor center-page metric labels (blue readouts)
        pixmap = resources.logo_pixmap(theme)
        self._logo.setPixmap(pixmap)
        # Size the label exactly to the pixmap so its child version label positions
        # against the wordmark's true bounds (else the pixmap QLabel reports ~0 min
        # width and the column crops the wordmark).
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
