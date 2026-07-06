"""A1: the main-window shell renders and the theme toggle works end-to-end."""

from __future__ import annotations

from braveheart.gui.main_window import MainWindow
from braveheart.gui.theme import Theme


def test_title_shows_version(qapp: object) -> None:
    w = MainWindow()
    assert "1.8.1" in w.windowTitle()
    assert not w.windowIcon().isNull()


def test_theme_button_reflects_and_drives_state(qapp: object) -> None:
    w = MainWindow()
    # Launches light; button offers the other mode.
    assert w.controller.state.theme is Theme.LIGHT
    assert w._theme_button.text() == "Dark Mode"

    w._theme_button.click()
    assert w.controller.state.theme is Theme.DARK
    assert w._theme_button.text() == "Light Mode"


def test_window_renders_offscreen(qapp: object) -> None:
    w = MainWindow()
    w.resize(1600, 1000)
    pix = w.grab()  # renders the whole window to a pixmap without error
    assert not pix.isNull()
    assert pix.width() > 0 and pix.height() > 0


def test_sections_1_to_4_present(qapp: object) -> None:
    # A2 assembles the four left/center Section panels.
    w = MainWindow()
    assert w.load_panel.title() == "Initialize/Load ECG"
    # Title stores "&&" (Qt mnemonic escape) but renders a single "&".
    assert w.annotation_panel.title() == "Fiducial Point Detection && Annotation"
    assert w.rhythm_panel.title() == "X-, Y-, Z-, Vector Magnitude Leads"
    assert w.median_panel.title() == "Median Beats"


def test_window_renders_offscreen_both_themes(qapp: object) -> None:
    w = MainWindow()
    w.resize(1600, 1000)
    assert not w.grab().isNull()
    w._theme_button.click()  # flip to dark
    assert not w.grab().isNull()
