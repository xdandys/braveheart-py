"""The About / License dialog.

A modal showing the BRAVEHEART wordmark, version string and the GPL-3 license +
credits. Includes a prominent note that this is an *unofficial* Python port and that
the overwhelming majority of the credit belongs to the original authors, plus the
verbatim upstream copyright / GPL-3 text.

Static text only; the wordmark reuses the packaged logo pixmap and the version comes
from :func:`braveheart.gui.resources.app_version`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui import resources

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller

#: The port-specific credit note, shown above the upstream license block. Makes the
#: "unofficial port, credit goes upstream" framing explicit.
PORT_NOTE = (
    "Unofficial Python port of BRAVEHEART.\n"
    "BRAVEHEART is the original work of Hans F. Stabenau and Jonathan W. Waks "
    "(BIVectors); the overwhelming majority of the credit belongs to them.\n"
    "Python port by Daniel Strnad."
)

#: The upstream copyright + GPL-3 notice, transcribed verbatim.
LICENSE_TEXT = (
    "Copyright 2016–2025  Hans F. Stabenau and Jonathan W. Waks\n"
    "\n"
    "Software updates available at http://github.com/BIVectors/BRAVEHEART\n"
    "\n"
    "This program is free software: you can redistribute it and/or modify "
    "it under the terms of the GNU General Public License as published by "
    "the Free Software Foundation, either version 3 of the License, or "
    "(at your option) any later version.\n"
    "\n"
    "This program is distributed in the hope that it will be useful, but "
    "WITHOUT ANY WARRANTY; without even the implied warranty of "
    "MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. "
    "See the GNU General Public License for more details.\n"
    "\n"
    "You should have received a copy of the GNU General Public License "
    "along with this program.  If not, see https://www.gnu.org/licenses/\n"
    "\n"
    "This software is for research purposes only and is not intended "
    "to diagnose or treat any disease."
)


class AboutDialog(QDialog):
    """Modal About / License popup."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About / License")
        self.setModal(True)
        # Fixed-size, non-resizable dialog.
        self.setFixedWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        # Wordmark — reuse the packaged logo for the active theme (light/dark variants).
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setPixmap(resources.logo_pixmap(controller.state.theme))
        layout.addWidget(logo)

        subtitle = QLabel("(Beth Israel Analysis of Vectors of the Heart)")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_font = subtitle.font()
        subtitle_font.setBold(True)
        subtitle.setFont(subtitle_font)
        layout.addWidget(subtitle)

        version = QLabel(f"v{resources.app_version()}")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        version_font = version.font()
        version_font.setBold(True)
        version.setFont(version_font)
        layout.addWidget(version)

        parity = QLabel(f"MATLAB BraveHeart parity v{resources.app_upstream_version()}")
        parity.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(parity)

        note = QLabel(PORT_NOTE)
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setWordWrap(True)
        note_font = note.font()
        note_font.setBold(True)
        note.setFont(note_font)
        layout.addWidget(note)

        license_label = QLabel(LICENSE_TEXT)
        license_label.setWordWrap(True)
        license_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        license_label.setOpenExternalLinks(True)
        layout.addWidget(license_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


__all__ = ["AboutDialog", "PORT_NOTE", "LICENSE_TEXT"]
