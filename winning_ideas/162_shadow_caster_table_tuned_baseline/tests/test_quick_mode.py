"""
Idea 162: quick mode times ONE real tier mesh (quick_mesh = T100k_1 of idea 109's full run). These tests check the quick
subset of its held-out poses on the real files (skipped when idea 109's full run is absent), the paired order of the A/A
control in the tool's source, and the quick configuration. No flow is run.
Run: python -m pytest -q playground/162_shadow_caster_table_frustum/tests/test_quick_mode.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

CFG = json.loads((IDEA / "configs" / "shadow_table.json").read_text(encoding="utf-8"))
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x162_shadow_table.cpp"
FULL = CFG["source_runs"]["full"]
STATE = REPO / FULL["root"] / "state.json"


def _full_state():
    return json.loads(STATE.read_text(encoding="utf-8"))["stages"]


class QuickConfig(unittest.TestCase):
    def test_quick_uses_one_real_tier_mesh_and_the_full_run_only(self):
        self.assertEqual(CFG["quick_mesh"], "T100k_1")
        self.assertEqual(sorted(CFG["source_runs"]), ["full"])

    def test_quick_plan_stays_under_the_limit_and_the_held_out_subset_is_small(self):
        self.assertLessEqual(float(CFG["quick_max_min"]), 5.0)
        self.assertLess(int(CFG["quick_directions_heldout"]), 64)
        self.assertGreater(float(CFG["quick_planning"]["draw_frame_triangle_s"]), 1.4e-10)

    def test_the_tool_pairs_the_control_arms_in_the_draw_loop(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("bool PairedRoundOrder(", text)
        self.assertIn("PairedRoundOrder(rng, order, controlA, controlB, (r & 1) == 0, last)", text)
        self.assertIn("control_pair_split_rounds", text)
        self.assertIn("the paired order keeps the control pair adjacent and alternating", text)


@unittest.skipUnless(STATE.is_file(), "idea 109's full run is not on disk")
class QuickSubset(unittest.TestCase):
    def test_the_subset_keeps_the_first_directions_of_both_shells_with_their_labels(self):
        import run_flow as RF  # noqa: E402

        mesh = CFG["quick_mesh"]
        st = _full_state()
        root = Path(FULL["root"])
        groups = int(st["tree"]["outputs"]["groups"][mesh]["groups"])
        lights_rel = (root / st["poses"]["outputs"]["poses"][mesh]["lights"]["heldout"]).as_posix()
        visible_rel = (root / st["labels"]["outputs"]["labels"][mesh]["heldout"]).as_posix()
        info = {"heldout_lights": lights_rel, "heldout_visible": visible_rel, "groups": groups, "heldout_poses": 128,
                "triangles": 1, "tier": "T100k"}
        keep = int(CFG["quick_directions_heldout"])
        with tempfile.TemporaryDirectory() as tmp:
            ctx = types.SimpleNamespace(p={"heldout_dirs": keep}, stage_dir=Path(tmp))
            sub = RF._quick_subset(ctx, mesh, info)
            self.assertEqual(sub["heldout_poses"], 2 * keep)
            self.assertEqual(sub["heldout_lights_full"], lights_rel)
            # the subset is repo-relative, like the full run's paths, and readable from the repo
            lines = (REPO / sub["heldout_lights"]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines) - 1, 2 * keep)
            poses = [int(x.split(",")[0]) for x in lines[1:]]
            self.assertEqual(poses, list(range(2 * keep)))
            dirs = sorted({int(x.split(",")[3]) for x in lines[1:]})
            self.assertEqual(dirs, list(range(keep)))
            shells = [x.split(",")[2] for x in lines[1:]]
            self.assertEqual(shells[:keep], ["1.25"] * keep)
            self.assertEqual(shells[keep:], ["1.75"] * keep)
            # the labels: the kept rows of idea 109's visible mask, in the same order
            full_mask = np.fromfile(REPO / visible_rel, np.uint8).reshape(128, groups)
            kept_mask = np.fromfile(REPO / sub["heldout_visible"], np.uint8).reshape(2 * keep, groups)
            expect = np.vstack([full_mask[:keep], full_mask[64:64 + keep]])
            np.testing.assert_array_equal(kept_mask, expect)


if __name__ == "__main__":
    unittest.main()
