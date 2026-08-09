"""Bridges that keep the MATLAB-1.8.1 goldens exact under the 1.8.2 port.

The pipeline goldens were generated with MATLAB BraveHeart 1.8.1 and cannot be
regenerated (no MATLAB license). Upstream 1.8.2 made two behavior changes the
port has adopted; each has an exact test-side "bridge" that neutralizes the
known delta so every golden comparison keeps its original tolerance and stays
anchored to MATLAB truth (see ``doc/PARITY.md``):

* :func:`median_12l_as_181` — the 12L baseline-shift anchor swap
  (``batch_calc``: raw-VCG peaks → filtered-VCG peaks). The swap changes each
  12-lead by an *exact per-lead constant* (the difference of the two
  ``baseline_shift_hfs`` estimates), and a constant passes through the
  median-beat construction unchanged, so adding it back reproduces the
  1.8.1-anchored median 12L to float round-off.

* :func:`viterbi_decode_3state_181` — the reference 1.8.1 3-state (cyclic)
  Viterbi decoder, verbatim, for monkeypatching into integration fixtures
  whose goldens depend on the old decoder's failure modes on noisy signals.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from braveheart.core import ECG12, VCG
from braveheart.signal.baseline import LEAD_ORDER, baseline_shift_hfs

if TYPE_CHECKING:
    import numpy.typing as npt

    from braveheart.core import Annoparams
    from braveheart.pipeline.batch_calc import BatchOutput


def median_12l_as_181(out: BatchOutput, ecg_raw: ECG12, aps: Annoparams) -> ECG12:
    """The bundle's median 12L with the 1.8.2 anchor swap bridged back to 1.8.1.

    Recomputes both anchors' ``baseline_shift_hfs`` shifts on the pre-shift
    filtered ECG and adds the per-lead difference back onto ``out.median_12L``.
    Measured anchor difference on the MUSE examples: 0 for 1/3/4, <=9.2e-4 mV
    for example 2; large on the pathological 133530 EDF (whose raw-peak anchor
    produced the broken baseline that 1.8.2 fixed).
    """
    pre_shift = ecg_raw.filter(float("nan"), aps)[0]
    raw_peaks = VCG.from_ecg(ecg_raw, aps).peaks(aps)  # the legacy 1.8.1 anchor
    # The 1.8.2 anchor (step-3 qrs2). Recomputed fresh: ``out.filtered_vcg`` is
    # the *baseline-corrected* working VCG (MATLAB-parity final overwrite), whose
    # peaks can differ from qrs2 on noisy records.
    filt_peaks = VCG.from_ecg(pre_shift, aps).peaks(aps)
    _, s_old = baseline_shift_hfs(pre_shift.leads, pre_shift.hz, raw_peaks)
    _, s_new = baseline_shift_hfs(pre_shift.leads, pre_shift.hz, filt_peaks)
    delta = s_new - s_old

    m12 = out.median_12L
    leads = {
        name: np.asarray(m12.leads[name], dtype=float) + delta[k]
        for k, name in enumerate(LEAD_ORDER)
    }
    return ECG12.from_all(m12.hz, m12.units, **leads)


def viterbi_decode_3state_181(
    probs: npt.ArrayLike,
) -> tuple[npt.NDArray[np.int_], bool]:
    """The 1.8.1 3-state cyclic Viterbi decoder (pre-1.8.2), verbatim.

    Kept only as a golden bridge: monkeypatch it over
    ``braveheart.annotate.nnet.viterbi_decode`` to reproduce 1.8.1 pipeline
    behavior on records where the old decoder's cyclic state machine produced
    different (invalid) paths on noisy median beats.
    """
    p = np.asarray(probs, dtype=float)
    num_states, t_len = p.shape
    neg_inf = -np.inf
    log_trans = np.array(
        [
            [0.0, 0.0, neg_inf],
            [neg_inf, 0.0, 0.0],
            [0.0, neg_inf, 0.0],
        ]
    )
    log_emit = np.log(p + 1e-10)
    score = np.full((num_states, t_len), neg_inf)
    score[0, 0] = log_emit[0, 0]
    backptr = np.zeros((num_states, t_len), dtype=int)
    for t in range(1, t_len):
        for s in range(num_states):
            cand = score[:, t - 1] + log_trans[:, s]
            best_prev = int(np.argmax(cand))
            score[s, t] = cand[best_prev] + log_emit[s, t]
            backptr[s, t] = best_prev
    path = np.zeros(t_len, dtype=int)
    path[t_len - 1] = int(np.argmax(score[:, t_len - 1]))
    for t in range(t_len - 2, -1, -1):
        path[t] = backptr[path[t + 1], t + 1]
    argmax_path = np.argmax(p, axis=0)
    was_modified = bool(np.any(argmax_path != path))
    return path, was_modified
