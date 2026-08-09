# Differences from the MATLAB original

User-visible differences between upstream MATLAB
[BraveHeart](https://github.com/BIVectors/BRAVEHEART) and this Python port — things
you would actually notice while using it.

For the numeric side — why the outputs still match to machine precision — see
[`PARITY.md`](PARITY.md).

---

- **Custom parameters on the command line.** Both `analyze` and `batch` accept
  `--annoparams <file.csv>` and `--qualparams <file.csv>` to override the annotation
  / quality settings. A co-located `<basename>.anno` sidecar always takes precedence
  over `--annoparams` (and, when it carries edited beats, tags the row
  `note='manual'`). In MATLAB these settings come from the GUI or the
  `Annoparams.csv` next to the executable.

- **Single-file `analyze` command.** `braveheart analyze <file>` runs one ECG and
  prints a single metrics row. MATLAB has no batch equivalent — single-ECG work is
  done in the GUI.

- **Format can be auto-detected.** `analyze` infers the input format from the file
  extension when it is unambiguous, so `--format` is optional (still required for
  ambiguous `.csv`/`.txt`). MATLAB always requires the format to be chosen
  explicitly.

- **Only a subset of input formats is supported.** MATLAB reads 27 ECG formats; this
  port implements 7: MUSE `.xml`, BIDMC `.txt`, Unformatted `.txt`, Generic `.csv`,
  Physionet `.csv`, BRAVEHEART `.mat`, and EDF `.edf`. The GUI's **ECG Format**
  dropdown lists only these implemented formats (not the full upstream catalog), and
  the CLI/`batch` accept only these format ids. The remaining formats are catalogued
  in `data/ecg_formats.csv` as deferred until a loader lands (see
  `braveheart.io.registry`).

- **NNet V1 is not available.** Only the V2 neural annotator is supported; selecting
  the legacy V1 annotator raises an error instead of running.

- **Quality defaults vs the shipped `Qualparams.csv`.** The built-in defaults use
  `qt = (250, 700)`; the packaged `Qualparams.csv` ships `(200, 700)` — a real
  inconsistency inherited from upstream. So passing that CSV via `--qualparams`
  gives slightly different quality flags than the defaults.

- **CSV output formatting.** The result CSVs carry the same columns and the same
  numbers, but numbers are written in plain full precision rather than MATLAB's
  aligned `num2str` spacing — so a byte-for-byte text diff against MATLAB output will
  differ even when the values are identical.

- **The NNet debug-scores figure is not ported.** MATLAB's `plot_scores` debug
  figure (inside `nnet_median_annotateV2.m`, behind a debug flag; enhanced upstream
  in 1.8.2 with a raw-vs-Viterbi class toggle) has no port equivalent. The net's
  softmax scores are available programmatically (`NNetV2Annotation.scores`) and the
  NNet flag / Shannon-entropy quality numbers appear in the GUI quality dashboard.

- **The outlier figure's mod-Z toggle is a right-click action.** Upstream 1.8.2
  added a push button to the outlier figure switching the printed values between
  intervals and modified Z-scores; the port exposes the same toggle as the
  *Show Modified Z-Scores* entry in the figure's right-click menu (the port's
  uniform replacement for MATLAB's per-figure buttons).

- **Over-large baseline-wander wavelet level is auto-reduced, not fatal.** When
  `wavelet_level_highpass` is too high for a short recording (e.g. the default
  level 10 on a brief 200 Hz strip), the filter clamps it to the largest feasible
  decomposition level, prints a `FilterLevelAdjustedWarning`, and continues.
  MATLAB instead throws a hard error and stops. The clamped level matches MATLAB's
  own frequency-ideal (`findHighpassLvl(0.25, fs)`), so a recording long enough to
  keep the configured level is unaffected — output is identical to MATLAB there.
