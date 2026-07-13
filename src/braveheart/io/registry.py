"""Format registry + file-load dispatch (``original/read_format_csv.m``, ``ECG12.m``).

Maps a BraveHeart *format id* to its loader and file metadata, and provides
:func:`load`, the ``ECG12(filename, format)`` dispatch path ported as a function.

Format metadata is **colocated with each loader module** (its ``FORMAT_ID`` /
``EXTENSIONS`` / ``DEFAULT_HZ`` constants), assembled here into :class:`FormatSpec`
entries — no CSV is parsed at runtime. The vendored ``data/ecg_formats.csv`` remains
the full 27-format catalog for the future GUI dropdown and as the stub list of
deferred formats. **To add a loader:** implement it under :mod:`braveheart.io.loaders`
and append its module to ``_LOADERS`` below.

Note: with the Stage-7b loaders registered, the ``.csv`` extension (``generic_csv``
vs ``physionet_csv``) and the ``.txt`` extension (``bidmc_txt`` vs ``unformatted``)
are each shared by two formats, so :func:`load` cannot autodetect them — callers
must pass an explicit ``format``. This matches MATLAB, where the format is always
chosen explicitly.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from braveheart.core.ecg12 import ECG12
from braveheart.io.demographics import EcgDemographics
from braveheart.io.loaders import (
    bidmc,
    braveheart_mat,
    edf,
    generic_csv,
    musexml,
    physionet_csv,
    unformatted,
)


@dataclass(frozen=True)
class FormatSpec:
    """One registered file format.

    ``demographics`` is the format's optional patient-metadata reader — a loader
    module opts in simply by defining a module-level ``load_demographics`` function
    (discovered by :data:`REGISTRY` via ``getattr``). ``None`` means the format has
    no demographics support, so :func:`load_demographics` returns the all-``N/A``
    default for it (= ``xml_demographics.m``'s ``otherwise`` branch).
    """

    format_id: str
    extensions: tuple[str, ...]
    default_hz: int
    loader: Callable[..., ECG12]
    demographics: Callable[..., EcgDemographics] | None = None


# Implemented loaders (Stage 7a/7b): (module, loader fn). Deferred formats live only
# in ecg_formats.csv until their loader lands here.
_LOADERS: tuple[tuple[ModuleType, Callable[..., ECG12]], ...] = (
    (musexml, musexml.load_musexml),
    (braveheart_mat, braveheart_mat.load_braveheart_mat),
    (unformatted, unformatted.load_unformatted),
    (generic_csv, generic_csv.load_generic_csv),
    (physionet_csv, physionet_csv.load_physionet_csv),
    (bidmc, bidmc.load_bidmc),
    (edf, edf.load_edf),
)

REGISTRY: dict[str, FormatSpec] = {
    # A loader opts into demographics by defining a module-level `load_demographics`;
    # formats without one contribute `None` and fall back to the all-N/A default.
    mod.FORMAT_ID: FormatSpec(
        mod.FORMAT_ID,
        mod.EXTENSIONS,
        mod.DEFAULT_HZ,
        fn,
        getattr(mod, "load_demographics", None),
    )
    for mod, fn in _LOADERS
}


def _detect_format(filename: str | Path) -> str:
    """Infer the format id from the file extension among implemented loaders."""
    ext = Path(filename).suffix.lower()
    matches = [s.format_id for s in REGISTRY.values() if ext in s.extensions]
    if not matches:
        raise ValueError(
            f"cannot infer format from extension {ext!r}; "
            f"pass an explicit format (one of {sorted(REGISTRY)})"
        )
    if len(matches) > 1:  # no ambiguity among the Stage-7a loaders, but be explicit
        raise ValueError(
            f"extension {ext!r} is ambiguous among {matches}; pass an explicit format"
        )
    return matches[0]


def load(filename: str | Path, format: str | None = None) -> ECG12:
    """Load ``filename`` into an :class:`ECG12`, dispatching by ``format``.

    ``format`` is a registered format id (e.g. ``'muse_xml'``); if ``None`` it is
    inferred from the file extension among the implemented loaders. Ports the
    ``ECG12(filename, format)`` constructor path, including the MATLAB
    "could not find ECG data" empties check (``ECG12.m:203-209``); row→column
    normalization is already handled by :meth:`ECG12.__post_init__`.
    """
    fmt = format if format is not None else _detect_format(filename)
    spec = REGISTRY.get(fmt)
    if spec is None:
        raise ValueError(
            f"unknown or unimplemented format {fmt!r}; implemented: {sorted(REGISTRY)}"
        )

    ecg = spec.loader(filename)

    if any(lead.size == 0 for lead in ecg.leads.values()):
        raise ValueError(
            f"{fmt} seems to be incorrect - could not find ECG data in file"
        )
    return ecg


def load_demographics(
    filename: str | Path, format: str | None = None
) -> EcgDemographics:
    """Read patient demographics for ``filename``, dispatching by ``format``.

    The format-agnostic entry point (ported ``xml_demographics.m``): callers ask for
    demographics without knowing the file format. ``format`` resolves exactly as in
    :func:`load` (explicit id or extension autodetect). If the resolved format's
    loader defines no ``load_demographics`` capability, returns the all-``N/A``
    default (``xml_demographics.m``'s ``otherwise`` branch) rather than raising — a
    file simply having no demographics is normal.
    """
    fmt = format if format is not None else _detect_format(filename)
    spec = REGISTRY.get(fmt)
    if spec is None:
        raise ValueError(
            f"unknown or unimplemented format {fmt!r}; implemented: {sorted(REGISTRY)}"
        )
    if spec.demographics is None:
        return EcgDemographics()
    return spec.demographics(filename)
