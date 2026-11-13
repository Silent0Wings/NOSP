"""
Idea 98: the gate, the config, the pins, the selection record and the stage list. No binaries are run; the flow module and
the selection script are read as text and the pinned files are hashed.
Run: python -m unittest discover playground/98_occlusion_real_model/tests
"""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import real_core as R  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_real_model.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
SELECT = IDEA / "scripts" / "select_model.py"
CFG = json.loads((IDEA / "configs" / "real_model.json").read_text(encoding="utf-8"))
SELECTION = IDEA / "configs" / "model_selection.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(R.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(R.GATE_SPEC.to_dict(), R.GATE), [])

    def test_one_row(self):
        self.assertEqual(R.GATE_SPEC.min_units, 1)
        self.assertEqual({c.metric for c in R.GATE_SPEC.criteria}, {"ratio_vs_backface", "ci_upper_vs_backface"})

    def test_no_hole_demotion(self):
        self.assertIn("never a demotion", R.GATE)


class TestConfig(unittest.TestCase):
    def test_pins_current(self):
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertTrue(want)
                self.assertEqual(_sha(REPO / rel), want)

    def test_model_matches_the_selection(self):
        chosen = json.loads(SELECTION.read_text(encoding="utf-8"))["chosen"]
        model = CFG["model"]
        self.assertEqual((model["uid"], model["sha256"], model["triangles"], model["closed_triangles"]),
                         (chosen["uid"], chosen["obj_sha256"], chosen["triangles"], chosen["closed_triangles"]))
        self.assertTrue(200_000 <= model["triangles"] <= 300_000)
        self.assertGreaterEqual(model["closed_triangles"] / model["triangles"], 0.5)
        self.assertIn(chosen["license"], ("cc0", "by"))
        self.assertEqual(_sha(REPO / model["path"]), model["sha256"])

    def test_seed(self):
        self.assertEqual(CFG["order_seed"], 20261249)
        self.assertIn("SEED = 20261249", SELECT.read_text(encoding="utf-8"))


class TestFlowText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for call in ("model_stage()", "inputs_stage()", "F95.check_stage()", "F92.draw_stage()", "score_stage()",
                     "summary_stage()", "ctx.decide_gate(", "M79.train_stage()"):
            self.assertIn(call, text)

    def test_no_demotion_no_tier_rule(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("not in demoted", text)
        self.assertNotIn("tier_shortfalls", text)


if __name__ == "__main__":
    unittest.main()
