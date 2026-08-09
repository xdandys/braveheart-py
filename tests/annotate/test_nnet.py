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


# --- 4-state decoder behavior (upstream 1.8.2), first principles ------------
#
# The 4-state pre/QRS/T/post expansion makes the state machine non-cyclic:
# at most one QRS→T pass per beat, and everything after the T wave decodes as
# class 0. The old 3-state decoder (with 2→0 allowed) accepted repeated cycles.


def _probs(spec: list[tuple[int, int]]) -> np.ndarray:
    """Build a (3, T) softmax with 0.9 on the named class, 0.05 elsewhere.

    ``spec`` is a list of ``(class, run_length)`` segments.
    """
    cols = []
    for cls, n in spec:
        col = np.full(3, 0.05)
        col[cls] = 0.9
        cols.append(np.tile(col[:, None], (1, n)))
    return np.hstack(cols)


def _count_runs(path: np.ndarray, cls: int) -> int:
    """Number of contiguous runs of ``cls`` in ``path``."""
    mask = (np.asarray(path) == cls).astype(np.int8)
    return int(np.count_nonzero(np.diff(np.concatenate(([0], mask))) == 1))


def test_viterbi_suppresses_second_qrs_bump() -> None:
    # Other, QRS, T, Other, spurious QRS, Other — the trailing QRS bump must
    # decode to class 0 (post state) and the HMM must report intervention.
    p = _probs([(0, 10), (1, 5), (2, 5), (0, 5), (1, 5), (0, 10)])
    path, modified = viterbi_decode(p)
    assert np.all(path[:10] == 0)
    assert np.all(path[10:15] == 1)
    assert np.all(path[15:20] == 2)
    assert np.all(path[20:] == 0)  # spurious QRS at 25:30 suppressed
    assert modified is True


def test_viterbi_suppresses_second_cycle() -> None:
    # A duplicated full beat: the old cyclic decoder returned the argmax path
    # verbatim (two QRS runs, two T runs); the 4-state decoder keeps only one
    # QRS→T pass.
    p = _probs([(0, 10), (1, 5), (2, 5), (0, 10), (1, 5), (2, 5), (0, 10)])
    path, modified = viterbi_decode(p)
    assert _count_runs(path, 1) == 1
    assert _count_runs(path, 2) == 1
    assert modified is True


def test_viterbi_trailing_t_noise_maps_to_post() -> None:
    # A weak T-leaning bump well after the true T wave lands in the post state
    # (class 0) rather than reopening the T wave.
    p = _probs([(0, 10), (1, 5), (2, 5), (0, 10)])
    noisy = np.full((3, 3), 0.2)
    noisy[2, :] = 0.6
    p = np.hstack([p, noisy, _probs([(0, 10)])])
    path, _ = viterbi_decode(p)
    assert np.all(path[20:] == 0)
    assert _count_runs(path, 2) == 1


def test_viterbi_monotone_phase() -> None:
    # Structural pin: decoded path follows the phase order 0→1→2→0 — at most
    # one contiguous run each of QRS and T, and never a QRS after any T.
    p = _probs([(0, 5), (2, 3), (1, 4), (0, 3), (1, 4), (2, 3), (0, 5), (1, 3)])
    path, _ = viterbi_decode(p)
    assert _count_runs(path, 1) <= 1
    assert _count_runs(path, 2) <= 1
    if (path == 1).any() and (path == 2).any():
        assert np.flatnonzero(path == 1).max() < np.flatnonzero(path == 2).min()


def test_viterbi_forced_start() -> None:
    # Even with QRS-argmax at t=0 the decode starts in pre (class 0).
    p = _probs([(1, 5), (2, 5), (0, 10)])
    path, modified = viterbi_decode(p)
    assert path[0] == 0
    assert modified is True
