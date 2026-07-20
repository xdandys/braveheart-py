"""Quality dashboard popup (``PORTING-GUI.md`` H1).

Port of ``quality_figure.m``, launched by the Section-4 **Quality** button. A single
row of 15 pass/fail cells: green when the corresponding :class:`Quality` flag field is
0 (pass), red otherwise. The last two cells are conditional on the median re-annotation
method — **NNet Flag** (cell 14) is live only for ``NNet``/``NNetV2`` and **Sum SE**
(cell 15) only for ``NNetV2``; otherwise each greys out.

Pure view logic — every value is read straight from the already-golden ``Quality``
object (``state.quality``) and ``state.aps.median_reanno_method``; nothing recomputed.
The right-click Save-.png / Pop-Out contract is inherited from :class:`MplCanvas`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from braveheart.gui.plots.mpl_canvas import MplCanvas

if TYPE_CHECKING:
    pass

# The 13 always-shown cells, in MATLAB order (quality_figure.m:35-67): (label, Quality
# attribute). Green when the field == 0. Cells 14 (NNet Flag) / 15 (Sum SE) are drawn
# separately because they are gated on the annotation method.
_CELLS: tuple[tuple[str, str], ...] = (
    ("QT", "qt"),
    ("QRS", "qrs"),
    ("Tpeak/QT", "tpqt"),
    ("Peak TMag", "t_mag"),
    ("HR", "hr"),
    ("# Beats", "num_beats"),
    ("# Removed", "pct_beats_removed"),
    ("Corr", "corr"),
    ("Baseline", "baseline"),
    ("Missing\nLead", "missing_lead"),
    ("HF Noise", "hf_noise"),
    ("LF Noise", "lf_noise"),
    ("Prob", "prob"),
)

# Neural-net annotation methods that light up the NNet cells (quality_figure.m:69,84).
_NNET_METHODS = ("NNet", "NNetV2")

# Greyed-out cell color for a disabled NNet cell (MATLAB literal [0.8 0.8 0.8]).
_GREY = (0.8, 0.8, 0.8)
# Labels are drawn black on the bright bars in both themes (MATLAB Color='k').
_LABEL_COLOR = (0.0, 0.0, 0.0)
_TITLE_FONT = 12
_LABEL_FONT = 9


class QualityCanvas(MplCanvas):
    """The annotation-quality dashboard (``quality_figure.m``); blank until Calc."""

    # 15 short cells → an extreme-aspect figure; a Figure() defaults to 4:3, so set the
    # aspect up front (like G3) or the Save-.png export renders cramped (§9 G3 note).
    _FIG_INCHES = (15.0, 1.6)
    _WINDOW_SIZE = (1600, 200)

    def preferred_window_size(self) -> tuple[int, int]:
        return self._WINDOW_SIZE

    def window_title(self) -> str:
        return f"{self.export_name()} — Annotation Quality Assessment"

    def export_name(self) -> str:
        return f"{super().export_name()}_quality"

    def _build(self) -> None:
        self._figure.set_size_inches(*self._FIG_INCHES)
        self._ax = self._figure.add_subplot(111)
        self._figure.subplots_adjust(left=0.01, right=0.99, top=0.82, bottom=0.05)
        self.refresh()

    def refresh(self) -> None:
        self._apply_bg()
        ax = self._ax
        ax.clear()
        ax.set_facecolor(self.plot_palette.fig_bg)
        state = self.controller.state
        quality = state.quality

        if quality is None:
            ax.axis("off")
            self.draw()  # type: ignore[no-untyped-call]
            return

        good = self.plot_palette.quality_good
        bad = self.plot_palette.quality_bad
        method = state.aps.median_reanno_method if state.aps is not None else ""

        def cell(
            x: int, color: tuple[float, float, float], label: str, y: float
        ) -> None:
            ax.bar(x, 1.0, color=color)
            ax.text(
                x, y, label, va="bottom", ha="center", fontsize=_LABEL_FONT,
                fontweight="bold", color=_LABEL_COLOR,
            )  # fmt: skip

        for i, (label, attr) in enumerate(_CELLS, start=1):
            passed = float(getattr(quality, attr)) == 0.0
            y = 0.35 if "\n" in label else 0.4
            cell(i, good if passed else bad, label, y)

        # Cell 14 — NNet Flag: combined nnet_flag OR nnet_nan (quality_figure.m:29-33).
        if method in _NNET_METHODS:
            nnet_flag = quality.nnet_flag == 1 or quality.nnet_nan == 1
            cell(14, bad if nnet_flag else good, "NNet Flag", 0.4)
        else:
            ax.bar(14, 1.0, color=_GREY)

        # Cell 15 — Sum SE: only for NNetV2; colored by nnet_se, labeled with sum_se.
        if method == "NNetV2":
            label = f"Sum SE\n{round(quality.sum_se, 1)}"
            cell(15, bad if quality.nnet_se == 1 else good, label, 0.35)
        else:
            ax.bar(15, 1.0, color=_GREY)

        ax.set_ylim(0, 1)
        ax.set_xlim(0.4, 15.6)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title(
            "Annotation Quality Assessment",
            fontsize=_TITLE_FONT,
            color=self.plot_palette.vert_lines,
        )
        self.draw()  # type: ignore[no-untyped-call]


__all__ = ["QualityCanvas"]
