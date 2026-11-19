"""
Idea 162: the gate and its spec, the config and its pins, the cell rule (against known cells and, when the tool is built,
against the tool's own --mode cells), the table (build, file, rows), the keep rule (table AND idea 109's frustum mask),
the frame cost, the room pre-check, the guards, the CSV reader, the flow's stage list and the tool's self-check.
No flow is run, nothing is timed, no label is collected: the only binary calls are the tool's --self-check and its
window-free --mode cells.
Run: python -m unittest discover playground/162_shadow_caster_table_tuned_baseline/tests
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import shadow_table_core as T  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_shadow_caster_table_tuned_baseline.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "shadow_table_core.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x162_shadow_table.cpp"
TABLE_HPP = IDEA / "cpp" / "src" / "x162_table.hpp"
CFG = json.loads((IDEA / "configs" / "shadow_table.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_109_core():
    spec = importlib.util.spec_from_file_location("idea109_core_for162_tests", REPO / CFG["idea109_core"])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


Q109 = _load_109_core()


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan_and_the_readme(self):
        self.assertIn(T.GATE, PLAN.read_text(encoding="utf-8"))
        self.assertIn(T.GATE, (IDEA / "README.md").read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(T.GATE_SPEC.to_dict(), T.GATE), [])

    def test_one_row_per_tier_and_four_criteria(self):
        self.assertEqual(T.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in T.GATE_SPEC.criteria},
                         {"median_ratio_vs_frustum_tuned", "ci_upper_vs_frustum_tuned", "median_ratio_vs_full",
                          "ci_upper_vs_full"})
        ok = {"unit": "T100k", "median_ratio_vs_frustum_tuned": 0.9, "ci_upper_vs_frustum_tuned": 0.95,
              "median_ratio_vs_full": 0.6, "ci_upper_vs_full": 0.7}
        bad = dict(ok, unit="T250k", median_ratio_vs_full=1.01)  # beats the tuned flat frustum, not the whole mesh
        self.assertEqual(T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k"), dict(ok, unit="T500k")], expected=3).verdict, "PASS")
        self.assertEqual(T.GATE_SPEC.evaluate([ok, bad, dict(ok, unit="T500k")], expected=3).verdict, "FAIL")
        self.assertEqual(T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k", ci_upper_vs_frustum_tuned=1.0)],
                                              expected=3).verdict, "FAIL")
        self.assertEqual(T.GATE_SPEC.evaluate([ok, dict(ok, unit="T250k")], expected=3).verdict, "FAIL")

    def test_the_gate_names_both_baselines_and_the_owners_authorisation(self):
        self.assertIn("the tuned flat light-frustum culling", T.GATE)
        self.assertIn("plain whole-mesh draw", T.GATE)
        self.assertIn("the table must beat the tuned flat frustum AND the whole-mesh draw", T.DECLARED)
        self.assertIn("standard-gate authorisation", T.DECLARED)
        self.assertIn("owner_decisions items 138 and 140", T.DECLARED)

    def test_the_table_is_not_declared_as_a_trained_model(self):
        self.assertFalse(T.GATE_SPEC.model_scored)
        self.assertIn("no network runs on either side", T.GATE)

    def test_the_gate_counts_everything_and_reports_holes_only(self):
        for phrase in ("the CPU time of the whole decision", "the CPU time of the hand-off", "AND the light frustum's",
                       "AND below the same sum for the plain", "(holes)", "reported only, never a reason to stop the run",
                       "A/A control"):
            self.assertIn(phrase, T.GATE)
        self.assertTrue(T.GATE_SPEC.baseline)


class TestConfig(unittest.TestCase):
    def test_light_poses_are_idea_109s(self):
        lp109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["light_poses"]
        for key in ("shells", "directions_heldout", "heldout_seed", "fovy", "map_size", "near_factor", "far_factor"):
            self.assertEqual(CFG["light_poses"][key], lp109[key], key)

    def test_far_more_training_poses_than_idea_109(self):
        lp109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["light_poses"]
        self.assertGreaterEqual(CFG["light_poses"]["directions_train"], 8 * lp109["directions_train"])
        cells = T.cell_count(CFG["table"]["shell_edges"], CFG["table"]["dir_bins"])
        poses = CFG["light_poses"]["directions_train"] * len(CFG["light_poses"]["shells"])
        self.assertGreaterEqual(poses / cells, 2 * CFG["table"]["min_poses_per_cell"])

    def test_seeds_are_idea_109s_and_never_the_heldout_seed(self):
        c109 = json.loads((REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))
        self.assertEqual(CFG["seeds"], c109["seeds"])
        self.assertIn(CFG["quick_seeds"][0], CFG["seeds"], "quick uses a labelled seed (idea 146 reuse)")
        self.assertNotIn(CFG["light_poses"]["heldout_seed"], CFG["seeds"] + CFG["quick_seeds"])

    def test_both_light_shells_sit_inside_a_shell_bin(self):
        edges = CFG["table"]["shell_edges"]
        for shell in CFG["light_poses"]["shells"]:
            self.assertTrue(edges[0] < shell < edges[-1])
            self.assertNotIn(shell, edges)

    def test_every_pin_is_set_and_matches_the_file(self):
        pins = dict(CFG["pins"])
        for run in CFG["source_runs"].values():
            pins[f"{run['root']}/state.json"] = run["state_sha256"]
            pins.update(run["file_pins"])
        self.assertEqual(len(CFG["source_runs"]["full"]["file_pins"]), 9 * 4)
        for rel, want in pins.items():
            self.assertRegex(want, r"^[0-9a-f]{64}$", rel)
            self.assertEqual(_sha(REPO / rel), want, rel)

    def test_tool_pin_is_empty_or_a_digest(self):
        self.assertRegex(CFG["tool_sha256"], r"^([0-9a-f]{64})?$")

    def test_limits_are_idea_109s(self):
        self.assertEqual(CFG["aa_ratio_max"], 0.0025)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["room_min"], T.ROOM_MIN)
        self.assertEqual(CFG["table"]["miss_path"], "tuned_frustum")


class TestCells(unittest.TestCase):
    EDGES = [1.0, 1.5, 2.0]

    def test_known_cells_match_the_tools_self_check(self):
        lights = [[1.25, 0.0, 0.0], [0.0, 0.0, -1.75], [-0.7, 0.9, 0.6], [2.5, 0.0, 0.0], [0.5, 0.0, 0.0], [0.0, 0.0, 0.0]]
        cells = T.cell_of(lights, [0.0, 0.0, 0.0], 1.0, self.EDGES, 4)
        self.assertEqual(cells.tolist(), [11, 31, 9, -1, -1, -1])
        self.assertEqual(cells.dtype, np.int32)
        # The tool's self-check asserts the same three cells from the same inputs.
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("CellOf(table, px) == 11", "CellOf(table, nz) == 31", "CellOf(table, diag) == 9"):
            self.assertIn(needle, text)

    def test_cells_cover_the_grid_and_stay_in_range(self):
        dirs = Q109.split_light_poses([0.0, 0.0, 0.0], 1.0, [1.25, 1.75], 4096, 7, "train")
        xyz = np.asarray([[r["x"], r["y"], r["z"]] for r in dirs])
        cells = T.cell_of(xyz, [0.0, 0.0, 0.0], 1.0, self.EDGES, 16)
        self.assertEqual(int(cells.min()) >= 0, True)
        self.assertLess(int(cells.max()), T.cell_count(self.EDGES, 16))
        counts = np.bincount(cells, minlength=512)
        self.assertEqual(int(np.count_nonzero(counts)), 512, "4096 directions per shell fill every cell")
        self.assertGreaterEqual(int(counts.min()), CFG["table"]["min_poses_per_cell"])
        self.assertTrue((cells[:4096] < 256).all() and (cells[4096:] >= 256).all(), "shell 1.25 is bin 0, 1.75 is bin 1")

    def test_bad_geometry_is_rejected(self):
        for edges, bins, radius in (([1.0], 4, 1.0), ([1.0, 0.5], 4, 1.0), ([1.0, 2.0], 0, 1.0), ([1.0, 2.0], 4, 0.0)):
            with self.assertRaises(ValueError):
                T.cell_of([[1.0, 0.0, 0.0]], [0.0, 0.0, 0.0], radius, edges, bins)

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_numpy_cells_equal_the_tools_cells(self):
        rig, radius = [0.831250012, 0.5, 0.897623479], 1.32162948
        rows = (Q109.split_light_poses(rig, radius, [1.25, 1.75], 700, 4242, "train")
                + Q109.split_light_poses(rig, radius, [0.8, 1.0, 1.5, 2.0, 2.2], 40, 5, "train"))
        for i, r in enumerate(rows):
            r["pose"] = i
        with tempfile.TemporaryDirectory() as tmp:
            lights = Path(tmp) / "lights.csv"
            with open(lights, "w", encoding="utf-8", newline="") as f:
                f.write("pose,split,shell,direction_id,x,y,z\n")
                for r in rows:
                    f.write(f"{r['pose']},{r['split']},{r['shell']},{r['direction_id']},{r['x']!r},{r['y']!r},{r['z']!r}\n")
            out = Path(tmp) / "cells.bin"
            proc = subprocess.run([str(TOOL), "--mode", "cells", "--lights", str(lights),
                                   "--rig", ",".join(T.text9(v) for v in rig), "--radius", T.text9(radius),
                                   "--dir-bins", "16", "--shell-edges", "1,1.5,2", "--out", str(out)],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            tool_cells = np.fromfile(out, np.int32)
        xyz = np.asarray([[r["x"], r["y"], r["z"]] for r in rows])
        mine = T.cell_of(xyz, [T.f32_of_text(v) for v in rig], T.f32_of_text(radius), self.EDGES, 16)
        self.assertEqual(tool_cells.size, len(rows))
        # Lights exactly on a shell edge (ratio 1.0, 1.5, 2.0) can round to either side; everything else must be identical.
        shells = np.asarray([r["shell"] for r in rows])
        clear = ~np.isin(shells, [1.0, 1.5, 2.0])
        self.assertTrue(np.array_equal(mine[clear], tool_cells[clear]))
        self.assertLessEqual(float(np.mean(mine != tool_cells)), 0.2)
        self.assertTrue((tool_cells[shells == 0.8] == -1).all() and (tool_cells[shells == 2.2] == -1).all())


class TestTable(unittest.TestCase):
    def _case(self):
        # 6 training poses in cells 0, 0, 2, 2, 2, -1 over 5 groups.
        visible = np.asarray([[1, 0, 0, 0, 0], [0, 1, 0, 0, 0], [0, 0, 0, 1, 0], [0, 0, 0, 1, 1], [0, 0, 1, 0, 0],
                              [1, 1, 1, 1, 1]], bool)
        return visible, np.asarray([0, 0, 2, 2, 2, -1])

    def test_a_cell_holds_the_union_of_its_poses(self):
        visible, cells = self._case()
        poses, offsets, indices = T.build_table(visible, cells, 4, 1)
        self.assertEqual(poses.tolist(), [2, 0, 3, 0])
        self.assertEqual(offsets.tolist(), [0, 2, 2, 5, 5])
        self.assertEqual(indices.tolist(), [0, 1, 2, 3, 4])

    def test_a_thin_cell_stays_empty(self):
        visible, cells = self._case()
        poses, offsets, indices = T.build_table(visible, cells, 4, 3)
        self.assertEqual(poses.tolist(), [0, 0, 3, 0])
        self.assertEqual(offsets.tolist(), [0, 0, 0, 3, 3])
        self.assertEqual(indices.tolist(), [2, 3, 4])

    def test_the_union_is_conservative_for_every_training_pose(self):
        rng = np.random.default_rng(162)
        visible = rng.random((400, 60)) < 0.2
        cells = rng.integers(0, 32, 400)
        poses, offsets, indices = T.build_table(visible, cells, 32, 1)
        rows, hit = T.table_rows(60, poses, offsets, indices, cells)
        self.assertTrue(hit.all())
        self.assertFalse((visible & ~rows).any(), "no training pose loses a group it saw")
        self.assertLess(rows.mean(), 1.0)

    def test_file_round_trip_and_refusals(self):
        visible, cells = self._case()
        poses, offsets, indices = T.build_table(visible, cells, 4, 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.bin"
            T.write_table(path, 5, 2, [0.5, 0.25, -1.0], 1.5, [1.0, 2.0], poses, offsets, indices)
            raw = path.read_bytes()
            self.assertEqual(raw[:8], b"X162TBL1")
            self.assertEqual(len(raw), 8 + 16 + 16 + 4 * (2 + 4 + 5 + 5))
            back = T.read_table(path)
            self.assertEqual((back["groups"], back["dir_bins"], back["shell_bins"]), (5, 2, 1))
            self.assertEqual(back["indices"].tolist(), indices.tolist())
            self.assertEqual(back["poses"].tolist(), poses.tolist())
            self.assertAlmostEqual(back["radius"], 1.5)
            path.write_bytes(b"Y" + raw[1:])
            with self.assertRaises(ValueError):
                T.read_table(path)
            path.write_bytes(raw[:-1])
            with self.assertRaises(ValueError):
                T.read_table(path)
            with self.assertRaises(ValueError):
                T.write_table(path, 4, 2, [0, 0, 0], 1.5, [1.0, 2.0], poses, offsets, indices)  # index 4 of 4 groups
            with self.assertRaises(ValueError):
                T.write_table(path, 5, 3, [0, 0, 0], 1.5, [1.0, 2.0], poses, offsets, indices)  # 9 cells, 4 given

    def test_the_file_layout_is_the_one_the_tool_documents(self):
        text = TABLE_HPP.read_text(encoding="utf-8")
        for needle in ('"X162TBL1"', "uint32   groups, dirBins, shellBins, reserved (0)", "float32  rig[3], radius",
                       "uint32   posesInCell[cells]", "uint32   offsets[cells + 1]"):
            self.assertIn(needle, text)

    def test_one_cell_table_is_the_union_over_every_pose(self):
        visible, _ = self._case()
        poses, offsets, indices = T.one_cell_table(visible[:5, :])
        self.assertEqual((poses.tolist(), offsets.tolist(), indices.tolist()), ([5], [0, 5], [0, 1, 2, 3, 4]))

    def test_rows_hit_and_miss(self):
        visible, cells = self._case()
        poses, offsets, indices = T.build_table(visible, cells, 4, 1)
        rows, hit = T.table_rows(5, poses, offsets, indices, [0, 2, 1, -1])
        self.assertEqual(hit.tolist(), [True, True, False, False])
        self.assertEqual(rows.astype(int).tolist(), [[1, 1, 0, 0, 0], [0, 0, 1, 1, 1], [1, 1, 1, 1, 1], [1, 1, 1, 1, 1]])
        self.assertAlmostEqual(T.hit_rate(hit), 0.5)
        with self.assertRaises(ValueError):
            T.table_rows(5, poses, offsets, indices, [4])


class TestKeepRule(unittest.TestCase):
    def test_final_keep_is_table_and_idea_109s_frustum(self):
        """Design rule 1 on real geometry: with idea 109's frustum_keep_mask, no group outside the light frustum is ever
        kept, on a hit or on a miss; a miss keeps exactly the frustum's groups."""
        rng = np.random.default_rng(109)
        centres = rng.normal(size=(300, 3))
        centres /= np.linalg.norm(centres, axis=1, keepdims=True)
        lo, hi = centres - 0.04, centres + 0.04
        lights = np.asarray([[1.25, 0.0, 0.0], [0.0, 1.75, 0.0], [0.9, 0.9, 0.9], [0.0, 0.0, -3.0]])
        frustum = Q109.frustum_keep_mask(lights, [0.0, 0.0, 0.0], 30.0, 0.05, 20.0, lo, hi).astype(bool)
        self.assertTrue(0.05 < frustum.mean() < 0.9, "the frustum culls but keeps something")
        cells = T.cell_of(lights, [0.0, 0.0, 0.0], 1.0, [1.0, 1.5, 2.0], 4)
        self.assertEqual(int(cells[3]), -1)
        train_visible = rng.random((64, 300)) < 0.02  # each cell's union keeps about half the groups
        train_cells = np.r_[np.full(32, cells[0]), np.full(32, cells[1])]
        poses, offsets, indices = T.build_table(train_visible, train_cells, 32, 4)
        answer, hit = T.table_rows(300, poses, offsets, indices, cells)
        keep = T.final_keep(answer, frustum)
        self.assertEqual(hit.tolist(), [True, True, False, False])
        self.assertFalse((keep & ~frustum).any(), "nothing outside the light frustum is drawn")
        self.assertTrue(np.array_equal(keep[2:], frustum[2:]), "a miss is exactly the frustum mask")
        self.assertTrue((keep[:2].sum(axis=1) <= frustum[:2].sum(axis=1)).all())
        self.assertEqual(T.table_reasons(keep, frustum, hit), [])

    def test_shape_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            T.final_keep(np.ones((2, 3), bool), np.ones((3, 2), bool))

    def test_holes_are_the_visible_groups_dropped(self):
        kept = np.asarray([[1, 0, 1], [0, 0, 1]], bool)
        visible = np.asarray([[1, 1, 0], [0, 1, 1]], bool)
        self.assertAlmostEqual(T.hidden_share(kept, visible), 2 / 4)
        self.assertEqual(T.hidden_share(kept, np.zeros((2, 3), bool)), 0.0)
        self.assertAlmostEqual(T.hidden_share(kept, visible), Q109.hidden_share(kept, visible))

    def test_a_table_that_decides_nothing_is_named(self):
        frustum = np.asarray([[1, 1, 0], [0, 1, 1]], bool)
        self.assertTrue(any("changes nothing" in r for r in T.table_reasons(frustum, frustum, [True, True])))
        self.assertTrue(any("no held-out pose hits" in r for r in T.table_reasons(frustum, frustum, [False, False])))
        self.assertTrue(any("keeps no group" in r for r in T.table_reasons(np.zeros((2, 3), bool), frustum, [True, True])))
        self.assertEqual(T.table_reasons(frustum & np.asarray([[1, 0, 0], [0, 1, 1]], bool), frustum, [True, False]), [])


