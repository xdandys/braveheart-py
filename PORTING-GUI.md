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
> **Phases A, B, C, and D are complete.** Their stages are collapsed to one-line
> pointers in §7 (+ a terse §9 ledger); the *how-it-was-built* detail lives in the
> code, its comments, and git — intentionally not repeated here. Live work resumes
> at **E1** (Phase E — VCG 3D, morphology & speed).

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

**✅ Phase B is DONE** (three stages, collapsed to pointers). Detail: code +
comments + git + the §9 log. Human eye-tests vs MATLAB references for B1/B2/B3
(Section-2 traces/stars, folder cycle, paced-yellow indicator, baseline/CWT
traces) remain **open** — capture while the R2026a trial lasts (§6 P0).

- **B1 ✅ (2026-07-10)** — File load + signal info + rhythm strip (= `display_leads.m`).
  New `plots/` package: `MplCanvas` base + `LeadPanel` (4 stacked axes, zero baseline,
  ±10% autoscale, magenta `*` R-peaks); `Controller.load` (`from_file → filter → VCG →
  peaks`, no `batch_calc`); new `AppState.qrs` so the panel never recomputes.
- **B2 ✅ (2026-07-12)** — Load-Dir + ←/→ + `# n/N` + Reload + 3-state `⌁` pacing indicator
  + Safe Mode. `Controller` refactored around a shared no-emit `_process(path, fmt, *, cwt)`;
  new `AppState` `file_list`/`file_index`/`lead_ispaced`/`ecg_format`/`safe_mode`. (B2's
  standalone pacing detector was later collapsed into `batchout.lead_ispaced` by B3.)
- **B3 ✅ (2026-07-13)** — Load/Reload runs the full `batch_calc` wholesale (= MATLAB
  `reload_Callback`), with PVC/outlier/debug disabled on a `dataclasses.replace` **copy** so
  `state.aps` keeps the true widget values (C1 invariant). Displays straight off the batchout
  (`filtered_ecg`/`filtered_vcg`/`beats_final.QRS`→`qrs`/`lead_ispaced`); new `AppState.hr`
  **stored-only** (MATLAB's `hr_txt` is a hidden `.fig` control — no HR readout to port). Safe
  Mode keeps the lightweight `filter → VCG → peaks` path (MATLAB stops before `batch_calc`).
  Fixes the default gap: `baseline_correct_flag` defaults on, so Load now draws the
  baseline-shifted trace. No new golden (`batch_calc`/`baseline_shift` already golden).
  **→ D1 reuses this exact machinery, adding `module_output` + the median / beat-list /
  metric panels on top of the batchout Load already produces.**

### Phase C — Parameters marshalling

**✅ Phase C is DONE** (two stages, collapsed to pointers). Detail: code +
comments + git + the §9 log. Human eye-tests (widget defaults + edit→Reload;
wavelet greying / Reset / demographics fill vs MATLAB) remain **open**.

- **C1 ✅ (2026-07-12)** — `Annoparams` ↔ widgets round-trip (`gui/params.py` =
  `pull_guiparams.m` / `push_guiparams.m`): `to_annoparams`/`from_annoparams` cover **all
  38 widget-backed fields** across Sections 1/3 **and 9** (removal panel); non-widget fields
  carried through from `base` (default `Annoparams()`). Encodings: `pvcthresh = %/100`,
  `baseline_flag`/`origin_flag` display→enum maps, `pacer_zpk` dual type. **Two deviations
  (§4):** HP wavelet level = the combo's **direct value 6–14** (not MATLAB's `index+5`);
  median dropdown **NNetV2/Std only** ("NNet"/V1 dropped). `Controller.set_params_provider`
  + `_build_aps` (base from provider, Safe Mode overriding). Also ported the pacing-method
  **mutual exclusion** (Width Filter vs the CWT/Interpolate group).
- **C2 ✅ (2026-07-13)** — Wavelet + Auto-Width **enable-coupling**; **presets**
  (`preset_combo.activated` → six values across both panels); **Reset**
  (`from_annoparams(Annoparams())` + re-sync couplings). **Demographics as a reusable,
  format-agnostic loader capability** (per user request): new leaf `io/demographics.py`
  (`EcgDemographics`), `musexml.load_demographics`, `FormatSpec.demographics` via `getattr`,
  and `registry.load_demographics(path, fmt)` as the one entry point (no-capability → all
  `N/A`). `Controller._process` stores `state.file_demographics`; `apply_demographics` fills
  the Utilities widgets. Synthetic fixture under `tests/data/ecg/demographics/` (outside
  `MUSE_DIR`). **→ `pull_demographics` → `state.demographics` wiring deferred to D3; Import
  (.anno) still inert (→ F2).**

