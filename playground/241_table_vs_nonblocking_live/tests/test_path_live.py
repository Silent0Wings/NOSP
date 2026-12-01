"""Idea 240: the rules of path_core (path frames, shells, the poses file, the table lookup, live_prev2, holes), the config's
pins and stage estimates, and static rules for the idea's files (no em dash, no banned word, random draws only inside
split_* or train_* functions). No GPU, no tool run."""
from __future__ import annotations

import ast
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import path_core as PC  # noqa: E402

BANNED_WORD = "ag" + "ent"  # written this way so this file does not contain the word itself
EM_DASH = chr(0x2014)


class PathTests(unittest.TestCase):
    def setUp(self):
        self.u, self.v = PC.split_path_plane(20261602, 2.0 * 107, 0.9)

    def test_plane_is_orthonormal_and_deterministic(self):
        self.assertAlmostEqual(float(self.u @ self.u), 1.0, places=9)
        self.assertAlmostEqual(float(self.v @ self.v), 1.0, places=9)
        self.assertAlmostEqual(float(self.u @ self.v), 0.0, places=9)
        u2, v2 = PC.split_path_plane(20261602, 2.0 * 107, 0.9)
        self.assertTrue(np.array_equal(u2, self.u) and np.array_equal(v2, self.v))

    def test_frames_step_by_the_path_angle(self):
        for step in PC.PATHS.values():
            d = PC.path_directions(self.u, self.v, step, 108)
            self.assertEqual(d.shape, (108, 3))
            self.assertTrue(np.allclose(np.linalg.norm(d, axis=1), 1.0))
            ang = np.degrees(np.arccos(np.clip(np.sum(d[1:] * d[:-1], axis=1), -1.0, 1.0)))
            self.assertTrue(np.allclose(ang, step, atol=1e-6))

    def test_the_fast_arc_stays_usable_for_the_up_axis(self):
        d = PC.path_directions(self.u, self.v, PC.PATHS["fast"], 108)
        self.assertLessEqual(float(np.max(np.abs(d[:, 1]))), 0.9 + 1e-9)

    def test_eyes_sit_at_the_distance_about_the_rig_centre(self):
        rig = np.asarray([1.05, 0.5, 0.490914166])
        d = PC.path_directions(self.u, self.v, 0.5, 10)
        eyes = PC.path_eyes(rig, 15.1737785, d)
        self.assertTrue(np.allclose(np.linalg.norm(eyes - rig, axis=1), 15.1737785))

    def test_shell_is_the_nearest_host_distance_and_must_sit_on_one(self):
        host = np.asarray([7.58688927, 15.1737785, 30.3475571])
        self.assertEqual(PC.nearest_shell(np.asarray([15.1737785]), host).tolist(), [1])
        with self.assertRaises(ValueError):
            PC.nearest_shell(np.asarray([10.0]), host)


class PosesFileTests(unittest.TestCase):
    def test_angles_follow_idea_95s_convention(self):
        # One row of idea 95's stored poses.csv for T100k_1 (row 0): its eye, target and its azimuth, elevation, radius.
        eye = np.asarray([[1.22120607, -1.00767982, 0.485851705]])
        target = np.asarray([1.04999995, 0.5, 0.490914166])
        text = PC.poses_text(eye, target, 45.0, "test")
        lines = [ln for ln in text.splitlines() if not ln.startswith("#")]
        self.assertEqual(lines[0], "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius")
        cols = lines[1].split(",")
        self.assertEqual(len(cols), 14)
        self.assertAlmostEqual(float(cols[11]), 358.306305, places=3)
        self.assertAlmostEqual(float(cols[12]), -83.5186691, places=3)
        self.assertAlmostEqual(float(cols[13]), 1.51737785, places=3)
        self.assertEqual(cols[7:10], ["0", "1", "0"])


class TableLookupTests(unittest.TestCase):
    def test_keep_is_the_answer_row_of_the_frames_bucket(self):
        from path_core import Q  # the table's own key function (idea 132 over idea 73)
        rng = np.random.default_rng(3)  # test data only (not in the flow)
        answers = rng.integers(0, 2, size=(Q.n_keys(), 12)).astype(np.uint8)
        d = PC.path_directions(*PC.split_path_plane(20261602, 214.0, 0.9), 2.0, 6)
        shells = np.asarray([1] * 6, np.int64)
        keep, keys = PC.lookup_keep(answers, d, shells)
        self.assertEqual(keep.shape, (6, 12))
        self.assertTrue(np.array_equal(keep, answers[keys]))

    def test_non_binary_answers_are_rejected(self):
        from path_core import Q
        answers = np.full((Q.n_keys(), 4), 2, np.uint8)
        d = PC.path_directions(*PC.split_path_plane(20261602, 214.0, 0.9), 2.0, 2)
        with self.assertRaises(ValueError):
            PC.lookup_keep(answers, d, np.asarray([0, 0], np.int64))


class MaskRuleTests(unittest.TestCase):
    def test_live_prev2_is_the_union_of_the_two_previous_frames(self):
        vis = np.asarray([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], np.uint8)
        m = PC.live_prev2_mask(vis)
        self.assertEqual(m.tolist(), [[1, 0, 0, 0], [1, 0, 0, 0], [1, 1, 0, 0], [0, 1, 1, 0]])

    def test_live_prev2_with_one_frame(self):
        vis = np.asarray([[1, 1]], np.uint8)
        self.assertEqual(PC.live_prev2_mask(vis).tolist(), [[1, 1]])

    def test_holes_are_visible_and_not_drawn(self):
        vis = np.asarray([[1, 1, 0], [1, 0, 1]], np.uint8)
        mask = np.asarray([[1, 0, 0], [1, 1, 0]], np.uint8)
        self.assertEqual(PC.holes_against(vis, mask).tolist(), [1, 1])
        with self.assertRaises(ValueError):
            PC.holes_against(vis, mask[:1])


