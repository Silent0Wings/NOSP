"""
Unit tests for idea 38's flow logic (plan Stage 3 Item 1): arm definitions, family one-hot
order, that A1 never emits a node outside the selected family, plus the rollout rules, the
gate declaration and the pre-check arithmetic. Graphs here are real exports of untrained
models: the tests check wiring and numbers never leave them. No C++ binary.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import family_arms as A  # noqa: E402
import family_selector as FS  # noqa: E402
import run_flow as flow  # noqa: E402
import train_family_recursive as TR  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

CFG = A.load_config()
IDS = CFG.family_ids


# -- arms and families ----------------------------------------------------------------

def test_arm_definitions():
    assert [a.name for a in CFG.arms] == ["A0_axis", "A1_select_recurse", "A2_family_feature"]
    assert CFG.arm("A0_axis").families == ("axis",)
    assert CFG.arm("A1_select_recurse").families == ("axis", "camera_frame", "pca", "view_depth")
    assert CFG.arm("A2_family_feature").families == CFG.arm("A1_select_recurse").families


def test_free_oriented_is_not_in_v1():
    assert "free_oriented" not in CFG.families  # plan 1.2: it needs a 21-way normal head


def test_family_ids_are_the_engine_registry():
    assert IDS == {"axis": 0, "view_depth": 1, "camera_frame": 2, "pca": 4}  # SplitFamily.hpp kFamilyId*


def test_config_refuses_an_unknown_family(tmp_path):
    bad = tmp_path / "families.json"
    bad.write_text('{"families": ["axis", "free_oriented"], "family_ids": {}, "arms": [], "split": {"seed": 1},'
                   '"gate_max_ratio": 0.98, "precheck_min_gain_pct": 2.0}', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown families"):
        A.load_config(bad)


def test_family_one_hot_order():
    got = np.stack([A.family_one_hot(f, CFG.families) for f in CFG.families])
    assert np.array_equal(got, np.eye(4, dtype=np.float32))
    assert got.dtype == np.float32
    # Configured order, not registry order: view_depth (id 1) is the last lane.
    assert A.family_one_hot("view_depth", CFG.families).tolist() == [0.0, 0.0, 0.0, 1.0]
    with pytest.raises(ValueError):
        A.family_one_hot("free_oriented", CFG.families)


def test_params_layout_per_family():
    assert A.params_of("axis", 2, 0.25) == (2.0, 0.25, 0.0, 0.0)
    assert A.params_of("camera_frame", 1, 0.25) == (1.0, 0.25, 0.0, 0.0)
    assert A.params_of("pca", 0, 0.25) == (0.0, 0.25, 0.0, 0.0)
    assert A.params_of("view_depth", 2, 0.25) == (0.25, 0.0, 0.0, 0.0)  # t only, the index is ignored


# -- the node decision ----------------------------------------------------------------

def test_decide_node_reads_the_heads_like_step_level():
    logits = np.array([0.1, 0.9, 0.2], np.float32)
    node = TR.decide_node(logits, 0.3, 0.49, "pca", IDS, 5)
    assert node.node == 5 and node.family_id == 4
    assert node.params == (1.0, pytest.approx(0.3), 0.0, 0.0)
    assert TR.decide_node(logits, 0.3, 0.5, "pca", IDS, 5) is None  # leaf >= 0.5 stops the node
    assert TR.decide_node(logits, 1.5, 0.0, "axis", IDS, 0).params[1] == 1.0  # t clamps to [0, 1]
    assert TR.decide_node(logits, -0.5, 0.0, "axis", IDS, 0).params[1] == 0.0
    tied = np.array([0.5, 0.5, 0.1], np.float32)
    assert TR.decide_node(tied, 0.5, 0.0, "axis", IDS, 0).params[0] == 0.0  # ties keep the lowest index
    with pytest.raises(ValueError, match="non-finite"):
        TR.decide_node(np.array([np.nan, 0.0, 0.0], np.float32), 0.5, 0.0, "axis", IDS, 0)


# -- the rollout: real graphs, scripted geometry ---------------------------------------

def _graph(tmp_path: Path, seed: int, extra: int = 0, name: str = "m.onnx") -> Path:
    import torch

    torch.manual_seed(seed)
    return TR.export_step_graph(TR.build_step_model(extra), tmp_path / name, extra)


def _record(view, slot, parent, depth, refused=0):
    rec = np.zeros(1, A.NODE_RECORD)
    rec["view"], rec["slot"], rec["parentRow"], rec["depth"], rec["refused"] = view, slot, parent, depth, refused
    rec["features"] = 0.1 * (slot + 1)
    rec["camera"] = 0.2
    return rec


class ScriptedWalk:
    """Builds the walk's records from the rows it is given, with no geometry: every split
    creates its two children, except in slots listed as refused."""

    def __init__(self, refused=()):
        self.refused = set(refused)
        self.calls = []

    def __call__(self, rows, view_ids, tag):
        self.calls.append((tag, [list(r) for r in rows]))
        out = {}
        for view in view_ids:
            present = {int(r[1]) for r in rows if int(r[0]) == view}
            recs, row_of = [_record(view, 0, -1, 0, int(0 in self.refused))], {0: 0}
            queue = [0]
            while queue:
                slot = queue.pop(0)
                if slot in present and slot not in self.refused:
                    for child in (2 * slot + 1, 2 * slot + 2):
                        row_of[child] = len(recs)
                        depth = int(recs[row_of[slot]]["depth"][0]) + 1
                        recs.append(_record(view, child, row_of[slot], depth, int(child in self.refused)))
                        queue.append(child)
            out[view] = np.concatenate(recs)
        return out


class FixedSession:
    """A stand-in step graph with scripted heads, for the rollout's control flow only."""

    def __init__(self, leaf_slots=()):
        self.leaf_slots = set(leaf_slots)

    def run(self, records, one_hot):
        batch = 15
        logits = np.tile(np.array([0.0, 1.0, 0.0], np.float32), (batch, 1))
        t = np.full(batch, 0.4, np.float32)
        leaf = np.zeros(batch, np.float32)
        for i, rec in enumerate(records):
            if int(rec["slot"]) in self.leaf_slots:
                leaf[i] = 1.0
        return logits, t, leaf


