"""A1: the plot palette and Qt chrome palette."""

from __future__ import annotations

import dataclasses

from braveheart.gui.theme import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    Palette,
    Theme,
    apply_theme,
    palette_for,
    system_theme,
)


def _all_rgb_valid(p: Palette) -> None:
    for f in dataclasses.fields(p):
        rgb = getattr(p, f.name)
        assert isinstance(rgb, tuple) and len(rgb) == 3, f.name
        assert all(isinstance(c, float) and 0.0 <= c <= 1.0 for c in rgb), f.name


def test_both_palettes_fully_populated() -> None:
    _all_rgb_valid(LIGHT_PALETTE)
    _all_rgb_valid(DARK_PALETTE)


def test_palette_for_maps_theme() -> None:
    assert palette_for(Theme.LIGHT) is LIGHT_PALETTE
    assert palette_for(Theme.DARK) is DARK_PALETTE


def test_palettes_differ_where_matlab_differs() -> None:
    # xyz_ecg is blue in light, yellow in dark (check_darkmode.m).
    assert LIGHT_PALETTE.xyz_ecg == (0.0, 0.45, 0.74)
    assert DARK_PALETTE.xyz_ecg == (1.0, 0.89, 0.0)
    # Shared signifiers are theme-invariant (hardcoded in MATLAB).
    assert LIGHT_PALETTE.rpeak_marker == DARK_PALETTE.rpeak_marker == (1.0, 0.0, 1.0)
    # Selected-Beat Viewer fiducial colors (A3a): green Rpeak + red Toff, invariant.
    assert LIGHT_PALETTE.fiducial_rpk == DARK_PALETTE.fiducial_rpk == (0.0, 0.7, 0.0)
    assert LIGHT_PALETTE.fiducial_toff == DARK_PALETTE.fiducial_toff == (1.0, 0.0, 0.0)


def test_theme_toggled() -> None:
    assert Theme.LIGHT.toggled() is Theme.DARK
    assert Theme.DARK.toggled() is Theme.LIGHT


def test_apply_theme_light_differs_from_dark(qapp: object) -> None:
    """Driven through ``apply_theme`` (the real path): light is light, dark is dark."""
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

    assert isinstance(qapp, QApplication)
    role = QPalette.ColorRole.Window

    apply_theme(qapp, Theme.LIGHT)
    light = qapp.palette().color(role)
    apply_theme(qapp, Theme.DARK)
    dark = qapp.palette().color(role)

    assert light != dark
    assert light.lightnessF() > 0.7  # genuinely light
    assert dark.lightnessF() < 0.3  # genuinely dark (~MATLAB 0.15)


def test_light_theme_stays_light_when_desktop_is_dark(qapp: object) -> None:
    """Regression: light mode must not inherit a system-dark default palette.

    Reproduces the desktop bug offscreen — a bare ``QPalette()`` copies whatever
    palette the app currently holds, so seeding a dark one mimics a system-dark
    desktop seeding the default. The fix makes ``apply_theme(LIGHT)`` build an
    explicit Fusion light palette that ignores that seed.
    """
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

    from braveheart.gui.theme import qt_palette

    assert isinstance(qapp, QApplication)
    role = QPalette.ColorRole.Window

    # Simulate a system-dark desktop seeding the default palette.
    qapp.setPalette(qt_palette(Theme.DARK))
    apply_theme(qapp, Theme.LIGHT)
    assert qapp.palette().color(role).lightnessF() > 0.7  # light, not the dark seed

    # And DARK really goes dark.
    apply_theme(qapp, Theme.DARK)
    assert qapp.palette().color(role).lightnessF() < 0.3


def test_theme_change_propagates_to_children_under_stylesheet(qapp: object) -> None:
    """Regression: a runtime theme swap must reach child widgets even with an
    app-wide stylesheet active (``apply_compact_chrome``).

    Qt's stylesheet style caches each widget's resolved palette, so without the
    re-polish in ``apply_theme`` a runtime ``setPalette`` repaints only the
    top-level window and children keep the old theme (the "toggle barely changes
    anything" symptom). Asserting the child's *effective* palette follows the theme
    fails on the un-re-polished path and passes with the fix.
    """
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication, QLineEdit, QVBoxLayout, QWidget

    assert isinstance(qapp, QApplication)
    saved_ss = qapp.styleSheet()
    try:
        qapp.setStyleSheet("QLineEdit { padding: 0px 3px; }")  # like compact chrome
        edit = QLineEdit()
        holder = QWidget()
        QVBoxLayout(holder).addWidget(edit)
        holder.show()

        base = QPalette.ColorRole.Base
        apply_theme(qapp, Theme.DARK)
        qapp.processEvents()
        assert edit.palette().color(base).lightnessF() < 0.3  # child went dark

        apply_theme(qapp, Theme.LIGHT)
        qapp.processEvents()
        assert edit.palette().color(base).lightnessF() > 0.9  # child went light
        holder.close()
    finally:
        qapp.setStyleSheet(saved_ss)


def test_system_theme_maps_color_scheme() -> None:
    """``system_theme`` follows the OS scheme; only Dark → DARK, else LIGHT.

    Driven with a fake app because the offscreen platform used in CI ignores
    ``setColorScheme`` (``colorScheme()`` stays ``Unknown``), so the mapping is
    tested directly. The real-desktop read of ``colorScheme()`` is verified live.
    """
    from PySide6.QtCore import Qt

    class _FakeHints:
        def __init__(self, scheme: object) -> None:
            self._scheme = scheme

        def colorScheme(self) -> object:
            return self._scheme

    class _FakeApp:
        def __init__(self, scheme: object) -> None:
            self._hints = _FakeHints(scheme)

        def styleHints(self) -> _FakeHints:
            return self._hints

    assert system_theme(_FakeApp(Qt.ColorScheme.Dark)) is Theme.DARK  # type: ignore[arg-type]
    assert system_theme(_FakeApp(Qt.ColorScheme.Light)) is Theme.LIGHT  # type: ignore[arg-type]
    assert system_theme(_FakeApp(Qt.ColorScheme.Unknown)) is Theme.LIGHT  # type: ignore[arg-type]
