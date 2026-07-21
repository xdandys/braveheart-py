"""H5: the GUI batch path — worker, progress dialog wiring, and the params assembly.

The heavy ``run_batch`` is already tested headlessly (``tests/pipeline/test_batch.py``);
here we check the GUI glue: ``BatchWorker`` relays a ``BatchSummary``, ``MainWindow``
assembles the right ``run_batch`` kwargs from the widgets, and the folder-picker →
dialog handoff fires (dialog stubbed so no real thread spins).
"""

from __future__ import annotations

import shutil
from pathlib import Path

from braveheart.gui.batch_runner import BatchWorker
from braveheart.gui.controller import Controller
from braveheart.gui.main_window import MainWindow
from braveheart.pipeline import BatchSummary
from tests.golden import MUSE_DIR


def _folder(tmp_path: Path, n: int = 2) -> Path:
    for i in range(1, n + 1):
        shutil.copy(MUSE_DIR / f"example{i}.xml", tmp_path / f"example{i}.xml")
    return tmp_path


def test_batch_worker_runs(qapp: object, tmp_path: Path) -> None:
    """BatchWorker.run() emits progress per file and a BatchSummary on finish."""
    folder = _folder(tmp_path)
    worker = BatchWorker(folder, {"format": "muse_xml", "workers": 1})
    progress: list[tuple] = []
    result: list[object] = []
    worker.progress.connect(lambda *a: progress.append(a))
    worker.finished.connect(result.append)
    worker.failed.connect(lambda m: result.append(RuntimeError(m)))

    worker.run()  # synchronous (no QThread) for a deterministic test

    assert len(progress) == 2
    assert len(result) == 1 and isinstance(result[0], BatchSummary)
    assert result[0].num_processed == 2


def test_batch_worker_reports_failure(qapp: object, tmp_path: Path) -> None:
    """An unknown format surfaces via the failed signal, not an exception."""
    worker = BatchWorker(tmp_path, {"format": "not_a_format"})
    failures: list[str] = []
    worker.failed.connect(failures.append)
    worker.run()
    assert len(failures) == 1


def test_batch_params_from_widgets(qapp: object) -> None:
    """_batch_params maps the inline checkboxes + cores combo onto run_batch kwargs."""
    win = MainWindow(Controller())
    load = win.load_panel
    load.parallel_check.setChecked(False)
    load.figs_check.setChecked(True)
    load.annos_check.setChecked(False)
    load.data_check.setChecked(True)

    p = win._batch_params()
    assert p["output_ext"] == ".csv"
    assert p["workers"] == 1  # parallel off
    assert p["save_figures"] is True
    assert p["save_annotations"] is False
    assert p["save_data"] is True
    assert p["flags"] is not None and p["aps"] is not None


def test_on_batch_folder_picker(qapp: object, tmp_path: Path, monkeypatch) -> None:  # noqa: ANN001
    """_on_batch opens the folder picker; a chosen folder hands off to the dialog."""
    from braveheart.gui import main_window as mw

    win = MainWindow(Controller())
    monkeypatch.setattr(
        mw.QFileDialog,
        "getExistingDirectory",
        staticmethod(lambda *a, **k: str(tmp_path)),
    )
    calls: list[tuple] = []

    class _StubDialog:
        def __init__(self, folder, params, parent) -> None:  # noqa: ANN001
            calls.append((folder, params))

        def exec(self) -> int:
            return 0

    monkeypatch.setattr(mw, "BatchProgressDialog", _StubDialog)
    win._on_batch()
    assert len(calls) == 1
    assert calls[0][0] == tmp_path


def test_on_batch_cancelled_picker(qapp: object, monkeypatch) -> None:  # noqa: ANN001
    """Cancelling the folder picker is a no-op (no dialog)."""
    from braveheart.gui import main_window as mw

    win = MainWindow(Controller())
    monkeypatch.setattr(
        mw.QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: "")
    )
    called = []
    monkeypatch.setattr(mw, "BatchProgressDialog", lambda *a, **k: called.append(1))
    win._on_batch()
    assert called == []