def test_rollout_grows_level_by_level_and_stops_at_levels():
    walk = ScriptedWalk()
    trees = TR.predict_trees([3], lambda _: TR.StepChoice("pca", FixedSession()), 3, walk, IDS, "t")
    assert [n.node for n in trees[3]] == [0, 1, 2, 3, 4, 5, 6]  # a full depth-3 tree, no deeper
    assert [len(rows) for _, rows in walk.calls] == [0, 1, 3]   # each level sees the splits above it


def test_rollout_honours_predicted_leaves_and_refused_splits():
    # A leaf at slot 1: nothing below it. A refused split at slot 2: no children to decide.
    trees = TR.predict_trees([0], lambda _: TR.StepChoice("axis", FixedSession(leaf_slots={1})), 3,
                             ScriptedWalk(refused={2}), IDS, "t")
    assert [n.node for n in trees[0]] == [0, 2]


def test_rollout_root_leaf_gets_the_no_split_row():
    trees = TR.predict_trees([9], lambda _: TR.StepChoice("view_depth", FixedSession(leaf_slots={0})), 3,
                             ScriptedWalk(), IDS, "t")
    assert trees[9] == []
    rows = TR.trees_to_rows(trees)
    assert rows == [[9, 0, 0, -1.0, 0.0, 0.0, 0.0]]
    assert A.is_no_split(rows[0])
    A.assert_rows_in_family(rows, {9: "view_depth"}, IDS)  # the sentinel is not a split of another family


