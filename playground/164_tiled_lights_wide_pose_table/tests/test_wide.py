"""Idea 164: the pure rules of binned_core (the face frame and the pole cells, the conservative lists at the pole, the memory
and estimate rules, the coverage guard, the gate with two baselines and its pass / fail / missed-pair / CI cases, the
worst-seed statistic, the reported arms, the plain arm's rows, the config pins and the declared gate). No tool is run and
nothing is timed: the C++ tool's own checks (its --self-check, poles included) are run by the main session after the build."""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(REPO / "tools" / "runq"))

import binned_core as C  # noqa: E402
import reported_arms as RA  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "tiled_wide_pose_table.json").read_text(encoding="utf-8"))
W, H, TILE = 256, 128, 32
SPEC = {"per_side": 4, "bands": 2, "angle_cells": 3, "lo": math.log(6.0), "hi": math.log(9.0), "amax": 0.55, "fovy": 45.0}
RADIUS = 1.0


def _pole_cells(spec):
    """Keys of the top and bottom cube faces (the cube axis 1)."""
    ps, nb, na = spec["per_side"], spec["bands"], spec["angle_cells"]
    per_cube = nb * na * na
    return [cube * per_cube + r for cube in range(2 * ps * ps, 4 * ps * ps) for r in range(per_cube)]


def _table_lists_of_cell(spec, lights, key, samples, width, height, tile, radius, abs_eps=1e-3, margin=1.1):
    """numpy mirror of the tool's FillTable for one cell (no cap): the centre pose, the lattice of the cell, the growth of
    every light, and the binned lists of the grown lights in the centre pose's frame. Returns the (tiles, lights) mask."""
    e_c, f_c = C.pose_from_cell(spec, RADIUS, key, [0.5] * 5)
    rho_c = float(np.linalg.norm(e_c))
    light_xyz = lights[:, :3]
    centre = C.camera_space(e_c, f_c, light_xyz)
    grids = np.linspace(0.0, 1.0, samples)
    deltas = np.zeros(lights.shape[0])
    for code in np.ndindex(*([samples] * 5)):
        frac = [grids[c] for c in code]
        e_p, f_p = C.pose_from_cell(spec, radius, key, frac)
        k = rho_c / float(np.linalg.norm(e_p))
        proj = C.camera_space(e_p, f_p, light_xyz)
        v = k * proj - centre
        grow = np.linalg.norm(v, axis=1) + np.maximum(0.0, (k - 1.0) * lights[:, 3])
        deltas = np.maximum(deltas, grow)
    add = margin * deltas + abs_eps * radius
    grown = np.column_stack([centre, lights[:, 3] + add])
    tan_y = math.tan(math.radians(float(spec["fovy"])) / 2.0)
    view = {"eye": np.zeros(3), "forward": np.array([0.0, 0.0, 1.0]), "right": np.array([1.0, 0.0, 0.0]),
            "up": np.array([0.0, 1.0, 0.0]), "tan_y": tan_y, "tan_x": tan_y * width / height}
    xn, yn = C.boundary_planes(view, width, height, tile)
    cols = C.slab_sets(xn, grown[:, :3], grown[:, 3])
    rows = C.slab_sets(yn, grown[:, :3], grown[:, 3])
    return (rows[:, None, :] & cols[None, :, :]).reshape(rows.shape[0] * cols.shape[0], grown.shape[0])


def _gate_row(unit, ratio_b, upper_b, ratio_p, upper_p, missed):
    return {"unit": unit, "median_ratio_vs_binned": ratio_b, "ci_upper_vs_binned": upper_b,
            "median_ratio_vs_plain": ratio_p, "ci_upper_vs_plain": upper_p, "missed_pairs": missed}


def _good(unit):
    return _gate_row(unit, 0.80, 0.85, 0.90, 0.95, 0)


