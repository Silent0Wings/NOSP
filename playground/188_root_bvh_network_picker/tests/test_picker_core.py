"""Pure tests for idea 188's rules. No binaries, no GPU, no data files (real-data checks skip when files are absent)."""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import picker_core as PC  # noqa: E402
import train_picker as TP  # noqa: E402


def _root_core():
    path = REPO / "playground" / "75_root_split_bvh_index" / "scripts" / "root_core.py"
    if not path.is_file():
        pytest.skip("idea 75's root_core.py is absent")
    spec = importlib.util.spec_from_file_location("root_core_for_test188", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# -- share arithmetic (owner's addition, 2026-11-25) -----------------------------------------------------------

def test_time_share_arithmetic():
    assert PC.time_share(5.0, 20.0) == pytest.approx(0.25)
    assert PC.time_share(0.0, 20.0) == 0.0
    assert PC.time_share(20.0, 20.0) == pytest.approx(1.0)


def test_time_share_refuses_bad_inputs():
    with pytest.raises(ValueError):
        PC.time_share(1.0, 0.0)
    with pytest.raises(ValueError):
        PC.time_share(-1.0, 10.0)
    with pytest.raises(ValueError):
        PC.time_share(1.0, None)


def test_decider_sentences():
    assert PC.decider(0.6, 0.01) == "pick quality"
    assert PC.decider(0.2, 0.15) == "pick time"
    assert PC.decider(0.2, 0.05) == "neither"
    assert PC.decider(float("nan"), None) == "neither"
    assert PC.decider_sentence("bunny", "neither").startswith("bunny:")


# -- targets, masks and picks ----------------------------------------------------------------------------------

def test_keep_planes_drops_planes_rejected_everywhere_and_refuses_partial():
    joined = np.array([[1.0, np.inf, 2.0], [1.5, np.inf, 2.5]])
    assert PC.keep_planes(joined).tolist() == [0, 2]
    partial = np.array([[1.0, np.inf], [1.0, 3.0]])
    with pytest.raises(ValueError):
        PC.keep_planes(partial)


def test_argmin_ties_go_to_lowest_plane_id():
    pred = np.array([[0.5, 0.5, 0.7], [0.9, 0.2, 0.2]])
    assert PC.argmin_pick(pred, [4, 7, 9]).tolist() == [4, 7]
    with pytest.raises(ValueError):
        PC.argmin_pick(pred, [7, 4, 9])


def test_masked_pick_refuses_a_rejected_plane():
    joined = np.array([[1.0, 2.0, 3.0]])
    assert PC.masked_pick_cost(joined, [0], [2], [0, 2]).tolist() == [3.0]
    with pytest.raises(ValueError):
        PC.masked_pick_cost(joined, [0], [1], [0, 2])


def test_rejected_kNN_pick_costs_plain_bvh_index():
    root = _root_core()
    joined = np.array([[1.0, np.inf], [np.inf, 4.0]])
    plain = np.array([9.0, 8.0])
    cost = root.pick_cost(joined, plain, np.array([0, 1]), np.array([1, 1]))
    assert cost.tolist() == [9.0, 4.0]  # row 0 rejected on plane 1 -> plain 9; row 1 finite -> 4


def test_mlp_forward_is_dense_with_relu_between_hidden_layers_only():
    w1 = np.array([[1.0, -1.0]], np.float32)
    b1 = np.array([0.0], np.float32)
    w2 = np.array([[2.0]], np.float32)
    b2 = np.array([-1.0], np.float32)
    out = PC.mlp_forward([(w1, b1), (w2, b2)], np.array([[3.0, 1.0]], np.float32))
    assert out.shape == (1, 1)
    assert out[0, 0] == pytest.approx(2.0 * 2.0 - 1.0)  # hidden 2 (no ReLU clip needed), output linear
    neg = PC.mlp_forward([(np.array([[1.0]], np.float32), np.array([0.0], np.float32)),
                          (np.array([[1.0]], np.float32), np.array([0.0], np.float32))],
                         np.array([[-2.0]], np.float32))
    assert neg[0, 0] == pytest.approx(0.0)  # ReLU after the hidden layer


def test_layers_from_state_orders_by_index():
    state = {"4.weight": np.ones((1, 2)), "4.bias": np.zeros(1), "0.weight": np.ones((2, 3)), "0.bias": np.zeros(2)}
    layers = PC.layers_from_state(state)
    assert [w.shape for w, _ in layers] == [(2, 3), (1, 2)]


# -- features --------------------------------------------------------------------------------------------------

def test_features_keep_direction_and_log_radius_first():
    d = np.array([[0.0, 0.0, 2.0], [1.0, 0.0, 0.0]])
    r = np.array([0.5, -0.2])
    f4 = PC.features(d, r, "dir_logr")
    assert f4.shape == (2, 4) and f4.dtype == np.float32
    assert f4[0].tolist() == pytest.approx([0.0, 0.0, 1.0, 0.5])
    f9 = PC.features(d, r, "dir_logr_sh2")
    assert f9.shape == (2, 9)
    assert np.allclose(f9[:, :4], f4)
    with pytest.raises(ValueError):
        PC.features(d, r, "bogus")


def test_features_dir_logr_ff_layout():
    d = np.array([[0.0, 0.0, 2.0], [0.6, 0.0, 0.8]])
    r = np.array([0.5, -0.2])
    ff = PC.features(d, r, "dir_logr_ff")
    assert ff.shape == (2, 28) and ff.dtype == np.float32
    assert np.array_equal(ff[:, :4], PC.features(d, r, "dir_logr"))
    x = PC.unit_rows(d)[:, 0]
    assert np.allclose(ff[:, 4], np.sin(np.pi * x), atol=1e-6)


# -- bootstrap over whole directions ---------------------------------------------------------------------------

def test_draws_are_whole_directions_and_add_up():
    counts = PC.split_paired_draws(36, 200, 20261125)
    assert counts.shape == (200, 36)
    assert np.all(counts.sum(axis=1) == 36)
    again = PC.split_paired_draws(36, 200, 20261125)
    assert np.array_equal(counts, again)


def test_paired_difference_of_an_arm_with_itself_is_zero():
    rng = np.random.default_rng(1)
    n = 72
    dirs = np.repeat(np.arange(12), 6)
    sah = rng.uniform(1.0, 2.0, n)
    cost = sah * rng.uniform(0.8, 1.0, n)
    counts = PC.split_paired_draws(12, 500, 7)
    res = PC.paired_ratio_difference(cost, cost, sah, dirs, counts)
    assert res["diff"] == pytest.approx(0.0)
    assert res["lower"] == pytest.approx(0.0) and res["upper"] == pytest.approx(0.0)


# -- gate rules -----------------------------------------------------------------------------------------------

def test_gap_closed_and_claim():
    assert PC.gap_closed(0.9443, 0.9149, 0.8464) == pytest.approx((0.9443 - 0.9149) / (0.9443 - 0.8464), rel=1e-9)
    ok = PC.claim_high_depth(0.910, 0.944, 0.846, -0.001)
    assert ok["ok"] is True
    assert PC.claim_high_depth(0.930, 0.944, 0.846, -0.001)["ok"] is False  # gap closed only 15 %
    assert PC.claim_high_depth(0.910, 0.944, 0.846, 0.001)["ok"] is False   # interval not below zero
    assert PC.claim_high_depth(0.950, 0.944, 0.846, -0.001)["below_knn"] is False


def test_no_harm_guard_boundary():
    assert PC.no_harm(0.9802, 0.9800)["ok"] is True   # 0.02 points
    assert PC.no_harm(0.9830, 0.9800)["ok"] is False  # 0.3 points


# -- dense views -----------------------------------------------------------------------------------------------

def test_dense_directions_keep_the_per_mesh_cap_separation_and_the_height_rule():
    cap = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    known = np.array([[0.0, 0.0, -1.0]])
    min_cap = 13.0  # per mesh: the closest training direction to any cap direction (computed in run_flow)
    a = PC.split_dense_directions(20, cap, known, min_cap, 5.0, 3)
    b = PC.split_dense_directions(20, cap, known, min_cap, 5.0, 3)
    assert a.shape == (20, 3) and np.array_equal(a, b)
    assert PC.min_angle_deg(a, cap).min() >= min_cap - 1e-9
    assert PC.min_angle_deg(a, known).min() >= 5.0 - 1e-9
    assert a[:, 1].max() <= 0.7 + 1e-12  # the cap's own height rule


def test_dense_views_copy_the_nearest_stored_pose_and_keep_the_radius_rule():
    dirs_per_shell, shells = 2, 2
    dirs = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0]])
    eye = np.vstack([dirs * 1.0, dirs * 2.0])                  # shell 0 radius 1, shell 1 radius 2
    poses = {"eye": eye, "target": np.zeros((4, 3)), "up": np.tile([0.0, 1.0, 0.0], (4, 1)),
             "fovy": np.full(4, 45.0), "radius": np.array([1.0, 1.0, 2.0, 2.0])}
    new = np.array([[0.0, 0.0, 1.0]])
    dv = PC.dense_views(new, poses, dirs_per_shell, shells, unit_shell=0)
    assert dv["eye"].shape == (2, 3)
    assert dv["eye"][1] == pytest.approx([0.0, 0.0, 2.0])
    assert dv["key_log_radius"].tolist() == pytest.approx([0.0, math.log(2.0)])
    assert dv["shell_id"].tolist() == [0, 1]