### Phase D — Calculate & results

- **D1 ✅ (2026-07-13) — Calculate driver + median-beat panel.**
  **Scope:** Calculate → `batch_calc(ecg_raw, aps, qps)` → `module_output` (gated
  by the three module flags) → store in `AppState`; draw Section-4 median panel
  (= `display_medianbeats.m`): X/Y/Z blue + VM red medians, constituent beats
  dotted, dashed Q/S/Tend, blue `*` at T-peak; X-Corr + Prob readouts.
  **Builds on:** B1, C1.
  **Eye-test (open):** Calculate → median panel matches MATLAB Section 4. **Auto:**
  X-Corr, Prob, and the median fiducials equal the CLI output for the file.
  **Done:** `Controller.calculate` mirrors the CLI `_run_analyze` (batch_calc +
  `module_output(ModuleFlags())`, real widget aps — *not* Load's removal-off copy),
  storing `beats`/`medianbeat`/`median_vcg`/`beatsig_vcg`/`geh`/`lead_morph`/
  `vcg_morph`/`beat_stats`/`quality`/`correlation_test`. New `plots/median_beats.py`
  `MedianBeats(MplCanvas)` (template = `LeadPanel`); `MedianPanel` swaps its four
  placeholders for the one spanning canvas + wires X-Corr / Prob-Counts (green/red via
  `Qualparams().prob`, uses `quality.prob_value` **not** the `prob` flag) + `retheme`.
  Section-3 stats table filled from `beat_stats` in `main_window`. New `AppState`
  field `beatsig_vcg`; `geh` annotation corrected `GEHResult`→`VCGCalc`. Interactive/
  auto removal → F4; Utilities module-flag toggles → H3.
  **Follow-up (user 2026-07-13):** (1) the **rhythm strip (`LeadPanel`) now overlays
  per-beat dotted Qon/Qoff/Toff verticals** after Calculate (= `show_fiducialpts_gui.m`;
  dotted `:` lw1.2 vs the median panel's dashed `--` — the "thinner" style), pulled
  forward from D2's scope; Calculate also refreshes `state.qrs` from the calculated beats
  so R-stars track removal. (2) **Load/Reload/←→ now clears every Calculate result**
  (`Controller._clear_results` = MATLAB `reload_Callback` → `clear_GEH_calculations_GUI` /
  `clear_beat_listbox_GUI`): the median canvas blanks and X-Corr/Prob/Counts + stats
  reset to placeholders until Calculate re-runs (`is_calculated`→False). 583 tests green (+9).
  **+Cosmetic (user 2026-07-13):** X-Corr now 3 dp not 4 (`.3f` — the library rounds to 3;
  MATLAB drops the trailing zero); median constituent-beat linewidth 0.4→0.7 so the
  high-contrast dotted traces read prominently (darker in light / lighter in dark); the
  Section-3 stat table rounds via `math.matlab_round` (half away from zero, = MATLAB
  `round()`) so IQR 8.5→9 not Python's banker's 8.

- **D2 ✅ (2026-07-13) — Beat list + PVC/outlier flags + the correct Calculate semantics.**
  **Scope:** populate Annotated-Beats list (Qon/R/Qoff/Toff, `#`/`**` markers);
  draw PVC-triangle / outlier-circle glyphs on the rhythm strip
  (= `graph_outliers_pvcs.m`); quality Prob/Counts panels green/red
  (= `update_gui_quality.m`). (The per-beat fiducial overlays landed early, in D1.)
  **Builds on:** D1.
  **Eye-test (open):** after Calculate, the beat list, rhythm-strip glyphs, and
  green/red quality panels match the MATLAB screenshot for **example2** with the Auto
  boxes unchecked. **Auto:** the list's fiducial samples equal `AppState.beats`.
  **Done — and it corrects D1.** The headline is that **`Controller.calculate` was
  wrong**: D1 ran `batch_calc` with the true widget aps, so `batch_calc` *removed*
  PVCs/outliers itself and `beats_final.pvc`/`.outlier` came back all-False (or, with
  Auto off, size-0) — the flags D2 needs never existed. MATLAB's `calculate_Callback`
  (`:821-913`) instead (1) forces `pvc_removal = outlier_removal = 0` on its own
  `batch_calc` run *"to avoid endless outlier and PVC deletion issue due to more freedom
  with the GUI"*, (2) **flags** the full beat set via `find_outliers` + `find_pvcs`
  (`:889-893`) — the sole origin of the `**`/`#` marks and the glyphs — and (3) removes
  the flagged beats only if the Section-9 **Auto** boxes are checked (`:904`/`:910`),
  PVCs first. Those checkboxes *are* `aps.pvc_removal`/`aps.outlier_removal`
  (`pull_guiparams.m:37-38`). Verified: with Auto on (the default) the flag-then-remove
  path **converges exactly on `batch_calc`'s own internal removal** — example2 → 7 beats,
  identical QRS, `prob_value` 0.9484, `counter` 0 — so the §6 numeric oracle still holds
  and the user-observed MATLAB behavior (Auto on ⇒ beats *removed*, unmarked, absent from
  the list; Auto off ⇒ marked and armed for the Remove buttons) is reproduced.
  New `Controller._apply_removal` (delete flagged → re-`batch_calc(ovrbeats=…)`) +
  `_store_results` + `_widget_aps`; `remove_pvcs()`/`remove_outliers()` intents wired to
  the Section-9 buttons (they reuse the identical machinery, so F4 no longer needs to
  build it). `_store_results` also refreshes `state.ecg`/`state.vcg` from the batchout
  (`:857-858`) — deliberately *not* `lead_ispaced`/`hr` (MATLAB redraws neither on
  Calculate, and this path bypasses `_build_aps`, so writing `lead_ispaced` would blank
  the pacing indicator). `BeatEditor.refresh_beats` (= `beats_to_listbox.m` + `calc_plot.m`
  + `clear_beat_listbox_GUI.m`): fixed-width rows under the existing header,
  **1-based** samples (matching MATLAB *and* the port's +1-lifted `.anno` export — the ±1
  lives only in the view layer), title → `Annotated Beats (N)`. `LeadPanel._mark_flagged`
  = hollow circle/triangle at the flagged R peaks, first consumer of `Palette.pvc_marker`
  /`outlier_marker`. `#` means "flagged for removal", **not** "is a PVC" — `aps.keep_pvc`
  inverts the mask and MATLAB does not compensate. Quality panels needed no work (D1
  already matched `update_gui_quality.m`). 598 tests green (+15).

- **D3 ✅ (2026-07-13) — VCG Calculations table (all ~90 values + arrows).**
  **Scope:** fill Section-6.2 from `geh`/`beat_stats`/`vcg_morph`/`correlation`
  (= `update_gui_values.m`), computing JT + QTc(B/F); append ↑/↓ out-of-range
  arrows via `NormalVals`/`AbnormalVals`, gated by the Highlight checkbox.
  **Builds on:** D1, C2 (demographics).
  **Eye-test (open):** every metric matches, and arrows appear when Highlight is on.
  **Auto (primary):** the whole table equals the CLI `analyze` CSV row — a direct,
  precise check for ~90 numbers.
  **Done.** `update_gui_values.m` is *one* function setting **89** values, which in this
  port land on **three** pages — so D3 ports it **wholesale** (scope widened past the
  literal "Section-6.2"): **76 readouts** = calc page 6.2 (50) + VCG Morphology 6.4 (16)
  + VCG Speed 6.5 (9) + `hr_txt`; beat stats (12) and X-Corr (3) were already D1's. E3/E4
  now add only their *plots*. New `gui/readouts.py` holds the spec tables + the two
  formatters + `refresh_readouts`, called from `MainWindow._refresh_calculations`
  (window-owned: one MATLAB function spans three pages and its arrow pass is gated by a
  checkbox on a fourth). `hr_txt` is filled at **Load**, not Calculate, and survives
  `_clear_results` — MATLAB sets it at `:3595` and its line in
  `clear_GEH_calculations_GUI.m:95` is commented out. Everything else blanks to `"0"`
  (`"0 ms"` for the three speed times), matching that clear function.
  **Compute-escapes (§3), both golden-validated against MATLAB R2026a:** (1) new leaf
  `metrics/intervals.py` `derived_intervals()` — JT/QTc(B/F) exist **nowhere** in the
  library (MATLAB computes them inline in the GUI), and `VCGCalc.jt_interval` is a
  *different*, Q-relative quantity. `nthroot(rr,3)` is spelled `copysign(abs(rr)**(1/3))`
  — `math.cbrt` is 1 ulp off MATLAB. (2) `math.matlab_round` gained MATLAB's `decimals`
  arg; it **quantizes the shortest decimal repr** (`Decimal(repr(v))`, ROUND_HALF_UP),
  because a naive `floor(x*10ⁿ + 0.5)` disagrees with MATLAB on `round(1.005,2)` (1.00 vs
  1.01), `0.145`, `-0.145`, `1.115`. `decimals=0` keeps the original branch bit-for-bit,
  so every golden is untouched. `NormalVals`/`AbnormalVals` needed no new compute — the
  controller just calls them (`_classify_normal`), storing new `AppState.normal_vals`
  (G3 reuses) / `abnormal_vals`; C2's dangling `pull_demographics` is now wired via
  `Controller.set_demographics_provider`, filling `state.demographics`.
  **Deviations (§4):** (a) the **Highlight checkbox is honored** — in MATLAB 1.8.1
  `normal_values_ckbox` is a **dead control** (empty callback stub at
  `braveheart_gui.m:5603-5609`; the `if` that once guarded the arrow block was deleted
  upstream, leaving the orphaned comments at `update_gui_values.m:187`/`:218`), so MATLAB
  always draws the arrows. The port makes the control do what its label says and
  re-renders on toggle, no re-Calculate. Numeric oracle unaffected — arrows are
  decoration. (b) Two cosmetic fixes: `svg_area_qrs_peak_angle_txt`'s caption was a
  verbatim duplicate of `svg_qrs_angle_area_txt`'s ("Area SVG-**Area** QRS Ang:") when
  the field is the Area-SVG vs **Peak**-QRS angle (`geh.py:219`) → "Area SVG-Peak QRS
  Ang:"; and the morphology page's inert `"nan"` placeholder → `"0"` (MATLAB blanks it to
  0 on every load, so `"nan"` is a start-up state the live app never shows again).
  657 tests green (+59).
  **Follow-up (user 2026-07-13):** Calculate was **wiping hand-entered demographics** —
  C2's auto-fill listened to `state_changed`, which Calculate/removal now also emit, so
  each Calculate re-applied the file's (all-`N/A`) demographics over the user's input;
  the *second* Calculate then silently used the population means and the arrows moved on
  their own. New **`Controller.file_loaded`** signal (Load/Reload/←→ only) now drives
  `_refresh_demographics`, as MATLAB does (the fill is inside `reload_Callback`).
  **Rule: file content → a *user-editable* widget must ride `file_loaded`;
  `state_changed` is for read-only readouts.** 660 tests green (+3).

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
  The page's 9 speed **readouts are already filled** (D3) — E3 adds only the graph.
  **Builds on:** D1.
  **Eye-test:** matches MATLAB Speed figure; dV/dt toggle adds acceleration;
  editing blanking textboxes shifts the gray bands.

- **E4 — VCG Morphology plane.**
  **Scope:** `vcg_morph_gl.py` (= `vcg_loop_fig_GUI.m`): green translucent
  best-fit plane (`plane_svd`), black primary loop / gray secondary / red
  projected loop, optional RGB basis vectors, View-QRS-Loop / View-T-Loop
  buttons, Legend/Square-Axes/Show-Basis checkboxes. (The page's 16 loop-metric
  readouts are already filled — D3 — so E4 adds only the plane figure.)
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

- **F4 — Remove Outliers / Remove PVCs: the leftovers.**
  **Scope: mostly landed in D2** — the batch-delete of flagged beats
  (= `remove_outliers_GUI.m`, `remove_pvcs_GUI.m`), the `removed`-return gating, the
  loop-prevention (`aps.pvc_removal=0`/`outlier_removal=0` before the wrapper's
  `batch_calc`), the Auto-on-Calculate path and the two buttons are all in
  `Controller._apply_removal` / `remove_pvcs` / `remove_outliers`. What remains:
  the **stale-selection guard** after a batch delete (`active_beat_number = 1`, needs
  F1's selection), the repeated-removal QRS-location accumulation for the summary
  figure (`Beats.delete` already fills `QRS_rem_pvc`/`QRS_rem_outlier`; G2 must read
  them), and the `used_outlieremoval` / "Success!" feedback flags.
  **Builds on:** F2, D2.
  **Eye-test:** `**`/`#` beats disappear on click (done, D2); deleting beats while one
  is selected does not strand the selection; running removal twice accumulates without
  an infinite loop.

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
| D1 | Calculate driver + median panel ✅ | B1,C1 | eye + auto |
| D2 | beat list + PVC/outlier flags & glyphs; Calculate flags-then-removes (fixes D1) ✅ | D1 | eye + auto |
| D3 | VCG Calculations table (~90 values + arrows); fills 6.2 + 6.4 + 6.5 readouts ✅ | D1,C2 | **auto** |
| E1 | static 3D VCG loop | D1 | eye |
| E2 | loop overlay options | E1 | eye |
| E3 | speed graph | D1 | eye |
| E4 | VCG morphology plane | E1 | eye |
| F1 | selection + selected-beat viewer (read-only) | D2 | eye |
| F2 | delete/add/update beat + Import(.anno) + recompute | F1,D1 | eye + auto |
| F3 | shift fiducials (individual + median) | F2 | eye + auto |
| F4 | remove outliers / PVCs — leftovers only (D2 landed the machinery) | F2,D2 | eye |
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

- **D3 — DONE (2026-07-13).** The Section-6 measurement readouts (= `update_gui_values.m`).
  Ported **wholesale**: that one MATLAB function sets 89 values spanning three port pages,
  so D3 fills **76** readouts (calc 6.2 + morphology 6.4 + speed 6.5 + `hr_txt`), not just
  6.2 — E3/E4 keep only their plots. New `gui/readouts.py` (spec tables + `format_matlab`
  / `format_ms` + `refresh_readouts`), driven by `MainWindow._refresh_calculations`.
  **Two §3 compute-escapes:** `metrics/intervals.py` `derived_intervals()` (JT/QTc-B/F —
  absent from the library; MATLAB computes them in the GUI) and a `decimals` arg on
  `math.matlab_round` that quantizes the **shortest decimal repr**, since naive scaling
  disagrees with MATLAB on `round(1.005, 2)`; `decimals=0` is bit-for-bit unchanged, so no
  golden moves. Both validated against MATLAB R2026a. `Controller._classify_normal` wires
  C2's dangling `pull_demographics` → `state.demographics` → new `state.normal_vals` (G3
  reuses) / `state.abnormal_vals` → the arrows. **Deviations (§4):** the Highlight
  checkbox is honored (it is a **dead control** in MATLAB — empty callback, guarding `if`
  deleted upstream — so MATLAB always draws arrows; ours re-renders on toggle), plus two
  cosmetic fixes (a duplicated caption on `svg_area_qrs_peak_angle_txt`; the morphology
  page's `"nan"` placeholder → `"0"`, matching `clear_GEH_calculations_GUI`). Fixed a
  latent bug found on the way: `_HasGEH`'s `__getattr__`-only Protocol matched *no*
  dataclass, so every real `AbnormalVals.from_vals` call failed to type-check.
  657 tests green (+59).
  **Follow-up (user-reported 2026-07-13): Calculate wiped hand-entered demographics.**
  C2 wired the demographics auto-fill to `state_changed`, which back then only Load
  emitted; D1/D2/D3 made Calculate and the Remove buttons emit it too, so every
  Calculate re-applied the *file's* demographics (all `N/A` on the de-identified
  examples) over what the user had typed. Worse than cosmetic: the *first* Calculate
  used the typed values but blanked the widgets, so a *second* Calculate silently fell
  back to the population means and the arrows changed on their own. New
  **`Controller.file_loaded`** signal — emitted by `load`/`reload`/`next_file`/
  `prev_file` only, never by Calculate/removal — and `_refresh_demographics` now
  listens to it, mirroring MATLAB (the fill lives inside `reload_Callback`,
  `:3357-3387`, not `calculate_Callback`). **Rule this establishes: anything that pushes
  file content back into a *user-editable* widget must use `file_loaded`;
  `state_changed` is for read-only readouts.** 660 tests green (+3).
- **D2 — DONE (2026-07-13).** Beat list (`BeatEditor.refresh_beats`, 1-based rows +
  `**`/`#` flags + `Annotated Beats (N)`) + PVC-triangle/outlier-circle glyphs
  (`LeadPanel._mark_flagged`). **Corrects D1:** `Controller.calculate` now mirrors
  `calculate_Callback` — `batch_calc` with removal **forced off**, then `find_outliers` +
  `find_pvcs` to *flag* the full beat set (the only source of the marks), then removal
  *only* if the Section-9 Auto boxes (= `aps.pvc_removal`/`outlier_removal`) are checked.
  Proven to converge on `batch_calc`'s own removal (example2 → the CLI's 7 beats exactly),
  so the §6 oracle holds. New `_apply_removal`/`_store_results`/`_widget_aps`;
  `remove_pvcs`/`remove_outliers` wired to the Section-9 buttons, which shrinks **F4** to
  its leftovers. Quality panels needed no work (D1 already matched `update_gui_quality.m`).
  598 tests green (+15).
