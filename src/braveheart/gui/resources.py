"""Packaged GUI assets: preset CSVs, the logo/icon images, and the app version.

Thin loaders over the already-established resource mechanism. The preset CSVs
live in the shared ``braveheart.data`` package (reused via
:func:`braveheart.data.preset_path`); the image assets live alongside this module
in ``braveheart/gui/resources/`` and are read through ``importlib.resources`` so
everything keeps working from an installed wheel.

Only the CSV parsing is Qt-free; the image helpers import :mod:`PySide6` lazily
and require a running ``QGuiApplication``.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from importlib.resources import files
from typing import TYPE_CHECKING

from braveheart.data import preset_path
from braveheart.gui.theme import Theme

if TYPE_CHECKING:
    from PySide6.QtGui import QIcon, QPixmap

# Image assets shipped in braveheart/gui/resources/ (see pyproject wheel
# artifacts). The dir has no __init__.py, so anchor on the gui package and
# joinpath into it — same shape as braveheart.data.preset_path.
_RESOURCE_DIR = "resources"
_ICON_FILE = "braveheart_icon.png"
_LOGO_LIGHT = "logo_t.png"  # dark ink, transparent bg — for light mode
_LOGO_DARK = "logo_t_dark.png"  # light ink, transparent bg — for dark mode


@dataclass(frozen=True)
class EcgFormat:
    """One row of ``ecg_formats.csv`` — an entry for the format dropdown."""

    display_name: str  # e.g. "MUSE .xml"
    key: str  # loader key, e.g. "muse_xml"
    extension: str  # e.g. ".xml"
    default_hz: int  # default sampling frequency


@dataclass(frozen=True)
class SearchPreset:
    """One row of ``search_presets.csv`` — an annotation-parameter preset."""

    name: str
    pkthresh: int
    max_bpm: int
    qr_width: int
    rs_width: int
    st_start: int
    st_end: int


def _read_rows(name: str) -> list[list[str]]:
    """Parse a packaged preset CSV into a list of stripped, non-empty rows."""
    text = preset_path(name).read_text(encoding="utf-8")
    return [row for row in csv.reader(text.splitlines()) if row]


def ecg_formats() -> list[EcgFormat]:
    """The full ECG-format catalog (``ecg_formats.csv``, no header)."""
    return [
        EcgFormat(name, key, ext, int(hz))
        for name, key, ext, hz in _read_rows("ecg_formats.csv")
    ]


def available_ecg_formats() -> list[EcgFormat]:
    """Catalog entries that have a backing loader in :data:`braveheart.io.REGISTRY`.

    The CSV lists all 27 upstream formats, but this port implements only a subset
    (see ``doc/DIFFERENCES.md``). The format dropdown must offer only the formats we
    can actually load, so it filters the catalog by the IO registry's format ids.
    """
    from braveheart.io.registry import REGISTRY

    return [f for f in ecg_formats() if f.key in REGISTRY]


def transform_mats() -> list[str]:
    """Available VCG transform matrices (``transform_mats.csv``): Kors, Dower."""
    return [row[0] for row in _read_rows("transform_mats.csv")]


def search_presets() -> list[SearchPreset]:
    """Annotation search-parameter presets (``search_presets.csv``, with header)."""
    rows = _read_rows("search_presets.csv")
    return [
        SearchPreset(name, *(int(v) for v in values))
        for name, *values in rows[1:]  # skip the header row
    ]


def app_version() -> str:
    """The port's own version shown in the title/banner (e.g. ``0.1.0``)."""
    from braveheart import __version__

    return __version__


def app_upstream_version() -> str:
    """The MATLAB BraveHeart release this port is at parity with (e.g. ``1.8.1``)."""
    from braveheart import __upstream_version__

    return __upstream_version__


def _image_bytes(name: str) -> bytes:
    return files("braveheart.gui").joinpath(_RESOURCE_DIR, name).read_bytes()


def _load_pixmap(name: str) -> QPixmap:
    """Load a packaged image into a ``QPixmap`` (requires a ``QGuiApplication``)."""
    from PySide6.QtGui import QPixmap

    pix = QPixmap()
    pix.loadFromData(_image_bytes(name))
    return pix


def app_icon() -> QIcon:
    """The application/window icon (requires a running ``QGuiApplication``)."""
    from PySide6.QtGui import QIcon

    return QIcon(_load_pixmap(_ICON_FILE))


def logo_pixmap(theme: Theme) -> QPixmap:
    """The BRAVEHEART wordmark logo for ``theme`` (light/dark variants baked in)."""
    return _load_pixmap(_LOGO_DARK if theme is Theme.DARK else _LOGO_LIGHT)


__all__ = [
    "EcgFormat",
    "SearchPreset",
    "ecg_formats",
    "available_ecg_formats",
    "transform_mats",
    "search_presets",
    "app_version",
    "app_upstream_version",
    "app_icon",
    "logo_pixmap",
]
