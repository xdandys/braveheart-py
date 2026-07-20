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
> **Phases A, B, C, D, all of Phase E (E1–E4), all of Phase F (F1–F5), all of Phase G
> (G1–G5), and H1 are complete** — H1's seven diagnostic popups (Noise Reduction /
> Threshold / Outlier / Quality; Offsets / X-Y-Z Stats / PVC Data) all ship. Completed
> stages are collapsed to one-line pointers in §7 (+ a terse §9 ledger); the
> *how-it-was-built* detail lives in the code, its comments, and git — intentionally not
> repeated here. **Live work resumes at H2 (Export).**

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

**✅ Phase D is DONE** (three stages, collapsed to pointers). Detail: code +
comments + git + the §9 log. Human eye-tests (median panel, beat list, rhythm-strip
glyphs, green/red quality panels, the measurement table + arrows vs MATLAB) remain
**open**.

- **D1 ✅ (2026-07-13)** — Calculate driver + Section-4 median panel.
  `Controller.calculate` runs `batch_calc` + `module_output`, storing every metric object
  in `AppState` (`beats`/`medianbeat`/`median_vcg`/`beatsig_vcg`/`geh`/`lead_morph`/
  `vcg_morph`/`beat_stats`/`quality`/`correlation_test`). New `plots/median_beats.py`
  `MedianBeats` (= `display_medianbeats.m`: X/Y/Z blue + VM red medians, dotted
  constituents, dashed Q/S/Tend, blue `*` T-peak) + X-Corr / Prob-Counts readouts;
  Section-3 stats table. The rhythm strip also gains per-beat dotted Qon/Qoff/Toff
  overlays (= `show_fiducialpts_gui.m`), and Load/Reload/←→ clears every Calculate result
  (`Controller._clear_results` = `clear_GEH_calculations_GUI` / `clear_beat_listbox_GUI`).