# -- leak, pins and the training refusal (plan section 12) ----------------------------------------------------

def test_no_cap_row_reaches_fit_or_selection():
    PC.check_no_leak(fit=[0, 1, 5, 1440, 1441], inner=[2, 3], cap=[10, 11])  # disjoint: passes
    with pytest.raises(ValueError):
        PC.check_no_leak(fit=[0, 10], inner=[2], cap=[10])   # a cap row in fit
    with pytest.raises(ValueError):
        PC.check_no_leak(fit=[0], inner=[10], cap=[10])      # a cap row in the inner cap
    with pytest.raises(ValueError):
        PC.check_no_leak(fit=[0, 2], inner=[2], cap=[10])    # the inner cap also fits


def test_a_changed_pin_stops_the_flow_and_a_missing_file_is_incomplete():
    missing, bad = PC.pin_status({"a.py": "x"}, lambda rel: None)
    assert missing == ["a.py"] and bad == []
    missing, bad = PC.pin_status({"a.py": "x"}, lambda rel: "y")
    assert missing == [] and len(bad) == 1 and "pinned x" in bad[0]
    missing, bad = PC.pin_status({"a.py": "x"}, lambda rel: "x")
    assert missing == [] and bad == []


def test_training_refuses_a_non_cuda_device_record():
    X = np.zeros((4, 4), np.float32)
    Y = np.zeros((4, 2), np.float32)
    for device in ({"device": "cpu", "cpu_fallback": False}, {"device": "cuda", "cpu_fallback": True}):
        with pytest.raises(RuntimeError):
            TP.train_mlp_models(None, X, Y, [0, 1], [2], seeds=[1], hidden=[4, 4], learning_rate=1e-3,
                                max_steps=10, patience=5, device=device)


# -- real data (skipped when the stored files are absent) ------------------------------------------------------

def test_real_stored_joined_has_kept_planes():
    path = REPO / "winning_ideas" / "_output" / "75_root_split_bvh_index" / "full" / "02_measure" / \
        "high_depth_complexity" / "joined.npz"
    if not path.is_file():
        pytest.skip("idea 75's stored joined.npz is absent")
    joined = np.load(path)["joined"]
    keep = PC.keep_planes(joined)
    assert keep.size > 0 and keep.max() < joined.shape[1]
