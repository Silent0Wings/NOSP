"""Pure tests of idea 184: no binary, no GPU, no torch. Run with: python -B -m pytest tests/test_refit_reset.py"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import reset_core as R  # noqa: E402

CFG = json.loads((IDEA / "configs" / "refit_reset.json").read_text(encoding="utf-8"))
RUN_FLOW_SRC = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")


# -- the feature reset (the 118 bug) -----------------------------------------------------------------------------------

def test_reset_under_rebuilt_root_only_covered_candidates():
    ref_area = [10.0, 4.0, 2.0]
    ref_frame = [0.0, 0.0, 0.0]
    area_now = [12.0, 9.0, 2.5]
    covered = [False, True, False]  # candidate 1 under a rebuilt root
    new_area, new_frame = R.growth_reference(ref_area, ref_frame, area_now, covered, frame=7)
    assert new_area.tolist() == [10.0, 9.0, 2.0]
    assert new_frame.tolist() == [0.0, 7.0, 0.0]


def test_features_zero_on_rebuild_frame_for_covered_candidates():
    area = [9.0, 9.0]
    new_area, new_frame = R.growth_reference([4.0, 4.0], [0.0, 0.0], area, [True, True], frame=5)
    assert np.allclose(R.feature_growth(area, new_area), 0.0)
    assert np.allclose(R.feature_frames(5, new_frame), 0.0)


def test_uncovered_candidate_keeps_growing_its_frame_count():
    _, new_frame = R.growth_reference([4.0], [0.0], [9.0], [False], frame=5)
    assert R.feature_frames(6, new_frame)[0] == pytest.approx(np.log1p(6.0))


def test_growth_reference_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        R.growth_reference([1.0], [0.0, 0.0], [1.0], [True], frame=1)


# -- the splits and the path ids -----------------------------------------------------------------------------------------

def test_split_is_disjoint_and_covers_all_paths():
    s = CFG["split"]
    train = set(range(int(s["train"])))
    calib = set(range(int(s["train"]), int(s["train"]) + int(s["calib"])))
    held = set(range(int(s["train"]) + int(s["calib"]), int(s["paths"])))
    assert not (train & calib) and not (train & held) and not (calib & held)
    assert train | calib | held == set(range(int(s["paths"])))
    assert sorted(held) == list(range(16, 32))


def test_first_24_paths_equal_idea_118_motion():
    core_path = IDEA.parent / "118_refit_or_rebuild" / "scripts" / "refit_or_rebuild_core.py"
    if not core_path.is_file():
        pytest.skip("idea 118 core not present")
    # Idea 118's core imports idea 100's node_core; both are pure Python files, loaded under private names.
    for name, rel in (("idea100_node_core", "100_occlusion_node_pruning/scripts/node_core.py"),):
        spec = importlib.util.spec_from_file_location(name, IDEA.parent / rel)
        if spec is None or spec.loader is None:
            pytest.skip("idea 100 node_core not present")
    spec = importlib.util.spec_from_file_location("idea118_core_for_test", core_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["idea118_core_for_test"] = module
    spec.loader.exec_module(module)
    rng = np.random.default_rng(3)
    centre = rng.uniform(0.0, 10.0, size=(40, 3))
    boxes0 = np.column_stack([centre - 0.5, centre + 0.5])
    seed = int(CFG["motion_seed"])
    a = module.split_motion_paths(boxes0, 24, 32, seed, slab_share=0.25, turn=0.6, shift=0.1)
    b = module.split_motion_paths(boxes0, 32, 32, seed, slab_share=0.25, turn=0.6, shift=0.1)
    assert np.array_equal(a, b[:24])


def test_split_fit_rows_same_size_per_seed_and_disjoint():
    fit, held = R.split_fit_rows(50, [1337, 2024, 7], 0.2)
    assert fit.shape == (3, 40) and held.shape == (3, 10)
    for s in range(3):
        assert not set(fit[s].tolist()) & set(held[s].tolist())
        assert len(set(fit[s].tolist()) | set(held[s].tolist())) == 50


# -- the one tau chooser ----------------------------------------------------------------------------------------------------

def test_choose_tau_picks_fastest_eligible():
    grid = [1.0, 2.0, 3.0, 4.0]
    time_ratio = [0.5, 0.8, 0.6, 0.9]
    sah_ratio = [1.2, 0.99, 1.0, 0.95]
    assert R.choose_tau(grid, time_ratio, sah_ratio) == 2  # index 0 is faster but breaks SAH; index 2 is the fastest eligible


def test_choose_tau_none_when_no_value_keeps_sah():
    assert R.choose_tau([1.0, 2.0], [0.5, 0.6], [1.01, 1.5]) is None


def test_choose_tau_tie_takes_smaller_tau():
    assert R.choose_tau([2.0, 1.0], [0.7, 0.7], [0.9, 0.9]) == 1


def test_one_chooser_serves_growth_and_learned_arms():
    assert RUN_FLOW_SRC.count("R.choose_tau(") == 1
    body = RUN_FLOW_SRC.split("def body_calibrate", 1)[1].split("def body_timing", 1)[0]
    assert "for family in [\"growth\"]" in body and "learned_s" in body


# -- guards ---------------------------------------------------------------------------------------------------------------

def _arm(roots, nodes, sah, lo, hi):
    return {"rebuilt_roots": roots, "rebuilt_nodes": nodes, "sah_sum": sah, "score_min": lo, "score_max": hi}


def test_guard_never_rebuilds():
    learned = _arm([0, 0], [0, 0], [1.0, 1.0], [0.1, 0.2], [0.3, 0.4])
    growth = _arm([1, 0], [5, 0], [1.0, 1.0], [0.0, 0.0], [0.0, 0.0])
    assert any("never rebuilds" in r for r in R.network_guard(learned, growth, nodes=9))


def test_guard_rebuilds_whole_tree_every_frame():
    learned = _arm([1, 1], [9, 9], [1.0, 1.0], [0.1, 0.2], [0.3, 0.4])
    growth = _arm([1, 1], [3, 4], [1.0, 1.0], [0.0, 0.0], [0.0, 0.0])
    assert any("whole tree on every frame" in r for r in R.network_guard(learned, growth, nodes=9))


def test_guard_flat_score():
    learned = _arm([1, 0], [2, 0], [1.0, 1.1], [0.5, 0.5], [0.5, 0.5])
    growth = _arm([1, 0], [3, 0], [1.0, 1.2], [0.0, 0.0], [0.0, 0.0])
    assert any("same score" in r for r in R.network_guard(learned, growth, nodes=9))


def test_guard_identical_to_growth():
    same = _arm([1, 0], [3, 0], [1.0, 1.2], [0.1, 0.2], [0.3, 0.4])
    growth = _arm([1, 0], [3, 0], [1.0, 1.2], [0.0, 0.0], [0.0, 0.0])
    assert any("identical to the growth rule" in r for r in R.network_guard(same, growth, nodes=9))


def test_guard_passes_a_real_difference():
    learned = _arm([1, 0], [2, 0], [1.0, 1.1], [0.1, 0.2], [0.3, 0.4])
    growth = _arm([1, 1], [3, 4], [1.0, 1.2], [0.0, 0.0], [0.0, 0.0])
    assert R.network_guard(learned, growth, nodes=9) == []


def test_reference_guard_baseline_never_rebuilds():
    assert R.reference_guard([0, 0, 0], "the engine rule")
    assert R.reference_guard([0, 1], "the engine rule") == []


# -- the unearned mark ----------------------------------------------------------------------------------------------------

def test_unearned_fires_when_ablation_as_fast_with_sah_no_worse():
    ab = {"always_refit": {"time": 0.9, "quality": 1.0}, "interval_8": {"time": 1.2, "quality": 1.0}}
    assert R.unearned_pass(1.0, 1.05, ab) == ["always_refit"]


def test_unearned_ignores_nan():
    assert R.unearned_pass(1.0, 1.0, {"x": {"time": float("nan"), "quality": 0.5}}) == []


# -- the weights file and the numpy reference network ----------------------------------------------------------------------

def test_weights_file_round_trip(tmp_path):
    rng = np.random.default_rng(5)
    w1, b1, w2, b2 = rng.normal(size=(8, 7)), rng.normal(size=8), rng.normal(size=8), rng.normal(size=1)
    path = R.write_flat(tmp_path / "net.bin", w1, b1, w2, b2)
    net = R.read_flat(path)
    assert np.allclose(net["w1"], w1.astype(np.float32)) and np.allclose(net["b2"], b2.astype(np.float32))
    assert path.stat().st_size == 3 * 4 + (56 + 8 + 8 + 1) * 4


def test_reference_network_hand_numbers():
    w1 = np.zeros((8, 7))
    w1[0, 0] = 1.0   # hidden 0 copies input 0
    w1[1, 0] = -1.0  # hidden 1 is off for positive input 0
    b1 = np.zeros(8)
    w2 = np.zeros(8)
    w2[0] = 2.0
    w2[1] = 5.0
    net = {"w1": w1, "b1": b1, "w2": w2, "b2": np.array([0.5])}
    x = np.zeros((2, 7))
    x[0, 0] = 3.0
    x[1, 0] = -3.0
    out = R.mlp_forward(net, x)
    assert out[0] == pytest.approx(2.0 * 3.0 + 0.5)  # 6.5
    assert out[1] == pytest.approx(15.5)             # x0 = -3: hidden 1 is on (relu(3) = 3, times 5), plus 0.5


def test_mlp_forward_rejects_wrong_width():
    with pytest.raises(ValueError):
        R.mlp_forward({"w1": np.zeros((8, 7)), "b1": np.zeros(8), "w2": np.zeros(8), "b2": np.zeros(1)}, np.zeros((2, 6)))


def test_tau_grid_is_sorted_and_distinct():
    quantiles = CFG["tau_quantiles"]
    grid = R.tau_grid(np.linspace(-1.0, 1.0, 101), quantiles)
    assert grid == sorted(set(grid)) and len(grid) == len(quantiles)
    assert 0.98 in quantiles and 0.99 in quantiles


# -- the time breakdown arithmetic (owner's addition) -----------------------------------------------------------------------

def test_phase_shares_add_up_with_rest():
    shares = R.phase_shares({"refit": 200.0, "rebuild": 300.0}, 1000.0)
    assert shares["refit"] == pytest.approx(0.2)
    assert shares["rebuild"] == pytest.approx(0.3)
    assert shares["rest"] == pytest.approx(0.5)
    assert sum(shares.values()) == pytest.approx(1.0)


def test_phase_shares_all_named_gives_zero_rest():
    shares = R.phase_shares({"a": 400.0, "b": 600.0}, 1000.0)
    assert shares["rest"] == pytest.approx(0.0)


def test_phase_shares_allows_up_to_five_percent_overshoot_and_no_more():
    assert R.phase_shares({"a": 1040.0}, 1000.0)["rest"] == pytest.approx(0.0)
    with pytest.raises(ValueError):
        R.phase_shares({"a": 1060.0}, 1000.0)


def test_phase_shares_rejects_bad_input():
    with pytest.raises(ValueError):
        R.phase_shares({"a": 1.0}, 0.0)
    with pytest.raises(ValueError):
        R.phase_shares({"a": -1.0}, 10.0)


def test_within_tolerance_five_percent():
    assert R.within_tolerance(104.0, 100.0)
    assert not R.within_tolerance(106.0, 100.0)
    assert not R.within_tolerance(0.0, 100.0)


# -- config and flow shape ----------------------------------------------------------------------------------------------------

def test_every_stage_has_estimate_and_timeout():
    names = re.findall(r'_stage\("([a-z_]+)"', RUN_FLOW_SRC)
    assert names == ["source", "tool", "tree", "motion", "dump", "train", "headroom", "calibrate", "timing", "score",
                     "gpu_infer", "summary"]
    for name in names:
        limits = CFG["stage_limits"][name]
        assert limits["estimate_min"] > 0 and limits["timeout_s"] > 0


def test_pins_are_declared_for_external_inputs():
    assert CFG["source_runs"]["full"]["state_sha256"] and CFG["source_runs"]["quick"]["state_sha256"]
    assert all(CFG["pins"].values()), "external pins are filled; the tool pin is the main session's"


def test_train_stage_has_no_cpu_fit_path():
    body = RUN_FLOW_SRC.split("def body_train", 1)[1].split("def body_headroom", 1)[0]
    assert "resolve_device()" in body and "train_stacked_mlps(" in body
    cpu_override = "NOSP_ALLOW" + "_CPU"  # the override's name, kept out of the file as a literal
    assert 'device="cpu"' not in body and cpu_override not in RUN_FLOW_SRC


def test_no_helper_named_decide():
    for path in SCRIPTS.glob("*.py"):
        assert "def decide" not in path.read_text(encoding="utf-8"), path.name
