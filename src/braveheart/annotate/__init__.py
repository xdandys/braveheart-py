"""Beat detection & annotation: heuristic + NNetV2 ONNX path (Stage 4).

Stage 4a ships the NNetV2 median-beat re-annotation path (the default), 4b the
heuristic annotator, and 4c the median-beat selection (:func:`com_or_rpeak`,
:func:`medianloc`, :func:`median_fit`) plus outlier/PVC detection
(:func:`find_outliers`, :func:`pvc_stats`). The ``Beats``-class glue that
orchestrates these lands in Stage 5.
"""

from __future__ import annotations

from braveheart.annotate.heuristic import (
    HeuristicAnnotation,
    annomf,
    automf_annotate,
    energyoff,
    find_t,
    find_t_gauss,
    wave_end,
    wave_end2,
    wave_end_pk,
    wave_start2,
    wave_start_pk,
)
from braveheart.annotate.median import (
    CorrelationTest,
    com_or_rpeak,
    median_fit,
    medianloc,
)
from braveheart.annotate.nnet import (
    NNetV2Annotation,
    extract_fiducial_points,
    nnet_median_annotate_v2,
    viterbi_decode,
)
from braveheart.annotate.outliers import (
    PvcStats,
    find_outliers,
    min_qrst_window,
    pvc_stats,
)

__all__ = [
    "CorrelationTest",
    "HeuristicAnnotation",
    "NNetV2Annotation",
    "PvcStats",
    "annomf",
    "automf_annotate",
    "com_or_rpeak",
    "energyoff",
    "extract_fiducial_points",
    "find_outliers",
    "find_t",
    "find_t_gauss",
    "median_fit",
    "medianloc",
    "min_qrst_window",
    "nnet_median_annotate_v2",
    "pvc_stats",
    "viterbi_decode",
    "wave_end",
    "wave_end2",
    "wave_end_pk",
    "wave_start2",
    "wave_start_pk",
]
