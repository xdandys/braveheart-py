"""A1: the controller skeleton and theme intent; B1: the load path."""

from __future__ import annotations

import pytest

from braveheart.core import ECG12
from braveheart.gui.controller import Controller
from braveheart.gui.theme import Theme
from tests.golden import MUSE_DIR


def test_fresh_state_is_empty(qapp: object) -> None:
    c = Controller()
    st = c.state
    assert st.theme is Theme.LIGHT
    assert st.filename is None
    assert st.ecg is None
    assert st.beats is None
    assert not st.is_loaded
    assert not st.is_calculated


def test_toggle_theme_flips_and_emits(qapp: object) -> None:
    c = Controller()
    fired: list[int] = []
    c.theme_changed.connect(lambda: fired.append(1))

    c.toggle_theme()
    assert c.state.theme is Theme.DARK
    assert len(fired) == 1

    c.toggle_theme()
    assert c.state.theme is Theme.LIGHT
    assert len(fired) == 2


def test_set_theme_same_is_noop(qapp: object) -> None:
    c = Controller()
    fired: list[int] = []
    c.theme_changed.connect(lambda: fired.append(1))
    c.set_theme(Theme.LIGHT)  # already light
    assert fired == []


def test_later_phase_methods_are_stubs(qapp: object) -> None:
    c = Controller()
    with pytest.raises(NotImplementedError):
        c.reload()  # Phase B2
    with pytest.raises(NotImplementedError):
        c.calculate()  # Phase D1


def test_load_populates_state(qapp: object) -> None:
    """B1 numeric oracle: load fills the signal fields to the file's real values."""
    path = MUSE_DIR / "example1.xml"
    # Ground truth straight from the loader (no GUI in the loop).
    expected = ECG12.from_file(path)

    c = Controller()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.load(str(path), "muse_xml")

    st = c.state
    assert fired == [1]  # exactly one redraw signal
    assert st.is_loaded
    assert st.filename == str(path)
    assert st.aps is not None
    assert st.ecg is not None and st.vcg is not None and st.qrs is not None
    # Sampling frequency / count / duration match the file.
    assert st.ecg.hz == expected.hz == 500.0
    assert st.ecg.length() == expected.length() == 5000
    assert st.ecg.sample_time() == 2.0
    assert st.ecg.length() / st.ecg.hz == 10.0
    # R-peaks are 0-based sample indices inside the record.
    assert st.qrs.ndim == 1 and st.qrs.size > 0
    assert st.qrs.min() >= 0 and st.qrs.max() < st.vcg.length()
