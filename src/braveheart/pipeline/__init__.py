"""batch_calc orchestrator + batch runner (Stage 8)."""

from __future__ import annotations

from braveheart.pipeline.annoresult import AnnoResult, build_header, export_table
from braveheart.pipeline.batch import BatchSummary, detect_num_cores, run_batch
from braveheart.pipeline.batch_calc import BatchOutput, batch_calc
from braveheart.pipeline.convert import convert_folder
from braveheart.pipeline.serialize import (
    append_processed,
    append_processed_xlsx,
    write_processed,
)
from braveheart.pipeline.signal_export import (
    export_data_bundle,
    export_medians,
    export_xyz_beats,
)

__all__ = [
    "AnnoResult",
    "BatchOutput",
    "BatchSummary",
    "append_processed",
    "append_processed_xlsx",
    "batch_calc",
    "build_header",
    "convert_folder",
    "detect_num_cores",
    "export_data_bundle",
    "export_medians",
    "export_table",
    "export_xyz_beats",
    "run_batch",
    "write_processed",
]
