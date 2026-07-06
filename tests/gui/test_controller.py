"""A1: the controller skeleton and theme intent."""

from __future__ import annotations

import pytest

from braveheart.gui.controller import Controller
from braveheart.gui.theme import Theme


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


def test_analysis_methods_are_stubs(qapp: object) -> None:
    c = Controller()
    with pytest.raises(NotImplementedError):
        c.load("x.xml", "muse_xml")
    with pytest.raises(NotImplementedError):
        c.reload()
    with pytest.raises(NotImplementedError):
        c.calculate()
