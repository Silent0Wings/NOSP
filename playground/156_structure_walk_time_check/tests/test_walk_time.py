"""Idea 156: the pure rules of walk_time_core (views to time, the A/A control, correlation, counted-best against
fastest, split-half time headroom, the estimate), the config (pins, units), the flow's shape (stage list, gate spec,
no run) and, when the tool is built, its selfcheck and the files its measure path writes for the built-in mesh, read
back by the scorer. No flow run, no mesh timing: the tool's own tiny mesh only (well under a second)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
for _p in (IDEA / "scripts", IDEA.parent / "_shared"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import walk_time_core as W  # noqa: E402

CFG = json.loads((IDEA / "configs" / "walk_time.json").read_text(encoding="utf-8"))
TOOL = REPO / CFG["tool"]
MEMBERS = ["a", "b", "c"]


def make_table(comp, ns, samples=None, aa_scale=1.0, ref="a"):
    """A WalkTable from [V, E] arrays over MEMBERS, with an A/A copy of `ref` appended."""
    comp, ns = np.asarray(comp, float), np.asarray(ns, float)
    j = MEMBERS.index(ref)
    comp = np.concatenate([comp, comp[:, [j]]], axis=1)
    ns = np.concatenate([ns, ns[:, [j]] * aa_scale], axis=1)
    if samples is None:
        samples = np.repeat(ns[:, :, None], 4, axis=2)
    else:
        samples = np.asarray(samples, float)
        samples = np.concatenate([samples, samples[:, [j]] * aa_scale], axis=1)
    v = len(comp)
    meta = {"aa_reference": ref, "rays_per_view": 10, "triangles": 12, "measure_seconds": 1.0, "build_seconds": 0.1,
            "pinned": True, "high_priority": True, "not_timed": []}
    return W.WalkTable(np.arange(v), tuple(MEMBERS + [W.AA_NAME]), comp * 0.5, comp * 0.4, comp, ns, samples,
                       np.ones(comp.shape, bool), meta)


class ViewChoiceTests(unittest.TestCase):
    def setUp(self):
        self.ids = np.arange(21)
        y = np.linspace(-1.0, 1.0, 21)
        self.dirs = np.stack([np.sqrt(1 - y * y), y, np.zeros(21)], axis=1)

    def test_the_two_folds_are_the_repository_definitions(self):
        self.assertEqual(W.heldout_rows(self.ids, self.dirs, "interleaved").tolist(), [0, 5, 10, 15, 20])
        cap = W.heldout_rows(self.ids, self.dirs, "cap_holdout")
        self.assertTrue(np.all(self.dirs[cap, 1] > 0.7))
        self.assertEqual(len(cap), int((self.dirs[:, 1] > 0.7).sum()))
        with self.assertRaises(ValueError):
            W.heldout_rows(self.ids, self.dirs, "other")

    def test_the_fold_constants_match_the_pinned_sources(self):
        text = (REPO / "playground/46_per_view_selection_regret_loss/scripts/selector_core.py").read_text(encoding="utf-8")
        self.assertIn(f"INTERLEAVE_MODULUS = {W.INTERLEAVE_MODULUS}", text)
        prep = (REPO / "tools/training/dataset_preprocessor.py").read_text(encoding="utf-8")
        self.assertIn(f"CAP_DEFAULT = {W.CAP_MIN_DIRECTION_Y}", prep)

    def test_thin_keeps_the_ends_and_the_limit(self):
        rows = np.arange(100)
        out = W.thin(rows, 7)
        self.assertEqual((len(out), out[0], out[-1]), (7, 0, 99))
        self.assertEqual(W.thin(rows, 0).tolist(), rows.tolist())
        self.assertEqual(W.thin(np.arange(3), 7).tolist(), [0, 1, 2])

    def test_a_view_in_both_folds_is_timed_once(self):
        chosen = W.choose_views(self.ids, self.dirs, 0)
        both = set(chosen["interleaved"]) & set(chosen["cap_holdout"])
        self.assertTrue(both)
        listed = W.views_file_text(chosen).split()
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(map(int, listed)), set(chosen["interleaved"]) | set(chosen["cap_holdout"]))

    def test_pose_directions_point_from_the_target_to_the_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "poses.csv"
            path.write_text("# poses=2\nindex,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n"
                            "0,0,3,0,0,1,0,0,0,1,45,0,90,2\n1,2,0,0,0,0,0,0,1,0,45,0,0,2\n", encoding="utf-8")
            ids, dirs = W.read_pose_directions(path)
        self.assertEqual(ids.tolist(), [0, 1])
        np.testing.assert_allclose(dirs, [[0, 1, 0], [1, 0, 0]])


class StatisticsTests(unittest.TestCase):
    def test_spearman_is_rank_agreement(self):
        self.assertAlmostEqual(W.spearman(np.array([1.0, 2.0, 3.0]), np.array([10.0, 100.0, 1000.0])), 1.0)
        self.assertAlmostEqual(W.spearman(np.array([1.0, 2.0, 3.0]), np.array([3.0, 2.0, 1.0])), -1.0)
        self.assertTrue(np.isnan(W.spearman(np.array([1.0, 1.0]), np.array([1.0, 2.0]))))

    def test_pooled_ratio_and_its_interval(self):
        num, den = np.array([2.0, 4.0, 6.0, 8.0]), np.array([1.0, 2.0, 3.0, 4.0])
        self.assertAlmostEqual(W.pooled_ratio(num, den), 2.0)
        lo, hi = W.bootstrap_ratio(num, den, 200, 1)
        self.assertAlmostEqual(lo, 2.0)
        self.assertAlmostEqual(hi, 2.0)
        self.assertEqual(W.bootstrap_ratio(num, den, 200, 1), W.bootstrap_ratio(num, den, 200, 1))

    def test_op_prices_are_recovered(self):
        node, tri = np.array([[10.0, 40.0], [25.0, 5.0]]), np.array([[3.0, 9.0], [1.0, 30.0]])
        fit = W.fit_op_prices(node, tri, 2.0 * node + 7.0 * tri)
        self.assertAlmostEqual(fit["ns_per_node_test"], 2.0, places=6)
        self.assertAlmostEqual(fit["ns_per_tri_test"], 7.0, places=6)
        self.assertAlmostEqual(fit["tri_over_node"], 3.5, places=6)
        self.assertAlmostEqual(fit["r2"], 1.0, places=6)


class ScoreTests(unittest.TestCase):
    CHOSEN = {"interleaved": [0, 1], "cap_holdout": [2, 3]}

    def test_when_time_follows_the_count_nothing_is_lost(self):
        comp = [[10, 20, 30], [30, 10, 20], [12, 22, 32], [28, 9, 21]]
        table = make_table(comp, np.asarray(comp, float) * 5.0)
        s = W.score_unit(table, self.CHOSEN, MEMBERS, 100, 1)
        a = s["all"]
        self.assertEqual((s["structures_not_timed"], s["views_missing"], s["hit_mismatch"]), (0, 0, 0))
        self.assertAlmostEqual(s["aa_abs_error"], 0.0)
        self.assertAlmostEqual(a["counted_best_is_fastest_share"], 1.0)
        self.assertAlmostEqual(a["time_lost_by_counted_pick_pct"], 0.0)
        self.assertAlmostEqual(a["spearman_median"], 1.0)
        self.assertAlmostEqual(a["counted_oracle_ratio"], a["time_oracle_ratio_split_half"])
        self.assertLess(a["time_oracle_ratio_split_half"], 1.0)
        self.assertAlmostEqual(a["price_spread"], 1.0)
        self.assertAlmostEqual(a["per_member"]["a"]["ns_per_composite_unit_median"], 50.0)  # 5 ns x 10 rays
        self.assertEqual(s["interleaved"]["views"], 2)
        self.assertEqual(s["cap_holdout"]["views"], 2)

    def test_a_cheap_count_with_a_dear_price_loses_time(self):
        # c has the fewest counted operations on every view but each of its units costs 4x: a is the fastest.
        comp = [[20, 30, 10], [22, 33, 11], [24, 36, 12], [26, 39, 13]]
        ns = np.asarray(comp, float) * np.array([1.0, 1.0, 4.0])
        s = W.score_unit(make_table(comp, ns), self.CHOSEN, MEMBERS, 100, 1)["all"]
        self.assertAlmostEqual(s["counted_best_is_fastest_share"], 0.0)
        self.assertAlmostEqual(s["time_lost_by_counted_pick_pct"], 100.0)   # 40 against 20
        self.assertEqual((s["best_single_counted"], s["best_single_time"]), ("c", "a"))
        self.assertFalse(s["best_single_agrees"])
        self.assertAlmostEqual(s["per_member"]["a"]["fastest_share"], 1.0)
        self.assertAlmostEqual(s["per_member"]["c"]["counted_best_share"], 1.0)
        self.assertAlmostEqual(s["time_oracle_ratio_split_half"], 1.0)      # one structure is always the fastest
        self.assertAlmostEqual(s["counted_pick_time_ratio"], 2.0)
        self.assertAlmostEqual(s["price_spread"], 4.0)
        self.assertAlmostEqual(s["views_lost_beyond_noise_share"], 1.0)

    def test_split_half_does_not_read_noise_as_headroom(self):
        # Two structures with the same true time; the rounds alternate which one looks faster. The naive per-view
        # minimum finds "headroom"; picked on even rounds and paid on odd rounds, there is none.
        v, r = 40, 6
        rng_free = np.arange(v)[:, None] + np.arange(r)[None, :]
        wiggle = np.where(rng_free % 2 == 0, 0.9, 1.1)
        samples = np.stack([100.0 * wiggle, 100.0 / wiggle * 0.99, np.full((v, r), 300.0)], axis=1)
        ns = np.median(samples, axis=2)
        ns[:, 0] *= np.where(np.arange(v) % 2 == 0, 0.97, 1.03)  # the medians disagree view by view
        comp = np.tile([10.0, 10.0, 30.0], (v, 1))
        chosen = {"interleaved": list(range(0, v, 2)), "cap_holdout": list(range(1, v, 2))}
        s = W.score_unit(make_table(comp, ns, samples), chosen, MEMBERS, 100, 1)["all"]
        self.assertLess(s["time_oracle_ratio_naive"], 0.99)
        self.assertGreater(s["time_oracle_ratio_split_half"], 1.0)

    def test_the_aa_control_reads_the_copy_against_its_reference(self):
        comp = [[10, 20, 30], [30, 10, 20], [12, 22, 32]]
        table = make_table(comp, np.asarray(comp, float), aa_scale=1.03)
        aa = W.aa_control(table, 100, 1)
        self.assertAlmostEqual(aa["pooled_ratio"], 1.03)
        self.assertAlmostEqual(aa["abs_error"], 0.03)
        self.assertAlmostEqual(aa["per_view_abs_error_p95"], 0.03)
        self.assertEqual(aa["reference"], "a")

    def test_missing_structures_views_and_hits_are_counted(self):
        comp = [[10, 20, 30], [30, 10, 20]]
        table = make_table(comp, np.asarray(comp, float))
        table.hits_equal[1, 2] = False
        s = W.score_unit(table, {"interleaved": [0, 1, 7], "cap_holdout": [1]}, MEMBERS + ["octree"], 50, 1)
        self.assertEqual((s["structures_not_timed"], s["missing_structures"]), (1, ["octree"]))
        self.assertEqual((s["views_missing"], s["hit_mismatch"]), (1, 1))
        self.assertIsNone(s["cap_holdout"])   # one view: not scored

    def test_the_reading_is_a_plain_sentence(self):
        comp = [[20, 30, 10], [22, 33, 11], [24, 36, 12], [26, 39, 13]]
        ns = np.asarray(comp, float) * np.array([1.0, 1.0, 4.0])
        text = W.reading(W.score_unit(make_table(comp, ns), self.CHOSEN, MEMBERS, 50, 1), 0.01)
        self.assertIn("a is the fastest on 100 % of the views", text)
        self.assertIn("has no time headroom", text)
        self.assertEqual(W.reading({}, 0.01), "not scored")


class EstimateTests(unittest.TestCase):
    def test_passes_include_warmup_and_the_two_counting_passes(self):
        self.assertEqual(W.timed_passes(10, 8, 2, 15), 10 * 8 * 19)

    def test_quick_seconds_scale_with_the_passes(self):
        quick = {"u": {"views": 12, "structures": 8, "warmup": 2, "repeats": 3, "measure_seconds": 7.0, "build_seconds": 1.5}}
        full = {"u": {"views": 300, "warmup": 2, "repeats": 15}}
        est = W.estimate_seconds(quick, full)
        want = 7.0 / (12 * 8 * 7) * (300 * 8 * 19) + 1.5
        self.assertAlmostEqual(est["per_unit"]["u"], want)
        self.assertAlmostEqual(est["total_seconds"], want)

    def test_a_unit_the_quick_run_did_not_time_has_no_estimate(self):
        est = W.estimate_seconds({}, {"u": {"views": 3, "warmup": 1, "repeats": 2}})
        self.assertIsNone(est["per_unit"]["u"])
        self.assertIsNone(est["total_seconds"])
        self.assertEqual(est["units_without_estimate"], ["u"])


class ConfigAndFlowTests(unittest.TestCase):
    def test_pins_match_the_files(self):
        for rel, want in CFG["pins"].items():
            self.assertRegex(want, r"^[0-9a-f]{64}$", rel)
            self.assertEqual(hashlib.sha256((REPO / rel).read_bytes()).hexdigest(), want, rel)

    def test_units_use_known_meshes_and_configs(self):
        self.assertEqual(len(CFG["units"]), 4)
        for u in CFG["units"]:
            self.assertIn(u["mesh"], CFG["meshes"])
            self.assertIn(u["config"], CFG["configs"])
        self.assertEqual(len(CFG["members"]), 7)
        self.assertIn(CFG["aa_of"], CFG["members"])
        self.assertEqual(CFG["quick"]["rays"], CFG["rays"])  # the estimate scales seconds per pass

    def test_the_configs_are_idea_72s(self):
        panel = json.loads((REPO / "playground/72_baseline_panel/configs/panel.json").read_text(encoding="utf-8"))
        self.assertEqual(CFG["configs"], panel["configs"])
        for name in ("dragon_res4", "dragon_res3"):
            self.assertEqual(CFG["meshes"][name], panel["meshes"][name])
        self.assertEqual((CFG["shells"], CFG["datagen_seed"], CFG["directions"], CFG["rays"], CFG["ct"], CFG["ci"]),
                         (panel["shells"], panel["datagen_seed"], panel["directions"], panel["rays"], panel["ct"], panel["ci"]))

    def test_the_lbvh_copy_is_idea_72s_builder(self):
        src = (REPO / "playground/72_baseline_panel/cpp/src/nosp_x72_lbvh.cpp").read_text(encoding="utf-8")
        mine = (IDEA / "cpp/src/x156_lbvh.hpp").read_text(encoding="utf-8")
        body = src[src.index("    // Centroid bounds, in double."):src.index("constexpr std::uint16_t kFlatBvhId")]
        self.assertIn(body.rstrip(), mine)

    def test_the_flow_shape_and_the_measurement_gate(self):
        import run_flow as F
        self.assertEqual([s.name for s in F.STAGES], ["build", "poses", "estimate", "measure", "score", "summary"])
        self.assertEqual(F.TIMED_STAGES, ["measure"])
        self.assertFalse(F.GATE_SPEC.model_scored)
        self.assertIn(F.GATE_SPEC.quantifier_phrase, F.GATE)
        self.assertEqual(F.GATE_SPEC.min_units, 4)
        good = {"unit": "u", "structures_not_timed": 0, "views_missing": 0, "hit_mismatch": 0, "aa_abs_error": 0.004}
        self.assertTrue(F.GATE_SPEC.unit_passes(good))
        for key, bad in (("structures_not_timed", 1), ("views_missing", 2), ("hit_mismatch", 1), ("aa_abs_error", 0.02)):
            self.assertFalse(F.GATE_SPEC.unit_passes({**good, key: bad}), key)
        rows = [{**good, "unit": u["unit"]} for u in CFG["units"]]
        self.assertEqual(F.GATE_SPEC.evaluate(rows, expected=4).verdict, "PASS")
        self.assertEqual(F.GATE_SPEC.evaluate(rows[:3], expected=4).verdict, "FAIL")

    def test_the_estimate_line_names_no_network(self):
        import run_flow as F
        line = F.estimate_line({"per_unit": {"bunny/A": 120.0, "bunny/B": None}, "total_seconds": None,
                                "units_without_estimate": ["bunny/B"]})
        self.assertIn("network rows 0", line)
        self.assertIn("bunny/B no quick timing", line)
        self.assertIn("about 3600 s (1.00 h)", F.estimate_line({"per_unit": {"u": 3600.0}, "total_seconds": 3600.0}))

    def test_measure_args_carry_the_config_and_the_pinning(self):
        import run_flow as F
        args = [str(a) for a in F.measure_args(Path("p.csv"), Path("v.txt"), Path("out"), "bunny", "B",
                                               {"rays": 64, "warmup": 2, "repeats": 15})]
        self.assertNotIn("--mesh", args)   # the bunny is the tool's own SHA-checked default
        for flag, value in (("--bucket", "4"), ("--depth", "48"), ("--bins", "16"), ("--repeats", "15"),
                            ("--core", str(CFG["core"])), ("--aa-of", "tinybvh"), ("--views-file", "v.txt")):
            self.assertEqual(args[args.index(flag) + 1], value, flag)


@unittest.skipUnless(TOOL.is_file(), f"{TOOL.name} is not built (cpp/build_tool.bat)")
class ToolTests(unittest.TestCase):
    def test_selfcheck_and_the_files_the_scorer_reads(self):
        import run_flow as F
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([str(TOOL), "selfcheck", "--out", tmp], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("selfcheck: OK", proc.stdout)
            table = W.read_walk(Path(tmp))
        self.assertEqual(table.meta["device"], "CPU, one thread; no GPU and no network")
        self.assertTrue(table.meta["pinned"])
        # The core used is recorded beside the configured one; they differ only when the process may not use it.
        self.assertEqual(int(table.meta["config_core"]), int(CFG["core"]))
        self.assertEqual(bool(table.meta["core_differs"]), int(table.meta["core"]) != int(CFG["core"]))
        self.assertEqual(sorted(table.members()), sorted(CFG["members"]))
        self.assertEqual(table.meta["aa_reference"], CFG["aa_of"])
        self.assertEqual(table.samples.shape, (6, 8, int(table.meta["repeats"])))
        self.assertTrue(table.hits_equal.all())
        self.assertEqual({n["name"] for n in table.meta["not_timed"]},
                         {"bruteforce", "octree", "kdtree", "nosp-oracle", "quadtree"})
        np.testing.assert_allclose(table.composite, table.node_tests * 1.0 + table.tri_tests * 1.2, rtol=1e-6)
        # The A/A copy counts exactly what its reference counts.
        np.testing.assert_array_equal(table.composite[:, table.index(W.AA_NAME)], table.composite[:, table.index("tinybvh")])
        # Wiring only (6 views of a built-in mesh): the scorer and the summary run on the tool's real output.
        score = W.score_unit(table, {"interleaved": [0, 1, 2], "cap_holdout": [3, 4, 5]}, CFG["members"], 50, 1)
        self.assertEqual((score["structures_not_timed"], score["views_missing"], score["hit_mismatch"]), (0, 0, 0))
        self.assertTrue(np.isfinite(score["aa_abs_error"]))
        text = "\n".join(F.summary_lines("selfcheck", {"selfcheck": score}, {}, None))
        self.assertIn("counted-best is fastest", text)
        self.assertNotIn("nan", text)
        self.assertEqual(len(F.table_rows("selfcheck", score)), 3 * 7)

    def test_usage_errors_exit_1(self):
        self.assertEqual(subprocess.run([str(TOOL)], capture_output=True).returncode, 1)
        self.assertEqual(subprocess.run([str(TOOL), "measure", "--poses", "x.csv", "--out", "y"],
                                        capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
