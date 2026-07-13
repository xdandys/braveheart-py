"""C2: parameter-panel interactions — enable-coupling, presets, Reset.

Pure view-layer behaviour (no numeric oracle): the couplings, the preset push, and
the Reset-to-defaults, asserted on widget state. Reset reuses the C1 round-trip as
its check (``to_annoparams`` after Reset equals ``Annoparams()``).
"""

from __future__ import annotations

from braveheart.core import Annoparams
from braveheart.gui import resources
from braveheart.gui.main_window import MainWindow
from braveheart.gui.params import to_annoparams

# -- wavelet enable-coupling (load panel) --------------------------------------


def test_wavelet_lp_coupling(qapp: object) -> None:
    win = MainWindow()
    lp = win.load_panel
    assert lp.wavelet_lp_combo.isEnabled()  # default checked -> enabled
    assert lp.wavelet_lp_level.isEnabled()
    lp.wavelet_lp_check.setChecked(False)
    assert not lp.wavelet_lp_combo.isEnabled()
    assert not lp.wavelet_lp_level.isEnabled()
    lp.wavelet_lp_check.setChecked(True)
    assert lp.wavelet_lp_combo.isEnabled()
    assert lp.wavelet_lp_level.isEnabled()


def test_wavelet_hp_coupling(qapp: object) -> None:
    win = MainWindow()
    lp = win.load_panel
    lp.wavelet_hp_check.setChecked(False)
    assert not lp.wavelet_hp_combo.isEnabled()
    assert not lp.wavelet_hp_level.isEnabled()
    lp.wavelet_hp_check.setChecked(True)
    assert lp.wavelet_hp_combo.isEnabled()
    assert lp.wavelet_hp_level.isEnabled()


# -- auto-width enable-coupling (annotation panel) -----------------------------


def test_autowidth_coupling(qapp: object) -> None:
    win = MainWindow()
    ap = win.annotation_panel
    # Default: Auto Width on -> QR/RS greyed, % Rpeak live.
    assert not ap.qr_width_edit.isEnabled()
    assert not ap.rs_width_edit.isEnabled()
    assert ap.auto_width_edit.isEnabled()
    ap.auto_width_check.setChecked(False)
    assert ap.qr_width_edit.isEnabled()
    assert ap.rs_width_edit.isEnabled()
    assert not ap.auto_width_edit.isEnabled()


# -- presets -------------------------------------------------------------------


def test_presets_push_all_six_fields(qapp: object) -> None:
    win = MainWindow()
    lp, ap = win.load_panel, win.annotation_panel
    for i, preset in enumerate(resources.search_presets()):
        win._apply_preset(i)
        assert lp.pkthresh_edit.text() == str(preset.pkthresh)
        assert lp.maxbpm_edit.text() == str(preset.max_bpm)
        assert ap.qr_width_edit.text() == str(preset.qr_width)
        assert ap.rs_width_edit.text() == str(preset.rs_width)
        assert ap.st_start_edit.text() == str(preset.st_start)
        assert ap.st_end_edit.text() == str(preset.st_end)


# -- Reset ---------------------------------------------------------------------


def test_reset_restores_defaults(qapp: object) -> None:
    win = MainWindow()
    lp, ap = win.load_panel, win.annotation_panel
    # Perturb a spread of widgets across all three panels.
    lp.pkthresh_edit.setText("42")
    lp.wavelet_lp_check.setChecked(False)
    ap.auto_width_check.setChecked(False)
    ap.qr_width_edit.setText("999")
    win.removal_panel.rmse_thresh_edit.setText("77")
    ap.preset_combo.setCurrentIndex(2)

    win._on_reset()

    # Every param widget is back to the library defaults (C1 round-trip oracle).
    assert to_annoparams(lp, ap, win.removal_panel) == Annoparams()
    # Couplings re-synced and preset dropdown reset to the first entry.
    assert lp.wavelet_lp_combo.isEnabled()
    assert not ap.qr_width_edit.isEnabled()  # Auto Width default on -> greyed
    assert ap.preset_combo.currentIndex() == 0