- **D2 ✅ (2026-07-13)** — Beat list (`BeatEditor.refresh_beats`: fixed-width rows,
  **1-based** samples, `**`/`#` flags, title `Annotated Beats (N)`) + PVC-triangle /
  outlier-circle glyphs (`LeadPanel._mark_flagged` = `graph_outliers_pvcs.m`).
  **It corrects D1's Calculate semantics** — the load-bearing rule, mirroring
  `calculate_Callback`: (1) run `batch_calc` with removal **forced off** (MATLAB: *"to
  avoid endless outlier and PVC deletion"*), (2) **flag** the full beat set via
  `find_outliers` + `find_pvcs` — the sole origin of the `**`/`#` marks and the glyphs,
  which never exist if `batch_calc` removes the beats itself — then (3) remove the flagged
  beats *only* if the Section-9 **Auto** boxes (which *are* `aps.pvc_removal` /
  `aps.outlier_removal`) are checked, PVCs first. Verified to converge exactly on
  `batch_calc`'s own internal removal, so the §6 numeric oracle still holds. New
  `Controller._apply_removal`/`_store_results`/`_widget_aps`; `remove_pvcs`/
  `remove_outliers` wired to the Section-9 buttons — which shrinks **F4** to its
  leftovers. Note `#` means "flagged for removal", **not** "is a PVC" (`aps.keep_pvc`
  inverts the mask and MATLAB does not compensate).

- **D3 ✅ (2026-07-13)** — The measurement readouts, ported **wholesale** from
  `update_gui_values.m` (that one MATLAB function sets 89 values which in this port land
  on *three* pages, so D3's scope widened past the literal "Section-6.2"): **76 readouts**
  = calc page 6.2 + VCG Morphology 6.4 + VCG Speed 6.5 + `hr_txt`. **E3/E4 therefore add
  only their *plots*.** New `gui/readouts.py` (spec tables + formatters +
  `refresh_readouts`), driven by `MainWindow._refresh_calculations` — window-owned because
  one MATLAB function spans three pages and its arrow pass is gated by a checkbox on a
  fourth. ↑/↓ out-of-range arrows via `NormalVals`/`AbnormalVals`
  (`Controller._classify_normal` → new `AppState.normal_vals` — **G3 reuses this** —
  and `abnormal_vals`); C2's dangling `pull_demographics` is now wired.
  **Two §3 compute-escapes, both golden-validated vs MATLAB R2026a:** new leaf
  `metrics/intervals.py` `derived_intervals()` (JT + QTc-B/F — they exist **nowhere** in
  the library, MATLAB computes them inline in the GUI; `VCGCalc.jt_interval` is a
  *different*, Q-relative quantity), and a `decimals` arg on `math.matlab_round` that
  **quantizes the shortest decimal repr** (naive scaling disagrees with MATLAB on
  `round(1.005, 2)`); `decimals=0` is bit-for-bit unchanged, so no golden moved.
  **§4 deviation:** the **Highlight checkbox is made live** — in MATLAB 1.8.1 it is a
  **dead control** (empty callback; the `if` that once guarded the arrow block was deleted
  upstream), so MATLAB always draws the arrows. Numeric oracle unaffected — arrows are
  decoration.
  **⚠ Invariant this establishes (applies to every later stage):** anything that pushes
  **file content into a *user-editable* widget** must ride the `Controller.file_loaded`
  signal (emitted by `load`/`reload`/`next_file`/`prev_file` **only**) — **never**
  `state_changed`, which Calculate and the removal buttons also emit and which therefore
  stomps the user's typed input. `state_changed` is for **read-only readouts**.

### Phase E — VCG 3D, morphology & speed

**All complete (2026-07-19), eye-tests signed off.** The one-line pointers below are the
whole of §7's Phase-E record; the load-bearing detail — including the GL facts E1 laid that
**H4 inherits** — lives in the §9 ledger, the code, and git.

- **E1 ✅ DONE** — Static 3D VCG loop + the repo's GL foundations (Qt-free `plots/vcg_scene.py`
  geometry; `gl_view`/`gl_axes`/`gl_scatter`/`gl_support` renderer; `GLAxesBox`; the chart
  contract's GL half). **H4 reuses these.**
- **E2 ✅ DONE** — VCG loop overlay options (propagation / speed / vectors / legend /
  axes-origin), all built in the Qt-free `vcg_scene.py`.
- **E3 ✅ DONE** — VCG Speed graph + the chart contract's matplotlib half (every 2D canvas now
  carries right-click Save/Pop-Out; **G1 consumes it**). §3 compute-escape `metrics/speed.py`
  `vcg_speed`.
- **E4 ✅ DONE** — VCG Morphology best-fit-plane figure (`VcgMorphView`); added the first GL
  **surface** primitive (`PlaneMesh` / `_add_surface`), reusable by **H4**.

### Phase F — Interactive beat editing (hardest)

**All complete (2026-07-19), eye-tests signed off.** The one-line pointers below are the
whole of §7's Phase-F record; the load-bearing detail lives in the §9 ledger, the code,
and git. The whole phase hangs off one seam: `Controller._recompute_ovrbeats` (=
`calculate()` minus the auto-removal loop), which F2 introduced and F3/F5 reuse.

- **F1 ✅ DONE** — Selection + Selected-Beat Viewer (read-only): listbox + Prev/Next →
  zoomed VM beat (`plots/selected_beat.py`, 4 colored fiducial lines) + Beat-Selection
  textbox `[Qon Rpk Qoff Toff]` + green highlight on rhythm/median panels. New
  `Controller.selection_changed` + `select_beat`. **F2/F3/F5 build on this.**
- **F2 ✅ DONE** — Delete / Add / Update beat (textbox) + Import(.anno) + recompute; the
  `Controller` `delete_beat`/`add_beat`/`update_beat`/`read_anno`/`set_manual_beats`
  methods, all through `_recompute_ovrbeats`.
- **F3 ✅ DONE** — Shift fiducials (individual + median); `Controller.shift_fiducial(pt,
  shift, *, median)`. The individual ±1 nudge is a **view-only textbox bump committed by
  Update** — the same drag→textbox→Update decoupling **F5 reuses**.
- **F4 ✅ DONE** — Remove Outliers / Remove PVCs: pure leftovers (D2 landed the batch
  machinery). F4 added only the **stale-selection guard** (`state.selection = 0` =
  MATLAB `active_beat_number = 1`). Accumulated PVC/outlier locations survive the
  `ovrbeats` round-trip; **G2 consumes them.**
- **F5 ✅ DONE** — Draggable fiducial lines: the 4 fiducials drag horizontally (bounded
  `[Qon-50, Toff+50]`, snapped), writing the textbox on release; **Update commits**
  (reuse F2). **Deviation:** matplotlib mouse events, not `pg.InfiniteLine` (F1 built the
  viewer as an `MplCanvas`); pop-out is a *live* editor too (better than MATLAB).

### Phase G — Secondary figures & reporting

- **G1 ✅ DONE** — Section-7 viewers: 12-Lead ECG / X,Y,Z VCG / Median Beats + the Gridlines
  dropdown, = `view_12lead_ecg.m` / `view_xyz_ecg.m` / `view_median12lead_ecg.m`. New
  `plots/ecg_paper.py` (`EcgPaperCanvas` base + the three canvases); `FigureBar` launch/enable
  wiring; `mpl_canvas.open_figure_window` + a sized `_MplWindow`. **Pure view stage, no §3
  compute-escape** — every sample is read straight from golden `state.ecg`/`vcg`/`median_12l`/
  `median_vcg`. Save/Pop-Out inherited from E3's contract. Detail: §9 ledger + code + git.

- **G2 ✅ DONE** — Summary figure (main report), = `summary_figure.m`. New
  `plots/summary.py` (`SummaryCanvas`, a **direct `MplCanvas` subclass**, not
  `EcgPaperCanvas` — a plain multi-panel report, no grid): 7-row layout — median VCG beat
  (rows 0-2, VM/X/Y/Z + Qon/Qoff/Tend markers + ±0.05 mV lines + text block) then X/Y/Z/VM
  rhythm strips (rows 3-6) with R-peak scatter + PVC/Out labels. `FigureBar.summary_button`
  wired (new `_retain` helper — Summary takes no grid flags); enabled on Calculate.
  Save-.png (`<name>.png`, no suffix)/Pop-Out inherited from the `MplCanvas` contract.
  **Pure view stage, no §3 compute-escape** — QRS/QT are trivial ms↔samples conversions;
  every value read from golden `state`. Detail: §9 ledger + code + git.

- **G3 ✅ DONE** — Normal Values + Polar SVG figures (= `normal_range_figure.m` /
  `polar_figures.m`). New `plots/normal_ranges.py` (`NormalRangesCanvas`, 2×5 mixed
  polar/linear vs `NormalVals` bands, `<name>_normal_ranges.png`) and `plots/polar_svg.py`
  (`PolarSvgCanvas`, 1×4 SVG/QRS/T frontal+transverse + QRST angles + legend,
  `<name>_polar_svg.png`); both are direct `MplCanvas` subclasses (like `SummaryCanvas`).
  `FigureBar` `normal_range_button`/`polar_button` wired via the Summary path, gated on
  `is_calculated`. **Pure view stage — no §3 compute-escape** (values from golden
  `state.geh`, bands from `state.normal_vals`, red decision from `state.abnormal_vals`).
  Detail: §9 ledger + code + git.

- **G4 ✅ DONE** — Lead Morphology pop-out (= `view_lead_morph_fig.m` +
  `lead_morph_uitable.m`). The Section-5 button (was an inert stub) opens **all four**
  MATLAB windows: `plots/lead_morphology.py` — `LeadMorphologyCanvas` (4×4 median-beat
  grid + **Fixed Y Axes** right-click toggle), `SuperimposedLeadsCanvas`, `FrontalAxisCanvas`
  (polar QRS axis) — three direct `MplCanvas` subclasses; plus the first `dialogs/` module
  `LeadMorphTableDialog` (native `QTableWidget`, 16×15). `chart_menu.py` gained an
  `_extra_menu_actions` hook; `display_selector.py` wires the button (retention + `is_calculated`
  gating). Pure view stage, no §3 compute-escape. 920 green (+18). Human eye-test open. Detail:
  §9 ledger + code. **Builds on:** D3. **Auto:** equals the CLI lead-morphology columns.

- **G5 ✅ DONE** — VCG Loops figure (= `view_vcgloops.m`). New `plots/vcg_loops.py`
  (`VcgLoopsCanvas`, a direct `MplCanvas` subclass like `SummaryCanvas`): a 2×3 report over
  the median VCG — top row = the QRS/T loop projected into the Frontal (XY) / Transverse (XZ)
  / Left-Sagittal (ZY) planes as **2D** axes (fixed-camera projections, §4.1), each titled with
  its `loop_rotation_dir` CW/CCW direction (bases verbatim from `view_vcgloops.m:26-32`, over
  `median_vcg[Q:S]`), black-start/green-S/red-Tend markers, a `jet_r` progression scatter, and
  dashed zero lines; bottom row = the Median X/Y/Z traces with Q/S/Tend markers + a
  QRSon/QRSoff/Toff legend on Z. `FigureBar.view_vcgloops_button` wired via the Summary path,
  gated on `is_calculated`. Save-.png (`<name>_vcg_loops.png`) / Pop-Out inherited; the MATLAB
  "Toggle Color" button becomes a checkable right-click action (G4 `_extra_menu_actions`
  pattern). **Pure view stage, no §3 compute-escape** (`loop_rotation_dir` already golden; every
  sample from golden `state.median_vcg`). **§4.1 deviations:** 2D projections (not 3D
  `plot3`+`view`); green S on the *true* S sample (MATLAB top-row `X(fp.S-fp.Q)` is one sample
  early); Left-Sagittal loop line sliced `Q:Tend` for consistency. +11 tests. Human eye-test
  open (needs the R2026a `_vcg_loops.png` reference; confirm progression direction + projection
  orientation aren't mirrored). **Builds on:** D1, G3. **Auto:** CW/CCW labels equal
  `loop_rotation_dir` over `median_vcg[Q:S]`.

### Phase H — Diagnostics, utilities, animation, export, polish

- **H1 ✅ DONE** — Diagnostic popups (all 7): Noise Reduction / Threshold / Outlier / Quality
  (= `noise_reduction_figure.m` / `threshold_figure_gui.m` / `outlier_figure.m` /
  `quality_figure.m`) + Offsets / X-Y-Z Stats / PVC Data (= `median_offset_measure_GUI.m` /
  `xyz_stats.m` / `pvc_data_visualization.m`). Seven view-only `plots/` `MplCanvas` subclasses
  + `gui/diagnostics.py` bundles + `Controller` recompute methods, wired to the Section-1/4/9
  button stubs with the standard retention/gating pattern (Offsets/Filtering/Threshold on
  `is_loaded`; Outlier/Quality/X-Y-Z Stats/PVC Data on `is_calculated`). Two §3 compute-escapes,
  both golden: `signal.baseline_wander_trend` + `metrics/xyz_stats.py` `xyz_beat_stats`. Detail:
  §9 ledger + code + git. **Builds on:** B1, D2, D3. Human eye-test open (capture the R2026a
  screenshots while the trial lasts).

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
| E1 | static 3D VCG loop (+ Views, Full VCG, chart contract's GL half) ✅ | D1 | eye + auto |
| E2 | loop overlay options (propagation/speed/vectors/legend/axes-origin) ✅ | E1,E3 | eye + auto |
| E3 | speed graph (+ chart contract's matplotlib half) ✅ | D1 | eye + auto |
| E4 | VCG morphology plane ✅ | E1 | eye + auto |
| F1 | selection + selected-beat viewer (read-only) ✅ | D2 | eye |
| F2 | delete/add/update beat + Import(.anno) + recompute ✅ | F1,D1 | eye + auto |
| F3 | shift fiducials (individual + median) ✅ | F2 | eye + auto |
| F4 | remove outliers / PVCs — leftovers only (D2 landed the machinery) ✅ | F2,D2 | eye |
| F5 | draggable fiducial lines (mpl events, not pg.InfiniteLine; pop-out editable) ✅ | F1,F2 | eye |
| G1 | Section-7 viewers (12L/XYZ/Median ECG-paper figures + gridlines) ✅ | B1,D1 | eye |
| G2 | summary figure ✅ | D2,F4 | eye + auto |
| G3 | normal values + polar SVG ✅ | D3,C2 | eye |
| G4 | lead morphology pop-out (4 windows + Fixed-Y toggle + table dialog) ✅ | D3 | eye + auto |
| G5 | VCG Loops figure (Section-7 8th button; 2×3 loop-plane report + Toggle-Color) ✅ | D1,G3 | eye + auto |
| H1 | diagnostic popups — noise/threshold/outlier/quality + offsets/xyz-stats/pvc-data ✅ | B1,D2,D3 | eye + auto |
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

- **H1 — DONE (2026-07-20).** Diagnostic popups — **all 7 figures**. The final three
  (**Offsets** = `median_offset_measure_GUI.m`, **X/Y/Z Stats** = `xyz_stats.m`, **PVC Data** =
  `pvc_data_visualization.m`) shipped this session: `plots/offset_correction.py`
  (`OffsetCorrectionCanvas` 8×2 + `OffsetVmCanvas`), `plots/xyz_stats.py`
  (`XyzStatsCanvas(controller, lead)`), `plots/pvc_data.py` (`PvcDataCanvas`); three
  `gui/diagnostics.py` bundles (`OffsetDiagnostics`/`XyzStatsDiagnostics`/`PvcDiagnostics` +
  `PvcLeadStats`); three `Controller` methods (`offset_diagnostics`/`xyz_stats_diagnostics(lead)`/
  `pvc_diagnostics`); the `offsets_button` (load_panel, 2 windows, gate `is_loaded`),
  `x/y/z_stats_button` (median_panel, gate `is_calculated`), `pvc_data_button` (removal_panel,
  gate `is_calculated`) stubs wired with the standard retention pattern. **One §3 compute-escape:**
  new leaf `metrics/xyz_stats.py` `xyz_beat_stats` (per-beat SVG/SAI), MATLAB-golden vs R2026a
  (`gen_xyz_stats_golden.m` → `goldens/xyz_stats.mat` ex1–4, `test_xyz_stats.py` max|Δ|~1e-12).
  +18 tests. Human eye-test open.
  **Facts to not re-derive (final three figures):**
  - **All the heavy compute already existed and is golden** — Offsets only re-derives the
    uncorrected VCG via golden `VCG.from_ecg(ecg_raw, aps)` (state.ecg/vcg are the corrected
    pair); PVC Data re-runs golden `com_or_rpeak` + `pvc_stats` per X/Y/Z lead exactly as
    `Beats.find_pvcs` does but **keeps** the N×N `norm_corr_matrix`/`rmse_matrix`/`max_index`
    that `find_pvcs` discards (mirrors how `outlier_diagnostics` re-runs `find_outliers`). The
    **only** genuinely new quantity was the per-beat SVG/SAI vectors (`VCGCalc` carries only the
    *median-beat* SVG/SAI) → `xyz_beat_stats` = golden `saiqrst` per beat + `sample_time*trapz`.
  - **The golden pins the transform, not the pipeline.** `xyz_stats.mat` stores the exact VCG
    leads + 1-based fiducials the Controller feeds (`filtered_vcg`/`beats_final`) alongside the 7
    output arrays; the test rebuilds a `VCG`/`Beats` from those and checks `xyz_beat_stats`, so
    it's independent of the (separately golden) upstream. Fiducials are −1 to 0-based; the
    `Q:Tend` slice is 0-based-inclusive `[q:tend+1]`.
  - **Offsets is 8×2 row-major** (= MATLAB `subplot(8,2,i)`): 12 ECG leads in the port's ECG12
    order (`I,II,III,avR,avF,avL,V1..V6`) then X/Y/Z/VM; accessed by *name*, labelled by name.
    Legend on panel 1 + the VM panel; the VM detail figure adds a dashed 0.05 mV line. MATLAB's
    blocking "Baseline Correction Off" msgbox → an in-figure title note (`baseline_on`).
  - **X/Y/Z Stats is one lead-parameterized canvas** (`XyzStatsCanvas(controller, "X"/"Y"/"Z")`,
    `_make_twin` carries the lead — the G4/G5 extra-state precedent): 2×4 grid, four per-beat
    panels (SVG red / SAI blue / QRS-dur fg / QT magenta, each + dashed median + dotted 25/75
    view-layer `np.percentile`) and a merged right block for the median overlay (green median,
    dotted constituents, dashed Qon/QRSoff/Toff, `correlation_test` readout).
  - **PVC Data is a 13-row stack** (X→rows 0–2, Y→4–6, Z→8–10, rows 3/7/11 spacers, row 12 =
    ≥2-of-3 consensus). x-corr text bold-red where `>pvcthresh`; RMSE text bold-red where
    `<=rmse_pvcthresh` (both = "beats agree" → so a clean rhythm prints all-red, faithful). The
    reference row is `matrix[max_index]` (0-based); the displayed "Beat N Reference" is
    `max_index+1`.
  **Facts to not re-derive (first four popups):**
  - **Button → figure map (verified in `braveheart_gui.m`):** Filtering →
    `noise_reduction_button` → `noise_reduction_figure`; Threshold → `threshold_fig_button`;
    Outlier Data → `outlier_button`; Quality → `quality_button`. The Section-1 **Offsets**
    button is a *different* figure (`median_offset_measure_GUI.m`) — **not** H1, left inert;
    `X/Y/Z Stats` / `PVC Data` likewise map to non-H1 figures. Gate: Filtering/Threshold on
    `is_loaded` (need raw+filtered ECG / VCG), Outlier/Quality on `is_calculated`.
  - **The wander trend is its own quantity.** The overlay's blue-dashed trend uses
    `aps.wavelet_name_highpass`/`wavelet_level_highpass` (default `db4`/10) + `maxRR_hr`;
    `noise_test`'s LF component uses the auto level (0) + `hr=30`. Different — hence a
    distinct `baseline_wander_trend`, not a `noise_test` field. It's linear, so computing on
    the *unscaled* leads and applying `scale=10` in the canvas is exact.
  - **Threshold guide line = MATLAB `quantile(abs(vm),100)(th)`** = probability `(th-0.5)/100`
    on the `((i-0.5)/n)` plotting grid with endpoint clamping (`_percentile_line` via
    `np.interp`); view-layer only. The filled peak markers on the *filtered* panel sit at the
    **unfiltered** `vm` height (`threshold_figure_gui.m:143` quirk, kept). Refractory windows
    are alternating red/blue `axvspan`s at 0.15 alpha; the overlap purple emerges from alpha
    compositing (legend swatch uses the resolved `[0.851,0.7255,0.8745]`).
  - **Outlier figure order ≠ matrix order.** `find_outliers` rows are QR/RS/JT/RT/QT/Area;
    the figure stacks QR, **RT**, RS, JT, QT, Area (`_ROWS` maps row→subplot). Flagged values
    print bold; on the black/fg bars the flagged text flips to `fig_bg` (= MATLAB white-on-
    black). Per-beat `area` = `round(trapz(VM[Q:Tend]))` recomputed in the controller
    (matches `find_outliers`'s own internal area, so the printed number == the flag's driver).
  - **Quality dashboard field order is hardcoded** (`_CELLS`), *not* `Quality.labels()` order
    (they differ — `missing_lead` sits at cell 10). Green iff the flag field `== 0`. Cells 14
    (NNet Flag = `nnet_flag or nnet_nan`) / 15 (Sum SE, color from `nnet_se`, prints
    `round(sum_se,1)`) grey out unless `median_reanno_method` is NNet / NNetV2 respectively.
- **G5 — DONE (2026-07-20).** VCG Loops figure (= `view_vcgloops.m`). New
  `plots/vcg_loops.py` (`VcgLoopsCanvas`, direct `MplCanvas` subclass); the pre-existing but
  inert `FigureBar.view_vcgloops_button` wired via the Summary launch path + `is_calculated`
  gating. A 2×3 report: three plane projections (top) + three median traces (bottom). +11 tests.
  Human eye-test open.
  **Facts to not re-derive:**
  - **Rotation-label bases are plane-specific and live in `view_vcgloops.m:26-32`** —
    `(normal, horizontal, vertical)` = Frontal `([0 0 -1],[1 0 0],[0 -1 0])`, Transverse
    `([0 -1 0],[1 0 0],[0 0 -1])`, Left-Sagittal `([1 0 0],[0 0 1],[0 -1 0])`, threshold `0.1`,
    over `median_vcg[Q:S]`. These are **not** the `metrics/vcg_morphology.py` bases; don't reuse
    those. The `[0 0 1]`/`[0 -1 0]`/`[-1 0 0]` triples in the §7 scope text are the 3D `view()`
    *camera* angles, a different thing.
  - **2D projection axis map:** Frontal = X (horiz) vs Y (invert-y); Transverse = X vs Z
    (invert-y); Left-Sagittal = Z (invert-x) vs Y (invert-y). `set_aspect("equal")` per panel
    (= MATLAB DataAspectRatio [1 1 1]) → panels render at unequal heights; that's faithful.
  - **Progression scatter** = `cm.jet_r`, `c=linspace(1,256, S-Q)` over the QRS portion only
    (MATLAB `flipud(jet)` + `round(linspace(1,256,n_points))`, `n_points=S-Q`); the three
    `PathCollection`s are retained so the "Toggle Color" right-click action flips `set_visible`.
  - **Fiducials via `plots/_fiducials.fiducial()`** (0-based); loop slice `X[q:tend+1]`
    (MATLAB `Q:Tend` inclusive). Green S uses `slice[s-q]` = the true S sample — the natural
    0-based index fixes MATLAB's top-row 1-sample-early `X(fp.S-fp.Q)` quirk (§4.1).
- **G4 — DONE (2026-07-20).** Lead Morphology pop-out (= `view_lead_morph_fig.m` +
  `lead_morph_uitable.m`). New `plots/lead_morphology.py` (`LeadMorphologyCanvas` /
  `SuperimposedLeadsCanvas` / `FrontalAxisCanvas`, direct `MplCanvas` subclasses) + the first
  `dialogs/` module (`LeadMorphTableDialog`). The Section-5 `lead_morph_button` stub is wired in
  `display_selector.py` to open all four windows (retention + `is_calculated` gating); `chart_menu.py`
  gained `_extra_menu_actions(menu)` (the Fixed-Y toggle rides it). 920 green (+18). Human eye-test open.
  **Facts to not re-derive:**
  - **Three lead orders.** Grid uses `lead` order `I,II,III,avF,avL,avR,V1..V6,X,Y,Z,VM`; the table
    uses `avR,avL,avF` (`uitable.m:47`); the port's ECG12 index is `avR,avF,avL`. All access is by
    *name*, never index. `LeadMorphology` prefixes `L1/L2/L3` ↔ signal attrs `I/II/III`; subplot
    title = the ECG12 attr (MATLAB's `fn_sig{i+2}`).
  - **Table VCG-row area cells come from `state.geh`, not `lead_morph`** (VCG leads carry no
    `*_qrs_area`): X/Y/Z ← `geh.{}Q_area`/`{}T_area`/`svg_{x,y,z}` (QRST cell = the SVG component,
    not a sum), VM ← `VMQ_area`/`VMT_area`/(sum) (`uitable.m:120-134`).
  - **Frontal full circle:** `set_thetamin/max(±180)` must come AFTER `set_thetagrids` — the grids
    otherwise pull theta to the tick span and render a half-circle (matplotlib-version-dependent).
    `set_theta_direction(-1)` + zero `"E"` = ECG convention (+90° = inferior); band = one `fill_between`
    wedge.
  - **Fixed-Y toggle (`LM_scale_y`)** = one shared *height* per panel, each translated to re-center
    its own signal (not a literal shared `set_ylim`); rides `_extra_menu_actions`, `_make_twin` copies
    `_fixed_y` (class default `False`).
  - **Table dialog** is a plain-Qt snapshot (no chart contract, native `QPalette`); Ctrl+C + right-click
    "Copy to clipboard as CSV" do range/full-table copy (Qt's default grabs one cell). Tests must retain
    the dialog ref or Qt deletes the C++ table.
- **G3 — DONE (2026-07-20).** Normal Values + Polar SVG figures (= `normal_range_figure.m`
  / `polar_figures.m`). New `plots/normal_ranges.py` (`NormalRangesCanvas`) + `plots/polar_svg.py`
  (`PolarSvgCanvas`), both **direct `MplCanvas` subclasses** (like `SummaryCanvas`, no ECG-paper
  grid); `FigureBar` `normal_range_button`/`polar_button` wired via the Summary path, gated on
  `is_calculated`. **Pure view stage, no §3 compute-escape** — the normal-range regression is the
  library's already-golden `NormalVals`/`normal_ranges`; the figures only plot. 887 green (+25,
  `test_normal_ranges.py`/`test_polar_svg.py`). Eye-test open (capture MATLAB refs from the
  R2026a app while the trial lasts). **Facts to not re-derive:**
  - **The field name is the join key** across `state.geh` (`VCGCalc`), `state.normal_vals`
    (`[LLN,ULN]` arrays), and `state.abnormal_vals` (0/±1 flags) — same `getattr` join `readouts.py`
    uses. The 10 comparable metrics are `NormalVals.labels()[5:]` (= `normal_range_figure.m`'s
    `start=6..15`); `_PANELS` pairs each with its title + render kind.
  - **Red decision reuses `abnormal_vals`** (`flag != 0`), *not* an inline recompute — the library
    already computed MATLAB's `< LLN || > ULN` (NaN → flag 0 → black), so this is faithful + DRY.
  - **sgtitle reads the *raw* `state.demographics`** (age/male/white/bmi can be `None`→"N/A"),
    NOT `normal_vals` (whose blanks are backfilled with population means) — else "N/A" would show as
    47.9/0.38/etc. `hr` is passed to `NormalVals` but unused by the figure itself.
  - **The MATLAB "0.5°-spoke-loop + white-mask" band becomes one `fill_between` polar wedge** — a
    filled annular sector `[LLN,ULN]×[mag_lo,mag_hi]` (polar_svg) or `[LLN,ULN]×[0,1]` (normal_ranges).
  - **Polar axes need `PolarAxes` typing** (matplotlib's `set_thetamin`/`set_thetagrids`/
    `set_theta_zero_location`/`set_theta_direction` live on `PolarAxes`, not `Axes`) — `add_subplot(
    projection="polar")` is typed `Axes` by the stubs, so the polar-drawing helpers take `PolarAxes`
    and the call sites `cast`. First matplotlib-polar use in the repo (E1–E4 were pyqtgraph GL).
  - **Both `_build` call `set_size_inches`** (15×5 / 21×4) — these figures are extreme-aspect
    (3:1 / 5:1) but a `Figure()` defaults to 4:3, so the Save-.png export (which renders the
    figure at its *current* size, and headless never gets resized by a window) came out cramped
    with a clipped title + overlapping ticks. Setting the aspect up front fixes both the embedded
    canvas and the export. (Summary didn't need this — 1200×900 ≈ the 4:3 default.)
  - **§4 deviations (cosmetic):** MATLAB-hardcoded-black lines follow `palette.vert_lines`
    (visible in dark mode); SVG/QRS/T vectors reuse `palette.loop_vector_svg`/`loop_qrs`/`loop_t`
    (theme-invariant `[0 0.7 0]`/blue/red); band-yellow `[1 1 .6902]` / gray `[0.4 0.4 0.4]` /
    orange `[0.91 0.41 0.17]` are module constants (summary.py `_Y_COLOR` precedent). Values labeled
    via `readouts.format_matlab(v, 1)` (num2str-style). Export suffixes `_normal_ranges`/`_polar_svg`
    (EcgPaperCanvas convention), window sizes 1500×500 / 2100×400 (MATLAB figure sizes). The
    Head/Feet + Anterior/Posterior orientation labels are `transAxes` per-axis (MATLAB uses
    figure-level annotations with copy-pasted coords) so they track the axis in the Qt layout.
- **G2 — DONE (2026-07-20).** Summary figure (main report), = `summary_figure.m`. New
  `plots/summary.py` → `SummaryCanvas`, a **direct `MplCanvas` subclass** (NOT
  `EcgPaperCanvas`), `GridSpec(7,1)`: median VCG beat rows 0-2, X/Y/Z/VM rhythm strips
  rows 3-6. `FigureBar.summary_button` wired via a new `_retain` helper (Summary has no
  grid flags, so can't use the grid-flag `_open`); enabled on `is_calculated`. Pure view,
  no §3 compute-escape (QRS/QT are `(S-Q)`/`(Tend-Q)` ms↔samples). 862 green (+12,
  `test_summary.py` incl. auto text-block parity); eye-test signed off. **Non-obvious:**
  - **VM = `palette.xyz_ecg`** here (MATLAB `colors.xyzecg`, blue/yellow), NOT the
    `vm_ecg` red the embedded panels use. **Y/Z traces hardcoded** `(0.85,0.325,0.098)` /
    `(0.929,0.694,0.125)` (default ColorOrder 2/3, theme-invariant). **R-peak scatter =
    `full_vcg_marker`**. Everything else = `vert_lines` (txtcolor); Qoff = `blue_text`.
  - **PVC/Out labels** (`beats.QRS_rem_pvc`/`_outlier`, 0-based) place polarity-aware
    (`_label_beats`): va flips on the strip midpoint so downward peaks (Z, `example2.xml`)
    don't clip off the bottom; `clip_on` guards the right edge. Text block uses `va="top"`
    (baseline overflowed the top spine). Empty for `example1` → test injects via
    `dataclasses.replace`.
  - Legend box themed to `fig_bg` (MATLAB sets only `TextColor`, box inherits the figure).
- **G1 — DONE (2026-07-19).** Section-7 viewers: **12-Lead ECG** (`view_12lead_ecg.m`),
  **X,Y,Z VCG** (`view_xyz_ecg.m`), **Median Beats** (`view_median12lead_ecg.m`) + the
  **Gridlines** dropdown (All/Maj/Min/None). New `plots/ecg_paper.py` — an `EcgPaperCanvas`
  template-method base (`_layout()` → the base draws paper/grid/traces/labels/aspect) with three
  concrete canvases; `FigureBar` gained `_grid_flags`/`_open`/`_update_enabled` + a retained
  `_figure_windows` list; `mpl_canvas` gained `open_figure_window` + a canvas-sized `_MplWindow`
  (pop-out now routes through it too). **Pure view stage — NO §3 compute-escape** (every sample
  read verbatim from golden `state.ecg`/`vcg`/`median_12l`/`median_vcg`); Save-.png/Pop-Out
  inherited from E3. 850 green (+13, `test_ecg_paper.py`). Self-render + human eye-test signed
  off (renders match the MATLAB ECG-paper look). **Facts to not re-derive:**
  - **These are NOT the embedded Section-2/4 panels.** `LeadPanel`/`MedianBeats` show
    autoscaled traces with R-peaks/fiducials; the Section-7 figures are ECG-paper *printouts* —
    single `axis off` axis, leads stacked at fixed mV offsets, a 1 mV/200 ms calibration pulse
    per trace, a manual pink/salmon grid, a white paper rect, square `daspect` (200 ms ≡ 0.5 mV),
    no markers. Different figures → net-new canvases, no reuse of the panels.
  - **Grid is manual `LineCollection`s, not `ax.grid`** — MATLAB draws individual `line()`s
    (minor pink `[.937 .667 .667]`, major salmon `[.902 .392 .392]`, both lw 0.8) confined to the
    paper, and sets `axis off`. Dropdown → `(majorgrid, minorgrid)` gates the two collections.
    Grid + paper + traces are **theme-invariant** (an ECG printout is white/black in both modes);
    only the figure surround + labels/title follow the `Palette`.
  - **Grid snapshot at launch, not live.** `FigureBar._open` reads `grid_combo` when the button is
    clicked (= MATLAB reading `grid_popup` in the callback) and passes the flags to the canvas;
    changing the dropdown afterwards does not touch an open window. `_make_twin` copies the flags.
  - **12-lead clinical reorder is load-bearing** (`view_12lead_ecg.m` renames `fn_ecg{6..8}`):
    display order is `I,II,III,avR,avL,avF,V1..V6`, **not** the library's `LEAD_ORDER`
    (`...avR,avF,avL...`). Hardcoded as `_TWELVE_ORDER`.
  - **Median 4×4 signals + labels are explicit** (not positional), so nothing depends on the
    MATLAB `ECG12` field order (`I,II,III,avF,avL,avR,...`, which the `fn{...}` label indices
    rely on). Rows bottom→top: `X,Y,Z,VM` / `V3,V4,V5,V6` / `avL,avR,V1,V2` / `I,II,III,avF`;
    one Line2D per row (4 beats NaN-separated) → 4 traces but 16 column labels. Dynamic per-row
    spacers (`|max-min|`), `yceil = Σspacer + 0.6`.
  - **Label color splits by location** (`_label_color`): the median's column labels sit **on
    the white paper**, so they're always black (MATLAB draws them with **no** `Color` arg — a
    theme-foreground white vanished in dark mode, the one eye-test miss); the 12L/XYZ labels
    sit in the **dark left gutter**, so they follow the theme fg (MATLAB `Color=colors.txtcolor`).
    The title stays theme-fg (it's in the dark figure margin, not on paper).
  - **`_mround`** (half-away-from-zero) for the pulse sample counts — `np.round` is banker's and
    disagrees at the `.5` boundary (e.g. 250 Hz `sq/4 = 12.5`).
  - **§4 placement deviation** (user-confirmed): the canvases live in `plots/ecg_paper.py`
    (with every other `MplCanvas` subclass), **not** the §3 `dialogs/` sketch. `dialogs/` is
    still unbuilt; revisit when G2/G3/H1 land their report windows.
- **F5 — DONE (2026-07-19).** Draggable fiducial lines in the Selected-Beat Viewer, =
  `draggable.m` + `update_drag_*` (`braveheart_gui.m:1099-1102`). New
  `SelectedBeatViewer.fiducial_dragged` signal + `_on_press`/`_on_motion`/`_on_release`
  + pure `_clamp_snap`; `BeatEditor._on_fiducial_dragged` writes the textbox column
  (refactored a shared `_set_textbox_column`, now used by both the drag and F3's ±1
  nudge). No new §3 compute-escape (pure view interaction). 837 green (+8,
  `test_fiducial_drag.py`). **Facts to not re-derive:**
  - **Deviation from the F5 spec text.** The scope said `pg.InfiniteLine` +
    `sigPositionChangeFinished`, but F1 built the viewer as a matplotlib `MplCanvas`
    (for the Save/Pop-Out chart contract + 2D-stack consistency), so dragging is
    matplotlib mouse events instead — **same behavior, different widget** (user-confirmed
    §4-style faithful-behavior port). No pyqtgraph in the 2D stack.
  - **Drag→textbox→Update decoupling preserved** (`draggable.m`'s empty textbox
    callback + separate Update). The drag only *stages* the sample in
    `beat_selection_edit`; the unchanged F2 `update_beat` path commits + recomputes.
    Drag never touches `state.beats`.
  - **Snap + bounds:** clamp continuous to `[Qon-50, Toff+50]` (= the viewer's `xlim`,
    one window for all four lines from the beat's Qon/Toff) then `round()` on release —
    matching draggable's clamp + `update_drag_*`'s `round(XData)`. Column map
    Qon→0/Rpk→1/Qoff→2/Toff→3 (`_TEXTBOX_IDX`); the box is 1-based, so +1 on write.
  - **R-peak "2nd X-coordinate"** (`update_drag_rpeak` reads `xdata(2)`) is a MATLAB
    vertical-line artifact — both endpoints are equal — so the port reads the single
    snapped x for every line. Not load-bearing.
  - **Pop-out is a *live* editor (better than MATLAB).** MATLAB's popped-out figure is
    dead; here `SelectedBeatViewer._make_twin` relays the twin's `fiducial_dragged` back
    through the embedded viewer's signal, so a drag in the standalone window updates the
    Beat-Selection textbox and commits via Update just like the embedded viewer.
  - **Headless-testable drag:** handlers read only `event.inaxes/.xdata/.button` and
    hit-test in data coords (no renderer), so a `SimpleNamespace` stand-in event drives
    a full press→motion→release in `tests/gui/`.
- **F4 — DONE (2026-07-19).** Remove Outliers / Remove PVCs — pure "leftovers" after D2
  (= `remove_outliers_GUI.m`/`remove_pvcs_GUI.m`). **Only real change:** the stale-selection
  guard `state.selection = 0` in `Controller._remove_flagged` (MATLAB `active_beat_number = 1`,
  `:70`/`:67`) — supersedes F1's clamp-to-*last*, which is now just the no-crash floor. 829 green.
  **Not re-derived:** accumulation already worked (`Beats.delete` → `QRS_rem_pvc/outlier`,
  preserved by the `ovrbeats` round-trip; **G2 consumes**); `used_*`/`num_*emoved` + removal
  "Success!"/`success_txt` **not ported** (dead in MATLAB / export-only → H2); no re-flag of
  survivors (keeps D2's flag-once design, so a second empty click stays inert).
- **F3 — DONE (2026-07-19).** Shift fiducials (individual + median), = `shift_annotations_GUI.m`
  + the `shift_annotations` wrapper. New `Controller.shift_fiducial(pt, shift, *, median)`
  (+ `_recompute_median_metrics`) + Section-8 button wiring; the UI shell already existed.
  **No new §3 compute-escape** (reuses golden `Beats.shift_*` + `twave_values`). 828 green (+12).
  **Facts to not re-derive:**
  - **Two paths.** `median=False` shifts *all* beats then reuses F2's `_recompute_ovrbeats`
    (batch_calc re-averages + reflags). `median=True` shifts only `medianbeat`, recomputes the
    T-peak, re-derives correlation/geh/lead_morph/vcg_morph/quality **without** batch_calc (no
    re-averaging — the manual median edit must survive); beats/beat_stats/qrs/median_vcg untouched.
  - **Button→fiducial ≠ label:** Qon→`Q`, Rpk→`R`, **Qoff→`S`**, **Toff→`Tend`** (`_SHIFT_PT`).
  - **T recompute is 1↔0-based:** `twave_values` 1-based, `Beats` 0-based; the +1/−1 cancel in the
    additive `delta`. Port `twave_values` *raises* on a <3-sample T window (MATLAB→NaN) — caught,
    T left unchanged (a normal ±N shift never collapses it).
  - **±1 nudges are dual-mode:** median → `shift_fiducial(±1, median=True)`; **individual →
    view-only** bump of the F2 Beat-Selection textbox, committed by **Update** (**F5 reuses** this).
  - **Rpk shift disabled only in median mode** (`_on_median_toggled`); shifts all R-peaks otherwise.
  - **Three new `AppState` fields** (`median_12l`/`noise`/`nqrs_orig`) let the median branch rebuild
    `module_output`/`Quality` without batch_calc (`state.hr` already covered the rest).
- **F2 — DONE (2026-07-19).** Delete / Add / Update beat + Import(.anno) + recompute, = the
  `remove/add/update_selectbeat` wrappers + `import_fidpts_button_Callback`. New `Controller`
  `delete_beat`/`add_beat`/`update_beat`/`read_anno`/`set_manual_beats`, all through one
  `_recompute_ovrbeats(beats, *, reflag)` = `calculate()` minus the auto-removal loop. 816
  passed +1 skipped (+11, `test_beat_edit.py`). **Facts to not re-derive:**
  - **Add appends *unsorted*** (MATLAB `Beats.m:306`); the eye-test's "re-sort" was wrong.
  - **Edits reflag, Import does not** — the buttons re-run `find_outliers`/`find_pvcs` so
    `**`/`#` track the edit; `import_fidpts` sets beats verbatim (`reflag=False`).
  - **Import pushes params to the widgets *before* recompute** — `_recompute_ovrbeats` reads
    them back via the C1 `_widget_aps` provider; `from_annoparams` unchecks the Section-9 Auto
    boxes (pushed removals = 0), All-Auto (no `Annoparams` field) unchecked explicitly.
  - **Delete** clamps `state.selection` and no-ops at one beat (`length(...Q) > 1` gate).
  - **`beat_stats` RR% divide** is `np.errstate`-guarded: coincident R-peaks (a beat re-added
    onto its own `QRS_rem_*` marker) give a zero RR → Inf, matching MATLAB; only numpy warned.
- **F1 — DONE (2026-07-19).** Selection + Selected-Beat Viewer (read-only), = the read path of
  `activebeats_list_Callback`. New `Controller.selection_changed` + `select_beat(index)`; new
  `plots/selected_beat.py` `SelectedBeatViewer` (VM windowed to `[Qon-50, Toff+50]`, 4 colored
  fiducial verticals); green highlight on `LeadPanel`/`MedianBeats`. 812 tests green (+8).
  **Facts to not re-derive:**
  - **Selection is controller-owned via the narrow `selection_changed` signal** (not
    `state_changed`, which would churn the list). `MplCanvas` auto-wires only `state_changed`/
    `theme_changed`, so the three highlighted canvases connect `selection_changed` explicitly.
  - **`refresh_beats` re-selects a *clamped* target** after its (signal-blocked) refill, so a
    removal that drops the selected beat lands on the new last beat, not row 0. **→ F4's
    stale-selection guard now has the selection it needed; F2/F3/F5 build on this.**
  - **A bare matplotlib canvas can't go in a column with no width floor:** its default 640px
    figure sizeHint blows the fixed 1648px budget (the left-column canvases are masked by that
    column's 640px floor; Section 8 has none). Fix = small figure + shrinkable size policy.
    Also, keep the axes box off the canvas edge — `MplCanvas.paintEvent`'s 2px right/bottom
    edge-cover paints over a spine flush at `right≈0.99`.
- **E4 — DONE (2026-07-19).** VCG Morphology best-fit-plane figure (`plots/vcg_morph_gl.py`
  `VcgMorphView`, = `vcg_loop_fig_GUI.m`) + its `MorphologyPage` wiring (the D3 controls were
  inert stubs). **Reuses E1/E2 wholesale** by subclassing `VcgLoopView` and overriding only
  `_build_scene` (the `_FullVcgView` pattern): GL build, `gl_available` fallback, `GLAxesBox`,
  `CameraGLView` ortho projection, the floating legend, and the right-click Save/Pop-Out
  contract all inherited. **No new §3 compute-escape:** the plane fit is the golden
  `metrics.plane_svd`; the centroid + projected loop are re-derived in the Qt-free
  `vcg_scene.build_morph_scene` exactly as MATLAB's figure does locally, and pinned by a
  headless oracle test (`test_vcg_morph_scene.py`, projected points lie in the plane, basis =
  `cent+V[:,i]`). **What E4 adds for later stages (H4 reuses):** the first GL **surface**
  primitive — a `PlaneMesh` dataclass + `VcgLoopView._add_surface` (`GLMeshItem`, translucent
  + `drawEdges` grid) + a `LoopScene.surfaces` field; an optional `Vector.tail` (basis vectors
  sprout from the centroid, not the origin); a `"patch"` legend glyph for the plane swatch; and
  a generalized `_LoopWindow` (`type(source)`) so a subclass pops out as itself. **§4 note:**
  the two View buttons swap which physiological loop is the black, plane-fitted *main* loop;
  defaults are Legend + Show Basis on, Square Axes off (`_MORPH_OPTIONS_CHECKED`).
  **Two GL-specific deviations from MATLAB (both because GL has no axis-limit clipping**, which
  MATLAB leans on): (1) the best-fit plane is meshed in its **own in-plane basis** (`V[:,0]`,
  `V[:,1]`) over the loop's footprint, not as `z=A·x+B·y+C` — the MATLAB form explodes to a
  huge Z sheet for a near-vertical plane (normal Z≈0 → `A`/`B` blow up) and swamps the loop;
  verts still lie on the plane, so the equation still holds. (2) `LoopScene.focus_bounds` +
  `VcgLoopView._frame_bounds`: the camera frames on the **main loop + plane + basis**, not the
  large secondary context loop (which still draws, extending past the frame) — else the small
  T loop shrank to a ~7% speck. Both pinned by `test_vcg_morph_scene.py`. 797 tests green (+24).
  **Eye-test signed off — kept as a deliberate improvement over MATLAB.** The hugging plane
  makes **both** Square-Axes modes usable, whereas MATLAB's Square-Axes-ON is unusable (its
  exploded `z=A·x+B·y+C` plane dominates the box) and its Square-Axes-OFF default flattens the
  QRS loop only as an *artifact* of that same plane driving `daspect auto`. Our QRS loop reads
  "rounder" because it's shown in honest proportions. Purely visual — no numeric/golden impact.
- **E2 — DONE (2026-07-19).** VCG loop overlay options — the five Section-6.1 checkboxes wired
  to `VcgLoopView` (= `plot_vcg_gui.m`'s `plot_propagation`/`plot_speed_colored`/`plot_vectors`/
  `build_legend`/`apply_axes_cosmetics`). **No new compute-escape** (the §6 numeric oracle
  already covers every value): **Vectors** read the pre-computed `state.geh` peak/area fields
  verbatim (`XQ_peak…`/`svg_x…`/`svg_area_mag`), **Speed** reuses E3's `vcg_speed.speed_3d`,
  **Propagation** is pure geometry off the shifted loop. All overlay geometry is built in the
  **Qt-free `vcg_scene.py`** (`DotCloud`/`Vector`/`SpeedOverlay`/`LegendEntry`/`OverlayOptions`,
  grown `build_loop_scene(geh=, options=)`, `SPEED_COLORMAP` jet + `speed_color_index`,
  `dashed_segments`) so it stays headlessly pinned like E1; `vcg_loop_gl.py` only renders it +
  carries the view setters. The **legend + Speed colorbar** are plain `QWidget`s parented to the
  GL view (`plots/vcg_overlays.py`); `GLAxesBox` gained the **origin↔box-edge ruler toggle**
  (`set_axes_at_origin` + the pure `ruler_endpoints`). Eye-test signed off against the live app.
  **Facts to not re-derive:**
  - **Speed replaces only the loop *lines*** — vectors/propagation still draw on top; there is
    **no checkbox interlock** (`plot_vcg_gui.m:74-90`). The builder just omits the QRS/T
    polylines when Speed is on.
  - **Speed `smax` normalises over the Q-onward tail** (`np.nanmax(speed_3d[q+1:])`), matching
    MATLAB's `max(speed_3d)`; the jet index clamps `[1,256]` (`jet(0)` would error) via
    `floor(v*256/smax + 0.5)` (MATLAB round, values ≥ 0).
  - **Vectors are drawn straight from `geh`** — its origin-shifted `[Q,Tend]`-cropped frame, not
    the loop's full-median `shift_xyz` frame, so a tip need not touch the loop. MATLAB-faithful,
    deliberately not "fixed".
  - **The overlay widgets must parent to the `QOpenGLWidget`** (`self._gl`), repositioned via an
    `eventFilter` on its resize; a sibling would be occluded by the native GL surface. They are
    also **absent from `grabFramebuffer()`** (GL framebuffer only), so `export_image` composites
    each visible overlay back on via `_paint_overlays_onto` (DPR-consistent: tag the grab with
    the widget DPR, draw in logical coords — no manual `* dpr`).
  - **Legend swatches are the representing symbol** (`LegendEntry.glyph`
    `line`/`dotted`/`ring`/`dot` + `edge`, painted by `_LegendSwatch`): loops =
    line-through-open-ring, dots = two-tone filled, peak vectors = solid, area = dashed. Rebuild
    must `show()` each new child + `grid.activate()` before `adjustSize()`, else the layout
    sizes still-hidden children as empty and the legend collapses to its margins.
  - **Pop Out inherits live state** — `VcgLoopView.adopt_state(source)` copies the overlay flags
    + `_view` *before* the rebuild and the camera opts (`center`/`distance`/`fov`/`rotation`)
    *after* (a redraw on already-present data doesn't re-frame, so the pose sticks); GL-guarded.
  - **Full VCG figure** (`full_vcg_button_Callback`, `scatter3(...,10,'filled')` then `line`) —
    **verified in R2026a**: scatter takes ColorOrder row 1 (blue `[0.066 0.443 0.745]`) and
    *advances the index*, so the line is row 2 (orange `[0.866 0.329 0]`), `LineWidth` 0.5,
    marker area 10 — small **blue filled** dots under a thin **orange** line, no QRS/T split.
    Theme-invariant `Palette` fields `full_vcg_marker`/`full_vcg_line`; `Polyline` carries
    `marker_color`/`marker_filled` so `_add_polyline` picks `GLScatterPlotItem` (filled) vs
    `RingScatterPlotItem` (median's same-hue open rings).
- **E3 — DONE (2026-07-19).** VCG Speed graph (`plots/speed_graph.py` `SpeedGraph`, dual-axis
  = `speed_graph_gui.m`): VM (left/blue) + speed (right/red), Qon/QRS-end/T-end verticals,
  fastest-QRS/T diamond+midpoint segments, dV/dt overlay + orange/purple accel markers, gray
  blanking bands, legend, save/pop-out. **§3 compute-escape** (E2 depends on it): new
  `metrics/speed.py` `vcg_speed` (`speed_3d`/`accel_3d` + 4 `min_max_locs` extrema) on the *raw
  full-length* median beat (GEH's is cropped/shifted) — golden vs MATLAB R2026a
  (`goldens/speed_trace.mat` ex1–4, max|Δ|=0); `Controller.speed_trace(blank_q, blank_t)`
  recomputes on demand (no `batch_calc`). **Chart contract's matplotlib half** brought forward
  (`ChartMenuMixin`→`MplCanvas`, `save_png.render_figure_qimage`/`save_figure_png`) → all 2D
  canvases carry right-click Save/Pop-Out; **G1 no longer owes it.** Deviations: legend on by
  default; T-blank default 20 ms (matches `Annoparams.blanking_window_t` + D3 readouts); graph
  auto-draws on Calculate; green T markers relabeled "Fastest T ..." (§4 fix over MATLAB's
  copy-pasted "QRS" mislabel). 746 tests pass.
  **Facts to not re-derive (future 2D-canvas + pop-out work):**
  - `ChartMenuMixin` sits ahead of `FigureCanvasQTAgg` in `MplCanvas`'s MRO, so the canvas base's
    `__init__`/`paintEvent`/`resizeEvent` must be called **explicitly** (`FigureCanvasQTAgg.<m>(self,
    …)`), not via `super()`, or mypy binds them to `QWidget`.
  - `Axes.clear()` on a `twinx` resets its y-label/ticks to the left, so `refresh` re-asserts
    `set_label_position("right")` each redraw; and coloring *all* twin spines paints the whole
    frame — color only the twin's right spine, hide its others.
  - Pop-out fills a resized window via **pixel-constant margins** + a `resizeEvent` handler, and a
    beside-chart legend's reserve is **measured from its true drawn width** (constant at fixed DPI,
    cached) so long labels never clip — `pop_out` uses an overridable `_make_twin` that copies the
    live display toggles onto the copy.
- **E1 — DONE (2026-07-19).** Static 3D VCG loop + the GL foundations, eye-test signed off.
  New `plots/`:
  `vcg_scene.py` (Qt-free geometry), `gl_support.py` (`gl_available` + placeholder),
  `gl_view.py` (`CameraGLView`), `gl_axes.py` (`GLAxesBox`, **E4 reuses**), `gl_scatter.py`
  (`RingScatterPlotItem`, open-circle markers), `vcg_loop_gl.py` (`VcgLoopView` +
  `FullVcgWindow`), `chart_menu.py` + `save_png.py` (§3 contract, GL half — the matplotlib
  half landed in E3). `PyOpenGL` added to the `gui` extra (pyqtgraph does not depend on it).
  No compute-escape: the builder calls the golden `shift_xyz` and only slices, plus one test
  that only runs on a real display.
  **The GL facts that cost the most to find — do not re-derive them in E2/E4/H4:**
  1. **OpenGL cannot initialize under `QT_QPA_PLATFORM=offscreen`**, which is what the whole
     GUI suite runs on (`.grab()` survives and renders blank; `show()` raises). Hence the
     geometry/rendering split: **all 3D correctness is pinned in the Qt-free scene builder**,
     and `gl_available()` swaps in a placeholder. Never import `pyqtgraph.opengl` at
     `plots/` package scope — `InfoStack` builds every center page eagerly.
  2. **GL items default to `glOptions='additive'`**, which is invisible on the light theme's
     white background. Everything must pass `glOptions='translucent'`.
  3. **`GLScatterPlotItem` has no edge color**, so MATLAB's yellow-face/black-edge dots are
     two stacked scatters — and the face one needs the **depth test off**, else it ties with
     the edge dot at equal depth and never draws.
  4. **pyqtgraph 0.14's quaternion camera is broken against PySide6**:
     `setCameraPosition(azimuth=, elevation=)` calls `QQuaternion.fromEulerAngles(vec3)`, an
     unbound overload → `TypeError`. `CameraGLView.set_pose` builds the rotation itself.
  5. **Two camera conventions that fail _silently_** (the loop still draws, just mirrored or
     upside down): the rotation's local **+Z points out of the screen**, not along the view;
     and pyqtgraph reads the rotation's **rows**, not columns, as the screen basis (hence
     `.conjugated()`). Corollary: **`GLViewWidget.cameraPosition()` reports the wrong side**
     of the scene, so `GLAxesBox` uses `CameraGLView.camera_position()` instead or it draws
     its back-walls in front. All four view presets are regression-pinned against the MATLAB
     reference screenshots in `test_vcg_loop.py` — that test caught two of these.
  6. **pyqtgraph GL is always perspective**; MATLAB axes are `Projection='orthographic'`.
     `CameraGLView.projectionMatrix` overrides the frustum with `ortho` (half-extent
     `distance*tan(fov/2)`, keeping zoom + `region` tiling), so plane-aligned views read flat.
  7. **`renderToArray` cannot render `GLTextItem`** — its `QPainter` leaves the GL context
     not-current, dropping every later item. So the PNG export **grabs the framebuffer 1:1**
     (`grabFramebuffer`, WYSIWYG) rather than oversampling; enlarge via pop-out for a bigger
     PNG. Also: `QImage.save` wants the format as **`str`**, not `bytes`, on this PySide6.
  8. **Multiple `GLViewWidget`s need `AA_ShareOpenGLContexts`** (set in `app.py` before the
     `QApplication`): pyqtgraph caches shader programs per context as class attributes, so a
     pop-out's second, unshared context can't use them and every item fails to draw.
  **§4.1 deviations:** the **Move-Camera pad now orbits the loop** (MATLAB aims it at the
  face inset, deferred to H4 — six dead buttons beside a 3D view was the worse option); the
  **camera survives a redraw** (MATLAB re-applies `view(23,-45)` on *every* redraw, so a
  checkbox threw your rotation away — Refresh keeps that job); the **origin dot follows the
  theme** (MATLAB hardcodes black, invisible in dark mode). Full VCG negates Y to reproduce
  MATLAB's `set(gca,'Ydir','reverse')`.
- **D3 — DONE (2026-07-13).** Measurement readouts = `update_gui_values.m` ported wholesale
  (76 readouts over pages 6.2 / 6.4 / 6.5 + `hr_txt`, so E3/E4 add only plots);
  `gui/readouts.py`; ↑/↓ arrows via `NormalVals`/`AbnormalVals` (`_classify_normal` →
  `state.normal_vals`, G3 reuses). Two §3 compute-escapes, golden vs R2026a:
  `metrics/intervals.py` `derived_intervals` (JT/QTc-B/F) + `math.matlab_round(decimals=)`.
  §4: the Highlight checkbox — a dead control in MATLAB — is made live. **Establishes the
  `file_loaded`-vs-`state_changed` rule** (file content → editable widget must ride
  `file_loaded`, else Calculate stomps the user's typed demographics). 660 tests green.
- **D2 — DONE (2026-07-13).** Beat list + PVC/outlier glyphs. **Corrects D1:** Calculate
  now mirrors `calculate_Callback` — `batch_calc` with removal **forced off**, then
  `find_outliers`/`find_pvcs` to *flag* the beats (the only source of the `**`/`#` marks),
  then removal *only* if the Section-9 Auto boxes are checked. Converges exactly on
  `batch_calc`'s own removal, so the §6 oracle holds. New `_apply_removal`/`_store_results`;
  Section-9 buttons wired, shrinking **F4** to leftovers. 598 tests green (+15).
- **D1 — DONE (2026-07-13).** Calculate driver (`Controller.calculate`) + Section-4 median
  panel (`plots/median_beats.py`); X-Corr / Prob-Counts readouts; Section-3 stats table;
  rhythm-strip fiducial overlays; `_clear_results` on Load/Reload. 583 tests green (+9).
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
