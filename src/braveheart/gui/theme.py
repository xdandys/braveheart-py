"""Light/dark theming for the GUI.

The MATLAB GUI keeps a single ``colors`` struct (``original/check_darkmode.m``)
and re-applies it to *every* widget with a 400-line ``findobj`` loop
(``original/darkmode.m``) on each toggle. That per-widget walk is a MATLAB-GUIDE
artifact — the same class as ``changeGUIfont.m`` — and Qt makes it unnecessary:
window chrome (backgrounds, text, buttons, inputs) is handled natively by a
:class:`~PySide6.QtGui.QPalette` swap on the ``QApplication`` under the Fusion
style, so we do **not** port ``darkmode.m``/``check_darkmode.m``.

What Qt's palette *cannot* reach is the content drawn inside matplotlib /
pyqtgraph canvases — the ECG trace colors, fiducial lines, PVC/outlier markers,
VCG-loop colors, etc. Those are load-bearing visual signifiers that must map 1:1
onto the MATLAB screenshots, so we port exactly those RGB values here into
:class:`Palette`, keyed by theme, with semantic names. The plot widgets query the
active ``Palette`` (e.g. ``palette.rpeak_marker``) rather than hardcoding colors.

# MATLAB-parity: the RGB values below are transcribed from
# ``original/check_darkmode.m:33-54`` (``*_colors`` structs) plus the colors that
# MATLAB hardcodes at individual plot sites — magenta R-peak stars
# (``show_fiducialpts_gui.m``, ``display_leads.m``), the green selected-beat star
# and green R-peak dashed line (``braveheart_gui.m``), the green/red quality
# panels (``update_gui_quality.m``), and the VCG-loop / best-fit-plane / eigen-axis
# colors (``vcg_loop_fig_GUI.m``). Values are RGB floats in 0..1 (matplotlib /
# pyqtgraph convention), matching MATLAB's 0..1 triplets.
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
    quality_good: RGB  # green quality panel
    quality_bad: RGB  # red quality panel
    loop_qrs: RGB  # blue QRS loop (main VCG view)
    loop_t: RGB  # red T loop
    loop_main: RGB  # black primary loop (morphology figure)
    loop_secondary: RGB  # gray secondary loop
    loop_projected: RGB  # red projected loop
    plane: RGB  # green best-fit plane
    eigen_v1: RGB  # red basis vector
    eigen_v2: RGB  # green basis vector
    eigen_v3: RGB  # blue basis vector
    annotation: RGB  # magenta NNet/annotation brackets


# Shared, theme-invariant signifiers (hardcoded in MATLAB regardless of mode).
_SHARED = dict(
    rpeak_marker=(1.0, 0.0, 1.0),  # 'm'
    selected_beat=(0.0, 1.0, 0.0),  # 'g'
    rpeak_line=(0.0, 0.7, 0.0),  # [0 0.7 0]
    quality_good=(0.3922, 0.8314, 0.0745),  # update_gui_quality.m
    quality_bad=(1.0, 0.0, 0.0),
    loop_qrs=(0.0, 0.0, 1.0),
    loop_t=(1.0, 0.0, 0.0),
    loop_main=(0.0, 0.0, 0.0),  # 'k'
    loop_secondary=(0.6, 0.6, 0.6),
    loop_projected=(1.0, 0.0, 0.0),  # 'r'
    plane=(0.0, 1.0, 0.0),  # 'g'
    eigen_v1=(1.0, 0.0, 0.0),
    eigen_v2=(0.0, 1.0, 0.0),
    eigen_v3=(0.0, 0.0, 1.0),
    annotation=(1.0, 0.0, 1.0),  # 'm'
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


#: Base point size for the compact chrome. MATLAB GUIDE packs its controls much
#: tighter than Qt's airy Fusion defaults (9 pt + generous widget padding), so the
#: faithful-structure port would otherwise be ~1/4 larger than the original window.
COMPACT_FONT_PT = 9

#: Point size for the "tiny" caption/label text — the small titled-panel captions,
#: dropdown-group titles, the Signal-Data readouts and the Pacing box. Notably
#: smaller than the base so the dense secondary labels recede and the top control
#: area packs closer to the MATLAB original's height. Tunable in the eye-test.
TINY_FONT_PT = 8

#: Point size for the "small" text — one step below tiny, for the most incidental
#: labels (the median panel's ``X-Corr:`` readout) that should recede furthest.
SMALL_FONT_PT = 7

#: Point size for the trace-row lead names (``X``/``Y``/``Z``/``VM``) down the left
#: edge of the rhythm & median panels — bumped a step *above* the base so the lead
#: identity reads at a glance, above its tiny ``mV`` unit. Tunable in the eye-test.
LEAD_LABEL_FONT_PT = 14

#: Padding trims + the group-box title-band reclaim — the single biggest density
#: lever. Fusion reserves ~1.2 em *above* every ``QGroupBox``'s content for its
#: title; with ~13 boxes that overhead alone was ~56 px of window height, and it
#: (not the font) is what made the faithful-structure port oversized. Pulling the
#: title into a 0.7 em top margin reclaims that space at a *readable* 9 pt font,
#: instead of the earlier workaround of shrinking the font to fit. We restyle only
#: the group-box *title geometry* (margin + subcontrol position) — NOT its border
#: or the checkbox indicator — so Fusion still paints the native frame and check
#: glyphs. Combo horizontal padding must stay >=5 px: styling a combo switches it
#: to the CSS box model, which reserves less width than native Fusion, so <5 px
#: clips 2-digit / long values like "10"/"sym10".
_COMPACT_QSS = """
QPushButton { padding: 4px 8px; }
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

    Lets the app launch matching the desktop (a dark desktop opens dark), with the
    manual toggle still free to override afterwards. Must be read **before**
    :func:`apply_theme` pins the scheme — once pinned, ``colorScheme()`` echoes the
    pinned value rather than the desktop's. Offscreen (tests) has no platform theme
    and reports ``Unknown`` → LIGHT, preserving the default launch behaviour.
    """
    from PySide6.QtCore import Qt

    sh = app.styleHints()
    if hasattr(sh, "colorScheme") and sh.colorScheme() == Qt.ColorScheme.Dark:
        return Theme.DARK
    return Theme.LIGHT


def apply_theme(app: QApplication, theme: Theme) -> None:
    """Apply the chrome theme: pin Qt's color scheme, set the palette, re-polish.

    Pinning the scheme via ``QStyleHints.setColorScheme`` is load-bearing: on a
    Linux desktop with a system-wide dark theme, Qt seeds the *default* palette
    from the OS scheme, so a plain (empty) light palette resolves against those
    dark colors and light mode renders dark. Pinning makes Qt treat the app as
    genuinely light/dark regardless of the desktop setting — and it must happen
    before :func:`qt_palette`, whose light branch reads the pinned scheme to derive
    Fusion's light palette. This is the only place chrome theming is applied; call
    it from the entry point and on every toggle.

    The final re-polish is the second half of the fix. :func:`apply_compact_chrome`
    installs an application-wide stylesheet, and Qt's stylesheet style *caches* the
    palette it resolves per widget. A runtime ``setPalette`` then repaints only the
    top-level window and leaves every child widget on the old theme (the "toggle
    barely changes anything" symptom). Re-applying the same stylesheet forces Qt to
    re-polish all widgets against the new palette. It is a no-op before the
    stylesheet is installed (e.g. the entry-point's first call).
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
    Fusion's standard palette, which honors the *pinned* color scheme, and
    :func:`apply_theme` pins it to Light first. (A bare ``QPalette()`` here would
    instead inherit the application's current default palette, which on a dark
    desktop is the OS dark palette — the exact bug this replaces.) Dark mode
    returns a palette whose backgrounds/text approximate MATLAB's dark struct
    (``bg 0.15`` / ``text 0.85`` / ``bgfigcolor 0.2``). This is chrome only — plot
    content is themed via :func:`palette_for`.
    """
    from PySide6.QtGui import QColor, QPalette

    if theme is Theme.LIGHT:
        from PySide6.QtWidgets import QStyleFactory

        # Fusion's standard palette resolves light once apply_theme has pinned the
        # scheme to Light — an explicit, concrete palette rather than an inheriting
        # empty one, so it never adopts the desktop's dark colors.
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