class FaceFrameTests(unittest.TestCase):
    def test_tangents_are_orthonormal_and_perpendicular_to_u(self):
        rng = np.random.default_rng(164)
        u = rng.normal(size=(400, 3))
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        extra = np.array([[0, 1, 0], [0, -1, 0], [1e-7, 1, 0], [0, -1, 1e-6], [1e-3, 0.999999, 1e-3]], float)
        u = np.vstack([u, extra / np.linalg.norm(extra, axis=1, keepdims=True)])
        t1, t2, ok = C._tangents(u, C._dominant_axis(u))
        self.assertTrue(bool(ok.all()))
        self.assertTrue(np.allclose(np.linalg.norm(t1, axis=1), 1.0))
        self.assertTrue(np.allclose(np.linalg.norm(t2, axis=1), 1.0))
        self.assertTrue(np.allclose(np.einsum("ij,ij->i", t1, u), 0.0, atol=1e-12))
        self.assertTrue(np.allclose(np.einsum("ij,ij->i", t2, u), 0.0, atol=1e-12))
        self.assertTrue(np.allclose(np.einsum("ij,ij->i", t1, t2), 0.0, atol=1e-12))

    def test_the_pole_is_an_ordinary_cube_cell(self):
        cells = C.cube_cell(np.array([[0.0, 1.0, 0.0], [0.0, -1.0, 0.0]]), 4)
        self.assertTrue(np.all(cells >= 2 * 16) and np.all(cells < 4 * 16))
        self.assertEqual(len(set(cells.tolist())), 2)

    def test_pole_cells_have_poses_and_round_trip_their_keys(self):
        cells = _pole_cells(SPEC)
        rng = np.random.default_rng(7)
        bad = tested = 0
        for key in rng.choice(cells, size=min(120, len(cells)), replace=False):
            try:
                e, f = C.pose_from_cell(SPEC, RADIUS, int(key), rng.uniform(0.001, 0.999, 5))
            except ValueError:
                continue
            tested += 1
            keys = C.pose_key(np.asarray([[*e, *(e + 3.0 * f), 45.0]]), np.zeros(3), RADIUS, SPEC)
            bad += int(int(keys[0]) != int(key))
        self.assertGreater(tested, 100)
        self.assertEqual(bad, 0)

    def test_the_lists_stay_conservative_at_and_near_the_pole(self):
        """Each pole cell's grown lists (the table's rule, mirrored) hold every exact pair of random views of that cell,
        including poses straight above and below the ball and poses just off them."""
        rng = np.random.default_rng(164)
        lights = np.column_stack([rng.uniform(-1.0, 1.0, (36, 3)), rng.uniform(0.05, 0.15, 36)])
        cells = _pole_cells(SPEC)
        chosen = [cells[i] for i in rng.choice(len(cells), size=5, replace=False)] + [cells[0]]
        missed = total = 0
        for key in chosen:
            try:
                table = _table_lists_of_cell(SPEC, lights, int(key), 3, W, H, TILE, RADIUS)
            except ValueError:
                continue
            for _ in range(40):
                try:
                    e, f = C.pose_from_cell(SPEC, RADIUS, int(key), rng.uniform(0.001, 0.999, 5))
                except ValueError:
                    continue
                truth = C.binned_mask([*e, *(e + 3.0 * f), float(SPEC["fovy"])], lights, W, H, TILE)
                missed += int((truth & ~table).sum())
                total += int(truth.sum())
        self.assertGreater(total, 0)
        self.assertEqual(missed, 0)

    def test_views_straight_above_and_below_the_ball_get_a_key(self):
        keys = C.pose_key(np.asarray([[0.0, 7.0, 0.0, 0.0, 0.0, 0.0, 45.0],
                                      [0.0, -7.0, 0.0, 0.0, 0.0, 0.0, 45.0],
                                      [0.0, 0.0, 7.0, 0.0, 0.0, 0.0, 45.0]]), np.zeros(3), RADIUS, SPEC)
        self.assertTrue(np.all(keys >= 0))


class MemoryTests(unittest.TestCase):
    def test_the_memory_formula(self):
        mib = C.table_mib(186624, 0.906, 913)
        self.assertAlmostEqual(mib, 186624 * (8 + 0.906 * (512 + 2 * 913)) / 1048576.0, places=9)
        self.assertGreater(mib, 300.0)
        self.assertLess(C.table_mib(98304, 0.95, 900), 512.0)

    def test_memory_limit_passes_and_fails(self):
        self.assertIsNone(C.memory_problem(400 * 1048576.0, 512.0))
        self.assertIn("MiB", C.memory_problem(600 * 1048576.0, 512.0))


