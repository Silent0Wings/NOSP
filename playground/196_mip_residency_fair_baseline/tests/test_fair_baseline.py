"""
Idea 196: pure and static checks. No build, no run, no random draws, no file outside this idea's folder and the
idea-192 files that the static checks read as text.

    python -m unittest playground/196_mip_residency_fair_baseline/tests/test_fair_baseline.py
"""
from __future__ import annotations

import ast
import json
import re
import unittest
from pathlib import Path
from typing import List, Sequence

IDEA = Path(__file__).resolve().parents[1]
CPP = IDEA / "cpp" / "src" / "nosp_x196_mip_fair.cpp"
FLOW = IDEA / "scripts" / "run_flow.py"
CFG = IDEA / "configs" / "fair_baseline.json"


def reference_plan(scores: Sequence[float], bytes_per_mip: Sequence[float], mips: int, budget: float) -> List[int]:
    """PlanStep's rule written as a full sort: score descending, then the coarser mip (higher index), then the lower entry
    index; scores of zero or less are never kept; an entry that does not fit is skipped."""
    n = len(scores)
    order = sorted(range(n), key=lambda i: (-scores[i], -(i % mips), i))
    plan = [0] * n
    used = 0.0
    for i in order:
        if scores[i] <= 0.0:
            break
        cost = bytes_per_mip[i % mips]
        if used + cost <= budget:
            plan[i] = 1
            used += cost
    return plan


def bucket_plan(scores: Sequence[float], bytes_per_mip: Sequence[float], mips: int, budget: float) -> List[int]:
    """The rule of PlanStepFast in Python: distinct positive values, keys from the highest value down and inside a value
    from the highest mip down, a counting sort that keeps the entry order, then the same budget walk."""
    values = sorted({float(v) for v in scores if v > 0.0})
    if len(values) > 64:
        raise ValueError("more than 64 distinct scores: the C++ tool falls back to PlanStep")
    nv = len(values)
    index_of = {v: k for k, v in enumerate(values)}
    kept = []
    for idx, v in enumerate(scores):
        if v > 0.0:
            mip = idx % mips
            key = (nv - 1 - index_of[float(v)]) * mips + (mips - 1 - mip)
            kept.append((key, idx))
    kept.sort(key=lambda kv: kv[0])  # stable: ascending entry index inside one key
    plan = [0] * len(scores)
    min_cost = min(bytes_per_mip[:mips])
    used = 0.0
    for _, idx in kept:
        if used + min_cost > budget:
            break
        cost = bytes_per_mip[idx % mips]
        if used + cost <= budget:
            plan[idx] = 1
            used += cost
    return plan


def feedback_scores(need: Sequence[int], prev: Sequence[int], coarse: Sequence[float], mips: int) -> List[float]:
    return [3.0 * need[i] + 2.0 * prev[i] + coarse[i % mips] for i in range(len(need))]


class PlanRuleTests(unittest.TestCase):
    def test_tie_goes_to_the_coarser_mip_then_the_lower_index(self) -> None:
        scores = [0.5, 0.5]
        self.assertEqual(reference_plan(scores, [1.0, 1.0], 2, 1.0), [0, 1])
        self.assertEqual(bucket_plan(scores, [1.0, 1.0], 2, 1.0), [0, 1])

    def test_budget_skip_and_score_order(self) -> None:
        scores = [0.9, 0.1, 0.5, 0.0]
        bytes_ = [4.0, 1.0]
        self.assertEqual(reference_plan(scores, bytes_, 2, 5.0), [1, 1, 0, 0])
        self.assertEqual(bucket_plan(scores, bytes_, 2, 5.0), [1, 1, 0, 0])

    def test_zero_scores_are_never_kept(self) -> None:
        scores = [0.0, 0.0, 0.3]
        self.assertEqual(reference_plan(scores, [1.0], 1, 10.0), [0, 0, 1])
        self.assertEqual(bucket_plan(scores, [1.0], 1, 10.0), [0, 0, 1])

    def test_buckets_equal_the_sort_on_feedback_like_scores(self) -> None:
        mips = 8
        n = 400
        need = [(i // 8) % 2 for i in range(n)]
        prev = [(i // 16) % 2 for i in range(n)]
        coarse = [(m + 1) / mips for m in range(mips)]
        scores = feedback_scores(need, prev, coarse, mips)
        bytes_ = [float((128 >> m) * (128 >> m) * 4) for m in range(mips)]
        for budget in (500.0, 3000.0, 9000.0):
            self.assertEqual(bucket_plan(scores, bytes_, mips, budget), reference_plan(scores, bytes_, mips, budget))

    def test_more_than_64_values_is_the_fallback(self) -> None:
        with self.assertRaises(ValueError):
            bucket_plan([float(i + 1) for i in range(65)], [1.0], 1, 100.0)


class StaticTests(unittest.TestCase):
    def setUp(self) -> None:
        self.flow = FLOW.read_text(encoding="utf-8")
        self.cpp = CPP.read_text(encoding="utf-8")
        self.cfg = json.loads(CFG.read_text(encoding="utf-8"))

    def test_gate_text_has_the_phrase(self) -> None:
        self.assertIn("for every tier", self.flow)

    def test_quick_mode_raises_incomplete(self) -> None:
        self.assertIn('raise Incomplete("quick run', self.flow)

    def test_no_direct_decide_call(self) -> None:
        self.assertNotIn("ctx.decide(", self.flow)
        tree = ast.parse(self.flow)
        names = {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
        self.assertNotIn("decide", names)

    def test_banned_word_is_absent_from_every_file(self) -> None:
        for path in IDEA.rglob("*"):
            if path.is_file() and path.suffix in (".py", ".cpp", ".md", ".json", ".bat", ".txt", ".csv", ".h", ".txt"):
                if path.resolve() == Path(__file__).resolve():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                banned = r"\b" + "ag" + "ent"  # the banned word, spelled in two parts so this file does not contain it
                self.assertIsNone(re.search(banned, text, re.IGNORECASE), f"banned word found in {path}")

    def test_timeouts_are_at_least_twice_the_estimates(self) -> None:
        for name, limit in self.cfg["stage_limits"].items():
            self.assertGreaterEqual(limit["timeout_s"], 2 * limit["estimate_s"], name)

    def test_control_limits_are_0_015(self) -> None:
        self.assertEqual(self.cfg["control"]["ratio_limit"], 0.015)
        self.assertEqual(self.cfg["control"]["half_width_limit"], 0.015)

    def test_cpp_has_the_fast_step_and_the_parity_exit(self) -> None:
        self.assertIn("PlanStepFast", self.cpp)
        self.assertIn("CheckFastParity", self.cpp)
        self.assertIn("return 4;", self.cpp)
        self.assertIn('"feedback_fast"', self.cpp)

    def test_every_pin_row_has_one_value_per_role(self) -> None:
        for key, row in self.cfg["pins_per_combo"].items():
            self.assertEqual(len(row), 13, key)


if __name__ == "__main__":
    unittest.main()
