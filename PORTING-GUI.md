# PORTING-GUI.md — BraveHeart GUI Port (PySide6)

The detailed, multi-session plan for porting the BraveHeart **GUI** from MATLAB
(GUIDE) to PySide6. This is the expansion of what `PLAN.md` calls **Stage 9**:
that single stage is unrealistic — the MATLAB GUI is a 6164-line
`braveheart_gui.m` plus ~45 helper `.m` files, a fixed 10-section main window
(~150 widgets), a swappable center panel, 3D + animated plots, a draggable
fiducial editor, and ~9 secondary figure windows. It is **many sessions**, most
of them ending in a *visual* checkpoint that a human must judge by eye.

`PLAN.md` remains the master plan and simply points here for the GUI. Keep this
file updated as you work (stage status + change log at the bottom), exactly like
`PLAN.md`.

> **Read this whole file before starting any GUI stage.** Later sessions should
> not need to re-read the MATLAB `.m` files to know what a panel contains —
> §5 (the 10-section map) and each stage's scope list capture it.
>
> **Phase A (the whole static shell) is complete.** Its stages are collapsed to
> one-line pointers in §7; the *how-it-was-built* detail lives in the code, its
> comments, and git — intentionally not repeated here. Live work resumes at **B1**.

---

## 1. Prerequisite status — the compute layer is DONE

Stages 1–8, 10, 11 of `PLAN.md` are complete: the headless library has numerical
parity with MATLAB 1.8.1, proven by 426 golden tests over the full 3198-file
corpus. **The GUI is a pure view/controller layer. It contains no analysis
logic.** Every GUI action calls the already-validated library:

| GUI action | Library call (already ported & golden-tested) |
|---|---|
| Open file | `ECG12.from_file(path, format)` |
| Build VCG / filter / R-peaks | `VCG.from_ecg`, `ecg.filter(maxRR_hr, aps)`, `vcg.peaks(aps)` |
| Load / Reload / Calculate | `batch_calc(ecg_raw, aps, qps, ovrbeats=...)` → `module_output(...)` |
| Metrics | `geh_calculations`, `lead_morphology`, `vcg_calc`, `vcg_morphology`, `quality`, `Quality`, `beat_stats` |
| Beat edits | `Beats.add/delete/change/shift_*`, `find_outliers`, `find_pvcs` |
| Normal ranges | `NormalVals`, `AbnormalVals` |
| Export | `AnnoResult.export_*` (same path as the CLI) |
| Batch | `run_batch(...)` |

**This is the single most important testing lever (see §6):** any *number* the
GUI shows must equal what the CLI (`braveheart analyze` / `batch`) prints for the
same file + params — because both go through the same functions. So most numeric
correctness can be checked **automatically**, and the human eye-tests reduce to
*layout, plots, colors, and interaction*.

---

## 2. Confirmed framework & tooling

- **PySide6 (Qt 6)** — widgets, layouts, signals/slots. GUI deps stay in the
  optional extra `[project.optional-dependencies] gui` (already reserved in
  `PLAN.md` Stage 1). Add `matplotlib`, `pyqtgraph`, `mplcursors`, and
  `imageio-ffmpeg` (animation export) there.
- **matplotlib** (embedded `FigureCanvasQTAgg`) — all 2D plots: rhythm strip,
  median beats, speed graph, and every secondary figure.
- **pyqtgraph `GLViewWidget`** — the interactive 3D plots (VCG loop, VCG
  morphology plane, animated VCG). mplot3d rotates too slowly and z-fights the
  translucent surfaces; pyqtgraph GL rotates smoothly with real depth.
- **Offscreen Qt** (`QT_QPA_PLATFORM=offscreen`) for headless controller/widget
  tests in CI. `pytest-qt` for interaction tests where useful.
- Same tooling gate as the rest of the repo: `ruff`, `mypy src`, `pytest`.

---

## 3. Architecture & the one hard rule

**The one rule:** *no computation in `gui/`.* If a GUI stage needs a number the
library does not yet expose, stop and add it to the library (with its own golden
test) — do not compute it in a widget.

**Compute-escape protocol.** While planning or implementing any GUI phase you
will hit MATLAB GUI code that does **non-trivial computation/processing** — the
originals are riddled with it (e.g. `noise_reduction_figure.m` re-derives
baseline wander via `wander_remove`/`mirror`/`middlethird`; `threshold_figure_gui.m`
re-runs peak detection; `speed_graph_gui.m` computes `speed_3d`/`accel_3d`;
`shift_annotations_GUI.m` recomputes the T-peak via `twave_values`). When such
code surfaces:

1. **Stop and report it** (call it out in the session, and note it here in §9 /
   the relevant stage) rather than quietly inlining it in a widget.
2. **Implement it in the right home outside `gui/`** — the natural
   `math/ signal/ annotate/ metrics/ pipeline/` subpackage — behind a clean
   function the GUI merely calls.
3. **Validate it** with its own golden/regression test at a documented tolerance,
   same discipline as every other stage (capture the MATLAB oracle while the
   R2026a trial lasts). The GUI stage only proceeds once the extracted function is
   green.

**Trivial view-layer logic stays in `gui/`** and does *not* need this treatment:
unit conversions for display (ms↔samples, %↔fraction), axis autoscaling, string
formatting/rounding, ±10% padding, marker placement, enable/disable coupling,
theme/color selection, and the widget↔`Annoparams` marshalling in `params.py`.
The line: if it *transforms signal/metric data* or would belong in a scientific
module, it's non-trivial → extract + validate; if it only *presents* already-
computed values, it's view logic → keep it local.

**Replace `guidata`/`handles` with an explicit model + controller.** MATLAB
stashes everything in one `handles` struct rewritten on every callback. The port
splits this into:

- **`AppState`** (`gui/state.py`) — a dataclass holding the data fields that were
  in `handles`: `filename`, `ecg_raw`, `ecg`, `vcg`, `beats`, `medianbeat`,
  `median_vcg`, `beatsig_vcg`, `geh`, `lead_morph`, `vcg_morph`, `beat_stats`,
  `quality`, `correlation_test`, `aps` (Annoparams), `qps` (Qualparams),
  demographics, selection index, etc. All `None` until loaded.
- **`Controller`** (`gui/controller.py`) — the only place that calls the library.
  Owns one `AppState`. Methods: `load()`, `reload()`, `calculate()`, `add_beat()`,
  `delete_beat()`, `shift_fiducial()`, `remove_outliers()`, `export()`, … Each
  mutates `AppState` and emits Qt signals; panels subscribe and redraw. This
  makes the whole app testable headlessly (drive the controller, assert on
  `AppState`) — see §6.

**Proposed `gui/` package layout** (populate incrementally, one stage at a time):

```
gui/
  __main__.py            # python -m braveheart.gui
  app.py                 # QApplication + entry point `braveheart-gui`
  main_window.py         # QMainWindow; assembles the 10 sections
  state.py               # AppState (the view-model)
  controller.py          # the ONLY caller of the headless library
  theme.py               # Palette (light/dark) = the MATLAB `colors` struct
  resources.py           # packaged CSV presets, logo, icon, version
  params.py              # Annoparams <-> widgets: to_annoparams / from_annoparams
  panels/                # the 10 sections as composite widgets
    load_panel.py             # Section 1
    rhythm_panel.py           # Section 2
    annotation_panel.py       # Section 3
    median_panel.py           # Section 4
    display_selector.py       # Section 5
    info_stack.py             # Section 6 (QStackedWidget) + its 5 pages
    figure_bar.py             # Section 7
    beat_editor.py            # Section 8
    removal_panel.py          # Section 9
  plots/                 # reusable canvas widgets (themed)
    mpl_canvas.py  lead_panel.py  median_beats.py  speed_graph.py
    vcg_loop_gl.py  vcg_morph_gl.py  animated_vcg.py  datacursor.py  save_png.py
  dialogs/               # secondary windows
    summary.py  normal_ranges.py  polar_svg.py  twelve_lead.py
    noise_reduction.py  threshold_tuner.py  outlier.py  quality.py
    batch.py  convert.py  ecg_split.py
```

**Chart interaction contract.** Every embedded matplotlib canvas derives from
`mpl_canvas.py` and exposes the same three interactions uniformly, so **no chart
carries its own Save/Pop-Out button and there is no global toolbar**:

- **Right-click → Save as .png** — 600-DPI, light→white swap (`save_png.py`,
  = `save_fig_from_button.m`); default filename = the figure's canonical export
  name. *This is the only Save mechanism* — it replaces every explicit "Save"
  button/checkbox in the MATLAB GUI.