def test_a1_never_emits_a_node_outside_the_selected_family(tmp_path):
    family_of_view = dict(zip(range(8), ["axis", "camera_frame", "pca", "view_depth"] * 2))
    per_family = {f: TR.StepChoice(f, TR.StepSession(_graph(tmp_path, i, name=f"{f}.onnx")))
                  for i, f in enumerate(CFG.families)}
    trees = TR.predict_trees(list(family_of_view), lambda v: per_family[family_of_view[v]], 3, ScriptedWalk(), IDS, "a1")
    rows = TR.trees_to_rows(trees)
    assert any(not A.is_no_split(r) for r in rows)
    A.assert_rows_in_family(rows, family_of_view, IDS)
    for row in rows:
        if not A.is_no_split(row):
            assert row[2] == IDS[family_of_view[int(row[0])]]


def test_family_check_refuses_a_foreign_node():
    with pytest.raises(A.LabelMismatch, match="the view's family is pca"):
        A.assert_rows_in_family([[1, 0, 0, 2.0, 0.5, 0.0, 0.0]], {1: "pca"}, IDS)


def test_a2_graph_takes_the_family_lanes_and_matches_torch(tmp_path):
    import torch

    from nosp_train.models_recursive import batched_recursive_forward

    torch.manual_seed(5)
    model = TR.build_step_model(4)
    model.eval()
    path = TR.export_step_graph(model, tmp_path / "a2.onnx", 4)
    session = TR.StepSession(path)
    assert session.camera_width == 16 and session.batch == 15

    records = np.concatenate([_record(0, 0, -1, 0), _record(0, 1, 0, 1), _record(0, 2, 0, 1)])
    one_hot = A.family_one_hot("pca", CFG.families)
    logits, t, leaf = session.run(records, one_hot)

    # The graph equals the module it was exported from, on the tree's own rows.
    features = torch.zeros(15, 24)
    features[:3] = torch.from_numpy(records["features"].astype(np.float32))
    camera = torch.from_numpy(np.concatenate([records["camera"][0].astype(np.float32), one_hot]))
    parents = torch.full((15,), -1, dtype=torch.int64)
    parents[:3] = torch.from_numpy(records["parentRow"].astype(np.int64))
    with torch.no_grad():
        want = batched_recursive_forward(model, features, camera.repeat(15, 1), parents, levels=4)
    assert np.allclose(logits, want[0].numpy(), atol=1e-5)
    assert np.allclose(t, want[1].numpy().reshape(-1), atol=1e-5)
    assert np.allclose(leaf, want[2].numpy().reshape(-1), atol=1e-5)

    # The family reaches the prediction.
    other = session.run(records, A.family_one_hot("axis", CFG.families))
    assert not np.allclose(logits, other[0], atol=1e-6)
    with pytest.raises(ValueError, match="camera lanes"):
        session.run(records, None)


def test_a1_graph_is_idea_09s_contract(tmp_path):
    session = TR.StepSession(_graph(tmp_path, 1))
    assert session.camera_width == 12 and session.batch == 15
    with pytest.raises(ValueError, match="static batch"):
        session.run(np.concatenate([_record(0, i, -1, 0) for i in range(16)]), None)


# -- training batches -----------------------------------------------------------------

def _walked_tree():
    walk = ScriptedWalk()
    rows = [[0, 0, 4, 2.0, 0.3, 0.0, 0.0], [1, 0, 4, 1.0, 0.7, 0.0, 0.0], [1, 1, 4, 0.0, 0.2, 0.0, 0.0]]
    return walk(rows, [0, 1], "b"), rows


def test_label_batch_joins_rows_and_offsets_parents():
    walked, rows = _walked_tree()
    batch = TR.label_batch(walked, rows, "pca")
    assert batch.parent.tolist() == [-1, 0, 0, -1, 3, 3, 4, 4]  # view 1's rows start at offset 3
    assert batch.internal.tolist() == [True, False, False, True, True, False, False, False]
    assert batch.index[batch.internal].tolist() == [2, 1, 0]
    assert batch.t[batch.internal].tolist() == pytest.approx([0.3, 0.7, 0.2])
    assert batch.is_leaf.tolist() == [0, 1, 1, 0, 0, 1, 1, 1]


