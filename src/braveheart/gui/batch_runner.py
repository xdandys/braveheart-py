"""Threaded batch runner (H5) — off-loads ``run_batch`` from the UI thread.

MATLAB runs the batch on the main thread behind a modal waitbar; the port keeps the
window responsive by moving :func:`~braveheart.pipeline.run_batch` onto a
:class:`QThread`. This is orchestration, not computation (``gui`` → ``pipeline`` is
allowed): the worker only calls the already-validated library and relays progress via
Qt signals, which Qt queues onto the main thread for the progress dialog to read.

Cancellation is cooperative and *between files*: the worker sets a
``threading.Event`` that ``run_batch`` polls after each file. With ``workers > 1``
(a process pool) the in-flight files still finish — the run just stops enqueuing more.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Signal, Slot

from braveheart.pipeline import run_batch

if TYPE_CHECKING:
    from pathlib import Path


class BatchWorker(QObject):
    """Runs one :func:`run_batch` call and reports progress via signals.

    Construct it, ``moveToThread`` it, connect the signals, then trigger :meth:`run`
    from the thread's ``started`` signal. Emits one of ``finished`` / ``failed``.
    """

    #: ``(done, total, filename)`` after each processed file.
    progress = Signal(int, int, str)
    #: The :class:`~braveheart.pipeline.BatchSummary` (as ``object``) on success.
    finished = Signal(object)
    #: An error message string if ``run_batch`` raised.
    failed = Signal(str)

    def __init__(self, folder: Path, params: dict[str, Any]) -> None:
        super().__init__()
        self._folder = folder
        self._params = params
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Request a between-files stop (thread-safe; polled by ``run_batch``)."""
        self._cancel.set()

    @Slot()
    def run(self) -> None:
        """Execute the batch; emit ``finished`` or ``failed`` exactly once."""
        try:
            summary = run_batch(
                self._folder,
                progress=lambda done, total, name: self.progress.emit(
                    done, total, name
                ),
                should_cancel=self._cancel.is_set,
                **self._params,
            )
        except Exception as exc:  # noqa: BLE001 - report any failure to the dialog
            self.failed.emit(str(exc))
            return
        self.finished.emit(summary)


__all__ = ["BatchWorker"]
