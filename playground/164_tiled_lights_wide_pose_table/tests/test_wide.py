"""Idea 164: the pure rules of binned_core (the face frame and the pole cells, the conservative lists at the pole, the memory
and estimate rules, the coverage guard, the gate and its pass / fail / missed-pair cases, the config pins). No tool is run and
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

import binned_core as C  # noqa: E402

CFG = json.loads((IDEA / "configs" / "tiled_wide_pose_table.json").read_text(encoding="utf-8"))
W, H, TILE = 256, 128, 32
SPEC = {"per_side": 4, "bands": 2, "angle_cells": 3, "lo": math.log(6.0), "hi": math.log(9.0), "amax": 0.55, "fovy": 45.0}
RADIUS = 1.0


def _pole_cells(spec):
    """Keys of the top and bottom cube faces (the cube axis 1): the cells that the x148 frame skipped."""
    ps, nb, na = spec["per_side"], spec["bands"], spec["angle_cells"]
    per_cube = nb * na * na
    return [cube * per_cube + r for cube in range(2 * ps * ps, 4 * ps * ps) for r in range(per_cube)]


def _mask_on_planes(view, lights_rel, width, height, tile):
    """binned_core.binned_mask with an explicit view dict (eye at the origin): the table's frame."""
    xn, yn = C.boundary_planes(view, width, height, tile)
    d = lights_rel[:, :3]
    cols = C.slab_sets(xn, d, lights_rel[:, 3])
    rows = C.slab_sets(yn, d, lights_rel[:, 3])
    return (rows[:, None, :] & cols[None, :, :]).reshape(rows.shape[0] * cols.shape[0], lights_rel.shape[0])


def _table_lists_of_cell(spec, lights, key, samples, width, height, tile, radius, abs_eps=1e-3, margin=1.1):
    """numpy mirror of the tool's FillTable for one cell (no cap): the centre pose, the lattice of the cell, the growth of
    every light, and the binned lists of the grown lights in the centre pose's frame. Returns the (tiles, lights) mask."""
    e_c, f_c = C.pose_from_cell(spec, RADIUS, key, [0.5] * 5, )
    rho_c = float(np.linalg.norm(e_c))
    grown_rel = []
    deltas = np.zeros(lights.shape[0])
    light_xyz = lights[:, :3]
    centre = C.camera_space(e_c, f_c, light_xyz)
    lattice = []
    grids = np.linspace(0.0, 1.0, samples)
    for code in np.ndindex(*([samples] * 5)):
        frac = [grids[c] for c in code]
        e_p, f_p = C.pose_from_cell(spec, radius, key, frac)
        lattice.append((e_p, f_p, rho_c / float(np.linalg.norm(e_p))))
    for e_p, f_p, k in lattice:
        proj = C.camera_space(e_p, f_p, light_xyz)
        v = k * proj - centre
        grow = np.linalg.norm(v, axis=1) + np.maximum(0.0, (k - 1.0) * lights[:, 3])
        deltas = np.maximum(deltas, grow)
    add = margin * deltas + abs_eps * radius
    grown = np.column_stack([centre, lights[:, 3] + add])
    tan_y = math.tan(math.radians(float(spec["fovy"])) / 2.0)
    view = {"eye": np.zeros(3), "forward": np.array([0.0, 0.0, 1.0]), "right": np.array([1.0, 0.0, 0.0]),
            "up": np.array([0.0, 1.0, 0.0]), "tan_y": tan_y, "tan_x": tan_y * width / height}
    return _mask_on_planes(view, grown, width, height, tile)


def _gate_row(unit, ratio, upper, missed):
    return {"unit": unit, "median_ratio_vs_binned": ratio, "ci_upper_vs_binned": upper, "missed_pairs": missed}


