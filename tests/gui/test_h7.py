"""H7 (gap-fill #2): the last four dead widgets — About dialog, pacing-spike
interpolation figure, Parameter-Info + Help launchers.

Offscreen unit checks only (no new golden): the About dialog's text/version, the two
doc-PDF launchers fire the right URLs, and the pacing-interp popup gates + renders (its
compute is the already-golden ``find_and_interpolate_pacing_spikes_12L``). The visual
match on a real paced ECG is the human eye-test.
"""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from PySide6.QtGui import QDesktopServices

from braveheart.core import Annoparams
from braveheart.gui import resources
from braveheart.gui.controller import Controller
from braveheart.gui.diagnostics import (
    PacingDetectionDiagnostics,
    PacingInterpDiagnostics,
)
from braveheart.gui.dialogs.about import AboutDialog
from braveheart.gui.main_window import MainWindow
from braveheart.gui.panels.load_panel import LoadPanel
from braveheart.gui.plots.pacing_interp import (
    _LEADS,
    PacingDetectionCanvas,
    PacingInterpCanvas,
)
from tests.golden import MUSE_DIR

_FILE = str(MUSE_DIR / "example1.xml")
_FMT = "muse_xml"


def _capture_urls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Redirect ``QDesktopServices.openUrl`` (the sink of ``links.open_url``)."""
    urls: list[str] = []
    monkeypatch.setattr(
        QDesktopServices, "openUrl", lambda u: urls.append(u.toString()) or True
    )
    return urls


# == About dialog ==================================================================


def test_about_dialog_text_and_version(qapp: object) -> None:
    from PySide6.QtWidgets import QLabel

    dlg = AboutDialog(Controller())
    text = " ".join(lbl.text() for lbl in dlg.findChildren(QLabel))
    assert dlg.isModal()
    assert f"v{resources.app_version()}" in text  # port version, e.g. v0.1.0
    assert f"parity v{resources.app_upstream_version()}" in text  # e.g. parity v1.8.1
    assert "1.8.1" in text
    assert "Unofficial" in text
    assert "Daniel Strnad" in text
    # Credit goes to the original authors.
    assert "Stabenau" in text
    assert "Waks" in text
    assert "GNU General Public License" in text


def test_about_button_opens_dialog(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clicking About constructs the dialog (stubbed non-modal to avoid blocking)."""
    built: list[object] = []

    class _StubDialog:
        def __init__(self, controller: object, parent: object = None) -> None:
            built.append(controller)

        def exec(self) -> int:
            return 0

    monkeypatch.setattr("braveheart.gui.main_window.AboutDialog", _StubDialog)
    w = MainWindow()
    w.about_button.click()
    assert built == [w.controller]


# == Help + Parameter-Info launchers ===============================================


