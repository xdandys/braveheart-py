"""Tests for the directory ECG-format converter (H5, = ``batch_convert.m``).

Converts a temp copy of the example MUSE-XML ECGs to unformatted ``.txt`` and checks
one output per input, that the outputs re-load, the returned counts, and that a bad
file is counted as an error rather than aborting the run.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from braveheart.io import load_unformatted
from braveheart.pipeline import convert_folder
from tests.golden import MUSE_DIR


def _folder(tmp_path: Path, n: int = 3) -> Path:
    for i in range(1, n + 1):
        shutil.copy(MUSE_DIR / f"example{i}.xml", tmp_path / f"example{i}.xml")
    return tmp_path


def test_convert_folder_writes_txt(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    converted, errors = convert_folder(folder, format="muse_xml")
    assert (converted, errors) == (3, 0)
    for i in range(1, 4):
        out = folder / f"example{i}.txt"
        assert out.exists()
        assert load_unformatted(out).hz > 0  # re-loads


def test_convert_folder_progress(tmp_path: Path) -> None:
    folder = _folder(tmp_path, n=2)
    seen: list[tuple[int, int, str]] = []
    convert_folder(folder, format="muse_xml", progress=lambda *a: seen.append(a))
    assert len(seen) == 2
    assert seen[-1][0] == 2 and seen[-1][1] == 2  # final (done, total)


def test_convert_folder_counts_errors(tmp_path: Path) -> None:
    folder = _folder(tmp_path, n=2)
    (folder / "broken.xml").write_text("not a valid MUSE xml")
    converted, errors = convert_folder(folder, format="muse_xml")
    assert converted == 2
    assert errors == 1