class FaceFrameTests(unittest.TestCase):
    def test_tangents_are_orthonormal_and_perpendicular_to_u(self):
        rng = np.random.default_rng(164)
        u = rng.normal(size=(400, 3))
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        # the poles themselves and points just off them, on every face
        extra = np.array([[0, 1, 0], [0, -1, 0], [1e-7, 1, 0], [0, -1, 1e-6], [1e-3, 0.999999, 1e-3]], float)
        u = np.vstack([u, extra / np.linalg.norm(extra, axis=1, keepdims=True)])
        axis = C._dominant_axis(u)
        t1, t2, ok = C._tangents(u, axis)
        self.assertTrue(bool(ok.all()))
        self.assertTrue(np.allclose(np.linalg.norm(t1, axis=1), 1.0))
        self.assertTrue(np.allclose(np.linalg.norm(t2, axis=1), 1.0))
        self.assertTrue(np.allclose(np.einsum("ij,ij->i", t1, u), 0.0, atol=1e-12))
        self.assertTrue(np.allclose(np.einsum("ij,ij->i", t2, u), 0.0, atol=1e-12))
        self.assertTrue(np.allclose(np.einsum("ij,ij->i", t1, t2), 0.0, atol=1e-12))

    def test_the_pole_is_an_ordinary_cube_cell(self):
        # the straight-above and straight-below directions land in the top and bottom faces, not in a skipped set
        cells = C.cube_cell(np.array([[0.0, 1.0, 0.0], [0.0, -1.0, 0.0]]), 4)
        self.assertTrue(np.all(cells >= 2 * 16) and np.all(cells < 4 * 16))
        self.assertEqual(len(set(cells.tolist())), 2)

    def test_pole_cells_have_poses_and_round_trip_their_keys(self):
        cells = _pole_cells(SPEC)
        rng = np.random.default_rng(7)
        bad = 0
        tested = 0
        for key in rng.choice(cells, size=min(120, len(cells)), replace=False):
            frac = rng.uniform(0.001, 0.999, 5)
            try:
                e, f = C.pose_from_cell(SPEC, RADIUS, int(key), frac)
            except ValueError:
                continue
            tested += 1
            cam = [*e, *(e + 3.0 * f), 45.0]
            keys = C.pose_key(np.asarray([cam]), np.zeros(3), RADIUS, SPEC)
            if int(keys[0]) != int(key):
                bad += 1
        self.assertGreater(tested, 100)
        self.assertEqual(bad, 0)

    def test_the_lists_stay_conservative_at_and_near_the_pole(self):
        """Each pole cell's grown lists (the table's rule, mirrored) hold every exact pair of random views of that cell,
        including poses straight above and below the ball and poses just off them."""
        rng = np.random.default_rng(164)
        spec = dict(SPEC)
        lights = np.column_stack([rng.uniform(-1.0, 1.0, (36, 3)), rng.uniform(0.05, 0.15, 36)])
        cells = _pole_cells(spec)
        chosen = [cells[i] for i in rng.choice(len(cells), size=5, replace=False)]
        # the cell that holds the pole itself (its corner is the pole direction)
        chosen.append(_pole_cells(spec)[0])
        missed = total = 0
        for key in chosen:
            try:
                table = _table_lists_of_cell(spec, lights, int(key), 3, W, H, TILE, RADIUS)
            except ValueError:
                continue
            for _ in range(40):
                frac = rng.uniform(0.001, 0.999, 5)
                try:
                    e, f = C.pose_from_cell(spec, RADIUS, int(key), frac)
                except ValueError:
                    continue
                cam = [*e, *(e + 3.0 * f), float(spec["fovy"])]
                truth = C.binned_mask(cam, lights, W, H, TILE)
                missed += int((truth & ~table).sum())
                total += int(truth.sum())
        self.assertGreater(total, 0)
        self.assertEqual(missed, 0)

    def test_a_view_straight_above_the_ball_is_a_hit(self):
        keys = C.pose_key(np.asarray([[0.0, 7.0, 0.0, 0.0, 0.0, 0.0, 45.0],
                                      [0.0, -7.0, 0.0, 0.0, 0.0, 0.0, 45.0],
                                      [0.0, 0.0, 7.0, 0.0, 0.0, 0.0, 45.0]]), np.zeros(3), RADIUS, SPEC)
        self.assertTrue(np.all(keys >= 0))


class MemoryAndEstimateTests(unittest.TestCase):
    def test_the_memory_formula(self):
        # the pre-check's formula: cells x (8 + f x (512 + 2K)) / 2^20
        mib = C.table_mib(186624, 0.906, 913)
        self.assertAlmostEqual(mib, 186624 * (8 + 0.906 * (512 + 2 * 913)) / 1048576.0, places=9)
        self.assertGreater(mib, 300.0)
        self.assertLess(C.table_mib(98304, 0.95, 900), 512.0)

    def test_memory_limit_passes_and_fails(self):
        self.assertIsNone(C.memory_problem(400 * 1048576.0, 512.0))
        self.assertIn("MiB", C.memory_problem(600 * 1048576.0, 512.0))

    def test_estimate_scales_with_views_seeds_and_fills(self):
        # 10 views in 20 s, 3 meshes of 10 views, 3 seeds, fills 60 s per mesh: 3 * (10 * 3 * 2 s) + 3 * 60 s = 360 s = 6 min
        minutes = C.estimate_minutes(20.0, 10, [10, 10, 10], 3, 60.0)
        self.assertAlmostEqual(minutes, 6.0, places=9)

    def test_an_estimate_over_three_hours_stops_loudly(self):
        self.assertIsNone(C.estimate_problem(179.0))
        problem = C.estimate_problem(181.0)
        self.assertIsNotNone(problem)
        self.assertIn("OVER 3 HOURS", problem)
        self.assertIn("NOT started", problem)


