"""
Idea 125 (occlusion live cache, rebuilt): pure unit tests of the core (the gate, the paths, the arms, the guards, the early stop,
the estimate, the hit rule and the walk), and text checks of the flow, the config and the C++ tool. No GPU, no built tool, no
network: these tests run anywhere. Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md.
"""
from __future__ import annotations

import ast
import json
import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_occlusion_live_cache_rebuilt.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import live_rebuilt_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

CPP_TOOL = IDEA / "cpp" / "src" / "nosp_x125_live_rebuilt.cpp"
CFG = json.loads((IDEA / "configs" / "live_cache_rebuilt.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_in_the_plan_verbatim(self):
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_matches_the_sentence(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_gate_spec_shape(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual(Q.GATE_SPEC.unit, "tier")
        self.assertEqual([(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria],
                         [("median_ratio_vs_full", "<", 1.0), ("ci_upper_vs_full", "<", 1.0)])

    def test_gate_is_declared(self):
        self.assertEqual(Q.DECLARED, "declared 2026-11-15, owner_decisions item 40")
        self.assertNotIn("PROPOSED", Q.DECLARED)
        self.assertNotIn("ambigious", Q.DECLARED)

    def test_gate_numbers(self):
        self.assertIn("10000 resamples, seed 20261109", Q.GATE)
        self.assertIn("0.5 %", Q.GATE)
        self.assertIn("0.25 %", Q.GATE)
        self.assertIn("the network decides nothing", Q.GATE)
        self.assertIn("unearned", Q.GATE)
        self.assertEqual(Q.GATE_SPEED_INDEX, 0)
        self.assertEqual(Q.BUDGET_HOURS, 6.0)


class TestPaths(unittest.TestCase):
    def test_shape_and_ids(self):
        rows = Q.split_camera_paths([0.0, 0.0, 0.0], [2.0, 4.0], -0.2, 20261299, 0.03, paths=3, frames=10)
        self.assertEqual(rows.shape, (30, 5))
        self.assertEqual(sorted(set(rows[:, 1].astype(int))), [0, 1, 2])
        self.assertEqual(list(rows[:10, 0].astype(int)), list(range(10)))

    def test_cap_and_distance_hold(self):
        rig = np.array([1.0, 2.0, 3.0])
        rows = Q.split_camera_paths(rig, [2.0, 4.0], -0.2, 7, 0.03, paths=4, frames=60)
        pos = rows[:, 2:5] - rig
        dist = np.linalg.norm(pos, axis=1)
        self.assertTrue(((pos[:, 1] / dist) >= -0.2 - 1e-9).all())
        self.assertTrue(((dist >= 2.0 - 1e-9) & (dist <= 4.0 + 1e-9)).all())

    def test_step_is_a_parameter(self):
        slow = Q.split_camera_paths([0.0, 0.0, 0.0], [3.0], -1.0, 5, 0.0075, paths=1, frames=120)
        fast = Q.split_camera_paths([0.0, 0.0, 0.0], [3.0], -1.0, 5, 0.03, paths=1, frames=120)
        def mean_step(rows):
            d = rows[:, 2:5] / np.linalg.norm(rows[:, 2:5], axis=1, keepdims=True)
            return float(np.mean(np.linalg.norm(np.diff(d, axis=0), axis=1)))
        self.assertGreater(mean_step(fast), mean_step(slow))

    def test_bad_step_is_rejected(self):
        for bad in (0.0, -0.03, float("nan")):
            with self.assertRaises(ValueError):
                Q.split_camera_paths([0.0, 0.0, 0.0], [3.0], -1.0, 5, bad, paths=1, frames=2)


class TestArms(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 2024]),
                         ["full", "full_b", "net_seed1337", "net_seed2024", "constant", "all_cells"])

    def test_tokens(self):
        tokens = Q.arm_tokens([7], {7: "C:/m/seed7.onnx"}, {7: 0.25}, "C:/m/constant_mask.bin")
        self.assertEqual(tokens[:2], ["--net-arm", "net_seed7=C:/m/seed7.onnx:0.25"])
        self.assertIn("--fixed-arm", tokens)
        self.assertIn("constant=constant:C:/m/constant_mask.bin", tokens)
        self.assertIn("all_cells=all_cells", tokens)

    def test_constant_mask_keeps_seen_cells_and_non_removable(self):
        visible = np.array([[1, 0, 0, 1], [1, 0, 0, 0], [1, 1, 0, 0], [1, 0, 0, 0]], bool)
        removable = np.array([True, True, True, False])
        mask = Q.constant_mask(visible, removable, 0.5)
        self.assertEqual(list(mask), [1, 0, 0, 1])  # cell 0 seen on 4/4, cell 3 non-removable (kept)
        self.assertEqual(Q.mask_bytes(mask, 4), bytes([1, 0, 0, 1]))

    def test_constant_mask_rejects_bad_shapes(self):
        with self.assertRaises(ValueError):
            Q.constant_mask(np.zeros((0, 3), bool), np.ones(3, bool))
        with self.assertRaises(ValueError):
            Q.mask_bytes(np.array([1, 2]), 2)
        with self.assertRaises(ValueError):
            Q.mask_bytes(np.array([1, 0, 1]), 2)


class TestGuards(unittest.TestCase):
    def test_network_decides_reason(self):
        self.assertIn("no cache miss", Q.network_decides_reason(0, 0, 0, 0))
        self.assertIn("same mask", Q.network_decides_reason(5, 1, 0, 0))
        self.assertIn("kept every cell", Q.network_decides_reason(5, 3, 5, 0))
        self.assertIn("dropped every removable", Q.network_decides_reason(5, 3, 0, 5))
        self.assertEqual(Q.network_decides_reason(5, 3, 2, 1), "")

    def test_early_stop(self):
        self.assertIn("run idea 121 first", Q.early_stop_reason(None, ["T100k"]))
        self.assertIn("no multi-draw ratio", Q.early_stop_reason({"key_metrics": {}}, ["T100k"]))
        loses = {"key_metrics": {"median_ratio_vs_full_T100k": 1.02}}
        self.assertIn("already loses", Q.early_stop_reason(loses, ["T100k"]))
        wins = {"key_metrics": {"median_ratio_vs_full_T100k": 0.8, "median_ratio_vs_full_T250k": 0.7}}
        self.assertEqual(Q.early_stop_reason(wins, ["T100k", "T250k"]), "")

    def test_estimate_with_idea_99_numbers(self):
        # Idea 99's live stage: 6679 s for 6 units per mesh. This idea: 7 units per mesh. One timed speed (the gate, owner
        # decision item 40a): about 2.2 h, inside the 6 h limit. Three speeds would be about 6.5 h, over it.
        one = Q.estimate_hours(6679.0, 6, 7, 1)
        self.assertAlmostEqual(one, 6679.0 * 7 / 6 / 3600.0)
        self.assertAlmostEqual(one, 2.164, places=3)
        self.assertEqual(Q.budget_problem(one), "")
        three = Q.estimate_hours(6679.0, 6, 7, 3)
        self.assertAlmostEqual(three, 6679.0 * 7 / 6 * 3 / 3600.0)
        self.assertIn("BLOCKED: estimated 6.5 h", Q.budget_problem(three))
        with self.assertRaises(ValueError):
            Q.estimate_hours(0.0, 6, 7, 1)

    def test_only_the_gate_speed_is_timed_by_default(self):
        steps = CFG["direction_steps_rad"]
        self.assertEqual(Q.timed_speed_indices(steps, Q.GATE_SPEED_INDEX, False), [0])
        self.assertEqual(Q.timed_speed_indices(steps, 0, False), [0])

    def test_reported_speeds_switch_on_every_speed(self):
        steps = CFG["direction_steps_rad"]
        self.assertEqual(Q.timed_speed_indices(steps, 0, True), [0, 1, 2])

    def test_gate_index_must_be_a_speed(self):
        with self.assertRaises(ValueError):
            Q.timed_speed_indices([0.03], 1, False)
        with self.assertRaises(ValueError):
            Q.timed_speed_indices([0.03, 0.015], -1, True)


class TestCacheRule(unittest.TestCase):
    def test_hit_is_inside_the_closed_ball(self):
        self.assertTrue(Q.hit_in_ball([0.0, 0.0, 0.0], [0.0, 0.0, 1.0], 1.0))
        self.assertTrue(Q.hit_in_ball([0.0, 0.0, 2.0], [0.0, 0.0, 1.0], 1.0))
        self.assertFalse(Q.hit_in_ball([0.0, 0.0, 2.1], [0.0, 0.0, 1.0], 1.0))

    def test_ball_radius_rule(self):
        self.assertAlmostEqual(Q.ball_radius(2.0, math.pi / 2, 0.0, 1.0), 4.0 * math.sin(math.pi / 4))
        self.assertAlmostEqual(Q.ball_radius(2.0, math.pi / 2, 0.5, 1.0), 1.5 * 4.0 * math.sin(math.pi / 4))

    def test_camera_features(self):
        f = Q.camera_features([2.0, 0.0, 0.0], [0.0, 0.0, 0.0], 1.0)
        self.assertEqual(f.shape, (5,))
        self.assertAlmostEqual(float(f[0]), 1.0, places=6)
        self.assertAlmostEqual(float(f[3]), math.log(2.0), places=6)
        self.assertEqual(float(f[4]), 1.0)
        with self.assertRaises(ValueError):
            Q.camera_features([0.0, 0.0, 0.0], [0.0, 0.0, 0.0], 1.0)

    def test_walk_matches_idea_100_rule(self):
        left, right, group = [1, -1, -1], [2, -1, -1], [-1, 0, 1]
        kept, tested = Q.walk_one([0.9, 0.2, 0.8], 0.5, left, right, group, 2)
        self.assertEqual(list(kept), [False, True])
        self.assertEqual(tested, 3)
        kept, tested = Q.walk_one([0.9, 0.2, 0.8], 0.95, left, right, group, 2)
        self.assertEqual(list(kept), [False, False])
        self.assertEqual(tested, 1)


class TestUnearned(unittest.TestCase):
    def test_constant_at_least_as_fast_is_unearned(self):
        self.assertIn("at least as fast", Q.unearned_reason(0.40, 0.50))
        self.assertIn("at least as fast", Q.unearned_reason(0.50, 0.50))
        self.assertEqual(Q.unearned_reason(0.60, 0.50), "")


class TestComposite(unittest.TestCase):
    def test_frame_sums_and_composite(self):
        ids = np.arange(2, dtype=np.int64)
        gpu = Q.frame_sums([1.0, 2.0, 3.0, 4.0], [0, 0, 1, 1], ids)
        cpu = Q.frame_sums([0.0, 10.0, 0.0, 0.0], [0, 0, 1, 1], ids)
        total = Q.composite({"full": gpu}, {"full": cpu}, ["full"])["full"]
        self.assertEqual(list(total), [13.0, 7.0])
        with self.assertRaises(ValueError):
            Q.frame_sums([1.0], [5], ids)


class TestRule9(unittest.TestCase):
    """Random draws only inside functions named split_ or train_ (the repo lint, checked here on this idea's scripts)."""

    def test_random_draws_are_in_split_functions(self):
        for path in (IDEA / "scripts").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                for node in ast.walk(fn):
                    if isinstance(node, ast.Attribute) and node.attr in ("default_rng", "normal", "uniform", "rand", "randn",
                                                                         "randint", "permutation", "shuffle", "choice"):
                        if isinstance(node.value, (ast.Name, ast.Attribute)):
                            ok = fn.name.startswith("split_") or fn.name.startswith("train_")
                            self.assertTrue(ok, f"{path.name}:{node.lineno} draws in {fn.name}")


class TestFlowText(unittest.TestCase):
    FLOW = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")

    def test_pipeline_declares_the_gate_and_its_spec(self):
        self.assertIn("PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)", self.FLOW)
        self.assertIn("ctx.decide_gate(result", self.FLOW)
        self.assertNotIn("ctx.decide(", self.FLOW)

    def test_stage_order(self):
        names = re.findall(r"Stage\(\"(\w+)\"", self.FLOW)
        self.assertEqual(names, ["source", "early", "tool", "estimate", "tree", "weights", "paths", "infer", "live", "score",
                                 "summary"])

    def test_early_stop_reads_idea_121(self):
        self.assertIn("idea121_verdict", self.FLOW)
        self.assertIn("early_stop_reason", self.FLOW)

    def test_config_speeds_and_gate_speed(self):
        self.assertEqual(CFG["direction_steps_rad"], [0.03, 0.015, 0.0075])
        self.assertEqual(CFG["gate_speed_index"], 0)
        self.assertEqual(CFG["gate_speed_index"], Q.GATE_SPEED_INDEX)
        self.assertIs(CFG["reported_speeds_enabled"], False)
        self.assertEqual(CFG["direction_steps_rad"][CFG["gate_speed_index"]], 0.03)

    def test_flow_times_only_the_selected_speeds(self):
        self.assertIn("SPEEDS: List[int] = Q.timed_speed_indices(", self.FLOW)
        self.assertIn("bool(CFG[\"reported_speeds_enabled\"])", self.FLOW)
        self.assertNotIn("enumerate(CFG[\"direction_steps_rad\"])", self.FLOW)
        self.assertNotIn("range(len(CFG[\"direction_steps_rad\"]))", self.FLOW)
        self.assertEqual(self.FLOW.count("for idx in SPEEDS:"), 3)  # paths, live and score

    def test_gate_status_wording_is_declared(self):
        readme = (IDEA / "README.md").read_text(encoding="utf-8")
        body = readme.split("<!-- idea-card:end -->", 1)[1]  # the card at the top is generated; the body is ours
        for text in (CFG["_comment"], self.FLOW, body):
            self.assertNotIn("PROPOSED 2026", text)
            self.assertNotIn("owner confirms", text)
        self.assertIn("owner_decisions item 40", CFG["_comment"])
        self.assertIn("owner_decisions item 40", self.FLOW)
        self.assertEqual(CFG["draws"], 64)
        self.assertEqual(CFG["bootstrap_resamples"], 10000)
        self.assertEqual(CFG["bootstrap_seed"], 20261109)

    def test_tool_path_and_pins_are_recorded(self):
        self.assertTrue(CFG["tool"].startswith("build-variants/x125/"))
        self.assertIn("tool_sha256", CFG)


class TestIdea136Networks(unittest.TestCase):
    """The networks and labels come from idea 136 (idea 100's networks with the usable-network rule), read from its output."""
    V136 = "playground/_output/136_occlusion_node_pruning_cap_usable"

    def test_config_points_at_idea_136(self):
        runs = CFG["source_runs"]
        self.assertEqual(runs["full"]["idea100_root"], f"{self.V136}/full")
        self.assertEqual(runs["quick"]["idea100_root"], f"{self.V136}/quick")
        for mode in ("full", "quick"):
            self.assertTrue(runs[mode]["idea100_state_sha256"] == "" or len(runs[mode]["idea100_state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)
            for rel in runs[mode]["idea100_pins"]:
                self.assertTrue(rel.startswith(f"{self.V136}/{mode}/"), rel)
        self.assertNotIn("_output/100_occlusion_node_pruning", json.dumps(CFG["source_runs"]))

    def test_train_seed_of_t100k_1_is_recorded(self):
        # Idea 136 recorded train_seed 1340 for T100k_1 / S 1337 and train_seed == S elsewhere. This flow reads the recorded
        # tau and ONNX and does not recompute the split, so the record is the only place the train seed matters.
        path = IDEA.parents[1] / self.V136 / "full" / "state.json"
        if not path.is_file():
            self.skipTest("idea 136's full state.json is not present")
        trained = json.loads(path.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
        for mesh, seeds in trained.items():
            for s, rec in seeds.items():
                want = 1340 if (mesh, s) == ("T100k_1", "1337") else int(s)
                self.assertEqual(int(rec.get("train_seed", s)), want, f"{mesh} seed {s}")


class TestToolText(unittest.TestCase):
    SRC = CPP_TOOL.read_text(encoding="utf-8")

    def test_timed_loop_is_marked_and_allocation_free(self):
        m = re.search(r"\[timed-loop begin\](.*?)\[timed-loop end\]", self.SRC, re.S)
        self.assertIsNotNone(m, "the timed loop markers are missing")
        body = m.group(1)
        for token in ("push_back", "emplace_back", "make_unique", "make_shared", "std::vector<", "new ", ".resize(",
                      ".reserve(", "std::string(", "std::map<", "std::set<"):
            self.assertNotIn(token, body, f"the timed loop allocates: {token}")

    def test_ball_hit_rule_is_the_only_hit_test(self):
        self.assertIn("BallHolds", (IDEA / "cpp" / "src" / "x125_cache.hpp").read_text(encoding="utf-8"))
        self.assertNotIn("CellKey", self.SRC)  # no same-cell key test (audit CODE-01)

    def test_columns_match_the_flow(self):
        for col in Q.FRAME_COLUMNS:
            self.assertIn(col, self.SRC)

    def test_gl_helpers_are_included_by_path_not_copied(self):
        cml = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("playground/121_occlusion_cell_mask_one_mesh/cpp/src", cml.replace("\\", "/"))
        self.assertFalse((IDEA / "cpp" / "src" / "x121_gl.cpp").exists())


if __name__ == "__main__":
    unittest.main()
