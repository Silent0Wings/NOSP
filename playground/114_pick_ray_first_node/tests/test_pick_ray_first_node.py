"""
Idea 114: the gate (verbatim in the plan), the keep guard at the calibrated tau, the flip-share guard, the pixels, the file
layouts, the pick CSV reader and header checks, the gate sums, the config shape and the flow's stage list. No binary is run
and no network is trained; the flow and the tool's source are read as text.
Run: python -m unittest discover playground/114_pick_ray_first_node/tests
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import pick_ray_first_node_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_pick_ray_first_node.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CPP = IDEA / "cpp" / "src"
TOOL_SRC = CPP / "nosp_x114_pick_ray_first_node.cpp"
BVH_SRC = CPP / "x114_bvh.cpp"
CFG = json.loads((IDEA / "configs" / "pick_ray_first_node.json").read_text(encoding="utf-8"))
FULL_MESHES = [f"T{t}_{k}" for t in ("100k", "250k", "500k") for k in (1, 2, 3)]


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_redesign_is_tagged(self):
        self.assertIn("REDESIGNED 2026-11-13", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_plan_heading_carries_the_redesign_tag(self):
        self.assertIn("## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])",
                      PLAN.read_text(encoding="utf-8"))

    def test_guards_and_reporting_are_in_the_gate(self):
        self.assertIn("ends the run BLOCKED", Q.GATE)
        self.assertIn("calibrated threshold tau", Q.GATE)
        self.assertIn("below 1 % on any view", Q.GATE)
        self.assertIn("reported only", Q.GATE)


class TestKeepGuard(unittest.TestCase):
    def test_same_output_on_every_view_is_degenerate(self):
        keep = np.tile(np.array([[0.2, 0.9, 0.4]]), (4, 1))
        self.assertIn("same output on every view", Q.keep_problem(keep, 0.5))

    def test_keeps_everything_at_the_calibrated_tau_is_degenerate(self):
        # idea 100's taus are tiny (2e-6 to 9e-3): every probability above tau keeps every node.
        keep = np.array([[0.2, 0.3, 0.4], [0.7, 0.1, 0.6]])
        self.assertIn("keeps or drops every node", Q.keep_problem(keep, 2e-6))

    def test_drops_everything_at_the_calibrated_tau_is_degenerate(self):
        keep = np.array([[0.2, 0.3, 0.4], [0.7, 0.1, 0.6]])
        self.assertIn("keeps or drops every node", Q.keep_problem(keep, 0.99))

    def test_varied_output_at_tau_passes(self):
        keep = np.array([[0.2, 0.9, 0.4], [0.7, 0.1, 0.6]])
        self.assertIsNone(Q.keep_problem(keep, 0.5))

    def test_bad_input_raises(self):
        with self.assertRaises(ValueError):
            Q.keep_problem(np.zeros((2,)), 0.5)
        with self.assertRaises(ValueError):
            Q.keep_problem(np.array([[np.nan, 0.1]]), 0.5)
        with self.assertRaises(ValueError):
            Q.keep_problem(np.array([[0.1, 0.2]]), float("nan"))
        with self.assertRaises(ValueError):
            Q.keep_problem(np.array([[0.1, 0.2]]), 1.5)


def _rows(entries):
    """Pick rows as the reader returns them (strings). Entries: (view, arm, hits, order_flips, median[, both_hit])."""
    out = []
    for e in entries:
        v, a, h, f, m = e[:5]
        both = e[5] if len(e) > 5 else 10
        out.append({"view": str(v), "arm": a, "rays": "512", "hits": str(h), "tri_tests": "0", "box_tests": "0",
                    "both_hit": str(both), "order_flips": str(f), "median_ns": str(m), "min_ns": "0", "hit_checksum": "0"})
    return out


class TestGuardsOnRows(unittest.TestCase):
    def test_flip_share_below_one_percent_on_a_view_is_degenerate(self):
        # pooled 2 % passes the floor, but only 1 of 2 views (50 %) has a non-zero flip share: under the 90 % rule
        rows = _rows([(1, "learned_seed1337", 5, 4, 1.0, 100), (2, "learned_seed1337", 3, 0, 1.0, 100)])
        problem = Q.flip_share_problem(rows, "learned_seed1337", [1, 2])
        self.assertIn("50.0 % of views with a non-zero flip share", problem)
        self.assertIn("[2]", problem)

    def test_pooled_share_42_percent_with_five_zero_views_of_108_passes(self):
        # owner decision 58: the full run's learned seeds flip about 42 % pooled; 5 of 108 views have no flips
        views = list(range(1, 109))
        entries = [(v, "learned_seed1337", 5, 0 if v <= 5 else 44, 1.0, 100) for v in views]
        rows = _rows(entries)
        self.assertIsNone(Q.flip_share_problem(rows, "learned_seed1337", views))

    def test_pooled_share_under_one_percent_is_degenerate(self):
        # one flip in 108 views of 100 both-hit nodes each: pooled 0.009 % (under 1 %)
        views = list(range(1, 109))
        entries = [(v, "learned_seed1337", 5, 1 if v == 1 else 0, 1.0, 100) for v in views]
        problem = Q.flip_share_problem(_rows(entries), "learned_seed1337", views)
        self.assertIn("pooled flip share 0.01 %", problem)
        self.assertIn("degenerate", problem)

    def test_only_eighty_percent_of_views_with_flips_is_degenerate(self):
        # pooled 24 % passes, but 8 of 10 views (80 %) have a non-zero flip share, under the 90 % rule
        views = list(range(1, 11))
        entries = [(v, "learned_seed1337", 5, 30 if v <= 8 else 0, 1.0, 100) for v in views]
        problem = Q.flip_share_problem(_rows(entries), "learned_seed1337", views)
        self.assertIn("80.0 % of views with a non-zero flip share", problem)
        self.assertIn("[9, 10]", problem)

    def test_no_both_hit_node_anywhere_is_degenerate(self):
        views = [1, 2]
        problem = Q.flip_share_problem(_rows([(1, "a", 5, 0, 1.0, 0), (2, "a", 5, 0, 1.0, 0)]), "a", views)
        self.assertIn("no both-hit node on any of the 2 views", problem)

    def test_zero_both_hit_counts_as_zero_share(self):
        rows = _rows([(1, "learned_seed1337", 5, 0, 1.0, 0)])
        self.assertEqual(Q.flip_shares(rows, "learned_seed1337", [1]), [0.0])
        self.assertIsNotNone(Q.flip_share_problem(rows, "learned_seed1337", [1]))

    def test_flip_share_at_least_one_percent_on_every_view_passes(self):
        rows = _rows([(1, "learned_seed1337", 5, 2, 1.0, 100), (2, "learned_seed1337", 3, 30, 1.0, 100)])
        self.assertEqual(Q.flip_shares(rows, "learned_seed1337", [1, 2]), [0.02, 0.3])
        self.assertIsNone(Q.flip_share_problem(rows, "learned_seed1337", [1, 2]))

    def test_baseline_that_hits_nothing_is_degenerate(self):
        rows = _rows([(1, "baseline", 0, 0, 1.0), (2, "baseline", 0, 0, 1.0)])
        self.assertIn("does no work", Q.baseline_work_problem(rows, "baseline", [1, 2]))

    def test_missing_view_raises(self):
        rows = _rows([(1, "baseline", 3, 0, 1.0)])
        with self.assertRaises(ValueError):
            Q.baseline_work_problem(rows, "baseline", [1, 2])

    def test_view_values_in_view_order(self):
        rows = _rows([(7, "baseline", 1, 0, 2.5), (3, "baseline", 1, 0, 1.5)])
        np.testing.assert_allclose(Q.view_values(rows, "baseline", [3, 7]), [1.5, 2.5])

    def test_view_values_missing_or_duplicate(self):
        with self.assertRaises(ValueError):
            Q.view_values(_rows([(1, "a", 0, 0, 1.0)]), "a", [1, 2])
        with self.assertRaises(ValueError):
            Q.view_values(_rows([(1, "a", 0, 0, 1.0), (1, "a", 0, 0, 2.0)]), "a", [1])

    def test_direction_sums(self):
        out = Q.direction_sums([1.0, 2.0, 3.0], [0, 1, 0], [0, 1])
        np.testing.assert_allclose(out, [4.0, 2.0])


class TestPixels(unittest.TestCase):
    def test_deterministic_and_in_bounds(self):
        a = Q.split_pick_pixels(20261114, 512, 64, 48)
        b = Q.split_pick_pixels(20261114, 512, 64, 48)
        np.testing.assert_array_equal(a, b)
        self.assertEqual(a.shape, (512, 2))
        self.assertTrue((a[:, 0] < 64).all() and (a[:, 1] < 48).all())

    def test_other_seed_differs(self):
        self.assertFalse(np.array_equal(Q.split_pick_pixels(1, 64, 64, 64), Q.split_pick_pixels(2, 64, 64, 64)))

    def test_pixel_file_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_pixels(Path(d) / "p.csv", [[1, 2], [3, 4]])
            self.assertEqual(path.read_text(encoding="utf-8"), "1,2\n3,4\n")


class TestFiles(unittest.TestCase):
    def test_tree_file_round_trip(self):
        left = np.array([1, -1, -1])
        right = np.array([2, -1, -1])
        group = np.array([-1, 1, 0])        # leaf 1 is group 1, leaf 2 is group 0
        counts = np.array([3, 5])           # triangles of group 0 and group 1
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_tree_file(Path(d) / "t.bin", left, right, group, counts)
            back = Q.read_tree_file(path)
            np.testing.assert_array_equal(back["left"], left)
            np.testing.assert_array_equal(back["right"], right)
            np.testing.assert_array_equal(back["group"], group)
            np.testing.assert_array_equal(back["counts"], counts)
            raw = np.fromfile(path, dtype="<i4")
            self.assertEqual(raw.size, 1 + 3 * 3 + 1 + 2)  # N, left, right, group, G, counts

    def test_tree_file_rejects_bad_leaf_ids(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                Q.write_tree_file(Path(d) / "t.bin", [1, -1, -1], [2, -1, -1], [-1, 0, 0], [1, 1])  # ids 0 twice
            with self.assertRaises(ValueError):
                Q.write_tree_file(Path(d) / "t.bin", [1, -1, -1], [2, -1, -1], [-1, 0, 1], [1])  # one count for two leaves

    def test_keep_file_layout(self):
        keep = np.array([[0.25, 0.5], [0.75, 1.0]])
        with tempfile.TemporaryDirectory() as d:
            path = Q.write_keep_file(Path(d) / "k.bin", keep)
            raw = np.fromfile(path, dtype="<f4")
            self.assertEqual(raw.size, 4)  # views x nodes float32, row-major
            np.testing.assert_allclose(raw.reshape(2, 2), keep.astype(np.float32))

    def test_pick_csv_reader_and_header(self):
        text = ("# nosp_x114_pick_ray_first_node v1\n# renderer=NVIDIA GeForce RTX 3080 Laptop GPU\n# vendor=NVIDIA\n"
                "# power_start=1 power_end=1 allow_battery=0\n# order_seed=20261314\n# adjacent_same_arm=0\n"
                "# warmup=5 repeats=20 rays=512\n# width=64 height=48 fovy=45 max_group=64\n"
                "# triangles=100 groups=4 views=1 arms=2 seconds=1.000\n# sink=0\n"
                "view,arm,rays,hits,tri_tests,box_tests,both_hit,order_flips,median_ns,min_ns,hit_checksum\n"
                "3,baseline,512,10,20,30,4,0,1.000,0.900,55\n")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "p_pick.csv"
            path.write_text(text, encoding="utf-8")
            header, rows = Q.read_pick_csv(path)
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU")
        self.assertEqual(rows[0]["arm"], "baseline")
        self.assertEqual(rows[0]["both_hit"], "4")
        problems = Q.pick_header_problems(header, renderer_required="RTX 3080", order_seed=20261314, warmup=5, repeats=20,
                                          rays=512, max_group=64, allow_battery=False)
        self.assertEqual(problems, [])
        bad = dict(header, adjacent_same_arm="2", max_group="32")
        self.assertEqual(len(Q.pick_header_problems(bad, renderer_required="RTX 3080", order_seed=20261314, warmup=5,
                                                    repeats=20, rays=512, max_group=64, allow_battery=False)), 2)

    def test_pick_csv_rejects_other_columns(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "p.csv"
            path.write_text("view,arm,rays\n1,a,2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_pick_csv(path)

    def test_argv_shape(self):
        args = Q.tool_arguments(mesh_args=["--mesh", "m.obj"], max_group=64, tree="t", poses="p", view_rows="v", pixels="x",
                                out="o", width=8, height=6, fovy=45.0, warmup=5, repeats=20, order_seed=1,
                                arms=["baseline=bvh", "constant=const", "learned_seed1=order:k.bin", "reference=tinybvh"])
        self.assertEqual(args[:3], ["--mesh", "m.obj", "--max-group"])
        self.assertEqual(args.count("--arm"), 4)
        with self.assertRaises(ValueError):
            Q.tool_arguments(mesh_args=[], max_group=1, tree="t", poses="p", view_rows="v", pixels="x", out="o", width=8,
                             height=6, fovy=45.0, warmup=5, repeats=20, order_seed=1, arms=["nokind"])


class TestConfigAndFlow(unittest.TestCase):
    def test_config_shape(self):
        # Shape only: the pin values change when the main session fills them.
        for run in CFG["source_runs"].values():
            self.assertEqual(set(run), {"root", "state_sha256", "idea95_root", "idea95_state_sha256", "group_pins"})
            self.assertTrue(run["group_pins"])
        self.assertIn("tool_sha256", CFG)
        models = CFG["models"]
        self.assertEqual(sorted(models), sorted(FULL_MESHES + ["quick_pair"]))
        for mesh in FULL_MESHES:
            self.assertEqual(sorted(models[mesh]), ["1337", "2024", "7"], mesh)
        self.assertEqual(sorted(models["quick_pair"]), ["1337"])  # the quick run uses seed 1337 only
        for mesh, seeds in models.items():
            for pin in seeds.values():
                self.assertEqual(set(pin), {"path", "sha256", "tau"}, mesh)

    def test_no_stale_hint_settings(self):
        self.assertNotIn("hint_k", CFG)
        self.assertNotIn("unit_radius", CFG)

    def test_models_read_idea_136_networks(self):
        # Idea 136 re-trained idea 100's networks with the usable-network rule; the models point at its output.
        for mesh, seeds in CFG["models"].items():
            for s, pin in seeds.items():
                self.assertTrue(pin["path"].startswith(
                    "playground/_output/136_occlusion_node_pruning_cap_usable/"), (mesh, s))
                self.assertNotIn("_output/100_occlusion_node_pruning/", pin["path"])
        state_path = REPO / "playground/_output/136_occlusion_node_pruning_cap_usable/full/state.json"
        if not state_path.is_file():
            self.skipTest("idea 136 full state.json not present")
        trained = json.loads(state_path.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
        for mesh in FULL_MESHES:
            for s in ("1337", "2024", "7"):
                rec = trained[mesh][s]
                # the recorded tau of the network the config points at (idea 136's train stage)
                self.assertAlmostEqual(CFG["models"][mesh][s]["tau"], rec["tau"], places=12, msg=(mesh, s))
                self.assertTrue(CFG["models"][mesh][s]["path"].endswith(rec["onnx"]), (mesh, s))
                # the held-out split and tau were fixed by the train seed, which is the original seed except for T100k_1/1337
                ts = int(rec.get("train_seed", s))
                self.assertEqual(ts, 1340 if (mesh, s) == ("T100k_1", "1337") else int(s), (mesh, s))

    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        stages = re.findall(r'Stage\("(\w+)"', text)
        self.assertEqual(stages, ["source", "tool", "tree", "hints", "pick", "score", "summary"])

    def test_flow_states_the_degenerate_block(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('Incomplete(f"BLOCKED: {problem}', text)
        self.assertIn("flip_share_problem", text)
        self.assertIn("baseline_work_problem", text)
        self.assertIn("keep_problem(keep, float(model[\"tau\"]))", text)

    def test_flow_marks_unearned_passes(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("PASS (unearned", text)
        self.assertIn("reference=tinybvh", text)


class TestToolSource(unittest.TestCase):
    def test_arm_kinds_and_columns_match_the_flow(self):
        src = TOOL_SRC.read_text(encoding="utf-8")
        for kind in ('"bvh"', '"const"', '"camdist"', '"order:"', '"tinybvh"'):
            self.assertIn(kind, src)
        self.assertIn("view,arm,rays,hits,tri_tests,box_tests,both_hit,order_flips,median_ns,min_ns,hit_checksum", src)
        self.assertIn('"--max-group"', src)
        self.assertNotIn("hintPath", src)
        self.assertNotIn("Kind::Hint", src)

    def test_flow_columns_match_the_tool(self):
        from pick_ray_first_node_core import PICK_COLUMNS  # noqa: WPS433 (the module is on sys.path)
        src = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn(",".join(PICK_COLUMNS), src)

    def test_walk_is_exact_by_construction(self):
        src = BVH_SRC.read_text(encoding="utf-8")
        self.assertIn("if (entry[sp] > best) continue;", src)
        self.assertIn("orderFlips", src)
        self.assertIn("bothHit", src)

    def test_only_the_wrapper_includes_tinybvh(self):
        users = [p.name for p in CPP.iterdir() if p.suffix in (".cpp", ".hpp") and '#include "tiny_bvh.h"' in p.read_text(encoding="utf-8")]
        self.assertEqual(users, ["x114_tinybvh.cpp"])
        wrapper = (CPP / "x114_tinybvh.cpp").read_text(encoding="utf-8")
        self.assertEqual(wrapper.count("#define TINYBVH_IMPLEMENTATION"), 1)


if __name__ == "__main__":
    unittest.main()