- **Right-click → Pop Out** — reopens the same figure in a resizable standalone
  window (which carries the same menu). Replaces every explicit "Pop Out" button.
- **Mouse pan/zoom** — scroll-wheel zoom + drag-pan (with a modifier key where an
  axis needs disambiguating). Replaces the global figure toolbar (Section 10,
  dropped, below).

The pyqtgraph 3D views (`vcg_loop_gl.py`, `vcg_morph_gl.py`, `animated_vcg.py`)
offer the same three — Save/Pop-Out via their right-click menu, plus native
drag-**rotate** — so the contract is uniform across 2D and 3D.

**Explicitly NOT ported** (MATLAB-GUIDE artifacts; Qt does them natively):

- `darkmode.m` (~400-line `findobj` per-widget recolor loop) + `check_darkmode.m`
  (the `colors` struct + mode detection) — **chrome** theming is a native Qt
  `QPalette` swap under the Fusion style (see A1 / `theme.py`). Only the *plot-
  signifier* RGB values from `check_darkmode.m` (+ the colors MATLAB hardcodes at
  plot sites) are ported, into `theme.py`'s `Palette`, since Qt's palette can't
  reach matplotlib/pyqtgraph content.
- `changeGUIfont.m`, `changeGUIfont_linux.m` — per-OS pixel font hacks → Qt
  layouts + point fonts + DPI scaling handle this.
- `r2025_GUI.m` — ~540 lines of R2025a pixel offsets → irrelevant.
- `center_gui_figure.m` → `QScreen.availableGeometry()` one-liner.
- `move_button.m` / `SizeChangedFcn` → Qt layout managers.
- The 3D "face" orientation inset (`face_figure.m`) — cosmetic; optional, deferred
  to the animation stage, and replaceable by a simple axis triad.
- **Section 10 — the global figure toolbar** (`uitoolbar1`: Pan / Rotate 3D /
  Data-cursor / Zoom-in / Zoom-out / Print). MATLAB's *one toolbar over one figure*
  fights Qt/matplotlib's *one toolbar per canvas*. Pan/zoom/rotate/save/pop-out are
  instead per-canvas via the chart-interaction contract above (+ `mplcursors`
  data-cursor, B1/D1); Print is low-value. So Section 10 is not ported as a
  standalone toolbar (decided in A3a).

---

## 4. Confirmed foundational decisions

1. **Visual fidelity: faithful structure, modern Qt chrome.** Replicate the
   10-section layout, region positions, control groupings, and the distinctive plot
   signifiers (magenta/green `*`, triangle=PVC / circle=outlier, dashed Qon/Qoff/Toff,
   blue-QRS/red-T loops, green/red quality panels) so eye-tests map 1:1 onto MATLAB
   screenshots — but use native Qt styling, **not** pixel-identical GUIDE fonts/colors.
   - **Cosmetic/UX bugs may be fixed** (standing rule). Where the original GUI looks
     quirky, misaligned, or wrong, make the port *better* — the deliberate opposite of
     the compute-core's bit-for-bit quirk-preservation. *Appearance/UX only* — displayed
     values and plotted data still match the library exactly.
2. **3D backend: pyqtgraph GL** (per §2); matplotlib-3D is the fallback only if
   pyqtgraph proves troublesome to package.
3. **Animated VCG: kept** (Stage H4, last); the "face" inset is optional polish.

---

## 5. The MATLAB GUI at a glance (the 10-section map)

The main window is a fixed grid of 10 numbered "Sections" (user guide Ch. 12,
Fig. 2). **Section 6 is a swappable panel** driven by the six Section-5 buttons.

> **Version caveat:** the user guide (and its Fig. 2) documents **v1.5.0**; the
> code we mirror is **v1.8.1**. So treat the guide's *spatial arrangement* as
> approximate — it may have drifted. The **control inventory in the table below is
> from the 1.8.1 `braveheart_gui.m` `handles.*` and is authoritative**; reconcile
> exact placement against the live 1.8.1 app / `braveheart_gui.fig` when laying
> out A2/A3. When code and PDF disagree, the code wins.

