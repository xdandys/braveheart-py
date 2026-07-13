"""A1: the controller skeleton and theme intent; B1: the load path."""

from __future__ import annotations

from braveheart.core import ECG12
from braveheart.gui.controller import Controller
from braveheart.gui.theme import Theme
from tests.golden import MUSE_DIR


def test_fresh_state_is_empty(qapp: object) -> None:
    c = Controller()
    st = c.state
    assert st.theme is Theme.LIGHT
    assert st.filename is None
    assert st.ecg is None
    assert st.beats is None
    assert not st.is_loaded
    assert not st.is_calculated


def test_toggle_theme_flips_and_emits(qapp: object) -> None:
    c = Controller()
    fired: list[int] = []
    c.theme_changed.connect(lambda: fired.append(1))

    c.toggle_theme()
    assert c.state.theme is Theme.DARK
    assert len(fired) == 1

    c.toggle_theme()
    assert c.state.theme is Theme.LIGHT
    assert len(fired) == 2


def test_set_theme_same_is_noop(qapp: object) -> None:
    c = Controller()
    fired: list[int] = []
    c.theme_changed.connect(lambda: fired.append(1))
    c.set_theme(Theme.LIGHT)  # already light
    assert fired == []


def test_calculate_noop_when_unloaded(qapp: object) -> None:
    """Calculate before any Load is a silent no-op (D1) — no signal, no results."""
    c = Controller()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.calculate()
    assert fired == []
    assert not c.state.is_calculated


def test_load_populates_state(qapp: object) -> None:
    """B1 numeric oracle: load fills the signal fields to the file's real values."""
    path = MUSE_DIR / "example1.xml"
    # Ground truth straight from the loader (no GUI in the loop).
    expected = ECG12.from_file(path)

    c = Controller()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.load(str(path), "muse_xml")

    st = c.state
    assert fired == [1]  # exactly one redraw signal
    assert st.is_loaded
    assert st.filename == str(path)
    assert st.aps is not None
    assert st.ecg is not None and st.vcg is not None and st.qrs is not None
    # Sampling frequency / count / duration match the file.
    assert st.ecg.hz == expected.hz == 500.0
    assert st.ecg.length() == expected.length() == 5000
    assert st.ecg.sample_time() == 2.0
    assert st.ecg.length() / st.ecg.hz == 10.0
    # R-peaks are 0-based sample indices inside the record.
    assert st.qrs.ndim == 1 and st.qrs.size > 0
    assert st.qrs.min() >= 0 and st.qrs.max() < st.vcg.length()


# -- B2: reload -----------------------------------------------------------------


def test_reload_empty_is_noop(qapp: object) -> None:
    """Reload with nothing loaded is a silent no-op (MATLAB parity)."""
    c = Controller()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    assert c.reload() is None
    assert fired == []
    assert not c.state.is_loaded


def test_reload_reprocesses(qapp: object) -> None:
    """Numeric oracle: reload re-reads the same file into fresh state fields."""
    path = MUSE_DIR / "example1.xml"
    expected = ECG12.from_file(path)
    c = Controller()
    c.load(str(path), "muse_xml")
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))

    c.reload()  # uses stored filename + format
    st = c.state
    assert fired == [1]
    assert st.is_loaded
    assert st.ecg is not None and st.qrs is not None
    assert st.ecg.hz == expected.hz == 500.0
    assert st.ecg.length() == expected.length() == 5000


# -- B2: Load-Dir + navigation --------------------------------------------------


def test_load_dir_builds_sorted_list(qapp: object) -> None:
    from pathlib import Path

    path = MUSE_DIR / "example1.xml"
    expected = sorted(str(p) for p in MUSE_DIR.iterdir() if p.suffix == ".xml")
    c = Controller()
    c.load(str(path), "muse_xml", load_dir=True)
    st = c.state
    assert st.file_list == expected
    assert st.file_index == expected.index(str(Path(path)))
    assert st.filename.endswith("example1.xml")


def test_load_single_when_dir_off(qapp: object) -> None:
    from pathlib import Path

    path = MUSE_DIR / "example1.xml"
    c = Controller()
    c.load(str(path), "muse_xml", load_dir=False)
    assert c.state.file_list == [str(Path(path))]
    assert c.state.file_index == 0


def test_next_prev_navigation(qapp: object) -> None:
    """Arrows step through the list and reprocess the neighbor (numeric oracle)."""
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml", load_dir=True)
    st = c.state

    c.next_file()
    assert st.file_index == 1
    assert st.filename == st.file_list[1]
    neighbor = ECG12.from_file(st.file_list[1])
    assert st.ecg is not None and st.ecg.length() == neighbor.length()

    c.prev_file()
    assert st.file_index == 0
    assert st.filename == st.file_list[0]


def test_next_prev_bounds(qapp: object) -> None:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml", load_dir=True)
    st = c.state
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))

    c.prev_file()  # already at index 0
    assert st.file_index == 0 and fired == []

    st.file_index = len(st.file_list) - 1
    c.next_file()  # already at last
    assert st.file_index == len(st.file_list) - 1 and fired == []


