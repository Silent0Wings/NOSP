"""
Idea 129 (hdc offset, non-parametric arms): pure unit tests of the core (the gate and its GateSpec, the config and pins,
the cost cells with HeadroomAudit's normaliser, the constant plane on training views, the offset target, the validation
fold choice of k, the numpy booster, the arm CSV round trip, the gate rows with NaN safety, the per-arm unearned rule,
the cell usage) and static checks of the flow (rule 9 lint, random draws, decisions through decide_gate, pins, the
StepFailed wrappers, relative report paths, no module-end aliases). No GPU, no built tool, no training, no network.
Plan: .ignore/implementation/plan_hdc_offset_nonparametric.md.
"""
from __future__ import annotations

import ast
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
PLAN = PLAYGROUND.parent / ".ignore" / "implementation" / "plan_hdc_offset_nonparametric.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(PLAYGROUND / "_shared"))

import hdc_offset_np_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_files  # type: ignore # noqa: E402

CONFIG_PATH = IDEA / "configs" / "hdc_offset_np.json"
CFG = Q.load_config(CONFIG_PATH)
ARM_CFG = CFG["arms"]
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "hdc_offset_np_core.py"
PLAN_PREFIX = ("The declared hdc Model 1 gate (cap holdout, its seeds and eta thresholds, as in idea 21's plan "
               "section 2)")


def _views(n: int, seed: int = 0):
    """Test inputs only: a pose-like feature matrix, a sah cost per view and a cost table where cell (axis 1, 0.4) is
    cheap on every view (so the constant plane must be that cell)."""
    rng = np.random.default_rng(seed)
    feat = rng.normal(size=(n, 7))
    sah = np.full(n, 2.0)
    costs = 2.0 + rng.uniform(0.0, 0.5, size=(n, Q.CELLS))
    costs[:, Q.cell_index_array(1, 0.4)] = 2.0 + rng.uniform(0.0, 0.01, size=n)
    return feat, Q.cell_cost_ratio(costs, sah)


def _eval_rows(seeds, inter_pass=True, cap_eta=0.6, arms=Q.NEW_ARMS):
    rows = []
    for arm in arms:
        for s in seeds:
            rows.append({"arm": arm, "seed": s, "split": "interleaved", "passed": inter_pass, "eta_pooled": 0.9})
            rows.append({"arm": arm, "seed": s, "split": "cap_holdout", "passed": False, "eta_pooled": cap_eta})
    return rows


