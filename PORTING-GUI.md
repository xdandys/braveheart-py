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

## 4. Open decisions to confirm before Stage A

These reshape the plan; the plan below assumes the **recommended** answer.

1. **Visual fidelity. ✅ CONFIRMED 2026-07-06: faithful structure, modern Qt
   chrome.** Replicate the 10-section layout, region positions, control groupings,
   and the distinctive plot signifiers (magenta/green `*`, triangle=PVC /
   circle=outlier, dashed Qon/Qoff/Toff, blue-QRS/red-T loops, green/red quality
   panels) so eye-tests map 1:1 onto MATLAB screenshots — but use native Qt styling,
   **not** pixel-identical GUIDE fonts/colors/spacing.
   - **Cosmetic/UX bugs may be fixed** (standing rule). When something looks quirky,
     misaligned, or plain wrong in the original GUI, it is encouraged to make the
     port *better* — the deliberate opposite of the compute-core's bit-for-bit
     quirk-preservation. *Appearance/UX only* — displayed values and plotted data
     still match the library exactly.
2. **3D backend.** Recommended: **pyqtgraph GL** (per §2). Fallback matplotlib-3D
   only if pyqtgraph proves troublesome to package.
3. **Animated VCG scope.** Recommended: keep it (Stage H4, last), but the "face"
   inset is optional polish.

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

- **A1 — App skeleton, theme, resources, view-model.**
  **Scope:** `app.py` + `braveheart-gui` entry point; empty `QMainWindow` with
  title + `version_txt` banner (from `AnnoResult().version`); working **dark/light
  toggle** = `theme.py` `Palette` (the MATLAB `colors` struct: bg/txt/button/
  xyzecg/vmecg/vertlines); `resources.py` loading packaged `ecg_formats.csv`,
  `transform_mats.csv`, `search_presets.csv`, logo + icon; empty `AppState` +
  `Controller` skeleton.
  **Builds on:** compute library only.
  **Eye-test:** `uv run braveheart-gui` opens a window; title shows the version;
  the theme toggle flips the whole window light↔dark; logo + icon render; closes
  cleanly. **Auto:** unit-test that `resources.py` parses all three CSVs and the
  palette exposes both themes.

- **A2 — Static layout, left & center (Sections 1–4).**
  **Scope:** lay out Sections 1 (load bar), 2 (empty rhythm plot area), 3
  (annotation/Calculate controls), 4 (empty median area) with every control
  present but **inert**, correct labels, correct relative positions.
  **Builds on:** A1.
  **Eye-test:** side-by-side with the MATLAB empty-window screenshot — Sections
  1–4 have the right controls in the right places; nothing responds yet.
  **Note:** the window is pinned to a fixed, non-resizable ~1648×1011 (fits FullHD, mirrors the non-resizable MATLAB GUI), and a test asserts the layout's content minimum stays within that budget — a dev-time guard against oversized layouts; relax once the layout is finalised.

- **A3 — Static layout, right/top/figures (Sections 5–10).** Split into **A3a
  (Sections 7–9, right column)** + **A3b (Sections 5–6, center stack)** because 5–10
  carry ~2× A2's controls — too much for one eye-testable session. The halves are
  independent (each replaces its own `main_window.py` placeholder). **A3a runs first**
  so Section 8 (the most width-constrained region) pins the three-column budget
  against the fixed 1648 px window before the width-flexible center stack fills the
  rest. A3b is itself **split into three sub-stages (A3b-1/2/3)** — the center stack
  carries ~230 controls across 40 sub-panels (more raw inventory than A2 or A3a), and
  two pages (VCG Calculations, Utilities) each rival a full session; see below.

- **A3a — Static layout, right column (Sections 7–9). ✅ DONE 2026-07-07.**
  `figure_bar.py` (§7 figure buttons + gridlines, no Save-.png buttons),
  `beat_editor.py` (§8 beat list + Selected-Beat viewer + Shift-Fiducial + Add/Remove),
  `removal_panel.py` (§9 outlier/PVC removal). Section 10 dropped. See §9 change log
  and §3 for the two `.fig` corrections (no §7 Save buttons; §10 dropped).