# -- B2: pacing indicator + Safe Mode ------------------------------------------


def test_pacing_detected_example4(qapp: object) -> None:
    from braveheart.core import Annoparams
    from braveheart.signal.pacing import find_and_interpolate_pacing_spikes_12L

    path = MUSE_DIR / "example4.xml"
    aps = Annoparams()
    ecg = ECG12.from_file(path)
    *_, oracle = find_and_interpolate_pacing_spikes_12L(
        ecg.leads, ecg.hz, aps.pacer_zcut, aps.pacer_zpk, aps.pacer_maxscale
    )

    c = Controller()
    c.load(str(path), "muse_xml", cwt=True)
    st = c.state
    assert st.lead_ispaced == oracle
    assert sum(st.lead_ispaced.values()) >= st.aps.pacer_spike_num
    assert st.aps.cwt_spike_removal == 1


def test_pacing_absent_example1(qapp: object) -> None:
    c = Controller()
    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml", cwt=True)
    st = c.state
    assert st.lead_ispaced is not None
    assert sum(st.lead_ispaced.values()) == 0


def test_cwt_off_uses_width_filter_pacing(qapp: object) -> None:
    """CWT detection is skipped, but Load's ``batch_calc`` still runs the default
    Width Filter (``spike_removal``): a paced file yields the all-``-1`` sentinel
    (which ``_refresh_pacing`` blanks); an unpaced file yields ``None``."""
    c = Controller()
    c.load(str(MUSE_DIR / "example4.xml"), "muse_xml", cwt=False)
    st = c.state
    assert st.aps.cwt_spike_removal == 0
    # Width filter flagged the paced ECG -> sentinel dict of all -1 (not a CWT 0/1
    # detection dict); its negative sum makes the indicator blank.
    assert st.lead_ispaced is not None
    assert set(st.lead_ispaced.values()) == {-1}
    assert sum(st.lead_ispaced.values()) < 0

    c.load(str(MUSE_DIR / "example1.xml"), "muse_xml", cwt=False)
    assert c.state.lead_ispaced is None  # unpaced -> width filter doesn't flag


def test_safe_mode_forces_params_and_skips_pacing(qapp: object) -> None:
    c = Controller()
    c.set_safe_mode(True)
    c.load(str(MUSE_DIR / "example4.xml"), "muse_xml", cwt=True)
    st = c.state
    assert st.aps.pkthresh == 10
    assert st.aps.interpolate == 0
    assert st.aps.spike_removal == 0
    assert st.aps.cwt_spike_removal == 0
    assert st.lead_ispaced is None


def test_set_safe_mode_flips_without_emit(qapp: object) -> None:
    c = Controller()
    fired: list[int] = []
    c.state_changed.connect(lambda: fired.append(1))
    c.set_safe_mode(True)
    assert c.state.safe_mode is True
    assert fired == []
    c.set_safe_mode(False)
    assert c.state.safe_mode is False


# -- B3: Load runs the full batch_calc wholesale -------------------------------


def test_load_matches_batch_calc(qapp: object) -> None:
    """Numeric oracle: the non-Safe-Mode load displays straight off ``batch_calc``
    (removal flags off), exactly like MATLAB's Load."""
    import dataclasses

    import numpy as np

    from braveheart.core import Annoparams
    from braveheart.metrics import Qualparams
    from braveheart.pipeline import batch_calc

    path = MUSE_DIR / "example1.xml"
    ecg_raw = ECG12.from_file(path)
    aps = dataclasses.replace(Annoparams(), outlier_removal=0, pvc_removal=0, debug=0)
    batchout = batch_calc(ecg_raw, aps, Qualparams())

    c = Controller()
    c.load(str(path), "muse_xml")
    st = c.state
    assert st.vcg is not None and st.ecg is not None and st.qrs is not None
    for lead in ("X", "Y", "Z", "VM"):
        np.testing.assert_array_equal(
            getattr(st.vcg, lead), getattr(batchout.filtered_vcg, lead)
        )
    np.testing.assert_array_equal(
        st.qrs, np.asarray(batchout.beats_final.QRS, dtype=np.intp)
    )
    assert st.hr == batchout.hr_orig


def test_baseline_correct_toggle_shifts_trace(qapp: object) -> None:
    """Toggling Baseline Correct off changes the displayed VM trace (the
    automatable core of the B3 eye-test) — proof Load respects the flag now."""
    import dataclasses

    import numpy as np

    from braveheart.core import Annoparams

    path = MUSE_DIR / "example1.xml"
    c = Controller()
    c.load(str(path), "muse_xml")  # default: baseline_correct_flag on
    assert c.state.vcg is not None
    vm_on = c.state.vcg.VM.copy()

    c.set_params_provider(
        lambda: dataclasses.replace(Annoparams(), baseline_correct_flag=0)
    )
    c.reload()
    vm_off = c.state.vcg.VM.copy()
    assert not np.array_equal(vm_on, vm_off)
