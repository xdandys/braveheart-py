"""Section 9 — PVC / Outlier removal.

Stage A3a is the static shell: the "Outlier Removal" box (Remove Outliers / Outlier
Data buttons, the z-score Cutoff, and the Auto checkbox) and the "PVC
Removal/Extraction" box (X-Corr % + RMSE thresholds, the Remove-Native / Remove-PVCs
radio pair, PVC Data / Remove PVCs buttons, and its Auto checkbox). All inert —
removal is wired in F4.

MATLAB stacks these two ``uipanel``s inside the far-right "Annotated Beats" column
with no Section-9 heading of their own, so this panel is an untitled container of the
two titled boxes — a sibling of
:class:`~braveheart.gui.panels.beat_editor.BeatEditor`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.panels._widgets import numeric_edit, tiny, tiny_title

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller


class RemovalPanel(QWidget):
    """Section 9: outlier + PVC removal controls (A3a shell)."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._build_outlier_box())
        layout.addWidget(self._build_pvc_box())

    # -- Outlier Removal -------------------------------------------------------

    def _build_outlier_box(self) -> QGroupBox:
        box = QGroupBox("Outlier Removal")
        row = QHBoxLayout(box)
        row.setContentsMargins(6, 2, 6, 4)
        row.setSpacing(6)
        # Two-line labels in MATLAB (HTML <center>...<br/>...); a newline renders
        # the same two lines in a Qt button.
        self.remove_outliers_button = QPushButton("Remove\nOutliers")
        self.outlier_data_button = QPushButton("Outlier\nData")
        row.addWidget(self.remove_outliers_button)
        row.addWidget(self.outlier_data_button)

        cutoff = QVBoxLayout()
        cutoff.setContentsMargins(0, 0, 0, 0)
        cutoff.setSpacing(0)
        cutoff.addWidget(tiny(QLabel("Cutoff")))
        self.cutoff_edit = numeric_edit("4")
        cutoff.addWidget(self.cutoff_edit)
        row.addLayout(cutoff)

        self.auto_outliers_check = QCheckBox("Auto")
        self.auto_outliers_check.setChecked(True)
        row.addWidget(self.auto_outliers_check)
        row.addStretch(1)
        return tiny_title(box)

    # -- PVC Removal / Extraction ----------------------------------------------

    def _build_pvc_box(self) -> QGroupBox:
        box = QGroupBox("PVC Removal/Extraction")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(4)

        # Thresholds on two compact rows (MATLAB packs X-Corr% + RMSE side by side;
        # stacking them keeps the far-right column narrow — PORTING-GUI §4.1).
        self.xcorr_thresh_edit = numeric_edit("95")
        self.rmse_thresh_edit = numeric_edit("0.1")
        for caption, edit in (
            ("X-Corr Thresh (%)", self.xcorr_thresh_edit),
            ("RMSE Thresh", self.rmse_thresh_edit),
        ):
            row = QHBoxLayout()
            row.setSpacing(4)
            row.addWidget(tiny(QLabel(caption)))
            row.addWidget(edit)
            row.addStretch(1)
            layout.addLayout(row)

        # Radio pair. NOTE the MATLAB tag names invert their labels (keeppvc_button
        # shows "Remove Native", keepnative_button shows "Remove PVCs"); we keep the
        # label strings and let the group enforce exclusivity. Default = "Remove PVCs".
        radios = QHBoxLayout()
        radios.setSpacing(12)
        self.remove_native_radio = QRadioButton("Remove Native")
        self.remove_pvcs_radio = QRadioButton("Remove PVCs")
        self.remove_pvcs_radio.setChecked(True)
        self._radio_group = QButtonGroup(self)
        self._radio_group.addButton(self.remove_native_radio)
        self._radio_group.addButton(self.remove_pvcs_radio)
        radios.addWidget(self.remove_native_radio)
        radios.addWidget(self.remove_pvcs_radio)
        radios.addStretch(1)
        layout.addLayout(radios)

        # Action row. "Remove PVCs" also appears here as the action button (distinct
        # from the same-labelled radio above — both are faithful to MATLAB).
        actions = QHBoxLayout()
        actions.setSpacing(4)
        self.pvc_data_button = QPushButton("PVC Data")
        self.remove_pvcs_button = QPushButton("Remove PVCs")
        self.auto_pvc_check = QCheckBox("Auto")
        self.auto_pvc_check.setChecked(True)
        actions.addWidget(self.pvc_data_button)
        actions.addWidget(self.remove_pvcs_button)
        actions.addWidget(self.auto_pvc_check)
        actions.addStretch(1)
        layout.addLayout(actions)
        return tiny_title(box)


__all__ = ["RemovalPanel"]