class TestGate(unittest.TestCase):
    def test_gate_is_the_plan_sentence_with_the_owner_amendment(self):
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        self.assertIn(PLAN_PREFIX, PLAN.read_text(encoding="utf-8"))
        self.assertTrue(Q.GATE.startswith(PLAN_PREFIX))
        self.assertIn("applied to each gated arm (`knn_offset` and `gbdt_offset`)", Q.GATE)
        self.assertIn("is recorded unearned", Q.GATE)

    def test_gate_spec_matches_the_sentence(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_gate_spec_shape(self):
        self.assertEqual(Q.GATE_SPEC.unit, "arm")
        self.assertEqual(Q.GATE_SPEC.quantifier, "every")
        self.assertEqual(Q.GATE_SPEC.min_units, 2)
        self.assertEqual([(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria],
                         [("interleaved_pass_all_seeds", ">=", 1), ("cap_holdout_eta_min_seed", ">", 0.514)])

    def test_gate_is_declared_by_the_owner_without_ambiguity_markers(self):
        self.assertIn("declared, owner 2026-11-15", Q.DECLARED)
        core_text = CORE.read_text(encoding="utf-8")
        self.assertNotIn("[ambigious]", core_text)
        self.assertNotIn("[need revision]", core_text)

    def test_arms_and_thresholds(self):
        self.assertEqual(Q.GATED_ARMS, ("knn_offset", "gbdt_offset"))
        self.assertEqual(Q.ABLATION_ARM, "const_train")
        self.assertEqual(Q.REQUIRED_ETA, 0.85)
        self.assertEqual(Q.CAP_ETA_MIN, 0.514)
        self.assertEqual(Q.SEEDS_FULL, (1337, 2024, 7, 11, 23, 42, 99, 314))

    def test_gate_rows_pass_and_fail(self):
        rows = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK), Q.SEEDS_QUICK)
        self.assertEqual(len(rows), 2)
        self.assertEqual(Q.GATE_SPEC.evaluate(rows).verdict, "PASS")
        bad = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, cap_eta=0.5), Q.SEEDS_QUICK)
        self.assertEqual(Q.GATE_SPEC.evaluate(bad).verdict, "FAIL")
        worst = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, inter_pass=False), Q.SEEDS_QUICK)
        self.assertEqual(Q.GATE_SPEC.evaluate(worst).verdict, "FAIL")

    def test_one_failing_seed_fails_the_arm(self):
        rows = _eval_rows(Q.SEEDS_QUICK)
        for r in rows:
            if r["arm"] == "knn_offset" and r["split"] == "cap_holdout" and r["seed"] == 2024:
                r["eta_pooled"] = 0.40
        out = Q.GATE_SPEC.evaluate(Q.arm_gate_rows(rows, Q.SEEDS_QUICK))
        self.assertEqual(out.verdict, "FAIL")
        self.assertIn("knn_offset", out.failing_units)

    def test_nan_cap_eta_on_one_seed_fails_the_arm_and_is_not_swallowed(self):
        rows = _eval_rows(Q.SEEDS_QUICK)
        for r in rows:
            if r["arm"] == "gbdt_offset" and r["split"] == "cap_holdout" and r["seed"] == 1337:
                r["eta_pooled"] = float("nan")
        gated = Q.arm_gate_rows(rows, Q.SEEDS_QUICK)
        gb = [r for r in gated if r["unit"] == "gbdt_offset"][0]
        self.assertTrue(np.isnan(gb["cap_holdout_eta_min_seed"]))
        self.assertEqual(Q.GATE_SPEC.evaluate(gated).verdict, "FAIL")
        self.assertIn("gbdt_offset", Q.GATE_SPEC.evaluate(gated).failing_units)

    def test_missing_seed_is_an_error_not_a_pass(self):
        with self.assertRaises(ValueError):
            Q.arm_gate_rows(_eval_rows([1337]), Q.SEEDS_QUICK)

    def test_unearned_is_per_gated_arm(self):
        rows = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, cap_eta=0.6), Q.SEEDS_QUICK)
        ablation = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, cap_eta=0.6), Q.SEEDS_QUICK, (Q.ABLATION_ARM,))[0]
        # knn passes with cap 0.6, the constant also 0.6 -> unearned; gbdt passes with 0.7 -> earned
        rows[1]["cap_holdout_eta_min_seed"] = 0.7
        notes = Q.per_arm_unearned(rows, ablation)
        self.assertIn("unearned", notes["knn_offset"])
        self.assertEqual(notes["gbdt_offset"], "")

    def test_unearned_ignores_arms_that_do_not_pass(self):
        rows = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, cap_eta=0.4), Q.SEEDS_QUICK)
        ablation = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, cap_eta=0.4), Q.SEEDS_QUICK, (Q.ABLATION_ARM,))[0]
        self.assertEqual(Q.per_arm_unearned(rows, ablation), {"knn_offset": "", "gbdt_offset": ""})

    def test_summary_mentions_verdict_ablation_and_usage(self):
        rows = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK), Q.SEEDS_QUICK)
        ablation = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK), Q.SEEDS_QUICK, (Q.ABLATION_ARM,))[0]
        usage = [{"arm": "knn_offset", "seed": 1337, "split": "cap_holdout", "distinct_cells": 3,
                  "share_differing_from_constant": 0.25}]
        text = Q.summary_markdown("quick", Q.GATE_SPEC.evaluate(rows), rows, ablation, {"knn_offset": ""}, usage)
        self.assertIn("Verdict: PASS", text)
        self.assertIn("Ablation, reported only", text)
        self.assertIn("0.2500", text)


