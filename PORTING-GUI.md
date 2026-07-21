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
> (G1–G5), and Phase H through H7 (H1, H2, H3, H4, H4b, H5, H6, H7) are complete** — H1's seven
> diagnostic popups all ship, H2 wires all five export controls (results CSV/XLSX, `.mat`
> bundle, XYZ/median waveforms, `.anno`), H3 makes the Utilities panel functional (angle
> converter, module flags, cores, View-Data, info links, error logging), H4 ships the
> Animated VCG window (3D loop + walls/shadows/drop-lines + 6 side panels + Play + Save
> video), H4b adds the show-body orientation inset (the face avatar, on the loop +
> animation window), H5 wires the file tools (threaded Batch + Convert + ECG Split),
> the MATLAB keyboard-shortcut map, and window centering, H6 wired the two dead
> Utilities buttons (Open ECG File + Sensitivity), and H7 wired the last four (About
> dialog, pacing-spike-interpolation figure, Parameter-Info + Help launchers).
> Completed stages are collapsed to one-line pointers in §7 (+ a terse §9 ledger); the
> *how-it-was-built* detail lives in the code, its comments, and git — intentionally not
> repeated here.
>
> **The GUI port (Stage 9) is now feature-complete.** The 2026-07-21 dead-widget sweep
> (Python-side per-section + reverse MATLAB-callback audit) found four clickable widgets
> routed nowhere; H7 wired all four, so every panel in every section now has a handler.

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

**All complete (2026-07-20).** Every Section-7 report + the two Section-5/7 pop-outs. Pure view
stages (no §3 compute-escape). One-line pointers below; detail in §9 + code + git. Human eye-tests
open (capture R2026a references while the trial lasts).

- **G1 ✅ DONE** — Section-7 viewers: 12-Lead ECG / X,Y,Z VCG / Median Beats + Gridlines dropdown
  (`plots/ecg_paper.py` `EcgPaperCanvas` + 3 canvases; `mpl_canvas.open_figure_window`).
- **G2 ✅ DONE** — Summary figure (`plots/summary.py` `SummaryCanvas`, direct `MplCanvas` subclass).
- **G3 ✅ DONE** — Normal Values + Polar SVG (`plots/normal_ranges.py` / `plots/polar_svg.py`,
  first matplotlib-polar use).
- **G4 ✅ DONE** — Lead Morphology pop-out: 4 windows + Fixed-Y toggle + first `dialogs/` module
  (`LeadMorphTableDialog`); `chart_menu._extra_menu_actions` hook. **Builds on:** D3.
- **G5 ✅ DONE** — VCG Loops figure (`plots/vcg_loops.py` `VcgLoopsCanvas`, 2×3 loop-plane report +
  Toggle-Color). **Builds on:** D1, G3.

### Phase H — Diagnostics, utilities, animation, export, polish

- **H1 ✅ DONE** — Diagnostic popups (all 7): Noise Reduction / Threshold / Outlier / Quality +
  Offsets / X-Y-Z Stats / PVC Data. Seven view-only `plots/` `MplCanvas` subclasses +
  `gui/diagnostics.py` bundles + `Controller` recompute methods. Two §3 compute-escapes, both
  golden: `signal.baseline_wander_trend` + `metrics/xyz_stats.py` `xyz_beat_stats`. **Builds on:**
  B1, D2, D3. Human eye-test open.

- **H2 ✅ DONE** — Export (all five controls). Results CSV/XLSX (append), `.mat`
  signals bundle, median + XYZ waveform exports, `.anno` export (+ Include-Beats),
  note field, "Success!" indicator + re-export guard (= `export_button_Callback` /
  `export_mat_data_button_Callback` / `export_xyz_waveform_button_Callback` /
  `export_medianbeat_waveform_button_Callback` / `export_csv_button_Callback`).
  **Builds on:** D3. **Auto (primary, met):** the exported results CSV is
  byte-identical to `braveheart analyze`. Human eye-test open (Success! flash +
  append across two exports). Detail in §9.

- **H3 ✅ DONE** — Utilities panel (Section 6.6): angle converter (`math.spatial_angle` +
  the existing `azel2xyz`), module-flag gating (Controller `set_module_flags_provider`
  → `calculate()`), real core count, demographics View-Data dialog, info→GitHub links,
  functional Error Logging (`gui/error_log.py`). **Builds on:** A3b-3, D3. Detail in §9.