class EstimateTests(unittest.TestCase):
    def test_a_run_scales_with_views_picks_and_arms(self):
        base = C.scaled_run_seconds(100.0, 108, 108, 256, 256, 7, 7)
        self.assertAlmostEqual(base, 100.0, places=9)
        self.assertAlmostEqual(C.scaled_run_seconds(100.0, 108, 108, 256, 512, 7, 7), 200.0, places=9)
        self.assertAlmostEqual(C.scaled_run_seconds(100.0, 108, 54, 256, 256, 7, 7), 50.0, places=9)
        self.assertAlmostEqual(C.scaled_run_seconds(100.0, 108, 108, 256, 256, 7, 14), 200.0, places=9)

    def test_the_estimate_counts_every_timed_arm(self):
        # the tool times 7 arms (binned, binned_b, oracle, plain and the three layouts): a 4-arm run scales by 7 / 4
        self.assertEqual(len(C.ARMS), 7)
        self.assertIn("plain", C.ARMS)
        four = C.scaled_run_seconds(80.0, 108, 108, 256, 256, 4, len(C.ARMS))
        self.assertAlmostEqual(four, 140.0, places=9)

    def test_a_fill_scales_with_its_cells(self):
        self.assertAlmostEqual(C.scaled_fill_seconds(12.0, 82944, 165888), 24.0, places=9)
        with self.assertRaises(ValueError):
            C.scaled_fill_seconds(12.0, 0, 10)

    def test_the_layout_cell_counts_are_the_pre_check_ones(self):
        lay = CFG["layouts"]

        def cells(name):
            x = lay[name]
            return 6 * int(x["per_side"]) ** 2 * int(x["bands"]) * int(x["angle_cells"]) ** 2

        self.assertEqual(cells("table"), 186624)
        self.assertEqual(cells("table_16x4x4"), 98304)
        self.assertEqual(cells("table_narrow148"), 82944)

    def test_full_run_minutes_cover_every_mesh_seed_and_fill(self):
        # 2 meshes, 3 seeds: (3 * 60 + 10) + (3 * 120 + 20) seconds = 570 s = 9.5 min
        minutes = C.estimate_minutes({"A": 60.0, "B": 120.0}, {"A": 10.0, "B": 20.0}, 3)
        self.assertAlmostEqual(minutes, 9.5, places=9)
        with self.assertRaises(ValueError):
            C.estimate_minutes({"A": 1.0}, {"B": 1.0}, 3)

    def test_an_estimate_over_three_hours_stops_loudly_and_names_the_arms_to_drop(self):
        self.assertIsNone(C.estimate_problem(179.0))
        problem = C.estimate_problem(181.0)
        self.assertIsNotNone(problem)
        self.assertIn("OVER 3 HOURS", problem)
        self.assertIn("NOT started", problem)
        self.assertIn("table_narrow148", problem)
        self.assertIn("table_16x4x4", problem)


