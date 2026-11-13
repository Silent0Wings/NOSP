"""
Idea 113: the gate, the GateSpec, the synthetic content, the residency plans, the model and the stage list. No binaries are
run and no flow is run; the core is pure numpy and the pinned files are only hashed.
Run: python -m unittest discover playground/113_mip_residency_prefetch/tests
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

import mip_residency_prefetch_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_mip_residency_prefetch.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x113_mip_residency_prefetch.cpp"
CFG = json.loads((IDEA / "configs" / "mip_residency_prefetch.json").read_text(encoding="utf-8"))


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
                         {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_quality_reported_only(self):
        self.assertIn("Image quality and missed texels are reported only.", Q.GATE)

    def test_declared_as_proposed(self):
        self.assertIn("PROPOSED", Q.DECLARED)


class TestSyntheticContent(unittest.TestCase):
    def test_split_textures_is_deterministic_and_inside_the_box(self):
        a = Q.split_textures(7, 16, [-1, -1, -1], [1, 1, 1], [0.1, 0.2])
        b = Q.split_textures(7, 16, [-1, -1, -1], [1, 1, 1], [0.1, 0.2])
        np.testing.assert_array_equal(a["centres"], b["centres"])
        self.assertTrue(np.all(a["centres"] >= -1) and np.all(a["centres"] <= 1))
        self.assertTrue(np.all(a["sizes"] >= 0.1) and np.all(a["sizes"] <= 0.2))

    def test_split_camera_path_has_unit_forwards_at_the_rig(self):
        pos, fwd = Q.split_camera_path(3, 50, [0, 0, 0], 2.0)
        self.assertEqual(pos.shape, (50, 3))
        np.testing.assert_allclose(np.linalg.norm(fwd, axis=1), 1.0)

    def test_mip_bytes_halve_per_level_by_four(self):
        b = Q.mip_bytes(512, 8)
        np.testing.assert_allclose(b[1:] / b[:-1], 0.25)
        self.assertEqual(b[0], 512 * 512 * 4)


class TestNeeds(unittest.TestCase):
    def test_nearer_texture_needs_a_finer_mip(self):
        pos = np.array([[0.0, 0.0, -10.0]])
        fwd = np.array([[0.0, 0.0, 1.0]])
        centres = np.array([[0.0, 0.0, -9.0], [0.0, 0.0, 9.0]])  # near and far, both in front
        sizes = np.array([0.5, 0.5])
        wanted = Q.wanted_mips(pos, fwd, centres, sizes, 60.0, 1024, 512, 8)
        self.assertGreaterEqual(wanted[0, 1], wanted[0, 0])
        self.assertGreaterEqual(wanted[0, 0], 0)

    def test_behind_the_camera_is_not_visible(self):
        pos = np.array([[0.0, 0.0, 0.0]])
        fwd = np.array([[0.0, 0.0, 1.0]])
        centres = np.array([[0.0, 0.0, -5.0]])
        wanted = Q.wanted_mips(pos, fwd, centres, np.array([0.5]), 60.0, 1024, 512, 8)
        self.assertEqual(int(wanted[0, 0]), -1)

    def test_need_masks_hold_one_mip_per_visible_texture(self):
        wanted = np.array([[2, -1, 0]])
        need = Q.need_masks(wanted, 4)
        self.assertEqual(need.shape, (1, 3, 4))
        self.assertEqual(int(need.sum()), 2)
        self.assertTrue(need[0, 0, 2] and need[0, 2, 0])


class TestResidency(unittest.TestCase):
    def test_keeps_the_top_scores_within_budget(self):
        score = np.array([[0.9, 0.1], [0.5, 0.0]])
        bytes_mip = np.array([4.0, 1.0])
        resident = Q.plan_residency(score, bytes_mip, 5.0)
        # 0.9 costs 4 (kept), 0.5 costs 4 (4 + 4 > 5, skipped), 0.1 costs 1 (kept), 0.0 is never kept
        self.assertTrue(resident[0, 0])
        self.assertFalse(resident[1, 0])
        self.assertTrue(resident[0, 1])
        self.assertFalse(resident[1, 1])

    def test_ties_go_to_the_coarser_mip_first(self):
        score = np.array([[1.0, 1.0]])
        bytes_mip = np.array([4.0, 1.0])
        resident = Q.plan_residency(score, bytes_mip, 1.0)
        self.assertFalse(resident[0, 0])
        self.assertTrue(resident[0, 1])

    def test_missing_uploads_are_needs_not_resident(self):
        need = np.array([[True, True], [False, True]])
        resident = np.array([[True, False], [False, False]])
        np.testing.assert_array_equal(Q.missing_uploads(need, resident), [[False, True], [False, True]])


class TestModel(unittest.TestCase):
    def test_training_lowers_the_loss_on_a_tiny_set(self):
        rng = np.random.default_rng(0)
        x = np.hstack([rng.normal(size=(40, 7)), np.ones((40, 1))])
        y = (x[:, :1] > 0).astype(np.float64) * np.ones((1, 6))
        _, losses = Q.train_model(x, y, 1, 8, 60, 0.5)
        self.assertLess(losses[-1], losses[0])
        self.assertTrue(all(np.isfinite(losses)))

    def test_predict_is_a_probability(self):
        model = Q.init_model(5, 8, 4, 6)
        p = Q.predict(model, np.ones((3, 8)))
        self.assertEqual(p.shape, (3, 6))
        self.assertTrue(np.all((p > 0) & (p < 1)))

    def test_direction_sums_add_per_direction(self):
        out = Q.direction_sums(np.array([1.0, 2.0, 4.0]), np.array([0, 1, 0]), 2)
        np.testing.assert_allclose(out, [5.0, 2.0])


class TestConfig(unittest.TestCase):
    def test_pins_are_empty_until_the_run_is_set_up(self):
        self.assertEqual(CFG["pins"], {})
        self.assertEqual(CFG["tool_sha256"], "")

    def test_declared_recipe(self):
        self.assertEqual((CFG["textures"], CFG["mips"], CFG["base_side"]), (64, 8, 512))
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual((CFG["warmup"], CFG["repeats"], CFG["order_seed"]), (5, 20, 20261313))

    def test_recorded_hashes_match_when_pinned(self):
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertEqual(_sha(REPO / rel), want)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), schedule_stage(), "
                      "stall_stage(), score_stage(),", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_writes_the_stall_csv_and_times_the_uploads(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("glTexSubImage2D", "glFinish", "_stall.csv", "view,tex,mip,side", "RoundOrder"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
