"""
Idea 159: the score and summary stages run on the REAL files of the last quick run (playground/_output/159_part_lod_table/
quick, read through its state.json). A second crash in those stages shows here. Skipped when the quick run is absent.
Only Incomplete counts as a clean end (the A/A block of the score, the undeclared gate of the summary); any other error is
a bug. Run: python -m pytest -q playground/159_part_lod_table/tests/test_quick_files.py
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

QUICK = REPO / "playground" / "_output" / "159_part_lod_table" / "quick"
STATE = QUICK / "state.json"
STAGE_ORDER = ["source", "tool", "poses", "estimate", "labels", "table", "best_case", "draw"]


def _real_context(stage_dir: Path):
    import run_flow as RF  # noqa: E402
    from pipeline import Context  # noqa: E402

    ctx = Context(IDEA, "quick", RF.PARAMS.resolve(True), None)
    state = json.loads(STATE.read_text(encoding="utf-8"))
    for name in STAGE_ORDER:
        ctx.out.update(state["stages"][name]["outputs"])
    ctx.stage_dir = stage_dir
    return RF, ctx


@unittest.skipUnless(STATE.is_file(), "the quick run of idea 159 is not on disk")
class QuickFiles(unittest.TestCase):
    def test_estimate_basis_reads_the_finished_quick_stages(self):
        import table_core as Q  # noqa: E402

        state = json.loads(STATE.read_text(encoding="utf-8"))["stages"]
        names = ["labels", "table", "best_case", "draw"]
        work, seconds = Q.quick_basis(state, names)
        self.assertEqual(sorted(seconds), sorted(names))
        # the state rounds stage seconds to 0.1 s: the CPU merge (table) records 0.0 s and is only checked >= 0
        for n in names:
            self.assertTrue(np.isfinite(seconds[n]) and seconds[n] >= 0.0)
        for n in ("labels", "best_case", "draw"):
            self.assertGreater(seconds[n], 0.0)

    def test_frame_rows_carry_the_sum_of_the_parts_on_the_real_csv(self):
        import run_flow as RF  # noqa: E402

        _, ctx = _real_context(Path(tempfile.mkdtemp()))
        drawn = ctx.out["drawn"]["T100k_1"]
        _, rows = RF.read_draw(ctx.root / drawn["draw"])
        frame = RF._frame_rows(rows)
        self.assertEqual(len(frame), len(rows))
        for r in frame:
            self.assertIn("frame_sum_ns", r)
            # the frame is the longer side plus the lookup; the sum is the parts: frame <= sum always
            self.assertLessEqual(r["median_ns"], r["frame_sum_ns"] + 1e-6)
            self.assertTrue(np.isfinite(r["frame_sum_ns"]))

    def test_score_and_summary_stages_run_on_the_real_quick_files(self):
        import run_flow as RF  # noqa: E402
        from pipeline import Incomplete  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            score_dir = Path(tmp) / "score"
            score_dir.mkdir()
            _, ctx = _real_context(score_dir)
            try:
                RF.score_stage().fn(ctx)
            except Incomplete as exc:
                # the only clean stop of the score: the pooled A/A control of the quick run failed
                self.assertIn("BLOCKED", str(exc))
            scores_path = score_dir / "scores.json"
            self.assertTrue(scores_path.is_file(), "the score stage wrote no scores.json")
            data = json.loads(scores_path.read_text(encoding="utf-8"))
            self.assertTrue(data["units"], "no tier in scores.json")
            for unit, u in data["units"].items():
                for key in ("gate", "vs_full", "control"):
                    self.assertTrue(np.isfinite(u[key]["median"]), f"{unit}: {key} median is not finite")

            # the summary reads best_case.json under the run root and writes under its stage folder: a temp root
            # holds a copy of the file, so the real quick folder is not touched
            root = Path(tmp) / "root"
            (root / "07_best_case").mkdir(parents=True)
            (root / "07_best_case" / "best_case.json").write_bytes(
                (QUICK / ctx.out["best_case"]["file"]).read_bytes())
            summary_dir = root / "09_summary"
            summary_dir.mkdir()
            ctx.root = root
            ctx.out["tier_scores"] = str(scores_path)
            ctx.stage_dir = summary_dir
            try:
                RF.summary_stage().fn(ctx)
            except Incomplete as exc:
                # the quick run is never a verdict: the gate is not declared
                self.assertIn("gate not declared", str(exc))
            report = summary_dir / "gate_summary.md"
            self.assertTrue(report.is_file(), "the summary stage wrote no gate_summary.md")
            self.assertIn("lookup p50", report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