class GateTests(unittest.TestCase):
    def test_gate_passes_when_every_tier_is_below_one_with_no_missed_pair(self):
        rows = [_gate_row("T100k", 0.80, 0.85, 0), _gate_row("T250k", 0.81, 0.86, 0), _gate_row("T500k", 0.79, 0.84, 0)]
        result = C.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(result.verdict, "PASS")
        self.assertEqual(result.passed, 3)

    def test_gate_fails_when_a_tier_is_not_below_one(self):
        rows = [_gate_row("T100k", 0.80, 0.85, 0), _gate_row("T250k", 1.02, 1.05, 0), _gate_row("T500k", 0.79, 0.84, 0)]
        result = C.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(result.verdict, "FAIL")

    def test_one_missed_pair_fails_the_tier(self):
        rows = [_gate_row("T100k", 0.80, 0.85, 0), _gate_row("T250k", 0.81, 0.86, 1), _gate_row("T500k", 0.79, 0.84, 0)]
        result = C.GATE_SPEC.evaluate(rows, expected=3)
        self.assertEqual(result.verdict, "FAIL")
        self.assertFalse(C.GATE_SPEC.unit_passes(rows[1]))

    def test_the_upper_end_of_the_ci_must_be_below_one(self):
        self.assertFalse(C.GATE_SPEC.unit_passes(_gate_row("T100k", 0.90, 1.01, 0)))
        self.assertTrue(C.GATE_SPEC.unit_passes(_gate_row("T100k", 0.90, 0.99, 0)))

    def test_too_few_tiers_is_not_a_pass(self):
        rows = [_gate_row("T100k", 0.80, 0.85, 0), _gate_row("T250k", 0.81, 0.86, 0)]
        self.assertNotEqual(C.GATE_SPEC.evaluate(rows, expected=3).verdict, "PASS")

    def test_the_gate_sentence_names_the_quantifier(self):
        self.assertTrue(C.GATE.startswith("for every size tier"))
        self.assertEqual(C.GATE_SPEC.to_dict()["quantifier_phrase"], "for every size tier")
        self.assertFalse(C.GATE_SPEC.model_scored)

    def test_coverage_guard(self):
        self.assertIsNone(C.coverage_problem(0.5, 0.5))
        self.assertIsNone(C.coverage_problem(0.94, 0.5))
        self.assertIn("does not cover", C.coverage_problem(0.33, 0.5))
        self.assertIn("does not cover", C.coverage_problem(float("nan"), 0.5))

    def test_unearned_reasons(self):
        self.assertEqual(C.unearned_reasons(0.05, 0.8), [])
        self.assertTrue(C.unearned_reasons(0.25, 0.8))
        self.assertTrue(C.unearned_reasons(0.05, 1.2))


class TableFileTests(unittest.TestCase):
    def test_a_table_file_with_the_old_magic_is_rejected(self):
        head = C._TABLE_HEAD.pack(b"X148", 1, 4, 2, 3, 16, 36, 0, 0.0, 1.0, 0.5, 45.0, 1.0,
                                  C.cell_count(4, 2, 3), 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.bin"
            path.write_bytes(head + b"\0" * (8 * (C.cell_count(4, 2, 3) + 1)))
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


class ConfigTests(unittest.TestCase):
    def test_the_layouts_are_the_pre_check_ones(self):
        lay = CFG["layouts"]
        self.assertEqual((lay["table"]["per_side"], lay["table"]["bands"], lay["table"]["angle_cells"]), (12, 6, 6))
        self.assertEqual(lay["table"]["cap_y_max"], 1.0)
        self.assertEqual((lay["table_16x4x4"]["per_side"], lay["table_16x4x4"]["bands"], lay["table_16x4x4"]["angle_cells"]),
                         (16, 4, 4))
        self.assertEqual(lay["table_narrow148"]["cap_y_max"], 0.7)
        self.assertTrue(all(float(v["max_mb"]) == 512 for v in lay.values()))

    def test_the_run_has_no_network_and_no_idea_140_networks(self):
        text = json.dumps(CFG).lower()
        self.assertNotIn("/04_export/", text)
        self.assertNotIn("x140_infer", text)
        self.assertNotIn("onnx", text)
        self.assertEqual(CFG["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["quick_mesh"], "T100k_1")

    def test_the_gate_and_the_estimate_limits_match_the_brief(self):
        self.assertEqual(float(CFG["estimate_limit_min"]), 180.0)
        self.assertEqual(float(CFG["hit_share_min"]), 0.5)
        self.assertEqual(float(CFG["growth_unearned_max"]), 0.1)
        self.assertEqual(float(CFG["aa_half_width_max"]), 0.005)
        self.assertEqual(CFG["renderer_required"], "RTX 3080")

    def test_the_pins_are_present_for_every_input_file(self):
        for run in CFG["source_runs"].values():
            self.assertTrue(run["state_sha256"])
            for rel, digest in run["input_pins"].items():
                self.assertTrue(digest, rel)


if __name__ == "__main__":
    unittest.main()
