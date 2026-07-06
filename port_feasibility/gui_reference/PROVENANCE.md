# What this contains

Screenshots and exported figures of original Matlab version of BraveHEART 1.8.1 which acts similar to numerical "goldens" reference for our GUI port, but in a slighlty looser manner - when something looks quirky or incorrect in GUI, it is OK to make it look better in the port. E.g. standalone figure windows has a plenty empty space so use all its area by figures would be clear improvement.

Environment: Linux OS, Matlab R2026a trial, non-high DPI monitor.

All screenshots and figures are taken in BraveHEART in default Light Mode.

Most screenshots and figures (unless staten otherwise) are loaded with file `tests/data/ecg/muse/example2.xml` and after `Calculate` has been run. All parameters are left with default values.

Why `example2.xml`? There are 2 outlier beats and also one PVC beat.

GUI allows to export almost all figures to PNG, but this wasnt used, only windows with rendered graphs/figures are captured. GUI also allows to export various data files no available in CLI batch mode. These buttons wasnt clicked and wasnt stored - if you need this data for comparison, obtain it yourself programatically by running native matlab code.

Combinations of all possible settings and variants was not tried as number of screenshots would explode ad infinitum. Specialized screen shot / figur export can be done on requested while implementing individual stages.

Result of clicking Pop Out buttons in main window was not captured, as it lead to display identical chart as already displayed in main window, only in separate window and bigger.

Following table describes individual images:

| File name | Description |
|---|---|
| screen-mainwindow-before-load.png | Main window just after startup. No load nor calculation yet. |
| screen-mainwindow-after-load.png | Main window just after loading `example2.xml`. No calculation run yet. |
| screen-mainwindow-after-calc.png | Main window switched to `VCG Calculations` tab. |
| mainwindow-vectorcardiogram-tab-frontal.png | Main window switched to `Vectorcardiogram` tab switched to `Frontal` view with `View/Hide Body orientation` toggled on|
| mainwindow-vectorcardiogram-tab-transverse.png | Main window switched to `Vectorcardiogram` tab switched to `Transverse` view with `View/Hide Body orientation` toggled on|
| mainwindow-vectorcardiogram-tab-sagital.png | Main window switched to `Vectorcardiogram` tab switched to `L Sagital` view with `View/Hide Body orientation` toggled on|
| screen-mainwindow-vcg-morph-tab-qrs-loop.png | Main window switched to `VCG Morphology` tab and clicked on `View QRS Loop` button |
| screen-mainwindow-vcg-morph-tab-t-loop.png | Main window switched to `VCG Morphology` tab and clicked on `View T Loop` button |
| screen-mainwindow-vcg-speed-tab.png | Main window switched to `VCG Speed` tab and clicked on `Graph` button |
| screen-mainwindow-utils-tab.png | Main window switched to `Utilities` tab |
| screen-mainwindow-selected-beat.png | Main window with selected second beat in `Annotated Beats` list |
| screen-median-x-stats.png | Window with stats for X median beat opened by click `X Stats` button in main window `Median Beats` pane |
| screen-median-y-stats.png | Window with stats for Y median beat opened by click `Y Stats` button in main window `Median Beats` pane |
| screen-median-z-stats.png | Window with stats for Z median beat opened by click `Z Stats` button in main window `Median Beats` pane |
| screen-quality.png | Window with quality indicators opened by click `Quality` button in main window `Median Beats` pane |
| screen-12l-ecg.png | Window with 12-lead ECG plot opened by click `12L ECG` buutton in `View/Save ECGs & Figures` pane|
| screen-vcg-loops.png | Window with Median VCG Loops opened by click `VCG Loops` buutton in `View/Save ECGs & Figures` pane|
| screen-normal-vals.png | Window with Normal Values opened by click `Normal Vals.` buutton in `View/Save ECGs & Figures` pane|
| screen-xyz-vcg.png | Window with X Y Z ECG opened by click `X, Y,Z VCG` buutton in `View/Save ECGs & Figures` pane|
| screen-med-beats-ecg.png | Window with Median Beats ECG opened by click `Med. Beats` buutton in `View/Save ECGs & Figures` pane|
| screen-polar-svg.png | Window with GEH Polar Plots opened by click `Polar SVG` buutton in `View/Save ECGs & Figures` pane|
| screen-summary.png | Window with some summary plots opened by click `Summary` buutton in `View/Save ECGs & Figures` pane|
| screen-outlier-data.png | Window with Outlier Beat Analysis opened by click `Outlier Data` buutton in `Outlier removal` pane|
| screen-pvc-data.png | Window with QRS Normalized Cross Correlations and Normalized RMSE opened by click `PVC Data` buutton in `PVC Removal/Extraction` pane|
| screen-lead-morphology-graphs.png | Window with Median Beat Morphology of individual leads opened by click `Lead Morphology` buutton in `Select Data for Display` pane|
| screen-lead-morphology-superimposed.png | Window with Superimposed Leads opened by click `Lead Morphology` buutton in `Select Data for Display` pane|
| screen-lead-morphology-frontal-plane.png | Window with Frontal Plane Axis opened by click `Lead Morphology` buutton in `Select Data for Display` pane|
| screen-lead-morphology-table.png | Window with Lead Morphology Data Table opened by click `Lead Morphology` buutton in `Select Data for Display` pane|
| screen-full-vcg.png | Window with RAW VCG Data opened by click `Full VCG` buutton in `Vectorcardiogram` pane|
| screen-animated-vcg.png | Window with Animated VCG opened by click `Animate` buutton in `Vectorcardiogram` pane|
| animated-vcg.avi | Video with exported Animated VCG opened by click `Save .avi` button in Window with Animated VCG |
| screen-lead-offsets.png | Window with Lead Baseline Offset Correction opened by click `Offsets` button in `Filtering and Peak Detection` pane |
| screen-offsets.png | Window with Results of Baseline Offset Correction on VM Lead opened by click `Offsets` button in `Filtering and Peak Detection` pane |
| screen-noise-reduction-png.png | Window with Noise Reduction opened by click `Filtering` button in `Filtering and Peak Detection` pane |
| screen-noise-wander-estimate.png | Window with ECG Noise/Wander Estimates opened by click `Filtering` button in `Filtering and Peak Detection` pane |
| screen-initial-threshold-r.png | Window with Initial R Peak Detection opened by click `Threshold` button in `Filtering and Peak Detection` pane |
| screen-initial-threshold-r-filtered.png | Window with Initial Filtered R Peak Detection opened by click `Threshold` button in `Filtering and Peak Detection` pane |
