"""
Idea 116: the gate, the config, the regions (tree cut and descent), the scenes, the overlaps, the network, the ablation, the
threshold, the network guard and the CSV checks. No binaries are run; the flow module is read as text.
Run: python -m unittest discover playground/116_broadphase_pair_pruning/tests
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import broadphase_pair_pruning_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_broadphase_pair_pruning.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CFG = json.loads((IDEA / "configs" / "broadphase_pair_pruning.json").read_text(encoding="utf-8"))


def hand_tree():
    """Root 0 splits on x at 5.0 (x <= 5.0 goes left) to the leaves 1 (region 0) and 2 (region 1). Returns the arrays of
    region_ids and write_regions: left, right, region, axis, split, box_min, box_max."""
    left = np.array([1, -1, -1])
    right = np.array([2, -1, -1])
    region = np.array([-1, 0, 1])
    axis = np.array([0, -1, -1])
    split = np.array([5.0, 0.0, 0.0])
    box_min = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [5.0, 0.0, 0.0]])
    box_max = np.array([[10.0, 1.0, 1.0], [5.0, 1.0, 1.0], [10.0, 1.0, 1.0]])
    return left, right, region, axis, split, box_min, box_max


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_sap", "ci_upper_vs_sap"})

    def test_gate_names_the_confirm_scenes(self):
        self.assertIn("20261119", Q.GATE)
        self.assertIn("REDESIGNED", PLAN.read_text(encoding="utf-8"))

    def test_declared_by_the_owner(self):
        self.assertTrue(Q.DECLARED.startswith("DECLARED 2026-11-13 by the owner (round 51, item 1"))
        self.assertNotIn("PROPOSED", Q.DECLARED)
        self.assertNotIn("PROPOSED", PLAN.read_text(encoding="utf-8").split("## 3.")[0])

    def test_correctness_reported_only(self):
        self.assertIn("Missed overlapping pairs (correctness) are reported only", Q.GATE)


class TestRegions(unittest.TestCase):
    def test_kd_partition_tiles_the_root_and_descent_finds_the_leaf(self):
        rng = np.random.default_rng(3)
        lo, hi = np.zeros(3), np.array([2.0, 1.0, 1.0])
        pts = rng.uniform(lo, hi, size=(400, 3))
        part = Q.kd_partition(pts, lo, hi, 3)  # 8 leaves
        rmin, rmax = Q.region_boxes(part["region"], part["box_min"], part["box_max"])
        self.assertEqual(rmin.shape[0], 8)
        self.assertAlmostEqual(float(np.prod(rmax - rmin, axis=1).sum()), float(np.prod(hi - lo)), places=9)
        reg = Q.region_ids(pts, part["left"], part["right"], part["region"], part["axis"], part["split"])
        self.assertTrue(np.all((pts >= rmin[reg] - 1e-9) & (pts <= rmax[reg] + 1e-9)))
        # every leaf holds about the same share of the training points (median splits)
        counts = np.bincount(reg, minlength=8)
        self.assertLessEqual(int(counts.max() - counts.min()), 8)

    def test_kd_partition_rejects_points_outside_the_root(self):
        with self.assertRaises(ValueError):
            Q.kd_partition(np.array([[5.0, 0.0, 0.0]]), np.zeros(3), np.ones(3), 2)

    def test_region_ids_plane_tests_and_split_ties(self):
        left, right, region, axis, split, _, _ = hand_tree()
        centres = np.array([[0.5, 0.5, 0.5], [10.5, 0.5, 0.5], [5.0, 0.5, 0.5], [5.5, 0.5, 0.5]])
        # 5.0 is on the split and goes left (region 0); 5.5 is right of it (region 1)
        np.testing.assert_array_equal(Q.region_ids(centres, left, right, region, axis, split), [0, 1, 0, 1])

    def test_region_ids_rejects_inner_node_without_children(self):
        left, right, region, axis, split, _, _ = hand_tree()
        left = left.copy()
        left[0] = -1
        with self.assertRaises(ValueError):
            Q.region_ids(np.zeros((1, 3)), left, right, region, axis, split)

    def test_region_boxes_in_region_order(self):
        left, right, region, axis, split, lo, hi = hand_tree()
        rmin, rmax = Q.region_boxes(region, lo, hi)
        np.testing.assert_array_equal(rmin, [[0.0, 0.0, 0.0], [5.0, 0.0, 0.0]])
        np.testing.assert_array_equal(rmax, [[5.0, 1.0, 1.0], [10.0, 1.0, 1.0]])

    def test_regions_file_round_trip(self):
        left, right, region, axis, split, lo, hi = hand_tree()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "regions.bin"
            Q.write_regions(path, left, right, region, axis, split, lo, hi)
            back = Q.read_regions(path)
            head = np.fromfile(path, "<i4", 2)
        self.assertEqual(head.tolist(), [2, 3])
        self.assertEqual(back["count"], 2)
        np.testing.assert_array_equal(back["region"], region)
        np.testing.assert_array_equal(back["axis"], axis)
        np.testing.assert_allclose(back["split"], split)
        np.testing.assert_array_equal(back["box_max"], hi)

    def test_overlap_pairs_closed_boxes(self):
        boxes = np.array([[0, 0, 0, 1, 1, 1], [1, 0, 0, 2, 1, 1], [5, 5, 5, 6, 6, 6]], np.float32)
        np.testing.assert_array_equal(Q.overlap_pairs(boxes), [[0, 1]])

    def test_region_labels_hand_case(self):
        region = np.array([[0, 1], [1, 1]])
        pairs = [np.array([[0, 1]]), np.zeros((0, 2), np.int64)]
        np.testing.assert_array_equal(Q.region_labels(region, pairs, 2), [[1, 1], [0, 0]])

    def test_region_features_shape(self):
        region = np.zeros((3, 2), np.int64)
        centres = np.zeros((3, 2, 3))
        feats = Q.region_features(region, centres, np.array([1.0, 2.0]), np.zeros((3, 2)))
        self.assertEqual(feats.shape, (3, 2, len(Q.FEATURES)))
        self.assertTrue(np.isfinite(feats).all())

    def test_region_features_frame0_has_no_own_counts_or_labels(self):
        # frame 0 has no earlier frame: its count, speed and label features are zeros, never its own (no leak of frame t)
        region = np.array([[0, 0, 0], [0, 0, 0], [0, 0, 0]], np.int64)
        centres = np.zeros((3, 3, 3))
        labels = np.array([[1.0], [0.0], [1.0]])
        feats = Q.region_features(region, centres, np.array([1.0]), labels)
        np.testing.assert_array_equal(feats[0, 0, :4], [0.0, 0.0, 0.0, 0.0])
        self.assertEqual(feats[0, 0, 5], 0.0)
        # frame 1 sees frame 0's three bodies in its t-1 count, nothing at t-2, and frame 0's label as its t-1 label
        self.assertAlmostEqual(feats[1, 0, 0], np.log1p(3.0))
        self.assertEqual(feats[1, 0, 1], 0.0)
        self.assertEqual(feats[1, 0, 5], 1.0)
        self.assertEqual(feats[2, 0, 6], 1.0)  # frame 2: t-2 is frame 0

    def test_region_features_labels_are_lagged_not_current(self):
        rng = np.random.default_rng(5)
        region = rng.integers(0, 4, size=(10, 6))
        centres = rng.uniform(size=(10, 6, 3))
        labels = rng.integers(0, 2, size=(10, 4)).astype(float)
        feats = Q.region_features(region, centres, np.ones(4), labels)
        np.testing.assert_array_equal(feats[5:, :, 5], labels[4:9])
        np.testing.assert_array_equal(feats[5:, :, 6], labels[3:8])


class TestScenes(unittest.TestCase):
    def test_split_motion_is_deterministic_and_bounded(self):
        a = Q.split_motion("test", 2, [0, 0, 0], [10, 10, 10], 7, 5, 0.2, 0.1)
        b = Q.split_motion("test", 2, [0, 0, 0], [10, 10, 10], 7, 5, 0.2, 0.1)
        self.assertEqual(a.shape, (5, 7, 6))
        self.assertEqual(a.dtype, np.float32)
        np.testing.assert_array_equal(a, b)
        centres = Q.body_centres(a)
        self.assertTrue((centres >= -1e-4).all() and (centres <= 10.0 + 1e-4).all())
        self.assertTrue((a[..., :3] <= a[..., 3:]).all())

    def test_splits_differ(self):
        a = Q.split_motion("train", 0, [0, 0, 0], [10, 10, 10], 4, 3, 0.2, 0.1)
        b = Q.split_motion("test", 0, [0, 0, 0], [10, 10, 10], 4, 3, 0.2, 0.1)
        self.assertFalse(np.array_equal(a, b))

    def test_split_motion_rejects_small_box(self):
        with self.assertRaises(ValueError):
            Q.split_motion("test", 0, [0, 0, 0], [0.1, 10, 10], 4, 3, 0.2, 0.1)


class TestNetworkAndThreshold(unittest.TestCase):
    def test_logistic_separates_a_hand_case(self):
        x = np.array([[0.0], [0.0], [1.0], [1.0]])
        y = np.array([0, 0, 1, 1])
        model = Q.fit_logistic(x, y, seed=1, epochs=300)
        p = Q.predict(model, np.array([[0.0], [1.0]]))
        self.assertLess(p[0], 0.5)
        self.assertGreater(p[1], 0.5)

    def test_distance_rule_uses_the_overlapping_pair(self):
        # frame 0: two overlapping bodies (centres 0.5 and 1.0, midpoint 0.75) and one far body; frame 1 reuses frame 0
        scene = np.zeros((2, 3, 6), np.float32)
        scene[:, 0] = [0, 0, 0, 1, 1, 1]
        scene[:, 1] = [0.5, 0.5, 0.5, 1.5, 1.5, 1.5]
        scene[:, 2] = [9, 9, 9, 9.1, 9.1, 9.1]
        lo, hi = np.array([[2.0, 0.0, 0.0]]), np.array([[3.0, 1.0, 1.0]])
        d = 2.0 - 0.75  # the region is 1.25 away from the midpoint
        np.testing.assert_allclose(Q.distance_probs(scene, lo, hi), [[1.0 / (1.0 + d)], [1.0 / (1.0 + d)]])

    def test_distance_rule_scores_zero_without_a_pair(self):
        scene = np.zeros((2, 2, 6), np.float32)
        scene[:, 0] = [0, 0, 0, 0.1, 0.1, 0.1]
        scene[:, 1] = [5, 5, 5, 5.1, 5.1, 5.1]
        lo, hi = np.array([[0.0, 0.0, 0.0]]), np.array([[1.0, 1.0, 1.0]])
        np.testing.assert_array_equal(Q.distance_probs(scene, lo, hi), [[0.0], [0.0]])

    def test_choose_tau_hand_case(self):
        probs = np.array([[0.9, 0.2], [0.1, 0.8]], np.float32)
        body_region = np.array([[0, 1], [0, 0]], np.int64)
        # one overlapping pair, in frame 0, between a body in region 0 and one in region 1
        tau = Q.choose_tau(probs, body_region, np.array([0]), np.array([0]), np.array([1]), budget=0.0)
        self.assertAlmostEqual(tau, 0.2, places=6)

    def test_choose_tau_needs_a_pair(self):
        with self.assertRaises(ValueError):
            Q.choose_tau(np.ones((1, 1), np.float32), np.zeros((1, 2), np.int64), np.zeros(0, np.int64),
                         np.zeros(0, np.int64), np.zeros(0, np.int64), 0.001)

    def test_guard_passes_a_useful_network(self):
        self.assertEqual(Q.network_reasons(const_regions=2, regions=10, kept_share=0.4, candidate_ratio=0.5,
                                           keep_max=0.98, keep_min=0.02), [])

    def test_guard_reports_each_degenerate_case(self):
        base = dict(regions=10, keep_max=0.98, keep_min=0.02)
        same = Q.network_reasons(const_regions=10, kept_share=0.4, candidate_ratio=0.5, **base)
        keeps = Q.network_reasons(const_regions=0, kept_share=0.99, candidate_ratio=0.9, **base)
        drops = Q.network_reasons(const_regions=0, kept_share=0.0, candidate_ratio=0.0, **base)
        nothing = Q.network_reasons(const_regions=0, kept_share=0.5, candidate_ratio=1.0, **base)
        self.assertEqual(len(same), 1)
        self.assertEqual(len(keeps), 1)
        self.assertEqual(len(drops), 1)
        self.assertEqual(len(nothing), 1)
        self.assertIn("same on every test view", same[0])
        self.assertIn("baseline", nothing[0])


class TestFiles(unittest.TestCase):
    def test_round_trip_of_the_binary_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Q.write_bodies(root / "b.bin", np.zeros((1, 2, 3, 6)))
            head = np.fromfile(root / "b.bin", "<i4", 3)
            self.assertEqual(head.tolist(), [1, 2, 3])
            Q.write_probs(root / "p.bin", np.zeros((1, 2, 4)))
            self.assertEqual(np.fromfile(root / "p.bin", "<i4", 3).tolist(), [1, 2, 4])

    def test_read_rows_and_checks(self):
        header = ["# tool=x", "# host_cpu=cpu", "# order_seed=1", "# warmup=0", "# repeats=1", "# scenes=1",
                  "# frames=1", "# bodies=2", "# regions=1"]
        cols = "scene,frame,arm,candidates,reported_pairs,true_pairs,kept_bodies,cpu_ns_median,cpu_ns_min"
        body = ["0,0,sap,1,1,1,2,100.000,90.000", "0,0,sap_b,1,1,1,2,101.000,91.000"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run_broadphase.csv"
            path.write_text("\n".join(header + [cols] + body) + "\n", encoding="utf-8")
            head, rows = Q.read_rows(path)
        self.assertEqual(head["host_cpu"], "cpu")
        self.assertEqual(Q.header_problems(head, order_seed=1, warmup=0, repeats=1, scenes=1, frames=1, bodies=2,
                                           regions=1), [])
        self.assertEqual(Q.header_problems(head, order_seed=2, warmup=0, repeats=1, scenes=1, frames=1, bodies=2,
                                           regions=1), ["order_seed is '1', expected 2"])
        Q.check_rows(rows, 1, 1, ["sap", "sap_b"])
        with self.assertRaises(ValueError):
            Q.check_rows(rows, 1, 1, ["sap", "sap_b", "learned_seed1"])
        np.testing.assert_allclose(Q.column_sums(rows, "sap", "cpu_ns_median", 1), [100.0])


REAL_GROUPS = REPO / "playground" / "_output" / "95_occlusion_mesh_size_tiers" / "full" / "07_prepare"


def _x_candidates(boxes, keep):
    """Candidate pairs of the sweep on the kept bodies: x-interval overlaps counted in sorted order (the tool's count)."""
    b = boxes[keep]
    if b.shape[0] < 2:
        return 0
    lo = np.sort(b[:, 0])
    hi = b[np.argsort(b[:, 0]), 3]
    return int((np.searchsorted(lo, hi, side="right") - np.arange(1, lo.size + 1)).sum())


class TestRealMeshes(unittest.TestCase):
    """The auditor's probes (probe116_reaudit3 and probe116_lag) as tests on two real meshes: the bounds of the mesh's group
    centroids, the k-d regions of the training scenes, the oracle's kept share, and the learned arm's sweep ratio at the
    loosest budget of the ladder, with the lagged-label features. Skipped when idea 95's prepare outputs are absent."""

    MESHES = ["T100k_1", "T250k_1"]

    def _setup(self, mesh):
        import csv
        with open(REAL_GROUPS / mesh / "groups.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
        lo, hi = centroid.min(axis=0), centroid.max(axis=0)
        diagonal = float(np.linalg.norm(hi - lo))
        half, speed = CFG["half_frac"] * diagonal, CFG["speed_frac"] * diagonal

        def scenes(split):
            return np.stack([Q.split_motion(split, s, lo, hi, CFG["bodies"], CFG["frames"][split], half, speed,
                                            CFG["spring"], CFG["damping"], CFG["rest_pairs"], CFG["rest_speed"])
                             for s in range(CFG["scenes"][split])])

        train = scenes("train")
        part = Q.kd_partition(Q.body_centres(train).reshape(-1, 3), lo, hi, CFG["region_depth"])
        rmin, rmax = Q.region_boxes(part["region"], part["box_min"], part["box_max"])
        self.assertEqual(rmin.shape[0], 2 ** CFG["region_depth"])
        self.assertAlmostEqual(float(np.prod(rmax - rmin, axis=1).sum()) / float(np.prod(hi - lo)), 1.0, places=6)
        extent = np.linalg.norm(rmax - rmin, axis=1)
        return scenes, part, extent

    def _scene_data(self, scenes_arr, part, extent):
        out = []
        for scene in scenes_arr:
            reg = Q.region_ids(Q.body_centres(scene), part["left"], part["right"], part["region"], part["axis"], part["split"])
            cen = Q.body_centres(scene)
            pairs = [Q.overlap_pairs(scene[t]) for t in range(scene.shape[0])]
            lab = Q.region_labels(reg, pairs, extent.size)
            out.append((scene, reg, cen, pairs, lab))
        return out

    def test_oracle_and_learned_cut_on_two_real_meshes(self):
        if not all((REAL_GROUPS / m / "groups.csv").is_file() for m in self.MESHES):
            self.skipTest("idea 95's prepare outputs are not on this machine")
        budget = 0.01
        for mesh in self.MESHES:
            scenes, part, extent = self._setup(mesh)
            R = extent.size
            train = self._scene_data(scenes("train"), part, extent)
            calib = self._scene_data(scenes("calib"), part, extent)
            test = self._scene_data(scenes("test"), part, extent)
            oracle = float(np.mean([np.take_along_axis(lab.astype(bool), reg, 1).mean() for _, reg, _, _, lab in train]))
            self.assertLess(oracle, CFG["oracle_share_max"], mesh)
            X = np.concatenate([Q.region_features(reg, cen, extent, lab).reshape(-1, len(Q.FEATURES))
                                for _, reg, cen, _, lab in train])
            y = np.concatenate([lab.reshape(-1) for _, _, _, _, lab in train])
            model = Q.fit_logistic(X, y, CFG["seeds"][0], CFG["epochs"], CFG["lr"], CFG["l2"])

            def probs(data):
                return np.stack([Q.predict(model, Q.region_features(reg, cen, extent, lab).reshape(-1, len(Q.FEATURES)))
                                 .reshape(scene.shape[0], R) for scene, reg, cen, _, lab in data]).astype(np.float32)

            def pair_arrays(data):
                br, pf, pi, pj = [], [], [], []
                for s, (scene, reg, _, pairs, _) in enumerate(data):
                    for t in range(scene.shape[0]):
                        br.append(reg[t])
                        if pairs[t].size:
                            pf.append(np.full(pairs[t].shape[0], s * scene.shape[0] + t))
                            pi.append(pairs[t][:, 0])
                            pj.append(pairs[t][:, 1])
                return np.stack(br), np.concatenate(pf), np.concatenate(pi), np.concatenate(pj)

            cal = pair_arrays(calib)
            tau = Q.choose_tau(probs(calib).reshape(-1, R), cal[0], cal[1], cal[2], cal[3], budget)
            keep = probs(test).reshape(-1, R) >= np.float32(tau)
            base = kept_cand = 0
            n = 0
            for scene, reg, _, _, _ in test:
                for t in range(scene.shape[0]):
                    base += _x_candidates(scene[t], np.ones(512, bool))
                    kept_cand += _x_candidates(scene[t], keep[n][reg[t]])
                    n += 1
            ratio = kept_cand / base
            print(f"\n  {mesh}: oracle kept share {oracle:.3f}; learned sweep ratio at budget {budget}: {ratio:.3f} "
                  f"(cut {100.0 * (1.0 - ratio):.1f} %, tau {tau:.4g})")
            self.assertLess(ratio, 0.9, mesh)


class TestResting(unittest.TestCase):
    def test_resting_pairs_stay_in_contact(self):
        # resting pair 0 (bodies 0 and 4 with 4 pairs) overlaps on most frames of a scene: the contacts that persist
        sc = Q.split_motion("test", 0, np.zeros(3), np.ones(3), 64, 100, 0.002, 0.01 * np.sqrt(3), 0.0005, 0.9, 4, 0.02)
        together = [bool(np.all((sc[t, 0, :3] <= sc[t, 4, 3:]) & (sc[t, 4, :3] <= sc[t, 0, 3:]))) for t in range(sc.shape[0])]
        self.assertGreater(float(np.mean(together)), 0.8)


class TestConfigAndFlow(unittest.TestCase):
    def test_source_runs_are_pinned_for_both_modes(self):
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            self.assertTrue(run["state_sha256"])
            self.assertTrue(run["idea95_state_sha256"])
            self.assertTrue(run["group_pins"])
            self.assertTrue(all(run["group_pins"].values()))

    def test_no_stale_groups_placeholder(self):
        self.assertNotIn("groups_file", CFG)

    def test_recipe(self):
        self.assertEqual((CFG["bodies"], CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (512, 5, 20, 20261316))
        self.assertEqual(CFG["hole_budget_ladder"], [0.001, 0.003, 0.01])
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertLess(CFG["degenerate_keep_share_min"], CFG["degenerate_keep_share_max"])
        self.assertEqual(CFG["half_frac"], 0.002)
        self.assertEqual((CFG["rest_pairs"], CFG["rest_speed"]), (32, 0.02))
        self.assertEqual(CFG["oracle_share_max"], 0.6)
        self.assertGreater(CFG["spring"], 0.0)
        self.assertTrue(0.0 <= CFG["damping"] < 1.0)

    def test_stage_order(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        names = ["source_stage()", "tool_stage()", "tree_stage()", "motion_stage()", "train_stage()", "tau_stage()",
                 "timing_stage()", "score_stage()", "summary_stage()"]
        positions = [text.index(n) for n in names]
        self.assertEqual(positions, sorted(positions))

    def test_flow_wires_the_guard_and_the_ablations(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("network_reasons", text)
        self.assertIn("BLOCKED: degenerate network", text)
        self.assertIn("ABLATIONS", text)
        self.assertIn("oracle_kept_share", text)
        self.assertIn("oracle_share_max", text)
        self.assertIn("sort_only=sort", text)
        self.assertIn("inference_us_per_frame", text)
        self.assertIn("PASS UNEARNED", text)
        self.assertIn("kd_partition", text)
        self.assertIn("hole_budget_ladder", text)
        self.assertNotIn("node_core", text)
        self.assertIn("idea96_flow", text)


class TestAudit4Fixes(unittest.TestCase):
    def test_no_history_frame_keeps_every_region_and_scores_are_capped(self):
        a = np.array([[[0.2, 0.9], [0.4, 1.3]]], np.float32)  # (scenes, frames, regions)
        out = Q.no_history_kept(a)
        self.assertEqual(out[0, 0].tolist(), [1.0, 1.0])
        self.assertEqual(out[0, 1].tolist(), [np.float32(0.4), 1.0])
        self.assertEqual(a[0, 0, 0], np.float32(0.2))  # the input is not changed

    def test_frame_zero_is_kept_at_any_threshold_from_the_scores(self):
        out = Q.no_history_kept(np.array([[0.1, 0.7, 0.3], [0.9, 0.2, 0.6], [0.5, 0.95, 0.05]], np.float32))
        tau = float(np.unique(out).max())  # the largest threshold choose_tau can return
        self.assertTrue(bool((out[0] >= tau).all()))

    def test_lag_scores(self):
        lab = np.array([[1, 0], [0, 1], [1, 1], [0, 0]])
        out = Q.lag_scores(lab)
        self.assertEqual(out[0].tolist(), [0.0, 0.0])
        np.testing.assert_allclose(out[1], [1 / 1.5, 0.0])
        np.testing.assert_allclose(out[2], [0.5 / 1.5, 1 / 1.5])
        np.testing.assert_allclose(out[3], [1 / 1.5, 1.5 / 1.5])
        self.assertTrue(bool((out <= 1.0).all()))

    def test_unearned_ablations(self):
        self.assertEqual(Q.unearned_ablations({"const": 0.95, "dist": 0.80, "lag": 0.81}, 0.81), ["dist", "lag"])
        self.assertEqual(Q.unearned_ablations({"const": 0.95, "dist": 0.90, "lag": 0.85}, 0.81), [])
        self.assertEqual(Q.unearned_ablations({"lag": float("nan")}, 0.81), [])

    def test_flow_has_the_lag_ablation_and_per_step_distance_tau(self):
        flow = (Path(__file__).resolve().parents[1] / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        self.assertIn('ABLATIONS = ("const", "dist", "lag")', flow)
        self.assertNotIn('if key == "dist" and k > 0', flow)
        self.assertIn("Q.no_history_kept(arr)", flow)


if __name__ == "__main__":
    unittest.main()
