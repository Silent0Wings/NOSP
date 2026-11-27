"""Idea 214 - the two motion generators: deterministic, frame 0 is the input, drift speed fixed by a 32-frame reference,
growing cycles of 32 frames with 1x in the first and 3x in the last full cycle, file layout.
Text and arithmetic only: no tool is run, no file outside tmp_path is written."""
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import long_motion as LM  # noqa: E402


def _boxes(groups=30, seed=0):
    rng = np.random.default_rng(seed)
    lo = rng.uniform(0.0, 1.0, (groups, 3))
    hi = lo + rng.uniform(0.02, 0.1, (groups, 3))
    return np.column_stack([lo, hi])


DRIFT = {"slab_share": 0.25, "shift": 0.1, "reference_frames": 32}
GROW = {"slab_share": 0.25, "turn": 0.6, "shift": 0.1, "cycle_frames": 10, "amplitude_last": 3.0}


def test_generators_are_deterministic_and_seed_dependent():
    b = _boxes()
    for kind, params in (("drift", DRIFT), ("growing", GROW)):
        a1 = LM.path_block(kind, b, 40, 7, params)
        a2 = LM.path_block(kind, b, 40, 7, params)
        other = LM.path_block(kind, b, 40, 8, params)
        assert np.array_equal(a1, a2)
        assert not np.array_equal(a1, other)
        assert a1.shape == (40, b.shape[0], 6)


def test_frame_zero_equals_the_input_boxes():
    b = _boxes()
    for kind, params in (("drift", DRIFT), ("growing", GROW)):
        out = LM.path_block(kind, b, 40, 3, params)
        assert np.array_equal(out[0], b)


def test_drift_displacement_grows_linearly_and_never_returns():
    b = _boxes()
    s = LM.split_path_slab(b, 5, DRIFT["slab_share"])
    moving = s["moving"]
    out = LM.drift_path(b, 50, 5, slab_share=DRIFT["slab_share"], shift=DRIFT["shift"])
    # the stationary groups never move
    assert np.array_equal(out[:, ~moving, :], np.broadcast_to(b[~moving], (50, int((~moving).sum()), 6)))
    disp = np.linalg.norm(out[:, moving, :3] - b[moving, :3][None], axis=2).max(axis=1)
    assert np.all(np.diff(disp) > 0.0)  # strictly growing: it never returns
    step = DRIFT["shift"] * s["extent"] * 2.0 * np.pi / 32  # winner 205's first step: the 32-frame reference
    assert disp[1] == pytest.approx(step * np.linalg.norm(s["move_dir"]), rel=1e-9)
    assert disp[37] == pytest.approx(37 * disp[1], rel=1e-9)  # linear in the frame index


def test_drift_speed_does_not_depend_on_the_frame_count():
    b = _boxes()
    short = LM.drift_path(b, 50, 5, slab_share=0.25, shift=0.1)
    long = LM.drift_path(b, 400, 5, slab_share=0.25, shift=0.1)
    assert np.allclose(short[1], long[1], rtol=0, atol=1e-12)  # the same first step on a quick and a full run
    moving = LM.split_path_slab(b, 5, 0.25)["moving"]
    d_long = np.linalg.norm(long[399, moving, :3] - b[moving, :3], axis=1)
    d_short = np.linalg.norm(short[49, moving, :3] - b[moving, :3], axis=1)
    assert np.allclose(d_long / 399.0, d_short / 49.0, rtol=1e-9)  # the same speed per frame


def test_cycle_amplitudes_are_1x_then_3x_per_full_cycle():
    amps = LM.cycle_amplitudes(400, 32, 3.0)
    assert len(amps) == 13  # 12 full cycles and one partial
    assert amps[0] == pytest.approx(1.0)
    assert amps[11] == pytest.approx(3.0)  # the last full cycle
    assert amps[12] == pytest.approx(3.0)  # the partial cycle keeps the last full amplitude
    assert all(amps[i + 1] > amps[i] for i in range(11))
    assert amps[5] == pytest.approx(1.0 + 2.0 * 5 / 11)  # linear in the cycle index
    small = LM.cycle_amplitudes(45, 10, 3.0)  # 4 full cycles and a partial one of 5 frames
    assert small == pytest.approx([1.0, 5.0 / 3.0, 7.0 / 3.0, 3.0, 3.0])


