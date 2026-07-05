"""batch_calc orchestrator + batch runner (Stage 8)."""

from __future__ import annotations

from braveheart.pipeline.annoresult import AnnoResult, build_header, export_table
from braveheart.pipeline.batch import BatchSummary, detect_num_cores, run_batch
from braveheart.pipeline.batch_calc import BatchOutput, batch_calc

__all__ = [
    "AnnoResult",
    "BatchOutput",
    "BatchSummary",
    "batch_calc",
    "build_header",
    "detect_num_cores",
    "export_table",
    "run_batch",
]
