"""Unit tests of idea 149. Small: pure rules on synthetic numbers, the config pins, and (when the tool is built) the
tool's self-check plus one tiny real-data pass: labels of 10 cameras, a 2-epoch network, the shader's logits against
torch, and every arm timed for a few frames. No flow run.

    tools/training/.venv/Scripts/python.exe -m pytest playground/149_gpu_resident_visibility/tests -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import visibility_core as V  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "gpu_resident_visibility.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]
RIG = np.array([1.0, 0.5, 0.5])


def rot_y(p, deg):
    a = np.radians(deg)
    v = np.asarray(p, float) - RIG
    return RIG + np.array([v[0] * np.cos(a) + v[2] * np.sin(a), v[1], -v[0] * np.sin(a) + v[2] * np.cos(a)])


# -- cache keys and the camera path -----------------------------------------------------------------------------------

def test_zone_key_cell_and_shell():
    eye = RIG + np.array([3.0, 1.0, 2.0])
    key = V.zone_key(eye, RIG, 1.0, 2.0, 2.0)
    assert key in (V.zone_key(rot_y(eye, 0.01), RIG, 1.0, 2.0, 2.0), V.zone_key(rot_y(eye, -0.01), RIG, 1.0, 2.0, 2.0))
    assert V.zone_key(rot_y(eye, 5.0), RIG, 1.0, 2.0, 2.0) != key
    assert V.zone_key(RIG + (eye - RIG) * 2.0, RIG, 1.0, 2.0, 2.0)[0] == key[0] + 2  # two shells per doubling
    assert V.zone_key(RIG + (eye - RIG) * 2.0, RIG, 1.0, 2.0, 2.0)[1:] == key[1:]


def test_zone_key_fewer_cells_near_the_pole():
    low = {V.zone_key(RIG + np.array([np.cos(a), 0.0, np.sin(a)]) * 5, RIG, 1.0, 10.0, 1.0)[2] for a in np.linspace(0, 6.28, 400)}
    high = {V.zone_key(RIG + np.array([0.2 * np.cos(a), 0.98, 0.2 * np.sin(a)]) * 5, RIG, 1.0, 10.0, 1.0)[2]
            for a in np.linspace(0, 6.28, 400)}
    assert len(low) == 36 and len(high) < 12


def test_validity_ball():
    eye = RIG + np.array([3.0, 0.0, 2.0])
    assert V.inside_ball(rot_y(eye, 0.9), eye, RIG, 2.0, 2.0)
    assert not V.inside_ball(rot_y(eye, 1.2), eye, RIG, 2.0, 2.0)
    assert V.inside_ball(RIG + (eye - RIG) * 1.15, eye, RIG, 2.0, 2.0)      # log2(1.15) = 0.20 < 0.25
    assert not V.inside_ball(RIG + (eye - RIG) * 1.25, eye, RIG, 2.0, 2.0)  # log2(1.25) = 0.32 > 0.25


def test_path_goes_out_and_back():
    assert V.path_offset_deg(0, 64, 4.0) == 0.0
    assert V.path_offset_deg(32, 64, 4.0) == pytest.approx(4.0)
    assert V.path_offset_deg(48, 64, 4.0) == pytest.approx(2.0)
    eye, target = np.array([4.0, 2.0, 1.0]), np.array([0.5, 0.2, 0.1])
    eyes = V.path_eyes(eye, target, [0, 1, 0], 64, 4.0)
    assert np.allclose(eyes[0], eye)
    assert np.allclose(np.linalg.norm(eyes - target, axis=1), np.linalg.norm(eye - target))
    v0 = (eye - target) / np.linalg.norm(eye - target)
    ang = np.degrees(np.arccos(np.clip(((eyes - target) @ v0) / np.linalg.norm(eye - target), -1, 1)))
    assert ang.max() == pytest.approx(4.0, abs=1e-3) and int(ang.argmax()) == 32


def test_expected_net_runs_follow_the_cache_rules():
    eye = RIG + np.array([3.0, 1.0, 2.0])
    eyes = V.path_eyes(eye, RIG, [0, 1, 0], 64, 4.0)
    runs = V.expected_net_runs(eyes, RIG, 1.0, 2.0, 2.0)
    assert runs["v1"] == [64, 64]                      # every frame
    assert 4 <= runs["v2"][0] <= 12 and runs["v2"][1] >= 4  # on leaving the ball, both passes
    assert 2 <= runs["v3"][0] <= 6 and runs["v3"][1] == 0   # a new cell only; the warm pass finds every cell
    assert runs["v4"] == runs["v3"]
    still = np.repeat(eye[None], 16, axis=0)
    assert V.expected_net_runs(still, RIG, 1.0, 2.0, 2.0) == {"v1": [16, 16], "v2": [1, 0], "v3": [1, 0], "v4": [1, 0]}


# -- features and weights ---------------------------------------------------------------------------------------------

def make_parts(n=5, seed=3):
    rng = np.random.default_rng(seed)
    parts = np.zeros(n, V.PART_DTYPE)
    parts["sphere"][:, :3] = rng.normal(size=(n, 3)) * 0.4 + RIG
    parts["sphere"][:, 3] = 0.05
    axis = rng.normal(size=(n, 3))
    parts["cone"][:, :3] = axis / np.linalg.norm(axis, axis=1, keepdims=True)
    parts["cone"][:, 3] = 0.9
    parts["sin_a"] = np.sqrt(1 - 0.81)
    return parts


def test_part_record_is_48_bytes():
    assert V.PART_DTYPE.itemsize == 48


def test_features_match_their_definition():
    parts = make_parts(1)
    parts["sphere"][0] = [1.0, 0.5, 0.5 - 1.0, 0.1]
    parts["cone"][0] = [0.0, 0.0, 1.0, 0.8]
    eye = RIG + np.array([0.0, 0.0, 4.0])
    x = V.features(parts, eye, [0, 0, -1], RIG, 2.0)[0]
    assert x.shape == (V.N_GEO,)
    assert np.allclose(x[0:3], [0, 0, 1]) and x[3] == pytest.approx(np.log2(4.0 / 2.0) / 3.0)
    assert x[4] == pytest.approx(-1.0)        # the part's normal points at the camera
    assert x[5] == pytest.approx(0.8) and x[6] == pytest.approx(0.1 / 5.0 * 16.0)
    assert np.allclose(x[7:10], [0, 0, -0.5]) and np.allclose(x[10:13], [0, 0, 1])
    assert x[13] == pytest.approx(1.0) and x[14] == pytest.approx((5.0 - 4.0) / 2.0)


def random_net(parts, emb=4, h1=6, h2=5, seed=1):
    rng = np.random.default_rng(seed)
    n_in = V.N_GEO + emb
    return dict(w1=rng.normal(size=(h1, n_in)), b1=rng.normal(size=h1), w2=rng.normal(size=(h2, h1)), b2=rng.normal(size=h2),
                w3=rng.normal(size=(1, h2)), b3=rng.normal(size=1), emb=rng.normal(size=(parts, emb)))


def test_weights_round_trip():
    net = random_net(7)
    blob = V.pack_weights(net["w1"], net["b1"], net["w2"], net["b2"], net["w3"], net["b3"], net["emb"], 0.98)
    assert blob[:8] == b"X149NET1" and len(blob) == 32 + 4 * (6 * 19 + 6 + 5 * 6 + 5 + 5 + 1 + 7 * 4)
    back = V.unpack_weights(blob)
    for k in ("w1", "b1", "w2", "b2", "emb"):
        assert np.allclose(back[k], np.asarray(net[k], np.float32))
    assert np.allclose(back["w3"], np.asarray(net["w3"], np.float32).reshape(-1))
    assert back["hide_threshold"] == pytest.approx(0.98)


def test_weights_refuse_bad_input():
    net = random_net(7)
    with pytest.raises(ValueError):
        V.pack_weights(net["w1"][:, :-1], net["b1"], net["w2"], net["b2"], net["w3"], net["b3"], net["emb"], 0.98)
    with pytest.raises(ValueError):
        V.pack_weights(net["w1"], net["b1"], net["w2"], net["b2"], net["w3"], net["b3"], net["emb"], 1.0)
    bad = dict(net, b1=np.full(6, np.nan))
    with pytest.raises(ValueError):
        V.pack_weights(bad["w1"], bad["b1"], bad["w2"], bad["b2"], bad["w3"], bad["b3"], bad["emb"], 0.98)
    with pytest.raises(ValueError):
        V.unpack_weights(b"NOTANET1" + bytes(40))


def test_numpy_logits_are_the_plain_network():
    parts = make_parts(7)
    net = V.unpack_weights(V.pack_weights(*[random_net(7)[k] for k in ("w1", "b1", "w2", "b2", "w3", "b3", "emb")], 0.98))
    geo = V.features(parts, RIG + np.array([2.0, 1.0, 3.0]), [0, 0, -1], RIG, 1.5)
    x = np.concatenate([geo, net["emb"]], axis=1)
    want = np.maximum(np.maximum(x @ net["w1"].T + net["b1"], 0) @ net["w2"].T + net["b2"], 0) @ net["w3"] + net["b3"][0]
    assert np.allclose(V.numpy_logits(net, geo), want, atol=1e-5)


def test_hide_threshold_as_a_logit():
    assert V.zcut(0.98) == pytest.approx(-3.8918, abs=1e-3)
    assert V.zcut(0.5) == pytest.approx(0.0)


def test_labels_and_loss_weights():
    counts = np.array([[5, 0, 0, 9]], np.uint32)
    flags = np.array([[7, 3, 1, 5]], np.uint8)  # the third part fails the back-face test, the fourth the frustum test
    target, weight = V.labels_for("all", counts, flags)
    assert target.tolist() == [[1, 0, 0, 1]] and weight.tolist() == [[1, 1, 1, 1]]
    target, weight = V.labels_for("occ", counts, flags)
    assert target.tolist() == [[1, 0, 0, 1]] and weight.tolist() == [[1, 1, 0, 0]]
    with pytest.raises(ValueError):
        V.labels_for("other", counts, flags)


def test_training_cameras_stay_away_from_the_held_out_cap():
    cap = np.array([[0.0, 1.0, 0.0], [0.1, 0.99, 0.0]])
    cap /= np.linalg.norm(cap, axis=1, keepdims=True)
    dirs, dists = V.split_training_directions(200, cap, 20.0, 2.0, 8.0, 7)
    assert dirs.shape == (200, 3) and np.allclose(np.linalg.norm(dirs, axis=1), 1.0)
    assert np.degrees(np.arccos((dirs @ cap.T).max(axis=1))).min() > 20.0
    assert dists.min() >= 2.0 and dists.max() <= 8.0
    again, _ = V.split_training_directions(200, cap, 20.0, 2.0, 8.0, 7)
    assert np.array_equal(dirs, again)


# -- calibrated cut, base rate, per-part prior ------------------------------------------------------------------------

def test_calibrated_cut_meets_the_wrongly_hidden_target():
    rng = np.random.default_rng(4)
    visible = rng.random((50, 40)) < 0.3
    logits = np.where(visible, rng.normal(1.0, 1.5, visible.shape), rng.normal(-1.0, 1.5, visible.shape))
    asked = np.ones_like(visible)
    cal = V.calibrate_cut(logits, visible, asked, 0.01)
    assert cal["wrong_hidden_share"] <= 0.01 + 1e-12          # the target holds on the calibration rows
    assert cal["hidden_share"] > 0.04                          # and it hides part of what is not visible (about 6 % here)
    assert 0.0 < cal["threshold"] < 1.0 and V.zcut(cal["threshold"]) == pytest.approx(cal["cut"])
    assert V.share_stats(logits, visible, asked, cal["cut"] + 0.3)["wrong_hidden_share"] > 0.01  # a looser cut breaks it
    with pytest.raises(ValueError):
        V.calibrate_cut(logits, np.zeros_like(visible), asked, 0.01)  # nothing visible to calibrate on


def test_base_rate_loss_is_the_best_constant():
    target = np.array([[1, 0, 0, 1], [0, 0, 1, 0], [1, 1, 0, 0], [0, 0, 0, 1]], np.float32)
    weight = np.ones_like(target)
    base, z0 = V.base_rate_held_loss(target, weight, np.arange(3), np.arange(3, 4), 20.0)
    # the best constant on the fit rows (weighted like the loss), then its loss on the held row
    yf = target[:3].astype(float).ravel()
    wf = 1.0 + 19.0 * yf
    grid = np.linspace(-6.0, 6.0, 2401)
    fit_best = min(grid, key=lambda z: V.weighted_bce(np.full(yf.shape, z), yf, wf))
    assert z0 == pytest.approx(fit_best, abs=0.01)
    y = target[3].astype(float)
    assert base == pytest.approx(V.weighted_bce(np.full(y.shape, z0), y, 1.0 + 19.0 * y), abs=1e-6)


def test_per_part_prior_and_shares():
    never = V.never_visible(np.array([[1, 0, 0], [1, 0, 1]], bool))
    assert never.tolist() == [False, True, False]
    st = V.prior_stats(never, np.array([[0, 0, 1], [1, 0, 0]], bool), np.ones((2, 3), bool))
    assert st["hidden_share"] == pytest.approx(2 / 6) and st["wrong_hidden_share"] == pytest.approx(0.0)


def synthetic_scene(n_pose, n_part=30, seed=11):
    """Parts that face the camera are visible: a learnable rule from the geometric inputs. Returns (parts, eyes, fwds,
    target) for n_pose random cameras at distance 4 from RIG."""
    parts = make_parts(n_part, seed)
    rng = np.random.default_rng(seed + 1)
    d = rng.normal(size=(n_pose, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    eyes = RIG + d * 4.0
    fwds = RIG - eyes
    fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
    centre = parts["sphere"][:, :3].astype(float)
    axis = parts["cone"][:, :3].astype(float)
    v = centre[None, :, :] - eyes[:, None, :]
    target = ((v * axis[None]).sum(-1) < 0.0).astype(np.float32)
    return parts, eyes, fwds, target


def test_quick_network_fits_and_hides_at_the_target_share(monkeypatch):
    """The quick configuration (quick train poses, quick epochs) on a synthetic scene: the held loss beats the base rate
    (trained) and the calibrated cut hides something while wrongly hiding at most the target share."""
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    tr = CFG["training"]
    parts, eyes, fwds, target = synthetic_scene(int(tr["quick_train_poses"]))
    fit = V.train_visibility_net(parts, eyes, fwds, target, np.ones_like(target), RIG, 1.0, seed=7, hidden=tr["hidden"],
                                 emb=int(tr["embedding"]), epochs=int(tr["quick_epochs"]), poses_per_step=int(tr["poses_per_step"]),
                                 lr=float(tr["learning_rate"]), wrong_hidden_weight=float(tr["wrong_hidden_weight"]),
                                 held_fraction=float(tr["held_fraction"]), max_wrong_share=float(tr["max_wrongly_hidden_share"]))
    rec = fit["record"]
    assert rec["trained"] and rec["best_held_loss"] < rec["base_rate_held_loss"], (rec["best_held_loss"], rec["base_rate_held_loss"])
    cal = rec["calibration"]
    assert cal["wrong_hidden_share"] <= float(tr["max_wrongly_hidden_share"]) + 1e-9
    assert cal["hidden_share"] > 0.05, cal
    assert V.unpack_weights(fit["blob"])["hide_threshold"] == pytest.approx(cal["threshold"], rel=1e-6)


# -- timing table, cost, gate -----------------------------------------------------------------------------------------

def write_time_csv(path, rows):
    text = ["# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2", "# frames=64", "# arm v4_seed1 kind=v4 miss_path=model",
            ",".join(V.TIME_COLUMNS)]
    for view, arm, cold, warm in rows:
        text.append(",".join([str(view), arm, str(cold), str(warm)] + ["0"] * (len(V.TIME_COLUMNS) - 4)))
    path.write_text("\n".join(text) + "\n", encoding="utf-8")


def test_read_time_csv(tmp_path):
    p = tmp_path / "run_time.csv"
    write_time_csv(p, [(924, "live", 100.0, 120.0), (924, "v4_seed1", 80.0, 60.0), (925, "live", 90.0, 110.0)])
    header, arms, rows = V.read_time_csv(p)
    assert header["frames"] == "64" and "RTX 3080" in header["renderer"]
    assert arms["v4_seed1"] == {"kind": "v4", "miss_path": "model"}
    assert V.column(rows, "live", [925, 924], "warm_ns").tolist() == [110.0, 120.0]
    with pytest.raises(ValueError):
        V.column(rows, "v4_seed1", [924, 925], "cold_ns")
    p.write_text("view,arm\n1,live\n", encoding="utf-8")
    with pytest.raises(ValueError):
        V.read_time_csv(p)


def test_frame_cost_is_the_slower_of_gpu_and_submit_plus_decide():
    # view 0: GPU path 80, submit 90 -> 90 + decide 5; view 1: GPU 50, submit 10 -> 50 + 0
    assert V.frame_cost([100.0, 50.0], [60.0, 50.0], [90.0, 10.0], [5.0, 0.0]).tolist() == [95.0, 50.0]
    with pytest.raises(ValueError):
        V.frame_cost([100.0], [60.0], [1.0], [-1.0])
    with pytest.raises(ValueError):
        V.frame_cost([100.0], [60.0], [1.0, 2.0], [0.0])
    with pytest.raises(ValueError):
        V.frame_cost([100.0], [60.0], [float('nan')], [0.0])


def test_path_cost_counts_the_cold_pass():
    assert V.path_cost([100.0, 50.0], [60.0, 50.0]).tolist() == [80.0, 50.0]
    with pytest.raises(ValueError):
        V.path_cost([100.0], [0.0])
    with pytest.raises(ValueError):
        V.path_cost([100.0, 1.0], [60.0])


def test_plain_percent():
    assert V.pct(0.8) == "20.0 % faster" and V.pct(1.05) == "5.0 % slower" and V.pct(float("nan")) == "n/a"


def test_arms_of_a_run():
    names = V.arm_names([1337, 7])
    assert names[:3] == ["whole", "live", "live_b"] and len(names) == 3 + 2 * 4
    specs = V.arm_specs([1337], {"1337": {"all": "a.x149net", "occ": "o.x149net"}})
    assert specs == ["whole=whole", "live=live", "live_b=live", "v1_seed1337=v1:a.x149net", "v2_seed1337=v2:a.x149net",
                     "v3_seed1337=v3:a.x149net", "v4_seed1337=v4:o.x149net"]


def row(unit, live=0.8, live_hi=0.9, whole=0.9, whole_hi=0.95, best="v2"):
    return {"unit": unit, "best_variant": best, "median_ratio_vs_live": live, "ci_upper_vs_live": live_hi,
            "median_ratio_vs_whole": whole, "ci_upper_vs_whole": whole_hi}


def test_gate_scoring():
    win = [row(t) for t in ("T100k", "T250k", "T500k")]
    assert V.GATE_SPEC.evaluate(win, expected=3).verdict == "PASS"
    lose = [row("T100k"), row("T250k"), row("T500k", live_hi=1.01)]
    result = V.GATE_SPEC.evaluate(lose, expected=3)
    assert result.verdict == "FAIL" and result.passed == 2 and result.total == 3
    # the whole-mesh draw is a second baseline: beating the live culls alone is not enough
    beats_live_only = [row("T100k", whole=1.02), row("T250k"), row("T500k")]
    assert V.GATE_SPEC.evaluate(beats_live_only, expected=3).verdict == "FAIL"
    assert not V.GATE_SPEC.unit_passes(row("T100k", whole_hi=1.0))
    assert not V.GATE_SPEC.unit_passes({"unit": "T100k", "median_ratio_vs_live": 1.0, "ci_upper_vs_live": 0.99})
    assert V.GATE_SPEC.model_scored and "every" in V.GATE_SPEC.quantifier_phrase
    assert V.GATE_SPEC.quantifier_phrase in V.GATE and V.GATE.startswith("DECLARED")
    assert "best" in V.GATE and "whole" in V.GATE and "each" not in V.GATE.split("DECLARED")[0]
    assert V.GATE_SPEC.evaluate(win[:2], expected=3).verdict == "FAIL"  # fewer tiers than declared never pass


def test_best_variant_is_the_lowest_median_and_never_a_nan():
    assert V.best_variant({"v1": 0.9, "v2": 0.7, "v3": 0.8, "v4": 0.75}) == "v2"
    assert V.best_variant({"v1": 0.7, "v2": 0.7, "v3": 0.9, "v4": 0.9}) == "v1"  # ties: the first in order
    with pytest.raises(ValueError):
        V.best_variant({"v1": float("nan"), "v2": 0.7, "v3": 0.9, "v4": 0.9})
    with pytest.raises(ValueError):
        V.best_variant({"v1": 0.5, "v2": 0.7, "v3": 0.9})


def test_frames_per_sample_settings():
    base = {"frames": 64}
    assert V.frames_per_sample({**base, "frames_per_sample": "fast"}) == ("fast", 64, 1)
    assert V.frames_per_sample({**base, "frames_per_sample": "middle"}) == ("middle", 256, 4)
    assert V.frames_per_sample({**base, "frames_per_sample": "careful"}) == ("careful", 512, 8)
    assert V.frames_per_sample({**base}) == ("fast", 64, 1)  # default fast
    with pytest.raises(ValueError):
        V.frames_per_sample({**base, "frames_per_sample": "slow"})
    with pytest.raises(ValueError):
        V.frames_per_sample({"frames": 48, "frames_per_sample": "fast"})


# -- config -----------------------------------------------------------------------------------------------------------

def test_config_gate_is_declared_as_the_owner_fixed_it():
    assert CFG["gate"]["status"] == "DECLARED" and CFG["gate"]["declared"] is True
    assert CFG["gate"]["selection"] == "best" and CFG["gate"]["variants"] == list(V.VARIANTS)
    assert CFG["gate"]["baselines"] == ["live", "whole"] and CFG["gate"]["no_room_tiers"] == []
    assert CFG["aa_half_width_max"] == 0.005 and CFG["aa_ratio_max"] == 0.0025  # the A/A limits stay unchanged
    assert CFG["frames_per_sample"] in ("fast", "middle") and CFG["frames_per_sample_values"] == V.FRAMES_PER_SAMPLE
    assert len(CFG["seeds"]) == 3 and CFG["hiz_levels"] in (4, 8) and CFG["hiz_base"] * 2 == CFG["width"] == CFG["height"]
    assert len(CFG["training"]["hidden"]) == 2 and "hide_threshold" not in CFG  # the cut is calibrated per network
    assert 0.0 < CFG["training"]["max_wrongly_hidden_share"] <= 0.05
    assert CFG["training"]["wrong_hidden_weight"] > 1.0 and V.frames_per_sample(CFG)[2] >= 1
    assert CFG["training"]["quick_epochs"] >= 12  # the quick network must fit (audit of 2026-11-18)


def test_config_pins_match_the_files():
    assert len(CFG["pins"]) == 19
    for rel, want in CFG["pins"].items():
        path = REPO / rel
        assert path.is_file(), rel
        assert fc.sha256_file(path) == want, rel


def test_pins_stay_out_of_other_ideas_code():
    assert all(rel.startswith("playground/_output/") for rel in CFG["pins"])
    assert CFG["tool"].startswith("build-variants/x149/")


# -- the tool ---------------------------------------------------------------------------------------------------------

needs_tool = pytest.mark.skipif(not TOOL.is_file(), reason="the tool is not built (cpp/build_tool.bat)")


@needs_tool
def test_tool_pin():
    assert fc.sha256_file(TOOL) == CFG["tool_sha256"]


@needs_tool
def test_tool_self_check():
    proc = subprocess.run([str(TOOL), "--mode", "selfcheck"], capture_output=True, text=True)
    assert proc.returncode in (0, 5), proc.stderr
    if proc.returncode == 5:
        pytest.skip("no GL 4.3 context with the indirect count draw")
    assert "self-check ok" in proc.stderr


@needs_tool
def test_tool_refuses_bad_arguments(tmp_path):
    assert subprocess.run([str(TOOL), "--mode", "nothing"], capture_output=True).returncode == 2
    assert subprocess.run([str(TOOL), "--bogus", "1"], capture_output=True).returncode == 2
    bad = tmp_path / "bad.x149net"
    bad.write_bytes(b"X149NET1" + bytes(10))
    assert subprocess.run([str(TOOL), "--mode", "time", "--arm", "x=v9"], capture_output=True).returncode == 2


@needs_tool
def test_real_mesh_labels_network_round_trip_and_arms(tmp_path, monkeypatch):
    """One tiny pass on T100k_1: exact labels of 10 cameras (GPU), a 2-epoch network, the shader's logits against torch,
    then every arm for 16 frames on 2 views. Checks the wiring and the cache rules, not any speed."""
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    state = json.loads((REPO / CFG["source"]["idea101_root"] / "state.json").read_text(encoding="utf-8"))
    info = state["stages"]["source"]["outputs"]["meshes"]["T100k_1"]
    poses_csv = REPO / CFG["source"]["idea95_root"] / "05_costs" / "T100k_1" / "poses.csv"
    rows = [0, 150, 300, 450, 600, 750, 900, 1050, 1200, 1350]
    rows_file = tmp_path / "rows.txt"
    rows_file.write_text("".join(f"{r}\n" for r in rows), encoding="utf-8")
    common = [*info["mesh_args"], "--max-group", str(CFG["max_group"]), "--rig", ",".join(str(v) for v in info["rig_centre"]),
              "--unit", str(info["unit_radius"]), "--poses", str(poses_csv)]
    proc = subprocess.run([str(TOOL), "--mode", "labels", *common, "--rows", str(rows_file), "--out", str(tmp_path / "lab")],
                          capture_output=True, text=True)
    if proc.returncode == 5:
        pytest.skip("no GL 4.3 context with the indirect count draw")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1])["device"] == "gpu"
    parts = V.read_parts(tmp_path / "lab_parts.bin")
    counts = np.fromfile(tmp_path / "lab_counts.bin", np.uint32).reshape(len(rows), len(parts))
    flags = np.fromfile(tmp_path / "lab_flags.bin", np.uint8).reshape(len(rows), len(parts))
    assert len(parts) > 500 and int(parts["count"].sum()) == 3 * info["triangles"]
    assert 0.02 < (counts > 0).mean() < 0.9
    assert not ((counts > 0) & ((flags & 7) != 7)).any()  # no exact test hides a part that has pixels

    table = np.loadtxt(poses_csv, delimiter=",", skiprows=2)[rows]
    eyes = table[:, 1:4]
    fwds = table[:, 4:7] - eyes
    fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
    files = {}
    for kind in ("all", "occ"):
        target, weight = V.labels_for(kind, counts, flags)
        fit = V.train_visibility_net(parts, eyes, fwds, target, weight, info["rig_centre"], info["unit_radius"], seed=5,
                                     hidden=CFG["training"]["hidden"], emb=CFG["training"]["embedding"], epochs=2,
                                     poses_per_step=4, lr=0.003, wrong_hidden_weight=CFG["training"]["wrong_hidden_weight"],
                                     held_fraction=0.2,
                                     max_wrong_share=0.01)
        assert fit["record"]["network_rows"] == 8 * len(parts) * 2 and fit["record"]["precision"] == "fp32"
        files[kind] = tmp_path / f"{kind}.x149net"
        files[kind].write_bytes(fit["blob"])
        proc = subprocess.run([str(TOOL), "--mode", "infer", *common, "--rows", str(rows_file), "--weights", str(files[kind]),
                               "--out", str(tmp_path / kind)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        shader = np.fromfile(tmp_path / f"{kind}_logits.bin", np.float32).reshape(len(rows), len(parts))
        ref = V.torch_logits(fit["blob"], parts, eyes, fwds, info["rig_centre"], info["unit_radius"])
        assert np.abs(shader - ref).max() < CFG["guard"]["roundtrip_tolerance"]  # the shader equals torch within 1e-3

    views = [924, 1404]
    (tmp_path / "views.txt").write_text("".join(f"{v}\n" for v in views), encoding="utf-8")
    weights = {"5": {"all": files["all"], "occ": files["occ"]}}
    arms = []
    for spec in V.arm_specs([5], weights):
        arms += ["--arm", spec]
    proc = subprocess.run([str(TOOL), "--mode", "time", *common, "--rows", str(tmp_path / "views.txt"), "--out",
                           str(tmp_path / "run"), "--frames", "16", "--path-amp", "4", "--warmup", "0", "--repeats", "1",
                           "--order-seed", "1", "--audit-stride", "4", "--allow-battery", *arms], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    header, arm_info, timed = V.read_time_csv(tmp_path / "run_time.csv")
    assert header["net_device"] == "gpu_compute_shader" and header["net_precision"] == "fp32"
    assert arm_info["v4_seed5"]["miss_path"] in ("model", "exact")
    names = V.arm_names([5])
    for arm in names:
        assert (V.path_cost(V.column(timed, arm, views, "cold_ns"), V.column(timed, arm, views, "warm_ns")) > 0).all()
    col = lambda a, k: V.column(timed, a, views, k)  # noqa: E731
    assert col("v1_seed5", "net_runs_cold").tolist() == [16, 16] and col("v1_seed5", "net_runs_warm").tolist() == [16, 16]
    assert col("v3_seed5", "net_runs_warm").tolist() == [0, 0]
    assert (col("live", "net_runs_cold") == 0).all() and (col("live", "pyr_builds_cold") == 16).all()
    assert (col("live", "holes_cold") + col("live", "holes_warm")).sum() <= 0.02 * col("live", "visible_parts").sum()
    for i, row in enumerate(np.loadtxt(poses_csv, delimiter=",", skiprows=2)[views]):
        want = V.expected_net_runs(V.path_eyes(row[1:4], row[4:7], row[7:10], 16, 4.0), info["rig_centre"],
                                   info["unit_radius"], CFG["zone_deg"], CFG["shells_per_octave"])
        assert abs(col("v3_seed5", "net_runs_cold")[i] - want["v3"][0]) <= 1  # the tool's keys are float32
        assert abs(col("v2_seed5", "net_runs_cold")[i] - want["v2"][0]) <= 1
        if arm_info["v4_seed5"]["miss_path"] == "model":
            assert abs(col("v4_seed5", "net_runs_cold")[i] - want["v4"][0]) <= 1


@needs_tool
def test_warm_cycles_repeat_the_warm_pass_inside_one_query(tmp_path):
    """--warm-cycles 2: the warm pass is the path twice in one timer query; the counts and the per-frame time are per
    cycle (checked on the header and the row count; no speed claim)."""
    state = json.loads((REPO / CFG["source"]["idea101_root"] / "state.json").read_text(encoding="utf-8"))
    info = state["stages"]["source"]["outputs"]["meshes"]["T100k_1"]
    poses_csv = REPO / CFG["source"]["idea95_root"] / "05_costs" / "T100k_1" / "poses.csv"
    views = tmp_path / "views.txt"
    views.write_text("924\n", encoding="utf-8")
    common = [*info["mesh_args"], "--max-group", str(CFG["max_group"]), "--rig", ",".join(str(v) for v in info["rig_centre"]),
              "--unit", str(info["unit_radius"]), "--poses", str(poses_csv)]
    proc = subprocess.run([str(TOOL), "--mode", "time", *common, "--rows", str(views), "--out", str(tmp_path / "wc"),
                           "--frames", "8", "--path-amp", "4", "--warmup", "0", "--repeats", "1", "--order-seed", "1",
                           "--warm-cycles", "2", "--allow-battery", "--arm", "whole=whole", "--arm", "live=live"],
                          capture_output=True, text=True)
    if proc.returncode == 5:
        pytest.skip("no GL 4.3 context with the indirect count draw")
    assert proc.returncode == 0, proc.stderr
    header, _, rows = V.read_time_csv(tmp_path / "wc_time.csv")
    assert header["warm_cycles"] == "2" and header["frames"] == "8"
    assert len(rows) == 2 and all(r["warm_ns"] > 0 and r["cold_ns"] > 0 for r in rows)


def test_flow_refuses_cpu_network_work():
    import cpu_network_rule as CR  # the flow imports the same module; called directly, no stage runs
    from pipeline import Incomplete  # type: ignore
    with pytest.raises(Incomplete, match="not allowed"):
        CR.cpu_network_guard({"device": "cpu", "cpu_fallback": True}, "train")
    with pytest.raises(Incomplete):
        CR.cpu_network_guard({"device": "cuda", "cpu_fallback": True}, "train")
    assert CR.cpu_network_guard({"device": "cuda", "cpu_fallback": False}, "train")["device"] == "cuda"
    with pytest.raises(SystemExit):
        CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "1"})
    CR.refuse_cpu_training_env({"NOSP_ALLOW_CPU_TRAIN": "0"})
    CR.refuse_cpu_training_env({})