def test_growing_peaks_increase_with_the_cycle_amplitude():
    b = _boxes()
    frames, cycle = 40, 10
    s = LM.split_path_slab(b, 9, GROW["slab_share"])
    moving = s["moving"]
    # turn 0: translation only, so each cycle's displacement is its amplitude times the same shape
    out = LM.growing_path(b, frames, 9, slab_share=0.25, turn=0.0, shift=0.1, cycle_frames=cycle, amplitude_last=3.0)
    mag = np.linalg.norm(out[:, moving, :3] - b[moving, :3][None], axis=2).max(axis=1)
    cycles = frames // cycle
    peaks = [mag[c * cycle:(c + 1) * cycle].max() for c in range(cycles)]
    assert all(peaks[i + 1] > peaks[i] for i in range(cycles - 1))
    assert peaks[-1] / peaks[0] == pytest.approx(3.0, rel=1e-6)  # last full cycle over first: 3x
    for c in range(cycles):
        assert np.allclose(out[c * cycle], b, atol=1e-12)  # every cycle starts at rest


def test_partial_last_cycle_starts_at_rest_and_moves():
    b = _boxes()
    out = LM.growing_path(b, 45, 4, slab_share=0.25, turn=0.6, shift=0.1, cycle_frames=10, amplitude_last=3.0)
    assert np.allclose(out[40], b, atol=1e-12)  # the partial cycle starts at rest
    moving = LM.split_path_slab(b, 4, 0.25)["moving"]
    assert np.abs(out[42, moving, :3] - b[moving, :3]).max() > 0.0


def test_growing_with_turn_keeps_the_stationary_groups_and_frame_zero():
    b = _boxes()
    out = LM.growing_path(b, 40, 2, slab_share=0.25, turn=0.6, shift=0.1, cycle_frames=10, amplitude_last=3.0)
    moving = LM.split_path_slab(b, 2, 0.25)["moving"]
    assert np.array_equal(out[:, ~moving, :], np.broadcast_to(b[~moving], (40, int((~moving).sum()), 6)))
    assert np.array_equal(out[0], b)


def test_write_motion_layout_and_size(tmp_path):
    b = _boxes(groups=12)
    target = tmp_path / "drift.bin"
    info = LM.write_motion(target, b, "drift", 2, 8, 11, DRIFT)
    assert info["bytes"] == info["expected_bytes"] == 12 + 4 * 6 * 12 * 8 * 2
    head = np.fromfile(target, dtype="<i4", count=3)
    assert head.tolist() == [2, 8, 12]
    data = np.fromfile(target, dtype="<f4", offset=12).reshape(2, 8, 12, 6)
    assert np.allclose(data[0, 0], b, atol=1e-6)  # frame 0 of path 0 is the input, stored as float32
    again = LM.path_block("drift", b, 8, 11 + 1, DRIFT)
    assert np.allclose(data[1], again.astype("<f4"), atol=1e-6)  # path 1 is seeded seed + 1


def test_bad_inputs_raise():
    b = _boxes()
    with pytest.raises(ValueError):
        LM.growing_path(b, 15, 1, cycle_frames=10)  # less than two full cycles
    with pytest.raises(ValueError):
        LM.cycle_amplitudes(10, 10, 3.0)  # one full cycle: no growth to measure
    with pytest.raises(ValueError):
        LM.path_block("sideways", b, 8, 1, DRIFT)
    with pytest.raises(ValueError):
        LM.drift_path(b, 0, 1)