def test_label_batch_view_depth_reads_t_from_p0():
    walked = ScriptedWalk()([[0, 0, 1, 0.6, 0.0, 0.0, 0.0]], [0], "b")
    batch = TR.label_batch(walked, [[0, 0, 1, 0.6, 0.0, 0.0, 0.0]], "view_depth")
    assert batch.index[0] == 0 and batch.t[0] == pytest.approx(0.6)


def test_merge_batches_offsets_parents_and_appends_the_one_hot():
    walked, rows = _walked_tree()
    one = TR.label_batch(walked, rows, "pca", A.family_one_hot("pca", CFG.families))
    assert one.camera.shape == (8, 16)
    assert one.camera[0, 12:].tolist() == [0.0, 0.0, 1.0, 0.0]
    merged = TR.merge_batches([one, one])
    assert merged.parent[:8].tolist() == one.parent.tolist()
    assert merged.parent[8:].tolist() == [-1, 8, 8, -1, 11, 11, 12, 12]


def test_training_lowers_the_loss_and_writes_a_bound_graph(tmp_path):
    walked, rows = _walked_tree()
    batch = TR.label_batch(walked, rows, "pca")
    dataset = tmp_path / "fake.nospds"
    dataset.write_bytes(b"not read for its content")
    info = TR.train_step_model(batch, seed=3, epochs=30, out_dir=tmp_path / "m", dataset=dataset)
    assert info["final_loss"] < info["first_loss"]
    assert Path(info["onnx"]).is_file()
    again = TR.train_step_model(batch, seed=3, epochs=30, out_dir=tmp_path / "n", dataset=dataset)
    assert again["final_loss"] == info["final_loss"]  # the same seed trains the same model


# -- split, selector, records ---------------------------------------------------------

def test_split_is_the_controls():
    from train_recursive_predictor import SPLIT_SEED, split_views

    assert CFG.split_seed == SPLIT_SEED
    for n, holdout in ((240, 60), (24, 6)):
        assert tuple(A.split_views(n, holdout, CFG.split_seed)) == tuple(split_views(n, holdout))
    with pytest.raises(ValueError):
        A.split_views(1, 1, CFG.split_seed)


def _pose_records(count):
    from nosp_schema import DATASET_RECORD_DTYPE

    records = np.zeros(count, DATASET_RECORD_DTYPE)
    angle = np.linspace(0.0, 6.0, count)
    records["pose"]["posX"], records["pose"]["posZ"] = 3.0 * np.cos(angle), 3.0 * np.sin(angle)
    records["pose"]["rotW"] = 1.0
    records["pose"]["fov"] = 45.0
    return records


def test_selector_trains_exports_and_selects(tmp_path):
    records = _pose_records(12)
    labels = {v: ("axis" if v < 6 else "pca") for v in range(10)}
    dataset = tmp_path / "fake.nospds"
    dataset.write_bytes(b"not read for its content")
    info = FS.train_selector(records, labels, CFG.families, seed=1, epochs=60, out_dir=tmp_path / "s", dataset=dataset)
    poses = FS.encode_poses(records, Path(info["stats"]))
    assert poses.shape == (12, 10)
    chosen = FS.select_families(poses, Path(info["onnx"]))
    assert len(chosen) == 12 and all(0 <= c < 4 for c in chosen)
    assert FS.select_family(poses[3], Path(info["onnx"])) == chosen[3]
    assert info["train_accuracy"] > 0.5


