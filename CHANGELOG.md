# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — unreleased

Initial release: a Python port of the MATLAB
[BraveHeart](https://github.com/BIVectors/BRAVEHEART) ECG/VCG analysis tool, with
numerical parity to the original proven by a golden regression suite.

### Added

- **Headless analysis library** — Global Electrical Heterogeneity (GEH), lead
  morphology, and VCG-loop morphology from 12-lead ECGs, organized into typed
  subpackages (`math`, `signal`, `annotate`, `core`, `metrics`, `io`, `pipeline`).
- **Command-line interface** (`braveheart`) — an `analyze` subcommand (one ECG → a
  single metrics row) and a `batch` subcommand (a folder → processed / check-list /
  errors CSVs), with `--annoparams` / `--qualparams` overrides and `.anno` sidecars.
- **PySide6 GUI** (`braveheart-gui`, `braveheart[gui]` extra) — the interactive
  workflow: load, calculate, beat review/removal, the VCG loop / morphology / speed
  views, summary figures, and CSV/XLSX results export.
- **Input formats** — GE MUSE XML, EDF, BRAVEHEART native `.mat`, and several
  numeric CSV/text layouts (generic, PhysioNet, BIDMC, WFDB rdsamp), with
  extension-based format auto-detection for `analyze`.
- **Neural beat annotation** — the V2 annotator via ONNX Runtime (no PyTorch).
- **Self-contained release bundles** — one-folder Windows and Linux bundles (GUI +
  CLI, private Python runtime, all dependencies), built with PyInstaller
  (`packaging/braveheart.spec`) and published to GitHub Releases on version tags by
  `.github/workflows/release.yml`.

### Notes

- Numerical parity to MATLAB BraveHeart v1.8.1 is validated by a golden regression
  suite; see `doc/PARITY.md` for the ledger and `doc/DIFFERENCES.md` for the
  user-visible differences from the MATLAB original.
- The legacy V1 / FSST neural annotator is not supported.
