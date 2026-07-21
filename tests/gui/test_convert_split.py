"""H5: Controller convert / split methods (Convert ECG + ECG Splitter).

Drives the controller headlessly: convert the loaded ECG (single + directory) and
split it, asserting the written unformatted ``.txt`` files re-load and that the
out-of-bounds / unloaded guards return ``None``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from braveheart.gui.controller import Controller
from braveheart.io import load_unformatted
from tests.golden import MUSE_DIR


def _loaded(tmp_path: Path) -> Controller:
    src = tmp_path / "example1.xml"
    shutil.copy(MUSE_DIR / "example1.xml", src)
    c = Controller()
    c.load(str(src), "muse_xml")
    return c


def test_convert_current_file(qapp: object, tmp_path: Path) -> None:
    c = _loaded(tmp_path)
    out = c.convert_current_file(tmp_path / "example1.txt")
    assert out is not None and out.exists()
    assert load_unformatted(out).hz == c.state.ecg_raw.hz


def test_convert_current_file_unloaded(qapp: object, tmp_path: Path) -> None:
    assert Controller().convert_current_file(tmp_path / "x.txt") is None


def test_convert_folder(qapp: object, tmp_path: Path) -> None:
    for i in range(1, 3):
        shutil.copy(MUSE_DIR / f"example{i}.xml", tmp_path / f"example{i}.xml")
    c = Controller()
    converted, errors = c.convert_folder(tmp_path, "muse_xml")
    assert (converted, errors) == (2, 0)
    assert (tmp_path / "example1.txt").exists()


def test_split_current_file(qapp: object, tmp_path: Path) -> None:
    c = _loaded(tmp_path)
    n = c.state.ecg_raw.length()
    result = c.split_current_file(n // 2)
    assert result is not None
    out1, out2 = result
    assert out1.name == "example1_split_1.txt"
    assert out2.name == "example1_split_2.txt"
    # The two halves reconstruct the full length.
    assert load_unformatted(out1).length() + load_unformatted(out2).length() == n


def test_split_out_of_bounds(qapp: object, tmp_path: Path) -> None:
    c = _loaded(tmp_path)
    n = c.state.ecg_raw.length()
    assert c.split_current_file(0) is None
    assert c.split_current_file(1) is None
    assert c.split_current_file(n) is None


def test_split_unloaded(qapp: object) -> None:
    assert Controller().split_current_file(100) is None