def test_node_records_reject_a_foreign_file(tmp_path):
    bad = tmp_path / "n.bin"
    bad.write_bytes(b"NOTX38NN" + bytes(16))
    with pytest.raises(A.LabelMismatch, match="not an x38_family_tree"):
        A.read_node_records(bad)
    wrong_size = tmp_path / "w.bin"
    wrong_size.write_bytes(A.NODE_MAGIC + np.array([1, 176], "<u4").tobytes() + np.array([2], "<u8").tobytes())
    with pytest.raises(A.LabelMismatch, match="do not hold 2 records"):
        A.read_node_records(wrong_size)


def test_walk_check_catches_a_changed_count():
    recs = np.concatenate([_record(0, 0, -1, 0)])
    recs["triCount"], recs["rayCount"] = 10, 20
    A.assert_walk_matches_labels({0: recs}, {(0, 0): (10, 20, 1)})
    with pytest.raises(A.LabelMismatch, match="triangles"):
        A.assert_walk_matches_labels({0: recs}, {(0, 0): (11, 20, 1)})
    with pytest.raises(A.LabelMismatch, match="the label trees hold"):
        A.assert_walk_matches_labels({0: recs}, {(0, 0): (10, 20, 1), (0, 1): (5, 5, 1)})
    with pytest.raises(A.LabelMismatch, match="not in the label tree"):
        A.assert_walk_matches_labels({0: recs}, {(0, 1): (10, 20, 1)})


# -- gate and pre-check ---------------------------------------------------------------

def test_gate_is_declared_as_the_plan_wrote_it():
    assert flow.GATE == ("for every seed: pooled A1 (select then recurse) cost / pooled A0 (axis-only recursive) "
                         "cost on the held-out views <= 0.98")
    assert str(CFG.gate_max_ratio) in flow.GATE
    assert CFG.gate_max_ratio == 0.98 and CFG.precheck_min_gain_pct == 2.0
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3
    assert spec.model_scored and spec.baseline_nested
    assert spec_consistency_errors(spec.to_dict(), flow.GATE) == []


def test_gate_decides_at_the_threshold_on_every_seed():
    def verdict(*ratios):
        rows = [{"unit": f"seed {i}", "ratio_vs_axis_recursive": r} for i, r in enumerate(ratios)]
        return flow.GATE_SPEC.evaluate(rows).verdict

    assert verdict(0.98, 0.97, 0.5) == "PASS"
    assert verdict(0.98, 0.9801, 0.5) == "FAIL"  # one seed is enough
    assert verdict(0.9, 0.9) == "FAIL"           # 2 of the 3 seeds required
    assert verdict(0.9, 0.9, float("nan")) == "FAIL"


def test_precheck_gain_is_pooled_on_the_given_views():
    costs = {"axis": {0: 100.0, 1: 100.0, 2: 1000.0}, "pca": {0: 50.0, 1: 150.0, 2: 1.0}}
    assert A.oracle_gain_pct(costs, ("axis", "pca"), [0, 1]) == pytest.approx(25.0)  # (200 - 150) / 200
    assert A.best_family_per_view(costs, ("axis", "pca")) == {0: "pca", 1: "axis", 2: "pca"}
    tie = {"axis": {0: 5.0}, "pca": {0: 5.0}}
    assert A.best_family_per_view(tie, ("axis", "pca")) == {0: "axis"}  # a tie takes the earlier family


def test_eval_report_with_a_non_finite_eta_still_parses():
    text = '{\n  "mode": "tree",\n  "meanEta": nan,\n  "p10Eta": -inf,\n  "degenerateCount": 2,\n  "name": "nano"\n}\n'
    report = A.parse_eval_json(text)
    assert report["meanEta"] is None and report["p10Eta"] is None
    assert report["degenerateCount"] == 2 and report["name"] == "nano"


def test_pooled_ratio_needs_the_same_views():
    assert A.pooled_ratio({0: 1.0, 1: 3.0}, {0: 2.0, 1: 2.0}) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="same views"):
        A.pooled_ratio({0: 1.0}, {1: 1.0})
    with pytest.raises(ValueError):
        A.pooled_ratio({}, {})
