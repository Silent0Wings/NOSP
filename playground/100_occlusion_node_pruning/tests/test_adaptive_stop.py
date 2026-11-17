"""
Idea 100: the opt-in adaptive stop of the draw (owner decision 61 item 6; scripts/adaptive_core.py, the Python twin of
cpp/src/x100_adaptive.hpp). Pure tests on synthetic rounds: the rule stops only with a tight A/A and a clear or a futile
ratio CI, never before the minimum; the futility stop, the warm-up rule, the residency budget and the header record
(owner request 2026-11-16) mirror the tool's. No binary is run.
Run: python -m unittest discover playground/100_occlusion_node_pruning/tests
"""
from __future__ import annotations

import json
import re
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
HPP = (IDEA / "cpp" / "src" / "x100_adaptive.hpp").read_text(encoding="utf-8")
TOOL = (IDEA / "cpp" / "src" / "nosp_x100_node_pruning.cpp").read_text(encoding="utf-8")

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


def _sim(rounds, margin=0.01, aa_max=0.005, min_rounds=MIN, futile=AD.DEFAULT_FUTILE_HALF_WIDTH):
    return AD.simulate(rounds, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, aa_max, margin, min_rounds, STEP, MAX,
                       futile)


def _hpp_constant(name):
    """The value of `inline constexpr <type> name = value;` in x100_adaptive.hpp."""
    m = re.search(rf"inline constexpr [\w:]+ {name} = ([0-9.]+);", HPP)
    assert m, name
    return float(m.group(1))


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
            d = AD.stop_decision(med, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, 0.005, 0.01, t, MIN)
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

    def test_ratio_inside_the_margin_never_stops_without_the_futility_stop(self):
        out = _sim(_rounds(0.995), futile=0.0)
        self.assertEqual(out["rounds_used"], MAX)
        self.assertTrue(out["decision"]["aa_ok"])
        self.assertFalse(out["decision"]["ratio_clear"])
        self.assertFalse(out["decision"]["futile"])
        self.assertFalse(out["stopped_futile"])

    # -- the futility stop (owner request 2026-11-16) --------------------------------------------------------------

    def test_a_tight_ratio_inside_the_band_stops_as_futile_at_the_minimum(self):
        out = _sim(_rounds(0.995))
        self.assertEqual(out["rounds_used"], MIN)
        self.assertTrue(out["stopped_early"] and out["stopped_futile"])
        d = out["decision"]
        self.assertEqual(d["reason"], "futile")
        self.assertTrue(d["aa_ok"] and d["futile"] and not d["ratio_clear"])
        self.assertGreaterEqual(d["ratio"]["lower"], 0.99)
        self.assertLessEqual(d["ratio"]["upper"], 1.01)
        self.assertLessEqual(d["ratio"]["half_width"], AD.DEFAULT_FUTILE_HALF_WIDTH)

    def test_futile_never_before_the_minimum(self):
        r = _rounds(1.0)
        for t in range(1, MIN):
            med = {a: np.median(x[:, :t], axis=1) for a, x in r.items()}
            d = AD.stop_decision(med, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, 0.005, 0.01, t, MIN, 0.003)
            self.assertTrue(d["futile"] and d["aa_ok"], "futile here")
            self.assertFalse(d["stop"], f"stopped at {t} rounds, below the minimum {MIN}")
            self.assertEqual(d["reason"], "none")

    def test_futile_needs_a_tight_aa(self):
        out = _sim(_rounds(1.0, aa_spread=0.05))
        self.assertEqual(out["rounds_used"], MAX)
        self.assertFalse(out["stopped_futile"])
        self.assertTrue(out["decision"]["futile"])
        self.assertFalse(out["decision"]["aa_ok"])

    def test_a_ratio_inside_the_band_but_wider_than_the_limit_runs_on(self):
        # The net arms sit 0.6 % above and below 1 by direction: the CI stays inside [0.99, 1.01] but is wider than the
        # tight limit, so more rounds are worth it (the mesh may yet leave the band).
        r = _rounds(1.0)
        sign = np.where(DIR_POS % 2 == 0, -1.0, 1.0)[:, None]
        for a in NETS:
            r[a] = r["backface"] * (1.0 + 0.006 * sign)
        out = _sim(r)
        d = out["decision"]
        self.assertGreaterEqual(d["ratio"]["lower"], 0.99)
        self.assertLessEqual(d["ratio"]["upper"], 1.01)
        self.assertGreater(d["ratio"]["half_width"], AD.DEFAULT_FUTILE_HALF_WIDTH)
        self.assertFalse(d["futile"] or d["stop"])
        self.assertEqual(out["rounds_used"], MAX)

    def test_a_ci_straddling_the_band_edge_is_neither_clear_nor_futile(self):
        out = _sim(_rounds(0.99, noise=0.004))
        d = out["decision"]
        if d["ratio"]["lower"] < 0.99 <= d["ratio"]["upper"]:
            self.assertFalse(d["ratio_clear"] or d["futile"])
            self.assertEqual(out["rounds_used"], MAX)

    def test_clear_and_futile_never_both_hold(self):
        rng = np.random.default_rng(7)
        for i in range(60):
            level = float(rng.uniform(0.97, 1.03))
            out = _sim(_rounds(level, noise=float(rng.uniform(0.0005, 0.01)), seed=i), futile=0.01)
            d = out["decision"]
            self.assertFalse(d["ratio_clear"] and d["futile"], f"level {level}")
            if d["stop"]:
                self.assertEqual(d["reason"], "clear" if d["ratio_clear"] else "futile")

    def test_python_defaults_mirror_the_tool(self):
        self.assertEqual(_hpp_constant("kDefaultFutileHalfWidth"), AD.DEFAULT_FUTILE_HALF_WIDTH)
        self.assertEqual(_hpp_constant("kDefaultRewarmGapMs"), AD.DEFAULT_REWARM_GAP_MS)
        self.assertEqual(_hpp_constant("kDefaultResidentMb"), AD.DEFAULT_RESIDENT_MB)
        self.assertEqual(_hpp_constant("kVidmemReserveMb"), AD.VIDMEM_RESERVE_MB)
        self.assertEqual(_hpp_constant("kBytesPerKeptTriangle"), AD.BYTES_PER_KEPT_TRIANGLE)
        self.assertEqual(AD.BYTES_PER_KEPT_TRIANGLE, int(CFG["bytes_per_triangle"]))
        # The decision has the futility limit as its last argument, and the tool passes it.
        self.assertIn("double futileHalfWidthMax = kDefaultFutileHalfWidth", HPP)
        self.assertIn("static_cast<double>(a.adaptiveFutileHalfWidth));", TOOL)

    # -- the pass costs: warm-up rule and residency (owner request 2026-11-16) ------------------------------------

    def test_warmup_rule(self):
        self.assertTrue(AD.needs_warmup(True, False, 0.0, 1000))
        self.assertTrue(AD.needs_warmup(True, True, 0.0, 1000))
        self.assertTrue(AD.needs_warmup(False, False, 0.0, 1000), "uploaded again: warm up")
        self.assertFalse(AD.needs_warmup(False, True, 15.0, 1000), "resident, no gap: skip")
        self.assertFalse(AD.needs_warmup(False, True, 1000.0, 1000), "a gap equal to the limit: skip")
        self.assertTrue(AD.needs_warmup(False, True, 1000.5, 1000), "a stall or pause: warm up again")
        self.assertTrue(AD.needs_warmup(False, True, float("nan"), 1000), "an unknown gap: warm up")
        # The tool's visit asks the same rule, with `reuse` (a later visit of a resident view) as `resident`.
        self.assertIn("NeedsWarmup(firstVisit, reuse, info.gapMs, static_cast<double>(a.adaptiveRewarmGapMs))", TOOL)

    def test_residency_budget_and_greedy_take(self):
        mb = 1024 * 1024
        self.assertEqual(AD.resident_budget_bytes(6144, -1), 6144 * mb)
        self.assertEqual(AD.resident_budget_bytes(6144, 16000), 6144 * mb)
        self.assertEqual(AD.resident_budget_bytes(6144, 3048), 2024 * mb)
        self.assertEqual(AD.resident_budget_bytes(6144, 900), 0)
        self.assertEqual(AD.resident_budget_bytes(0, 16000), 0)
        self.assertEqual(AD.take_resident([60, 50, 40, 1], 100), [True, False, True, False])
        self.assertEqual(AD.take_resident([1, 2], 0), [False, False])

    def test_rounds_drawn_resident_vs_reuploaded(self):
        # Run to the maximum (4 passes 8, 12, 16, 20): 20 timed rounds either way; resident: 5 warm-up rounds and one
        # upload, against 4 x 5 warm-up rounds and 4 uploads before.
        old = AD.rounds_drawn(4, 8, 4, 20, 5, resident=False)
        new = AD.rounds_drawn(4, 8, 4, 20, 5, resident=True)
        self.assertEqual((old["timed"], old["warmup"], old["total"], old["uploads"]), (20, 20, 40, 4))
        self.assertEqual((new["timed"], new["warmup"], new["total"], new["uploads"]), (20, 5, 25, 1))
        # The fixed-rounds run (one pass of 20) is 25 rounds: a resident adaptive run never draws more.
        self.assertEqual(AD.rounds_drawn(1, 20, 4, 20, 5, resident=True)["total"], 25)
        # A stop at the minimum is 13 rounds; one re-warm after a gap adds 5.
        self.assertEqual(AD.rounds_drawn(1, 8, 4, 20, 5, resident=True)["total"], 13)
        self.assertEqual(AD.rounds_drawn(3, 8, 4, 20, 5, resident=True, rewarms=1)["total"], 26)

    def test_default_path_is_the_recorded_single_pass(self):
        # Without --adaptive: one pass, every visit a first visit (warm-up and uploads as before), no clock reads, and
        # the shared `gpu` slots; the adaptive header lines are written only under `if (a.adaptive)`.
        self.assertIn(": std::vector<std::uint32_t>{ a.repeats };", TOOL)
        self.assertIn("const bool reuse = !firstVisit && isResident[r];", TOOL)
        self.assertIn("ShuffleIndices(uploadRng, uploadOrder);", TOOL)
        self.assertIn("const std::int64_t vidmemFreeMb = a.adaptive ? FreeVidmemMb() : -1;", TOOL)
        self.assertEqual(TOOL.count("nosp::x100::TakeResident(viewBytes"), 1)
        self.assertIn("if (a.adaptive) {\n                    std::uint64_t viewBytes = 0;", TOOL)
        self.assertIn("if (a.adaptive) {\n                lastGpuEnd = std::chrono::steady_clock::now();", TOOL)

    def test_stops_at_the_first_pass_where_both_hold(self):
        r = _rounds(1.0, noise=0.0005)
        # The net arms read 1.0 in the first 8 rounds and 0.8 after: the medians reach 0.9 only once 8 of the rounds
        # are at 0.8, at 16 rounds.
        for a in NETS:
            r[a][:, MIN:] *= 0.8
        out = _sim(r, futile=0.0)
        self.assertEqual(out["rounds_used"], 16)
        self.assertEqual(out["passes"], 3)
        # With the futility stop on, the same mesh stops at the first pass: its first 8 rounds read a tight 1.0. The
        # stop assumes no drift within one mesh's sitting (the rounds of one view are interleaved and back to back).
        out = _sim(r)
        self.assertEqual((out["rounds_used"], out["decision"]["reason"]), (MIN, "futile"))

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
        self.assertFalse(AD.stop_decision(med, NETS, "backface", DIR_POS, DIRS, DRAWS, 0.95, 0.005, 0.01, 20, 8)["stop"])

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
            custom = AD.tool_arguments({**CFG, "adaptive_min_rounds": 8, "adaptive_step": 4, "adaptive_margin": 0.01,
                                        "adaptive_futile_half_width": 0, "adaptive_rewarm_gap_ms": 250,
                                        "adaptive_resident_mb": 0}, files, NETS, "backface")
        self.assertEqual(args[0], "--adaptive")
        self.assertEqual(args[args.index("--adaptive-futile-half-width") + 1], "0.003")
        self.assertEqual(args[args.index("--adaptive-rewarm-gap-ms") + 1], "1000")
        self.assertEqual(args[args.index("--adaptive-resident-mb") + 1], "6144")
        self.assertEqual(custom[custom.index("--adaptive-futile-half-width") + 1], "0")
        self.assertEqual(custom[custom.index("--adaptive-rewarm-gap-ms") + 1], "250")
        self.assertEqual(custom[custom.index("--adaptive-resident-mb") + 1], "0")
        for flag in ("--adaptive-futile-half-width", "--adaptive-rewarm-gap-ms", "--adaptive-resident-mb"):
            self.assertIn(f'"{flag}"', TOOL, f"the tool knows {flag}")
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
        self.assertEqual(rec["stop_reason"], "unknown")  # an older tool's header: no reason, no pass lists
        self.assertNotIn("pass_rounds", rec)

    def test_header_record_pass_costs_and_futile(self):
        h = {"adaptive": "1", "rounds_used": "12", "adaptive_passes": "2", "adaptive_stopped_early": "1",
             "adaptive_aa_half_width": "0.001", "adaptive_ci_lower": "0.995", "adaptive_ci_upper": "0.999",
             "adaptive_stopped_futile": "1", "adaptive_stop_reason": "futile",
             "adaptive_resident_views": "108", "adaptive_resident_mb": "2810.5",
             "adaptive_pass_rounds": "8,12", "adaptive_pass_warmup": "1,0", "adaptive_pass_warmed_views": "108,0",
             "adaptive_pass_uploaded_views": "108,0", "adaptive_pass_max_gap_ms": "0.0,14.2"}
        rec = AD.header_record(h, 20, 8)
        self.assertTrue(rec["stopped_futile"])
        self.assertEqual(rec["stop_reason"], "futile")
        self.assertEqual(rec["pass_rounds"], [8, 12])
        self.assertEqual(rec["pass_warmup"], [True, False])
        self.assertEqual(rec["pass_warmed_views"], [108, 0])
        self.assertEqual(rec["pass_uploaded_views"], [108, 0])
        self.assertEqual(rec["pass_max_gap_ms"], [0.0, 14.2])
        self.assertEqual((rec["resident_views"], rec["resident_mb"]), (108, 2810.5))
        with self.assertRaises(ValueError):
            AD.header_record({**h, "adaptive_pass_warmup": "1"}, 20, 8)  # one value short
        with self.assertRaises(ValueError):
            AD.header_record({**h, "adaptive_pass_rounds": "8,16"}, 20, 8)  # the last pass is not rounds_used
        with self.assertRaises(ValueError):
            AD.header_record({**h, "adaptive_pass_warmup": "0,0"}, 20, 8)  # the first pass always warms up
        # The tool writes every key header_record reads.
        for key in ("adaptive_stopped_futile=", "adaptive_stop_reason=", "adaptive_resident_views=",
                    "adaptive_resident_mb=", "adaptive_pass_rounds=", "adaptive_pass_warmup=",
                    "adaptive_pass_warmed_views=", "adaptive_pass_uploaded_views=", "adaptive_pass_max_gap_ms="):
            self.assertIn(key, TOOL)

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