class TestCost(unittest.TestCase):
    def test_frame_cost_adds_the_three_measured_parts(self):
        cost = T.frame_cost([50_000.0, 40_000.0], [30_000.0, 0.0], [500.0, 400.0], "frustum")
        self.assertEqual(cost.tolist(), [80_500.0, 40_400.0])

    def test_bad_parts_are_rejected(self):
        for gpu, pick, submit in (([1.0], [1.0, 2.0], [1.0]), ([1.0], [-1.0], [1.0]), ([float("nan")], [1.0], [1.0]),
                                  ([0.0], [0.0], [0.0])):
            with self.assertRaises(ValueError):
                T.frame_cost(gpu, pick, submit)

    def test_idea_109s_loss_is_visible_in_this_cost(self):
        """Idea 109's audit numbers for T500k_1 (microseconds): the frustum pass 49.9, the network's pass 13.6 cheaper,
        its inference 26.9. With the decision counted the network arm costs more than the baseline: the frame cost
        ranks it as the audit did."""
        frustum = T.frame_cost([49_900.0], [0.0], [0.0])
        network = T.frame_cost([49_900.0 - 13_600.0], [26_900.0], [0.0])
        self.assertGreater(float(network[0] / frustum[0]), 1.0)

    def test_room_under_two_percent_is_a_problem(self):
        self.assertAlmostEqual(T.room_share(0.75), 0.25)
        self.assertEqual(T.room_problems({"T100k": 0.25, "T250k": 0.02}), [])
        problems = T.room_problems({"T100k": 0.25, "T250k": 0.019, "T500k": float("nan")})
        self.assertEqual(len(problems), 2)
        self.assertIn("T250k", problems[0])

    def test_pct_faster_words(self):
        self.assertEqual(T.pct_faster(0.8), "20.0 % faster")
        self.assertEqual(T.pct_faster(1.05), "5.0 % slower")
        self.assertEqual(T.pct_faster(float("nan")), "n/a")


