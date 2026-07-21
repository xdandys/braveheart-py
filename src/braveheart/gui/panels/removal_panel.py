"""Section 9 — PVC / Outlier removal.

The "Outlier Removal" box (Remove Outliers / Outlier Data buttons, the z-score
Cutoff, and the Auto checkbox) and the "PVC Removal/Extraction" box (X-Corr % + RMSE
thresholds, the Remove-Native / Remove-PVCs radio pair, PVC Data / Remove PVCs
buttons, and its Auto checkbox). Removal is wired in F4.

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

from braveheart.gui.panels._widgets import numeric_edit, set_bold, tiny
from braveheart.gui.plots.mpl_canvas import open_figure_window
from braveheart.gui.plots.outlier_diag import OutlierCanvas
from braveheart.gui.plots.pvc_data import PvcDataCanvas

if TYPE_CHECKING:
    from braveheart.gui.controller import Controller


class RemovalPanel(QWidget):
    """Section 9: outlier + PVC removal controls."""

    def __init__(self, controller: Controller, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._build_outlier_box())
        layout.addWidget(self._build_pvc_box())

        # Outlier diagnostic popup (H1): Outlier Data opens the 6-row interval/area
        # outlier figure, gated on Calculate (it needs the flagged beat set). The
        # launched window is retained so Qt does not garbage-collect it. PVC Data
        # (H1) opens the cross-correlation PvcDataCanvas figure on the same path.
        self._figure_windows: list[QWidget] = []
        self.outlier_data_button.clicked.connect(self._open_outlier)
        self.pvc_data_button.clicked.connect(self._open_pvc_data)
        controller.state_changed.connect(self._update_diag_enabled)
        controller.file_loaded.connect(self._update_diag_enabled)
        self._update_diag_enabled()

    def _open_outlier(self) -> None:
        self._retain(open_figure_window(OutlierCanvas(self.controller)))

    def _open_pvc_data(self) -> None:
        self._retain(open_figure_window(PvcDataCanvas(self.controller)))

    def _retain(self, window: QWidget) -> None:
        """Keep a launched window alive; drop it once the user closes it."""
        self._figure_windows.append(window)
        window.destroyed.connect(lambda: self._forget(window))

    def _forget(self, window: QWidget) -> None:
        if window in self._figure_windows:
            self._figure_windows.remove(window)

    def _update_diag_enabled(self) -> None:
        calc = self.controller.state.is_calculated
        self.outlier_data_button.setEnabled(calc)
        self.pvc_data_button.setEnabled(calc)

    # -- Outlier Removal -------------------------------------------------------

    def _build_outlier_box(self) -> QGroupBox:
        box = QGroupBox("Outlier Removal")
        row = QHBoxLayout(box)
        row.setContentsMargins(6, 2, 6, 4)
        row.setSpacing(6)
        # Two-line labels in MATLAB (HTML <center>...<br/>...); a newline renders
        # the same two lines in a Qt button.
        self.remove_outliers_button = set_bold(QPushButton("Remove\nOutliers"))
        self.outlier_data_button = QPushButton("Outlier\nData")
        row.addWidget(self.remove_outliers_button)
        row.addWidget(self.outlier_data_button)

        cutoff = QVBoxLayout()
        cutoff.setContentsMargins(0, 0, 0, 0)
        cutoff.setSpacing(0)
        cutoff.addWidget(set_bold(QLabel("Cutoff")))
        self.cutoff_edit = numeric_edit("4")
        cutoff.addWidget(self.cutoff_edit)
        row.addLayout(cutoff)

        self.auto_outliers_check = QCheckBox("Auto")
        self.auto_outliers_check.setChecked(True)
        row.addWidget(self.auto_outliers_check)
        row.addStretch(1)
        return set_bold(box)

    # -- PVC Removal / Extraction ----------------------------------------------

    def _build_pvc_box(self) -> QGroupBox:
        box = QGroupBox("PVC Removal/Extraction")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(4)

        thresh = QHBoxLayout()
        thresh.setSpacing(12)
        self.xcorr_thresh_edit = numeric_edit("95")
        self.rmse_thresh_edit = numeric_edit("0.1")
        for caption, edit in (
            ("X-Corr\nThresh (%):", self.xcorr_thresh_edit),
            ("RMSE\nThresh:", self.rmse_thresh_edit),
        ):
            row = QHBoxLayout()
            row.setSpacing(4)
            row.addWidget(set_bold(tiny(QLabel(caption))))
            row.addWidget(edit)
            row.addStretch(1)
            thresh.addLayout(row)
        layout.addLayout(thresh)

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
        self.remove_pvcs_button = set_bold(QPushButton("Remove PVCs"))
        self.auto_pvc_check = QCheckBox("Auto")
        self.auto_pvc_check.setChecked(True)
        actions.addWidget(self.pvc_data_button)
        actions.addWidget(self.remove_pvcs_button)
        actions.addWidget(self.auto_pvc_check)
        actions.addStretch(1)
        layout.addLayout(actions)
        return set_bold(box)


__all__ = ["RemovalPanel"]