class GateTests(unittest.TestCase):
    def test_gate_passes_when_every_tier_is_below_one_against_both_baselines(self):
        rows = [_good("T100k"), _good("T250k"), _good("T500k")]
        result = C.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(result.verdict, "PASS")
        self.assertEqual(result.passed, 3)

    def test_gate_fails_when_a_tier_is_not_below_one_against_the_binned_build(self):
        rows = [_good("T100k"), _gate_row("T250k", 1.02, 1.05, 0.90, 0.95, 0), _good("T500k")]
        self.assertEqual(C.GATE_SPEC.evaluate(rows, expected=3).verdict, "FAIL")

    def test_gate_fails_when_a_tier_is_not_below_one_against_the_plain_arm(self):
        rows = [_good("T100k"), _gate_row("T250k", 0.80, 0.85, 1.01, 1.03, 0), _good("T500k")]
        result = C.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(result.verdict, "FAIL")
        self.assertFalse(C.GATE_SPEC.unit_passes(rows[1]))

    def test_the_upper_end_of_the_ci_must_be_below_one_against_each_baseline(self):
        self.assertFalse(C.GATE_SPEC.unit_passes(_gate_row("T100k", 0.90, 0.99, 0.90, 1.01, 0)))
        self.assertFalse(C.GATE_SPEC.unit_passes(_gate_row("T100k", 0.90, 1.01, 0.90, 0.99, 0)))
        self.assertTrue(C.GATE_SPEC.unit_passes(_gate_row("T100k", 0.90, 0.99, 0.90, 0.99, 0)))

    def test_one_missed_pair_fails_the_tier(self):
        rows = [_good("T100k"), _gate_row("T250k", 0.81, 0.86, 0.90, 0.95, 1), _good("T500k")]
        result = C.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(result.verdict, "FAIL")
        self.assertFalse(C.GATE_SPEC.unit_passes(rows[1]))

    def test_too_few_tiers_is_not_a_pass(self):
        self.assertNotEqual(C.GATE_SPEC.evaluate([_good("T100k"), _good("T250k")], expected=3).verdict, "PASS")

    def test_the_declared_gate_sentence_names_the_quantifier_and_both_baselines(self):
        self.assertIn("for every size tier", C.GATE)
        self.assertTrue(C.GATE.startswith("the standard gate with the plain arm as its whole-frame counterpart"))
        self.assertIn("below 1 against the plain arm", C.GATE.replace("AND ", ""))
        self.assertIn("for every size tier", C.GATE_SPEC.quantifier_phrase)
        self.assertEqual(C.GATE_SPEC.to_dict()["quantifier_phrase"], "for every size tier")
        self.assertFalse(C.GATE_SPEC.model_scored)

    def test_the_declared_note_is_the_owner_words(self):
        self.assertEqual(C.DECLARED, "DECLARED by the owner 2026-11-19 (multiple choice: 'Add a plain arm'; the standard gate, "
                                     "PLAYGROUND_RULES sections 16 and 17)")

    def test_coverage_guard(self):
        self.assertIsNone(C.coverage_problem(0.5, 0.5))
        self.assertIsNone(C.coverage_problem(0.94, 0.5))
        self.assertIn("does not cover", C.coverage_problem(0.33, 0.5))
        self.assertIn("does not cover", C.coverage_problem(float("nan"), 0.5))

    def test_unearned_reasons(self):
        self.assertEqual(C.unearned_reasons(0.05, 0.8), [])
        self.assertTrue(C.unearned_reasons(0.25, 0.8))
        self.assertTrue(C.unearned_reasons(0.05, 1.2))


class WorstSeedTests(unittest.TestCase):
    def test_each_mesh_enters_with_its_worst_seed_against_its_own_baseline(self):
        draws = np.tile(np.arange(4), (5, 1))          # every resample is the whole direction set: CI = the point value
        num = {"A": [np.array([1.0, 1.0, 1.0, 1.0]), np.array([2.0, 2.0, 2.0, 2.0])],
               "B": [np.array([1.0, 1.0, 1.0, 1.0])]}
        den = {"A": [np.array([1.0, 1.0, 1.0, 1.0]), np.array([1.0, 1.0, 1.0, 1.0])],
               "B": [np.array([2.0, 2.0, 2.0, 2.0])]}
        out = C.worst_seed_median_ci(num, den, draws, 0.95)
        self.assertAlmostEqual(out["per_mesh"]["A"], 2.0)          # seed 2 is worse: 8 / 4 = 2
        self.assertAlmostEqual(out["per_mesh"]["B"], 0.5)
        self.assertAlmostEqual(out["median"], 1.25)
        self.assertAlmostEqual(out["ci_upper"], 1.25)

    def test_a_zero_baseline_gives_nan(self):
        draws = np.tile(np.arange(2), (3, 1))
        out = C.worst_seed_median_ci({"A": [np.ones(2)]}, {"A": [np.zeros(2)]}, draws, 0.95)
        self.assertTrue(math.isnan(out["median"]))

    def test_seeds_must_pair_with_their_baseline(self):
        draws = np.tile(np.arange(2), (3, 1))
        with self.assertRaises(ValueError):
            C.worst_seed_median_ci({"A": [np.ones(2), np.ones(2)]}, {"A": [np.ones(2)]}, draws, 0.95)