class TestCsv(unittest.TestCase):
    HEADER = {"tool": "nosp_x162_shadow_table", "renderer": "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2",
              "vendor": "NVIDIA Corporation", "power_start": "1", "power_end": "1", "allow_battery": "0",
              "adjacent_same_mesh": "0", "order_seed": "20261309", "warmup": "5", "repeats": "20", "draws": "64",
              "ns_per": "frame", "map": "1024", "fovy": "30", "near": "0.05", "far": "20", "poses": "2", "groups": "3",
              "triangles": "9", "pick_checksum": "0", "discrete_exports": "1"}

    def _write(self, tmp: str, columns=None) -> Path:
        path = Path(tmp) / "run_shadow.csv"
        lines = [f"# {k}={v}" for k, v in self.HEADER.items()]
        lines.append(",".join(columns or T.SHADOW_COLUMNS))
        lines += ["0,frustum,2,6,1,0,-1,50000.5,49000,30000,31000,400", "1,frustum,3,9,1,0,-1,60000,59000,30500,32000,410",
                  "0,table_seed7,1,3,1,1,11,40000,39000,9000,9500,390", "1,table_seed7,3,9,1,0,-1,60000,59000,30600,32000,410"]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_reader_types_the_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            header, rows = T.read_shadow_csv(self._write(tmp))
        self.assertEqual(header["renderer"], self.HEADER["renderer"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[2]["cell"], 11)
        self.assertEqual(T.arm_series(rows, "frustum", 2, "gpu_ns_median").tolist(), [50000.5, 60000.0])
        self.assertEqual(T.arm_series(rows, "table_seed7", 2, "hit").tolist(), [1.0, 0.0])
        with self.assertRaises(ValueError):
            T.arm_series(rows, "frustum", 3, "gpu_ns_median")
        with self.assertRaises(ValueError):
            T.arm_series(rows, "oracle", 2, "gpu_ns_median")

    def test_wrong_columns_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                T.read_shadow_csv(self._write(tmp, columns=T.SHADOW_COLUMNS[:-1]))

    def test_the_tool_writes_these_columns_and_header_keys(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        joined = text.replace('"\n           "', "")
        self.assertIn(",".join(T.SHADOW_COLUMNS), joined)
        for key in T.HEADER_KEYS:
            self.assertIn(f'"# {key}=', text, key)

    def test_header_problems(self):
        ok = dict(order_seed=20261309, warmup=5, repeats=20, draws=64, allow_battery=False)
        self.assertEqual(T.header_problems(self.HEADER, **ok), [])
        self.assertTrue(T.header_problems({k: v for k, v in self.HEADER.items() if k != "vendor"}, **ok))
        self.assertTrue(T.header_problems(dict(self.HEADER, repeats="3"), **ok))
        self.assertTrue(T.header_problems(dict(self.HEADER, adjacent_same_mesh="2"), **ok))
        self.assertTrue(T.header_problems(dict(self.HEADER, ns_per="query"), **ok))
        self.assertTrue(T.header_problems(dict(self.HEADER, power_end="0"), **ok))
        self.assertEqual(T.header_problems(dict(self.HEADER, power_end="0"), **dict(ok, allow_battery=True)), [])


class TestFlowAndTool(unittest.TestCase):
    def test_arm_names(self):
        self.assertEqual(T.arm_names([4242, 7]), ["full", "frustum_tuned", "frustum_tuned_b", "frustum", "frustum_tree",
                                                  "oracle", "table_seed4242", "table_seed7"])

    def test_no_arm_or_ablation_of_idea_146_is_gated_or_named_in_the_flow(self):
        text = RUN_FLOW.read_text(encoding="utf-8") + CORE.read_text(encoding="utf-8")
        for old in ("full_b\"", "CONST_ARM", "const_table\"", "one_cell_table(visible)"):
            self.assertNotIn(old, text)
        self.assertIn('ORACLE_ARM = "oracle"', CORE.read_text(encoding="utf-8"))

    def test_stage_list_puts_the_room_pre_check_before_the_long_stages(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        line = next(l for l in text.splitlines() if l.startswith("STAGES = ["))
        tail = text[text.index(line):].split("]")[0]
        names = [part.split("_stage")[0].strip() for part in tail.replace("STAGES = [", "").split(",")]
        self.assertEqual(names, ["source", "tool", "room", "estimate", "poses", "labels", "table", "draw", "score", "summary"])

    def test_no_function_or_call_named_decide(self):
        for path in (RUN_FLOW, CORE):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.assertNotEqual(node.name, "decide", path.name)
                if isinstance(node, ast.Call):
                    name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                    self.assertNotEqual(name, "decide", f"{path.name}:{node.lineno}")
        self.assertIn("ctx.decide_gate(result", RUN_FLOW.read_text(encoding="utf-8"))

    def test_flow_never_trains_or_runs_a_network(self):
        text = RUN_FLOW.read_text(encoding="utf-8") + CORE.read_text(encoding="utf-8")
        for needle in ("onnxruntime", "import torch", "train_node_net", "np.random", "InferenceSession"):
            self.assertNotIn(needle, text)

    def test_tool_times_the_decision_apart_from_the_gpu_query(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        pick = text.index("// Phase 1, the decisions")
        begin = text.index("if (timed) timer.Begin(slot);")
        end = text.index("timer.End();", begin)
        self.assertLess(pick, begin)
        self.assertNotIn("RunPick", text[begin:end], "no decision runs inside the GPU query")
        self.assertIn("MultiDrawBound", text[begin:end])
        self.assertIn("volatile float eyeFeed[3]", text)

    def test_tool_final_list_is_table_and_frustum(self):
        text = TABLE_HPP.read_text(encoding="utf-8")
        body = text[text.index("inline int PickTable("):text.index("inline int PickMask(")]
        self.assertEqual(body.count("BoxInside(p, s.boxes + 6 * g)"), 2, "hit and miss both test the frustum")

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_tool_self_check_passes(self):
        proc = subprocess.run([str(TOOL), "--self-check"], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("self-check ok", proc.stdout)

    @unittest.skipUnless(TOOL.is_file() and CFG["tool_sha256"], "the tool is not built or not pinned")
    def test_tool_matches_its_pin(self):
        self.assertEqual(_sha(TOOL), CFG["tool_sha256"])

    def test_launcher_checks_integrity_first_and_returns_the_flow_code(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertLess(text.index("check_integrity.bat"), text.index("scripts\\run_flow.py\" %*"))
        self.assertIn("exit /b %errorlevel%", text)


class TestTunedKernel(unittest.TestCase):
    TUNED = IDEA / "cpp" / "src" / "x162_tuned.hpp"
    CMAKE = IDEA / "cpp" / "CMakeLists.txt"

    def test_tuned_kernel_has_a_scalar_twin_and_an_avx2_path(self):
        text = self.TUNED.read_text(encoding="utf-8")
        for name in ("TestPlanesScalar(", "TestPlanesAvx2(", "PickFrustumTuned(", "PickTableTuned(", "EmitKeep("):
            self.assertIn(name, text)
        self.assertIn("_mm256_cmp_ps(t, zero, _CMP_NLT_UQ)", text)

    def test_tuned_kernel_has_no_sort_and_no_fused_multiply_add(self):
        text = self.TUNED.read_text(encoding="utf-8")
        self.assertNotIn("std::sort", text)
        self.assertNotIn("_mm256_fmadd", text)
        self.assertNotIn("std::fma", text)

    def test_tuned_kernel_is_branch_free_per_box(self):
        text = self.TUNED.read_text(encoding="utf-8")
        body = text[text.index("inline void TestPlanesScalar("):text.index("#if defined(__AVX2__)\n// AVX2 kernel")]
        self.assertIn("(t < 0.0f) ? 0u : 1u", body)
        self.assertNotIn("return false", body)

    def test_avx2_is_compiled_for_this_tool_only(self):
        text = self.CMAKE.read_text(encoding="utf-8")
        self.assertIn("/arch:AVX2", text)
        flag_line = next(l for l in text.splitlines() if "target_compile_options(nosp_x162_shadow_table" in l)
        self.assertIn("/arch:AVX2", flag_line)

    def test_tool_self_check_covers_the_tuned_kernels(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("void TunedSelfCheck(int& failed)", text)
        self.assertIn("AVX2 and scalar keep the same boxes on every random frustum", text)
        self.assertIn("the table arm keeps exactly", text)
        self.assertIn("tuned_scalar_differs=0", text)

    def test_reused_training_labels_and_poses_are_pinned_and_match(self):
        reuse = CFG["labels_reuse"]
        self.assertEqual(len(reuse["labels_file_pins"]), 27)
        self.assertEqual(len(reuse["poses_file_pins"]), 27)
        for rel, want in reuse["poses_file_pins"].items():
            self.assertEqual(_sha(REPO / rel), want, rel)
        for rel, want in reuse["labels_file_pins"].items():
            path = REPO / rel
            self.assertTrue(path.is_file(), rel)
            self.assertEqual(_sha(path), want, rel)

    def test_the_reuse_is_read_only_of_idea_146(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("playground/_output/146_shadow_caster_table_frustum/full/06_labels", json.dumps(CFG["labels_reuse"]))
        self.assertNotIn('open(fc.REPO / reuse["labels_dir"]', text)
        self.assertNotIn("write_bytes", text[text.index("def labels_stage"):text.index("def table_stage")])


class TestEstimateAndTree(unittest.TestCase):
    def test_labels_units_and_scaling(self):
        self.assertEqual(T.estimate_labels_units([2, 3], [4, 0]), 2 * 5 + 3 * 1)
        self.assertEqual(T.scale_seconds(1.0, 8, 16), 2.0)
        with self.assertRaises(ValueError):
            T.estimate_labels_units([1], [1, 2])
        with self.assertRaises(ValueError):
            T.scale_seconds(0.0, 8, 16)

    def test_full_run_estimate_is_the_audit_scale(self):
        # 9 meshes, 3 seeds of 8192 training poses, 128 held-out poses each, idea 109's group counts.
        groups = [1372, 1464, 1902, 3177, 3284, 3315, 6308, 6318, 6889]
        poses = [128 + 3 * 8192] * 9
        units = T.estimate_labels_units(poses, groups)
        self.assertEqual(units, sum(p * (g + 1) for p, g in zip(poses, groups)))
        self.assertGreater(units, 800_000_000)   # the labels' work in group queries: the reason the stage is long

    def test_the_tree_is_built_once_before_the_timed_loop(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertLess(text.index("BuildBoxTree(scene.boxes"), text.index("if (timed) timer.Begin(slot);"))
        self.assertIn("ArmKind::FrustumTree", text)
        self.assertIn("\"frustum_tree\"", text)

    def test_tree_stays_exact_by_construction_and_by_the_self_check(self):
        text = TABLE_HPP.read_text(encoding="utf-8")
        self.assertIn("inline int PickTree(", text)
        self.assertIn("BoxWithin(p, node.box)", text)
        self.assertIn("loose", text)
        self.assertIn("the box tree", TOOL_SRC.read_text(encoding="utf-8"))

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_tree_walk_equals_the_flat_loop_on_the_quick_meshs_held_out_poses(self):
        # the quick mesh (T100k_1) is read from idea 109's full run, the one run quick mode reads
        run = CFG["source_runs"]["full"]
        state_path = REPO / run["root"] / "state.json"
        if not state_path.is_file():
            self.skipTest("idea 109's full state is absent")
        st = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        mesh = CFG["quick_mesh"]
        src = st["source"]["outputs"]["meshes"][mesh]
        tree_out = st["tree"]["outputs"]["groups"][mesh]
        lights = st["poses"]["outputs"]["poses"][mesh]["lights"]["heldout"]
        obj = [a for a in src["mesh_args"] if str(a).lower().endswith(".obj")][0]
        near = CFG["light_poses"]["near_factor"] * float(tree_out["radius"])
        far = CFG["light_poses"]["far_factor"] * float(tree_out["radius"])
        args = [str(TOOL), "--mode", "trees", "--mesh", obj, "--group-of", str(REPO / run["root"] / tree_out["group_of"]),
                "--lights", str(REPO / run["root"] / lights), "--rig", ",".join(repr(float(v)) for v in src["rig_centre"]),
                "--fovy", str(CFG["light_poses"]["fovy"]), "--map", str(CFG["light_poses"]["map_size"]),
                "--near", repr(near), "--far", repr(far), "--out", str(IDEA / "_unused")]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("equals the flat loop on 128 poses, differs on 0", proc.stdout)

    def test_quick_mode_times_one_real_tier_mesh_from_the_full_run(self):
        self.assertEqual(CFG["quick_mesh"], "T100k_1")
        self.assertNotIn("quick", CFG["source_runs"])
        self.assertLessEqual(int(CFG["quick_directions_heldout"]) * 2, 128)
        self.assertLessEqual(float(CFG["quick_max_min"]), 5.0)
        self.assertGreaterEqual(int(CFG["draw"]["quick_repeats"]), 12)
        self.assertEqual(int(CFG["draw"]["draws"]), 64)   # the same frames per timed slot as the full run


if __name__ == "__main__":
    unittest.main()


class TestToolReadsThePythonTable(unittest.TestCase):
    """Regression (quick run 2026-11-19): the flow's table file, written by Python, must be read by the tool. The magic literal
    in x162_table.hpp had kept idea 146's digits, so the tool exited 2 on every table arm. These checks catch it, and the
    real-mesh draw runs one round when the mesh, the group map and the held-out poses are present."""

    def test_header_magic_literal_equals_the_python_magic(self):
        text = (IDEA / "cpp" / "src" / "x162_table.hpp").read_text(encoding="utf-8")
        magic = "".join(ch for ch in text[text.index("kTableMagic[8] = {") + 18:].split("}")[0] if ch.isalnum())
        self.assertEqual(magic.encode(), T.TABLE_MAGIC)

    @unittest.skipUnless(TOOL.is_file(), "the tool is not built")
    def test_tool_draws_a_python_written_table_on_the_real_mesh_one_round(self):
        mesh = REPO / "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj"
        group_of = REPO / "playground/_output/109_shadow_caster_culling/full/03_tree/T100k_1/groups_group_of.bin"
        lights = IDEA.parent / "_output" / IDEA.name / "quick" / "01_source" / "T100k_1" / "heldout_lights_quick.csv"
        visible_path = lights.with_name("heldout_visible_quick.bin")
        for p in (mesh, group_of, lights, visible_path):
            if not p.is_file():
                self.skipTest(f"{p.name} is not present")
        rows = len(lights.read_text(encoding="utf-8").splitlines()) - 1
        groups = visible_path.stat().st_size // rows
        visible = np.fromfile(visible_path, np.uint8).reshape(rows, groups)
        rig = [1.04999995, 0.5, 0.490914166]
        poses, offsets, indices = T.one_cell_table(visible)
        with tempfile.TemporaryDirectory() as tmp:
            table = Path(tmp) / "table.bin"
            T.write_table(table, groups, 1, rig, 1.0, [0.5, 10.0], poses, offsets, indices)
            out = Path(tmp) / "run"
            args = [TOOL, "--mode", "draw", "--mesh", mesh, "--group-of", group_of, "--lights", lights,
                    "--rig", ",".join(str(v) for v in rig), "--fovy", "30.0", "--map", "256", "--near", "0.0610048785",
                    "--far", "24.4019514", "--draws", "2", "--warmup", "0", "--repeats", "1", "--order-seed", "20261309",
                    "--arm", "full=full", "--arm", "frustum_tuned=frustum_tuned", "--arm", "frustum_tuned_b=frustum_tuned_b",
                    "--arm", f"table_seed0=table:{table}", "--out", out, "--allow-battery"]
            proc = subprocess.run([str(a) for a in args], capture_output=True, text=True, timeout=170)
            if proc.returncode == 3:
                self.skipTest("the GPU tool needs a display or device here")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            shadow = Path(f"{out}_shadow.csv").read_text(encoding="utf-8").splitlines()
            data = [l for l in shadow if l and not l.startswith("#") and not l.startswith("pose,")]
            self.assertEqual(len(data), 4 * rows)

