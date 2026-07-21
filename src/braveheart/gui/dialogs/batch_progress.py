"""Batch progress + summary dialog (H5) — the port's replacement for the MATLAB
``waitbar`` + completion ``msgbox`` (``braveheart_batch.m``).

Owns a :class:`~braveheart.gui.batch_runner.BatchWorker` on a :class:`QThread`,
showing a progress bar + current-file label while the run proceeds and, on
completion, the summary (files processed / flagged / errors + output paths). Cancel
requests a between-files stop; on finish the Cancel button becomes Close.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QThread
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from braveheart.gui.batch_runner import BatchWorker

if TYPE_CHECKING:
    from pathlib import Path

    from braveheart.pipeline import BatchSummary


class BatchProgressDialog(QDialog):
    """Runs a batch on a worker thread and reports progress, then the summary."""

    def __init__(
        self, folder: Path, params: dict[str, Any], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Batch Processing")
        self.setModal(True)
        self.resize(440, 180)

        self._status = QLabel(f"Processing ECGs in\n{folder}")
        self._status.setWordWrap(True)
        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # busy until the first progress tick sets the total
        self._buttons = QDialogButtonBox()
        self._cancel_btn = self._buttons.addButton(
            QDialogButtonBox.StandardButton.Cancel
        )
        self._cancel_btn.clicked.connect(self._on_cancel)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(self._status)
        layout.addWidget(self._bar)
        layout.addWidget(self._buttons)

        self._summary: BatchSummary | None = None
        self._done = False

        # Worker on its own thread; started by the thread's `started` signal.
        self._thread = QThread(self)
        self._worker = BatchWorker(folder, params)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._thread.start()

    @property
    def summary(self) -> BatchSummary | None:
        """The :class:`BatchSummary` once the run finished (else ``None``)."""
        return self._summary

    # -- worker signals --------------------------------------------------------

    def _on_progress(self, done: int, total: int, name: str) -> None:
        if self._bar.maximum() != total:
            self._bar.setRange(0, total)
        self._bar.setValue(done)
        self._status.setText(f"Processed {done} / {total}\n{name}")

    def _on_finished(self, summary: BatchSummary) -> None:
        self._summary = summary
        self._finish()
        lines = [
            f"{summary.num_processed} of {summary.num_files} ECGs processed",
            f"{summary.num_flagged} need quality review",
            f"{summary.num_errors} errors",
            "",
            f"Results: {summary.processed_path}",
        ]
        for label, path in (
            ("Check-ECG list", summary.check_ecg_path),
            ("Errors", summary.errors_path),
            ("Annotations", summary.annotations_dir),
            ("Figures", summary.figures_dir),
            ("Data", summary.data_dir),
        ):
            if path is not None:
                lines.append(f"{label}: {path}")
        self._status.setText("\n".join(lines))

    def _on_failed(self, message: str) -> None:
        self._finish()
        self._status.setText(f"Batch failed:\n{message}")

    def _finish(self) -> None:
        """Stop the thread and turn Cancel into Close (idempotent)."""
        self._done = True
        self._bar.setRange(0, 1)
        self._bar.setValue(1)
        self._thread.quit()
        self._thread.wait()
        self._cancel_btn.setText("Close")
        self._cancel_btn.setEnabled(True)

    # -- cancel / close --------------------------------------------------------

    def _on_cancel(self) -> None:
        if self._done:
            self.accept()
            return
        self._worker.cancel()
        self._cancel_btn.setEnabled(False)
        self._status.setText("Cancelling after the current file…")

    def closeEvent(self, event: Any) -> None:  # noqa: ANN401 - Qt event
        """Cancel + join the worker if the dialog is closed mid-run (no orphan)."""
        if not self._done:
            self._worker.cancel()
            self._thread.quit()
            self._thread.wait()
        super().closeEvent(event)


__all__ = ["BatchProgressDialog"]
