"""Light/dark theming for the GUI.

Window chrome (backgrounds, text, buttons, inputs) is themed natively by a
:class:`~PySide6.QtGui.QPalette` swap on the ``QApplication`` under the Fusion
style, so we do **not** port MATLAB's per-widget recolor loop
(``darkmode.m``/``check_darkmode.m``).

What Qt's palette *cannot* reach is the content drawn inside matplotlib /
pyqtgraph canvases (trace colors, fiducial lines, PVC/outlier markers, VCG-loop
colors). Those are load-bearing signifiers that must map 1:1 onto the MATLAB
screenshots, so exactly those RGB values are ported into :class:`Palette`, keyed
by theme; plot widgets query the active ``Palette`` rather than hardcoding colors.

MATLAB-parity: the RGB values below are transcribed from ``check_darkmode.m:33-54``
plus the colors MATLAB hardcodes at plot sites (R-peak stars, selected-beat star,
quality panels, VCG-loop / plane / eigen-axis colors). Values are RGB floats in
0..1 (matplotlib / pyqtgraph convention).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

#: An RGB color as floats in ``0..1`` (matplotlib / pyqtgraph convention).
RGB = tuple[float, float, float]


class Theme(Enum):
    """The two color modes. BraveHeart launches in :attr:`LIGHT` (like MATLAB)."""

    LIGHT = "light"
    DARK = "dark"

    def toggled(self) -> Theme:
        """The other theme."""
        return Theme.DARK if self is Theme.LIGHT else Theme.LIGHT


@dataclass(frozen=True)
class Palette:
    """Theme-dependent colors for content drawn *inside* plot canvases.

    Chrome colors (window/button/text backgrounds) are intentionally absent —
    those come from the Qt :func:`qt_palette`, not from here.
    """

    # -- signal traces & axes (check_darkmode.m) -------------------------------
    xyz_ecg: RGB  # X/Y/Z lead traces (blue in light, yellow in dark)
    vm_ecg: RGB  # vector-magnitude trace (red)
    vert_lines: RGB  # Qon vertical fiducial line / general vertical lines
    blue_text: RGB  # Qoff fiducial line & "blue text" accents
    fig_bg: RGB  # plot/figure background (bgfigcolor)
    # -- PVC / outlier scatter markers (check_darkmode.m) ----------------------
    pvc_marker: RGB
    outlier_marker: RGB
    # -- hardcoded-at-plot-site signifiers (theme-invariant in MATLAB) ---------
    rpeak_marker: RGB  # magenta '*' R-peak stars
    selected_beat: RGB  # green '*' selected-beat star
    rpeak_line: RGB  # green dashed R-peak line
    # Selected-Beat Viewer fiducial lines (braveheart_gui.m ~1081-1105). Qon reuses
    # `vert_lines`, Qoff reuses `blue_text`; only these two are new: green R + red Toff.
    fiducial_rpk: RGB  # green Rpeak fiducial line ([0 0.7 0])
    fiducial_toff: RGB  # red Toff fiducial line ('r')
    quality_good: RGB  # green quality panel
    quality_bad: RGB  # red quality panel
    loop_qrs: RGB  # blue QRS loop (main VCG view)
    loop_t: RGB  # red T loop
    # The two dots the VCG loop always draws (plot_vcg_gui.m:81-82). MATLAB gives them
    # opposite face/edge colors, so each is the other's inverse: QRS-End is a yellow dot
    # with a black rim, Origin a black dot with a yellow rim.
    loop_qrs_end: RGB  # yellow face of the QRS-End dot (its edge = loop_origin)
    loop_origin: RGB  # black face of the origin dot (its edge = loop_qrs_end)
    # VCG-loop overlay signifiers (plot_vcg_gui.m). Theme-invariant, like the loops.
    loop_prop_start: RGB  # green fill of the Propagation start-QRS dots
    loop_vector_svg: RGB  # green Peak/Area SVG vectors ([0 0.7 0], not metric_svg)
    # Full VCG figure (full_vcg_button_Callback): a plain MATLAB figure, so its
    # scatter3+line take the default axes ColorOrder — scatter uses row 1 and advances
    # the index, so the line lands on row 2. Theme-invariant (plain default figure).
    full_vcg_marker: RGB  # blue filled scatter dots (ColorOrder row 1)
    full_vcg_line: RGB  # orange connecting line (ColorOrder row 2)
    loop_main: RGB  # black primary loop (morphology figure)
    loop_secondary: RGB  # gray secondary loop
    loop_projected: RGB  # red projected loop
    plane: RGB  # green best-fit plane
    eigen_v1: RGB  # red basis vector
    eigen_v2: RGB  # green basis vector
    eigen_v3: RGB  # blue basis vector
    annotation: RGB  # magenta NNet/annotation brackets
    # -- center-panel metric-label text colors (braveheart_gui.fig ForegroundColor).
    # QRS-blue reuses `blue_text` (the only color darkmode.m lightens); these three are
    # theme-invariant, matching darkmode.m leaving non-blue colored text unchanged.
    metric_t: RGB  # red — T-loop metric & T-speed labels
    metric_qrst: RGB  # orange — combined QRS-T dihedral angle
    metric_tmd: RGB  # green — T-Wave-SVD labels (TMD / TWR)
    metric_svg: RGB  # dark green — VCG-Calculations SVG-vector labels
    metric_sai: RGB  # magenta — VCG-Calculations SAI QRST / SAI vm labels


# Shared, theme-invariant signifiers (hardcoded in MATLAB regardless of mode).
_SHARED = dict(
    rpeak_marker=(1.0, 0.0, 1.0),  # 'm'
    selected_beat=(0.0, 1.0, 0.0),  # 'g'
    rpeak_line=(0.0, 0.7, 0.0),  # [0 0.7 0]
    fiducial_rpk=(0.0, 0.7, 0.0),  # [0 0.7 0] green R fiducial (Selected-Beat Viewer)
    fiducial_toff=(1.0, 0.0, 0.0),  # 'r' red Toff fiducial
    quality_good=(0.3922, 0.8314, 0.0745),  # update_gui_quality.m
    quality_bad=(1.0, 0.0, 0.0),
    loop_qrs=(0.0, 0.0, 1.0),
    loop_t=(1.0, 0.0, 0.0),
    loop_qrs_end=(1.0, 1.0, 0.0),  # 'y'
    loop_origin=(0.0, 0.0, 0.0),  # 'k'
    loop_prop_start=(0.0, 1.0, 0.0),  # 'g' — propagation start-QRS dots
    loop_vector_svg=(0.0, 0.7, 0.0),  # [0 0.7 0] — SVG peak/area vectors
    # R2026a default axes ColorOrder rows 1/2 (verified in MATLAB); the Full VCG figure
    # renders markers on row 1 (blue) and, index advanced, the line on row 2 (orange).
    full_vcg_marker=(0.066, 0.443, 0.745),  # blue
    full_vcg_line=(0.866, 0.329, 0.0),  # orange
    loop_main=(0.0, 0.0, 0.0),  # 'k'
    loop_secondary=(0.6, 0.6, 0.6),
    loop_projected=(1.0, 0.0, 0.0),  # 'r'
    plane=(0.0, 1.0, 0.0),  # 'g'
    eigen_v1=(1.0, 0.0, 0.0),
    eigen_v2=(0.0, 1.0, 0.0),
    eigen_v3=(0.0, 0.0, 1.0),
    annotation=(1.0, 0.0, 1.0),  # 'm'
    # MATLAB-parity: braveheart_gui.fig static ForegroundColor on the metric labels.
    metric_t=(1.0, 0.0, 0.0),  # red
    metric_qrst=(1.0, 0.4118, 0.1608),  # orange
    metric_tmd=(0.0, 0.6, 0.0),  # green
    # MATLAB-parity: tab2 (VCG Calculations) ForegroundColor triplets — the dark
    # green (uipanel25 SVG vector) and magenta (uipanel18 SAI QRST/vm) differ from
    # the tab5 greens/oranges above, so they get their own fields.
    metric_svg=(0.0, 0.549, 0.0),  # dark green
    metric_sai=(1.0, 0.0, 1.0),  # magenta
)

LIGHT_PALETTE = Palette(
    xyz_ecg=(0.0, 0.45, 0.74),
    vm_ecg=(1.0, 0.0, 0.0),
    vert_lines=(0.0, 0.0, 0.0),
    blue_text=(0.0, 0.0, 1.0),
    fig_bg=(1.0, 1.0, 1.0),
    pvc_marker=(0.0, 0.5, 0.0),
    outlier_marker=(0.25, 0.25, 0.25),
    **_SHARED,
)

DARK_PALETTE = Palette(
    xyz_ecg=(1.0, 0.89, 0.0),
    vm_ecg=(1.0, 0.0, 0.0),
    vert_lines=(1.0, 1.0, 1.0),
    blue_text=(0.18, 0.56, 1.0),
    fig_bg=(0.2, 0.2, 0.2),
    pvc_marker=(0.9, 0.9, 0.9),
    outlier_marker=(0.0, 0.91, 1.0),
    **_SHARED,
)


def palette_for(theme: Theme) -> Palette:
    """Return the plot :class:`Palette` for ``theme``."""
    return DARK_PALETTE if theme is Theme.DARK else LIGHT_PALETTE


#: Base point size for the compact chrome — MATLAB GUIDE packs controls tighter
#: than Qt's airy Fusion defaults, so the faithful port would otherwise run ~1/4
#: larger than the original window.
COMPACT_FONT_PT = 9

#: "Tiny" caption/label text (titled-panel captions, group titles, Signal-Data
#: readouts, Pacing box) — recedes below the base so the dense areas pack tighter.
TINY_FONT_PT = 8

#: "Small" text, one step below tiny, for the most incidental labels (the median
#: panel's ``X-Corr:`` readout).
SMALL_FONT_PT = 7

#: Trace-row lead names (``X``/``Y``/``Z``/``VM``) — a step above base so the lead
#: identity reads at a glance above its tiny ``mV`` unit.
LEAD_LABEL_FONT_PT = 14

#: Padding trims + the group-box title-band reclaim — the biggest density lever.
#: Fusion reserves ~1.2 em above every ``QGroupBox``'s content for its title;
#: pulling the title into a 0.7 em top margin reclaims that at a readable font.
#: We restyle only the title geometry (margin + subcontrol position), NOT the
#: border or checkbox indicator, so Fusion still paints the native frame/glyphs.
#: Combo padding must stay >=5 px: styling a combo switches it to the CSS box
#: model (narrower than native Fusion), and <5 px clips values like "sym10".
_COMPACT_QSS = """
QPushButton { padding: 2px 6px; }
QComboBox { padding: 0px 5px; }
QLineEdit { padding: 0px 3px; }
QCheckBox { spacing: 3px; }
QGroupBox { margin-top: 0.7em; padding-top: 2px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left;
                   left: 7px; padding: 0 2px; }
