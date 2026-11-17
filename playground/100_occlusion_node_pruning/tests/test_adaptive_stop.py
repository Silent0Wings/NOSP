"""
Idea 100: the opt-in adaptive stop of the draw (owner decision 61 item 6; scripts/adaptive_core.py, the Python twin of
cpp/src/x100_adaptive.hpp). Pure tests on synthetic rounds: the rule stops only when both conditions hold, never before
the minimum, and the default config keeps the recorded runs' fixed rounds. No binary is run.
Run: python -m unittest discover playground/100_occlusion_node_pruning/tests
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import adaptive_core as AD  # noqa: E402

CFG = json.loads((IDEA / "configs" / "node_pruning.json").read_text(encoding="utf-8"))
RUN_FLOW = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")

VIEWS, DIRS, MAX, MIN, STEP = 12, 4, 20, 8, 4
DIR_POS = np.repeat(np.arange(DIRS), VIEWS // DIRS)
DRAWS = np.random.default_rng(20261109).integers(0, DIRS, size=(2000, DIRS))
NETS = ["net_seed1", "net_seed2"]


def _rounds(net_level, aa_spread=0.0, noise=0.002, seed=5):
    """(views, MAX) samples per arm: every arm around 1000 ns per draw times its level, with small multiplicative
    noise; full_b differs from full by +-aa_spread by direction (a wide A/A when aa_spread is large)."""
    rng = np.random.default_rng(seed)
    base = 1000.0 * (1.0 + 0.1 * DIR_POS)[:, None] * np.ones((VIEWS, MAX))

    def arm(level):
        return base * np.asarray(level, np.float64) * (1.0 + noise * rng.standard_normal((VIEWS, MAX)))

    sign = np.where(DIR_POS % 2 == 0, -1.0, 1.0)[:, None]
    return {"full": arm(1.0), "full_b": arm(1.0 + aa_spread * sign), "backface": arm(1.0),
            "net_seed1": arm(net_level), "net_seed2": arm(net_level)}


def _sim(rounds, margin=0.01, aa_max=0.005, min_rounds=MIN):
    return AD.simulate(rounds, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, aa_max, margin, min_rounds, STEP, MAX)


class AdaptiveStop(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(AD.schedule(8, 4, 20), [8, 12, 16, 20])
        self.assertEqual(AD.schedule(8, 5, 20), [8, 13, 18, 20])
        self.assertEqual(AD.schedule(8, 4, 3), [3])
        self.assertEqual(AD.schedule(8, 0, 10), [8, 9, 10])
        self.assertEqual(AD.schedule(8, 4, 0), [])

    def test_clear_win_with_tight_aa_stops_at_the_minimum(self):
        out = _sim(_rounds(0.8))
        self.assertEqual(out["rounds_used"], MIN)
        self.assertTrue(out["stopped_early"])
        self.assertTrue(out["decision"]["aa_ok"] and out["decision"]["ratio_clear"])

    def test_clear_loss_stops_too(self):
        out = _sim(_rounds(1.2))
        self.assertEqual(out["rounds_used"], MIN)
        self.assertGreater(out["decision"]["ratio"]["lower"], 1.01)

    def test_never_before_the_minimum(self):
        r = _rounds(0.8)
        for t in range(1, MIN):
            med = {a: np.median(x[:, :t], axis=1) for a, x in r.items()}
            d = AD.decide(med, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, 0.005, 0.01, t, MIN)
            self.assertTrue(d["aa_ok"] and d["ratio_clear"], "both conditions hold here")
            self.assertFalse(d["stop"], f"stopped at {t} rounds, below the minimum {MIN}")
        # A minimum above the maximum: one pass of the maximum, nothing earlier.
        self.assertEqual(_sim(r, min_rounds=50)["rounds_used"], MAX)

    def test_wide_aa_never_stops(self):
        out = _sim(_rounds(0.8, aa_spread=0.05))
        self.assertEqual(out["rounds_used"], MAX)
        self.assertFalse(out["stopped_early"])
        self.assertFalse(out["decision"]["aa_ok"])
        self.assertTrue(out["decision"]["ratio_clear"])

    def test_ratio_inside_the_margin_never_stops(self):
        out = _sim(_rounds(0.995))
        self.assertEqual(out["rounds_used"], MAX)
        self.assertTrue(out["decision"]["aa_ok"])
        self.assertFalse(out["decision"]["ratio_clear"])

    def test_stops_at_the_first_pass_where_both_hold(self):
        r = _rounds(1.0, noise=0.0005)
        # The net arms read 1.0 in the first 8 rounds and 0.8 after: the medians reach 0.9 only once 8 of the rounds
        # are at 0.8, at 16 rounds.
        for a in NETS:
            r[a][:, MIN:] *= 0.8
        out = _sim(r)
        self.assertEqual(out["rounds_used"], 16)
        self.assertEqual(out["passes"], 3)

    def test_ratio_matches_the_score_statistic(self):
        r = _rounds(0.8)
        med = {a: np.median(x, axis=1) for a, x in r.items()}
        ci = AD.worst_ratio_ci([med[a] for a in NETS], med["backface"], DIR_POS, DIRS, DRAWS, 0.95)
        sums = {a: np.bincount(DIR_POS, med[a], DIRS) for a in med}
        self.assertAlmostEqual(ci["point"], max(sums[a].sum() / sums["backface"].sum() for a in NETS), places=12)
        res = np.max([sums[a][DRAWS].sum(axis=1) / sums["backface"][DRAWS].sum(axis=1) for a in NETS], axis=0)
        lo, hi = np.percentile(res, [2.5, 97.5])
        self.assertAlmostEqual(ci["lower"], lo, places=12)
        self.assertAlmostEqual(ci["upper"], hi, places=12)

    def test_nan_and_bad_denominator_never_stop(self):
        r = _rounds(0.8)
        med = {a: np.median(x, axis=1) for a, x in r.items()}
        med["backface"] = med["backface"].copy()
        med["backface"][0] = np.nan
        self.assertFalse(AD.decide(med, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, 0.005, 0.01, 20, 8)["stop"])

    def test_direction_positions(self):
        self.assertEqual(AD.direction_positions([30, 10, 20, 10], [10, 20, 30]).tolist(), [2, 0, 1, 0])
        with self.assertRaises(ValueError):
            AD.direction_positions([10, 40], [10, 40, 50])
        with self.assertRaises(ValueError):
            AD.direction_positions([10, 99], [10])

    def test_tool_inputs_and_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = AD.write_inputs(Path(tmp), DIR_POS, DRAWS[:3])
            raw = np.frombuffer(files["boot"].read_bytes(), "<i4")
            self.assertEqual(raw[:2].tolist(), [3, DIRS])
            self.assertEqual(raw[2:].reshape(3, DIRS).tolist(), DRAWS[:3].tolist())
            self.assertEqual([int(x) for x in files["dirs"].read_text().split()], DIR_POS.tolist())
            args = AD.tool_arguments({**CFG, "adaptive_min_rounds": 8, "adaptive_step": 4, "adaptive_margin": 0.01},
                                     files, NETS, "backface")
        self.assertEqual(args[0], "--adaptive")
        self.assertEqual(args[args.index("--adaptive-num") + 1], "net_seed1,net_seed2")
        self.assertEqual(args[args.index("--adaptive-aa-half-width") + 1], "0.005")
        with self.assertRaises(ValueError):
            AD.write_inputs(Path(tempfile.gettempdir()), DIR_POS, np.array([[0, 9]]))

    def test_header_record(self):
        h = {"adaptive": "1", "rounds_used": "12", "adaptive_passes": "2", "adaptive_stopped_early": "1",
             "adaptive_aa_half_width": "0.001", "adaptive_ci_lower": "0.8", "adaptive_ci_upper": "0.85"}
        rec = AD.header_record(h, 20, 8)
        self.assertEqual((rec["rounds_used"], rec["passes"], rec["stopped_early"]), (12, 2, True))
        with self.assertRaises(ValueError):
            AD.header_record({"rounds_used": "12"}, 20, 8)
        with self.assertRaises(ValueError):
            AD.header_record({**h, "rounds_used": "5"}, 20, 8)
        self.assertEqual(AD.header_record({**h, "rounds_used": "3"}, 3, 8)["rounds_used"], 3)  # quick: max below min

    def test_config_adaptive_is_a_bool_and_keeps_the_maximum(self):
        self.assertIsInstance(CFG["adaptive"], bool)  # owner item 64 (2026-11-16): on by default for the coming runs
        self.assertEqual(int(CFG["draws"]), 512)
        self.assertEqual(int(CFG["repeats"]), 20)
        self.assertLess(int(CFG["adaptive_min_rounds"]), int(CFG["repeats"]))
        self.assertGreater(int(CFG["adaptive_step"]), 0)
        self.assertIn("if adaptive_on():", RUN_FLOW)

    def test_draw_stage_uses_the_guard_and_the_done_list(self):
        self.assertIn('thermal.between(f"draw: before {m}")', RUN_FLOW)
        self.assertIn("done = ctx.done_list()", RUN_FLOW)
        self.assertIn("done.mark(m, drawn[m]", RUN_FLOW)


if __name__ == "__main__":
    unittest.main()