class ArmTests(unittest.TestCase):
    def test_the_plain_arm_is_one_of_the_timed_arms_and_a_path(self):
        self.assertIn("plain", C.ARMS)
        self.assertIn("plain", C.PATHS)
        self.assertEqual(C.ARM_PLAIN, "plain")

    def test_plain_rows_are_read_as_an_arm(self):
        rows = [{"view": v, "arm": "plain", "kept_pairs": 512, "lit_tiles": 4, "missed": 0, "extra": 0, "list_hash": 1,
                 "median_ns": 50.0 + v, "min_ns": 40.0, "path": "plain", "key": -1, "bytes": 0} for v in range(3)]
        stats = C.arm_stats(rows, "plain", 3)
        self.assertEqual(stats["path"], ["plain"] * 3)
        self.assertEqual(list(stats["median"]), [50.0, 51.0, 52.0])

    def test_the_reported_arm_rows_are_valid_and_flag_the_controls(self):
        ratio = {arm: {"T100k": 1.2, "T250k": 1.1, "T500k": 1.0} for arm in C.ARMS}
        rows = C.reported_arm_rows(ratio)
        names = [r["name"] for r in rows]
        self.assertNotIn("table_wide", names)
        self.assertEqual(len(rows), len(C.ARMS) - 1)
        flags = {r["name"]: r["real_method"] for r in rows}
        self.assertFalse(flags["binned_b"])
        self.assertFalse(flags["oracle"])
        self.assertTrue(flags["plain"])
        self.assertTrue(flags["table_narrow148"])
        self.assertEqual(RA.validate({"schema": 1, "gated": C.ARM_GATED, "written_by": "flow", "evidence": "x",
                                      "arms": rows}), [])

    def test_a_missing_reported_arm_is_refused(self):
        with self.assertRaises(ValueError):
            C.reported_arm_rows({"binned": {"T100k": 1.1}})


