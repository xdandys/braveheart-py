# Differences from the MATLAB original

User-visible differences between upstream MATLAB
[BraveHeart](https://github.com/BIVectors/BRAVEHEART) and this Python port — things
you would actually notice while using it.

This is **not** a list of functionality still on the porting roadmap (the GUI,
additional input formats, XLSX output); see `PLAN.md` for that. For the numeric side
— why the outputs still match to machine precision — see [`PARITY.md`](PARITY.md).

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

- **Over-large baseline-wander wavelet level is auto-reduced, not fatal.** When
  `wavelet_level_highpass` is too high for a short recording (e.g. the default
  level 10 on a brief 200 Hz strip), the filter clamps it to the largest feasible
  decomposition level, prints a `FilterLevelAdjustedWarning`, and continues.
  MATLAB instead throws a hard error and stops. The clamped level matches MATLAB's
  own frequency-ideal (`findHighpassLvl(0.25, fs)`), so a recording long enough to
  keep the configured level is unaffected — output is identical to MATLAB there.
