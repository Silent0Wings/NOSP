"""Idea 157: unit tests of offset_bins_core.py (numpy; one small torch test on the CPU, allowed by env) and text
checks of the config and the flow. No flow run, no GPU, no tool.

    tools/training/.venv/Scripts/python.exe -m pytest playground/157_grid_classifier_offset_bins/tests -q
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
for _p in (IDEA.parent / "_shared", IDEA / "scripts", REPO / "tools" / "training"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import native_infer as NI  # noqa: E402
import offset_bins_core as G  # noqa: E402

K = 25
CFG = json.loads((IDEA / "configs" / "offset_bins.json").read_text(encoding="utf-8"))


def _costs(n=6, seed=0):
    rng = np.random.default_rng(seed)
    return 100.0 + rng.random((n, G.NORMALS * K)) * 50.0


# -- labels ------------------------------------------------------------------------------------------------------------

def test_cost_cube_is_normal_major():
    c = _costs()
    cube = G.cost_cube(c, K)
    assert cube.shape == (6, G.NORMALS, K)
    assert cube[2, 4, 7] == c[2, 4 * K + 7]


def test_cost_cube_rejects_a_wrong_width():
    with pytest.raises(ValueError):
        G.cost_cube(np.zeros((2, 10)), K)


def test_best_bins_gives_every_normal_its_cheapest_measured_bin():
    c = _costs()
    c[1, 3 * K + 11] = 1.0
    c[1, 3 * K + 12] = np.nan          # a degenerate candidate is never the target
    bins = G.best_bins(c, K)
    assert bins.shape == (6, G.NORMALS) and bins[1, 3] == 11
    assert np.array_equal(bins, np.argmin(np.where(np.isfinite(c), c, np.inf).reshape(6, G.NORMALS, K), axis=2))


def test_best_bins_refuses_a_normal_without_any_measured_cost():
    c = _costs()
    c[0, 2 * K:3 * K] = np.inf
    with pytest.raises(ValueError):
        G.best_bins(c, K)
    with pytest.raises(ValueError):
        G.per_normal_costs(c, K)


def test_per_normal_costs_is_the_min_over_bins():
    c = _costs()
    assert np.allclose(G.per_normal_costs(c, K), c.reshape(6, G.NORMALS, K).min(axis=2))


def test_regret_is_zero_for_the_cheapest_and_in_sah_units():
    c = np.array([[10.0, 14.0, np.inf, 12.0]])
    r = G.regret_matrix(c, np.array([2.0]))
    assert np.allclose(r, [[0.0, 2.0, 2.0, 1.0]])      # the non-finite entry takes the largest finite regret


def test_regret_refuses_bad_sah_and_empty_views():
    with pytest.raises(ValueError):
        G.regret_matrix(np.ones((1, 3)), np.array([0.0]))
    with pytest.raises(ValueError):
        G.regret_matrix(np.full((1, 3), np.inf), np.array([1.0]))


def test_view_weights_average_one_over_the_training_views():
    sah = np.array([1.0, 3.0, 5.0, 100.0])
    w = G.view_weights(sah, [0, 1, 2])
    assert np.isclose(w[[0, 1, 2]].mean(), 1.0)
    with pytest.raises(ValueError):
        G.view_weights(sah, [])


# -- decode --------------------------------------------------------------------------------------------------------------

def test_decode_takes_the_bin_of_the_picked_normal_only():
    logits = np.zeros((2, G.NORMALS))
    logits[0, 5] = 1.0
    logits[1, 20] = 1.0
    bins = np.zeros((2, G.NORMALS * K))
    bins[0, 5 * K + 9] = 2.0
    bins[0, 6 * K + 3] = 99.0            # a louder bin of another normal must not win
    bins[1, 20 * K + 24] = 0.5
    cls, k = G.decode_bins(logits, bins, K)
    assert cls.tolist() == [5, 20] and k.tolist() == [9, 24]


def test_decode_ties_go_to_the_lowest_index():
    cls, k = G.decode_bins(np.zeros((1, G.NORMALS)), np.zeros((1, G.NORMALS * K)), K)
    assert cls.tolist() == [0] and k.tolist() == [0]


def test_decode_rejects_wrong_shapes():
    with pytest.raises(ValueError):
        G.decode_bins(np.zeros((1, G.NORMALS)), np.zeros((1, G.NORMALS * (K - 1))), K)


def test_decoded_t_is_always_a_grid_offset():
    rng = np.random.default_rng(3)
    out = {"class_logits": rng.normal(size=(50, G.NORMALS)), "bin_logits": rng.normal(size=(50, G.NORMALS * K))}
    offsets = G.offset_grid(K)
    rows = G.decode_bins_rows(out, list(range(50)), offsets=offsets)
    assert all(r[1] == G.FAMILY_ID and r[3] in set(offsets.tolist()) for r in rows)
    assert offsets[0] == pytest.approx(G.T_LO) and offsets[-1] == pytest.approx(G.T_HI)


def test_offset_grid_matches_the_collectors_float32_grid():
    import family_root as F
    grid = G.offset_grid(K)
    assert np.allclose(grid, [F.candidate_t(k, K) for k in range(K)], atol=1e-6)


def test_joint_decode_splits_the_cell_into_normal_and_bin():
    logits = np.zeros((1, G.NORMALS * K))
    logits[0, 7 * K + 4] = 1.0
    row = G.decode_joint_rows({"joint_logits": logits}, [42], offsets=G.offset_grid(K))[0]
    assert row[0] == 42 and row[2] == 7 and row[3] == pytest.approx(G.offset_grid(K)[4])


def test_decoded_regret_reads_the_chosen_cell():
    r = np.arange(2 * G.NORMALS * K, dtype=float).reshape(2, -1)
    assert G.decoded_regret(r, np.array([1, 2]), np.array([3, 4]), K).tolist() == [K + 3, G.NORMALS * K + 2 * K + 4]


# -- ablation, guard, splits -----------------------------------------------------------------------------------------------

def test_most_common_class_and_constant_offset():
    assert G.most_common_class([3, 3, 1, 1, 2]) == 1          # lowest index on a tie
    assert G.constant_offset([1, 1, 2], [0.2, 0.4, 0.9], 1) == pytest.approx(0.3)
    with pytest.raises(ValueError):
        G.constant_offset([1], [0.2], 5)


def test_guard_names_a_network_that_decides_nothing():
    truth = [0, 1, 0, 0]
    assert G.network_problems([0, 0, 0, 0], truth, 0, classes=3, share_max=0.9)
    assert G.network_problems([0, 1, 0, 0], truth, 0, classes=3, share_max=0.9) == []


def test_split_check_refuses_overlap_and_empty():
    assert G.split_check({"train": [0, 1], "val": [2], "test": [3]}) == {"train": 2, "val": 1, "test": 1}
    with pytest.raises(ValueError):
        G.split_check({"train": [0], "val": [0], "test": [1]})
    with pytest.raises(ValueError):
        G.split_check({"train": [0], "val": [], "test": [1]})


def test_common_views_drops_degenerate_and_missing():
    a = {1: {"degenerate": 0.0}, 2: {"degenerate": 1.0}, 3: {"degenerate": 0.0}}
    b = {1: {"degenerate": 0.0}, 2: {"degenerate": 0.0}}
    assert G.common_views([1, 2, 3], [a, b]) == [1]


def test_ratio_table():
    r = G.ratio_table({"m": np.array([9.0, 9.0]), "aa": np.array([10.0, 10.0])}, "aa")
    assert r["m"] == pytest.approx(0.9)
    with pytest.raises(ValueError):
        G.ratio_table({"aa": np.zeros(2)}, "aa")


# -- breakdown -------------------------------------------------------------------------------------------------------------

def test_breakdown_direction_plus_offset_is_the_gap_to_the_oracle():
    pred = np.array([110.0, 100.0, 95.0])
    class_best = np.array([104.0, 100.0, 95.0])
    oracle = np.array([100.0, 100.0, 90.0])
    sah = np.array([100.0, 100.0, 100.0])
    b = G.loss_breakdown(pred, class_best, oracle, sah)
    assert b["lost_to_direction"] + b["lost_to_offset"] == pytest.approx(b["gap_to_oracle"])
    assert b["lost_to_direction"] == pytest.approx(9.0 / 300.0)
    assert b["lost_to_offset"] == pytest.approx(6.0 / 300.0)
    assert b["cell_hit_rate"] == pytest.approx(1.0 / 3.0)
    assert b["direction_hit_rate"] == pytest.approx(1.0 / 3.0)
    assert b["offset_hit_rate"] == pytest.approx(2.0 / 3.0)


def test_breakdown_refuses_unequal_columns():
    with pytest.raises(ValueError):
        G.loss_breakdown(np.ones(2), np.ones(3), np.ones(2), np.ones(2))


# -- estimate ----------------------------------------------------------------------------------------------------------------

def test_estimate_rows_count_every_network_pass():
    rows = G.estimate_rows(4800, 600, 600, 100, arms=2, smooth=True)
    assert rows["train_bins"] == 2 * 100 * (2 * 4800 + 2 * 600)
    assert rows["guard"] == 1200 and rows["predict"] == 1200 and rows["export_onnx"] == 600
    assert G.estimate_rows(10, 2, 3, 1, arms=1, smooth=False)["train_bins"] == 14


def test_estimate_seconds_is_never_invented():
    rows = {"train_bins": 1000, "guard": 10, "export_onnx": 1, "predict": 5}
    assert all(v is None for v in G.estimate_seconds(rows, None, 10.0).values())
    s = G.estimate_seconds(rows, 0.001, 10.0)
    assert s["train_bins"] == pytest.approx(11.0) and s["guard"] == pytest.approx(0.01)


# -- gate ------------------------------------------------------------------------------------------------------------------

def _row(seed=1337, **kw):
    base = {"unit": f"seed {seed}", "nosp_vs_aa_ratio": 0.99, "nosp_vs_pca_ratio": 0.96,
            "nosp_vs_aa_ci_upper": 0.995, "nosp_vs_pca_ci_upper": 0.99,
            "inference_latency_us": 3.0, "inference_latency_p99_us": 5.0}
    base.update(kw)
    return base


def _three(**kw):
    """Three seeds, one of them carrying the overrides (the worst seed decides)."""
    rows = [_row(seed=s) for s in (1337, 2024, 7)]
    rows[1].update(kw)
    return rows


def _decide(rows, need=3):
    return G.GATE_SPEC.evaluate([G.worst_seed_row(rows, need=need)], expected=1).verdict


def test_gate_passes_only_when_all_six_criteria_hold_on_every_seed():
    assert _decide(_three()) == "PASS"
    assert _decide(_three(nosp_vs_aa_ratio=1.0019)) == "FAIL"      # idea 130's number
    assert _decide(_three(nosp_vs_pca_ratio=1.01)) == "FAIL"
    assert _decide(_three(nosp_vs_aa_ci_upper=1.0)) == "FAIL"      # strict <
    assert _decide(_three(nosp_vs_pca_ci_upper=1.002)) == "FAIL"
    assert _decide(_three(inference_latency_us=120.0)) == "FAIL"
    assert _decide(_three(inference_latency_p99_us=20.0)) == "FAIL"   # strict <


def test_worst_seed_decides_and_a_short_set_of_seeds_cannot_pass():
    rows = _three(nosp_vs_aa_ratio=1.0005)              # one seed of three fails: the verdict is the worst seed
    assert _decide(rows) == "FAIL"
    worst = G.worst_seed_row(rows, need=3)
    assert worst["nosp_vs_aa_ratio"] == pytest.approx(1.0005) and worst["nosp_vs_pca_ratio"] == pytest.approx(0.96)
    assert _decide(_three()[:2]) == "FAIL"               # fewer seeds than the full mode needs never pass
    assert G.GATE_SPEC.evaluate([_row()], expected=1).verdict == "PASS"   # a quick run: one seed, not a verdict


def test_gate_text_quotes_the_quantifier_phrase_and_is_model_scored():
    assert G.GATE_SPEC.quantifier_phrase in G.GATE
    assert G.GATE_SPEC.model_scored is True
    assert G.GATE_SPEC.min_units == 1 and G.GATE_SPEC.min_seeds_full == 3
    assert "p99 per decision < 20 us" in G.GATE
    assert G.DECLARED.startswith("ACCEPTED as proposed and DECLARED by the owner 2026-11-18")
    assert "owner_decisions item 138" in G.DECLARED and "confirmation on 3 seeds" in G.DECLARED


def test_ratio_ci_brackets_the_point_ratio_and_is_deterministic():
    rng = np.random.default_rng(3)
    aa = 50000.0 + rng.random(600) * 1000.0
    nosp = aa * 0.99 + rng.normal(0.0, 500.0, 600)
    a = G.ratio_ci(nosp, aa, level=0.95)
    assert a["low"] < a["ratio"] < a["high"]
    assert a["ratio"] == pytest.approx(float(nosp.sum() / aa.sum()))
    assert G.ratio_ci(nosp, aa, level=0.95) == a                      # no random draws: the same range every run
    assert G.ratio_ci(nosp, aa, level=0.99)["high"] > a["high"]
    # a ratio of 1.0 with views spread about it is not below 1 at the upper end
    assert G.ratio_ci(aa.copy(), aa, level=0.95)["high"] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        G.ratio_ci(nosp, aa * 0.0, level=0.95)
    with pytest.raises(ValueError):
        G.ratio_ci(nosp[:1], aa[:1], level=0.95)


def test_run_tags_name_arm_and_seed():
    assert G.run_tag(G.ARM_BINS, 1337) == "offset_bins_s1337"
    assert G.run_tag(G.ARM_JOINT, 7) == "grid_21x25_s7"
    assert G.estimate_rows(10, 2, 3, 1, arms=2, smooth=False, seeds=3)["train_bins"] == 3 * 2 * 14


# -- config and flow text ------------------------------------------------------------------------------------------------------

def test_config_agrees_with_the_code():
    assert CFG["gate"] == G.GATE and CFG["gate_status"] == "DECLARED"
    assert CFG["gate_declared"] == G.DECLARED
    assert CFG["full"]["seeds"] == [1337, 2024, 7] and len(CFG["full"]["seeds"]) == G.FULL_SEEDS
    assert CFG["quick"]["seeds"] == [1337]
    assert CFG["confidence"]["level"] == G.CONFIDENCE_LEVEL and CFG["confidence"]["method"] == "delta"
    assert float(CFG["latency"]["declared_p99_limit_us"]) == G.LATENCY_P99_LIMIT_US
    assert int(CFG["offset_count"]) == K
    assert CFG["train"]["device"] == "cuda"
    assert CFG["latency"]["gated_backend"] in CFG["latency"]["backends"]
    assert "scalar" in CFG["latency"]["backends"]           # the fallback is always measured


def test_config_declares_cpu_network_work():
    work = CFG["cpu_network_work"]
    assert len(work) >= 1 and all(w.get("where") and w.get("why") for w in work)
    assert any("nosp_x157_infer" in w["where"] for w in work)


def test_config_pins_name_existing_files():
    for rel in list(CFG["pins"]) + [CFG["oriented_bunny"]]:
        assert (REPO / rel).is_file(), rel


def test_views_are_idea_130s():
    parent = json.loads((REPO / "playground/130_view_param_grid_classifier/configs/grid_classifier.json")
                        .read_text(encoding="utf-8"))
    for key in ("common", "quick"):
        assert CFG[key] == parent[key], key
    # full mode runs 3 seeds (the confirmation); its views and epochs are idea 130's
    assert {k: v for k, v in CFG["full"].items() if k not in ("seeds", "_comment")} == \
        {k: v for k, v in parent["full"].items() if k != "seeds"}


def test_flow_trains_through_the_shared_gpu_helper_and_writes_the_breakdown():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    core = (IDEA / "scripts" / "offset_bins_core.py").read_text(encoding="utf-8")
    assert "GT.resolve_device" in flow and "import gpu_train as GT" in core
    assert "breakdown.json" in flow and 'Stage("estimate"' in flow
    assert flow.index('Stage("estimate"') < flow.index('Stage("train_bins"')
    assert flow.index('Stage("latency"') < flow.index('Stage("verdict"')
    assert "ctx.decide_gate" in flow and "ctx.decide(" not in flow
    assert ".to(\"cpu\")" in core and "torch.device(\"cpu\")" not in core     # no hard-coded CPU training device


def test_readme_says_where_the_network_runs():
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert "cpu_network_work" in readme and "GPU" in readme and "DECLARED" in readme
    assert "ACCEPTED as proposed and DECLARED by the owner 2026-11-18" in readme
    assert "full_1seed_2026-11-18" in readme


def test_flow_is_worst_of_three_seeds_and_prints_the_full_run_minutes():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "full_run_minutes_estimate" in flow and "max_full_run_minutes" in flow
    assert "worst_seed_row(rows, need=len(seeds))" in flow and "GATE_SPEC.evaluate" in flow


# -- the trainer, small, on the CPU (NOSP_ALLOW_CPU_TRAIN=1; unit test only) ---------------------------------------------------

def _toy(n=96, seed=0):
    """Views whose best cell is a simple function of two features: normal = sign pattern, bin = a quantile."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 30)).astype(np.float32)
    normal = (x[:, 0] > 0).astype(np.int64) * 3 + (x[:, 1] > 0).astype(np.int64)        # one of 0, 1, 3, 4
    k_best = np.clip(((x[:, 2] + 2.0) / 4.0 * K).astype(np.int64), 0, K - 1)
    costs = np.full((n, G.NORMALS, K), 200.0)
    kk = np.arange(K)[None, :]
    for c in range(G.NORMALS):
        costs[:, c, :] = 150.0 + 2.0 * np.abs(kk - k_best[:, None]) + 30.0 * (c != normal)[:, None]
    return x, normal, k_best, costs.reshape(n, -1)