- **A3b — Static layout, center selector + swappable panel (Sections 5–6). Split
  into A3b-1/2/3.** The Section-5 row has **six** buttons but only **five** drive a
  center `QStackedWidget` page (`tab1`–`tab5`); the sixth, **Lead Morphology**, opens
  a pop-out figure (built in G4), so its button is present-but-inert here. The
  scaffold (`display_selector.py` six-button row + `info_stack.py` 5-page stack with
  inert switching) is built in A3b-1 so every later page is eye-testable. Page weights
  from `braveheart_gui.fig`: `tab2` VCG Calculations = 148 nodes / 12 sub-panels and
  `tab4` Utilities = 80 nodes / 12 sub-panels dominate; `tab1`/`tab3`/`tab5` (~45–49
  nodes each) are the lighter, structurally-alike plot pages.

- **A3b-1 — Selector + stack scaffold + the three plot-shell pages. ✅ DONE 2026-07-08.**
  `display_selector.py` (Section 5), `info_stack.py` (Section 6, 5-page stack; tab2/tab4
  are labelled placeholders until A3b-2/3), and the three plot pages `vcg_page.py` (tab1),
  `speed_page.py` (tab3), `morphology_page.py` (tab5). Inventory authoritative from
  `braveheart_gui.fig`. Scope corrections folded in (see §9 change log): §3 Save/Pop-Out
  buttons dropped per-page, `face_axis` inset + View/Hide deferred to H4, the dead
  Septal-Activation box omitted. Page switching is wired (view-only); the five page buttons
  share an exclusive check group (active-page indicator — MATLAB had none). New `_widgets.py`
  factory `labeled_value`. 481 tests green. Maps to Phase E's shells; E1/E3/E4 swap the
  `plot_placeholder`s for real canvases and fill the readout dicts (`self.readouts`, keyed
  by the MATLAB `*_txt` tags).

- **A3b-2 — VCG Calculations page (6.2, `tab2`). ✅ DONE 2026-07-08.**
  `panels/vcg_calc_page.py` (`VcgCalcPage`): the measurement grid — **11 grouped
  sub-panels / 51 values** (Basic Parameters HR/QRS/JT/QT/QTc/Tpeak; QRS/T/SVG
  Peak|Area magnitude-azimuth-elevation; SVG Components; SAI QRST; QRST + SVG angles;
  Vector Ratios/Distances; QRS/T/QRST path lengths), all `"0"`-filled — plus the Data
  Export block (Dir/Select, File/`braveheart_output`/`.csv`-`.xlsx` dropdown, Note,
  Export Data / Export Signals, hidden green "Success!"). All inert. Built entirely on
  `value_grid`; per-family label colors match the `.fig` ForegroundColor (QRS=blue, T=red,
  SVG=green, SAI QRST/vm=magenta, 3D-QRST angles=orange, rest=black), driven by
  `recolor_labels`/`retheme`. Maps to D3.
  **Correction:** the brief's "~90 values / 12 sub-panels" over-counted — the authoritative
  `braveheart_gui.fig` `tab2` holds **51 values across 11 measurement panels + 1 export
  panel**; the rest live on `tab3`/`tab5` (built in A3b-1) and other CSV blocks. See §9.
  **Builds on:** A3b-1.

