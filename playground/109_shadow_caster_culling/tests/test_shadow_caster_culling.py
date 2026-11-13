"""
Idea 109: the gate, the config, the pins, the synthetic light poses, the light features, the threshold rule, the mask rows and
the stage list. No binaries are run and no network is trained; the flow module and the tool source are read as text.
Run: python -m unittest discover playground/109_shadow_caster_culling/tests
"""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import shadow_caster_culling_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_shadow_caster_culling.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x109_shadow_caster_culling.cpp"
CFG = json.loads((IDEA / "configs" / "shadow_caster_culling.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_lightfrustum", "ci_upper_vs_lightfrustum"})

    def test_holes_reported_only(self):
        self.assertIn("reported only", Q.GATE)

    def test_declared_as_proposed(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("not yet confirmed by the owner", Q.DECLARED)


class TestLightPoses(unittest.TestCase):
    def test_count_and_split(self):
        rows = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0, 4.0, 8.0], 16, 20261114, "heldout")
        self.assertEqual(len(rows), 3 * 16)
        self.assertEqual({r["split"] for r in rows}, {"heldout"})
        self.assertEqual([r["pose"] for r in rows], list(range(len(rows))))

    def test_radius_is_shell_times_unit(self):
        centre = np.asarray([1.0, -2.0, 0.5])
        rows = Q.split_light_poses(centre, 3.0, [2.0, 4.0], 8, 20261113, "train")
        for r in rows:
            d = np.linalg.norm(np.asarray([r["x"], r["y"], r["z"]]) - centre)
            self.assertAlmostEqual(d, r["shell"] * 3.0, places=9)

    def test_deterministic_for_a_seed(self):
        a = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 7, "train")
        b = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 7, "train")
        self.assertEqual(a, b)

    def test_seed_changes_the_poses(self):
        a = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 7, "train")
        b = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 8, "train")
        self.assertNotEqual([(r["x"], r["y"]) for r in a], [(r["x"], r["y"]) for r in b])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 0, 1, "train")
        with self.assertRaises(ValueError):
            Q.split_light_poses([0.0, 0.0, 0.0], 0.0, [2.0], 4, 1, "train")


class TestFeatures(unittest.TestCase):
    def test_five_inputs_unit_direction_and_bias(self):
        f = Q.light_features([[3.0, 0.0, 4.0]], [0.0, 0.0, 0.0], 5.0)
        self.assertEqual(f.shape, (1, 5))
        np.testing.assert_allclose(f[0, :3], [0.6, 0.0, 0.8], atol=1e-6)
        self.assertAlmostEqual(float(f[0, 3]), 0.0, places=6)  # |d| = 5 = unit radius
        self.assertEqual(float(f[0, 4]), 1.0)

    def test_light_at_centre_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.light_features([[1.0, 1.0, 1.0]], [1.0, 1.0, 1.0], 1.0)


class TestThreshold(unittest.TestCase):
    @staticmethod
    def _walk(kp, tau, tree):
        kp = np.asarray(kp, np.float64)
        return kp >= tau, np.ones(kp.shape[0], np.int64)

    def test_largest_tau_within_budget(self):
        kp = np.asarray([[0.9, 0.2], [0.4, 0.8]])
        visible = np.asarray([[True, False], [True, True]])
        self.assertEqual(Q.choose_threshold(kp, visible, None, 0.0, self._walk), 0.4)
        self.assertEqual(Q.choose_threshold(kp, visible, None, 0.34, self._walk), 0.8)

    def test_budget_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.choose_threshold(np.ones((1, 1)), np.ones((1, 1), bool), None, -0.1, self._walk)

    def test_hidden_share(self):
        self.assertEqual(Q.hidden_share([[True, False]], [[True, True]]), 0.5)
        self.assertEqual(Q.hidden_share([[False]], [[False]]), 0.0)
        with self.assertRaises(ValueError):
            Q.hidden_share([[True]], [[True, True]])


class TestMaskRows(unittest.TestCase):
    def test_uint8_rows(self):
        m = Q.shadow_mask_rows([[True, False], [False, True]])
        self.assertEqual(m.dtype, np.uint8)
        np.testing.assert_array_equal(m, [[1, 0], [0, 1]])

    def test_rank_is_checked(self):
        with self.assertRaises(ValueError):
            Q.shadow_mask_rows([True, False])


class TestConfig(unittest.TestCase):
    def test_tool_pin_and_digests_empty_until_built(self):
        self.assertEqual(CFG["tool_sha256"], "")
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(want, "")
        self.assertEqual(CFG["networks"], {})

    def test_recipe(self):
        self.assertEqual((CFG["draw"]["warmup"], CFG["draw"]["repeats"], CFG["draw"]["order_seed"]), (5, 20, 20261309))
        self.assertEqual(CFG["light_poses"]["shells"], [2, 4, 8])
        self.assertEqual(CFG["network"]["hole_budget"], 0.001)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)

    def test_pinned_files_match_when_pinned(self):
        for rel, want in CFG["pins"].items():
            if want:
                self.assertEqual(_sha(REPO / rel), want)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), poses_stage(), labels_stage(), train_stage(), "
                      "masks_stage(),", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_idea_96_and_100_loaded_by_path(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('_load("idea96_flow", CFG["idea96_flow"])', text)
        self.assertIn('_load("idea100_node_core", CFG["idea100_node_core"])', text)

    def test_tool_has_the_modes_and_arms(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "labels", "draw", "lightfrustum", "net:", "_shadow.csv", "--self-check"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