- **H4 ✅ DONE** — Animated VCG window (= `plot_animated_VCG.m`). Standalone window: a GL
  3D loop (`AnimatedVcgView`, subclass of E1's `VcgLoopView`) with three translucent
  projection walls + gray shadow curves + a moving dot / shadow dots / drop-lines, beside a
  matplotlib 6-panel canvas (`AnimatedProjections`: XY/XZ/YZ projections + X/Y/Z traces).
  QTimer-driven Play; Save video (imageio-ffmpeg, MP4 default). Geometry is Qt-free in
  `vcg_scene.build_animation_scene`/`animation_frame` (no §3 compute-escape — only golden
  `shift_xyz`). Face inset **deferred to H4b**. **Builds on:** E1. Detail in §9. Human
  eye-test open.

- **H4b ✅ DONE** — Show-body orientation inset (= `face_figure.m` / `toggle_face_figure.m`
  + the inline inset in `plot_animated_VCG.m`). New `plots/face_inset.py` (`build_face_items`
  + `FaceInset`): a small child `CameraGLView` pinned to the loop's top-left corner, its
  rotation slaved to the host camera on `camera_changed`. The `show_body_button` toggles it
  on `VcgLoopView` (default off); the `AnimatedVcgWindow` carries it always-on. Pure §3
  view-chrome (no compute-escape, no golden), GL-only (degrades to nothing offscreen). The
  Move-Camera pad now drives the inset for free (E1's foreseen outcome). **Builds on:** E1,
  H4. Detail in §9. Human eye-test open.

- **H5 ✅ DONE** — Batch (threaded folder run) + Convert-ECG + ECG-Splitter + the
  MATLAB keyboard-shortcut map + window centering. The Batch button opens a folder
  picker and runs `run_batch` on a `QThread` (`gui/batch_runner.py` `BatchWorker` +
  `dialogs/batch_progress.py` progress/cancel dialog), reading the inline load-panel
  checkboxes (Figs/Annos/Parallel/Data) + Utilities cores combo + params/module-flag
  providers. Convert (`dialogs/convert.py`) writes unformatted `.txt` for This-File
  (Save dialog) or a whole Directory (= `batch_convert`); Split (`dialogs/ecg_split.py`)
  cuts the loaded ECG into two `.txt` halves. Shortcuts (`MainWindow._install_shortcuts`
  = `WindowKeyPressFcn`): Ctrl+E/S/L/R/B, Ctrl+←/→ file, Ctrl+↑/↓ beat, Ctrl+D delete,
  Ctrl+A All-Auto, F1 help. `_center_on_screen` (= `center_gui_figure.m`).
  **Two §3 escapes:** the IO writer (`io/writers/unformatted.py` `write_unformatted`,
  round-trip + MATLAB `%.15g` parity) that Convert/Split need, and the Qt-free summary
  renderer (`pipeline/summary_figure.py`) shared by G2's `SummaryCanvas` and the batch
  Figs output — the "full MATLAB figure set" is exactly the one per-file summary figure
  (`batchout.sumfig`). `run_batch` gained `save_figures`/`save_data`/`progress`/
  `should_cancel`; the CLI gained `--save-figures`/`--save-data`.
  **Builds on:** H2. Detail in §9. **Auto (met):** the batch `processed_ecgs_*.csv`
  stays byte-identical to `braveheart batch`. Human eye-test open.

- **H6 ✅ DONE** — gap-fill: wired the two dead Utilities-page buttons A3b-3 built but
  H3/H5 left unconnected — **Open ECG File** (`QDesktopServices.openUrl`) + **Sensitivity**
  (§3 escape `pipeline/sensitivity.py`, golden vs R2026a). **Builds on:** A3b-3, D3, H3.
  Detail in §9.

- **H7 ✅ DONE** — gap-fill #2: the last **four dead clickable widgets**, all already in
  the layout, each needing only a handler. Found by the 2026-07-21 dead-widget sweep
  (per-section Python audit + reverse MATLAB-callback audit) that ran *after* the port was
  declared complete — H6 had only swept the Utilities page, so these survived. Nothing else
  in any of the 10 sections is unwired.
  **Scope (the four, most→least user-facing):**
  1. **About dialog** — `about_button` "About" (`main_window.py:690`) is built + laid out
     but never `.connect()`-ed (only the theme button is). = `about_popup.m`: a modal with
     the BRAVEHEART wordmark, version string, and GPL-3 license + credits. **No dialog class
     exists yet** — the only genuinely *new* widget in H7 (a small `dialogs/about.py`).
     Pull the version from `resources.py`; static text, no compute-escape.
  2. **Pacing Spike Interpolation figure** — `show_spikes_button` "Show" (`load_panel.py:563`,
     in the Pacing Spike Removal box) is unconnected. = `pacer_interpolation_button_Callback`
     (`braveheart_gui.m:5999`): a 6×2 per-lead diagnostic overlaying pre-spike signal (red),
     post-interpolation signal (black), and the interpolated segments (green), gated on
     interpolate/CWT-spike-removal. **The interpolation *compute* is already ported** (it runs
     at load) — this is the 8th diagnostic popup, a view-only `MplCanvas` on the H1 pattern.
     ⚠ Verify against §3: surfacing the pre-spike vs post-interp signals may need the
     `ECG12`/pacing path to *expose* both (H1's noise-reduction popup hit the same shape) —
     if a signal isn't already retained, extract + golden it, don't recompute in the widget.
  3. **Parameter Info** — `param_info_button` "Parameter Info" (`annotation_panel.py:169`)
     unconnected. = `fid_param_help_button_Callback`: open `braveheart_firstpass.pdf`. Trivial
     one-liner via the `QDesktopServices.openUrl` blob-URL idiom the Utilities info buttons
     already use (`utilities_page.py` `INFO_BUTTONS`) — add "first-pass" to that pattern.
  4. **Help** — `help_button` "Help" (`main_window.py:689`) unconnected; F1 already routes to
     `help_button.click()` (a no-op today). No MATLAB equivalent (MATLAB reaches the manual via
     Utilities→"User Manual", already ported). **Decide:** wire it to the User-Manual URL (so
     Help + F1 both open the manual) *or* drop the button. Recommend wiring — F1 should do
     something.
  **Builds on:** A1 (header), B1/load (pacing path), H1 (diagnostic-popup pattern), H3 (info-link
  idiom). **Primary check:** eye + unit (offscreen: About text/version, the four `.connect`s
  present, Parameter-Info/Help URLs fire); golden only if #2 forces a §3 signal extraction.
  Human eye-test: About renders; Show opens the interpolation figure on a paced ECG.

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
| H2 | export (CSV/XLSX/MAT/anno) ✅ | D3 | **auto** |
| H3 | utilities panel (angle converter, module flags, cores, View-Data, info links, error log) ✅ | A3b-3,D3 | eye + auto |
| H4 | animated VCG (window: GL loop + walls/shadows + 6 side panels + Play + Save video) ✅ | E1 | eye |
| H4b | show-body orientation inset (`face_figure`) on the loop + animation window ✅ | E1,H4 | eye |
| H5 | batch (threaded) / convert / split + shortcuts + centering ✅ | H2 | eye + auto |
| H6 | gap-fill: Utilities Open-ECG-File + Sensitivity buttons ✅ | A3b-3,D3,H3 | eye + auto |
| H7 | gap-fill #2: About dialog + pacing-spike detection+interp figures + Parameter-Info/Help launchers ✅ | A1,B1,H1,H3 | eye + unit |

**Critical path to a usable app:** A1→A2→A3a→A3b-1→A3b-2→A3b-3→B1→C1→D1→D2→D3 gives *open → set
params → calculate → read all metrics* (the core clinical loop). E/F/G/H then add
visualization, editing, figures, and utilities and can be reordered by priority.

---

## 9. Change log

Terse ledger — one entry per stage. Load-bearing decisions live in the plan body
(§3/§5/§7); completed-stage detail lives in the code, its comments, and git.

- **Figure-window viewer toolbar — DONE (2026-07-21).** Post-H7 enhancement to the §3
  chart-interaction contract. Every standalone 2D figure window (right-click *Pop Out*
  **and** the Section-7 / figure-bar launchers, all hosted by `_MplWindow` in
  `plots/mpl_canvas.py`) now carries matplotlib's native `NavigationToolbar2QT` above the
  canvas (Home / Back / Forward / Pan / Zoom / Save / live coordinate readout). Its icons
  recolor from the app's Fusion `QPalette` via matplotlib 3.11's `_IconEngine`, so it
  themes (incl. live toggle) with no custom styling. On top, an `mplcursors`
  click-to-annotate data cursor, re-bound after each `refresh()` (artists are rebuilt on
  `ax.clear()`) via `state_changed`/`theme_changed`. A new `MplCanvas.enable_data_cursor`
  class flag (default `True`) gates the cursor; `SelectedBeatViewer` sets it `False`
  because its hand-dragged fiducial lines would collide with the always-on annotation (it
  still gets the toolbar — Pan/Zoom only grab drags when explicitly toggled). The
  right-click save action was renamed **"Save as Hi-Res 600 DPI .png…"** to distinguish
  it from the toolbar's on-screen-resolution Save. `_MplWindow` grows the window by the
  toolbar's `sizeHint().height()` on top of `preferred_window_size()` (which describes the
  *canvas* area, pre-toolbar), so short figures (Normal Ranges, Polar SVG) keep their full
  canvas height and don't collide/crop their titles. Tests: `tests/gui/test_figure_toolbar.py`
  (5, offscreen).
- **H7 (gap-fill #2) — DONE (2026-07-21).** Wired the last four dead clickable widgets
  the sweep found; the GUI port is now feature-complete. (1) **About** (`about_button`,
  `main_window._on_about`) → new modal `dialogs/about.py` `AboutDialog` (`about_popup.m`):
  the packaged wordmark + `v{app_version()}` + the verbatim upstream GPL-3/copyright block,
  prefaced by a port-credit note flagging this as an **unofficial** Python port with credit
  to the original authors (Stabenau & Waks / BIVectors) and Daniel Strnad as port author.
  (2) **Pacing Spike** figures (`show_spikes_button`) — the callback shows **two** figures on
  the H1 pattern: the **Z-cutoff detection** figure whenever CWT spike removal is on (its
  outer gate — `PacingDetectionDiagnostics` + `Controller.pacing_detection_diagnostics` +
  `plots/pacing_interp.py` `PacingDetectionCanvas`, a 6×2 dual-axis |mod-Z|+cutoff-over-ECG
  grid with blue on/off markers), **and** the **interpolation overlay** only when interpolate
  is on and pacing was found (`PacingInterpDiagnostics` + `pacing_interp_diagnostics` +
  `PacingInterpCanvas`, 6×2 red pre-spike / black final / green interpolated). `_open_pacing_
  interp` gates on CWT (info hint if off), opens the detection figure, then the overlay too if
  its stricter gate is met. To surface the detection internals for the debug figure without
  recomputing, `signal/pacing.py` was refactored: a shared `_detect_spikes_per_lead` now backs
  both `find_and_interpolate_pacing_spikes_12L` and a new `pacing_spike_detection_12L`
  (returns per-lead |mod-Z| + spike bounds + cutfreq) — one detection source of truth, so no
  divergence. No new golden — the compute is already golden (a self-consistency test asserts
  the detection accessor matches the interpolation path's flags/bounds). (3) **Parameter Info** (`param_info_button`) →
  `braveheart_firstpass.pdf` and (4) **Help** (`help_button`, + the F1 shortcut) →
  `braveheart_userguide.pdf`, both via the new shared `gui/links.py` (`REPO_URL`/`doc_url`/
  `open_url`, extracted from the H3 Utilities idiom so the constant lives once). Tests:
  `tests/gui/test_h7.py` (10, offscreen).

- **H6 (gap-fill) — DONE (2026-07-21).** Wired the two Utilities-page buttons that
  A3b-3 built but H3/H5 left unconnected (clicking did nothing): **Open ECG File**
  and **Sensitivity**. **Open ECG File** (= `open_ecg_file_button_Callback` /
  `open_ext_file`) → `QDesktopServices.openUrl(QUrl.fromLocalFile(state.filename))`,
  gated on `is_loaded` — the same idiom the Utilities info buttons use. **Sensitivity**
  (= `sensitivity_analysis_button_Callback` / `geh_sensitivity.m`) is a **§3
  compute-escape, golden-validated:** new Qt-free `pipeline/sensitivity.py`
  (`build_sensitivity_table` + `write_sensitivity_csv`) sweeps Q/S/Tend over
  `±step` samples, recomputing the already-golden `VCGCalc.from_beat` at each shift
  and aggregating mean/std(ddof=1)/median/IQR(Hazen via `math.quantile`)/max-change/
  %-max-change into MATLAB's `full_data` cell matrix. `Controller.sensitivity_table`
  is the sole caller; `MainWindow._on_sensitivity` reads the ms step
  (`round(ms/(1000/hz))`), prompts a Save dialog defaulting to
  `<stem>_sensitivity_analysis.csv` (user's choice over MATLAB's global save_folder),
  writes, and shows "Sensitivity Analysis Complete"; the button gates on
  `is_calculated`. **Golden:** `port_feasibility/matlab/gen_goldens_sensitivity.m`
  (batch_calc → `medianvcg1`/`medianbeat` → `geh_sensitivity`, step=5) captured
  `tests/data/goldens/sensitivity_example{1..4}.csv` from R2026a;
  `tests/pipeline/test_sensitivity.py` reconstructs the median from `pipeline_example*`
  and diffs all 85 numeric columns (parity ≤1e-7, dominated by CSV %.15g round-trip).
  +GUI wiring tests in `test_file_tools_gui.py` (open/gating/CSV write). Human
  eye-test open (both buttons; CSV layout vs MATLAB — capture while the trial lasts).
- **H5 — DONE (2026-07-21).** File tools + shortcuts + centering — the final GUI stage
  (Stage 9 complete). **Two §3 escapes, both validated:** (1) new IO writer
  `io/writers/unformatted.py` `write_unformatted` (= `ECG12.write(...,'unformatted')`),
  the round-trippable inverse of `load_unformatted` at MATLAB's `%.15g` (parity to ~1
  ULB, `# MATLAB-parity`; `test_unformatted_writer.py`) — Convert + Split both need it;
  (2) new Qt-free, pyplot-free `pipeline/summary_figure.py` (`render_summary_figure` /
  `draw_summary` / `save_summary_png` + a `SummaryColors` slot map + `LIGHT` default,
  matplotlib imported lazily) so the G2 summary figure renders inside batch **worker
  processes** — `SummaryCanvas` was refactored to delegate to it (one drawing impl; G2
  eye-test unchanged). **Finding:** the "full MATLAB figure set" per batch file is
  exactly the one summary figure (`batchout.sumfig`, `batch_calc.m:345` /
  `braveheart_batch.m:368-385`). **`run_batch`** gained `save_figures` (per-file PNG →
  `figures_<ts>/`, flagged copies → `figures_<ts>_check_ecg_list/`, empty check dir
  removed when nothing flagged), `save_data` (per-file `.mat` via the existing
  `export_data_bundle` → `data_<ts>/`), and `progress`/`should_cancel` (iterate
  `pool.map`, poll between files); both dirs surfaced on `BatchSummary`; CLI gained
  `--save-figures`/`--save-data`. New `pipeline/convert.py` `convert_folder` (=
  `batch_convert.m`). **Controller:** `convert_current_file`/`convert_folder`/
  `split_current_file` (bounds-guarded, `ECG12.split` already matches MATLAB 1-based).
  **GUI:** `gui/batch_runner.py` `BatchWorker` (QObject on a QThread, progress/finished/
  failed signals + a `threading.Event` cancel) + `dialogs/batch_progress.py`
  `BatchProgressDialog`; the inert `batch_button` opens a folder picker → threaded run
  reading the inline Figs/Annos/Parallel/Data checkboxes + Utilities cores combo +
  params/module-flag providers (no options dialog, no widget deletions — MATLAB-faithful,
  the user's choice). `dialogs/convert.py` `run_convert` (This-File Save dialog /
  Directory picker = `convert_format_button_Callback`) + `dialogs/ecg_split.py`
  `run_split` (`QInputDialog` cut sample = `launch_ecgsplit_button_Callback`), gated on
  `is_loaded`. `MainWindow._install_shortcuts` binds the `WindowKeyPressFcn` map
  (Ctrl+E/S/L/R/B, Ctrl+←/→, Ctrl+↑/↓, Ctrl+D, Ctrl+A → `_toggle_all_auto`, F1) to the
  existing handlers (their own no-op guards replace MATLAB's `Enable` checks);
  `_center_on_screen` (= `center_gui_figure.m`). **§4 deviations:** Convert This-File
  uses a Save dialog (not MATLAB's silent overwrite); batch output stays `.csv` (the
  `.xlsx` combo is not exposed — `run_batch` rejects it); batch runs threaded with a
  progress+cancel dialog (MATLAB blocks behind a waitbar). +~35 tests
  (`test_unformatted_writer`, `test_convert`, `test_summary_figure`, batch Figs/Data/
  progress/cancel, `test_convert_split`, `test_batch_gui`, `test_file_tools_gui`). Human
  eye-test open (batch run + progress/cancel + output files; Convert/Split write `.txt`;
  shortcuts; centered window — capture the R2026a reference while the trial lasts, §6 P0).
- **H4b — DONE (2026-07-21).** Show-body orientation inset (= `face_figure.m` +
  `toggle_face_figure.m` + the inline inset in `plot_animated_VCG.m`). **Pure §3 view-chrome
  — no compute-escape, no golden.** New `plots/face_inset.py`: `build_face_items()` builds
  the seven-mesh avatar (translucent-blue head + two black eyes + blue nose from
  `MeshData.sphere`; white triangle-fan semicircle mouth; a red `MeshData.cylinder` mapped
  `+Z→+Y` to `y∈[0.9,1.2]` + a fan cap) placed exactly per MATLAB; `FaceInset` owns a small
  child `CameraGLView` pinned to the loop's top-left corner (`WA_TransparentForMouseEvents`
  so drags fall through to the loop), framing `[-1.2,1.2]³` in the E1 orthographic
  projection, slaving **only the rotation** quaternion to the host on `camera_changed`
  (`sync_pose`). `VcgLoopView` gains `_show_body`/`_face` + `set_show_body`, builds the inset
  in `_build_gl`, repositions it in `_position_overlays`, tracks the loop background in
  `_draw`, and carries it through `adopt_state` (Pop Out keeps the avatar); `vcg_page.py`
  wires `show_body_button.toggled → set_show_body` (default off = MATLAB `face_flag = 0`);
  `AnimatedVcgWindow` turns it always-on (MATLAB draws it inline). **§4 deviations:** slaves
  the *same* rotation to both loop and animation-window insets (no `YDir`/`ZDir` reverse),
  keeping them consistent with each other and the VCG page (matches H4's orientation choice)
  — where MATLAB's animation inset is Z/Y-reversed; opaque inset background (tracks the
  loop's) instead of MATLAB's transparent axes, avoiding translucent-GL compositing. The
  Move-Camera pad now drives the inset for free (E1 §4.1's foreseen "drive both"). GL-only:
  degrades to nothing offscreen (`_face is None`), so `set_show_body` is a safe no-op there.
  +7 tests (`tests/gui/test_face_inset.py`: offscreen toggle state, page/window wiring,
  Pop-Out inheritance, a geometry-count check, and a `gl_available`-guarded real-GL
  camera-slaving smoke test). Human eye-test open (avatar appears/hides on Show body, rotates
  in sync with the loop, animation window matches; capture the R2026a reference, §6 P0).
- **H4 — DONE (2026-07-20).** Animated VCG window (= `plot_animated_VCG.m` +
  `animate_vcg_button_Callback`). **No §3 compute-escape** — the only transform is the
  already-golden `shift_xyz`, so the whole feature is view geometry. New Qt-free geometry in
  `plots/vcg_scene.py`: `AnimationScene`/`FrameGeometry` dataclasses, `build_animation_scene`
  (origin-shifts the median, places the three MATLAB projection walls at the loop's own
  extremes — floor XY at `z=zmax`, back XZ at `y=ymin`, right YZ at `x=xmax` — as flat
  translucent `PlaneMesh` quads, gray shadow polylines on each, four origin markers, then
  reuses `_assemble` for the Square-Axes stretch), `animation_frame` (per-frame dot/shadow/
  drop-line positions), `frame_indices` (= MATLAB `1:step:N`), and a shared `shift_median_loop`
  helper. `PlaneMesh` gained a `draw_edges` flag (walls set it off → no grid; `_add_surface`
  honors it, morph plane unchanged). New `plots/animated_vcg.py`: **`AnimatedVcgView`** (a
  `VcgLoopView` subclass — inherits camera/axes-box/chart-menu/GL-fallback; overrides
  `_build_scene`, and retains a moving dot + 3 shadow dots + 3 drop-lines as GL items updated
  by `set_frame` rather than rebuilt, depth-off so the dot stays on top); **`AnimatedProjections`**
  (an `MplCanvas` `GridSpec(3,2)` — the 3 tinted projections + 3 shared-scale traces, each with
  a moving dot, all rendering headlessly); **`AnimatedVcgWindow`** (standalone `Window`, GL loop
  stretch-3 + panels stretch-2 + Step/Play/Save controls; a QTimer walks the stepped spacing,
  Play resets to sample 1, Save composites the GL framebuffer over `QWidget.grab` per frame and
  encodes via `imageio_ffmpeg.write_frames`); and a pure **`write_video`** encoder. `vcg_page.py`
  wires the `animate_button` → the window (gated on `state.median_vcg`, i.e. post-Calculate) and
  seeds Step + Square-Axes from the page. **§4 deviations:** Save defaults to **MP4/H.264**
  (`.avi` still offered) vs MATLAB's Motion-JPEG AVI; drop-lines are solid (GL has no native
  dash); the loop keeps the E1/E2 orientation (no `YDir`/`ZDir` reverse) to match the main VCG
  page; the **face/body inset is deferred to the new H4b stage** (user choice —
  `show_body_button` stays inert for now). +17
  tests (`tests/gui/test_animated_vcg.py`: Qt-free scene geometry, offscreen widgets, the
  encoder on synthetic frames, page wiring). `imageio_ffmpeg` added to the mypy override list
  (no dep change — it was already in the `gui` extra). Human eye-test open (dot traversal +
  panel sync + Play reset + a playable saved video; capture the R2026a reference while the
  trial lasts, §6 P0).
- **H3 — DONE (2026-07-20).** Utilities panel (Section 6.6) made functional. **§3
  compute-escape:** new `math/geometry.py` `spatial_angle` (full 0–180° `atan2(norm(cross),
  dot)` form — distinct from `dihedral`'s acute `abs(dot)`), golden vs R2026a via a
  `func_goldens_layer0.mat` regen (`gen_goldens_layer0.m`, +3 keys, all shared values
  bit-identical; `test_spatial_angle`). The A3b-3 "extract azel2xyz" note was **stale** —
  `azel2xyz` shipped in Stage 2 already golden, so the converter just calls it. **Angle
  converter** (`utilities_page._on_calc_angle`, = `braveheart_gui.m:5333-5363`): reads the
  six mag/az/el edits, `azel2xyz` per vector (X/Y/Z at 3 dp), `spatial_angle` (2 dp); pure
  view math, non-numeric input a no-op. **Module flags** — the one real controller change:
  `calculate()` stopped hardcoding `ModuleFlags()` and now reads them via a new
  `set_module_flags_provider` (mirrors the demographics provider), fed by
  `params.pull_module_flags(util_page)` registered in MainWindow; a de-selected module falls
  through to `module_output`'s `allnan()` (not `None`) exactly as MATLAB's `flags` struct,
  so that page blanks and the numeric oracle is untouched with all-on. **Multiple Cores**
  populated from `detect_num_cores()` (1..N, default N); GPU dropdown intentionally not
  ported (dead MATLAB stub). **Demographics View-Data** — new `dialogs/demographics_data.py`
  `DemographicsDataDialog` (name/value table over `state.file_demographics`, = the
  `read_xml_metadata_button` uitable). To match MATLAB's full `M` struct, `EcgDemographics`
  (`io/demographics.py`) grew from age/sex/race to the **10 display fields** (filename,
  PatientID, first/last name, DOB, age, sex, race, acquisition date/time, declaration order
  = MATLAB's), and `musexml.load_demographics` now reads them all (filename set
  unconditionally; the covariate pull still uses only age/sex/race). Gated on `is_loaded`.
  **Info buttons** open the
  BRAVEHEART GitHub repo/doc-PDF blob URLs via `QDesktopServices` (**user revised** mid-stage
  from bundling the PDFs to linking — no assets/`resources`/`pyproject` change).
  **Error Logging** — new `gui/error_log.py` `write_error_log` (timestamped
  `braveheart_error_log_*.txt` with FILE/DATE/OS header + `Annoparams` dump + traceback,
  = `braveheart_gui.m:3282-3315`); `Controller.set_error_logging` + a `try/except` around
  `calculate()` and the load `_process()` that logs then **re-raises** (log failure is
  swallowed, never masks the real error). +13 tests (`tests/gui/test_utilities.py` ×12 +
  `test_spatial_angle`; `test_panels`/`test_demographics` updated for the enriched cores
  combo + demographics struct). Human eye-test open (angle result; module-flag toggle
  blanks a page; View-Data metadata table).
- **H2 — DONE (2026-07-20).** Export — all five controls wired (= `export_button_Callback`
  + `export_mat_data_button_Callback` + `export_xyz_waveform_button_Callback` +
  `export_medianbeat_waveform_button_Callback` + `export_csv_button_Callback`). **Library
  additions (serialization = IO, homed outside `gui/` per §3):** `pipeline/serialize.py`
  gained `append_processed` (create-with-header / append-rows-only, no dup header) +
  `write_processed_xlsx`/`append_processed_xlsx` (lazy `openpyxl`, new `gui`-extra dep);
  new `pipeline/signal_export.py` (`export_xyz_beats` = `[X Y Z VM]` full VCG,
  `export_medians` = 12L+XYZVM 16-col CSV + `medians` struct, `export_data_bundle` = the
  big `_data.mat`, via a generic `_matify` dataclass→struct flattener). **State/Controller:**
  new `AppState.batchout` retained in `_store_results` (every result path funnels through
  it) so Export rebuilds a CLI-identical `AnnoResult` **without recompute** and reaches the
  raw signals for the `.mat` bundle; five `Controller` command methods (`export_results`/
  `export_signals_mat`/`export_xyz_beats`/`export_xyz_medians`/`export_anno`) +
  `_export_batchout` (overlays the current edited results onto the stored batchout, so the
  row matches the panels for every edit path, and is a numeric no-op for a plain Calculate).
  **MainWindow:** five buttons + dir picker wired; the results file is named from the
  Data-Export "File" box + format combo, the other four from the **input** stem; Success!
  indicator + MATLAB re-export guard (`isHidden()`-based so it holds headless) reset on
  `state_changed`/`file_loaded`; export buttons gated (`is_calculated`, xyz-beats on
  `is_loaded`). **Primary auto-oracle met:** the exported results CSV is **byte-identical**
  to `braveheart analyze` (`tests/gui/test_export.py`); `.mat`/waveform are structural
  (savemat→loadmat), xlsx tolerance-compared to the CSV (openpyxl float round-trip ≠ %.15g).
  +16 tests (`test_export.py` + `pipeline/test_signal_export.py`). Human eye-test open.
  **§4 UX deviation (user-requested, follow-up):** each Export button now opens a native
  `QFileDialog` Save dialog instead of writing to fixed Dir/File fields, so the Data Export
  panel drops Dir/File/Select **and** the format combo (format follows the chosen extension) —
  only Note + the two buttons + Success! remain. The paired waveform exports (`.mat`+`.csv`)
  share the chosen base name (no auto `_xyz_beats`/`_medians` suffix); the MATLAB re-export
  guard is dropped (a file is chosen per click). Library writers took an explicit `path` (was
  a `stem`); the results CSV still **appends** to a chosen existing file. Tests updated to
  mock `getSaveFileName`.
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
- **G5 — DONE (2026-07-20).** VCG Loops figure (= `view_vcgloops.m`). New
  `plots/vcg_loops.py` (`VcgLoopsCanvas`, direct `MplCanvas` subclass); the pre-existing but
  inert `FigureBar.view_vcgloops_button` wired via the Summary launch path + `is_calculated`
  gating. A 2×3 report: three plane projections (top) + three median traces (bottom). +11 tests.
  Human eye-test open.
- **G4 — DONE (2026-07-20).** Lead Morphology pop-out (= `view_lead_morph_fig.m` +
  `lead_morph_uitable.m`). New `plots/lead_morphology.py` (`LeadMorphologyCanvas` /
  `SuperimposedLeadsCanvas` / `FrontalAxisCanvas`, direct `MplCanvas` subclasses) + the first
  `dialogs/` module (`LeadMorphTableDialog`). The Section-5 `lead_morph_button` stub is wired in
  `display_selector.py` to open all four windows (retention + `is_calculated` gating); `chart_menu.py`
  gained `_extra_menu_actions(menu)` (the Fixed-Y toggle rides it). 920 green (+18). Human eye-test open.
- **G3 — DONE (2026-07-20).** Normal Values + Polar SVG figures (= `normal_range_figure.m`
  / `polar_figures.m`). New `plots/normal_ranges.py` (`NormalRangesCanvas`) + `plots/polar_svg.py`
  (`PolarSvgCanvas`), both **direct `MplCanvas` subclasses** (like `SummaryCanvas`, no ECG-paper
  grid); `FigureBar` `normal_range_button`/`polar_button` wired via the Summary path, gated on
  `is_calculated`. **Pure view stage, no §3 compute-escape** — the normal-range regression is the
  library's already-golden `NormalVals`/`normal_ranges`; the figures only plot. 887 green (+25,
  `test_normal_ranges.py`/`test_polar_svg.py`). Eye-test open (capture MATLAB refs from the
  R2026a app while the trial lasts).
- **G2 — DONE (2026-07-20).** Summary figure (main report), = `summary_figure.m`. New
  `plots/summary.py` → `SummaryCanvas`, a **direct `MplCanvas` subclass** (NOT
  `EcgPaperCanvas`), `GridSpec(7,1)`: median VCG beat rows 0-2, X/Y/Z/VM rhythm strips
  rows 3-6. `FigureBar.summary_button` wired via a new `_retain` helper (Summary has no
  grid flags, so can't use the grid-flag `_open`); enabled on `is_calculated`. Pure view,
  no §3 compute-escape (QRS/QT are `(S-Q)`/`(Tend-Q)` ms↔samples). 862 green (+12,
  `test_summary.py` incl. auto text-block parity); eye-test signed off.
- **G1 — DONE (2026-07-19).** Section-7 viewers: **12-Lead ECG** (`view_12lead_ecg.m`),
  **X,Y,Z VCG** (`view_xyz_ecg.m`), **Median Beats** (`view_median12lead_ecg.m`) + the
  **Gridlines** dropdown (All/Maj/Min/None). New `plots/ecg_paper.py` — an `EcgPaperCanvas`
  template-method base (`_layout()` → the base draws paper/grid/traces/labels/aspect) with three
  concrete canvases; `FigureBar` gained `_grid_flags`/`_open`/`_update_enabled` + a retained
  `_figure_windows` list; `mpl_canvas` gained `open_figure_window` + a canvas-sized `_MplWindow`
  (pop-out now routes through it too). **Pure view stage — NO §3 compute-escape** (every sample
  read verbatim from golden `state.ecg`/`vcg`/`median_12l`/`median_vcg`); Save-.png/Pop-Out
  inherited from E3. 850 green (+13, `test_ecg_paper.py`). Self-render + human eye-test signed
  off (renders match the MATLAB ECG-paper look).
- **F5 — DONE (2026-07-19).** Draggable fiducial lines in the Selected-Beat Viewer, =
  `draggable.m` + `update_drag_*` (`braveheart_gui.m:1099-1102`). New
  `SelectedBeatViewer.fiducial_dragged` signal + `_on_press`/`_on_motion`/`_on_release`
  + pure `_clamp_snap`; `BeatEditor._on_fiducial_dragged` writes the textbox column
  (refactored a shared `_set_textbox_column`, now used by both the drag and F3's ±1
  nudge). No new §3 compute-escape (pure view interaction). 837 green (+8,
  `test_fiducial_drag.py`).
- **F4 — DONE (2026-07-19).** Remove Outliers / Remove PVCs — pure "leftovers" after D2
  (= `remove_outliers_GUI.m`/`remove_pvcs_GUI.m`). **Only real change:** the stale-selection
  guard `state.selection = 0` in `Controller._remove_flagged` (MATLAB `active_beat_number = 1`,
  `:70`/`:67`) — supersedes F1's clamp-to-*last*, which is now just the no-crash floor. 829 green.
  Accumulated PVC/outlier locations survive the `ovrbeats` round-trip (**G2 consumes**);
  removal `success_txt` deferred to H2.
- **F3 — DONE (2026-07-19).** Shift fiducials (individual + median), = `shift_annotations_GUI.m`
  + the `shift_annotations` wrapper. New `Controller.shift_fiducial(pt, shift, *, median)`
  (+ `_recompute_median_metrics`) + Section-8 button wiring; the UI shell already existed.
  **No new §3 compute-escape** (reuses golden `Beats.shift_*` + `twave_values`). 828 green (+12).
- **F2 — DONE (2026-07-19).** Delete / Add / Update beat + Import(.anno) + recompute, = the
  `remove/add/update_selectbeat` wrappers + `import_fidpts_button_Callback`. New `Controller`
  `delete_beat`/`add_beat`/`update_beat`/`read_anno`/`set_manual_beats`, all through one
  `_recompute_ovrbeats(beats, *, reflag)` = `calculate()` minus the auto-removal loop. 816
  passed +1 skipped (+11, `test_beat_edit.py`). The whole beat-editing phase hangs off
  `_recompute_ovrbeats` (= `calculate()` minus the auto-removal loop), reused by F3/F5.
- **F1 — DONE (2026-07-19).** Selection + Selected-Beat Viewer (read-only), = the read path of
  `activebeats_list_Callback`. New `Controller.selection_changed` + `select_beat(index)`; new
  `plots/selected_beat.py` `SelectedBeatViewer` (VM windowed to `[Qon-50, Toff+50]`, 4 colored
  fiducial verticals); green highlight on `LeadPanel`/`MedianBeats`. 812 tests green (+8).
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
  Two GL-specific deviations (GL has no axis-limit clipping): the plane is meshed in its own
  in-plane basis (not `z=A·x+B·y+C`), and the camera frames on the main loop + plane + basis
  (`LoopScene.focus_bounds`). Both pinned by `test_vcg_morph_scene.py`. 797 tests green (+24).
  Eye-test signed off.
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
  copy-pasted "QRS" mislabel). 746 tests pass. The chart contract's matplotlib half
  (`ChartMenuMixin`→`MplCanvas`, right-click Save/Pop-Out on every 2D canvas) landed here.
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