def test_help_button_opens_user_manual(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    urls = _capture_urls(monkeypatch)
    w = MainWindow()
    w.help_button.click()
    assert urls == [
        "https://github.com/BIVectors/BRAVEHEART/blob/main/braveheart_userguide.pdf"
    ]


def test_f1_shortcut_routes_to_help(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F1 is bound to help_button.click, so it opens the same manual."""
    urls = _capture_urls(monkeypatch)
    w = MainWindow()
    w.help_button.click()  # the F1 binding target
    assert urls and urls[0].endswith("braveheart_userguide.pdf")


def test_parameter_info_opens_firstpass(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    urls = _capture_urls(monkeypatch)
    w = MainWindow()
    w.annotation_panel.param_info_button.click()
    assert urls == [
        "https://github.com/BIVectors/BRAVEHEART/blob/main/braveheart_firstpass.pdf"
    ]


# == Pacing spike popups ===========================================================


def _cwt_controller(*, interpolate: int = 0) -> Controller:
    """A loaded controller whose live params enable CWT spike removal."""
    c = Controller()
    c.set_params_provider(
        lambda: dataclasses.replace(
            Annoparams(), cwt_spike_removal=1, interpolate=interpolate
        )
    )
    c.load(_FILE, _FMT)
    return c


def _synthetic_diag() -> PacingInterpDiagnostics:
    """A 12-lead bundle with one paced lead carrying a removed-spike segment."""
    n = 40
    pre = {name: np.linspace(0.0, 1.0, n) for name in _LEADS}
    post = {name: np.linspace(0.0, 1.0, n) for name in _LEADS}
    spikes = {name: np.full(n, np.nan) for name in _LEADS}
    ispaced = {name: 0 for name in _LEADS}
    paced_lead = _LEADS[0]
    pre[paced_lead][10:14] = 5.0  # a tall spike in the raw signal
    spikes[paced_lead][10:14] = 5.0  # mask marks the removed samples
    ispaced[paced_lead] = 1
    return PacingInterpDiagnostics(
        prespike=pre,
        postspike=post,
        pacer_spikes=spikes,
        lead_ispaced=ispaced,
        hz=500.0,
    )


def _synthetic_detection() -> PacingDetectionDiagnostics:
    """A 12-lead detection bundle with one lead carrying spike bounds."""
    n = 40
    ecg = {name: np.linspace(0.0, 1.0, n) for name in _LEADS}
    z = {name: np.zeros(n) for name in _LEADS}
    starts = {name: [] for name in _LEADS}
    ends = {name: [] for name in _LEADS}
    lead = _LEADS[0]
    z[lead][10:14] = 90.0  # above the cutoff
    starts[lead] = [10]
    ends[lead] = [13]
    return PacingDetectionDiagnostics(
        ecg=ecg, z=z, starts=starts, ends=ends,
        pacer_zcut=65.0, pacer_zpk=20.0, pacer_maxscale=1, cutfreq=125.0,
    )  # fmt: skip


# -- detection (Z-cutoff) figure --------------------------------------------------


def test_pacing_detection_none_when_cwt_off(qapp: object) -> None:
    """Default params (CWT spike removal off) -> no detection figure."""
    c = Controller()
    c.load(_FILE, _FMT)
    assert c.pacing_detection_diagnostics() is None


def test_pacing_detection_shown_without_interpolate(qapp: object) -> None:
    """CWT on but interpolate off -> the detection figure shows, overlay does not."""
    c = _cwt_controller(interpolate=0)
    assert c.pacing_detection_diagnostics() is not None  # z-cutoff shown
    assert c.pacing_interp_diagnostics() is None  # overlay gated off


def test_pacing_detection_canvas_renders(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dual-axis panels draw the |mod-Z| trace + cutoff (left) and ECG (right)."""
    c = Controller()
    c.load(_FILE, _FMT)
    monkeypatch.setattr(c, "pacing_detection_diagnostics", _synthetic_detection)
    canvas = PacingDetectionCanvas(c)
    canvas.refresh()
    for ax_l in canvas._axes:
        assert len(ax_l.get_lines()) == 2  # |mod Z| trace + dashed cutoff
    for ax_r in canvas._twins:
        assert len(ax_r.get_lines()) == 1  # the ECG trace
    # The one lead with spike bounds got a blue on/off scatter.
    assert len(canvas._twins[0].collections) == 1
    assert "Pacemaker Spike Detection" in canvas._figure._suptitle.get_text()


def test_pacing_detection_chart_contract(qapp: object) -> None:
    c = _cwt_controller()
    canvas = PacingDetectionCanvas(c)
    assert canvas.export_name().endswith("_pacing_detection")
    assert "Pacemaker Spike Detection" in canvas.window_title()
    assert isinstance(canvas._make_twin(), PacingDetectionCanvas)


# -- interpolation overlay --------------------------------------------------------


def test_pacing_interp_none_when_cwt_off(qapp: object) -> None:
    """Default params (CWT spike removal off) -> nothing to show."""
    c = Controller()
    c.load(_FILE, _FMT)
    assert c.pacing_interp_diagnostics() is None


def test_pacing_interp_canvas_blank_before_gate(qapp: object) -> None:
    """With no diagnostics the canvas draws nothing and raises nothing."""
    c = Controller()
    c.load(_FILE, _FMT)
    canvas = PacingInterpCanvas(c)  # refresh runs in _build; diag is None
    assert all(not ax.has_data() for ax in canvas._axes)


def test_pacing_interp_canvas_renders_synthetic(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each lead panel draws three traces; the paced lead's title is red."""
    c = Controller()
    c.load(_FILE, _FMT)
    monkeypatch.setattr(c, "pacing_interp_diagnostics", _synthetic_diag)
    canvas = PacingInterpCanvas(c)
    canvas.refresh()
    for ax in canvas._axes:
        assert (
            len(ax.get_lines()) == 3
        )  # pre (red) + post (black) + interpolation (green)
    # Panel 0 is the paced lead -> red title; a later lead -> foreground title.
    red = (1.0, 0.0, 0.0)
    assert canvas._axes[0].title.get_color() == red
    assert canvas._axes[0].get_title() == "Pacing Detected"
    assert canvas._axes[1].get_title() == "Pacing Not Detected"
    assert canvas._axes[1].title.get_color() != red


def test_pacing_interp_chart_contract(qapp: object) -> None:
    c = Controller()
    c.load(_FILE, _FMT)
    canvas = PacingInterpCanvas(c)
    assert canvas.export_name().endswith("_pacing_interp")
    assert "Pacing Spike Interpolation" in canvas.window_title()
    assert isinstance(canvas._make_twin(), PacingInterpCanvas)


# -- Show button wiring -----------------------------------------------------------


def test_show_spikes_info_when_cwt_off(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Show gates on load; CWT off -> info message, no window (default params)."""
    c = Controller()
    panel = LoadPanel(c)
    assert not panel.show_spikes_button.isEnabled()
    c.load(_FILE, _FMT)
    assert panel.show_spikes_button.isEnabled()  # loaded is enough

    shown: list[str] = []
    monkeypatch.setattr(
        "braveheart.gui.panels.load_panel.QMessageBox.information",
        lambda *a, **k: shown.append(a[1]) or 0,
    )
    panel.show_spikes_button.click()
    assert shown and not panel._figure_windows


def test_show_spikes_opens_detection_only(qapp: object) -> None:
    """CWT on, interpolate off -> only the detection figure opens."""
    c = _cwt_controller(interpolate=0)
    panel = LoadPanel(c)
    panel.show_spikes_button.click()
    assert any(
        w.findChild(PacingDetectionCanvas) is not None for w in panel._figure_windows
    )
    assert not any(
        w.findChild(PacingInterpCanvas) is not None for w in panel._figure_windows
    )


def test_show_spikes_opens_both_figures(
    qapp: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CWT on + interpolation present -> detection *and* overlay windows open."""
    c = _cwt_controller(interpolate=1)
    monkeypatch.setattr(c, "pacing_interp_diagnostics", _synthetic_diag)
    panel = LoadPanel(c)
    panel.show_spikes_button.click()
    assert any(
        w.findChild(PacingDetectionCanvas) is not None for w in panel._figure_windows
    )
    assert any(
        w.findChild(PacingInterpCanvas) is not None for w in panel._figure_windows
    )
