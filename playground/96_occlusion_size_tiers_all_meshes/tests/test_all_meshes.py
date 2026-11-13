"""
Idea 96: the gate, the config, the pins and the stage list. No binaries are run; the flow module is read as text and the
pinned files are hashed.
Run: python -m unittest discover playground/96_occlusion_size_tiers_all_meshes/tests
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

import tiers_core as T  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_occlusion_size_tiers_all_meshes.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CFG = json.loads((IDEA / "configs" / "all_meshes.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(T.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(T.GATE_SPEC.to_dict(), T.GATE), [])

    def test_no_hole_demotion(self):
        self.assertIn("demotion is not applied", T.GATE)
        self.assertNotIn("not demoted", T.GATE)

    def test_one_row_per_tier(self):
        self.assertEqual(T.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in T.GATE_SPEC.criteria}, {"median_ratio_vs_backface", "ci_upper_vs_backface"})


class TestConfig(unittest.TestCase):
    def test_every_pin_filled_and_current(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins.update(run["mask_pins"])
        for rel, want in pins.items():
            with self.subTest(rel=rel):
                self.assertTrue(want)
                self.assertEqual(_sha(REPO / rel), want)

    def test_full_run_pins_27_masks(self):
        self.assertEqual(len(CFG["source_runs"]["full"]["mask_pins"]), 27)  # 9 merged meshes x 3 seeds

    def test_idea95_files_pinned(self):
        self.assertIn(CFG["idea95_flow"], CFG["pins"])


class TestFlowText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        for call in ("source_stage()", "inputs_stage()", "F95.check_stage()", "F92.draw_stage()", "F95.score_stage()",
                     "F95.summary_stage()", "ctx.decide_gate("):
            self.assertIn(call, text)

    def test_inputs_keeps_demoted_meshes(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('kept = list(ctx.out["gated"])', text)
        self.assertNotIn("not in demoted", text)


if __name__ == "__main__":
    unittest.main()