"""


def apply_compact_chrome(app: QApplication) -> None:
    """Shrink the app font + control padding to MATLAB-like compactness.

    Centralized on purpose: this is the single lever for the whole window's
    density. To revert to Qt's airy defaults, simply don't call it.
    """
    font = app.font()
    font.setPointSize(COMPACT_FONT_PT)
    app.setFont(font)
    app.setStyleSheet(_COMPACT_QSS)


def system_theme(app: QApplication) -> Theme:
    """The OS color scheme at startup; :attr:`Theme.LIGHT` when unknown.

    Must be read **before** :func:`apply_theme` pins the scheme — once pinned,
    ``colorScheme()`` echoes the pinned value rather than the desktop's. Offscreen
    (tests) reports ``Unknown`` → LIGHT, preserving the default launch behaviour.
    """
    from PySide6.QtCore import Qt

    sh = app.styleHints()
    if hasattr(sh, "colorScheme") and sh.colorScheme() == Qt.ColorScheme.Dark:
        return Theme.DARK
    return Theme.LIGHT


def apply_theme(app: QApplication, theme: Theme) -> None:
    """Apply the chrome theme: pin Qt's color scheme, set the palette, re-polish.

    Two load-bearing steps beyond the ``setPalette``:

    - **Pin the scheme first** (``QStyleHints.setColorScheme``): on a dark desktop
      Qt seeds the default palette from the OS scheme, so a plain light palette
      would resolve against dark colors and light mode renders dark. Pinning must
      precede :func:`qt_palette`, whose light branch reads the pinned scheme.
    - **Re-polish the stylesheet:** Qt's stylesheet style caches the palette per
      widget, so a bare ``setPalette`` only repaints the top-level window (the
      "toggle barely changes anything" symptom). Re-applying the stylesheet forces
      a re-polish; it is a no-op before the stylesheet is installed.

    The only place chrome theming is applied; call from the entry point and on
    every toggle.
    """
    from PySide6.QtCore import Qt

    scheme = Qt.ColorScheme.Light if theme is Theme.LIGHT else Qt.ColorScheme.Dark
    sh = app.styleHints()
    if hasattr(sh, "setColorScheme"):  # Qt >= 6.8
        sh.setColorScheme(scheme)
    app.setPalette(qt_palette(theme))
    stylesheet = app.styleSheet()
    if stylesheet:
        app.setStyleSheet(stylesheet)  # re-polish children against the new palette


def qt_palette(theme: Theme) -> QPalette:
    """Build the Qt chrome :class:`~PySide6.QtGui.QPalette` for ``theme``.

    **Apply via :func:`apply_theme`, not directly** — the light branch returns
    Fusion's standard palette, which honors the color scheme :func:`apply_theme`
    pins to Light first. Dark mode returns a palette approximating MATLAB's dark
    struct (``bg 0.15`` / ``text 0.85`` / ``bgfigcolor 0.2``). Chrome only — plot
    content is themed via :func:`palette_for`.
    """
    from PySide6.QtGui import QColor, QPalette

    if theme is Theme.LIGHT:
        from PySide6.QtWidgets import QStyleFactory

        # Fusion's standard palette resolves light once apply_theme has pinned the
        # scheme — a concrete palette, so it never adopts the desktop's dark colors.
        return QStyleFactory.create("Fusion").standardPalette()

    p = QPalette()
    bg = QColor.fromRgbF(0.15, 0.15, 0.15)  # MATLAB dark bgcolor
    base = QColor.fromRgbF(0.2, 0.2, 0.2)  # MATLAB dark bgfigcolor (inputs)
    alt = QColor.fromRgbF(0.26, 0.26, 0.26)
    txt = QColor.fromRgbF(0.85, 0.85, 0.85)  # MATLAB dark txtcolor
    disabled = QColor.fromRgbF(0.5, 0.5, 0.5)
    accent = QColor.fromRgbF(0.18, 0.56, 1.0)  # MATLAB dark bluetxtcolor

    p.setColor(QPalette.ColorRole.Window, bg)
    p.setColor(QPalette.ColorRole.WindowText, txt)
    p.setColor(QPalette.ColorRole.Base, base)
    p.setColor(QPalette.ColorRole.AlternateBase, alt)
    p.setColor(QPalette.ColorRole.ToolTipBase, base)
    p.setColor(QPalette.ColorRole.ToolTipText, txt)
    p.setColor(QPalette.ColorRole.Text, txt)
    p.setColor(QPalette.ColorRole.Button, bg)
    p.setColor(QPalette.ColorRole.ButtonText, txt)
    p.setColor(QPalette.ColorRole.BrightText, QColor.fromRgbF(1.0, 0.0, 0.0))
    p.setColor(QPalette.ColorRole.Link, accent)
    p.setColor(QPalette.ColorRole.Highlight, accent)
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(0, 0, 0))
    p.setColor(QPalette.ColorRole.PlaceholderText, disabled)

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        p.setColor(QPalette.ColorGroup.Disabled, role, disabled)

    return p


__all__ = [
    "RGB",
    "Theme",
    "Palette",
    "LIGHT_PALETTE",
    "DARK_PALETTE",
    "palette_for",
    "qt_palette",
    "apply_theme",
    "system_theme",
    "apply_compact_chrome",
]
