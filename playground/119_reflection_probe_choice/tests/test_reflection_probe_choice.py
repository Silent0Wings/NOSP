"""
Idea 119: the gate, the config keys, the baseline and learned choices on hand cases, the synthetic split_* content, the CSV
round trips and the stage list. No binaries are run; the flow module is read as text.
Run: python -m unittest discover playground/119_reflection_probe_choice/tests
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

import reflection_probe_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_reflection_probe_choice.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x119_reflection_probe_choice.cpp"
CFG = json.loads((IDEA / "configs" / "reflection_probe_choice.json").read_text(encoding="utf-8"))


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_declared_as_proposed(self):
        self.assertTrue(Q.DECLARED.startswith("PROPOSED 2026-11-13, not yet confirmed by the owner"))

    def test_one_row_per_tier_with_two_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_baseline", "ci_upper_vs_baseline"})

    def test_quality_reported_only(self):
        self.assertIn("Image quality and probe-choice agreement are reported only.", Q.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_are_declared_empty_until_pinned(self):
        for key in ("pins", "tool_sha256"):
            self.assertIn(key, CFG)
        self.assertEqual(CFG["pins"], {})
        self.assertEqual(CFG["tool_sha256"], "")

    def test_recipe(self):
        self.assertEqual((CFG["draws"], CFG["warmup"], CFG["repeats"]), (512, 5, 20))
        self.assertEqual(CFG["train"]["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["seed_probes"], 20261119)

    def test_tool_path_is_the_x119_build(self):
        self.assertEqual(CFG["tool"], "build-variants/x119/bin/nosp_x119_reflection_probe_choice.exe")


class TestSplitContent(unittest.TestCase):
    def test_probes_are_deterministic_and_bounded(self):
        a = Q.split_probes([1.0, 2.0, 3.0], 2.0, 8, 20261119)
        b = Q.split_probes([1.0, 2.0, 3.0], 2.0, 8, 20261119)
        np.testing.assert_array_equal(a[0], b[0])
        np.testing.assert_array_equal(a[1], b[1])
        self.assertEqual(a[0].shape, (8, 3))
        self.assertTrue(((a[1] >= 0.5) & (a[1] <= 1.0)).all())  # 0.25 to 0.5 unit radii, unit radius 2
        self.assertTrue((np.abs(a[0] - np.array([1.0, 2.0, 3.0])) <= 0.6 * 2.0 + 1e-12).all())

    def test_probes_reject_bad_input(self):
        with self.assertRaises(ValueError):
            Q.split_probes([0, 0, 0], 0.0, 4, 1)
        with self.assertRaises(ValueError):
            Q.split_probes([0, 0, 0], 1.0, 0, 1)

    def test_atlas_shape_dtype_and_determinism(self):
        a = Q.split_probe_atlas(3, 16, 20261119)
        self.assertEqual(a.shape, (16, 3 * 16, 4))
        self.assertEqual(a.dtype, np.uint8)
        self.assertTrue((a[..., 3] == 255).all())
        np.testing.assert_array_equal(a, Q.split_probe_atlas(3, 16, 20261119))


class TestBaseline(unittest.TestCase):
    POS = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [5.0, 0.0, 0.0]])
    RAD = np.array([1.0, 1.0, 1.0])

    def test_two_containing_probes_blend(self):
        c = Q.baseline_choice([[0.25, 0.0, 0.0]], self.POS, self.RAD)
        self.assertEqual(int(c["samples"][0]), 2)
        self.assertEqual((int(c["probe0"][0]), int(c["probe1"][0])), (0, 1))
        self.assertAlmostEqual(float(c["weight0"][0]), 0.75)  # d1 = 0.25, d2 = 0.75: weight to the nearer is d2/(d1+d2)

    def test_one_containing_probe_is_one_sample(self):
        c = Q.baseline_choice([[4.5, 0.0, 0.0]], self.POS, self.RAD)
        self.assertEqual(int(c["samples"][0]), 1)
        self.assertEqual(int(c["probe0"][0]), 2)

    def test_none_containing_takes_the_nearest(self):
        # The camera at x = 4 is 1 from probe 2 and outside every radius of 0.5: the nearest probe overall, one sample.
        c = Q.baseline_choice([[4.0, 0.0, 0.0]], self.POS, np.array([0.5, 0.5, 0.5]))
        self.assertEqual(int(c["samples"][0]), 1)
        self.assertEqual(int(c["probe0"][0]), 2)

    def test_equal_distances_tie_to_the_lower_index(self):
        c = Q.baseline_choice([[3.0, 0.0, 0.0]], self.POS, np.array([0.5, 0.5, 0.5]))
        self.assertEqual(int(c["probe0"][0]), 1)  # probes 1 and 2 are both 2 away; the lower index wins

    def test_radii_must_be_positive(self):
        with self.assertRaises(ValueError):
            Q.baseline_choice([[0.0, 0.0, 0.0]], self.POS, np.array([1.0, 0.0, 1.0]))


class TestLearnedAndLabels(unittest.TestCase):
    def test_learned_choice_is_argmax_one_sample(self):
        c = Q.learned_choice(np.array([[0.1, 0.9, -1.0], [2.0, 0.0, 0.0]]))
        np.testing.assert_array_equal(c["probe0"], [1, 0])
        np.testing.assert_array_equal(c["samples"], [1, 1])
        np.testing.assert_array_equal(c["weight0"], [1.0, 1.0])

    def test_label_is_the_measured_argmin_ties_low(self):
        np.testing.assert_array_equal(Q.label_from_errors(np.array([[3.0, 1.0, 1.0], [0.5, 2.0, 0.1]])), [1, 2])

    def test_label_rejects_non_finite(self):
        with self.assertRaises(ValueError):
            Q.label_from_errors(np.array([[np.nan, 1.0]]))

    def test_agreement_share(self):
        a = {"probe0": np.array([0, 1, 2, 2])}
        b = {"probe0": np.array([0, 0, 2, 1])}
        self.assertAlmostEqual(Q.agreement(a, b), 0.5)

    def test_direction_sums_by_id(self):
        out = Q.direction_sums([1.0, 2.0, 3.0], [7, 5, 7], [5, 7, 9])
        np.testing.assert_allclose(out, [2.0, 4.0, 0.0])


class TestFiles(unittest.TestCase):
    def test_choice_round_trip(self):
        choice = {"samples": np.array([1, 2]), "probe0": np.array([3, 0]), "probe1": np.array([3, 4]),
                  "weight0": np.array([1.0, 0.25])}
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_choice(Path(tmp) / "c.csv", choice)
            back = Q.read_choice(path)
        for key in choice:
            np.testing.assert_allclose(back[key], choice[key])

    def test_choice_rejects_bad_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("view,samples,probe0,probe1,weight0\n0,3,0,0,1.0\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_choice(path)

    def test_label_errors_need_every_pair_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            path.write_text("view,probe,error\n0,0,1.5\n0,1,2.5\n1,0,0.5\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_label_errors(path, 2, 2)
            path.write_text("view,probe,error\n0,0,1.5\n0,1,2.5\n1,0,0.5\n1,1,0.25\n", encoding="utf-8")
            np.testing.assert_allclose(Q.read_label_errors(path, 2, 2), [[1.5, 2.5], [0.5, 0.25]])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), probes_stage(), labels_stage(), train_stage(), "
                      "choices_stage(), draw_stage(),", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_tool_has_both_modes_and_the_probe_fetch(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "labels", "texture0", "--reference", "_draw.csv", "_labels.csv", "x97_gl_timer.hpp"):
            self.assertIn(needle, text)
        self.assertNotIn("nosp_x97", text.replace("x97_gl_timer", ""))


if __name__ == "__main__":
    unittest.main()
