"""Shared BRAVEHEART web links + the browser-launch idiom.

The documentation PDFs live at the root of the upstream repo; the info/help buttons
open them on GitHub (which renders a PDF in the blob view) instead of bundling them.
Centralised here so the Utilities info buttons (H3), the annotation panel's Parameter
Info (H7) and the header Help button (H7) all share one URL base and one launcher.
"""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

#: The upstream repository. "Check Updates" opens this bare URL.
REPO_URL = "https://github.com/BIVectors/BRAVEHEART"


def doc_url(name: str) -> str:
    """GitHub blob URL for a repo-root doc PDF, e.g. ``braveheart_userguide.pdf``."""
    return f"{REPO_URL}/blob/main/{name}"


def open_url(url: str) -> None:
    """Open ``url`` in the default browser (= MATLAB's ``open_ext_pdf`` / ``web``)."""
    QDesktopServices.openUrl(QUrl(url))


__all__ = ["REPO_URL", "doc_url", "open_url"]
