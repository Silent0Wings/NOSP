"""
Idea 119: the gate, the config keys, the baseline and the ablation choices on hand cases, the synthetic content (the probe layout
on the held-out cap cone, the truth environment, the baked tiles), the guards (no blend to do, a network that does not decide),
the CSV round trips and the stage list. No binaries are run; the flow and the tool are read as text.
Run: python -m pytest -q playground/119_reflection_probe_choice/tests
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

import reflection_probe_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_reflection_probe_choice.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x119_reflection_probe_choice.cpp"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
CFG = json.loads((IDEA / "configs" / "reflection_probe_choice.json").read_text(encoding="utf-8"))
CAP_MIN_Y = 0.72  # the held-out cap cone's lowest height (idea 95's prepare stage records 0.72 to 0.73 on the 9 meshes)


def cap_cone_directions(n: int, ymin: float, rng: np.random.Generator) -> np.ndarray:
    """n unit directions with height in [ymin, 1] (a test stand-in for the held-out cap cone of real cameras)."""
    y = rng.uniform(ymin, 1.0, n)
    phi = rng.uniform(0.0, 2.0 * np.pi, n)
    s = np.sqrt(1.0 - y * y)
    return np.column_stack([s * np.cos(phi), y, s * np.sin(phi)])


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_declared_as_redesigned_and_tagged(self):
        self.assertTrue(Q.DECLARED.startswith("REDESIGNED 2026-11-13"))
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_quality_gate_against_the_best_constant_probe(self):
        self.assertIn("ground-truth reflection", Q.GATE)
        self.assertIn("the best constant probe's frame", Q.GATE)
        self.assertIn("chosen before the held-out views are read", Q.GATE)
        self.assertIn("nearest-to-camera probe rule", Q.GATE)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria}, {"median_ratio_vs_nearest", "ci_upper_vs_nearest"})

    def test_aa_control_is_a_determinism_check(self):
        self.assertIn("a determinism check, not a noise control", Q.GATE)

    def test_one_row_per_tier_with_two_criteria(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)

    def test_guards_and_reporting_are_in_the_gate_text(self):
        for needle in ("fewer than 20 % of the held-out far cap views", "one probe on every view",
                       "equals the baseline's nearer probe", "reported beside the gate, never gated",
                       "recorded as unearned"):
            self.assertIn(needle, Q.GATE)

    def test_ablations_are_the_constant_and_distance_rules(self):
        self.assertEqual(Q.ABLATIONS, ("constant", "distance"))
        self.assertEqual(Q.arm_names([1337])[-2:], ["ablation_constant", "ablation_distance"])


class TestConfig(unittest.TestCase):
    def test_pins_are_dicts_and_digests_are_strings(self):
        self.assertIsInstance(CFG["pins"], dict)
        self.assertIsInstance(CFG["tool_sha256"], str)
        for run in CFG["source_runs"].values():
            self.assertIn("idea95_root", run)
            self.assertIn("idea95_state_sha256", run)

    def test_recipe(self):
        self.assertEqual((CFG["draws"], CFG["warmup"], CFG["repeats"]), (512, 5, 20))
        self.assertEqual(CFG["train"]["seeds"], [1337, 2024, 7])
        self.assertEqual(CFG["seed_probes"], 20261119)
        self.assertEqual(CFG["seed_env"], 20261129)
        self.assertEqual(CFG["min_blend_share"], Q.MIN_BLEND_SHARE)

    def test_tool_path_is_the_x119_build(self):
        self.assertEqual(CFG["tool"], "build-variants/x119/bin/nosp_x119_reflection_probe_choice.exe")


class TestSplitContent(unittest.TestCase):
    def test_probes_are_deterministic_on_the_cap_cone_and_far_shells(self):
        rig = np.array([1.0, 2.0, 3.0])
        pos, rad = Q.split_probes(rig, 2.0, 8, 20261119, CAP_MIN_Y)
        again = Q.split_probes(rig, 2.0, 8, 20261119, CAP_MIN_Y)
        np.testing.assert_array_equal(pos, again[0])
        np.testing.assert_array_equal(rad, again[1])
        self.assertEqual(pos.shape, (8, 3))
        d = pos - rig
        dist = np.linalg.norm(d, axis=1)
        shells = np.array(Q.SHELL_DISTANCES) * 2.0
        for x in dist:
            self.assertTrue(np.isclose(x, shells, rtol=1e-9).any())
        self.assertTrue(((d[:, 1] / dist) >= CAP_MIN_Y - 1e-9).all())  # every direction lies in the cap cone
        lo, hi = Q.RADIUS_RANGE
        self.assertTrue(((rad >= lo * dist - 1e-9) & (rad <= hi * dist + 1e-9)).all())

    def test_probes_reject_bad_input(self):
        with self.assertRaises(ValueError):
            Q.split_probes([0, 0, 0], 0.0, 4, 1, CAP_MIN_Y)
        with self.assertRaises(ValueError):
            Q.split_probes([0, 0, 0], 1.0, 0, 1, CAP_MIN_Y)
        with self.assertRaises(ValueError):
            Q.split_probes([0, 0, 0], 1.0, 4, 1, 1.0)

    def test_cap_cone_views_blend_on_a_real_share(self):
        # The guard the flow applies to the real held-out views, checked here on synthetic cap-cone views: 36 directions at
        # each far shell (2, 4, 8 unit radii), the probes drawn from the same cone with the default seed.
        rng = np.random.default_rng(7)
        cams = np.concatenate([cap_cone_directions(36, CAP_MIN_Y, rng) * s for s in Q.SHELL_DISTANCES])
        pos, rad = Q.split_probes([0.0, 0.0, 0.0], 1.0, CFG["probes"], CFG["seed_probes"], CAP_MIN_Y)
        choice = Q.baseline_choice(cams, pos, rad)
        share = float(np.mean(choice["samples"] == 2))
        self.assertGreaterEqual(share, CFG["min_blend_share"])
        self.assertLess(share, 1.0)  # not every view blends: the choice still has views to decide
        self.assertEqual(Q.coverage_problems(choice, CFG["min_blend_share"]), [])

    def test_environment_is_bounded_and_deterministic(self):
        env = Q.split_env(CFG["seed_env"])
        w = np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]])
        col = Q.env_colour(w, env)
        self.assertEqual(col.shape, (3, 3))
        self.assertTrue(((col >= 0.0) & (col <= 1.0)).all())
        np.testing.assert_array_equal(col, Q.env_colour(w, Q.split_env(CFG["seed_env"])))

    def test_env_file_round_trip(self):
        env = Q.split_env(CFG["seed_env"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_env(Path(tmp) / "env.csv", env)
            back = Q.read_env(path)
        np.testing.assert_allclose(back["k"], env["k"], rtol=1e-8)
        np.testing.assert_allclose(back["phase"], env["phase"], rtol=1e-8)
        np.testing.assert_allclose(back["amp"], env["amp"], rtol=1e-8)

    def test_baked_tile_at_the_rig_is_the_environment_along_each_texel(self):
        # A probe at the rig centre sees the environment sphere along the texel's own direction, so its tile must hold the
        # environment at the texel's direction (up to the byte rounding of the atlas).
        env = Q.split_env(CFG["seed_env"])
        size = 8
        atlas = Q.split_probe_atlas(np.array([[0.0, 0.0, 0.0]]), [0.0, 0.0, 0.0], 12.0, size, env)
        centres = (np.arange(size) + 0.5) / size
        v, u = np.meshgrid(centres, centres, indexing="ij")
        phi, theta = 2.0 * np.pi * (u - 0.5), np.pi * v
        r = np.stack([np.sin(theta) * np.cos(phi), np.cos(theta), np.sin(theta) * np.sin(phi)], axis=-1).reshape(-1, 3)
        want = Q.env_colour(r, env).reshape(size, size, 3) * 255.0
        got = atlas[:, :size, :3].astype(np.float64)
        self.assertLess(float(np.max(np.abs(got - want))), 1.0)

    def test_baked_tiles_differ_between_probes_away_from_the_rig(self):
        env = Q.split_env(CFG["seed_env"])
        pos = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0]])
        atlas = Q.split_probe_atlas(pos, [0.0, 0.0, 0.0], 12.0, 16, env)
        self.assertEqual(atlas.shape, (16, 2 * 16, 4))
        self.assertFalse(np.array_equal(atlas[:, :16], atlas[:, 16:]))  # parallax: the tiles are not copies

    def test_baked_tiles_need_probes_inside_the_sphere(self):
        env = Q.split_env(CFG["seed_env"])
        with self.assertRaises(ValueError):
            Q.split_probe_atlas(np.array([[20.0, 0.0, 0.0]]), [0.0, 0.0, 0.0], 12.0, 8, env)

    def test_holdout_split_is_seeded_and_disjoint(self):
        tr, ho = Q.split_holdout(50, 0.1, 20261119)
        self.assertEqual(ho.size, 5)
        self.assertEqual(np.intersect1d(tr, ho).size, 0)
        self.assertEqual(np.union1d(tr, ho).size, 50)
        tr2, ho2 = Q.split_holdout(50, 0.1, 20261119)
        np.testing.assert_array_equal(ho, ho2)
        with self.assertRaises(ValueError):
            Q.split_holdout(1, 0.5, 1)


class TestBaseline(unittest.TestCase):
    POS = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [5.0, 0.0, 0.0]])
    RAD = np.array([1.0, 1.0, 1.0])

    def test_two_containing_probes_blend(self):
        c = Q.baseline_choice([[0.25, 0.0, 0.0]], self.POS, self.RAD)
        self.assertEqual(int(c["samples"][0]), 2)
        self.assertEqual((int(c["probe0"][0]), int(c["probe1"][0])), (0, 1))
        self.assertAlmostEqual(float(c["weight0"][0]), 0.75)

    def test_one_containing_probe_is_one_sample(self):
        c = Q.baseline_choice([[4.5, 0.0, 0.0]], self.POS, self.RAD)
        self.assertEqual(int(c["samples"][0]), 1)
        self.assertEqual(int(c["probe0"][0]), 2)

    def test_none_containing_takes_the_nearest(self):
        c = Q.baseline_choice([[4.0, 0.0, 0.0]], self.POS, np.array([0.5, 0.5, 0.5]))
        self.assertEqual(int(c["samples"][0]), 1)
        self.assertEqual(int(c["probe0"][0]), 2)

    def test_equal_distances_tie_to_the_lower_index(self):
        c = Q.baseline_choice([[3.0, 0.0, 0.0]], self.POS, np.array([0.5, 0.5, 0.5]))
        self.assertEqual(int(c["probe0"][0]), 1)

    def test_radii_must_be_positive(self):
        with self.assertRaises(ValueError):
            Q.baseline_choice([[0.0, 0.0, 0.0]], self.POS, np.array([1.0, 0.0, 1.0]))

    def test_distance_ablation_is_the_nearest_probe(self):
        c = Q.distance_choice([[0.9, 0.0, 0.0], [4.0, 0.0, 0.0]], self.POS)
        np.testing.assert_array_equal(c["probe0"], [1, 2])
        np.testing.assert_array_equal(c["samples"], [1, 1])

    def test_constant_ablation_is_one_probe(self):
        c = Q.constant_choice(4, 3, probe=2)
        np.testing.assert_array_equal(c["probe0"], [2, 2, 2, 2])
        np.testing.assert_array_equal(c["samples"], [1, 1, 1, 1])
        with self.assertRaises(ValueError):
            Q.constant_choice(2, 3, probe=3)


class TestBestConstant(unittest.TestCase):
    def test_best_constant_is_the_lowest_total_training_error(self):
        errors = np.array([[1.0, 0.2, 0.9], [1.0, 0.8, 0.1], [1.0, 0.5, 0.6]])
        self.assertEqual(Q.best_constant_probe(errors), 1)  # column sums 3.0, 1.5, 1.6

    def test_best_constant_ties_go_low_and_rejects_non_finite(self):
        self.assertEqual(Q.best_constant_probe(np.array([[0.5, 0.5], [0.5, 0.5]])), 0)
        with self.assertRaises(ValueError):
            Q.best_constant_probe(np.array([[np.nan, 1.0]]))


class TestLearnedAndLabels(unittest.TestCase):
    def test_learned_choice_is_argmax_one_sample(self):
        c = Q.learned_choice(np.array([[0.1, 0.9, -1.0], [2.0, 0.0, 0.0]]))
        np.testing.assert_array_equal(c["probe0"], [1, 0])
        np.testing.assert_array_equal(c["samples"], [1, 1])

    def test_label_is_the_measured_argmin_ties_low(self):
        np.testing.assert_array_equal(Q.label_from_errors(np.array([[3.0, 1.0, 1.0], [0.5, 2.0, 0.1]])), [1, 2])

    def test_label_rejects_non_finite(self):
        with self.assertRaises(ValueError):
            Q.label_from_errors(np.array([[np.nan, 1.0]]))

    def test_agreement_share(self):
        a = {"probe0": np.array([0, 1, 2, 2])}
        b = {"probe0": np.array([0, 0, 2, 1])}
        self.assertAlmostEqual(Q.agreement(a, b), 0.5)

    def test_direction_sums_by_id(self):
        out = Q.direction_sums([1.0, 2.0, 3.0], [7, 5, 7], [5, 7, 9])
        np.testing.assert_allclose(out, [2.0, 4.0, 0.0])


class TestGuards(unittest.TestCase):
    def test_coverage_blocks_a_baseline_that_blends_too_little(self):
        base = {"samples": np.array([1, 1, 1, 2, 1]), "probe0": np.zeros(5, np.int64)}
        self.assertEqual(len(Q.coverage_problems(base, 0.2)), 0)
        self.assertEqual(len(Q.coverage_problems(base, 0.5)), 1)

    def test_a_constant_network_is_a_non_decision(self):
        base = {"probe0": np.array([0, 1, 2, 1]), "samples": np.ones(4, np.int64)}
        const = Q.learned_choice(np.tile([0.0, 1.0, 0.0], (4, 1)))
        self.assertTrue(any("constant output" in p for p in Q.decision_problems(const, base)))

    def test_a_copy_of_the_baseline_is_a_non_decision(self):
        base = {"probe0": np.array([0, 1, 2, 1]), "samples": np.ones(4, np.int64)}
        copy = {"probe0": np.array([0, 1, 2, 1]), "samples": np.ones(4, np.int64)}
        self.assertTrue(any("changes nothing beyond the baseline" in p for p in Q.decision_problems(copy, base)))

    def test_a_real_decision_passes_the_guard(self):
        base = {"probe0": np.array([0, 1, 2, 1]), "samples": np.ones(4, np.int64)}
        learned = {"probe0": np.array([2, 1, 0, 0]), "samples": np.ones(4, np.int64)}
        self.assertEqual(Q.decision_problems(learned, base), [])

    def test_masked_values_zero_the_non_blend_views(self):
        out = Q.masked_values([5.0, 6.0, 7.0], [True, False, True])
        np.testing.assert_allclose(out, [5.0, 0.0, 7.0])
        with self.assertRaises(ValueError):
            Q.masked_values([1.0, np.nan], [True, True])


class TestFiles(unittest.TestCase):
    def test_choice_round_trip(self):
        choice = {"samples": np.array([1, 2]), "probe0": np.array([3, 0]), "probe1": np.array([3, 4]),
                  "weight0": np.array([1.0, 0.25])}
        with tempfile.TemporaryDirectory() as tmp:
            path = Q.write_choice(Path(tmp) / "c.csv", choice)
            back = Q.read_choice(path)
        for key in choice:
            np.testing.assert_allclose(back[key], choice[key])

    def test_choice_rejects_bad_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("view,samples,probe0,probe1,weight0\n0,3,0,0,1.0\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_choice(path)

    def test_label_errors_need_every_pair_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            path.write_text("view,probe,error\n0,0,1.5\n0,1,2.5\n1,0,0.5\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_label_errors(path, 2, 2)
            path.write_text("view,probe,error\n0,0,1.5\n0,1,2.5\n1,0,0.5\n1,1,0.25\n", encoding="utf-8")
            np.testing.assert_allclose(Q.read_label_errors(path, 2, 2), [[1.5, 2.5], [0.5, 0.25]])

    def test_quality_csv_round_trip_and_coverage(self):
        text = "view,arm,error\n0,baseline,2.5\n0,learned_seed1,1.5\n1,baseline,3.0\n1,learned_seed1,1.0\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.csv"
            path.write_text(text, encoding="utf-8")
            got = Q.read_quality_csv(path, 2, ["baseline", "learned_seed1"])
            np.testing.assert_allclose(got["learned_seed1"], [1.5, 1.0])
            with self.assertRaises(ValueError):
                Q.read_quality_csv(path, 3, ["baseline", "learned_seed1"])  # view 2 is missing
            path.write_text(text.replace("1.0\n", "-1.0\n"), encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_quality_csv(path, 2, ["baseline", "learned_seed1"])

    DRAW_TEXT = (
        "# tool=nosp_x119_reflection_probe_choice\n"
        "# mode=draw\n"
        "# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2\n"
        "# power_start=1\n# power_end=1\n# allow_battery=0\n"
        "# order_seed=20261319\n# warmup=5\n# repeats=20\n# draws=512\n# probes=8\n# width=1024\n# height=1024\n"
        "view,arm,probes_sampled,draws,gpu_ns_median,gpu_ns_min\n"
        "0,baseline,2,512,100.5,99.0\n"
        "0,learned_seed1337,1,512,60.25,59.0\n"
    )

    def test_draw_csv_reads_typed_rows_and_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "draw.csv"
            path.write_text(self.DRAW_TEXT, encoding="utf-8")
            header, rows = Q.read_draw_csv(path)
        self.assertEqual(Q.renderer_problem(header, "RTX 3080"), None)
        self.assertEqual(rows[0]["probes_sampled"], 2)
        self.assertAlmostEqual(rows[1]["gpu_ns_median"], 60.25)
        self.assertEqual(
            Q.draw_header_problems(header, order_seed=20261319, warmup=5, repeats=20, draws=512, allow_battery=False), [])

    def test_draw_header_checks_power_and_recipe(self):
        header = {"tool": "t", "mode": "draw", "renderer": "RTX 3080", "power_start": "0", "power_end": "1",
                  "allow_battery": "0", "order_seed": "1", "warmup": "5", "repeats": "20", "draws": "512", "probes": "8",
                  "width": "1024", "height": "1024"}
        problems = Q.draw_header_problems(header, order_seed=1, warmup=5, repeats=20, draws=512, allow_battery=False)
        self.assertEqual(len(problems), 1)
        self.assertIn("power_start", problems[0])

    def test_draw_rows_must_cover_every_view_and_arm_once(self):
        rows = [{"view": 0, "arm": "baseline"}, {"view": 0, "arm": "learned_seed1"}, {"view": 1, "arm": "baseline"}]
        Q.check_draw_rows(rows + [{"view": 1, "arm": "learned_seed1"}], [0, 1], ["baseline", "learned_seed1"])
        with self.assertRaises(ValueError):
            Q.check_draw_rows(rows, [0, 1], ["baseline", "learned_seed1"])
        with self.assertRaises(ValueError):
            Q.check_draw_rows(rows + [{"view": 0, "arm": "baseline"}], [0, 1], ["baseline", "learned_seed1"])

    def test_engine_poses_read_by_index_and_tool_poses_round_trip(self):
        text = ("# poses=2 mesh_sha256=abc\n"
                "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n"
                "0,1.5,2.0,3.0,1.0,0.5,0.25,0,1,0,45,10,20,1.5\n"
                "1,-1.0,0.0,2.5,1.0,0.5,0.25,0,1,0,45,11,21,1.6\n")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "poses.csv"
            src.write_text(text, encoding="utf-8")
            poses = Q.read_tool_poses(src)
            self.assertEqual(poses.shape, (2, 9))
            np.testing.assert_allclose(poses[0], [1.5, 2.0, 3.0, 1.0, 0.5, 0.25, 0, 1, 0])
            Q.write_tool_poses(Path(tmp) / "tool.csv", poses)
            back = (Path(tmp) / "tool.csv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(back[0], ",".join(Q.POSE_COLUMNS))
            np.testing.assert_allclose(np.asarray([[float(x) for x in ln.split(",")] for ln in back[1:]]), poses)

    def test_engine_poses_reject_a_gap_in_the_index(self):
        text = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n1,0,0,0,0,0,0,0,1,0,45\n"
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "poses.csv"
            src.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.read_tool_poses(src)


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), probes_stage(), labels_stage(), train_stage(), "
                      "choices_stage(), draw_stage(),", text)
        self.assertIn("quality_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_flow_passes_the_ablation_arms_and_marks_unearned(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("for a in Q.ABLATIONS:", text)
        self.assertIn("choice_{a}_heldout.csv", text)
        self.assertIn("UNEARNED", text)
        self.assertNotIn('f"ablation_distance"', text)  # no f-string without fields

    def test_truth_path_sets_the_eye_of_its_own_view(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("void ApplyTruth(Vector3 eye)", text)
        self.assertEqual(text.count("scene.ApplyTruth(pose.eye);"), 2)
        self.assertNotIn("ApplyTruth();", text)

    def test_obj_normals_are_always_computed(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("IsObjPath(a.meshPath) || !anyNormal", text)
        self.assertIn("(0, 1, 0)", text)  # the raylib fallback the comment names

    def test_tool_has_the_three_modes_the_truth_and_the_power_check(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "labels", "quality", "truthMode", "texture0", "_draw.csv", "_labels.csv", "_quality.csv",
                       "--env", "--rig", "--env-radius", "x97_gl_timer.hpp", "PowerStatus.hpp", "AcLineStatus",
                       "IsShaderValid", "IsTextureValid", "IsRenderTextureValid", "SetShaderValueV"):
            self.assertIn(needle, text)
        self.assertNotIn("windows.h", text)  # raylib's header clashes with windows.h
        for stale in ("IsShaderReady", "IsTextureReady", "IsRenderTextureReady", "--reference"):
            self.assertNotIn(stale, text)
        self.assertNotIn("nosp_x97", text.replace("x97_gl_timer", ""))

    def test_cmake_compiles_the_power_check_by_path(self):
        text = CMAKE.read_text(encoding="utf-8")
        self.assertIn("src/tools/PowerStatusWin.cpp", text)


if __name__ == "__main__":
    unittest.main()