class TableFileTests(unittest.TestCase):
    def test_a_table_file_with_the_old_magic_is_rejected(self):
        cells = C.cell_count(4, 2, 3)
        head = C._TABLE_HEAD.pack(b"X148", 1, 4, 2, 3, 16, 36, 0, 0.0, 1.0, 0.5, 45.0, 1.0, cells, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.bin"
            path.write_bytes(head + b"\0" * (8 * (cells + 1)))
            with self.assertRaises(ValueError):
                C.read_table(path)

    def test_a_table_file_round_trip_of_the_header(self):
        cells = C.cell_count(4, 2, 3)
        head = C._TABLE_HEAD.pack(b"X164", 1, 4, 2, 3, 16, 36, 0, 0.0, 1.0, 0.5, 45.0, 1.0, cells, 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "new.bin"
            path.write_bytes(head + b"\0" * (8 * (cells + 1)))
            table = C.read_table(path)
            self.assertEqual(table["per_side"], 4)
            self.assertEqual(table["cells"], cells)

    def test_the_writer_stamps_the_magic_the_reader_expects(self):
        src = (IDEA / "cpp" / "src" / "x164_table.cpp").read_text(encoding="utf-8")
        self.assertIn("{ 'X', '1', '6', '4' }", src)
        self.assertNotIn("{ 'X', '1', '4', '8' }", src)


class ConfigTests(unittest.TestCase):
    def test_the_layouts_are_the_pre_check_ones(self):
        lay = CFG["layouts"]
        self.assertEqual((lay["table"]["per_side"], lay["table"]["bands"], lay["table"]["angle_cells"]), (12, 6, 6))
        self.assertEqual(lay["table"]["cap_y_max"], 1.0)
        self.assertEqual((lay["table_16x4x4"]["per_side"], lay["table_16x4x4"]["bands"], lay["table_16x4x4"]["angle_cells"]),
                         (16, 4, 4))
        self.assertEqual(lay["table_narrow148"]["cap_y_max"], 0.7)
        self.assertTrue(all(float(v["max_mb"]) == 512 for v in lay.values()))

    def test_the_gate_is_declared_as_the_owner_chose(self):
        self.assertIs(CFG["declared"], True)
        self.assertEqual(CFG["declared_note"], C.DECLARED)
        self.assertEqual(CFG["reported_arms_gated"], "table_wide")

    def test_the_run_has_no_network_and_no_idea_140_networks(self):
        text = json.dumps(CFG).lower()
        self.assertNotIn("/04_export/", text)
        self.assertNotIn("x140_infer", text)
        self.assertNotIn("onnx", text)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_mesh"], "T100k_1")
        self.assertEqual(CFG["quick_views"], 36)

    def test_the_timing_settings_are_the_full_run_rounds(self):
        self.assertEqual((CFG["warmup"], CFG["repeats"], CFG["inner"]), (5, 20, 512))

    def test_the_gate_and_the_estimate_limits_match_the_brief(self):
        self.assertEqual(float(CFG["estimate_limit_min"]), 180.0)
        self.assertEqual(float(CFG["hit_share_min"]), 0.5)
        self.assertEqual(float(CFG["growth_unearned_max"]), 0.1)
        self.assertEqual(float(CFG["aa_half_width_max"]), 0.005)
        self.assertEqual(CFG["renderer_required"], "RTX 3080")

    def test_the_estimate_reads_idea_148s_pinned_full_run(self):
        est = CFG["estimate_source"]
        self.assertIn("148_tiled_lights_binned_baseline/full/state.json", est["state"])
        self.assertEqual(len(est["state_sha256"]), 64)

    def test_the_pins_are_present_for_every_input_file(self):
        for run in CFG["source_runs"].values():
            self.assertTrue(run["state_sha256"])
            for rel, digest in run["input_pins"].items():
                self.assertTrue(digest, rel)


class SourceDependencyTests(unittest.TestCase):
    """Quick mode reads the FULL scene of idea 140 and nothing of its quick output (the quick output holds one unit, quick_pair,
    and a quick run once failed on it)."""

    SCRIPTS = (IDEA / "scripts" / "run_flow.py", IDEA / "scripts" / "binned_core.py")

    def test_the_only_source_run_is_idea_140s_full_scene(self):
        self.assertEqual(sorted(CFG["source_runs"]), ["full"])
        self.assertEqual(CFG["source_runs"]["full"]["root"], "playground/_output/140_tiled_light_lists_counted/full")

    def test_no_file_of_idea_140s_quick_output_or_quick_pair_is_named_anywhere(self):
        text = json.dumps(CFG) + "".join(p.read_text(encoding="utf-8") for p in self.SCRIPTS)
        self.assertNotIn("140_tiled_light_lists_counted/quick", text)
        self.assertNotIn("quick_pair", text)

    def test_every_reference_to_idea_140_is_the_full_scene_or_its_pins(self):
        for key, value in CFG.items():
            if "140_tiled" not in json.dumps(value):
                continue
            allowed = key in ("source_runs", "pins", "_comment", "_source_comment")
            self.assertTrue(allowed, f"config key {key} names idea 140")
        for run in CFG["source_runs"].values():
            self.assertIn("140_tiled_light_lists_counted/full", run["root"])

    def test_the_quick_unit_is_one_real_tier_mesh_t100k_1(self):
        self.assertEqual(C.quick_units(CFG), ["T100k_1"])
        self.assertEqual(CFG["quick_mesh"], "T100k_1")

    def test_a_toy_or_non_tier_quick_unit_is_refused(self):
        with self.assertRaises(ValueError):
            C.quick_units({"quick_mesh": "quick_pair"})
        with self.assertRaises(ValueError):
            C.quick_units({"quick_mesh": "toy"})

class QuickRunTests(unittest.TestCase):
    def test_quick_views_are_36_seeded_and_spread_over_the_directions(self):
        dirs = np.arange(108)
        idx = C.split_quick_views(dirs, 36, 164)
        self.assertEqual(len(idx), 36)
        self.assertEqual(len(set(idx.tolist())), 36)
        self.assertTrue(np.all(np.diff(idx) > 0))
        self.assertEqual(sorted(set((idx // 3).tolist())), list(range(36)))      # one view per run of 3 directions
        self.assertTrue(np.array_equal(idx, C.split_quick_views(dirs, 36, 164)))  # fixed by the seed

    def test_quick_views_cannot_exceed_the_held_out_views(self):
        with self.assertRaises(ValueError):
            C.split_quick_views(np.arange(10), 11, 164)

    def test_the_full_run_refuses_only_without_a_measured_rate_or_over_the_limit(self):
        self.assertIn("NO MEASURED RATE", C.full_start_problem(False, float("nan")))
        self.assertIsNone(C.full_start_problem(True, 86.6))
        self.assertIn("OVER 3 HOURS", C.full_start_problem(True, 200.0))

    def test_the_estimate_is_written_before_the_control_is_judged(self):
        """The stage list of the flow: the estimate follows the timing stage and comes before the score (which judges the
        control), so a quick run whose control fails still leaves its measured rate."""
        text = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
        stages = text[text.index("STAGES = ["):text.index("PIPE = Pipeline")]
        order = [name for name in ("time_stage()", "estimate_stage()", "verify_stage()", "score_stage()") if name in stages]
        self.assertEqual(order, ["time_stage()", "estimate_stage()", "verify_stage()", "score_stage()"])

if __name__ == "__main__":
    unittest.main()
