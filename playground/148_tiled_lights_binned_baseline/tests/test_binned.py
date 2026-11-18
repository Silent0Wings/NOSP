"""Idea 148: the pure rules of binned_core (the binned build against brute force, the table key, the table file, the
tool's files, the gate) and the flow's wiring (stages, pins). The tool is used when it is built (its --self-check, and a small
table filled from made-up lights in a temporary folder); no flow stage runs, nothing is timed."""
from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import binned_core as C  # noqa: E402

CFG = json.loads((IDEA / "configs" / "tiled_lights_binned_baseline.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]


def _camera(rng, spread=6.0):
    eye = rng.uniform(-spread, spread, 3)
    target = rng.uniform(-1.0, 1.0, 3)
    return [*eye, *target, float(rng.uniform(25.0, 95.0))]


def _lights(rng, count, spread, r_lo, r_hi):
    return np.column_stack([rng.uniform(-spread, spread, (count, 3)), rng.uniform(r_lo, r_hi, count)])


class BinnedEqualsBruteTests(unittest.TestCase):
    def test_binned_equals_brute_force_on_random_lights(self):
        rng = np.random.default_rng(148)
        kept = total = 0
        for trial in range(12):
            width, height, tile = [(256, 128, 32), (128, 128, 16), (192, 64, 32)][trial % 3]
            spread = [8.0, 2.5, 0.6][trial % 3]
            lights = _lights(rng, 24, spread, 0.01, 0.4 if trial % 2 else 3.0)
            camera = _camera(rng)
            binned = C.binned_mask(camera, lights, width, height, tile)
            brute = C.brute_mask(camera, lights, width, height, tile)
            self.assertEqual(binned.shape, brute.shape)
            self.assertTrue(np.array_equal(binned, brute), f"trial {trial}: {int((binned != brute).sum())} pairs differ")
            kept += int(brute.sum())
            total += brute.size
        self.assertGreater(kept, total // 100)   # the scenes keep some pairs
        self.assertLess(kept, total)             # and drop some

    def test_light_behind_the_eye_and_around_the_eye(self):
        camera = [0.0, 0.0, 5.0, 0.0, 0.0, 0.0, 45.0]
        lights = np.asarray([[0.0, 0.0, 9.0, 0.5],      # behind the eye, small: in no tile
                             [0.0, 0.0, 5.0, 2.0],      # the eye is inside it: in every tile
                             [0.0, 0.0, 0.0, 0.01]])    # ahead, tiny, on the centre lines: the 4 centre tiles
        m = C.binned_mask(camera, lights, 128, 128, 32)
        self.assertEqual(m[:, 0].sum(), 0)
        self.assertEqual(m[:, 1].sum(), 16)
        self.assertEqual(sorted(np.flatnonzero(m[:, 2]).tolist()), [5, 6, 9, 10])
        self.assertTrue(np.array_equal(m, C.brute_mask(camera, lights, 128, 128, 32)))

    def test_boundary_planes_shapes_and_rejects(self):
        view = C.camera_basis([0.0, 0.0, 5.0, 0.0, 0.0, 0.0, 45.0], 128, 64)
        xn, yn = C.boundary_planes(view, 128, 64, 32)
        self.assertEqual((xn.shape, yn.shape), ((5, 3), (3, 3)))
        self.assertTrue(np.allclose(np.linalg.norm(xn, axis=1), 1.0))
        self.assertTrue(np.allclose(xn[2], view["right"]))   # the centre column plane is the right axis
        with self.assertRaises(ValueError):
            C.boundary_planes(view, 100, 64, 32)
        with self.assertRaises(ValueError):
            C.camera_basis([0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 45.0], 64, 64)   # looking along the world up

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_tool_self_check_passes(self):
        proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=110)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn("self-check ok", proc.stderr)


SPEC = {"per_side": 4, "bands": 2, "angle_cells": 3, "lo": math.log(6.0), "hi": math.log(9.0), "amax": 0.55, "fovy": 45.0}


class PoseKeyTests(unittest.TestCase):
    def test_a_pose_of_a_cell_has_that_cell_key(self):
        rng = np.random.default_rng(7)
        cells = C.cell_count(4, 2, 3)
        self.assertEqual(cells, 6 * 16 * 2 * 9)
        checked = 0
        for key in rng.integers(0, cells, 400):
            try:
                e, f = C.pose_from_cell(SPEC, 1.3, int(key), rng.uniform(0.01, 0.99, 5))
            except ValueError:
                continue
            ball = np.array([0.5, -0.25, 2.0])
            cam = [*(ball + e), *(ball + e + 2.0 * f), 45.0]
            self.assertEqual(int(C.pose_key([cam], ball, 1.3, SPEC)[0]), int(key))
            checked += 1
        self.assertGreater(checked, 300)

    def test_misses(self):
        ball = np.zeros(3)
        key = lambda cam: int(C.pose_key([cam], ball, 1.0, SPEC)[0])  # noqa: E731
        self.assertGreaterEqual(key([0.0, 0.0, 7.0, 0.0, 0.0, 0.0, 45.0]), 0)
        self.assertEqual(key([0.0, 0.0, 20.0, 0.0, 0.0, 0.0, 45.0]), -1)    # outside the distance range
        self.assertEqual(key([0.0, 0.0, 7.0, 0.0, 0.0, 0.0, 60.0]), -1)     # another field of view
        self.assertEqual(key([0.0, -7.0, 0.0, 0.0, 0.0, 0.0, 45.0]), -1)    # a pole
        self.assertEqual(key([0.0, 0.0, 7.0, 30.0, 0.0, 7.0, 45.0]), -1)    # looking away from the ball
        self.assertEqual(key([0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 45.0]), -1)     # the eye at the ball centre

    def test_cube_cell_matches_idea_140_vectors(self):
        d = [[1.0, 0.0, 0.0], [-0.2, 0.9, 0.3], [0.3, -0.5, -0.8], [0.5, 0.5, 0.1], [-1.0, -1.0, 1.0]]
        self.assertEqual(C.cube_cell(d, 4).tolist(), [10, 41, 88, 14, 19])
        self.assertEqual(C.cube_cell(d, 6).tolist(), [21, 98, 205, 33, 41])

    def test_camera_space_is_the_view_basis(self):
        e, f = C.pose_from_cell(SPEC, 1.0, 100, [0.3, 0.6, 0.5, 0.2, 0.9])
        view = C.camera_basis([*e, *(e + f), 45.0], 64, 64)
        q = np.array([[0.2, -0.4, 0.1], [0.0, 0.0, 0.0]])
        got = C.camera_space(e, f, q)
        d = q - e[None, :]
        self.assertTrue(np.allclose(got, np.column_stack([d @ view["right"], d @ view["up"], d @ view["forward"]])))
        self.assertAlmostEqual(float(got[1, 2]), float(np.linalg.norm(e) * -(f @ (e / np.linalg.norm(e)))), places=9)

    def test_view_ranges(self):
        cams = [[0.0, 0.0, 6.0, 0.0, 0.0, 0.0, 45.0], [8.0, 0.0, 0.0, 0.0, 0.0, 0.4, 45.0]]
        r = C.view_ranges(cams, np.zeros(3), 1.0, 0.1, 0.5)
        self.assertAlmostEqual(r["lo"], math.log(6.0) - 0.1)
        self.assertAlmostEqual(r["hi"], math.log(8.0) + 0.1)
        self.assertAlmostEqual(r["amax"], 0.4 * 1.5, places=6)   # the look-at point is 0.4 radii off the ball centre
        keys = C.pose_key(cams, np.zeros(3), 1.0, {**SPEC, **r})
        self.assertTrue((keys >= 0).all())
        with self.assertRaises(ValueError):
            C.view_ranges([[0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 45.0]], np.zeros(3), 1.0, 0.0, 0.0)


@unittest.skipUnless(TOOL.is_file(), "the tool is not built")
class ToolTableTests(unittest.TestCase):
    """The tool's fill mode on made-up lights (a temporary folder): the file as Python reads it, and no missed pair."""

    def test_filled_table_is_conservative_and_python_reads_it(self):
        rng = np.random.default_rng(11)
        dirs = rng.normal(size=(16, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        centre = np.array([0.5, 0.25, -1.0])
        lights = np.column_stack([centre + dirs * rng.uniform(0.0, 1.0, (16, 1)), rng.uniform(0.05, 0.15, 16)])
        with tempfile.TemporaryDirectory() as tmp:
            csv = Path(tmp) / "lights.csv"
            csv.write_text("x,y,z,radius\n" + "\n".join(",".join(repr(float(v)) for v in row) for row in lights) + "\n",
                           encoding="utf-8")
            table_path = Path(tmp) / "t.bin"
            proc = subprocess.run(
                [str(TOOL), "--mode", "fill", "--lights", str(csv), "--centre", ",".join(repr(float(c)) for c in centre),
                 "--region-radius", "1.0", "--width", "256", "--height", "256", "--tile", "32", "--fovy", "45",
                 "--per-side", "4", "--bands", "2", "--angle-cells", "3", "--lo", repr(SPEC["lo"]), "--hi", repr(SPEC["hi"]),
                 "--amax", "0.55", "--samples", "3", "--cap-y", "0.7", "--out", str(table_path)],
                capture_output=True, text=True, timeout=110)
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            table = C.read_table(table_path)
            stats = C.read_fill_stats(Path(str(table_path) + ".stats"))
            self.assertEqual(int(stats["bytes"]), table_path.stat().st_size)
            small = subprocess.run(
                [str(TOOL), "--mode", "fill", "--lights", str(csv), "--centre", "0,0,0", "--region-radius", "1.0", "--fovy",
                 "45", "--per-side", "8", "--bands", "8", "--angle-cells", "8", "--lo", "1", "--hi", "2", "--amax", "0.5",
                 "--samples", "2", "--max-mb", "1", "--out", str(Path(tmp) / "big.bin")],
                capture_output=True, text=True, timeout=110)
            self.assertEqual(small.returncode, 5)                      # over the memory limit: no table
            self.assertFalse((Path(tmp) / "big.bin").exists())
            self.assertEqual(C.read_fill_stats(Path(tmp) / "big.bin.stats")["too_large"], 1.0)
        self.assertEqual((table["per_side"], table["bands"], table["angle_cells"], table["tiles"], table["lights"]),
                         (4, 2, 3, 64, 16))
        self.assertEqual(int(stats["cells"]), C.cell_count(4, 2, 3))
        self.assertEqual(int(stats["filled"]), int((np.diff(table["offsets"]) > 0).sum()))
        spec = {**SPEC, "lo": table["lo"], "hi": table["hi"], "amax": table["amax"]}
        missed = exact_pairs = table_pairs = checked = 0
        for key in rng.integers(0, table["cells"], 600):
            key = int(key)
            if table["offsets"][key + 1] == table["offsets"][key]:
                continue
            e, f = C.pose_from_cell(spec, 1.0, key, rng.uniform(0.0, 1.0, 5))
            cam = [*(centre + e), *(centre + e + f), 45.0]
            exact = C.binned_mask(cam, lights, 256, 256, 32)
            cell = C.cell_mask(table, key)
            missed += int((exact & ~cell).sum())
            exact_pairs += int(exact.sum())
            table_pairs += int(cell.sum())
            checked += 1
        self.assertGreater(checked, 300)
        self.assertEqual(missed, 0)
        self.assertGreater(exact_pairs, 0)
        self.assertGreaterEqual(table_pairs, exact_pairs)


LIGHTS_CSV = """# nosp_x148_binned_light_lists v1
# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2
# vendor=NVIDIA Corporation
# power_start=1 power_end=1 allow_battery=0
# order_seed=5
# adjacent_same_unit=0
# warmup=5 repeats=20 picks=256 profile_reps=16 upload=gl simd=avx2
# views=2 units=2 seconds=1.0 x106_diff_pairs=0 table_bytes=10 table_cells=4
view,arm,kept_pairs,lit_tiles,missed,extra,list_hash,median_ns,min_ns,path,key,bytes
0,binned,100,40,0,0,00000000000000ff,1000.000,900.000,binned,-1,2248
0,table,130,50,0,30,0000000000000100,600.000,500.000,table,7,2308
1,binned,200,60,0,0,0000000000000101,2000.000,1900.000,binned,-1,2448
1,table,200,60,0,0,0000000000000101,2100.000,2000.000,binned,-1,2448
"""


class ToolFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "run_lights.csv"
        self.path.write_text(LIGHTS_CSV, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_time_csv_and_stats(self):
        header, rows = C.read_time_csv(self.path)
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2")
        self.assertEqual(C.header_problems(header, order_seed=5, warmup=5, repeats=20, inner=256, profile_reps=16,
                                           upload="gl"), [])
        self.assertTrue(C.header_problems(header, order_seed=5, warmup=5, repeats=20, inner=64, profile_reps=16, upload="gl"))
        self.assertTrue(C.header_problems(header, order_seed=5, warmup=5, repeats=20, inner=256, profile_reps=16,
                                          upload="none"))
        self.assertEqual(C.rows_problems(rows, 2, ["binned", "table"]), [])
        self.assertTrue(C.rows_problems(rows, 2, ["binned", "table", "oracle"]))
        t = C.arm_stats(rows, "table", 2)
        b = C.arm_stats(rows, "binned", 2)
        self.assertEqual(t["kept"].tolist(), [130, 200])
        self.assertEqual(t["key"].tolist(), [7, -1])
        self.assertEqual(C.hit_share(t["path"]), 0.5)
        self.assertAlmostEqual(C.growth(t["kept"], b["kept"]), 0.1)
        self.assertAlmostEqual(C.pooled_share(t["median"], b["median"]), 0.9)
        with self.assertRaises(ValueError):
            C.arm_stats(rows, "table", 3)

    def test_bad_time_csv_is_rejected(self):
        self.path.write_text(LIGHTS_CSV.replace(",table,7,", ",warp,7,"), encoding="utf-8")
        with self.assertRaises(ValueError):
            C.read_time_csv(self.path)
        self.path.write_text(LIGHTS_CSV.replace("view,arm,kept_pairs", "view,unit,kept_pairs"), encoding="utf-8")
        with self.assertRaises(ValueError):
            C.read_time_csv(self.path)

    def test_phases_and_fill_stats(self):
        p = Path(self.tmp.name) / "run_phases_view.csv"
        p.write_text("view,arm,path,reps,lookup_ns,build_ns,upload_ns,total_ns,single_ns,cold_ns\n"
                     "0,table,table,16,40.0,100.0,300.0,440.0,500.0,900.0\n"
                     "1,table,binned,16,60.0,700.0,300.0,1060.0,1100.0,1100.0\n", encoding="utf-8")
        means = C.phase_means(C.read_phases(p), "table")
        self.assertEqual((means["lookup_ns"], means["cold_ns"]), (50.0, 1000.0))
        self.assertTrue(math.isnan(C.phase_means(C.read_phases(p), "binned")["total_ns"]))
        s = Path(self.tmp.name) / "t.bin.stats"
        s.write_text("cells=10\nfilled=8\nskipped_cap=1\nskipped_pole=1\npairs=99\nbytes=1234\ndelta_max=0.5\n"
                     "delta_mean=0.25\nseconds=1.5\ntoo_large=0\n", encoding="utf-8")
        self.assertEqual(C.read_fill_stats(s)["filled"], 8.0)
        s.write_text("cells=10\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            C.read_fill_stats(s)

    def test_reported_numbers(self):
        self.assertAlmostEqual(C.room(0.4), 0.6)
        self.assertEqual(C.unearned_reasons(0.05, 0.8), [])
        self.assertEqual(len(C.unearned_reasons(0.5, 0.8)), 1)
        self.assertEqual(len(C.unearned_reasons(0.05, 1.2)), 1)
        self.assertEqual(len(C.unearned_reasons(float("nan"), float("nan"))), 2)
        unpinned, broken = C.pin_problems({"a": "", "b": "1", "c": "2", "d": "3"}, {"a": "9", "b": "1", "c": "", "d": "4"}.get)
        self.assertEqual((len(unpinned), len(broken)), (1, 2))


class GateTests(unittest.TestCase):
    def test_gate_spec(self):
        spec = C.GATE_SPEC
        self.assertFalse(spec.model_scored)   # the gated arm is a table, not a model
        self.assertIn(spec.quantifier_phrase, C.GATE)
        self.assertEqual(spec.min_units, 3)
        good = {"median_ratio_vs_binned": 0.9, "ci_upper_vs_binned": 0.95, "missed_pairs": 0}
        rows = [{"unit": t, **good} for t in ("T100k", "T250k", "T500k")]
        self.assertEqual(spec.evaluate(rows).verdict, "PASS")
        for bad in ({"ci_upper_vs_binned": 1.01}, {"median_ratio_vs_binned": 1.0}, {"missed_pairs": 1}):
            self.assertEqual(spec.evaluate([*rows[:2], {"unit": "T500k", **good, **bad}]).verdict, "FAIL")
        self.assertEqual(spec.evaluate(rows[:2]).verdict, "FAIL")   # a missing tier never passes

    def test_config_matches_the_declared_gate(self):
        self.assertEqual(CFG["room_min"], C.ROOM_MIN)
        self.assertEqual(CFG["hit_share_min"], C.HIT_SHARE_MIN)
        self.assertEqual(CFG["growth_unearned_max"], C.GROWTH_UNEARNED)
        self.assertEqual((CFG["aa_half_width_max"], CFG["aa_ratio_max"]), (0.005, 0.0025))
        self.assertEqual(CFG["renderer_required"], "RTX 3080")
        self.assertFalse(CFG["allow_battery"])
        self.assertEqual(CFG["upload"], "gl")
        for text in ("under 2 %", "more than 10 % more pairs", "fewer than half", "half-width of at most 0.5 %",
                     "within 0.25 % of 1", "misses no (tile, light) pair"):
            self.assertIn(text, C.GATE)
        self.assertEqual(CFG["table"]["cap_y_max"], C.Q106.CAP_Y_MAX)
        idea140 = json.loads((REPO / "playground/140_tiled_light_lists_counted/configs/tiled_light_lists_counted.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual((CFG["seeds"], CFG["quick_seeds"], CFG["image"]), (idea140["seeds"], idea140["quick_seeds"],
                                                                           idea140["image"]))


class FlowWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import run_flow  # noqa: PLC0415  (loads idea 106's flow by path; runs no stage)
        cls.flow = run_flow

    def test_stages_and_gate(self):
        names = [s.name for s in self.flow.STAGES]
        self.assertEqual(names, ["source", "tool", "precheck", "time", "verify", "score", "summary"])
        self.assertLess(names.index("precheck"), names.index("time"))   # part A decides whether part B runs
        self.assertEqual(self.flow.TIMED_STAGES, ["precheck", "time"])
        self.assertIs(self.flow.PIPE.gate_spec, C.GATE_SPEC)
        self.assertEqual(self.flow.PIPE.gate, C.GATE)

    def test_every_pin_is_filled_and_current(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root140']}/state.json"] = run["state_sha256"]
            pins.update(run["input_pins"])
        unpinned, broken = C.pin_problems(pins, self.flow._digest)
        self.assertEqual((unpinned, broken), ([], []))
        self.assertEqual(len(CFG["source_runs"]["full"]["input_pins"]), 9 * (5 + 3))
        self.assertEqual(len(CFG["source_runs"]["quick"]["input_pins"]), 5 + 1)

    def test_no_function_is_named_like_the_direct_verdict_call(self):
        for path in (IDEA / "scripts").glob("*.py"):
            self.assertNotIn("def decide", path.read_text(encoding="utf-8"))
            self.assertNotIn("ctx.decide(", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
