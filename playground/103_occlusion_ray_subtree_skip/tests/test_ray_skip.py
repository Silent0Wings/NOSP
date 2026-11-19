"""
Idea 103: the gate, the config, the arms, the group probabilities, the disabled-node rule, the trace rows and the stage list.
No binaries are run, no torch is imported; the flow module is read as text and the pinned files are hashed. Idea 100's
node_core is loaded by path (numpy only) for its tree.
Run: python -m unittest discover playground/103_occlusion_ray_subtree_skip/tests
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import ray_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_ray_subtree_skip.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
RAY_CORE = IDEA / "scripts" / "ray_core.py"
TOOL_CPP = IDEA / "cpp" / "src" / "nosp_x103_ray_skip.cpp"
CFG = json.loads((IDEA / "configs" / "ray_skip.json").read_text(encoding="utf-8"))
NODE_CORE = REPO / CFG["node_core"]


def _load_node_core():
    spec = importlib.util.spec_from_file_location("idea100_node_core_for_tests", NODE_CORE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


N100 = _load_node_core()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_full", "ci_upper_vs_full"})

    def test_declared_by_the_owner(self):
        self.assertTrue(Q.DECLARED.startswith("Gate declared 2026-11-13 by the owner in the goal (round 50)"))

    def test_holes_reported_only(self):
        self.assertIn("reported only", Q.GATE)


class TestArms(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(Q.arm_names([1337, 2024]), ["full", "full_b", "skip_seed1337", "skip_seed2024"])

    def test_skip_arm_is_an_int_seed(self):
        self.assertEqual(Q.skip_arm(np.int64(7)), "skip_seed7")


class TestGroupProbs(unittest.TestCase):
    def setUp(self):
        # Five groups on a line: the tree's leaves hold each group once.
        self.centroids = np.array([[0.0, 0, 0], [1.0, 0, 0], [2.0, 0, 0], [3.0, 0, 0], [4.0, 0, 0]])
        self.triangles = np.array([10, 20, 30, 40, 50])
        self.tree = N100.build_tree(self.centroids, self.triangles)

    def test_each_group_takes_the_smallest_probability_on_its_path(self):
        n = int(self.tree.left.shape[0])
        keep = np.linspace(1.0, 0.1, n)[None, :]  # (1, N), distinct per node
        out = Q.group_probs(keep, self.tree)
        self.assertEqual(out.dtype, np.float32)
        self.assertEqual(out.shape, (1, 5))
        parent = np.full(n, -1)
        for k in range(n):
            for c in (self.tree.left[k], self.tree.right[k]):
                if c >= 0:
                    parent[c] = k
        for leaf in np.flatnonzero(self.tree.left < 0):
            path, k = [], int(leaf)
            while k >= 0:
                path.append(float(keep[0, k]))
                k = int(parent[k])
            self.assertAlmostEqual(float(out[0, int(self.tree.group[leaf])]), min(path), places=6)

    def test_a_dropped_root_drops_every_group(self):
        n = int(self.tree.left.shape[0])
        keep = np.ones((1, n))
        keep[0, 0] = 0.0
        self.assertTrue((Q.group_probs(keep, self.tree) == 0.0).all())

    def test_shape_mismatch(self):
        with self.assertRaises(ValueError):
            Q.group_probs(np.zeros((2, 3)), self.tree)

    def test_probability_out_of_range(self):
        n = int(self.tree.left.shape[0])
        with self.assertRaises(ValueError):
            Q.group_probs(np.full((1, n), 1.5), self.tree)


class TestDisabledNodes(unittest.TestCase):
    def test_node_disabled_only_when_every_group_is_below_tau(self):
        p = np.array([0.1, 0.2, 0.9])
        groups = [[0, 1], [1, 2], [0]]
        out = Q.disabled_nodes(p, groups, 0.5)
        np.testing.assert_array_equal(out, [True, False, True])

    def test_tau_is_strict(self):
        out = Q.disabled_nodes(np.array([0.5]), [[0]], 0.5)
        np.testing.assert_array_equal(out, [False])

    def test_empty_node_is_refused(self):
        with self.assertRaises(ValueError):
            Q.disabled_nodes(np.array([0.1]), [[]], 0.5)

    def test_group_outside_range_is_refused(self):
        with self.assertRaises(ValueError):
            Q.disabled_nodes(np.array([0.1]), [[1]], 0.5)

    def test_non_finite_tau_is_refused(self):
        with self.assertRaises(ValueError):
            Q.disabled_nodes(np.array([0.1]), [[0]], float("nan"))


def _row(view, arm, rays=4, nodes=3, med=10.0, lo=9.0, changed=0):
    return {"view": view, "arm": arm, "rays": rays, "nodes_visited": nodes, "ns_median": med, "ns_min": lo,
            "changed_hits": changed, "removed_tris": 0, "blocks_off": 0, "hits": rays}


class TestTraceRows(unittest.TestCase):
    def test_reads_typed_rows(self):
        body = ["view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits",
                "3,full,4096,120,1500.5,1400.25,0,0,0,4000"]
        rows = Q.read_trace_rows(body)
        self.assertEqual(rows, [{"view": 3, "arm": "full", "rays": 4096, "nodes_visited": 120, "ns_median": 1500.5,
                                 "ns_min": 1400.25, "changed_hits": 0, "removed_tris": 0, "blocks_off": 0, "hits": 4000}])

    def test_wrong_columns_refused(self):
        with self.assertRaises(ValueError):
            Q.read_trace_rows(["view,arm,rays", "1,full,4"])

    def test_bad_number_refused(self):
        body = ["view,arm,rays,nodes_visited,ns_median,ns_min,changed_hits,removed_tris,blocks_off,hits",
                "1,full,4,x,1.0,1.0,0,0,0,4"]
        with self.assertRaises(ValueError):
            Q.read_trace_rows(body)


class TestTraceProblems(unittest.TestCase):
    def setUp(self):
        self.arms = ["full", "full_b", "skip_seed1337"]
        self.views = [5, 9]
        self.rows = [_row(v, a, rays=4) for v in self.views for a in self.arms]

    def test_good_rows_have_no_problem(self):
        self.assertEqual(Q.trace_problems(self.rows, self.views, self.arms, 4), [])

    def test_missing_row(self):
        rows = self.rows[:-1]
        self.assertTrue(any("missing" in p for p in Q.trace_problems(rows, self.views, self.arms, 4)))

    def test_extra_row(self):
        rows = self.rows + [_row(7, "full")]
        self.assertTrue(any("not asked" in p for p in Q.trace_problems(rows, self.views, self.arms, 4)))

    def test_repeated_row(self):
        rows = self.rows + [_row(5, "full")]
        self.assertTrue(any("repeated" in p for p in Q.trace_problems(rows, self.views, self.arms, 4)))

    def test_ray_count(self):
        self.assertTrue(any("rays" in p for p in Q.trace_problems(self.rows, self.views, self.arms, 8)))

    def test_min_above_median(self):
        rows = [dict(r) for r in self.rows]
        rows[0]["ns_min"] = rows[0]["ns_median"] + 1.0
        self.assertTrue(any("ordered" in p for p in Q.trace_problems(rows, self.views, self.arms, 4)))

    def test_changed_hits_above_rays(self):
        rows = [dict(r) for r in self.rows]
        rows[0]["changed_hits"] = 5
        self.assertTrue(any("changed hits" in p for p in Q.trace_problems(rows, self.views, self.arms, 4)))


class TestSeries(unittest.TestCase):
    def setUp(self):
        self.rows = [_row(1, "full", med=10.0, changed=1), _row(2, "full", med=20.0, changed=0),
                     _row(1, "skip_seed1", med=5.0, changed=2), _row(2, "skip_seed1", med=8.0, changed=1)]

    def test_series_in_view_order(self):
        np.testing.assert_allclose(Q.trace_series(self.rows, "full", [2, 1]), [20.0, 10.0])

    def test_missing_view(self):
        with self.assertRaises(ValueError):
            Q.trace_series(self.rows, "full", [1, 3])

    def test_time_must_be_positive(self):
        rows = [_row(1, "full", med=0.0, lo=0.0)]
        with self.assertRaises(ValueError):
            Q.trace_series(rows, "full", [1])

    def test_hole_share(self):
        # full: 1 changed of 8 rays; the skip arm: 3 of 8.
        self.assertAlmostEqual(Q.hole_share(self.rows, "full", [1, 2]), 1.0 / 8.0)
        self.assertAlmostEqual(Q.hole_share(self.rows, "skip_seed1", [1, 2]), 3.0 / 8.0)


class TestNoRandomDraws(unittest.TestCase):
    def test_ray_core_has_no_random_draw_outside_split(self):
        text = RAY_CORE.read_text(encoding="utf-8")
        self.assertNotIn("default_rng", text)
        self.assertNotIn("np.random", text)
        self.assertNotIn("import torch", text)


class TestConfig(unittest.TestCase):
    def test_seeds_and_recipe(self):
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_seeds"], [1337])
        self.assertEqual(CFG["rays_side"], 64)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)

    def test_pins_are_empty_or_current(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins[f"{run['idea95_root']}/state.json"] = run["idea95_state_sha256"]
            pins.update(run["group_pins"])
        pins[CFG["tool"]] = CFG["tool_sha256"]
        pins[CFG["tool100"]] = CFG["tool100_sha256"]
        for rel, want in pins.items():
            with self.subTest(rel=rel):
                if want == "":
                    continue  # not pinned yet: the flow ends INCOMPLETE
                self.assertEqual(_sha(REPO / rel), want)

    def test_idea_100_modules_are_the_pinned_paths(self):
        self.assertTrue(NODE_CORE.is_file())
        self.assertTrue((REPO / CFG["train_nodes"]).is_file())


class TestIdea136Networks(unittest.TestCase):
    """Idea 103 reads idea 136's networks (idea 100's networks with the usable-network rule), not idea 100's output."""
    STATE_136 = REPO / "playground" / "_output" / "136_occlusion_node_pruning_cap_usable" / "full" / "state.json"

    def test_full_and_quick_point_at_idea_136(self):
        for name, run in CFG["source_runs"].items():
            with self.subTest(mode=name):
                self.assertIn("136_occlusion_node_pruning_cap_usable", run["idea100_root"])
                self.assertNotIn("100_occlusion_node_pruning", run["idea100_root"])
                self.assertTrue(run["idea100_state_sha256"] == "" or len(run["idea100_state_sha256"]) == 64)  # empty until pinned, then a sha256 (main session 2026-11-16)
                self.assertTrue(run["idea100_pins"])
                for rel in run["idea100_pins"]:
                    self.assertTrue(rel.startswith(run["idea100_root"] + "/"), rel)
                    self.assertNotIn("100_occlusion_node_pruning", rel)

    def test_train_seed_lookup_on_synthetic_records(self):
        self.assertEqual(Q.train_seed_of({"train_seed": 1340}, 1337), 1340)
        self.assertEqual(Q.train_seed_of({"tau": 1.0}, 2024), 2024)
        self.assertEqual(Q.train_seed_of({"train_seed": 7}, np.int64(7)), 7)

    def test_train_seed_lookup_on_idea_136_state(self):
        if not self.STATE_136.is_file():
            self.skipTest("idea 136's full state.json is not present")
        trained = json.loads(self.STATE_136.read_text(encoding="utf-8"))["stages"]["train"]["outputs"]["trained"]
        self.assertEqual(Q.train_seed_of(trained["T100k_1"]["1337"], 1337), 1340)
        for mesh, per_seed in trained.items():
            for s, rec in per_seed.items():
                if (mesh, s) == ("T100k_1", "1337"):
                    continue
                with self.subTest(mesh=mesh, seed=s):
                    self.assertEqual(Q.train_seed_of(rec, int(s)), int(s))


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), "
                      "timing_stage(), score_stage(),", text)
        self.assertIn("summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_flags_named_by_the_flow(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for needle in ("Q.timing_arguments(", "Q.tool_header_problems(", "_trace.csv", 'ctx.out["idea100"]'):
            self.assertIn(needle, text)

    def test_timing_stage_passes_no_flag_the_tool_rejects(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        start = text.index("def timing_stage()")
        stop = text.index("def score_stage()")
        body = text[start:stop]
        for rejected in ('"--target"', '"--shell-distances"', '"--directions"', '"--margin"', '"--width"', '"--height"',
                         '"--arm"', "G.tool_arguments("):
            self.assertNotIn(rejected, body)


class TestToolFlags(unittest.TestCase):
    """The flags the flow passes are the flags the tool's parser accepts (its kValueFlags list and its switches)."""

    def setUp(self):
        text = TOOL_CPP.read_text(encoding="utf-8")
        block = re.search(r"kValueFlags\[\]\s*=\s*\{(.*?)\};", text, re.S)
        assert block is not None, "kValueFlags not found in the tool source"
        self.accepted = set(re.findall(r'"(--[a-z-]+)"', block.group(1))) | {"--self-check", "--allow-battery"}

    def test_timing_arguments_are_accepted_flags(self):
        args = Q.timing_arguments(max_group=512, poses="p.csv", view_rows="rows.txt", out="run", rays=64, fovy=0.7,
                                  warmup=5, repeats=20, order_seed=20261303,
                                  skip_arms=[("skip_seed1337", "a.f32", 0.25)], allow_battery=False)
        flags = [a for a in args if a.startswith("--")]
        self.assertEqual(set(flags) - self.accepted, set())
        for required in ("--max-group", "--poses", "--view-rows", "--rays", "--fovy", "--warmup", "--repeats",
                         "--order-seed", "--out", "--probs", "--tau"):
            self.assertIn(required, flags)

    def test_timing_arguments_exact_form(self):
        args = Q.timing_arguments(max_group=512, poses="p.csv", view_rows="rows.txt", out="run", rays=64, fovy=0.5,
                                  warmup=5, repeats=20, order_seed=20261303,
                                  skip_arms=[("skip_seed7", "probs.f32", 0.125)], allow_battery=True)
        self.assertEqual(args, ["--max-group", "512", "--poses", "p.csv", "--view-rows", "rows.txt", "--rays", "64",
                                "--fovy", "0.5", "--warmup", "5", "--repeats", "20", "--order-seed", "20261303",
                                "--out", "run", "--probs", "skip_seed7=probs.f32", "--tau", "skip_seed7=0.125",
                                "--allow-battery"])

    def test_no_battery_flag_by_default(self):
        args = Q.timing_arguments(max_group=1, poses="p", view_rows="r", out="o", rays=16, fovy=1.0, warmup=0,
                                  repeats=1, order_seed=1, skip_arms=[], allow_battery=False)
        self.assertNotIn("--allow-battery", args)


class TestToolHeader(unittest.TestCase):
    def setUp(self):
        self.header = {"power_start": "1", "power_end": "1", "allow_battery": "0", "order_seed": "20261303",
                       "warmup": "5", "repeats": "20", "rays_per_side": "64"}

    def _check(self, header, allow_battery=False):
        return Q.tool_header_problems(header, order_seed=20261303, warmup=5, repeats=20, rays_side=64,
                                      allow_battery=allow_battery)

    def test_header_as_asked(self):
        self.assertEqual(self._check(self.header), [])

    def test_wrong_order_seed(self):
        self.assertTrue(any("order_seed" in p for p in self._check(dict(self.header, order_seed="1"))))

    def test_wrong_rays(self):
        self.assertTrue(any("rays_per_side" in p for p in self._check(dict(self.header, rays_per_side="32"))))

    def test_on_battery_refused_unless_allowed(self):
        bad = dict(self.header, power_start="0", power_end="0")
        self.assertTrue(any("power" in p for p in self._check(bad)))
        self.assertEqual(self._check(dict(bad, allow_battery="1"), allow_battery=True), [])

    def test_missing_key_reported(self):
        header = dict(self.header)
        del header["repeats"]
        self.assertEqual(self._check(header), ["header lacks ['repeats']"])


if __name__ == "__main__":
    unittest.main()
