"""Headless Qt fixtures for the GUI tests.

All GUI tests run under the ``offscreen`` Qt platform so they need no display and
work in CI. The env var is set at import time — before any ``QApplication`` is
created — and a single session-scoped ``QApplication`` is shared across tests
(Qt forbids more than one).
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6", reason="GUI tests require the optional 'gui' extra")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    """A single shared offscreen QApplication for the test session."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    return app


@pytest.fixture(autouse=True)
def _restore_app_palette(qapp: QApplication):  # noqa: ANN202
    """Snapshot and restore the global palette around each test.

    ``MainWindow``/``Controller`` theme toggles mutate the shared ``QApplication``
    palette, and ``qt_palette(Theme.LIGHT)`` returns ``QPalette()`` (the current
    global default). Without this, a test that leaves the app in dark mode would
    make a later test's light palette compare equal to dark. Restoring keeps the
    suite order-independent.
    """
    original = qapp.palette()
    yield
    qapp.setPalette(original)
