"""
Idea 201 tests: arithmetic on toy centres, the argmin pick, the fresh cap directions on a toy cap, and text checks of
the flow (gate phrase, no direct decide call, quick run raises Incomplete, timeouts at least twice the estimates).
No flow stage runs here. No CUDA, no tool, no shell.
"""
from __future__ import annotations

import json
import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import rbf_core as RB  # noqa: E402
import picker_core as PC  # noqa: E402

BANNED = "ag" + "ent"


def _unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v)


class RbfForwardTest(unittest.TestCase):
    def test_blend_matches_hand_arithmetic_on_two_centres(self):
        params = {"dirs": np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]], np.float32),
                  "logr": np.array([0.0, 0.0], np.float32),
                  "wa": np.array([1.0, 1.0], np.float32),
                  "wr": np.array([1.0, 1.0], np.float32),
                  "cost": np.array([[1.0, 2.0], [3.0, 4.0]], np.float32)}
        X = np.array([[0.0, 0.0, 1.0, 0.0]], np.float32)
        w0 = math.exp(0.0)
        w1 = math.exp(-((math.pi / 2.0) / 1.0) ** 2)
        want = np.array([(w0 * 1.0 + w1 * 3.0) / (w0 + w1), (w0 * 2.0 + w1 * 4.0) / (w0 + w1)])
        got = RB.blend(params, X)[0]
        self.assertTrue(np.allclose(got, want, atol=1e-4), f"{got} vs {want}")

    def test_pick_takes_lowest_plane_on_a_tie(self):
        params = {"dirs": np.array([[0.0, 0.0, 1.0]], np.float32), "logr": np.array([0.0], np.float32),
                  "wa": np.array([1.0], np.float32), "wr": np.array([1.0], np.float32),
                  "cost": np.array([[0.5, 0.5]], np.float32)}
        X = np.array([[0.0, 0.0, 1.0, 0.0]], np.float32)
        self.assertEqual(int(RB.pick(params, X, [5, 9])[0]), 5)
        params["cost"] = np.array([[0.9, 0.1]], np.float32)
        self.assertEqual(int(RB.pick(params, X, [5, 9])[0]), 9)

    def test_inv_softplus_round_trip(self):
        y = np.array([0.02, 0.5, 3.0])
        back = np.log1p(np.exp(RB.inv_softplus(y)))
        self.assertTrue(np.allclose(back, y, atol=1e-9))

    def test_file_size_arithmetic(self):
        # 8 header bytes, 3 plane ids, 6 floats per centre (dirs 3, logr, wa, wr), and 2 x 3 costs.
        self.assertEqual(RB.rbf_file_bytes(2, 3), 8 + 12 + 4 * (12 + 6))


class FreshCapTest(unittest.TestCase):
    def test_fresh_directions_keep_cap_gap_guard_and_spacing(self):
        old_cap = np.array([_unit([0.0, 1.0, 0.2])])
        known = np.array([_unit([1.0, 0.0, 0.0]), _unit([0.0, 0.0, 1.0])])
        guard, gap = 20.0, 2.0
        new = RB.split_fresh_cap_directions(4, old_cap, known, guard, gap, seed=1)
        self.assertEqual(len(new), 4)
        for v in new:
            self.assertGreater(v[1], 0.7)
        for i, v in enumerate(new):
            self.assertGreaterEqual(float(PC.min_angle_deg(v[None], old_cap).min()), gap - 1e-6)
            self.assertGreaterEqual(float(PC.min_angle_deg(v[None], known).min()), guard - 1e-6)
            for j in range(i):
                ang = math.degrees(math.acos(min(1.0, float(v @ new[j]))))
                self.assertGreaterEqual(ang, gap - 1e-6)
        info = RB.check_fresh_leak(new, known, old_cap, guard, gap)
        self.assertGreaterEqual(info["closest_known_deg"], guard - 1e-6)

    def test_leak_check_raises_when_a_fresh_direction_is_too_close(self):
        old_cap = np.array([_unit([0.0, 1.0, 0.2])])
        known = np.array([_unit([0.0, 1.0, 0.25])])
        close = np.array([_unit([0.0, 1.0, 0.22])])
        with self.assertRaises(ValueError):
            RB.check_fresh_leak(close, known, old_cap, 5.0, 2.0)