- **A3b-3 — Utilities page (6.6, `tab4`). ✅ DONE 2026-07-09.**
  `panels/utilities_page.py` (`UtilitiesPage`): the heterogeneous grab-bag — 9 sub-panels
  wired into `info_stack.py` (real page replacing the placeholder; in `retheme()`). Built
  on the shared `_widgets.py` factories, all inert **except the Dark Mode button**, which
  is wired to `controller.toggle_theme` (theme-toggling is view-layer logic per §3) — a
  working duplicate of the top-left toggle, at the user's request; `retheme()` flips its
  `Dark Mode`↔`Light Mode` label. **Scope corrections (confirmed with user vs. the live
  app, which trumps the `.fig` `Visible='off'` over-report):** dropped the **GPU Settings**
  box (no GPU path in the ONNX-CPU port; kept **Multiple Cores** — parallel batch is real),
  the two `?` help buttons (`pushbutton102`/`pushbutton167`), and the tab4 `Normal Values`
  button (`norm_values_buton`) — all invisible + dead (empty/commented callbacks), same
  precedent as the Septal-Activation box (A3b-1). **Deferred compute-escape (§3):** the
  angle converter's `azel2xyz` + spatial angle is laid out inert; H3 must extract it to a
  `math/` module with a golden test before wiring `Calculate Angle`. Window budget held
  (center column 741 px). 493 tests green. Maps to H3.
  **Original scope:** the heterogeneous page — angle converter (two V1/V2 coordinate
  sub-panels: magnitude/azimuth/elevation + X/Y/Z + Calculate-Angle), module-flag
  checkboxes (Standard Vectors / 12-Lead Morphology / VCG Morphology), demographics
  (Age/Sex/BMI/Race + View Data), GPU/CPU dropdown + multicore panel, Safe Mode,
  Error Logging, Highlight-out-of-range, the info-button cluster (Equations / Angle
  Info / Check Updates / User Manual / Variables), and the Convert-ECG / ECG-Splitter
  / Dark-Mode / Open-File / Sensitivity buttons. All inert. Maps to H3.
  **Builds on:** A3b-1.
  **Eye-test:** every Utilities control is present and positioned to match the MATLAB
  screenshot; all inert.

### Phase B — Load & display (first "it works")

