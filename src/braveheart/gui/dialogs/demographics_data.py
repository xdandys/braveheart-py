"""Demographics "View Data" table (``PORTING-GUI.md`` H3).

Port of ``braveheart_gui.m:5736-5756`` (``read_xml_metadata_button``): MATLAB pulls
the file's XML metadata and shows it transposed in a small ``uitable`` titled "ECG
Data Summary". The port renders the parsed :class:`~braveheart.io.EcgDemographics`
(the subset the loaders model — age / sex / race) as a read-only two-column
name/value :class:`QTableWidget`.

Pure view logic — a snapshot of ``state.file_demographics`` taken at construction; it
does not subscribe to any signal. A data table is not a plot, so it carries no
Save-.png / Pop-Out chart contract.
"""

from __future__ import annotations

import dataclasses

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from braveheart.io import EcgDemographics

#: Nicer row captions than the raw dataclass field names (MATLAB's M-struct labels).
_CAPTIONS = {
    "filename": "Filename",
    "patient_id": "Patient ID",
    "firstname": "First Name",
    "lastname": "Last Name",
    "dob": "DOB",
    "age": "Age",
    "sex": "Sex",
    "race": "Race",
    "date": "Date",
    "time": "Time",
}


class DemographicsDataDialog(QDialog):
    """A read-only name/value table of a file's parsed demographics."""

    def __init__(self, demo: EcgDemographics, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ECG Data Summary")

        fields = dataclasses.fields(demo)
        table = QTableWidget(len(fields), 2, self)
        table.setHorizontalHeaderLabels(["Field", "Value"])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        for row, field in enumerate(fields):
            name = QTableWidgetItem(_CAPTIONS.get(field.name, field.name))
            value = QTableWidgetItem(str(getattr(demo, field.name)))
            value.setTextAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            table.setItem(row, 0, name)
            table.setItem(row, 1, value)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.resizeColumnToContents(0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(table)
        self.resize(340, 340)


__all__ = ["DemographicsDataDialog"]