class FlowTextTest(unittest.TestCase):
    def setUp(self):
        self.flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
        self.trainer = (SCRIPTS / "train_rbf.py").read_text(encoding="utf-8")

    def test_gate_phrase_and_mesh_claim_present(self):
        self.assertIn("for every mesh", self.flow)
        self.assertIn("high_depth_complexity", self.flow)
        self.assertIn("ctx.decide_gate(", self.flow)

    def test_no_direct_decide_call_or_decide_function(self):
        self.assertNotIn("ctx.decide(", self.flow)
        self.assertNotIn("def decide(", self.flow)

    def test_quick_run_raises_incomplete(self):
        self.assertIn('raise Incomplete("quick run', self.flow)

    def test_trainer_refuses_non_cuda(self):
        self.assertIn("RBF training needs CUDA without fallback", self.trainer)

    def test_timeouts_are_at_least_twice_the_estimates(self):
        cfg = json.loads((IDEA / "configs" / "rbf.json").read_text(encoding="utf-8"))
        for name, lim in cfg["stage_limits"].items():
            self.assertGreaterEqual(lim["timeout_s"], 2 * lim["estimate_s"], name)
        self.assertEqual(cfg["stage_limits"]["train"]["estimate_s"], 2700)
        self.assertEqual(cfg["stage_limits"]["train"]["timeout_s"], 8100)
        self.assertEqual(cfg["rbf"]["max_steps"], 20000)
        self.assertEqual(cfg["rbf"]["patience"], 2000)

    def test_every_188_output_read_is_pinned(self):
        cfg = json.loads((IDEA / "configs" / "rbf.json").read_text(encoding="utf-8"))
        pins = cfg["pins"]
        for mesh in cfg["meshes"]:
            self.assertIn(f"playground/_output/188_root_bvh_network_picker/full/04_dense/{mesh}/dense.npz", pins)
        self.assertIn("playground/_output/188_root_bvh_network_picker/full/05_train/selection.json", pins)
        self.assertIn("playground/_output/188_root_bvh_network_picker/full/05_train/bunny/model_A_1337.npz", pins)

    def test_train_init_centres_is_deterministic_for_a_seed(self):
        import train_rbf as TR
        rng = np.random.default_rng(0)
        X = np.column_stack([RB.PC.unit_rows(rng.normal(size=(60, 3))), rng.normal(size=60)])
        Y = rng.uniform(0.5, 1.5, size=(60, 4))
        a = TR.train_init_centres(X, Y, 5, 1337)
        b = TR.train_init_centres(X, Y, 5, 1337)
        for key in a:
            self.assertTrue(np.array_equal(a[key], b[key]), key)
        self.assertTrue(np.all(a["wa"] >= 0.02) and np.all(a["wr"] >= 0.02))

    def test_write_rbf_file_size_matches_formula(self):
        import tempfile
        K, P = 4, 3
        params = {"dirs": np.tile([[0.0, 0.0, 1.0]], (K, 1)).astype(np.float32),
                  "logr": np.zeros(K, np.float32), "wa": np.ones(K, np.float32), "wr": np.ones(K, np.float32),
                  "cost": np.ones((K, P), np.float32)}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rbf.bin"
            RB.write_rbf(path, params, [1, 4, 7])
            self.assertEqual(path.stat().st_size, RB.rbf_file_bytes(K, P))

    def test_far_query_gives_finite_output(self):
        params = {"dirs": np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]], np.float32),
                  "logr": np.array([0.0, 0.5], np.float32), "wa": np.array([0.1, 0.1], np.float32),
                  "wr": np.array([0.05, 0.05], np.float32), "cost": np.array([[1.0, 2.0], [3.0, 4.0]], np.float32)}
        X = np.array([[0.0, 1.0, 0.0, 1.0e4]], np.float32)
        out = RB.blend(params, X)
        self.assertTrue(np.all(np.isfinite(out)))

    def test_banned_word_absent_from_idea_files(self):
        pattern = re.compile(BANNED, re.IGNORECASE)
        for path in IDEA.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".cpp", ".txt", ".md", ".json", ".bat", ".cmake"} or \
                    (path.is_file() and path.name == "CMakeLists.txt"):
                if path.resolve() == Path(__file__).resolve():
                    continue
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8", errors="ignore")), str(path))


if __name__ == "__main__":
    unittest.main()
