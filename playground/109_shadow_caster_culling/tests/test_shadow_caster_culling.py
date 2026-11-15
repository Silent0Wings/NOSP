"""
Idea 109: the gate, the config, the pins, the synthetic light poses, the light features, the threshold rule, the mask rows,
the guards, the ablations, the tool's CSV and header, and the stage list. No binaries are run and no network is trained; the
flow module and the tool source are read as text.
Run: python -m unittest discover playground/109_shadow_caster_culling/tests
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import re

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import shadow_caster_culling_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402

PLAN = REPO / ".ignore" / "implementation" / "plan_shadow_caster_culling.md"
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x109_shadow_caster_culling.cpp"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
CFG = json.loads((IDEA / "configs" / "shadow_caster_culling.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _no_walk(kp, tau, tree):
    kp = np.asarray(kp, np.float64)
    return kp >= tau, np.ones(kp.shape[0], np.int64)


class TestGate(unittest.TestCase):
    def test_gate_is_verbatim_in_the_plan(self):
        self.assertIn(Q.GATE, PLAN.read_text(encoding="utf-8"))

    def test_gate_spec_is_consistent(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_one_row_per_tier(self):
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual({c.metric for c in Q.GATE_SPEC.criteria},
                         {"median_ratio_vs_lightfrustum", "ci_upper_vs_lightfrustum"})

    def test_holes_and_ablations_reported_only(self):
        self.assertIn("reported only", Q.GATE)
        self.assertIn("ablations", Q.GATE)
        self.assertIn("never a reason to stop the run", Q.GATE)

    def test_holes_are_not_a_guard(self):
        self.assertNotIn("ten times", Q.GATE)
        self.assertFalse(hasattr(Q, "hole_reasons"))
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("hole_reasons", text)
        self.assertIn("Q.degenerate_reasons(kp_ho, kept_ho)", text)

    def test_baseline_must_do_work_and_network_must_decide(self):
        self.assertIn("BLOCKED", Q.GATE)
        self.assertIn("keeps more than 90 %", Q.GATE)
        self.assertIn("keeps the same groups on every view", Q.GATE)

    def test_unearned_pass_rule_is_in_the_gate(self):
        self.assertIn("unearned", Q.GATE)
        self.assertIn("at least as fast as the network", Q.GATE)

    def test_declared_as_redesigned_and_tagged(self):
        self.assertIn("REDESIGNED", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_plan_heading_for_the_redesign(self):
        text = PLAN.read_text(encoding="utf-8")
        self.assertIn("## 2. Gate (REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision])", text)


class TestLightPoses(unittest.TestCase):
    def test_count_and_split(self):
        rows = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0, 4.0], 16, 20261114, "heldout")
        self.assertEqual(len(rows), 2 * 16)
        self.assertEqual({r["split"] for r in rows}, {"heldout"})
        self.assertEqual([r["pose"] for r in rows], list(range(len(rows))))

    def test_radius_is_shell_times_unit(self):
        centre = np.asarray([1.0, -2.0, 0.5])
        rows = Q.split_light_poses(centre, 3.0, [2.0, 4.0], 8, 20261113, "train")
        for r in rows:
            d = np.linalg.norm(np.asarray([r["x"], r["y"], r["z"]]) - centre)
            self.assertAlmostEqual(d, r["shell"] * 3.0, places=9)

    def test_deterministic_for_a_seed(self):
        a = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 7, "train")
        b = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 7, "train")
        self.assertEqual(a, b)

    def test_seed_changes_the_poses(self):
        a = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 7, "train")
        b = Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 8, 8, "train")
        self.assertNotEqual([(r["x"], r["y"]) for r in a], [(r["x"], r["y"]) for r in b])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            Q.split_light_poses([0.0, 0.0, 0.0], 1.0, [2.0], 0, 1, "train")
        with self.assertRaises(ValueError):
            Q.split_light_poses([0.0, 0.0, 0.0], 0.0, [2.0], 4, 1, "train")


class TestFeatures(unittest.TestCase):
    def test_five_inputs_unit_direction_and_bias(self):
        f = Q.light_features([[3.0, 0.0, 4.0]], [0.0, 0.0, 0.0], 5.0)
        self.assertEqual(f.shape, (1, 5))
        np.testing.assert_allclose(f[0, :3], [0.6, 0.0, 0.8], atol=1e-6)
        self.assertAlmostEqual(float(f[0, 3]), 0.0, places=6)  # |d| = 5 = unit radius
        self.assertEqual(float(f[0, 4]), 1.0)

    def test_light_at_centre_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.light_features([[1.0, 1.0, 1.0]], [1.0, 1.0, 1.0], 1.0)


class TestThreshold(unittest.TestCase):
    def test_largest_tau_within_budget(self):
        kp = np.asarray([[0.9, 0.2], [0.4, 0.8]])
        visible = np.asarray([[True, False], [True, True]])
        self.assertEqual(Q.choose_threshold(kp, visible, None, 0.0, _no_walk), 0.4)
        self.assertEqual(Q.choose_threshold(kp, visible, None, 0.34, _no_walk), 0.8)

    def test_budget_negative_is_rejected(self):
        with self.assertRaises(ValueError):
            Q.choose_threshold(np.ones((1, 1)), np.ones((1, 1), bool), None, -0.1, _no_walk)

    def test_hidden_share(self):
        self.assertEqual(Q.hidden_share([[True, False]], [[True, True]]), 0.5)
        self.assertEqual(Q.hidden_share([[False]], [[False]]), 0.0)
        with self.assertRaises(ValueError):
            Q.hidden_share([[True]], [[True, True]])


class TestMaskRows(unittest.TestCase):
    def test_uint8_rows(self):
        m = Q.shadow_mask_rows([[True, False], [False, True]])
        self.assertEqual(m.dtype, np.uint8)
        np.testing.assert_array_equal(m, [[1, 0], [0, 1]])

    def test_rank_is_checked(self):
        with self.assertRaises(ValueError):
            Q.shadow_mask_rows([True, False])


class TestGuards(unittest.TestCase):
    def test_network_that_decides_passes(self):
        kept = np.asarray([[True, False, True], [False, True, True]])
        kp = np.asarray([[0.9, 0.1, 0.8], [0.2, 0.7, 0.9]])
        base = np.asarray([[True, True, True], [True, True, True]])
        self.assertEqual(Q.degenerate_reasons(kp, kept, base), [])

    def test_keeps_everything_or_nothing(self):
        kp = np.asarray([[0.9, 0.8], [0.2, 0.3]])
        self.assertTrue(any("every group" in r for r in Q.degenerate_reasons(kp, np.ones((2, 2), bool))))
        self.assertTrue(any("no group" in r for r in Q.degenerate_reasons(kp, np.zeros((2, 2), bool))))

    def test_same_groups_on_every_view(self):
        kept = np.asarray([[True, False], [True, False]])
        kp = np.asarray([[0.9, 0.1], [0.2, 0.8]])
        self.assertTrue(any("same groups on every view" in r for r in Q.degenerate_reasons(kp, kept)))

    def test_output_the_same_on_every_view(self):
        kept = np.asarray([[True, False], [False, True]])
        kp = np.asarray([[0.9, 0.1], [0.9, 0.1]])
        self.assertTrue(any("output is the same on every view" in r for r in Q.degenerate_reasons(kp, kept)))

    def test_changes_nothing_beyond_the_baseline(self):
        kept = np.asarray([[True, False], [False, True]])
        base = kept.copy()
        self.assertTrue(any("changes nothing" in r for r in Q.degenerate_reasons(None, kept, base)))

    def test_baseline_must_remove_groups(self):
        self.assertEqual(Q.baseline_reasons(np.asarray([[True, False, True, False]])), [])
        self.assertTrue(any("does no work" in r for r in Q.baseline_reasons(np.ones((2, 10), bool))))
        self.assertTrue(any("keeps no group" in r for r in Q.baseline_reasons(np.zeros((2, 10), bool))))

    def test_frustum_test_matches_the_tool_hand_cases(self):
        # The tool's self-check cases: a box on the axis in front of the eye is kept; behind it, beside it or past the far
        # plane it is not.
        eye, target = [0.0, 0.0, 5.0], [0.0, 0.0, 0.0]
        lo = np.asarray([[-0.5, -0.5, -0.5], [-0.5, -0.5, 9.5], [49.5, -0.5, -0.5], [-0.5, -0.5, -199.0]])
        hi = np.asarray([[0.5, 0.5, 0.5], [0.5, 0.5, 10.5], [50.5, 0.5, 0.5], [0.5, 0.5, -198.0]])
        np.testing.assert_array_equal(Q.box_meets_frustum(eye, target, 60.0, 0.1, 100.0, lo, hi),
                                      [True, False, False, False])

    def test_smallest_k_within_the_budget(self):
        self.assertEqual(Q.smallest_budget_k(lambda k: max(0.0, (10 - k) / 10.0), 0.25, 10), 8)
        self.assertEqual(Q.smallest_budget_k(lambda k: 0.0, 0.0, 10), 0)
        with self.assertRaises(ValueError):
            Q.smallest_budget_k(lambda k: 0.0, -0.1, 10)


class TestRealMeshBaseline(unittest.TestCase):
    """The baseline must remove at least 10 % of the groups on EACH shell. The bounds are the re-audit's measured shares over
    the 9 real merged meshes (config re_audit_keep_ranges); the live check is the guard stage, per shell."""

    def test_shells_are_the_audited_ones(self):
        self.assertEqual(CFG["light_poses"]["shells"], [1.25, 1.75])

    def test_recorded_real_mesh_shares_leave_at_least_ten_percent_removed_per_shell(self):
        for shell, bounds in CFG["re_audit_keep_ranges"].items():
            if shell.startswith("_"):
                continue
            lo, hi = bounds
            with self.subTest(shell=shell):
                self.assertTrue(0.0 < lo <= hi <= 0.9, f"shell {shell}: {lo}..{hi}")

    def test_guard_is_per_shell(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("for sh in sorted(set(shells.tolist())):", text)
        self.assertIn("baseline_reasons(base[sel], max_keep=Q.shell_keep_limit(sh, GUARD_LOOSENED))", text)


class TestGuardLoosening(unittest.TestCase):
    """Owner decision item 40e (2026-11-15), round 51 item 9: the baseline guard's keep limit is loosened to 95 % for light
    shell 1.75 only; every other shell keeps 90 %. The gate itself is unchanged."""

    LOOSENED = CFG["guard_keep_max_by_shell"]

    def test_default_is_ninety_percent(self):
        self.assertEqual(Q.BASELINE_MAX_KEEP, 0.9)
        self.assertEqual(Q.shell_keep_limit(1.25, None), 0.9)
        self.assertEqual(Q.shell_keep_limit(1.25, {}), 0.9)

    def test_loosened_only_for_shell_175(self):
        self.assertEqual(self.LOOSENED, {"1.75": 0.95})
        self.assertEqual(Q.shell_keep_limit(1.75, self.LOOSENED), 0.95)
        self.assertEqual(Q.shell_keep_limit(1.25, self.LOOSENED), 0.9)

    def test_loosening_is_loosen_only_and_in_range(self):
        for bad in (0.85, 1.0, 1.2):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Q.shell_keep_limit(1.75, {"1.75": bad})

    def test_shell_1_75_baseline_at_94_5_passes_under_95_and_fails_under_90(self):
        base = np.zeros((10, 200), bool)
        base.reshape(-1)[: int(round(0.945 * base.size))] = True
        self.assertEqual(Q.baseline_reasons(base, max_keep=Q.shell_keep_limit(1.75, self.LOOSENED)), [])
        reasons = Q.baseline_reasons(base)
        self.assertEqual(len(reasons), 1)
        self.assertIn("above 90 % limit", reasons[0])

    def test_message_names_the_limit_used(self):
        base = np.ones((2, 10), bool)
        reasons = Q.baseline_reasons(base, max_keep=0.95)
        self.assertEqual(len(reasons), 1)
        self.assertIn("above 95 % limit", reasons[0])
        self.assertTrue(any("keeps no group" in r for r in Q.baseline_reasons(np.zeros((2, 10), bool), max_keep=0.95)))

    def test_max_keep_must_be_a_fraction(self):
        with self.assertRaises(ValueError):
            Q.baseline_reasons(np.ones((2, 2), bool), max_keep=1.0)

    def test_fresh_seeds_are_new_and_history_is_kept(self):
        self.assertEqual(CFG["seeds_history"], [1337, 2024, 7])
        self.assertEqual(CFG["seeds"], [4242, 9001, 31337])
        self.assertFalse(set(CFG["seeds"]) & set(CFG["seeds_history"]))
        self.assertEqual(len(CFG["seeds"]), 3)
        self.assertIn(CFG["ablation_seed"], CFG["seeds"])

    def test_config_is_commented_with_the_owner_item(self):
        comment = CFG["_guard_keep_max_by_shell_comment"]
        self.assertIn("item 40e", comment)
        self.assertIn("round 51 item 9", comment)
        self.assertIn("The gate itself", comment)

    def test_loosened_shells_are_light_shells(self):
        for k in self.LOOSENED:
            self.assertIn(float(k), CFG["light_poses"]["shells"])

    def test_gate_text_is_unchanged_by_the_loosening(self):
        self.assertIn("keeps more than 90 %", Q.GATE)
        self.assertIn("0.25 % of 1", Q.GATE)
        self.assertIn("0.5 % and a ratio", Q.GATE)

    def test_flow_logs_the_loosening_in_the_gate_summary(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("GUARD_LOOSENED: Dict[str, float] = dict(CFG.get(\"guard_keep_max_by_shell\", {}))", text)
        self.assertIn("_guard_note(), f\"Seeds of this run:", text)
        self.assertIn("item 40e", text)
        self.assertIn("seeds_history", text)

    def test_readme_body_logs_the_loosening_and_leaves_the_card(self):
        readme = (IDEA / "README.md").read_text(encoding="utf-8")
        self.assertIn("item 40e", readme)
        self.assertIn("95 %", readme)
        self.assertIn("4242, 9001 and 31337", readme)
        self.assertIn("<!-- idea-card:start", readme)
        self.assertLess(readme.index("<!-- idea-card:end -->"), readme.index("## Guard loosening"))


class TestAblations(unittest.TestCase):
    def test_constant_keeps_the_same_k_groups_on_every_view(self):
        vis = np.asarray([[1, 0, 1, 0], [1, 1, 0, 0], [1, 0, 1, 1]], bool)
        m = Q.constant_masks(vis, np.ones((3, 4), bool), 2)
        self.assertTrue((m == m[0]).all())
        np.testing.assert_array_equal(m[0], [1, 0, 1, 0])

    def test_constant_stays_inside_the_frustum(self):
        vis = np.asarray([[1, 0, 1, 0], [1, 1, 0, 0], [1, 0, 1, 1]], bool)
        within = np.asarray([[1, 1, 0, 0], [0, 1, 1, 1], [1, 0, 0, 1]], bool)
        m = Q.constant_masks(vis, within, 2)
        self.assertFalse((m.astype(bool) & ~within).any())
        self.assertEqual(m.sum(axis=1).tolist(), [2, 2, 2])

    def test_distance_takes_the_nearest_candidates_inside_the_frustum(self):
        centroids = [[0, 0, 0], [10, 0, 0], [1, 0, 0], [2, 0, 0]]
        lights = [[0, 0, 0], [10, 0, 0]]
        within = [[0, 1, 1, 1], [1, 1, 1, 1]]
        m = Q.distance_masks(centroids, lights, within, 2)
        np.testing.assert_array_equal(m[0], [0, 0, 1, 1])
        np.testing.assert_array_equal(m[1], [0, 1, 0, 1])

    def test_ablation_shapes_and_k_are_checked(self):
        with self.assertRaises(ValueError):
            Q.distance_masks(np.zeros((3, 3)), np.zeros((2, 3)), np.ones((2, 4), bool), 1)
        with self.assertRaises(ValueError):
            Q.constant_masks(np.zeros((0, 3), bool), np.ones((2, 3), bool), 1)
        with self.assertRaises(ValueError):
            Q.constant_masks(np.zeros((2, 3), bool), np.ones((2, 3), bool), 4)


class TestUnearnedAndText(unittest.TestCase):
    def test_unearned_pass_is_recorded_with_the_verdict_kept(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn('raise Incomplete("BLOCKED: PASS unearned', text)
        self.assertIn("UNEARNED PASS, recorded with the verdict kept", text)
        self.assertIn("ctx.decide_gate(result, report=", text)

    def test_no_stale_hole_threshold_text(self):
        readme = (IDEA / "README.md").read_text(encoding="utf-8")
        for text in (RUN_FLOW.read_text(encoding="utf-8"), readme):
            self.assertNotIn("10 x the budget", text)
            self.assertNotIn("ten times", text)

    def test_plan_records_the_unearned_rule_with_the_verdict_kept(self):
        self.assertIn("with the PASS verdict kept", PLAN.read_text(encoding="utf-8"))

    def test_readme_card_is_redesigned_not_proposed(self):
        self.assertNotIn("PROPOSED", (IDEA / "README.md").read_text(encoding="utf-8"))

    def test_tool_writes_the_group_boxes(self):
        self.assertIn("_boxes.bin", TOOL_SRC.read_text(encoding="utf-8"))
        self.assertIn('"boxes": _rel(ctx, boxes_path)', RUN_FLOW.read_text(encoding="utf-8"))


class TestShadowCsv(unittest.TestCase):
    HEADER = ["# tool=nosp_x109_shadow_caster_culling", "# renderer=NVIDIA GeForce RTX 3080 Laptop GPU", "# vendor=NVIDIA",
              "# power_start=1", "# power_end=1", "# allow_battery=0", "# adjacent_same_mesh=0", "# order_seed=20261309",
              "# warmup=5", "# repeats=20", "# draws=64", "# map=1024", "# near=0.05", "# far=20", "# poses=2",
              "# groups=3", "# discrete_exports=1"]

    def _write(self, lines):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = Path(d.name) / "shadow.csv"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_reader_round_trip(self):
        path = self._write(self.HEADER + ["pose,arm,casters,kept_triangles,gpu_ns_median,gpu_ns_min,cpu_ns_median",
                                          "0,full,3,300,1000.5,990.0,12.0"])
        header, rows = Q.read_shadow_csv(path)
        self.assertEqual(header["renderer"], "NVIDIA GeForce RTX 3080 Laptop GPU")
        self.assertEqual(rows[0]["arm"], "full")
        self.assertEqual(rows[0]["gpu_ns_median"], "1000.5")

    def test_wrong_columns_are_refused(self):
        path = self._write(self.HEADER + ["view,entry,arm,kept_triangles,median_ns,min_ns", "0,1,full,3,1,1"])
        with self.assertRaises(ValueError):
            Q.read_shadow_csv(path)

    def test_header_checks(self):
        header = {k: v for k, v in (line[2:].split("=", 1) for line in self.HEADER)}
        kw = dict(order_seed=20261309, warmup=5, repeats=20, draws=64, allow_battery=False)
        self.assertEqual(Q.header_problems(header, **kw), [])
        missing = dict(header)
        del missing["power_end"]
        self.assertTrue(any("missing header key power_end" in p for p in Q.header_problems(missing, **kw)))
        battery = dict(header, power_start="0")
        self.assertTrue(any("not on AC power" in p for p in Q.header_problems(battery, **kw)))
        self.assertEqual(Q.header_problems(battery, **dict(kw, allow_battery=True)), [])
        wrong = dict(header, repeats="3")
        self.assertTrue(any("repeats is 3" in p for p in Q.header_problems(wrong, **kw)))

    def test_renderer(self):
        self.assertIsNone(Q.renderer_problem("NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2", "RTX 3080"))
        self.assertIsNotNone(Q.renderer_problem("Intel UHD Graphics", "RTX 3080"))


class TestConfig(unittest.TestCase):
    def test_source_pins_are_set_and_the_tool_pin_waits_for_the_build(self):
        # The source pins are copied from idea 103's verified config; the tool pin is set after the build (main session).
        for rel, want in CFG["pins"].items():
            with self.subTest(rel=rel):
                self.assertTrue(want)
        for mode in ("full", "quick"):
            run = CFG["source_runs"][mode]
            self.assertTrue(run["group_pins"])
            self.assertTrue(all(run["group_pins"].values()))

    def test_tool_pin_is_empty_or_a_sha256(self):
        self.assertTrue(CFG["tool_sha256"] == "" or re.fullmatch(r"[0-9a-f]{64}", CFG["tool_sha256"]))

    def test_pinned_files_match_when_pinned(self):
        for rel, want in CFG["pins"].items():
            if want:
                self.assertEqual(_sha(REPO / rel), want)

    def test_recipe(self):
        self.assertEqual((CFG["draw"]["warmup"], CFG["draw"]["repeats"], CFG["draw"]["order_seed"]), (5, 20, 20261309))
        self.assertGreaterEqual(CFG["draw"]["draws"], 64)
        self.assertEqual(CFG["light_poses"]["shells"], [1.25, 1.75])
        self.assertEqual(CFG["light_poses"]["fovy"], 30.0)
        self.assertEqual(CFG["light_poses"]["directions_train"], 256)
        self.assertEqual(CFG["network"]["hole_budget"], 0.001)
        self.assertEqual(CFG["aa_half_width_max"], 0.005)
        self.assertEqual(CFG["light_poses"]["fovy"], 30.0)
        self.assertIn(CFG["ablation_seed"], CFG["seeds"])


class TestText(unittest.TestCase):
    def test_stage_list(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("STAGES = [source_stage(), tool_stage(), tree_stage(), poses_stage(), labels_stage(), train_stage(), "
                      "masks_stage(),", text)
        self.assertIn("draw_stage(), guard_stage(), score_stage(), summary_stage()]", text)
        self.assertIn("ctx.decide_gate(", text)

    def test_idea_96_and_100_loaded_by_path(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('_load("idea96_flow", CFG["idea96_flow"])', text)
        self.assertIn('_load("idea100_node_core", CFG["idea100_node_core"])', text)
        self.assertIn('_load("idea100_train_nodes", CFG["idea100_train_nodes"])', text)
        self.assertIn("TN.train_node_net(", text)

    def test_flow_reads_the_tool_csv_with_its_own_reader(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("Q.read_shadow_csv(", text)
        self.assertNotIn("G.read_draw_csv", text)
        self.assertNotIn("G.header_problems", text)

    def test_tool_has_the_modes_arms_and_power_check(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        for needle in ("--mode", "labels", "draw", "lightfrustum", "net:", "_shadow.csv", "--self-check", "AcLineStatus",
                       "_lightfrustum_keep.bin", "_visible.bin", "kGlSamplesPassed"):
            self.assertIn(needle, text)
        self.assertNotIn("not wired yet", text)

    def test_cmake_compiles_the_power_source_by_path(self):
        text = CMAKE.read_text(encoding="utf-8")
        self.assertIn("PowerStatusWin.cpp", text)
        self.assertIn("NOSP_TOOLS_SRC", text)


class TestGroups(unittest.TestCase):
    HEAD = ("group,removable,cx,cy,cz,nx,ny,nz,cone,area,triangles\n")

    def _file(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = Path(d.name) / "groups.csv"
        path.write_text(text, encoding="utf-8")
        return path

    def test_groups_csv_is_read_in_order(self):
        path = self._file(self.HEAD + "0,1,0.5,0,0,0,0,1,0.1,2.0,3\n1,0,1,1,1,0,1,0,0.2,1.0,4\n")
        removable, centroid, triangles = Q.read_groups_csv(path)
        np.testing.assert_array_equal(removable, [True, False])
        np.testing.assert_allclose(centroid[1], [1.0, 1.0, 1.0])
        np.testing.assert_array_equal(triangles, [3, 4])

    def test_groups_csv_must_count_in_order_and_have_flags(self):
        with self.assertRaises(ValueError):
            Q.read_groups_csv(self._file(self.HEAD + "1,1,0,0,0,0,0,1,0,1,3\n"))
        with self.assertRaises(ValueError):
            Q.read_groups_csv(self._file(self.HEAD + "0,maybe,0,0,0,0,0,1,0,1,3\n"))
        with self.assertRaises(ValueError):
            Q.read_groups_csv(self._file("group,removable,triangles\n0,1,3\n"))

    def test_tool_counts_must_match_groups_csv_group_for_group(self):
        self.assertEqual(Q.group_count_problems([3, 4], [3, 4]), [])
        self.assertTrue(any("2 groups" in p or "groups, groups.csv" in p for p in Q.group_count_problems([3], [3, 4])))
        self.assertTrue(any("first at group 1" in p for p in Q.group_count_problems([3, 5], [3, 4])))

    def test_tool_count_file_round_trip(self):
        path = self._file("group,triangles\n0,3\n1,4\n")
        np.testing.assert_array_equal(Q.read_group_counts(path), [3, 4])


class TestNoTodo(unittest.TestCase):
    def test_no_todo_main_session_remains_in_the_flow(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertNotIn("TODO(main session)", text)

    def test_flow_takes_the_group_map_from_the_tool_and_checks_groups_csv(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('"--mode", "groups"', text)
        self.assertIn("Q.group_count_problems(", text)
        self.assertIn("Q.read_groups_csv(", text)
        self.assertIn('ctx.out["meshes"][mesh]["groups"]', text)

    def test_light_shells_use_the_mesh_radius_from_the_tool(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("_radius.txt", text)
        self.assertIn('ctx.out["groups"][mesh]["radius"]', text)
        self.assertNotIn('prep95[m]["unit_radius"]', text)
        self.assertIn('def source95_root(ctx: Context) -> Path:', text)
        self.assertIn('st95["prepare"]', text)

    def test_tool_uses_idea_79_grouping_and_the_engine_loader(self):
        text = TOOL_SRC.read_text(encoding="utf-8")
        self.assertIn("BuildGroups(", text)
        self.assertIn("AnalyseTopology(", text)
        self.assertIn("nosp/render/MeshAsset.hpp", text)
        self.assertIn('"groups"', text)
        self.assertNotIn("LoadModel(", text)
        self.assertIn("x79_groups.cpp", CMAKE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
