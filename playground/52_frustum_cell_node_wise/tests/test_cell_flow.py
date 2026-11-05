"""
Unit tests for idea 52's flow logic: the configuration is chosen on training views only (plan
Stage 3 Item 2), the pre-check's arithmetic on the tool's tables, the depth targets and the rollout,
the ONNX graph against PyTorch, and the gate declaration. Tables and graphs here are small fixtures
and exports of untrained models: the tests check wiring, and their numbers never leave them.
No C++ binary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import cell_tool as T  # noqa: E402
import run_flow as flow  # noqa: E402
import train_cell_model as TR  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

CFG = T.load_config()


def table(cost, overhead, views=None, missing=None) -> T.CellTable:
    cost = np.asarray(cost, float)
    n = cost.shape[0]
    views = list(range(n)) if views is None else views
    return T.CellTable(views, cost, np.asarray(overhead, float), np.zeros((n, 2)), np.zeros(n),
                       np.zeros(n) if missing is None else np.asarray(missing, float))


def whole(cost, views=None, radius=None) -> T.WholeTable:
    cost = np.asarray(cost, float)
    views = list(range(cost.shape[0])) if views is None else views
    return T.WholeTable(views, cost, np.ones(cost.shape[:2]), np.ones(cost.shape[0]) if radius is None else np.asarray(radius, float))


def row(config="C_T2_S2_uniform_sphere", workload="W_ray", net=0.0, flagged=False) -> T.PrecheckRow:
    return T.PrecheckRow(config, workload, net, net, net, net, net, (1.0, 0.0), flagged)


# -- config and gate ---------------------------------------------------------------------------

def test_config_is_the_plans():
    assert CFG.gate_min_net_gain_pct == 1.0 and CFG.precheck_min_net_gain_pct == 1.0
    assert len(CFG.names) == 24  # ideas 12's and 25's 12 configurations each
    assert set(CFG.quick_names) <= set(CFG.names)
    assert {T.parse_name(n)[3] for n in CFG.names} == {"sphere", "exact"}


def test_gate_declaration_is_consistent():
    spec = flow.GATE_SPEC
    assert spec_consistency_errors(spec.to_dict(), flow.GATE) == []
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert "whole-view tree of equal node count" in spec.baseline
    assert spec.evaluate([{"unit": f"seed {s}", "net_gain_pct": 1.0} for s in (1, 2, 3)], expected=3).verdict == "PASS"
    assert spec.evaluate([{"unit": "seed 1", "net_gain_pct": 5.0}, {"unit": "seed 2", "net_gain_pct": 5.0},
                          {"unit": "seed 3", "net_gain_pct": 0.99}], expected=3).verdict == "FAIL"


def test_no_helper_reads_as_a_direct_gate_decision():
    import ast

    for path in (IDEA / "scripts").glob("*.py"):
        names = {n.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)}
        assert "decide" not in names, path


@pytest.mark.parametrize("bad", ["C_T2_S2_uniform", "C_T2_S2_uniform_tight", "T2_S2_log_exact"])
def test_bad_configuration_names_are_refused(bad):
    with pytest.raises(ValueError):
        T.parse_name(bad)


def test_config_refuses_levels_the_tools_cannot_hold(tmp_path):
    raw = json.loads(T.CONFIG.read_text(encoding="utf-8"))
    raw["levels"] = 4
    path = tmp_path / "c.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="1 to 3"):
        T.load_config(path)


def test_split_is_disjoint_and_seeded():
    train, heldout = T.split_views(240, 60, CFG.split_seed)
    assert len(train) == 180 and len(heldout) == 60 and not set(train) & set(heldout)
    assert (train, heldout) == T.split_views(240, 60, CFG.split_seed)


# -- the pre-check -------------------------------------------------------------------------------

def test_precheck_charges_the_overhead():
    # One view, two cells, two depths, ray lane in [..., 0], cull lane in [..., 1].
    cost = np.zeros((1, 2, 2, 2))
    cost[0, :, :, 0] = [[60.0, 50.0], [30.0, 40.0]]  # oracle 50 + 30 = 80, top only 50 + 40 = 90
    cost[0, :, :, 1] = [[1.0, 1.0], [1.0, 1.0]]
    t = table(cost, [[10.0, 1.0]])
    w = whole([[[200.0, 4.0], [100.0, 2.0]]])  # SAH 200, top of the ladder 100
    ray, cull = T.precheck_rows("C_T2_S2_uniform_sphere", t, w)
    assert ray.gross_gain_pct == pytest.approx(20.0)      # 80 against 100
    assert ray.net_gain_pct == pytest.approx(10.0)        # 90 against 100
    assert ray.top_only_gain_pct == pytest.approx(0.0)    # 100 against 100
    assert ray.oracle_vs_sah_pct == pytest.approx(55.0)   # 90 against 200
    assert ray.whole_vs_sah_pct == pytest.approx(50.0)    # 100 against 200
    assert ray.depth_share == pytest.approx((0.5, 0.5))
    assert cull.net_gain_pct == pytest.approx(-50.0)      # (2 + 1) against 2
    assert cull.depth_share == (0.0, 0.0)                 # depth changes no cell's cost


def test_best_shell_is_reported_per_camera_distance():
    # Near view: 90 against 100 (10 %). Far view: 120 against 100 (-20 %). Pooled: 210 against 200 (-5 %).
    cost = np.zeros((2, 1, 2, 2))
    cost[0, 0, :, 0], cost[1, 0, :, 0] = [90.0, 95.0], [120.0, 125.0]
    cost[:, 0, :, 1] = 1.0
    ray = T.precheck_rows("C_T2_S2_uniform_sphere", table(cost, np.zeros((2, 2))),
                          whole(np.full((2, 2, 2), 100.0), radius=[0.5, 4.0]))[0]
    assert ray.net_gain_pct == pytest.approx(-5.0) and ray.best_shell_gain_pct == pytest.approx(10.0)
    assert T.clears([ray], 1.0) == []  # the pre-check reads the pooled number


def test_oracle_breaks_ties_toward_the_shallower_tree():
    assert T.oracle_depths(np.array([[[5.0, 5.0, 7.0], [9.0, 2.0, 2.0]]])).tolist() == [[0, 1]]


def test_empty_cells_say_nothing_about_depth():
    assert T.informative_cells(np.array([[[0.0, 0.0], [3.0, 3.0], [1.0, 2.0]]])).tolist() == [[False, False, True]]


def test_precheck_flags_a_cull_union_mismatch_and_does_not_rank_it():
    cost = np.ones((1, 2, 2, 2))
    rows = T.precheck_rows("C_T2_S2_uniform_sphere", table(cost, [[0.0, 0.0]], missing=[3]), whole([[[9.0, 9.0], [9.0, 9.0]]]))
    assert [(r.workload, r.flagged) for r in rows] == [("W_ray", False), ("W_cull", True)]
    assert [r.workload for r in T.ranked(rows)] == ["W_ray"]


def test_a_baseline_of_nothing_is_refused():
    with pytest.raises(T.TableMismatch):
        T.net_gain_pct(1.0, 0.0)


def test_tables_of_other_views_are_refused():
    with pytest.raises(T.TableMismatch, match="other views"):
        T.precheck_rows("C_T2_S2_uniform_sphere", table(np.ones((1, 2, 2, 2)), [[0.0, 0.0]], views=[7]), whole(np.ones((1, 2, 2)), views=[8]))


# -- the configuration is chosen on training views only -------------------------------------------

def test_configuration_is_chosen_on_training_views_only():
    """Stage 3 Item 2: a held-out view that would change the winner must not change the pick."""
    train, heldout = [0, 1], [2]
    good, tempting = np.ones((3, 2, 2, 2)), np.ones((3, 2, 2, 2))
    good[:2] *= 10.0      # 10 per cell x 2 cells per view: 20 per view on training views
    tempting[:2] *= 40.0  # 80 per view on training views
    good[2] *= 1000.0     # terrible on the held-out view
    tempting[2] *= 0.001  # wonderful on the held-out view
    over = np.zeros((3, 2))
    w = whole(np.full((3, 2, 2), 100.0))

    def rows(views):
        return (T.precheck_rows("C_T2_S2_uniform_sphere", T.subset(table(good, over), views), T.subset_whole(w, views))
                + T.precheck_rows("C_T4_S2_uniform_sphere", T.subset(table(tempting, over), views), T.subset_whole(w, views)))

    assert T.pick_configuration(rows(train), 1.0).config == "C_T2_S2_uniform_sphere"
    assert T.pick_configuration(rows(train + heldout), 1.0).config == "C_T4_S2_uniform_sphere"  # the leak the flow avoids


def test_the_flow_sweeps_and_prechecks_training_views_only():
    """The sweep stage hands the tool the training views, and precheck reads only those."""
    import inspect

    assert "train, _ = _split(ctx)" in inspect.getsource(flow.sweep)
    assert "train, _ = _split(ctx)" in inspect.getsource(flow.precheck)


def test_rays_are_the_model_stage_unless_only_culling_clears():
    rays = row("C_T2_S2_uniform_sphere", "W_ray", -3.0)
    culls = row("C_T4_S2_uniform_sphere", "W_cull", 5.0)
    assert T.pick_configuration([rays, culls], 1.0) is culls      # culling clears, rays do not
    assert T.pick_configuration([row(net=2.0), culls], 1.0).workload == "W_ray"  # both clear: rays
    assert T.pick_configuration([rays, row("C_T4_S2_uniform_sphere", "W_cull", -1.0)], 1.0) is rays  # nothing clears: quick's fallback
    assert T.pick_configuration([rays, row("x", "W_cull", 9.0, flagged=True)], 1.0) is rays  # a flagged row never counts
    assert T.clears([rays, culls], 1.0) == [culls]


# -- tables on disk ------------------------------------------------------------------------------

def test_tables_read_back_by_view(tmp_path):
    name = "C_T1_S2_uniform_sphere"
    (tmp_path / f"{name}_cells.csv").write_text(
        "view,cell,depth,ray_cost,cull_cost\n" + "".join(f"{v},{c},{d},{v * 100 + c * 10 + d},{d}\n" for v in (9, 4) for c in (0, 1) for d in (0, 1)), encoding="utf-8")
    (tmp_path / f"{name}_views.csv").write_text(
        "view,overhead_ray,overhead_cull,ray_restarts,cull_restarts,duplicate_visible,union_missing,union_extra,hit_mismatches\n"
        "9,5,6,7,8,9,0,0,0\n4,1,2,3,4,5,0,0,0\n", encoding="utf-8")
    got = T.read_cells(tmp_path, name, [4, 9], 1)
    assert got.cost.shape == (2, 2, 2, 2)
    assert got.cost[0, 1, 1, 0] == 411.0 and got.cost[1, 0, 1, 0] == 901.0
    assert got.overhead.tolist() == [[1.0, 2.0], [5.0, 6.0]]
    with pytest.raises(T.TableMismatch):
        T.read_cells(tmp_path, name, [4], 1)
    (tmp_path / "whole.csv").write_text("view,depth,ray_cost,cull_cost,bvh_nodes,radius\n" + "".join(f"{v},{d},{v + d},1,3,{v * 2}\n" for v in (9, 4) for d in (0, 1)), encoding="utf-8")
    back = T.read_whole(tmp_path / "whole.csv", [4, 9], 1)
    assert back.cost[1, 1, 0] == 10.0 and back.radius.tolist() == [8.0, 18.0]


def test_picks_write_one_row_per_cell(tmp_path):
    path = tmp_path / "p.csv"
    assert T.write_picks(path, [3, 8], np.array([[0, 1], [2, 3]]), {"model_sha256": "abc"}) == 4
    assert path.read_text(encoding="utf-8").splitlines() == ["# model_sha256=abc", "3,0,0", "3,1,1", "8,0,2", "8,1,3"]


# -- the depth model ----------------------------------------------------------------------------

def test_cell_lanes_follow_the_layouts_cell_ids():
    lanes = TR.cell_lanes(2, 3)
    assert lanes.shape == (12, 3)
    # FrustumCellLayout::CellOf(tx=1, ty=0, s=2) = (0*2 + 1)*3 + 2 = 5
    assert lanes[5].tolist() == pytest.approx([0.75, 0.25, 5.0 / 6.0])
    assert T.cell_index(1, 0, 2, 2, 3) == 5


def test_depth_inputs_shape():
    camera = np.arange(24, dtype=np.float32).reshape(2, 12)
    inputs = TR.depth_inputs(camera, 2, 2)
    assert inputs.shape == (2, 8, 15)
    assert inputs[1, 3, :12].tolist() == camera[1].tolist()
    assert inputs[1, 3, 12:].tolist() == TR.cell_lanes(2, 2)[3].tolist()


def test_stop_targets_walk_down_to_the_measured_depth():
    target, walked = TR.stop_targets(np.array([0, 2, 3]), 3)
    assert target.tolist() == [[1, 0, 0], [0, 0, 1], [0, 0, 0]]
    assert walked.tolist() == [[True, False, False], [True, True, True], [True, True, True]]


def test_first_stop_reads_the_first_firing_level():
    stops = np.array([[0.9, 0.0, 0.0], [0.1, 0.5, 0.9], [0.1, 0.2, 0.3]])
    assert TR.first_stop(stops, 3).tolist() == [0, 1, 3]
    with pytest.raises(ValueError):
        TR.first_stop(np.array([[np.nan, 0.0, 0.0]]), 3)


torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")


def test_depth_graph_equals_the_torch_model(tmp_path):
    torch.manual_seed(3)
    model = TR.DepthStep().eval()
    path = TR.export_depth_graph(model, tmp_path / "d.onnx")
    import onnxruntime as ort

    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    hidden = np.linspace(-1.0, 1.0, 2 * TR.DEPTH_HIDDEN, dtype=np.float32).reshape(2, -1)
    cell = np.linspace(0.0, 1.0, 2 * TR.DEPTH_INPUT, dtype=np.float32).reshape(2, -1)
    out_h, out_s = session.run(["hidden_next", "stop"], {"hidden": hidden, "cell": cell})
    with torch.no_grad():
        h, s = model(torch.from_numpy(hidden), torch.from_numpy(cell))
    np.testing.assert_allclose(out_h, h.numpy(), atol=1e-5)
    np.testing.assert_allclose(out_s, s.numpy(), atol=1e-5)


def test_depth_rollout_uses_its_hidden_state(tmp_path):
    """The recursion is real: the graph's second step reads the first step's hidden output."""
    torch.manual_seed(3)
    model = TR.DepthStep().eval()
    with torch.no_grad():
        model.step.weight.zero_()
        model.step.weight[0, 0] = 1.0     # h'[0] = tanh(h[0] + bias)
        model.step.bias.zero_()
        model.step.bias[0] = 1.0
        model.stop.weight.zero_()
        model.stop.weight[0, 0] = 40.0    # stop when h[0] > 0.8
        model.stop.bias.zero_()
        model.stop.bias[0] = -32.0
    path = TR.export_depth_graph(model, tmp_path / "d.onnx")
    inputs = np.zeros((1, 2, TR.DEPTH_INPUT - 1), np.float32)
    # h goes 0 -> tanh(1) = 0.76 (no stop) -> tanh(1.76) = 0.94 (stop): level 1, both cells.
    assert TR.predict_depths(path, inputs, 3).tolist() == [[1, 1]]


def test_depth_training_learns_a_measured_pattern(tmp_path, monkeypatch):
    """Cells on one side of the screen want depth 0, the other depth 2: it has to tell them apart."""
    import onnx_provenance as prov

    monkeypatch.setattr(prov, "provenance_for_dataset", lambda *a, **k: {})
    monkeypatch.setattr(prov, "stamp_onnx", lambda *a, **k: None)
    inputs = TR.depth_inputs(np.zeros((1, 12), np.float32), 2, 2)
    cells = inputs[0]
    depth = (cells[:, 12] > 0.5).astype(np.int64) * 2
    info = TR.train_depth_model(cells, depth, levels=3, seed=5, epochs=400, out_dir=tmp_path, dataset=tmp_path / "unused")
    assert info["final_loss"] < info["first_loss"]
    assert TR.predict_depths(Path(info["onnx"]), inputs, 3)[0].tolist() == depth.tolist()


def test_depth_training_refuses_no_cells(tmp_path):
    with pytest.raises(ValueError, match="nothing to train on"):
        TR.train_depth_model(np.zeros((0, 15), np.float32), np.zeros(0, np.int64), levels=3, seed=1, epochs=1, out_dir=tmp_path, dataset=tmp_path / "x")


def test_plane_batch_marks_labels_and_parents():
    records = np.zeros(4, TR.NODE_RECORD)
    records["view"] = 2
    records["slot"] = [0, 1, 2, 3]
    records["depth"] = [0, 1, 1, 2]
    batch = TR.plane_batch({2: records}, [[2, 0, 0, 1.0, 0.25, 0.0, 0.0], [2, 1, 0, 2.0, 0.75, 0.0, 0.0]], 2)
    assert batch.parent.tolist() == [-1, 0, 0, 1]
    assert batch.has_split.tolist() == [True, True, False, False]
    assert batch.axis.tolist() == [1, 2, 0, 0]
    assert batch.leaf.tolist() == [0.0, 0.0, 1.0, 1.0]


def test_rollout_stops_at_the_leaf_head_and_clamps_t():
    class Step:
        def run(self, records):
            n = len(records)
            logits = np.tile(np.array([0.0, 1.0, 0.0], np.float32), (n, 1))
            leaf = np.array([1.0 if int(r["slot"]) == 2 else 0.0 for r in records], np.float32)
            return logits, np.full(n, 1.5, np.float32), leaf

    def walk(rows, views, tag):
        slots = {0}
        for r in rows:
            slots |= {2 * int(r[1]) + 1, 2 * int(r[1]) + 2}
        records = np.zeros(len(slots), TR.NODE_RECORD)
        records["slot"] = sorted(slots)
        records["depth"] = [0 if s == 0 else (1 if s < 3 else 2) for s in sorted(slots)]
        return {views[0]: records}

    rows = TR.predict_planes([4], Step(), 2, walk, "t")
    assert [(int(r[0]), int(r[1])) for r in rows] == [(4, 0), (4, 1)]  # node 2 stopped
    assert all(r[3] == 1.0 and r[4] == 1.0 for r in rows)              # argmax, clamped t


def test_gain_row_reports_sah_without_gating_it():
    scored = {1: {"net_ray": 90.0, "gross_ray": 80.0, "whole_ray": 100.0, "sah_ray": 200.0, "pick_bvh_nodes": 9.0, "whole_bvh_nodes": 10.0,
                  "stored_bvh_nodes": 20.0, "refused": 0.0}}
    got = flow.gain_row("7", scored, scored, "W_ray")
    assert got["unit"] == "seed 7"
    assert got["net_gain_pct"] == pytest.approx(10.0) and got["gross_gain_pct"] == pytest.approx(20.0)
    assert got["arm_vs_sah_pct"] == pytest.approx(55.0) and got["whole_vs_sah_pct"] == pytest.approx(50.0)
    assert got["pick_nodes_ratio"] == pytest.approx(0.9) and got["stored_nodes_ratio"] == pytest.approx(2.0)