- **D1 — DONE (2026-07-13).** Calculate driver (`Controller.calculate` = CLI `_run_analyze`:
  `batch_calc` + `module_output(ModuleFlags())`, real widget aps) + Section-4 median panel
  (`plots/median_beats.py`, template = `LeadPanel`). `MedianPanel` canvas swap + X-Corr/
  Prob-Counts readouts (`quality.prob_value`, green/red via `Qualparams().prob`); Section-3
  stats table from `beat_stats`. New `AppState.beatsig_vcg`; `geh` annotation → `VCGCalc`.
  Removal → F4; module-flag toggles → H3. **+Follow-up:** rhythm-strip per-beat dotted
  Qon/Qoff/Toff overlay (= `show_fiducialpts_gui.m`, from D2) + `state.qrs` refresh on
  Calculate; Load/Reload clears all Calculate results (`_clear_results` = `clear_GEH_*`).
  583 tests green (+9).
- **C2 — DONE (2026-07-13).** Wavelet + Auto-Width enable-coupling + presets + Reset +
  format-agnostic demographics loader (`io/demographics.py`, `registry.load_demographics`).
  `pull_demographics`→`state.demographics` deferred to D3; Import(.anno) reassigned to F2.
- **B3 — DONE (2026-07-13).** Load/Reload runs the full `batch_calc` wholesale (PVC/outlier/
  debug off on a `replace` copy so `state.aps` keeps widget values); Safe Mode keeps the
  lightweight `filter→VCG→peaks` path; `AppState.hr` stored-only. D1 reuses this machinery.
