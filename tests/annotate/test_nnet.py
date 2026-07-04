"""Golden parity: NNetV2 median-beat annotation (``nnet_median_annotate_v2``).

Validated against ``nn_v2_example1.mat`` (example1, 500 Hz VM median beat). The
port returns 1-based fiducials, matching the MATLAB golden directly — no ``+1``
bridge. Scores/sum_se use a looser tolerance because the net emits float32.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from braveheart.annotate.nnet import nnet_median_annotate_v2, viterbi_decode
from tests.golden import assert_close

TOL = 1e-9  # filtered/normalized signals reproduce to double round-off
SCORES_TOL = 1e-4  # net output is float32; achieved ~1.3e-6


@pytest.fixture(scope="module")
def result(nn_v2_golden: dict[str, Any]) -> Any:
    g = nn_v2_golden
    return nnet_median_annotate_v2(np.asarray(g["signal"], dtype=float), int(g["hz"]))


@pytest.mark.golden
def test_fiducials_exact(nn_v2_golden: dict[str, Any], result: Any) -> None:
    g = nn_v2_golden
    assert result.Q == int(g["Q"])
    assert result.S == int(g["S"])
    assert result.T == int(g["T"])
    assert result.Tend == int(g["Tend"])


@pytest.mark.golden
def test_flags_exact(nn_v2_golden: dict[str, Any], result: Any) -> None:
    g = nn_v2_golden
    assert result.flag == int(g["flag"])
    assert result.nan_count == int(g["nan_count"])


@pytest.mark.golden
def test_signal_filt(nn_v2_golden: dict[str, Any], result: Any) -> None:
    g = nn_v2_golden
    assert_close(result.signal_filt, g["signal_filt"], TOL, "signal_filt")


@pytest.mark.golden
def test_sig_norm(nn_v2_golden: dict[str, Any], result: Any) -> None:
    g = nn_v2_golden
    assert_close(result.sig_norm, g["signal_filt_norm"], TOL, "sig_norm")


@pytest.mark.golden
def test_scores(nn_v2_golden: dict[str, Any], result: Any) -> None:
    g = nn_v2_golden
    assert_close(result.scores, g["scores"], SCORES_TOL, "scores")


@pytest.mark.golden
def test_sum_se(nn_v2_golden: dict[str, Any], result: Any) -> None:
    g = nn_v2_golden
    assert_close(result.sum_se, float(g["sum_se"]), SCORES_TOL, "sum_se")


@pytest.mark.golden
def test_viterbi_no_intervention(nn_v2_golden: dict[str, Any]) -> None:
    # On the golden scores the raw argmax path is already valid, so the HMM
    # leaves it unchanged (flag == 0).
    scores = np.asarray(nn_v2_golden["scores"], dtype=float)
    _, modified = viterbi_decode(scores)
    assert modified is False