@pytest.mark.parametrize("arm", [G.ARM_BINS, G.ARM_JOINT])
def test_trainer_learns_the_cheap_cell_and_the_weights_file_matches(arm, tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setenv("NOSP_ALLOW_CPU_TRAIN", "1")
    monkeypatch.setenv("NOSP_TRAIN_DEVICE", "cpu")
    import gpu_train as GT
    x, normal, k_best, costs = _toy()
    n = len(x)
    sah = np.full(n, 160.0)
    reg_joint = G.regret_matrix(costs, sah)
    reg_normal = G.regret_matrix(G.per_normal_costs(costs, K), sah)
    train, val = list(range(0, 72)), list(range(72, n))
    cls_target, reg_cls = (normal, reg_normal) if arm == G.ARM_BINS else (normal * K + k_best, reg_joint)
    device = GT.resolve_device()
    assert device["device"] == "cpu" and device["cpu_fallback"] is True      # recorded, never silent
    model, summary = G.train_offset_bins_net(
        arm, x, cls_target, G.best_bins(costs, K) if arm == G.ARM_BINS else None, reg_cls, reg_joint,
        G.view_weights(sah, train), train, val, np.arange(n), offset_count=K, seed=1, epochs=40, hidden=32,
        batch=24, device=device)
    assert summary["cpu_fallback"] is True and summary["network_rows"] == 40 * (2 * 72 + 2 * 24)
    assert summary["final_train_loss"] < summary["history"][0]["train_loss"]
    # A uniform random cell costs about 30 x 20/21 + 2 x 8 = 44.6 above the best, i.e. 0.28 in SAH units.
    assert summary["best_val_decoded_regret"] < 0.20
    if arm != G.ARM_BINS:
        return
    state = {k: v.numpy() for k, v in model.state_dict().items()}
    assert set(state) == set(NI.STATE_KEYS)
    wpath = tmp_path / "toy.x157w"
    dims = NI.write_weights(state, wpath, bins=K, t_lo=G.T_LO, t_hi=G.T_HI)
    logits, bins = NI.mlp_forward(NI.read_weights(wpath, dims["sha256"]), x)
    with torch.no_grad():
        t_logits, t_bins = model(torch.from_numpy(x))
    assert NI.max_abs_diff(logits, t_logits.numpy()) < 1e-4 and NI.max_abs_diff(bins, t_bins.numpy()) < 1e-4
    cls, k = G.decode_bins(logits, bins, K)
    assert np.mean(G.decoded_regret(reg_joint, cls, k, K)[val]) == pytest.approx(summary["best_val_decoded_regret"],
                                                                                abs=1e-4)


def test_training_refuses_the_cpu_without_the_env(monkeypatch):
    pytest.importorskip("torch")
    monkeypatch.delenv("NOSP_ALLOW_CPU_TRAIN", raising=False)
    monkeypatch.setenv("NOSP_TRAIN_DEVICE", "cpu")
    import gpu_train as GT
    with pytest.raises(RuntimeError):
        GT.resolve_device()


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
    # CPU training is still refused: the device check and the env refusal above; the training stage calls the guard.
    with pytest.raises(Incomplete, match="BLOCKED"):
        CR.cpu_network_guard({"device": "cpu", "cpu_fallback": False}, "train_bins")


def test_declared_cpu_inference_stages_are_allowed():
    import cpu_network_rule as CR  # type: ignore
    for stage in ("export_onnx", "guard", "latency", "predict"):
        CR.require_declared_cpu_inference(stage, "the test")          # no raise: each has a cpu_network_work entry


def test_undeclared_cpu_inference_is_blocked(tmp_path):
    import cpu_network_rule as CR  # type: ignore
    from pipeline import Incomplete  # type: ignore
    with pytest.raises(Incomplete, match="BLOCKED.*sneaky_stage"):
        CR.require_declared_cpu_inference("sneaky_stage", "the test")
    # a stage name must match a whole word: 'lat' is not 'latency'; an empty declaration blocks every stage
    short = tmp_path / "c.json"
    short.write_text(json.dumps({"cpu_network_work": [{"where": "stage latency", "why": "x"}]}), encoding="utf-8")
    CR.require_declared_cpu_inference("latency", "the test", config=short)
    with pytest.raises(Incomplete, match="BLOCKED"):
        CR.require_declared_cpu_inference("lat", "the test", config=short)
    empty = tmp_path / "e.json"
    empty.write_text(json.dumps({}), encoding="utf-8")
    with pytest.raises(Incomplete, match="BLOCKED"):
        CR.require_declared_cpu_inference("guard", "the test", config=empty)


def test_every_cpu_inference_call_in_the_flow_is_declared():
    import cpu_network_rule as CR  # type: ignore
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    calls = re.findall(r'require_declared_cpu_inference\("([a-z_]+)"', flow)
    assert sorted(calls) == ["export_onnx", "guard", "latency", "predict"]
    for stage in calls:
        CR.require_declared_cpu_inference(stage, "the flow")


# -- the estimate from the measured one-seed run, and the two training caps -------------------------------------------

KEPT = REPO / CFG["estimate"]["one_seed_full_run_dir"] / "07_train_bins"
ONE_SEED_SUMMARIES = [{"train_seconds": 35.919, "network_rows": 1080000},   # offset_bins, 2026-11-18 full run
                      {"train_seconds": 24.192, "network_rows": 1080000}]  # grid_21x25


def test_row_rate_is_measured_from_the_train_summaries():
    assert G.measured_row_rate(ONE_SEED_SUMMARIES) == pytest.approx((35.919 + 24.192) / 2160000)
    assert G.measured_row_rate([]) is None
    assert G.measured_row_rate([{"train_seconds": 0.0, "network_rows": 5}]) is None


def test_three_seed_estimate_from_the_one_seed_numbers_is_minutes():
    rows_per_seed = G.estimate_rows(4800, 600, 600, 100, arms=2, smooth=True)["train_bins"]
    assert rows_per_seed == 2160000
    rate = G.measured_row_rate(ONE_SEED_SUMMARIES)
    per_seed = G.estimate_seconds({"train_bins": rows_per_seed}, rate, 10.0)["train_bins"]
    assert per_seed == pytest.approx(60.111 + 10.0, rel=1e-3)
    assert 3 * per_seed < 5 * 60                                  # three seeds: a few minutes, not 40


def test_kept_one_seed_run_gives_a_three_seed_estimate_of_minutes():
    if not KEPT.is_dir():
        pytest.skip("the kept one-seed run is not on disk")
    summaries = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(KEPT.glob("*_train_summary.json"))]
    rate = G.measured_row_rate(summaries)
    assert rate is not None and 1e-6 < rate < 1e-4
    rows = G.estimate_rows(4800, 600, 600, 100, arms=2, smooth=True)["train_bins"]
    assert 3 * G.estimate_seconds({"train_bins": rows}, rate, 10.0)["train_bins"] < 10 * 60


def test_caps_are_per_seed_and_total_and_never_mixed():
    kw = dict(nseeds=3, per_seed_limit_s=1800.0, total_limit_s=3600.0)
    # the 2026-11-19 failure: a 3-seed total (2442 s) was compared with the per-seed cap; here it passes
    assert G.train_cap_problems(814.0, 2442.0, **kw) == []
    assert G.train_cap_problems(1900.0, 2442.0, **kw)[0].startswith("train_bins for one seed")
    assert G.train_cap_problems(800.0, 4000.0, **kw)[0].startswith("train_bins for 3 seed")
    assert G.train_cap_problems(None, None, **kw) == []


def test_flow_applies_the_caps_through_the_helper():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "train_cap_problems(per_seed_train, seconds[\"train_bins\"]" in flow
    assert "max_train_total_seconds" in flow and "measured_row_rate" in flow