- **B1 — File load + signal info + rhythm strip.**
  **Scope:** the reusable themed `mpl_canvas.py` + `LeadPanel` (4 stacked axes,
  ±10% autoscale, zero baseline); wire Load + format dropdown →
  `ECG12.from_file` → `VCG.from_ecg` → `ecg.filter`; populate signal-info
  readouts (freq, ms/sample, duration, #samples); draw X/Y/Z/VM with magenta `*`
  R-peaks (`vcg.peaks`). (= `display_leads.m`.)
  **Builds on:** A2, B-none.
  **Eye-test:** open a bundled MUSE XML → four rhythm traces + R-peak stars match
  the MATLAB Section-2 screenshot for that file, in both themes. **Auto:**
  controller test asserts freq/#samples/duration equal the file's known values.

- **B2 — Load-Dir browsing, Reload, pacing indicator, Safe Mode.**
  **Scope:** Load-Dir checkbox → directory file list; ←/→ + "n/N" counter;
  Reload (re-read same file); the yellow lightning **pacing indicator**
  (`lead_ispaced` states); Safe Mode (visualize-only, skip `batch_calc`).
  **Builds on:** B1.
  **Eye-test:** point at a folder, cycle files with arrows (each redraws);
  pacing indicator matches MATLAB on a paced ECG; Safe Mode loads + draws without
  computing.

### Phase C — Parameters marshalling

- **C1 — `Annoparams` ↔ widgets round-trip.**
  **Scope:** `params.py` `to_annoparams()` / `from_annoparams()` for all ~35
  fields (= `pull_guiparams.m` / `push_guiparams.m`), preserving the load-bearing
  encodings — 14-entry wavelet list (sym4–sym10, db4–db10), `wavelet_level_highpass
  = widget+5`, `pvcthresh = %/100`, median-reanno order **1=NNetV2,2=NNet,3=Std**,
  and the dropdown-index→enum-string tables (transform, Tend, align, baseline_flag,
  origin_flag, gpu). Wire the real Section-1/3 param widgets.
  **Builds on:** A2.
  **Eye-test:** on launch widgets show `Annoparams()` defaults; edit a param then
  Reload/Calculate and confirm the new value is used. **Auto (primary):**
  `from_annoparams(to_annoparams(x)) == x` for defaults and for a loaded `.anno`;
  mark each quirk with a `# MATLAB-parity` unit test.

- **C2 — Enable-coupling, presets, Reset, demographics.**
  **Scope:** LP/HP checkboxes gate the wavelet dropdowns' enabled state; preset
  dropdowns from CSV; Reset → defaults (`push_guiparams(Annoparams())`); XML
  demographics auto-fill (age/sex/race/bmi via loader metadata →
  `pull_gui_demographics` equivalent).
  **Builds on:** C1, B1.
  **Eye-test:** unchecking Wavelet Low Pass greys its dropdowns; Reset returns
  every field to default; loading a MUSE XML fills the demographics fields.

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
  stale-selection guard after batch delete.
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
| B1 | load + signal info + rhythm strip | A2 | eye + auto |
| B2 | Load-Dir, Reload, pacing indicator, Safe Mode | B1 | eye |
| C1 | Annoparams ↔ widgets round-trip | A2 | **auto** |
| C2 | enable-coupling, presets, Reset, demographics | C1,B1 | eye |
| D1 | Calculate driver + median panel | B1,C1 | eye + auto |
| D2 | beat list + fiducial overlays + quality panels | D1 | eye + auto |
| D3 | VCG Calculations table (~90 values + arrows) | D1,C2 | **auto** |
| E1 | static 3D VCG loop | D1 | eye |
| E2 | loop overlay options | E1 | eye |
| E3 | speed graph | D1 | eye |
| E4 | VCG morphology plane | E1 | eye |
| F1 | selection + selected-beat viewer (read-only) | D2 | eye |
| F2 | delete/add/update beat + recompute | F1,D1 | eye + auto |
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

- **Phase-A cleanup pass — DONE (2026-07-10).** Post-A3 code-quality sweep of `gui/`,
  **pixel-identical** (an offscreen before/after `grab()` hash gate over all 5 stack
  pages × both themes verified byte-equality; 493 tests still green, ruff+mypy clean).
  Docstrings/comments trimmed to timeless (dropped the "Stage A2/A3b did X, wired in
  Phase C" build narration that duplicated this log). New shared **`ReadoutPage`** base
  (`panels/_readout_page.py`): holds `readouts`/`_colored` + a `grid_box()` helper +
  default `retheme()`; `VcgCalcPage`/`SpeedPage`/`MorphologyPage`/`UtilitiesPage` now
  inherit it (collapsed `vcg_calc`'s five `_build_*_box` wrappers into thin cell-shapers;
  `Utilities.retheme` overrides to also sync the Dark-Mode label). Other dedup:
  `info_stack.retheme` loops the pages; `main_window` `_qapp()` helper + one width-pin
  loop + `_COLUMN_STRETCH`; `resources` shared `_load_pixmap` + unpacking parse. Naming:
  `beat_editor` `rpeak_*`→`rpk_*` nudge attrs (+ test). New `_widgets.PAGE_PLOT_MIN_HEIGHT`
  (=150). Explicitly **not** touched (rendering-risk / out of scope): the hand-rolled
  caption/value grids in `annotation`/`load`/`utilities` that reinvent `value_grid` (their
  alignment/margins differ), and `theme.py`'s defensive Qt-6.8 `hasattr` guards.
- **A3b-3 — DONE (2026-07-09).** Utilities page (`tab4`): `panels/utilities_page.py`
  (`UtilitiesPage`), wired into `info_stack.py` (real page replacing the placeholder;
  the `_PLACEHOLDERS` dict + `_placeholder` helper removed — the stack is now all-real).
  9 sub-panels on the shared `_widgets.py` factories: angle converter (V1/V2 mag-az-el
  edits + X/Y/Z + spatial-angle readouts, 7 zeroed readouts), Demographics (Age/Sex/BMI/
  Race + View Data), Multiple Cores, the 3 module flags (all checked), Safe Mode / Error
  Logging (off) / Highlight (on), Other Programs (Open/Convert/Splitter/**Dark Mode**/
  Sensitivity), Information (5 PDF/web launchers). Inventory authoritative from
  `braveheart_gui.fig` `tab4`, **reconciled against the live app** (the `.fig` dump
  over-reports `Visible='off'` controls). **Scope corrections (confirmed with user):**
  dropped the **GPU Settings** box (no GPU path in the ONNX-CPU port; **Multiple Cores**
  kept — `run_batch` parallelism is real), the two dead `?` help buttons, and the dead
  tab4 `Normal Values` button — same precedent as the Septal-Activation box (A3b-1).
  **One deliberate live control:** the **Dark Mode** button is wired to
  `controller.toggle_theme` (view-layer per §3), duplicating the top-left toggle at the
  user's request; `UtilitiesPage.retheme()` (called from `InfoStack.retheme()`) flips its
  `Dark Mode`↔`Light Mode` label. **Deferred compute-escape (§3):** the angle converter's
  `azel2xyz` + spatial angle (`atan2(‖v1×v2‖, v1·v2)`) is non-trivial computation — laid
  out inert now; H3 must extract it into a `math/` module with its own golden test before
  wiring `Calculate Angle`, never in the widget. Window budget held (center column 741 px).
  493 tests green (+6).
- **A3b-2 — DONE (2026-07-08).** VCG Calculations page (`tab2`): `panels/vcg_calc_page.py`
  (`VcgCalcPage`), wired into `info_stack.py` (real page replacing the placeholder;
  registered in `InfoStack.retheme()` for the blue-QRS dark-mode lightening). Inventory
  authoritative from `braveheart_gui.fig` `tab2`. **Scope correction:** the brief's
  "~90 values / 12 sub-panels" over-counted — the `.fig` `tab2` has **51 values across 11
  measurement sub-panels + 1 Data Export panel** (the rest live on `tab3`/`tab5`, built in
  A3b-1, and other CSV blocks); built the 51 the `.fig` actually carries, matching the
  A3a/A3b-1 precedent of trusting the `.fig` over the prose estimate. Whole page built on
  the shared `value_grid` (2-column Peak|Area vector boxes via `value_align="left"`;
  single-column boxes right-aligned) — no new widget factory needed. Per-family label
  colors ported from the `.fig` ForegroundColor and driven through `recolor_labels`:
  QRS=`blue_text` (blue, lightens in dark), T=`metric_t` (red), SVG=**new** `metric_svg`
  (dark green `(0,0.549,0)`), SAI QRST/vm=**new** `metric_sai` (magenta), 3D-QRST
  angles=`metric_qrst` (orange, reused ≈ `.fig`'s `(1,0.4,0.2)`), rest=black (`None` →
  theme-aware default, matching `darkmode.m` black→grey). Two `Palette` fields added
  (`metric_svg`, `metric_sai`); `test_theme.py` validates fields dynamically so needed no
  change. GUIDE quirk fixed: the vector-box titles' literal `&` is escaped `&&` so
  QGroupBox doesn't swallow it as a mnemonic. Window budget held (center column 741 px).
  **Layout refinements (eye-review with user):** Basic Parameters tiled row-major
  (HR|QT, QRS|QTc-B, JT|QTc-F, Tpeak|Tpeak/QT); SVG Components on one row of 3 columns;
  QRST Angle a 2-col grid (Peak row over Area row, 3D-orange | Frontal-black). Two of
  these drove small **shared** `value_grid` upgrades (benefit every readout page): a
  `_MULTI_COL_GAP` (18 px) left-pad on non-first cells so multi-column grids read as
  distinct columns, and a per-*cell* color option (a row's color slot may be a sequence)
  for mixed rows like QRST Angle — both backward-compatible; morphology/speed untouched.
  487 tests green.
- **A3b-1 — DONE (2026-07-08).** Center selector (Section 5) + swappable stack (Section 6)
  scaffold + the three plot-shell pages: `panels/display_selector.py`, `info_stack.py`,
  `vcg_page.py` (tab1), `speed_page.py` (tab3), `morphology_page.py` (tab5). Inventory
  authoritative from `braveheart_gui.fig`; the pages carry ~2× the brief's control list, so
  three scope corrections were decided with the user and applied: **(1)** every per-canvas
  `Save`/`Pop Out` button/checkbox dropped (the §3 chart contract — same call A3a made for
  §7); **(2)** the `face_axis` body-orientation inset + its View/Hide toggle deferred to H4
  (§3); **(3)** the **Septal Activation** box omitted — dead in MATLAB 1.8.1 (empty callback,
  commented-out `aps.septumwindow`) with no port compute path. tab1's native-redundant nav
  (Move-Camera rotate pad, Orbit Camera, Refresh, Detailed Data Cursor) kept inert for a 1:1
  eye-test. Page switching wired (view-only); five page buttons share an exclusive check
  group as an active-page indicator (MATLAB had none). tab2/tab4 are labelled placeholders
  until A3b-2/3. New `_widgets.py` factory `labeled_value` (the ~22 readout rows). Window
  budget held (1648×1011): `vcg_page`'s control strip split to two rows to keep the center
  column at the prior 741 px width. 481 tests green.
- **Chart-interaction contract added (2026-07-08, planning).** §3 codifies the
  uniform per-canvas Save-.png / Pop-Out / pan-zoom behavior (+ native 3D
  drag-rotate) replacing MATLAB's Save/Pop-Out buttons + global toolbar (Section 10).
  No code change.
- **A3a — DONE (2026-07-07).** Right column (Sections 7–9), inert:
  `panels/figure_bar.py` (§7), `beat_editor.py` (§8), `removal_panel.py` (§9).
  Inventory authoritative from `braveheart_gui.fig`. Two corrections folded into
  §3/§5/§7: **Section 7 has no Save-.png buttons** (per-figure checkbox, built in
  E/G) and **Section 10 dropped** (chart interaction is per-canvas, B1/D1). `theme.py`
  gained `fiducial_rpk`/`fiducial_toff` for D2. Window budget held by cutting button
  density (compact-QSS padding + beat-list `AdjustToContents`), never growing the
  window — `_FIXED_WINDOW_SIZE` 1648×1011 and `_LEFT_COLUMN_MIN_WIDTH` 640 are HARD
  limits. 474 tests green.
- **A3 split into A3a + A3b, A3a first (2026-07-07, planning).** A3 was ~2× A2, so
  split by region — A3a (right column) before A3b (center stack) to pin the
  three-column width budget where Section 8 makes it tightest. See §7. H3 now depends
  on A3b (its 6.6 shell).
- **A2 — DONE (2026-07-06).** Sections 1–4, inert. New `panels/` package (`load_`,
  `annotation_`, `rhythm_`, `median_panel.py`) + `_widgets.py` factories; `main_window.py`
  rewired to a 3-column layout. Widget inventory from `braveheart_gui.fig`; defaults =
  `Annoparams()` startup state (overrides stale FIG statics). Dropdown option-list
  constants in `load_panel`/`annotation_panel` — **C1's `params.py` reuses them**.
  `theme.apply_compact_chrome(app)` is the single density lever (skip it for airy
  defaults). 464 tests green.
- **A1 — DONE (2026-07-06).** GUI skeleton: `app.py` (lazy PySide6 import),
  `main_window.py`, `theme.py`, `resources.py`, `state.py`, `controller.py`. **Theme:
  hybrid native-Qt-first** — chrome = Fusion `QPalette` swap (`darkmode.m` not ported),
  only plot-signifier RGB ported into `Palette`; launches light with manual toggle.
  Version banner from `braveheart.pipeline.annoresult.VERSION`. 454 tests green.
