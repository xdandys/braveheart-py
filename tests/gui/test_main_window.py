"""A1: the main-window shell renders and the theme toggle works end-to-end."""

from __future__ import annotations

from braveheart.gui.main_window import _FIXED_WINDOW_SIZE, MainWindow
from braveheart.gui.theme import Theme


def test_title_shows_version(qapp: object) -> None:
    w = MainWindow()
    assert "1.8.2" in w.windowTitle()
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


def test_sections_7_to_9_present(qapp: object) -> None:
    # A3a assembles the right-column Section panels (7-9); Section 10 is dropped.
    w = MainWindow()
    assert w.figure_bar.title() == "View/Save ECGs && Figures"
    assert w.beat_editor.title() == "Annotated Beats"
    # RemovalPanel is an untitled container of the two removal group boxes.
    assert w.removal_panel.remove_outliers_button.text() == "Remove\nOutliers"
    assert w.removal_panel.remove_pvcs_button.text() == "Remove PVCs"


def test_sections_5_to_6_present(qapp: object) -> None:
    # A3b-1 assembles the center selector (Section 5) + swappable stack (Section 6).
    w = MainWindow()
    assert w.display_selector.buttons["Vectorcardiogram"].text() == "Vectorcardiogram"
    assert w.info_stack.count() == 5
    # The selector drives the stack: choosing a page switches the center panel.
    assert w.info_stack.currentWidget() is w.info_stack.vcg_page  # default tab1
    w.display_selector.buttons["VCG Morphology"].click()  # tab5
    assert w.info_stack.currentWidget() is w.info_stack.morphology_page


def test_window_is_fixed_size(qapp: object) -> None:
    # The window is pinned non-resizable at the MATLAB-like budget (min == max).
    w = MainWindow()
    assert w.minimumSize() == w.maximumSize() == _FIXED_WINDOW_SIZE
    w.resize(2500, 1400)  # a resize request must be refused
    assert w.size() == _FIXED_WINDOW_SIZE


def test_layout_fits_the_fixed_budget(qapp: object) -> None:
    # Dev-time guard rail: the layout's honest content minimum must fit inside the
    # fixed window budget, so no A3+ layout change can silently outgrow a FullHD
    # screen (or clip controls). If this fails, shrink the layout or, if the growth
    # is intentional, raise _FIXED_WINDOW_SIZE in main_window.py.
    w = MainWindow()
    required = w.centralWidget().minimumSizeHint()
    assert required.width() <= _FIXED_WINDOW_SIZE.width(), (
        f"layout needs {required.width()}px wide > budget "
        f"{_FIXED_WINDOW_SIZE.width()}px"
    )
    assert required.height() <= _FIXED_WINDOW_SIZE.height(), (
        f"layout needs {required.height()}px tall > budget "
        f"{_FIXED_WINDOW_SIZE.height()}px"
    )


def test_window_renders_offscreen_both_themes(qapp: object) -> None:
    w = MainWindow()
    w.resize(1600, 1000)
    assert not w.grab().isNull()
    w._theme_button.click()  # flip to dark
    assert not w.grab().isNull()
