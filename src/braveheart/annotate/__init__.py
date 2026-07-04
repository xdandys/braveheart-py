"""Beat detection & annotation: heuristic + NNetV2 ONNX path (Stage 4).

Stage 4a ships the NNetV2 median-beat re-annotation path (the default). The
heuristic annotator (4b) and median-beat selection / outlier handling (4c) land
in later substages.
"""

from __future__ import annotations

from braveheart.annotate.heuristic import (
    HeuristicAnnotation,
    annomf,
    automf_annotate,
    energyoff,
    wave_end2,
    wave_end_pk,
    wave_start2,
    wave_start_pk,
)
from braveheart.annotate.nnet import (
    NNetV2Annotation,
    extract_fiducial_points,
    nnet_median_annotate_v2,
    viterbi_decode,
)

__all__ = [
    "HeuristicAnnotation",
    "NNetV2Annotation",
    "annomf",
    "automf_annotate",
    "energyoff",
    "extract_fiducial_points",
    "nnet_median_annotate_v2",
    "viterbi_decode",
    "wave_end2",
    "wave_end_pk",
    "wave_start2",
    "wave_start_pk",
]
