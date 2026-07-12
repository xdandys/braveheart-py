"""Headless Qt fixtures for the GUI tests.

All GUI tests run under the ``offscreen`` Qt platform so they need no display and
work in CI. The env var is set at import time — before any ``QApplication`` is
created — and a single session-scoped ``QApplication`` is shared across tests
(Qt forbids more than one).
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Pin matplotlib's Qt binding to PySide6 in case a plots module is imported in
# isolation before PySide6 is in sys.modules (guards against a second Qt binding).
os.environ.setdefault("QT_API", "pyside6")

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
    """Snapshot and restore the global palette + color scheme around each test.

    ``apply_theme`` mutates the shared ``QApplication``'s palette *and* pins its
    ``QStyleHints.colorScheme()``; ``system_theme`` reads that scheme. Without
    restoring both, a test that leaves the app dark (or the scheme pinned) would
    make a later test's light palette / scheme read the wrong value. Restoring
    keeps the suite order-independent.
    """
    original = qapp.palette()
    sh = qapp.styleHints()
    original_scheme = sh.colorScheme() if hasattr(sh, "colorScheme") else None
    yield
    qapp.setPalette(original)
    if original_scheme is not None and hasattr(sh, "setColorScheme"):
        sh.setColorScheme(original_scheme)