class GateTests(unittest.TestCase):
    def row(self, unit, dev, half):
        return {"unit": unit, "aa_abs_dev": dev, "aa_half_width": half}

    def test_every_path_must_hold_the_validity_lines(self):
        rows = [self.row(f"m{i}", 1e-4, 1e-4) for i in range(6)]
        self.assertEqual(PC.GATE_SPEC.evaluate(rows, expected=6).verdict, "PASS")
        rows[3] = self.row("m3", 0.01, 0.0)
        self.assertEqual(PC.GATE_SPEC.evaluate(rows, expected=6).verdict, "FAIL")

    def test_quantifier_phrase_is_quoted_in_the_gate(self):
        self.assertIn(PC.GATE_SPEC.quantifier_phrase, PC.GATE)


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((IDEA / "configs" / "table_vs_live_path.json").read_text(encoding="utf-8"))

    def test_pins_are_filled_and_cover_the_table_inputs(self):
        pins = self.cfg["pins"]
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", v) for v in pins.values()))
        self.assertEqual(pins[self.cfg["tool"]], self.cfg["tool_sha256"])
        for m in self.cfg["meshes"]:
            self.assertTrue(any(f"idea100__{m}__seed1337/bucket_answers.npz" in k for k in pins))
            self.assertTrue(any(f"idea100__{m}__seed1337.npz" in k for k in pins))
            self.assertTrue(any(k.endswith(f"05_costs/{m}/poses.csv") for k in pins))

    def test_paths_and_frames(self):
        self.assertEqual(self.cfg["paths"], ["slow", "fast"])
        self.assertEqual(self.cfg["frames"], 108)
        self.assertEqual(self.cfg["quick_frames"], 12)
        self.assertEqual(PC.PATHS, {"slow": 0.5, "fast": 2.0})
        self.assertEqual(PC.PATH_FRAMES, 108)

    def test_run_settings_are_idea_145s(self):
        self.assertEqual((self.cfg["warmup"], self.cfg["repeats"], self.cfg["draws"], self.cfg["live_draws"]),
                         (5, 20, 512, 16))
        self.assertEqual(self.cfg["order_seed"], 20261450)
        self.assertEqual(self.cfg["aa_ratio_max"], 0.0025)
        self.assertEqual(self.cfg["aa_half_width_max"], 0.005)

    def test_stage_estimates_and_timeouts(self):
        stages = self.cfg["stages"]
        self.assertEqual(list(stages), ["source", "prepass", "masks", "holes", "timing", "summary"])
        for name, st in stages.items():
            self.assertIn(st["device"], ("cpu", "gpu"))
            self.assertGreaterEqual(st["timeout_seconds"], 2 * st["estimate_seconds"])
        total = sum(st["estimate_seconds"] for st in stages.values())
        self.assertEqual(total, self.cfg["total_estimate_seconds"])


class StaticTests(unittest.TestCase):
    def test_no_em_dash_and_no_banned_word_in_the_idea_files(self):
        files = [p for p in IDEA.rglob("*") if p.is_file() and p.suffix in {".py", ".md", ".json", ".bat"}
                 and "__pycache__" not in p.parts]
        self.assertTrue(files)
        for p in files:
            text = p.read_text(encoding="utf-8")
            self.assertNotIn(EM_DASH, text, p.name)
            self.assertIsNone(re.search(rf"\b{BANNED_WORD}", text, re.IGNORECASE), p.name)

    def test_random_draws_only_inside_split_or_train_functions(self):
        for name in ("scripts/path_core.py", "scripts/run_flow.py"):
            tree = ast.parse((IDEA / name).read_text(encoding="utf-8"))
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                src = ast.get_source_segment((IDEA / name).read_text(encoding="utf-8"), fn) or ""
                uses = re.search(r"random|default_rng", src)
                if uses:
                    self.assertTrue(fn.name.startswith(("split", "train")), f"{name}:{fn.name} draws random numbers")


if __name__ == "__main__":
    unittest.main()


class NeverWaitingArms241(unittest.TestCase):
    """Idea 241: the two never-waiting arms are in the arm list, in the tool's tokens, and the tool is this folder's."""

    def test_arm_names_and_tokens(self):
        import path_core as PC241
        self.assertEqual(PC241.NW_ARMS, ("live_nw", "live_nw16"))
        self.assertIn("live_nw=prev", PC241.LIVE_TOKENS)
        self.assertIn("live_nw16=prev:16", PC241.LIVE_TOKENS)
        self.assertEqual(PC241.ARMS[:2], ("full", "full_b"))
        for arm in PC241.NW_ARMS:
            self.assertIn(arm, PC241.ARMS)
        self.assertEqual(len(set(PC241.ARMS)), len(PC241.ARMS))

    def test_config_names_this_folders_tool(self):
        import json
        from pathlib import Path
        cfg = json.loads((Path(__file__).resolve().parents[1] / "configs" / "table_vs_live_path.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["tool"], "build-variants/x241/bin/nosp_x241_table_vs_live.exe")
        self.assertEqual(cfg["pins"][cfg["tool"]], cfg["tool_sha256"])
        self.assertNotIn("build-variants/x145/bin/nosp_x145_table_vs_live.exe", cfg["pins"])

    def test_tool_source_documents_the_arm(self):
        from pathlib import Path
        src = (Path(__file__).resolve().parents[1] / "cpp" / "src" / "nosp_x241_table_vs_live.cpp").read_text(encoding="utf-8")
        self.assertIn("PassedNoWait", src)
        self.assertIn("NAME=prev:16 is the never-waiting arm", src)