class TestConfig(unittest.TestCase):
    def test_config_matches_the_constants(self):
        self.assertEqual(tuple(CFG["full"]["seeds"]), Q.SEEDS_FULL)
        self.assertEqual(tuple(CFG["quick"]["seeds"]), Q.SEEDS_QUICK)
        self.assertEqual(CFG["gate"]["thresholds"]["required_eta"], Q.REQUIRED_ETA)
        self.assertEqual(CFG["gate"]["thresholds"]["cap_eta_min"], Q.CAP_ETA_MIN)
        self.assertEqual(CFG["gate"]["status"], "declared, owner 2026-11-15")
        self.assertEqual(CFG["gate"]["sentence"], Q.GATE)
        self.assertEqual(tuple(CFG["gated_arms"]), Q.GATED_ARMS)
        self.assertEqual(CFG["ablation_arm"], Q.ABLATION_ARM)

    def test_numpy_booster_is_pinned_in_the_config(self):
        self.assertEqual(CFG["arms"]["gbdt_backend"], "numpy")
        self.assertNotIn("inner_val_fraction", CFG["arms"])

    def test_pins_are_empty_or_sha256(self):
        self.assertEqual(Q.pins_problems(CFG["pins"]), [])
        self.assertEqual(Q.pins_problems({"x": "not-a-hash"}), ["pin 'x' is neither empty nor a 64-character hex sha256"])
        self.assertEqual(Q.pins_problems({"x": "a" * 64}), [])

    def test_bad_config_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({**CFG, "source_roots": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.load_config(bad)
            bad.write_text(json.dumps({**CFG, "pins": {"dataset_sha256": "xyz"}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                Q.load_config(bad)


class TestCells(unittest.TestCase):
    def test_lookup_rounding_matches_the_deployed_cell(self):
        self.assertEqual(Q.cell_index_array([0, 1, 2], [0.0, 0.5, 1.0]).tolist(), [0, 51 + 25, 102 + 50])
        self.assertEqual(Q.cell_index_array([0, 0], [0.01, 0.0]).tolist(), [1, 0])
        self.assertEqual(Q.cell_index_array([1, 1], [-0.2, 1.3]).tolist(), [51, 51 + 50])

    def test_cell_axis_offset_round_trip(self):
        self.assertEqual(Q.cell_axis_offset(52), (1, 1, 0.02))
        for cell in range(Q.CELLS):
            axis, j, off = Q.cell_axis_offset(cell)
            self.assertEqual(int(Q.cell_index_array([axis], [off])[0]), cell)

    def test_cost_ratio_is_cost_over_sah_and_handles_bad_cells(self):
        costs = np.array([[2.0, np.inf, 4.0] + [8.0] * (Q.CELLS - 3), [5.0] * Q.CELLS, [5.0] * Q.CELLS])
        sah = np.array([2.0, 0.0, np.nan])
        ratio = Q.cell_cost_ratio(costs, sah)
        self.assertAlmostEqual(ratio[0, 0], 1.0)
        self.assertAlmostEqual(ratio[0, 2], 2.0)
        self.assertTrue(np.isnan(ratio[0, 1]))
        self.assertTrue(np.all(np.isnan(ratio[1])))   # sah 0 is unusable
        self.assertTrue(np.all(np.isnan(ratio[2])))   # sah NaN is unusable
        with self.assertRaises(ValueError):
            Q.cell_cost_ratio(np.zeros((2, 10)), [1.0, 1.0])

    def test_constant_is_finite_everywhere_and_uses_only_training_rows(self):
        ratio = np.full((3, Q.CELLS), 1.5)
        ratio[0:2, 7] = 0.5          # cheapest on the training rows, but ...
        ratio[2, 7] = np.nan         # ... not finite on every training row only when included; here row 2 is held out
        ratio[:, 9] = 1.0            # finite everywhere and cheap
        self.assertEqual(Q.best_constant_cell(ratio, [0, 1])["cell"], 7)
        ratio[0, 7] = np.nan         # now cell 7 is not finite on every training row
        self.assertEqual(Q.best_constant_cell(ratio, [0, 1])["cell"], 9)

    def test_constant_ignores_held_out_rows(self):
        ratio = np.full((4, Q.CELLS), 1.5)
        ratio[0:2, 7] = 1.0
        ratio[2:4, 40] = 1.0
        self.assertEqual(Q.best_constant_cell(ratio, [0, 1])["cell"], 7)
        ratio[2:4] = 0.1             # held-out rows changed: the choice on the training rows must not move
        self.assertEqual(Q.best_constant_cell(ratio, [0, 1])["cell"], 7)

    def test_target_offsets_pick_the_best_offset_on_the_axis(self):
        ratio = np.full((2, Q.CELLS), np.nan)
        ratio[0, Q.cell_index_array(2, 0.3)] = 1.0
        ratio[1, Q.cell_index_array(0, 0.9)] = 1.0
        offs, valid = Q.target_offsets(ratio, [0, 1], 2)
        self.assertTrue(valid[0])
        self.assertAlmostEqual(offs[0], 0.3)
        self.assertFalse(valid[1])                    # no finite cell on axis 2 for row 1

    def test_predicted_mean_ratio_and_cell_usage(self):
        ratio = np.arange(2 * Q.CELLS, dtype=float).reshape(2, Q.CELLS)
        cell = Q.cell_index_array([1], [0.5])[0]
        self.assertEqual(Q.predicted_mean_ratio(ratio, [0], [1], [0.5]), ratio[0, cell])
        self.assertEqual(Q.predicted_mean_ratio(np.full((1, Q.CELLS), np.nan), [0], [0], [0.0]), float("inf"))
        usage = Q.cell_usage([1, 1, 1, 2], [0.5, 0.5, 0.2, 0.5], const_cell=cell)
        self.assertEqual(usage["distinct_cells"], 3)
        self.assertAlmostEqual(usage["share_differing_from_constant"], 0.5)


class TestNonParametric(unittest.TestCase):
    def test_knn_neighbours_and_offsets(self):
        train = np.array([[0.0], [1.0], [2.0], [10.0]])
        nb = Q.knn_neighbours(train, np.array([[0.9]]), 2)
        self.assertEqual(nb.tolist(), [[1, 0]])
        t = np.array([0.1, 0.2, 0.3, 0.9])
        self.assertAlmostEqual(float(Q.knn_offsets(t, nb, 1)[0]), 0.2)
        self.assertAlmostEqual(float(Q.knn_offsets(t, nb, 2)[0]), 0.15)
        with self.assertRaises(ValueError):
            Q.knn_neighbours(train, train, 9)

    def test_choose_k_uses_the_validation_fold_only(self):
        feat, ratio = _views(120, seed=3)
        train, val = np.arange(0, 60), np.arange(60, 80)
        k1, table1, axis1 = Q.train_choose_k(feat, ratio, train, val, ARM_CFG)
        self.assertTrue(1 <= k1 <= ARM_CFG["k_max"])
        self.assertEqual(sorted(table1), list(range(1, ARM_CFG["k_max"] + 1)))
        ratio2 = ratio.copy()
        ratio2[80:] = 99.0           # rows outside train and val (the test views) change: nothing may move
        self.assertEqual((k1, table1, axis1), Q.train_choose_k(feat, ratio2, train, val, ARM_CFG))

    def test_choose_k_refuses_an_empty_validation_fold(self):
        feat, ratio = _views(40)
        with self.assertRaises(ValueError):
            Q.train_choose_k(feat, ratio, np.arange(30), np.array([], dtype=np.int64), ARM_CFG)

    def test_train_arms_shapes_constant_axis_and_held_out_independence(self):
        feat, ratio = _views(120, seed=5)
        train, val, query = np.arange(0, 60), np.arange(60, 80), np.arange(80, 120)
        params, preds = Q.train_arms(feat, ratio, train, val, query, ARM_CFG)
        self.assertEqual(set(preds), set(Q.NEW_ARMS))
        for arm in Q.NEW_ARMS:
            self.assertEqual(preds[arm]["offset"].shape, (40,))
            self.assertTrue(np.all((preds[arm]["offset"] >= 0.0) & (preds[arm]["offset"] <= 1.0)))
            self.assertTrue(np.all(preds[arm]["axis"] == 1))
        self.assertEqual(params["constant"]["axis"], 1)
        self.assertAlmostEqual(params["constant"]["offset"], 0.4, places=6)
        ratio2 = ratio.copy()
        ratio2[query] = 50.0
        params2, preds2 = Q.train_arms(feat, ratio2, train, val, query, ARM_CFG)
        self.assertEqual(params, params2)
        for arm in ("knn_offset", "gbdt_offset"):
            self.assertTrue(np.array_equal(preds[arm]["offset"], preds2[arm]["offset"]))

    def test_train_arms_is_deterministic(self):
        feat, ratio = _views(120, seed=8)
        a = Q.train_arms(feat, ratio, np.arange(0, 60), np.arange(60, 80), np.arange(80, 120), ARM_CFG)
        b = Q.train_arms(feat, ratio, np.arange(0, 60), np.arange(60, 80), np.arange(80, 120), ARM_CFG)
        self.assertEqual(json.dumps(a[0], sort_keys=True), json.dumps(b[0], sort_keys=True))

    def test_numpy_booster_fits_a_step_and_is_deterministic(self):
        rng = np.random.default_rng(0)
        x = rng.uniform(0, 1, size=(300, 2))
        y = (x[:, 0] > 0.5).astype(float)
        kw = dict(n_iter=30, learning_rate=0.3, max_depth=2, bins=32, min_leaf=5)
        m1 = Q.train_gbdt_numpy(x, y, **kw)
        m2 = Q.train_gbdt_numpy(x, y, **kw)
        self.assertEqual(json.dumps(m1, sort_keys=True), json.dumps(m2, sort_keys=True))
        fit = {"backend": "numpy", "serial": m1}
        pred = Q.predict_gbdt(fit, np.array([[0.1, 0.5], [0.9, 0.5]]))
        self.assertLess(pred[0], 0.1)
        self.assertGreater(pred[1], 0.9)
        self.assertLess(float(np.mean((Q.predict_gbdt(fit, x) - y) ** 2)), 0.01)

    def test_only_the_numpy_booster_is_accepted(self):
        with self.assertRaises(ValueError):
            Q.train_gbdt(np.zeros((4, 2)), np.zeros(4), {**ARM_CFG, "gbdt_backend": "sklearn"})


class TestCsv(unittest.TestCase):
    def test_round_trip_is_headerless_with_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "m2_predictions_interleaved.csv"
            n = Q.write_arm_csv(path, [10, 11], [1, 2], [0.25, 0.5], ["provenance line"])
            self.assertEqual(n, 2)
            text = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(text[0], "# provenance line")
            self.assertEqual(text[1], "10,1,0.250000")
            self.assertEqual(Q.read_arm_csv(path), [(10, 1, 0.25), (11, 2, 0.5)])

    def test_bad_inputs_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.csv"
            with self.assertRaises(ValueError):
                Q.write_arm_csv(p, [1, 2], [0], [0.1, 0.2], [])
            with self.assertRaises(ValueError):
                Q.write_arm_csv(p, [1], [0], [1.5], [])
            with self.assertRaises(ValueError):
                Q.write_arm_csv(p, [1], [0], [float("nan")], [])


class TestFlowStatic(unittest.TestCase):
    def test_rule9_lint_is_clean(self):
        self.assertEqual([str(v) for v in check_files([CORE, RUN_FLOW])], [])

    def test_no_random_draws_anywhere(self):
        for path in (CORE, RUN_FLOW):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    name = ast.unparse(node.func)
                    self.assertFalse("random" in name or "default_rng" in name, f"{path.name}: {name}")

    def test_flow_decides_only_through_the_gate_spec(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("decide_gate(", text)
        self.assertNotIn("ctx.decide(", text)
        self.assertIn("GATE_SPEC.evaluate", text)

    def test_flow_has_no_module_end_alias_and_no_repo_root_reads(self):
        source = RUN_FLOW.read_text(encoding="utf-8")
        tree = ast.parse(source)
        self.assertIsInstance(tree.body[-1], ast.If)
        self.assertNotIn("fc.REPO", source)
        self.assertIn("relative_to(ctx.root)", source)

    def test_flow_pins_and_wrappers(self):
        source = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn('check_pin(ctx, "dataset_sha256"', source)
        self.assertIn('check_pin(ctx, "tool_sha256"', source)
        self.assertIn("dataset_preprocessor.prepare failed", source)
        self.assertIn("train_arms failed", source)
        self.assertIn("report=report.relative_to(ctx.root).as_posix()", source)

    def test_flow_declares_the_pipeline_and_the_stages(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("Pipeline(", text)
        self.assertIn("gate_spec=Q.GATE_SPEC", text)
        for stage in ("S.datagen()", "predict_arms()", "eval_arms()", "gate_decision()", "resmlp_reference()"):
            self.assertIn(stage, text)

    def test_launcher_runs_the_integrity_check_and_returns_the_exit_code(self):
        text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
        self.assertIn("check_integrity.bat", text)
        self.assertIn('"%NOSP_PY%" "%~dp0scripts\\run_flow.py" %*', text)
        self.assertIn("exit /b %errorlevel%", text)

    def test_core_module_name_is_unique_in_the_playground(self):
        owners = [p.parent.parent.name for p in PLAYGROUND.glob("*/scripts/hdc_offset_np_core.py")]
        self.assertEqual(owners, [IDEA.name])


if __name__ == "__main__":
    unittest.main()
