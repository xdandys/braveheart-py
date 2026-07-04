"""Beat detection & annotation: heuristic + NNetV2 ONNX path (Stage 4).

Stage 4a ships the NNetV2 median-beat re-annotation path (the default). The
heuristic annotator (4b) and median-beat selection / outlier handling (4c) land
in later substages.
"""

from __future__ import annotations

from braveheart.annotate.nnet import (
    NNetV2Annotation,
    extract_fiducial_points,
    nnet_median_annotate_v2,
    viterbi_decode,
)

__all__ = [
    "NNetV2Annotation",
    "extract_fiducial_points",
    "nnet_median_annotate_v2",
    "viterbi_decode",
]