| # | Region (screen position) | Contents |
|---|---|---|
| 1 | **Top strip** "Initialize/Load ECG" | format & transform dropdowns, wavelet LP/HP + baseline checkboxes (with computed cutoff Hz), maxBPM/pkthresh, Load/Reload, editable path, Load-Dir + ←/→ + "n/N", pacing-spike sub-box + yellow lightning indicator, Offsets/Filtering/Threshold diagnostic buttons, Batch |
| 2 | **Upper-left plot** "X,Y,Z,VM Leads" | full-length X/Y/Z/VM traces; magenta `*` R-peaks; green `*`+rect selected beat; triangle=PVC / circle=outlier; dashed Qon/Qoff/Toff after Calculate; Export xyz-beats |
| 3 | **Left-center** "Fiducial Point Detection & Annotation" | Auto-Width + %, QRwidth/RSwidth/STstart/STend, Toff-method / alignment / preset dropdowns, **Calculate**, Reset, Import(.anno), Debug/All-Auto, first-pass Med/Min/Max/IQR, baseline_flag/origin_flag, Export .anno + Include-Beats, median-annotator dropdown (Std/NNet/**NNetV2**) |
| 4 | **Lower-left plot** "Median Beats" | X/Y/Z blue + VM red medians, constituent beats black-dotted, `*` at max-VM T; X-Corr readouts; Prob(%)+Counts (green/red); X/Y/Z Stats + Quality buttons; Export xyz-medians |
| 5 | **Center button row** | 6 selectors: Vectorcardiogram / VCG Calculations / Lead Morphology / VCG Morphology / VCG Speed / Utilities |
| 6 | **Center swappable panel** | whichever 6.x page Section 5 selected (details below) |
| 7 | **Upper-right** "View/Save ECG & Figures" | 12L ECG, X,Y,Z VCG, Med. Beats, Summary, Polar SVG, Normal Vals., VCG Loops (each opens a figure + Save .png); Gridlines dropdown |
| 8 | **Right column** "Annotated Beats" + "Selected Beat Viewer" | beat list (Qon,Rpk,Qoff,Toff samples; `#`=PVC `**`=outlier); zoomed selected beat w/ 4 draggable dashed lines (black Qon/green R/blue Qoff/red Toff); Beat-Selection textbox; Update/Prev/Next; Shift-Fiducial block (±1 + Qon/Rpk/Qoff/Toff shift, Median toggle); Remove/Add Beat |
| 9 | **Right, below** PVC/Outlier removal | Remove Outliers + Outlier Data + Cutoff + Auto; X-Corr/RMSE thresholds + Native/PVC radio + PVC Data + Remove PVCs + Auto |
| 10 | **Figure toolbar** | Pan, Rotate, Data-cursor, Zoom-in, Zoom-out, Print |

**Section 6 pages:** 6.1 Vectorcardiogram (3D loop + option checkboxes + view
buttons + Animate + Save), 6.2 VCG Calculations (the ~90-value measurement table
+ export controls), 6.3 Lead Morphology (16-lead R/S/T pop-out + table), 6.4 VCG
Morphology (loop metrics + View QRS/T Loop plane figures), 6.5 VCG Speed
(blanking textboxes + speed/accel graph + popout), 6.6 Utilities (angle
converter, module flags, GPU/CPU, demographics, Safe Mode / Highlight / Error
Logging, info buttons).

> **Selector vs. stack (from the authoritative `braveheart_gui.fig`):** Section 5
> is a row of **six** buttons, but only **five** drive a center-panel page
> (`tab1`–`tab5`). The sixth, **Lead Morphology** (`lead_morph_button`), opens a
> **pop-out figure** (`view_lead_morph_fig.m`), *not* a stacked page — so the center
> `QStackedWidget` holds **5 pages**, and Lead Morphology's figure is built in **G4**.
> The 6.x numbering above is logical page labeling; 6.3 is the pop-out.

**State gate:** Sections 4, 6.x, 8, and most Section-7 figures are **empty until
Calculate runs**. Load only fills Sections 1–2 + signal info.

---

## 6. Cross-cutting testing strategy

**Two oracles per stage — the numeric one is primary because it's automatable.**
The MATLAB GUI renders correctly, so screenshots are a fully reliable visual
oracle; but wherever a value *can* be checked numerically, do that instead of
eyeballing it.

1. **Numeric oracle = the CLI (primary).** Any value shown in the GUI must equal
   `braveheart analyze <file> --format <fmt> [--annoparams ...]` for the same
   input. Add `tests/gui/` that runs the **Controller headlessly**
   (`QT_QPA_PLATFORM=offscreen`), calls `load()` + `calculate()`, and asserts
   `AppState` results equal the CLI CSV row. Automatable, and it should gate every
   stage that displays numbers — the human never eyeballs a number. Independent of
   any GUI rendering.
2. **Plot-data is already golden.** Every plot draws arrays the library produces,
   and those arrays are golden-tested. So a plot's *correctness* is really its
   input data's correctness (checkable) plus its *rendering* (shape/markers/
   colors) — and the human only needs to judge the rendering.
3. **Visual oracle = MATLAB references.** For layout/markers/colors, compare
   against a MATLAB reference captured from the working app (see below). The
   v1.5.0 user-guide figures are a secondary *structural* reference only (see §5
   version caveat).

**Self-render diff (Claude self-check, before human review).** After building a
stage, render the new view offscreen to PNG (`QT_QPA_PLATFORM=offscreen` +
`widget.grab().save()`, or `savefig` for matplotlib figures), then open both that
PNG and the matching `port_feasibility/gui_reference/` shot and compare —
catching gross regressions (missing/misplaced panel, wrong colors, absent
markers) early. It's a coarse structural check, **not** pixel- or number-precise
(numbers stay on oracle 1; small labels verified against code). Reliable for 2D
(Phases A–D + 2D figures); best-effort for pyqtgraph 3D (offscreen GL may need
xvfb/software-GL), where the human review is primary. Never a substitute for the
human's final word.

**⚠ P0 ACTION — capture the MATLAB reference set NOW** (trial expires ~early Aug
2026; unregenerable after). Two capture methods, by figure type:

- **Save `.png` buttons (cleanest, use for every figure that has one).** Summary,
  Normal Values, Polar SVG, and the pop-out figures (VCG loop, VCG morphology,
  Speed) export **standalone 600-DPI PNGs** — the highest-quality references.
- **Screenshots — main-window structure & in-panel plots.** Empty window,
  after-Load, after-Calculate; each Section-6 page; the diagnostic popups
  (Offsets, Filtering, Threshold, Outlier, Quality); the selected-beat editor
  mid-drag; a paced ECG's pacing indicator.

Use **one fixed reference ECG** (a bundled `tests/data/ecg/muse` file) at default
params, plus a second **abnormal** ECG if time allows (abnormal loops/angles
stress the plots differently). Store under `port_feasibility/gui_reference/` with
a short `PROVENANCE.md` (source file, params, MATLAB version, capture method:
save-png vs screenshot). Each stage's eye-test names the specific reference to
compare against.

**Definition of done, every stage:** `ruff` + `mypy src` + `pytest` green
(including any new `tests/gui/` controller assertions), *and* the human confirms
the named eye-test reference matches (or, where no MATLAB reference exists, that
the rendering is plausible against the golden data).

---

## 7. The staged plan

~26 single-session stages in 8 phases (A→H). Dependencies are noted; within a
phase, stages are mostly sequential. Each stage lists **Scope**, **Builds on**,
and **Eye-test** (what the human does + what "pass" looks like). Where a stage
can be partly checked by the numeric oracle, that's called out as **Auto**.

### Phase A — Foundations & static shell

Goal: the app launches and *looks* like BraveHeart, with zero analysis wired.

**✅ Phase A is DONE** (six stages below, collapsed to pointers). It was split by
region — A3a (right column) before A3b (center stack), A3b itself into A3b-1/2/3 —
because Sections 5–10 carried ~2× A2's controls; each half replaced its own
`main_window.py` placeholder. All inventory came from `braveheart_gui.fig`,
reconciled against the live app. Detail: code + comments + git + the §9 log.

- **A1 ✅** — `app.py` + `braveheart-gui` entry, `QMainWindow` + version banner,
  dark/light `theme.py` `Palette`, `resources.py`, empty `AppState`/`Controller`.
- **A2 ✅** — Sections 1–4 inert (`load_`/`rhythm_`/`annotation_`/`median_panel.py`
  + `_widgets.py`); fixed non-resizable ~1648×1011 window (a test guards the budget).
  → **B1** fills Sections 1–2; **C1** reuses its dropdown option-list constants.
- **A3a ✅** — Sections 7–9 inert (`figure_bar.py`, `beat_editor.py`,
  `removal_panel.py`). → **B–D/F/G** wire them.
- **A3b-1 ✅** — Section-5 selector (`display_selector.py`) + Section-6 5-page stack
  (`info_stack.py`) + the three plot-shell pages `vcg_page.py`/`speed_page.py`/
  `morphology_page.py`. → **Phase E** swaps `plot_placeholder`s for real canvases and
  fills `self.readouts` (keyed by MATLAB `*_txt` tags).
- **A3b-2 ✅** — VCG Calculations page `vcg_calc_page.py` (51 values / 11 panels +
  Data Export), on the shared `value_grid`. → **D3** fills it; **H2** wires export.
- **A3b-3 ✅** — Utilities page `utilities_page.py` (9 sub-panels), inert except the
  live Dark-Mode toggle. → **H3** wires it (incl. the deferred `azel2xyz`/spatial-angle
  compute-escape, §3).

### Phase B — Load & display (first "it works")

- **B1 ✅ — File load + signal info + rhythm strip. DONE (2026-07-10).**
  New `plots/` package: `MplCanvas` base (themed OO-matplotlib, `plot_palette`/`_apply_bg`/
  `refresh`/`retheme` hooks; no toolbar/Save/Pop-Out yet → §3 contract deferred to D1/G1) +
  `LeadPanel` (one figure, 4 stacked axes, zero baseline, ±10% autoscale, magenta `*`
  R-peaks). `Controller.load` wired: `ECG12.from_file` → `filter(nan, aps)` →
  `VCG.from_ecg` → `vcg.peaks`, storing `qrs` on `AppState` (new field) so the panel
  never recomputes; `Annoparams()` defaults (widget marshalling = C1). `LoadPanel`
  Load → `QFileDialog` → refreshes freq/#samples/dur/1-samp + path + counter.
  `MainWindow._apply_theme` reties the canvas. `conftest.py` pins `QT_API=pyside6`.
  **Display polish (eye-test round, 2026-07-11):** thin traces (lw 0.6); theme-aware axis
  chrome (spines/ticks/numbers = `vert_lines`, white in dark); per-chart sample-number
  x-ticks (independent axes, `nbins=10` → every 500, like MATLAB's 4 separate axes);
  **fractional-DPI edge-gap fix** — `MplCanvas.paintEvent` overpaints the outer
  `_EDGE_COVER_PX`=2 px with `fig_bg` after the figure draws, hiding the stale multicolor
  strip matplotlib leaves at the canvas's last device column on scaled displays (can't
  repro headless: offscreen forces dpr=1; proved the paint path via a forced wide cover).
  Tests: numeric-oracle load (example1.xml = 500 Hz/5000/10 s/2 ms), artist-count +
  pixel-color + per-axis-tick + chrome-color + edge-cover checks; 502 green. Human eye-test
  = confirm Section-2 traces/stars vs MATLAB + edge strip gone on a scaled display (open).
  → **B2** wires Reload/Load-Dir/pacing; **D1** swaps `vcg.peaks` for `beats_final`.

- **B2 ✅ — Load-Dir browsing, Reload, pacing indicator, Safe Mode. DONE (2026-07-12).**
  `Controller` refactored around a shared no-emit `_process(path, fmt, *, cwt)` (the B1
  lightweight path + detection-only pacing) with each public intent emitting `state_changed`
  once: `load(..., load_dir, cwt)` builds the same-extension alphabetized `file_list` +
  `file_index` (`_sibling_files`); `reload(path, fmt, cwt)` reprocesses the (editable) path box
  in place (no-op on empty, no `batch_calc`); `next_file`/`prev_file` bounds-guarded neighbor
  reprocess; `set_safe_mode` (no emit). New `AppState` fields `lead_ispaced`/`ecg_format`/
  `file_list`/`file_index`/`safe_mode`. **Pacing indicator = compute-at-load:** when CWT Spike
  Filter is on (and not Safe Mode) `_process` runs the golden-tested
  `find_and_interpolate_pacing_spikes_12L` standalone (detection only — interpolation/re-filter
  stays in D1), and `LoadPanel._refresh_pacing` renders the 3-state `⌁` glyph (yellow≥threshold /
  grey 0<sum<thr / blank) + lead count from `state.lead_ispaced` vs `aps.pacer_spike_num`.
  **Safe Mode** = the Utilities-page `safemode_check` (its one cross-stage reach:
  `toggled → controller.set_safe_mode`) forces `pkthresh=10` + disables interpolate/spike/CWT and
  skips pacing detection. `LoadPanel` wires Reload/←/→/`path_edit.returnPressed` (all via a shared
  `_guarded` error dialog) and drives the `# n / N` counter + arrow enable-state from the state.
  Indicator colors are view-layer literals (`#FFFF00`/`#aaaaaa`), **not** `Palette` (which is
  RGB floats for canvas content only). Verified fixtures: `example4.xml` → sum 11 ≥ 2 (yellow),
  `example1.xml` → sum 0 (blank). No compute-escape / new golden needed (pacing fn already golden
  in `tests/signal/test_pacing.py`, reused as the GUI numeric oracle). 519 tests green (18 new).
  → **C1** marshals the filtering/pacing edit widgets; **D1** swaps `_process` for `batch_calc` +
  authoritative `lead_ispaced`. Human eye-test (folder cycle + paced yellow vs MATLAB) still open.
  **Builds on:** B1.
  **Eye-test:** point at a folder, cycle files with arrows (each redraws);
  pacing indicator matches MATLAB on a paced ECG; Safe Mode loads + draws without
  computing.

- **B3 ✅ — Load/Reload runs the full `batch_calc` (parity with MATLAB Load). DONE (2026-07-13).**
  `Controller._process` split into two branches: **Safe Mode** keeps the B1/B2 lightweight
  `filter → VCG → peaks` path (MATLAB stops before `batch_calc`, `:3516`); the **normal path** now
  calls `batch_calc(ecg_raw, calc_aps, Qualparams())` wholesale and displays straight off the
  batchout — `filtered_ecg` (→ `state.ecg`), `filtered_vcg` (→ `state.vcg`, already
  baseline-corrected + CWT/width-spike-handled), `beats_final.QRS` as intp (→ `state.qrs`, R-peak
  stars), `lead_ispaced` (→ pacing indicator, collapsing B2's standalone detector), and `hr_orig`
  (→ new `AppState.hr`, **stored only** — no visible widget; MATLAB's `hr_txt` is a hidden `.fig`
  control the live app never renders, so there was never an HR readout to port). Outlier/PVC removal
  + debug disabled (`:3429-3431`) on a `dataclasses.replace` **copy**, so `state.aps` keeps the true
  widget values (C1 round-trip invariant intact). Fixes the default-case gap: `baseline_correct_flag`
  defaults on, so Load now draws the baseline-shifted trace. **No `load_panel.py` change** —
  `_refresh_pacing` already blanks the width-filter all-`-1` sentinel (negative sum, = MATLAB's
  `sum >= 0` guard `:3556`). No new golden (`batch_calc`/`baseline_shift` already golden; reused as
  the GUI oracle). 533 tests green (+2 controller: `state.vcg == batch_calc().filtered_vcg` numeric
  oracle + baseline-toggle diff; reworked `test_pacing_skipped_when_cwt_off` →
  `test_cwt_off_uses_width_filter_pacing` for the now-live width-filter sentinel path). Human eye-test
  (baseline toggle / CWT traces / folder cycle vs MATLAB) still open. → **D1** reuses this exact
  machinery, adding `module_output` + the median/beat/metric panels on top.
  **Original decision (2026-07-13, user-confirmed):** the port's Load/Reload will **call the full
  `batch_calc(ecg_raw, aps, qps)` wholesale**, exactly as MATLAB's `reload_Callback`
  (`braveheart_gui.m:3528`) — *not* a piecemeal replication of individual pipeline steps in the
  controller. This is the faithful, zero-replication, fully-golden-covered port, and it inherently
  closes every current Load-display gap at once (baseline correction, CWT/width spike handling,
  R-peak source, HR, pacing).
  **Scope:** replace the guts of the **non-Safe-Mode** branch of `Controller._process` (the B1/B2
  lightweight `filter → VCG → peaks` path) with a `batch_calc` call, mirroring MATLAB Load:
  - **Disable outlier + PVC removal for this call** (`aps.outlier_removal = 0`,
    `aps.pvc_removal = 0`, also `aps.debug = 0`) — MATLAB `:3429-3431`. Load never cleans beats;
    artifact removal (and its auto/loop-guard machinery) stays a Calculate concern (D1 / F4).
  - **Display straight off the batchout:** traces = `batchout.filtered_vcg` (`:3532`; already
    baseline-shifted when `baseline_correct_flag` is on — the default), R-peak stars =
    `batchout.beats_final.QRS` (`:3652`), HR = `batchout.hr_orig`, pacing = `batchout.lead_ispaced`.
  - **Collapse the B2 standalone pacing detector** — the `find_and_interpolate_pacing_spikes_12L`
    call currently inside `_process` becomes redundant; read `lead_ispaced` (which also carries the
    width-filter all-`-1` sentinel) directly off the batchout.
  - **Keep the metric tail undisplayed:** the state gate is unchanged — Load stores only what it
    draws; Sections 4 / 6.x / 8 and the metric tables stay empty until Calculate (D1).
  - **Safe Mode keeps its lightweight filter-only branch** — MATLAB explicitly stops *before*
    `batch_calc` in Safe Mode (`:3516-3518`) so a broken ECG can still be visualized.
  **Accepted tradeoff:** this faithfully reproduces MATLAB's *redundant* heavy compute —
  `batch_calc` runs annotation + median + NNetV2 + quality on **every Load and every ←/→ file
  step**, discarding all but the display outputs (MATLAB's own comment, `:3525-3526`, admits Load
  runs it "only to calculate the HR"). Chosen for full compatibility + zero replication over a
  lighter display-only path. If directory browsing feels sluggish in the eye-test, §4 permits a
  later efficiency pass (a lighter compute entry point) — but ship faithful first.
  **Why it matters even by default:** `baseline_correct_flag` defaults to **1**, so B1/B2's Load
  currently draws the *un*-baseline-shifted VM trace on every file; wholesale `batch_calc` fixes
  this inherently.
  **No new compute:** `batch_calc` (full-pipeline goldens, `tests/pipeline/test_stage11.py`) and
  `baseline_shift` (`tests/core/test_vcg.py`) are already golden — B3 is pure controller rewiring.
  **Builds on:** B2, C1 (needs the real param boxes so the widgets drive `aps`).
  **→ D1** reuses this exact machinery, adding `module_output` + the median / beat-list / metric
  panels on top of the batchout Load already produces.
  **Eye-test:** toggle **Baseline Correct** off + Reload → the VM trace shifts vs the default like
  MATLAB; a CWT-on Load shows spike-removed/interpolated traces immediately (no Calculate).
  **Auto:** `state.vcg` equals `batch_calc(ecg_raw, aps, qps).filtered_vcg` (removal flags off) for
  the file + params — a direct controller assertion.

> **⏳ B3 detail — decided 2026-07-13 (supersedes the 2026-07-12 "piecemeal minimal-fix" framing).**
> The root gap: MATLAB's Load (`reload_Callback`, `braveheart_gui.m:3247`) runs the **full
> `batch_calc`** (`:3528`) and displays `batchout.filtered_vcg` (`:3532`) + `beats_final.QRS`
> (`:3652`), whereas the port's Load/Reload uses the deliberately lightweight `Controller._process`
> (`from_file → filter → VCG.from_ecg → peaks`, B1/B2) and skips every post-filter step — so any
> widget whose effect lives inside `batch_calc` is inert at Load in the port. **Resolution:** call
> `batch_calc` wholesale (scope above), with outlier/PVC removal disabled (`:3429-3431`), not
> per-flag patches. *Citation fix:* the earlier note cited `:858`, which is inside
> `calculate_Callback`, **not** Load — the authoritative Load references are
> `:3247`/`:3528`/`:3532`/`:3652` (+ removal-disable `:3429-3431`, Safe-Mode stop `:3516`).

### Phase C — Parameters marshalling

- **C1 ✅ — `Annoparams` ↔ widgets round-trip. DONE (2026-07-12).**
  New `gui/params.py` = the port of `pull_guiparams.m` / `push_guiparams.m`:
  `to_annoparams(load, annot, removal, *, base=None)` (copies `base` via
  `dataclasses.replace`, then overrides every widget-backed field — non-widget fields
  [`MF_width`/`pacer_mf`/`cov_mf`/`cov_thresh`/`shiftq`/`shiftt`/`gpu_setting`/
  `blanking_window_q,t`] carried through, exactly like `pull_guiparams` rebuilds from a
  fresh `Annoparams`) + `from_annoparams(aps, …)`. Covers **all 38 widget-backed fields**
  across Sections 1/3 **and 9** (the removal panel holds `pvcthresh`/`rmse_pvcthresh`/
  `modz_cutoff`/`keep_pvc`/`outlier_removal`/`pvc_removal`). Load-bearing encodings
  preserved: `pvcthresh = %/100`; `baseline_flag`/`origin_flag` display→enum maps (built
  from the panel constants + MATLAB value order); `pacer_zpk` dual type (number-or-str,
  `# type: ignore[assignment]`); Kors/Dower, Tend, align, wavelet-name verbatim.
  **Two deliberate deviations from MATLAB (§4):** (1) `wavelet_level_highpass` is the
  combo's **direct value 6–14**, not MATLAB's `index+5` — identical library semantics,
  simpler; (2) the median-annotation dropdown is **NNetV2/Std only** — "NNet" (V1/FSST)
  is not ported, so it's removed from `MEDIAN_ANNO` (and its A2 panel test).
  **Wiring:** `Controller` gains `set_params_provider(fn)`; `_build_aps` sources its base
  from the provider when set (else `Annoparams()`, so bare/headless Controllers still
  work), Safe Mode still overriding on top; the `_process` pacing gate now keys on
  `aps.cwt_spike_removal`. `MainWindow` registers one provider lambda over its three
  panels. **Fixed an A2 default mismatch:** `width_filter_check` (`spike_removal`) now
  defaults **checked** to match `Annoparams.spike_removal == 1` (what `batch_calc`/B1/B2
  already compute) — required for `widgets == Annoparams()`. `from_annoparams`'s GUI
  triggers Reset/Preset are C2 (Import → F2, needs the `ovrbeats` path); C1 delivers +
  tests the write path but only wires the read path into load. 530 tests green (+11 `tests/gui/test_params.py`: defaults +
  push/pull + loaded-`.anno` round-trips, per-quirk `# MATLAB-parity` units, controller
  numeric-oracle [edited widget → `state.aps`] + Safe-Mode-override).
  **Builds on:** A2, B2.
  **Eye-test (open, needs the app):** on launch every widget shows the `Annoparams()`
  default; edit a param then Reload and confirm the new value is used.

- **C2 ✅ — Enable-coupling, presets, Reset, demographics. DONE (2026-07-13).**
  **Wavelet enable-coupling** (`load_panel.refresh_filter_enable`, = MATLAB
  `wavelet_filter_box_Callback`/`_lf_Callback`): each LP/HP checkbox `.toggled` greys
  its own type+level dropdowns; synced at construction. **Auto-Width coupling** folded
  in (`annotation_panel.refresh_autowidth_enable`, = `autocl_checkbox_Callback`):
  Auto-Width on → QR/RS width edits grey, `% Rpeak` edit live; off → reverse.
  **Presets** (`MainWindow._apply_preset`, = `preset_fidpts_Callback`): the
  `preset_combo.activated[int]` pushes `resources.search_presets()[i]`'s six values
  onto the two panels (`pkthresh`/`maxBPM` on load, the four widths on annot); wired to
  `activated` (user-only) so Reset's programmatic index change doesn't re-apply.
  **Reset** (`MainWindow._on_reset`, = `reset_Callback`): `from_annoparams(Annoparams())`
  (C1's first live consumer) → re-sync both couplings → `preset_combo` index 0.
  *Deliberate deviation (§4):* MATLAB's extra force-`Enable`-`on` block skipped — nothing
  in the port disables those controls. **Demographics** wired as a **reusable, format-
  agnostic loader capability** (per user request, not a caller-side format switch): new
  leaf `io/demographics.py` (`EcgDemographics` age/sex/race, all default `"N/A"`);
  `musexml.load_demographics` reads `<PatientDemographics>` `PatientAge`/`Gender`/`Race`;
  `FormatSpec` gains an optional `demographics` callable discovered via
  `getattr(mod, "load_demographics", None)`, and `registry.load_demographics(path, fmt)`
  is the one entry point (loaders without the capability → all-`N/A` default, =
  `xml_demographics.m`'s `otherwise`). `Controller._process` stores
  `state.file_demographics` on every load; `MainWindow._refresh_demographics` pushes it
  onto the Utilities widgets via `gui/demographics.apply_demographics` (string-matched
  sex/race maps, BMI always `N/A`). `gui/demographics.pull_demographics`
  (widgets→numeric `Demographics` flags, = `pull_gui_demographics.m`) implemented+tested
  now; its `state.demographics` wiring is deferred to **D3** (its `NormalVals` consumer).
  Synthetic MUSE fixture `tests/data/ecg/demographics/example_demographics.xml`
  (= `example1.xml` + injected demographics), kept **outside** `MUSE_DIR` so the
  corpus-iterating file-list test still sees exactly 4 files. 575 tests green (+42:
  `tests/io/test_demographics.py`, `tests/gui/test_demographics.py`,
  `tests/gui/test_param_interactions.py`).
  **Builds on:** C1, B1.
  **Eye-test (open, needs the app):** unchecking Wavelet Low Pass greys its dropdowns;
  Reset returns every field to default; loading the synthetic MUSE XML fills the
  demographics fields (a bundled de-identified example → all N/A).

### Phase D — Calculate & results

- **D1 — Calculate driver + median-beat panel.**
  **Scope:** Calculate → `batch_calc(ecg_raw, aps, qps)` → `module_output` (gated
  by the three module flags) → store in `AppState`; draw Section-4 median panel
  (= `display_medianbeats.m`): X/Y/Z blue + VM red medians, constituent beats
  dotted, dashed Q/S/Tend, blue `*` at T-peak; X-Corr + Prob readouts.
  **Builds on:** B1, C1.
  **Eye-test:** Calculate → median panel matches MATLAB Section 4. **Auto:**
  X-Corr, Prob, and the median fiducials equal the CLI output for the file.

- **D2 — Beat list + fiducial overlays + quality panels.**
  **Scope:** populate Annotated-Beats list (Qon/R/Qoff/Toff, `#`/`**` markers);
  draw per-beat dashed Qon/Qoff/Toff + magenta R stars + PVC-triangle /
  outlier-circle glyphs on the rhythm strip (= `show_fiducialpts_gui.m` +
  `graph_outliers_pvcs.m`); color quality Prob/Counts panels green/red
  (= `update_gui_quality.m`).
  **Builds on:** D1.
  **Eye-test:** after Calculate, the beat list, rhythm-strip overlays, and
  green/red quality panels match the MATLAB screenshot. **Auto:** the list's
  fiducial samples equal `AppState.beats`.

- **D3 — VCG Calculations table (all ~90 values + arrows).**
  **Scope:** fill Section-6.2 from `geh`/`beat_stats`/`vcg_morph`/`correlation`
  (= `update_gui_values.m`), computing JT + QTc(B/F); append ↑/↓ out-of-range
  arrows via `NormalVals`/`AbnormalVals`, gated by the Highlight checkbox.
  **Builds on:** D1, C2 (demographics).
  **Eye-test:** every metric matches, and arrows appear when Highlight is on.
  **Auto (primary):** the whole table equals the CLI `analyze` CSV row — a direct,
  precise check for ~90 numbers.

### Phase E — VCG 3D, morphology & speed

- **E1 — Static 3D VCG loop.**
  **Scope:** `vcg_loop_gl.py` (pyqtgraph GL): blue QRS loop (Q:S) + red T loop
  (S+1:end), yellow QRS-End dot, origin dot, X/Y/Z labels, default `view(23,-45)`,
  Square-Axes toggle, mouse rotate (= `plot_vcg_gui.m` `plot_loops` branch only).
  **Builds on:** D1.
  **Eye-test:** loop shape + orientation match the MATLAB Vectorcardiogram
  screenshot; rotates smoothly.

- **E2 — VCG loop overlay options.**
  **Scope:** the checkbox-driven overlays — Propagation (green/yellow start dots),
  Vectors (peak solid + area dotted, QRS blue / T red / SVG green), Speed
  (jet-colored segments + colorbar), Legend, Axes-at-Origin. (Pop-Out + Save .png
  come from the §3 chart-interaction contract, not per-view buttons.)
  **Builds on:** E1.
  **Eye-test:** each checkbox adds the correct overlay matching MATLAB; right-click
  → Save writes a 600-DPI PNG.

- **E3 — VCG Speed graph.**
  **Scope:** `speed_graph.py` dual-axis (= `speed_graph_gui.m`): VM (left) + speed
  (right, red), color-coded Q/S/Tend verticals (Qon=0 ms), fastest-segment
  diamonds (QRS black / T green), dV/dt acceleration overlay + orange/purple
  markers, gray blanking bands, 50 ms ticks. (Pop-Out + Save via the §3 contract.)
  **Builds on:** D1.
  **Eye-test:** matches MATLAB Speed figure; dV/dt toggle adds acceleration;
  editing blanking textboxes shifts the gray bands.

- **E4 — VCG Morphology plane.**
  **Scope:** `vcg_morph_gl.py` (= `vcg_loop_fig_GUI.m`): green translucent
  best-fit plane (`plane_svd`), black primary loop / gray secondary / red
  projected loop, optional RGB basis vectors, View-QRS-Loop / View-T-Loop
  buttons, Legend/Square-Axes/Show-Basis checkboxes. (Metrics already shown in D3.)
  **Builds on:** E1.
  **Eye-test:** matches the MATLAB VCG-Morphology QRS/T figures.

### Phase F — Interactive beat editing (hardest)

- **F1 — Selection + Selected-Beat Viewer (read-only).**
  **Scope:** listbox select + Prev/Next → zoomed selected beat with 4 colored
  fiducial lines + Beat-Selection textbox showing `[Qon Rpk Qoff Toff]`; green
  highlight on rhythm + median panels. No mutation. (= `activebeats_list_Callback`
  read path.)
  **Builds on:** D2.
  **Eye-test:** selecting a beat highlights it everywhere and shows the correct
  four samples.

- **F2 — Delete / Add / Update beat (textbox) + recompute.**
  **Scope:** Delete (`Beats.delete`), Add (`Beats.add` from the 4-number textbox),
  Update (`Beats.change`); each → `find_outliers`/`find_pvcs` → full
  `batch_calc(ovrbeats=beats)` + `module_output` → redraw (= `delete_beat_GUI.m`,
  `add_beat_GUI.m`, `update_select_beat_GUI.m` + their wrappers). Reproduce the
  stale-selection guard after batch delete. **Also: Import (.anno)** — the Section-3
  `import_button` (= `import_fidpts_button_Callback`): file dialog → `Annoparams.from_file`
  (returns aps + optional beats) → `from_annoparams` push; if the file carries beats,
  `batch_calc(ovrbeats=beats)` + `module_output` (the same path as Add), else params-only.
  Disable outlier/PVC removal + uncheck All-Auto (`braveheart_gui.m:2644-2647`). Lands here
  because it reuses this stage's `ovrbeats` machinery.
  **Builds on:** F1, D1.
  **Eye-test:** delete removes a beat and metrics update; add/update via textbox
  insert/replace and re-sort; deleting the last beat doesn't crash. **Auto:**
  post-edit metrics equal the CLI with the same manual `.anno`.

- **F3 — Shift fiducials (buttons; individual + median).**
  **Scope:** ±1 nudges + Qon/Rpk/Qoff/Toff shift-by-N (= `shift_annotations_GUI.m`
  + wrapper). Median mode shifts `medianbeat` **and recomputes T-peak** via
  `twave_values` (numeric-parity-sensitive); individual mode shifts all beats +
  re-averages. Preserve the button→fiducial name mapping (Qoff→`S`, Toff→`Tend`).
  **Builds on:** F2.
  **Eye-test:** shift buttons move the chosen fiducial; median mode's T-peak
  follows; individual mode re-averages. **Auto:** shifted-median metrics equal
  the CLI equivalent.

- **F4 — Remove Outliers / Remove PVCs (+ Auto).**
  **Scope:** batch-delete flagged beats (= `remove_outliers_GUI.m`,
  `remove_pvcs_GUI.m`), the `removed`-return gating, QRS-location accumulation
  (for the summary figure), and the loop-prevention (`aps.pvc_removal=0`/
  `outlier_removal=0` before the wrapper's `batch_calc`); Auto checkboxes run it
  on Calculate.
  **Builds on:** F2.
  **Eye-test:** `**`/`#` beats disappear on click; Auto removes them during
  Calculate; running twice accumulates without an infinite loop.

- **F5 — Draggable fiducial lines.**
  **Scope:** in the Selected-Beat Viewer, 4 movable bounded `pg.InfiniteLine`s
  (bounds `[Qon-50, Toff+50]`, snap to integer sample) whose
  `sigPositionChangeFinished` writes back into the textbox; **commit via the
  Update button** (reuse F2) — deliberately keep the drag→textbox→Update
  decoupling (= `draggable.m` + `update_drag_*`, `braveheart_gui.m:1099-1102`).
  R-peak marker uses its 2nd X-coordinate.
  **Builds on:** F1, F2.
  **Eye-test:** dragging a line moves it (snapped, within bounds), updates the
  textbox; Update commits + recomputes; matches the MATLAB drag screenshot.

### Phase G — Secondary figures & reporting

- **G1 — Section-7 viewers + Save-PNG helper.**
  **Scope:** finalize `save_png.py` (the §3 contract's Save backend); wire 12-Lead
  ECG, X,Y,Z VCG, Median Beats figures + gridlines dropdown (All/Maj/Min/None).
  Each opens in its own window; Save/Pop-Out come from the contract.
  **Builds on:** B1, D1.
  **Eye-test:** each figure matches MATLAB; right-click → Save writes a 600-DPI PNG;
  gridlines dropdown changes the grid.

- **G2 — Summary figure (main report).**
  **Scope:** `summary.py` (= `summary_figure.m`): 7-row layout — median VCG beat +
  Qon/Qoff/Tend markers + ±0.05 mV lines + text block (X/Y/Z corr, Prob, QRS, QT),
  then X/Y/Z/VM rhythm strips with R-peaks + PVC/Out labels. (Save via §3 contract,
  default name `<name>.png`.)
  **Builds on:** D2, F4 (uses accumulated PVC/outlier locations).
  **Eye-test:** matches MATLAB summary. **Auto:** the text-block numbers equal the
  CLI output (highest parity risk of the figures).

- **G3 — Normal Values + Polar SVG figures.**
  **Scope:** `normal_ranges.py` (= `normal_range_figure.m`, 2×5 mixed polar/linear
  vs `NormalVals` bands, abnormal in red, `<name>_normal_ranges.png`) and
  `polar_svg.py` (= `polar_figures.m`, 1×4 SVG/QRS/T frontal+transverse + QRST
  angle, `<name>_polar_svg.png`). Both need demographics + `NormalVals`.
  **Builds on:** D3, C2.
  **Eye-test:** patient values vs normal bands match MATLAB for the given
  demographics; out-of-range in red.

- **G4 — Lead Morphology pop-out.**
  **Scope:** Section-6.3 pop-out (= `lead_morph` display): R/S/T amplitudes for all
  16 leads (mV) + QRS frontal axis + values table.
  **Builds on:** D3.
  **Eye-test:** table matches MATLAB. **Auto:** equals the CLI lead-morphology
  columns.

### Phase H — Diagnostics, utilities, animation, export, polish

- **H1 — Diagnostic popups.**
  **Scope:** Noise Reduction (= `noise_reduction_figure.m` — raw-vs-filtered 12L
  overlay + baseline-wander trend + HF/LF pass-fail bars), Threshold tuner
  (= `threshold_figure_gui.m` — re-runs peak detection, refractory windows),
  Outlier (= `outlier_figure.m`), Quality (= `quality_figure.m`, 15-cell
  dashboard). All view-only; all call the library (`noise_test`,
  `findpeakswavelet`, `find_outliers`).
  **Builds on:** B1, D2.
  **Eye-test:** each popup matches its MATLAB screenshot; the threshold tuner's
  peaks track the pkthresh/maxBPM controls.

- **H2 — Export.**
  **Scope:** results CSV/XLSX (append), `.mat` signals, median + XYZ waveform
  exports, `.anno` export (+ Include-Beats), note field, "Success!" indicator
  (= `export_button_Callback` → `AnnoResult.export_*`).
  **Builds on:** D3.
  **Eye-test:** "Success!" appears; a second export to the same file appends.
  **Auto (primary):** the exported CSV is byte-identical to `braveheart analyze`
  for the same file + params.

- **H3 — Utilities panel (Section 6.6).**
  **Scope:** magnitude/azimuth/elevation → Cartesian converter + Calculate-Angle;
  module-flag checkboxes (gate D-phase modules); GPU/CPU dropdowns + core count;
  demographics View-Data chart; Safe Mode / Highlight / Error-Logging checkboxes;
  info buttons (User Manual, Equations, Variables, Check Updates).
  **Builds on:** A3b-3 (Section 6.6 shell), D3.
  **Eye-test:** the angle converter computes correctly; toggling a module flag
  then Calculate hides/shows that module's results.

- **H4 — Animated VCG.**
  **Scope:** `animated_vcg.py` (= `plot_animated_VCG.m`): 3×5 grid (GL 3D loop + 3
  projection walls + 3 traces), QTimer-driven moving dot + synchronized
  shadows/drop-lines/markers, Step control, Play, Save AVI (imageio-ffmpeg). Face
  inset optional.
  **Builds on:** E1.
  **Eye-test:** the dot traverses the loop with all seven panels synchronized;
  Play resets to sample 1; Save produces a playable video.

- **H5 — Batch/convert/split dialogs, shortcuts, final polish.**
  **Scope:** Section-1 Batch → folder picker + output checkboxes → `run_batch`;
  Convert-ECG + ECG-Splitter dialogs; keyboard shortcuts (Ctrl+E/S/L/R/B, Ctrl+←/→
  file, Ctrl+↑/↓ beat, Ctrl+D delete, Ctrl+A All-Auto); window centering; final
  theming/spacing pass.
  **Builds on:** H2.
  **Eye-test:** batch on a folder produces the same CSVs as `braveheart batch`;
  all shortcuts fire their actions. **Auto:** batch output equals the CLI batch
  output.

---

## 8. Stage summary

| Stage | One-liner | Depends on | Primary check |
|---|---|---|---|
| A1 | app skeleton, theme, resources, view-model | lib | eye + unit |
| A2 | static layout, Sections 1–4 (inert) | A1 | eye |
| A3a | static layout, Sections 7–9 (right column, inert) ✅ | A2 | eye |
| A3b-1 | static layout: selector + stack scaffold + 3 plot-shell pages (6.1/6.5/6.4, inert) ✅ | A3a | eye |
| A3b-2 | static layout: VCG Calculations page (6.2, 51 values, inert) ✅ | A3b-1 | eye |
| A3b-3 | static layout: Utilities page (6.6, inert; Dark Mode live) ✅ | A3b-1 | eye |
| B1 | load + signal info + rhythm strip ✅ | A2 | eye + auto |
| B2 | Load-Dir, Reload, pacing indicator, Safe Mode ✅ | B1 | eye + auto |
| B3 | Load/Reload runs full `batch_calc` wholesale (PVC/outlier removal off), = MATLAB Load ✅ | B2,C1 | eye + auto |
| C1 | Annoparams ↔ widgets round-trip ✅ | A2 | **auto** |
| C2 | enable-coupling, presets, Reset, demographics ✅ | C1,B1 | eye |
| D1 | Calculate driver + median panel | B1,C1 | eye + auto |
| D2 | beat list + fiducial overlays + quality panels | D1 | eye + auto |
| D3 | VCG Calculations table (~90 values + arrows) | D1,C2 | **auto** |
| E1 | static 3D VCG loop | D1 | eye |
| E2 | loop overlay options | E1 | eye |
| E3 | speed graph | D1 | eye |
| E4 | VCG morphology plane | E1 | eye |
| F1 | selection + selected-beat viewer (read-only) | D2 | eye |
| F2 | delete/add/update beat + Import(.anno) + recompute | F1,D1 | eye + auto |
| F3 | shift fiducials (individual + median) | F2 | eye + auto |
| F4 | remove outliers / PVCs (+ auto) | F2 | eye |
| F5 | draggable fiducial lines | F1,F2 | eye |
| G1 | Section-7 viewers + Save-PNG helper | B1,D1 | eye |
| G2 | summary figure | D2,F4 | eye + auto |
| G3 | normal values + polar SVG | D3,C2 | eye |
| G4 | lead morphology pop-out | D3 | eye + auto |
| H1 | diagnostic popups (noise/threshold/outlier/quality) | B1,D2 | eye |
| H2 | export (CSV/XLSX/MAT/anno) | D3 | **auto** |
| H3 | utilities panel | A3b-3,D3 | eye |
| H4 | animated VCG | E1 | eye |
| H5 | batch/convert/split + shortcuts + polish | H2 | eye + auto |

**Critical path to a usable app:** A1→A2→A3a→A3b-1→A3b-2→A3b-3→B1→C1→D1→D2→D3 gives *open → set
params → calculate → read all metrics* (the core clinical loop). E/F/G/H then add
visualization, editing, figures, and utilities and can be reordered by priority.

---

## 9. Change log

Terse ledger — one entry per stage. Load-bearing decisions live in the plan body
(§3/§5/§7); completed-stage detail lives in the code, its comments, and git.

- **C2 — DONE (2026-07-13).** Enable-coupling + presets + Reset + demographics. Wavelet
  LP/HP checkboxes gate their type+level dropdowns (`load_panel.refresh_filter_enable`);
  Auto-Width gates QR/RS vs the `%` edit (`annotation_panel.refresh_autowidth_enable`).
  `preset_combo.activated` pushes a `search_presets.csv` row across both panels
  (`MainWindow._apply_preset`); Reset (`_on_reset`) pushes `Annoparams()` via C1's
  `from_annoparams`, re-syncs the couplings, resets the preset index (MATLAB's extra
  force-enables skipped — §4, nothing disables them here). **Demographics as a
  format-agnostic loader capability** (user-requested architecture): new leaf
  `io/demographics.py` (`EcgDemographics`), `musexml.load_demographics`
  (`<PatientDemographics>` age/sex/race), `FormatSpec.demographics` via `getattr` +
  `registry.load_demographics(path, fmt)` dispatch (no-capability → all-`N/A` default),
  re-exported from `io/__init__`. `Controller._process` stores `state.file_demographics`;
  `MainWindow._refresh_demographics` → `gui/demographics.apply_demographics` fills the
  Utilities widgets (BMI always N/A). `pull_demographics` (widgets→flags) built+tested,
  its `state.demographics` consumer deferred to D3. Synthetic fixture under
  `tests/data/ecg/demographics/` (outside `MUSE_DIR`). No new compute golden (the MUSE
  tag read is trivial IO; oracle = authored fixture + de-identified examples → N/A).
  575 tests green (+42). **Import (.anno) is NOT in C2** — reassigned to F2 (it needs the
  `ovrbeats` batch_calc path); the `import_button` stays inert until then. Human eye-test
  (greying / Reset / demographics fill vs MATLAB) still open.
- **B3 — DONE (2026-07-13).** Load/Reload now runs the full `batch_calc` wholesale. `_process` split:
  Safe Mode keeps the B1/B2 lightweight `filter → VCG → peaks` path (`:3516`); normal path calls
  `batch_calc(ecg_raw, calc_aps, Qualparams())` and displays `filtered_ecg`/`filtered_vcg`/
  `beats_final.QRS`(→intp)/`lead_ispaced`/`hr_orig` off the batchout. Outlier/PVC/debug disabled on a
  `dataclasses.replace` copy (`:3429-3431`) so `state.aps` keeps widget values (C1 invariant). New
  `AppState.hr` (stored only — MATLAB `hr_txt` is a hidden `.fig` control the live app never renders,
  confirmed by user; no visible readout ported). B2's standalone pacing detector collapsed into
  `batchout.lead_ispaced`; `_refresh_pacing` needed no change (already blanks the width-filter all-`-1`
  sentinel via the negative-sum branch, = MATLAB `:3556`). Fixes the default gap: `baseline_correct_flag`
  defaults on, so Load now draws the baseline-shifted trace. No new golden. 533 tests green (+2 new
  controller tests; reworked one pacing test for the now-live width sentinel). D1 reuses this machinery.
- **B3 — SCOPED (2026-07-13, planning; superseded by the DONE entry above).** Settled the Load/Reload approach after
  a code audit: call the **full `batch_calc` wholesale** with outlier/PVC removal disabled
  (`braveheart_gui.m:3429-3431`), mirroring MATLAB `reload_Callback:3528` — display
  `filtered_vcg`/`beats_final.QRS`/`hr_orig`/`lead_ispaced` off the batchout; the B2 standalone
  pacing detector collapses into `batchout.lead_ispaced`; Safe Mode keeps its lightweight
  filter-only branch (`:3516`). Chosen over a lighter display-only path for **full compatibility +
  zero replication** (accepts MATLAB's redundant per-load NNetV2/quality compute — its own comment
  `:3525-3526` admits Load runs `batch_calc` "only to calculate the HR"; §4 allows a later
  efficiency pass if browsing lags). Verified this fixes a **default-case** gap: `baseline_correct_flag`
  defaults on, so B1/B2's Load currently draws the un-baseline-shifted VM trace on every file.
  Corrected the prior note's wrong `:858` citation (that line is `calculate_Callback`, not Load).
  No new compute — `batch_calc`/`baseline_shift` already golden. D1 reuses the same machinery.
- **C1 — DONE (2026-07-12).** `Annoparams` ↔ widgets round-trip. New `gui/params.py`
  (`to_annoparams`/`from_annoparams` = `pull_guiparams.m`/`push_guiparams.m`) marshals all
  38 widget-backed fields across Sections 1/3/**9**; non-widget fields carried through from
  `base` (default `Annoparams()`, exact `pull_guiparams` parity). Encodings: `pvcthresh
  %/100`, `baseline_flag`/`origin_flag` display→enum maps, `pacer_zpk` dual type. **Two §4
  deviations:** HP wavelet level = combo's direct value 6–14 (no MATLAB `index+5`); median
  dropdown NNetV2/Std only ("NNet"/V1 dropped from `MEDIAN_ANNO`). `Controller` gains
  `set_params_provider`; `_build_aps` bases off the provider (else `Annoparams()`, keeping
  headless Controllers working), Safe Mode still overriding; `_process` pacing gate now
  keys on `aps.cwt_spike_removal`. `MainWindow` registers one provider lambda. Fixed an A2
  default: `width_filter_check` now defaults checked (`spike_removal == 1`, matching
  `batch_calc`/B1/B2) so `widgets == Annoparams()`. C2 wires `from_annoparams`'s
  Reset/Preset triggers (Import → F2). 530 tests green (+11 `test_params.py`: round-trips [defaults
  / push-pull / loaded `.anno`], per-quirk `# MATLAB-parity` units, controller numeric
  oracle + Safe-Mode override). Human param eye-test still open.
  **Follow-up (2026-07-12):** ported the pacing-method **mutual exclusion** the user hit —
  Width Filter (`spike_removal`) vs the CWT group (`cwt_spike_removal` + `interpolate`) are
  exclusive (= MATLAB `spike_removal_old`/`cwt_pacing_remove`/`interpolate` callbacks):
  checking Width clears the CWT group; checking CWT/Interpolate clears Width; turning CWT
  off clears Interpolate. Handlers in `LoadPanel` only ever *uncheck* siblings, so the
  cascade terminates without a re-entrancy guard and can't corrupt the C1 round-trip.
  MATLAB's empty `interpolate` callback is extended so Interpolate also excludes Width (§4).
  (The enable/disable *graying* of the width vs CWT param edits remains C2.)
- **B2 — DONE (2026-07-12).** Load-Dir / Reload / pacing indicator / Safe Mode. Controller
  refactored around a shared no-emit `_process(path, fmt, *, cwt)` (B1 lightweight path +
  detection-only pacing); public intents (`load`/`reload`/`next_file`/`prev_file`) each emit
  `state_changed` once (preserves B1's single-emit invariant). New `AppState`:
  `lead_ispaced`/`ecg_format`/`file_list`/`file_index`/`safe_mode`. **Compute-at-load pacing:**
  CWT-on load runs golden `find_and_interpolate_pacing_spikes_12L` standalone (detection only;
  interpolation → D1) → 3-state `⌁` indicator (yellow/grey/blank) in `LoadPanel._refresh_pacing`.
  **Safe Mode** on Utilities page (`safemode_check.toggled → set_safe_mode`, its one cross-stage
  reach) forces safe params + skips detection. `LoadPanel` wires Reload/←/→/returnPressed via a
  shared `_guarded` dialog, drives `# n / N` + arrow enable-state. Indicator colors are view
  literals, not `Palette`. Real paced fixture `example4.xml` (sum 11 ≥ 2) confirmed vs unpaced
  `example1.xml` (sum 0). No new golden (pacing fn already golden; reused as the GUI oracle).
  519 tests green (18 new). Updated `test_later_phase_methods_are_stubs` → `test_calculate_is_a_stub`
  (reload is now live). Human folder-cycle + paced-yellow eye-test vs MATLAB still open.
- **B1 — DONE (2026-07-10).** First live stage (Phase B). New `gui/plots/` package:
  `MplCanvas` (themed OO-matplotlib base; §3 Save/Pop-Out/pan-zoom deferred to D1/G1) +
  `LeadPanel` (4 stacked axes = `display_leads.m`: zero baseline, ±10% autoscale, magenta
  `*` R-peaks). `Controller.load` = `ECG12.from_file → filter(NaN, aps) → VCG.from_ecg →
  vcg.peaks` (no `batch_calc`; that's D1), `Annoparams()` defaults (C1 marshals widgets).
  New `AppState.qrs` field so the panel reads peaks instead of recomputing (no-compute-in-gui).
  `LoadPanel` Load→`QFileDialog`→readout refresh; `MainWindow` reties the canvas;
  `conftest.py` `QT_API=pyside6`. Numeric-oracle + pixel-color tests; 499 green.
  **Eye-test refinements (2026-07-11):** thin traces, theme-aware axis chrome (readable in
  dark), per-chart sample-number x-ticks, and a `paintEvent` fractional-DPI edge-gap cover
  (`_EDGE_COVER_PX`=2 px `fig_bg` overpaint) → 502 green.
  Human Section-2 eye-test vs MATLAB still open (capture ref while the R2026a trial lasts).
- **Phase-A cleanup pass — DONE (2026-07-10).** `gui/` code-quality sweep,
  **pixel-identical** (offscreen `grab()` hash gate, all 5 pages × both themes). Added
  shared **`ReadoutPage`** base (`panels/_readout_page.py`) inherited by the four readout
  pages. Not touched (rendering-risk): the hand-rolled caption/value grids in
  `annotation`/`load`/`utilities` (reinvent `value_grid`, but alignment/margins differ)
  and `theme.py`'s Qt-6.8 `hasattr` guards. 493 tests green.
- **A3b-3 — DONE (2026-07-09).** Utilities page `utilities_page.py` (9 sub-panels), inert
  except the live **Dark-Mode** button (→ `controller.toggle_theme`, view-layer per §3,
  duplicates the top-left toggle). Dropped (dead / no port path): the GPU Settings box (no
  GPU in the ONNX-CPU port; Multiple Cores kept), the two `?` help buttons, the tab4 Normal
  Values button. **Deferred to H3:** the angle converter's `azel2xyz` + spatial angle
  (`atan2(‖v1×v2‖, v1·v2)`) is a compute-escape (§3) — extract to `math/` + golden test
  before wiring `Calculate Angle`.
- **A3b-2 — DONE (2026-07-08).** VCG Calculations page `vcg_calc_page.py` — 51 values / 11
  measurement panels + Data Export, on the shared `value_grid`. Corrected the brief's
  over-count (~90 → 51; rest live on `tab3`/`tab5`). Added 2 `Palette` fields `metric_svg`
  (green) + `metric_sai` (magenta); per-family label colors = QRS `blue_text` / T `metric_t`
  / SVG green / SAI magenta / 3D-QRST `metric_qrst` orange. Added shared `value_grid`
  upgrades (`_MULTI_COL_GAP`, per-cell colors). 487 tests green.
- **A3b-1 — DONE (2026-07-08).** Section-5 selector + Section-6 5-page stack + 3 plot-shell
  pages (`display_selector`/`info_stack`/`vcg_page`/`speed_page`/`morphology_page`). Scope
  drops: per-canvas Save/Pop-Out (§3 chart contract), `face_axis` inset → H4, the dead
  Septal-Activation box. New `_widgets.labeled_value`. 481 tests green.
- **Chart-interaction contract added (2026-07-08, planning).** §3 codifies uniform
  per-canvas Save-.png / Pop-Out / pan-zoom (+ 3D drag-rotate), replacing MATLAB's
  Save/Pop-Out buttons + the Section-10 toolbar. No code change.
- **A3a — DONE (2026-07-07).** Sections 7–9 inert (`figure_bar`/`beat_editor`/
  `removal_panel`). Corrections folded into §3/§5: no §7 Save-.png buttons; Section 10
  dropped. `theme.py` gained `fiducial_rpk`/`fiducial_toff` (for D2). Confirmed the HARD
  limits `_FIXED_WINDOW_SIZE` 1648×1011 + `_LEFT_COLUMN_MIN_WIDTH` 640. 474 tests green.
- **A3 split into A3a + A3b (2026-07-07, planning).** Split by region (A3a right column
  first, to pin the width budget where Section 8 is tightest); H3 depends on A3b's 6.6 shell.
- **A2 — DONE (2026-07-06).** Sections 1–4 inert; `panels/` package + `_widgets.py`
  factories; 3-column `main_window`. Defaults = `Annoparams()` startup state. Two forward
  hooks: the dropdown option-list constants in `load_`/`annotation_panel` that **C1's
  `params.py` reuses**, and `theme.apply_compact_chrome(app)` as the single density lever.
  464 tests green.
- **A1 — DONE (2026-07-06).** GUI skeleton (`app`/`main_window`/`theme`/`resources`/
  `state`/`controller`). Hybrid native-Qt-first theme: chrome = Fusion `QPalette` swap
  (`darkmode.m` not ported), only plot-signifier RGB in `Palette`. 454 tests green.
