"""A1: the plot palette and Qt chrome palette."""

from __future__ import annotations

import dataclasses

from braveheart.gui.theme import (
    DARK_PALETTE,
    LIGHT_PALETTE,
    Palette,
    Theme,
    palette_for,
    qt_palette,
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


def test_theme_toggled() -> None:
    assert Theme.LIGHT.toggled() is Theme.DARK
    assert Theme.DARK.toggled() is Theme.LIGHT


def test_qt_palette_light_differs_from_dark(qapp: object) -> None:
    from PySide6.QtGui import QPalette

    light = qt_palette(Theme.LIGHT)
    dark = qt_palette(Theme.DARK)
    role = QPalette.ColorRole.Window
    assert light.color(role) != dark.color(role)
    # Dark window is genuinely dark (~MATLAB 0.15).
    assert dark.color(role).lightnessF() < 0.3
