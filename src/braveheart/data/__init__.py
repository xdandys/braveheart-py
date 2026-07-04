"""Packaged non-code assets: the NNetV2 ONNX net and the preset CSVs.

Downstream stages must resolve these through :func:`net_path` / :func:`preset_path`
rather than hardcoding filesystem locations, so the assets keep working when the
package is installed as a wheel.

``importlib.resources`` returns a :class:`~importlib.resources.abc.Traversable`.
For assets that live on the real filesystem (the normal install case) it is a
``Path``; callers that need an actual ``os.PathLike`` for a library expecting a
filename (e.g. ``onnxruntime.InferenceSession``) can wrap the result in
:func:`importlib.resources.as_file`.
"""

from __future__ import annotations

from importlib.resources import files
from importlib.resources.abc import Traversable

#: The only annotation net packaged: NNetV2 (V1 is deprecated and not shipped).
NNET_V2_FILENAME = "MedianAnnoNetV2.onnx"


def net_path(name: str = NNET_V2_FILENAME) -> Traversable:
    """Return a resource handle for a packaged ONNX net.

    Defaults to the NNetV2 net used for median-beat re-annotation.
    """
    resource = files(__name__).joinpath(name)
    if not resource.is_file():
        raise FileNotFoundError(f"packaged net not found: {name}")
    return resource


def preset_path(name: str) -> Traversable:
    """Return a resource handle for a packaged preset CSV (e.g. ``Annoparams.csv``)."""
    resource = files(__name__).joinpath(name)
    if not resource.is_file():
        raise FileNotFoundError(f"packaged preset not found: {name}")
    return resource


__all__ = ["NNET_V2_FILENAME", "net_path", "preset_path"]
