"""
Idea 132 rework (2026-11-16, owner request) tests: the per-frame path (serve_core), the warm-up fill, the native tool's files and
command, the counted line, and the idea 136 host reads. Pure only: no tool, no GPU, no training, no host run. Synthetic data is
deterministic; one test reads idea 136's recorded state.json (read-only) and skips when it is absent.
Run: python -m pytest -q playground/132_bucket_answer_table/tests
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
SCRIPTS = IDEA / "scripts"
for _p in (SCRIPTS, PLAYGROUND / "_shared"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import bucket_answer_core as Q  # noqa: E402
import serve_core as SC  # noqa: E402

CFG = json.loads((IDEA / "configs" / "bucket_answer.json").read_text(encoding="utf-8"))
CPP = (IDEA / "cpp" / "src" / "nosp_x132_bucket_lookup.cpp").read_text(encoding="utf-8")
HOST136 = "playground/_output/136_occlusion_node_pruning_cap_usable/full/state.json"


def _node_core():
    name = "test132_node_core"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "node_core.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


# the 5-node case of the C++ self-check: 0 -> (1, 2), 1 leaf g0, 2 -> (3, 4), 3 leaf g1, 4 leaf g2; g2 not removable
LEFT, RIGHT, GROUP = [1, -1, 3, -1, -1], [2, -1, 4, -1, -1], [-1, 0, -1, 1, 2]
REMOVABLE = [True, True, False]


# -- config: the idea 136 host, the serve settings, the pins ----------------------------------------------------------------

def test_idea100_unit_reads_idea_136_and_its_pin_is_empty_until_the_main_session_fills_it():
    assert CFG["cfg_masks"]["idea100_state"] == HOST136
    ok = lambda v: v == "" or (len(v) == 64 and set(v) <= set("0123456789abcdef"))  # empty until pinned (main session 2026-11-16)
    assert HOST136 in CFG["pins"] and ok(CFG["pins"][HOST136])
    assert "playground/_output/100_occlusion_node_pruning/full/state.json" not in CFG["pins"]
    assert "train_seed 1340" in CFG["cfg_masks"]["idea100_host_note"]
    assert ok(CFG["tool_pins"]["build-variants/x132/bin/nosp_x132_bucket_lookup.exe"])


def test_serve_and_timing_settings_are_declared():
    sv = CFG["serve"]
    assert sv["fine_per_side"] == SC.FINE_PER_SIDE == 64 and sv["miss_budget_ns"] == 5000.0 and sv["cache_rows"] >= 1
    assert CFG["timing"]["threads"] == [1, 4, 8]
    assert CFG["cfg_masks"]["int8"] is True and CFG["cfg_masks"]["ort_batch_threads"] == 8


def test_gate_and_criteria_are_unchanged_by_the_rework():
    assert CFG["criteria"] == {"ratio_vs_network_max": 1.005, "ci_upper_max": 1.005, "decision_fraction_max": 0.1}
    assert CFG["bootstrap_seed"] == 20261109 and CFG["bootstrap_resamples"] == 10000
    assert CFG["timing"]["aa_ratio_max"] == 0.0025
    assert CFG["cost_tables"]["idea100"]["seeds"] == [1337, 2024, 7]


def test_recorded_train_seed_of_idea_136_t100k_1_seed_1337_is_1340():
    path = REPO / HOST136
    if not path.is_file():
        pytest.skip("idea 136's full run is not on this machine")
    import export_masks as EM
    trained = json.loads(path.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
    assert EM.host_train_seed(trained["T100k_1"]["1337"], 1337) == 1340
    assert EM.host_train_seed(trained["T100k_1"]["2024"], 2024) == int(trained["T100k_1"]["2024"].get("train_seed", 2024))


def test_host_train_seed_defaults_to_the_seed_and_rejects_non_integers():
    import export_masks as EM
    assert EM.host_train_seed({"onnx": "x"}, 7) == 7
    assert EM.host_train_seed({"train_seed": 1340}, 1337) == 1340
    with pytest.raises(ValueError):
        EM.host_train_seed({"train_seed": "1340"}, 1337)


def test_far_rows_keep_only_views_on_a_host_distance():
    import export_masks as EM
    r = 3.0
    dist = np.array([0.4, 0.6, 1.0, 2.0, 4.0, 8.0, 2.0001]) * r
    keep = EM.far_rows_mask(dist, [2 * r, 4 * r, 8 * r])
    assert keep.tolist() == [False, False, False, True, True, True, True]


def test_int8_check_counts_holes_and_marks_usable():
    import export_masks as EM
    vis = np.array([[1, 1, 0], [0, 1, 1]], np.uint8)
    fp = np.array([[1, 1, 0], [0, 1, 1]], np.uint8)
    q_ok = np.array([[1, 1, 1], [0, 1, 1]], np.uint8)       # draws more, no hole
    q_bad = np.array([[1, 0, 0], [0, 1, 1]], np.uint8)      # one hole
    ok, bad = EM.int8_check(vis, fp, q_ok), EM.int8_check(vis, fp, q_bad)
    assert ok["usable"] and ok["holes_int8"] == 0 and ok["same_mask_share"] == 0.5
    assert not bad["usable"] and bad["holes_int8"] == 1


# -- keys and warm-up samples -----------------------------------------------------------------------------------------------

def test_warmup_directions_fall_in_their_own_cell_and_are_unit():
    dirs, cells = SC.warmup_directions(4, 4)
    assert dirs.shape == (6 * 16 * 16, 3) and np.allclose(np.linalg.norm(dirs, axis=1), 1.0)
    assert np.array_equal(SC._cells().cell_index(dirs, 4), cells)
    assert np.array_equal(np.bincount(cells), np.full(96, 16))
    assert np.array_equal(Q.keys_module().cube_cell(dirs), cells)       # idea 73's cell of the same directions


def test_warmup_cameras_put_every_direction_at_every_distance():
    cams, dirs, shells = SC.warmup_cameras([1.0, 2.0, 3.0], [2.0, 4.0, 8.0], samples=2)
    n = 6 * 16 * 4
    assert cams.shape == (3 * n, 3) and shells.tolist() == [0] * n + [1] * n + [2] * n
    assert np.allclose(np.linalg.norm(cams - np.array([1.0, 2.0, 3.0]), axis=1), np.repeat([2.0, 4.0, 8.0], n))
    with pytest.raises(ValueError):
        SC.warmup_cameras([0, 0, 0], [])


def test_fine_key_matches_the_tool_and_refines_the_bucket_key():
    assert SC.fine_keys([[1.0, 0.0, 0.0]], [2])[0] == 6242                 # the C++ self-check value
    dirs, _ = SC.warmup_directions(4, 3)
    shells = np.arange(dirs.shape[0]) % 6
    fine = SC.fine_keys(dirs, shells)
    coarse = Q.keys_module().key_of(dirs, shells, "cell_band")
    assert fine.min() >= 0 and fine.max() < SC.fine_key_count()
    # one fine cell never spans two buckets (64 is a multiple of 4)
    for f in np.unique(fine):
        assert np.unique(coarse[fine == f]).size == 1
    assert "FineKeyOfPose({ 1.0, 0.0, 0.0, 2.0 }, 64) != 6242" in CPP


# -- the tree and the walk --------------------------------------------------------------------------------------------------

def test_walk_mask_is_the_tool_self_check_case():
    p = [0.9, 0.2, 0.8, 0.9, 0.1]
    assert SC.walk_mask(p, 0.5, LEFT, RIGHT, GROUP, REMOVABLE).tolist() == [0, 1, 1]
    assert SC.walk_mask([0.1, 0.9, 0.9, 0.9, 0.9], 0.5, LEFT, RIGHT, GROUP, REMOVABLE).tolist() == [0, 0, 1]


def test_walk_mask_equals_idea_100_walk_batch():
    N = _node_core()
    rng = np.random.default_rng(3)
    cent = rng.normal(size=(23, 3))
    tree = N.build_tree(cent, rng.integers(1, 50, size=23))
    removable = rng.random(23) < 0.7
    probs = rng.random((6, tree.left.size))
    kept, _ = N.walk_batch(probs, 0.45, tree)
    want = (kept | ~removable[None, :]).astype(np.uint8)
    got = np.stack([SC.walk_mask(p, 0.45, tree.left, tree.right, tree.group, removable) for p in probs])
    assert np.array_equal(got, want)
    gt = SC.group_triangles(tree.left, tree.group, tree.triangles)
    assert gt.sum() == tree.triangles[0]


def test_tree_file_round_trips_and_rejects_bad_trees(tmp_path):
    path = SC.write_tree_file(tmp_path / "t.bin", LEFT, RIGHT, GROUP, REMOVABLE)
    raw = np.fromfile(path, np.int32, count=3)
    assert raw.tolist() == [SC.TREE_MAGIC, 5, 3] and path.stat().st_size == 12 + 12 * 5 + 3
    l, r, g, rem = SC.read_tree_file(path)
    assert l.tolist() == LEFT and r.tolist() == RIGHT and g.tolist() == GROUP and rem.tolist() == REMOVABLE
    with pytest.raises(ValueError):
        SC.write_tree_file(tmp_path / "b.bin", [1, -1, -1], [-1, -1, -1], [-1, 0, 1], [True, True])   # one child
    with pytest.raises(ValueError):
        SC.write_tree_file(tmp_path / "c.bin", [0, -1], [1, -1], [-1, 0], [True])                     # not breadth-first
    assert "kTreeMagic = 0x31333254" in CPP


# -- calibration ------------------------------------------------------------------------------------------------------------

def test_bucket_slack_is_the_mean_extra_triangles_and_nan_without_samples():
    answers = np.array([[1, 1, 1], [1, 0, 0], [0, 0, 0]], np.uint8)
    tri = np.array([10, 20, 30])
    keys = np.array([0, 0, 1])
    keep = np.array([[1, 0, 0], [1, 1, 1], [1, 0, 0]], np.uint8)
    slack, n = SC.bucket_slack(answers, keys, keep, tri)
    assert slack[0] == pytest.approx(((60 - 10) + 0) / 2) and slack[1] == 0.0 and np.isnan(slack[2])
    assert n.tolist() == [2, 1, 0]


def test_bucket_states_use_the_calibrated_threshold():
    slack = np.array([0.0, 999.0, 1001.0, np.nan])
    states = SC.bucket_states(slack, ns_per_triangle=0.1, miss_cost_ns=100.0)   # threshold 1000 triangles
    assert SC.slack_threshold(0.1, 100.0) == pytest.approx(1000.0)
    assert states.tolist() == [SC.SURE, SC.SURE, SC.UNSURE, SC.UNSURE]
    assert SC.bucket_states(slack, 0.1, 100.0, reuse_frames=2.0).tolist() == [0, 1, 1, 1]   # threshold 500
    assert SC.state_entries(states).tolist() == [0, 0, 1, 1, 0]
    with pytest.raises(ValueError):
        SC.bucket_states(slack, 0.0, 100.0)


def test_miss_cost_adds_the_network_phases_and_one_upload():
    assert SC.miss_cost_ns({"features": 20, "infer": 90000, "walk": 3000, "pack": 500, "key": 9}, 4000) == 97520
    with pytest.raises(ValueError):
        SC.miss_cost_ns({"features": 1}, 0)


# -- the per-frame rule: the shared case of the C++ self-check ---------------------------------------------------------------

def _shared_case():
    keys = np.array([0, 1, 1, 2, 1])
    fine = np.array([10, 20, 20, 30, 21])
    entries = np.array([0, 1, -1, 2])          # key 2 has no row: the constant row 2
    states = np.array([0, 1, 1, 0])
    rows = np.array([[1, 0], [1, 1], [0, 1]], np.uint8)
    miss = np.array([[0, 0], [1, 0], [0, 0], [0, 0], [0, 0]], np.uint8)
    return keys, fine, entries, states, rows, miss


def test_serve_policy_shared_case_with_budget_and_one_cache_slot():
    keys, fine, entries, states, rows, miss = _shared_case()
    served, paths = SC.serve_policy(keys, fine, entries, states, rows, miss, 100.0, 1000.0, 1)
    assert paths == ["table", "miss", "cache", "fallback", "fallback"]
    assert served.tolist() == [[1, 0], [1, 0], [1, 0], [0, 1], [1, 1]]   # cache reuses frame 1's miss mask
    assert "Path::kTable, Path::kMiss, Path::kCache, Path::kFallback, Path::kFallback" in CPP


def test_serve_policy_falls_back_when_the_miss_is_over_budget():
    keys, fine, entries, states, rows, miss = _shared_case()
    _, paths = SC.serve_policy(keys, fine, entries, states, rows, miss, 100.0, 50.0, 1)
    assert paths == ["table", "fallback", "fallback", "fallback", "fallback"]
    assert "Path::kTable, Path::kFallback, Path::kFallback, Path::kFallback, Path::kFallback" in CPP


def test_serve_policy_all_sure_is_the_pure_table():
    keys, fine, entries, _, rows, miss = _shared_case()
    served, paths = SC.serve_policy(keys, fine, entries, np.zeros(4, int), rows, miss, 1.0, 1e9, 10)
    assert set(paths) == {"table"}
    assert np.array_equal(served, rows[[0, 1, 1, 2, 1]])


def test_shares_and_counted_decision_time():
    paths = ["table", "miss", "cache", "fallback"]
    assert SC.path_shares(paths) == {"table": 0.25, "cache": 0.25, "miss": 0.25, "fallback": 0.25}
    assert SC.decision_ns_per_view(paths, 20.0, 1000.0).tolist() == [20.0, 1020.0, 20.0, 20.0]
    with pytest.raises(ValueError):
        SC.path_shares(["table", "late"])


# -- the warm-up fill and the table contract --------------------------------------------------------------------------------

def test_warmup_samples_fill_an_empty_bucket_and_widen_a_filled_one():
    keys = np.array([0, 0, 1])
    split = np.array(["train", "train", "heldout"])
    keep = np.array([[1, 0, 0], [0, 1, 0], [1, 1, 1]], np.uint8)
    masks, filled = Q.fill_masks(keys, split, keep, 3, np.array([0, 2]), np.array([[0, 0, 1], [1, 0, 0]], np.uint8))
    assert filled.tolist() == [True, False, True]       # bucket 1 holds only a held-out view: still empty
    assert masks[0].tolist() == [1, 1, 1] and masks[2].tolist() == [1, 0, 0]


def test_table_carries_the_warmup_arrays_and_rejects_a_partial_set():
    from test_bucket_answer import synthetic_mask
    t = synthetic_mask(views=24, groups=4)
    t.update({"warm_direction": np.eye(3), "warm_shell": np.array([0, 1, 2]),
              "warm_keep": np.ones((3, 4), np.uint8), "group_triangles": np.arange(4), "train_seed": np.int64(1340)})
    out = Q.check_table(t)
    assert out["warm_keep"].shape == (3, 4) and int(out["train_seed"]) == 1340 and out["group_triangles"].tolist() == [0, 1, 2, 3]
    del t["warm_shell"]
    with pytest.raises(ValueError):
        Q.check_table(t)


# -- the tool's files, the sweep pick and the command ------------------------------------------------------------------------

def test_tool_csv_readers(tmp_path):
    (tmp_path / "x_phases.csv").write_text(
        "arm,phase,blocks,median_ns_per_frame,mean_ns_per_frame,total_ns\nnet,features,2,21.5,22.0,2816.0\n"
        "net,infer,2,90000.0,91000.0,1.2e7\nbucket,key,2,8.0,8.1,1000\nbucket,lookup,2,3.0,3.0,400\n", encoding="utf-8")
    ph = SC.read_phases(tmp_path / "x_phases.csv")
    assert ph["net"] == {"features": 21.5, "infer": 90000.0} and ph["bucket"]["lookup"] == 3.0
    (tmp_path / "x_summary.csv").write_text(
        "# ort graph_optimization=ENABLE_ALL\narm,kind,threads,quant,rounds,median_ns,mean_ns,min_ns,max_ns\n"
        "net_t1,every,1,fp32,20,100,101,99,103\nnet_t4,every,4,fp32,20,60,61,59,63\n", encoding="utf-8")
    sm = SC.read_summary(tmp_path / "x_summary.csv")
    assert sm["net_t4"]["threads"] == 4 and sm["net_t1"]["median_ns"] == 100.0
    (tmp_path / "x_paths.csv").write_text("arm,frame,path\nbucket,1,miss\nbucket,0,table\n", encoding="utf-8")
    assert SC.read_paths(tmp_path / "x_paths.csv") == {"bucket": ["table", "miss"]}
    (tmp_path / "bad_paths.csv").write_text("arm,frame,path\nbucket,0,table\nbucket,2,miss\n", encoding="utf-8")
    with pytest.raises(ValueError):
        SC.read_paths(tmp_path / "bad_paths.csv")


def test_sweep_arms_and_the_pick():
    arms = SC.network_arms([1, 4, 8], int8=True)
    assert arms[:3] == [("net_t1", "every@1"), ("net_t4", "every@4"), ("net_t8", "every@8")] and len(arms) == 6
    summ = {"net_t1": {"median_ns": 100.0}, "net_t4": {"median_ns": 60.0}, "net_t8": {"median_ns": 60.0},
            "netq_t1": {"median_ns": 80.0}, "netq_t4": {"median_ns": 60.0}, "netq_t8": {"median_ns": 70.0}}
    pick = SC.pick_network(summ, arms)
    assert pick["arm"] == "net_t4" and pick["threads"] == 4 and pick["quant"] == "fp32"   # ties: fewer threads, fp32
    summ["netq_t1"]["median_ns"] = 40.0
    assert SC.pick_network(summ, arms)["spec"] == "every_q@1"
    assert SC.twin_spec("every@4") == "every_b@4" and SC.twin_spec("every_q@1") == "every_qb@1"


NATIVE = {"cameras": "c.f64", "rig": [1.0, 2.0, 3.0], "unit_radius": 3.5, "tree": "t.bin", "tau": 0.25}
META = {"kind": "mask", "onnx": "m.onnx", "features": "f.f32", "rows": 4, "in_dim": 5, "out_dim": 9, "decode": "prob:0.25"}


def test_sweep_command_has_only_network_arms_and_the_native_inputs():
    cmd = Q.timing_command("tool.exe", meta=META, onnx="m.onnx", features="f.f32", keys_file=None, poses="p.f64",
                           prefix="o/sweep", timing=CFG["timing"], kind="mask", arms=SC.network_arms([1, 4], True),
                           onnx_q="q.onnx", native=NATIVE)
    assert "net_t4=every@4" in cmd and "netq_t1=every_q@1" in cmd and not any(c.startswith("bucket=") for c in cmd)
    assert cmd[cmd.index("--decode") + 1] == "walk:0.25" and cmd[cmd.index("--tree") + 1] == "t.bin"
    assert cmd[cmd.index("--camera-features") + 1] == "1,2,3,3.5" and cmd[cmd.index("--onnx-q") + 1] == "q.onnx"
    with pytest.raises(ValueError):
        Q.timing_command("tool.exe", meta=META, onnx="m.onnx", features="f.f32", keys_file=None, poses="p.f64",
                         prefix="o", timing=CFG["timing"], kind="mask", arms=SC.network_arms([1], True), native=NATIVE)


def test_served_command_puts_the_per_frame_path_on_the_bucket_arm():
    served = {"state": "s.bin", "fine_per_side": 64, "miss_cost_ns": 97520.0, "budget_ns": 5000.0, "cache_rows": 4096}
    cmd = Q.timing_command("tool.exe", meta=META, onnx="m.onnx", features="f.f32", keys_file="k.bin", poses="p.f64",
                           prefix="o/lookup", timing=CFG["timing"], kind="mask", mask_rows="r.bin", mask_width=6,
                           net_spec="every@4", native=NATIVE, served=served)
    assert "net=every@4" in cmd and "net_b=every_b@4" in cmd
    assert "bucket=served:k.bin" in cmd and "table=masktable:k.bin" in cmd
    assert cmd[cmd.index("--state") + 1] == "s.bin" and cmd[cmd.index("--miss-budget-ns") + 1] == "5000"
    assert cmd[cmd.index("--served-net") + 1] == "every@4" and cmd[cmd.index("--cache-rows") + 1] == "4096"
    with pytest.raises(ValueError):   # a served arm without the native walk cannot run its misses
        Q.timing_command("tool.exe", meta=META, onnx="m.onnx", features="f.f32", keys_file="k.bin", poses="p.f64",
                         prefix="o", timing=CFG["timing"], kind="mask", mask_rows="r.bin", mask_width=6, served=served)


def test_cpp_declares_native_inference_phases_and_fallback():
    for token in ("SetIntraOpNumThreads(spec.threads)", "GraphOptimizationLevel::ORT_ENABLE_ALL", "SetInterOpNumThreads(1)",
                  "ExecutionMode::ORT_SEQUENTIAL", "session.intra_op.allow_spinning", "CheckShape(", "CreateTensor<float>",
                  "served:", "every_q", "--onnx-q", "--state", "--miss-budget-ns", "--camera-features", "walk:",
                  "_phases.csv", "_paths.csv", "\"features\"", "\"infer\"", "\"walk\"", "\"pack\"", "\"lookup\"", "\"key\"",
                  "a.cache.Reset()", "Path::kFallback"):
        assert token in CPP, token


# -- the counted line and the tier reading ------------------------------------------------------------------------------------

def test_counted_rows_add_lookup_and_misses_to_the_draw():
    import run_flow as R
    dirs = np.repeat(np.arange(4), 2)
    timed = {"bucket": np.full(8, 900.0), "net": np.full(8, 880.0), "backface": np.full(8, 1000.0),
             "bucket_upload_ns": 5e6, "bucket_entries": 40}
    paths = ["table"] * 7 + ["miss"]
    shares = SC.path_shares(paths)
    out = R.counted_rows(timed, paths, hit_ns=20.0, miss_cost=8000.0, net_ns=100000.0, shares=shares,
                         direction_id=dirs, resamples=200, seed=20261109)
    want = (8 * 900.0 + 8 * 20.0 + 8000.0) / 8000.0
    assert out["counted_bucket_vs_backface"] == pytest.approx(want)
    assert out["counted_network_vs_backface"] == pytest.approx((880.0 + 100000.0) / 1000.0)
    assert out["draw_bucket_vs_backface"] == pytest.approx(0.9)
    assert out["share_miss"] == pytest.approx(1 / 8) and out["share_table"] == pytest.approx(7 / 8)


def test_tiers_take_the_worst_seed_then_the_median_mesh():
    per = {"idea100/T100k_1/seed1": {"x": 0.9}, "idea100/T100k_1/seed2": {"x": 0.95},
           "idea100/T100k_2/seed1": {"x": 0.8}, "idea100/T100k_3/seed1": {"x": 1.1},
           "idea100/T250k_1/seed1": {"x": 0.7}}
    assert SC.reduce_tiers(per, "x") == {"T100k": 0.95, "T250k": 0.7}
    assert SC.ns_per_triangle([20000.0, 21000.0, 22000.0], 100000) == pytest.approx(0.21)
    assert SC.tier_of("T500k_3") == "T500k"