- **C1 — DONE (2026-07-12).** `Annoparams`↔widgets round-trip (`gui/params.py`, 38 fields,
  Sections 1/3/9). §4 deviations: HP wavelet level = direct value 6–14; median dropdown
  NNetV2/Std only. `Controller.set_params_provider`/`_build_aps`. + pacing-method mutual exclusion.
- **B2 — DONE (2026-07-12).** Load-Dir / ←→ / Reload / 3-state pacing indicator / Safe Mode;
  shared no-emit `_process`; new `AppState` file_list/file_index/lead_ispaced/ecg_format/safe_mode.
- **B1 — DONE (2026-07-10).** File load + signal info + rhythm strip; `plots/` `MplCanvas`+
  `LeadPanel` (= `display_leads.m`); `Controller.load` (no `batch_calc`); new `AppState.qrs`.
- **Phase-A cleanup pass — DONE (2026-07-10).** `gui/` code-quality sweep, pixel-identical;
  shared `ReadoutPage` base (`panels/_readout_page.py`).
- **A3b-3 — DONE (2026-07-09).** Utilities page (9 sub-panels), inert except live Dark-Mode.
  Angle converter `azel2xyz` + spatial angle deferred to H3 as a compute-escape (§3).
- **A3b-2 — DONE (2026-07-08).** VCG Calculations page (51 values / 11 panels + Data Export)
  on the shared `value_grid`; 2 new `Palette` fields `metric_svg`/`metric_sai`.
- **A3b-1 — DONE (2026-07-08).** Section-5 selector + Section-6 5-page stack + 3 plot-shell pages.
- **A3a — DONE (2026-07-07).** Sections 7–9 inert; confirmed HARD limits `_FIXED_WINDOW_SIZE`
  1648×1011 + `_LEFT_COLUMN_MIN_WIDTH` 640. Chart-interaction contract added to §3 (planning).
- **A2 — DONE (2026-07-06).** Sections 1–4 inert; `panels/` + `_widgets.py`; dropdown option-list
  constants reused by C1's `params.py`.
- **A1 — DONE (2026-07-06).** GUI skeleton; hybrid native-Qt Fusion `QPalette` theme
  (`darkmode.m` not ported), only plot-signifier RGB in `Palette`.
