"""
Idea 129 (hdc offset, non-parametric arms): pure unit tests of the core (the gate and its GateSpec, the config and pins,
the cost cells and the deployed lookup rounding, the train-chosen constant, the seeded inner split, the kNN and boosted
tree arms, the arm CSV round trip, the gate rows, the unearned rule) and static checks of the flow (rule 9 lint, random
draws only in split_*/train_* functions, decisions through decide_gate, no module-end aliases). No GPU, no built tool,
no training, no network. Plan: .ignore/implementation/plan_hdc_offset_nonparametric.md.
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
SENTENCE = ("The declared hdc Model 1 gate (cap holdout, its seeds and eta thresholds, as in idea 21's plan "
            "section 2), applied to each new arm; the ResMLP of idea 21 is a reported arm.")
UNEARNED = "A PASS where `const_train` is at least as good is recorded unearned."


def _synthetic_views(n: int, seed: int = 0):
    """Test inputs only: a small pose-like feature matrix, offsets and a cost table where cell (axis 1, 20) is cheap."""
    rng = np.random.default_rng(seed)
    feat = rng.normal(size=(n, 7))
    t = np.clip(0.3 + 0.2 * feat[:, 0], 0.0, 1.0)
    costs = 1.0 + rng.uniform(0.0, 0.5, size=(n, Q.CELLS))
    costs[:, Q.cell_index_array(1, 0.4)] = 1.0 + rng.uniform(0.0, 0.01, size=n)
    return feat, t, Q.cell_cost_ratio(costs)


def _eval_rows(seeds, inter_pass=True, cap_eta=0.6):
    rows = []
    for arm in Q.NEW_ARMS:
        for s in seeds:
            rows.append({"arm": arm, "seed": s, "split": "interleaved", "passed": inter_pass, "eta_pooled": 0.9})
            rows.append({"arm": arm, "seed": s, "split": "cap_holdout", "passed": False, "eta_pooled": cap_eta})
    return rows


class TestGate(unittest.TestCase):
    def test_gate_sentence_is_in_the_plan_verbatim(self):
        self.assertTrue(PLAN.is_file(), f"the plan {PLAN} is missing")
        text = PLAN.read_text(encoding="utf-8")
        self.assertIn(SENTENCE, text)
        self.assertIn(UNEARNED, text)
        self.assertIn(SENTENCE, Q.GATE)
        self.assertIn(UNEARNED, Q.GATE)

    def test_gate_spec_matches_the_sentence(self):
        self.assertEqual(spec_consistency_errors(Q.GATE_SPEC.to_dict(), Q.GATE), [])

    def test_gate_spec_shape(self):
        self.assertEqual(Q.GATE_SPEC.unit, "arm")
        self.assertEqual(Q.GATE_SPEC.quantifier, "every")
        self.assertEqual(Q.GATE_SPEC.min_units, 3)
        self.assertEqual([(c.metric, c.op, c.threshold) for c in Q.GATE_SPEC.criteria],
                         [("interleaved_pass_all_seeds", ">=", 1), ("cap_holdout_eta_min_seed", ">", 0.514)])

    def test_gate_is_tagged_proposed(self):
        self.assertIn("PROPOSED", Q.DECLARED)
        self.assertIn("[ambigious] [need revision]", Q.DECLARED)

    def test_thresholds_are_idea_21s(self):
        self.assertEqual(Q.REQUIRED_ETA, 0.85)
        self.assertEqual(Q.CAP_ETA_MIN, 0.514)
        self.assertEqual(Q.SEEDS_FULL, (1337, 2024, 7, 11, 23, 42, 99, 314))
        self.assertEqual(Q.NEW_ARMS, ("const_train", "knn_offset", "gbdt_offset"))

    def test_gate_rows_pass_and_fail(self):
        rows = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK), Q.SEEDS_QUICK)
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

    def test_missing_seed_is_an_error_not_a_pass(self):
        with self.assertRaises(ValueError):
            Q.arm_gate_rows(_eval_rows([1337]), Q.SEEDS_QUICK)

    def test_unearned_rule(self):
        rows = Q.arm_gate_rows(_eval_rows(Q.SEEDS_QUICK, cap_eta=0.6), Q.SEEDS_QUICK)
        self.assertIn("unearned", Q.unearned_note(rows))
        rows[0]["cap_holdout_eta_min_seed"] = 0.55
        self.assertEqual(Q.unearned_note(rows), "")
        text = Q.summary_markdown("quick", Q.GATE_SPEC.evaluate(rows), rows, "note")
        self.assertIn("Verdict:", text)
        self.assertIn("PROPOSED", text)


class TestConfig(unittest.TestCase):
    def test_config_matches_the_constants(self):
        self.assertEqual(tuple(CFG["full"]["seeds"]), Q.SEEDS_FULL)
        self.assertEqual(tuple(CFG["quick"]["seeds"]), Q.SEEDS_QUICK)
        self.assertEqual(CFG["gate"]["thresholds"]["required_eta"], Q.REQUIRED_ETA)
        self.assertEqual(CFG["gate"]["thresholds"]["cap_eta_min"], Q.CAP_ETA_MIN)
        self.assertEqual(CFG["gate"]["status"], "PROPOSED")
        self.assertEqual(CFG["gate"]["sentence"], Q.GATE)

    def test_pins_are_empty_or_sha256(self):
        self.assertEqual(Q.pins_problems(CFG["pins"]), [])
        for value in CFG["pins"].values():
            self.assertTrue(value == "" or (len(value) == 64 and all(c in "0123456789abcdef" for c in value)))
        self.assertTrue(Q.pins_problems({"x": "not-a-hash"}))
        self.assertEqual(Q.pins_problems({"x": "a" * 64}), [])

    def test_source_roots_not_empty(self):
        self.assertTrue(CFG["source_roots"])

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
        cells = Q.cell_index_array([0, 1, 2], [0.0, 0.5, 1.0])
        self.assertEqual(cells.tolist(), [0, 51 + 25, 102 + 50])
        self.assertEqual(Q.cell_index_array([0, 0], [0.01, 0.0]).tolist(), [1, 0])

    def test_lookup_clamps_out_of_range_offsets(self):
        self.assertEqual(Q.cell_index_array([1, 1], [-0.2, 1.3]).tolist(), [51, 51 + 50])

    def test_cell_axis_offset_round_trip(self):
        self.assertEqual(Q.cell_axis_offset(52), (1, 1, 0.02))
        for cell in range(Q.CELLS):
            axis, j, off = Q.cell_axis_offset(cell)
            self.assertEqual(int(Q.cell_index_array([axis], [off])[0]), cell)

    def test_cost_ratio_handles_non_finite_cells(self):
        costs = np.array([[2.0, np.inf, 4.0] + [8.0] * (Q.CELLS - 3),
                          [np.nan] * Q.CELLS])
        ratio = Q.cell_cost_ratio(costs)
        self.assertAlmostEqual(ratio[0, 0], 1.0)
        self.assertAlmostEqual(ratio[0, 2], 2.0)
        self.assertTrue(np.isnan(ratio[0, 1]))
        self.assertTrue(np.all(np.isnan(ratio[1])))
        with self.assertRaises(ValueError):
            Q.cell_cost_ratio(np.zeros((2, 10)))

    def test_best_constant_uses_only_the_given_rows(self):
        ratio = np.full((4, Q.CELLS), 1.5)
        ratio[0:2, 7] = 1.0                      # cheap on the training rows 0 and 1
        ratio[2:4, 40] = 1.0                     # cheap on the held-out rows 2 and 3
        const = Q.best_constant_cell(ratio, [0, 1])
        self.assertEqual(const["cell"], 7)
        self.assertEqual(Q.best_constant_cell(ratio, [0, 1]), const)
        self.assertEqual(Q.best_constant_cell(ratio, [2, 3])["cell"], 40)

    def test_predicted_mean_ratio(self):
        ratio = np.arange(2 * Q.CELLS, dtype=float).reshape(2, Q.CELLS)
        cell = Q.cell_index_array([1], [0.5])[0]
        self.assertEqual(Q.predicted_mean_ratio(ratio, [0], [1], [0.5]), ratio[0, cell])
        self.assertEqual(Q.predicted_mean_ratio(np.full((1, Q.CELLS), np.nan), [0], [0], [0.0]), float("inf"))


class TestNonParametric(unittest.TestCase):
    def test_knn_neighbours_are_nearest_and_stable(self):
        train = np.array([[0.0], [1.0], [2.0], [10.0]])
        nb = Q.knn_neighbours(train, np.array([[0.9]]), 2)
        self.assertEqual(nb.tolist(), [[1, 0]])
        t = np.array([0.1, 0.2, 0.3, 0.9])
        self.assertAlmostEqual(float(Q.knn_offsets(t, nb, 1)[0]), 0.2)
        self.assertAlmostEqual(float(Q.knn_offsets(t, nb, 2)[0]), 0.15)
        with self.assertRaises(ValueError):
            Q.knn_neighbours(train, train, 9)

    def test_split_inner_is_seeded_disjoint_and_complete(self):
        idx = np.arange(0, 100, 3)
        a_tr, a_va = Q.split_inner(idx, 7, 0.2)
        b_tr, b_va = Q.split_inner(idx, 7, 0.2)
        self.assertTrue(np.array_equal(a_tr, b_tr) and np.array_equal(a_va, b_va))
        self.assertEqual(set(a_tr) & set(a_va), set())
        self.assertEqual(sorted(np.concatenate([a_tr, a_va]).tolist()), sorted(idx.tolist()))
        self.assertEqual(len(a_va), round(len(idx) * 0.2))
        c_tr, c_va = Q.split_inner(idx, 8, 0.2)
        self.assertFalse(np.array_equal(a_va, c_va))
        with self.assertRaises(ValueError):
            Q.split_inner([5], 1, 0.2)

    def test_choose_k_reads_only_training_rows(self):
        feat, t, ratio = _synthetic_views(120, seed=3)
        train = np.arange(0, 80)
        k1, table1, axis1 = Q.train_choose_k(feat, t, ratio, train, 1337, ARM_CFG)
        self.assertTrue(1 <= k1 <= ARM_CFG["k_max"])
        self.assertEqual(sorted(table1), list(range(1, ARM_CFG["k_max"] + 1)))
        ratio2 = ratio.copy()
        ratio2[80:] = 99.0                       # held-out rows changed: the choice must not move
        t2 = t.copy()
        t2[80:] = 0.0
        k2, table2, axis2 = Q.train_choose_k(feat, t2, ratio2, train, 1337, ARM_CFG)
        self.assertEqual((k1, axis1, table1), (k2, axis2, table2))

    def test_train_arms_shapes_ranges_and_held_out_independence(self):
        feat, t, ratio = _synthetic_views(120, seed=5)
        train, query = np.arange(0, 80), np.arange(80, 120)
        params, preds = Q.train_arms(feat, t, ratio, train, query, 2024, ARM_CFG)
        self.assertEqual(set(preds), set(Q.NEW_ARMS))
        for arm in Q.NEW_ARMS:
            self.assertEqual(preds[arm]["offset"].shape, (40,))
            self.assertTrue(np.all((preds[arm]["offset"] >= 0.0) & (preds[arm]["offset"] <= 1.0)))
            self.assertTrue(np.all(preds[arm]["axis"] == params["const_train"]["axis"]))
        self.assertEqual(params["const_train"]["axis"], 1)                # the planted cheap cell is on axis 1
        self.assertAlmostEqual(params["const_train"]["offset"], 0.4, places=6)
        ratio2 = ratio.copy()
        ratio2[query] = 50.0                      # the query views' labels changed: nothing fitted may move
        params2, preds2 = Q.train_arms(feat, t, ratio2, train, query, 2024, ARM_CFG)
        self.assertEqual(params["const_train"], params2["const_train"])
        self.assertEqual(params["knn_offset"]["k"], params2["knn_offset"]["k"])
        self.assertTrue(np.array_equal(preds["knn_offset"]["offset"], preds2["knn_offset"]["offset"]))

    def test_numpy_gbdt_fits_a_step_and_is_deterministic(self):
        rng = np.random.default_rng(0)
        x = rng.uniform(0, 1, size=(300, 2))
        y = (x[:, 0] > 0.5).astype(float)
        kw = dict(n_iter=30, learning_rate=0.3, max_depth=2, bins=32, min_leaf=5)
        m1 = Q.train_gbdt_numpy(x, y, **kw)
        m2 = Q.train_gbdt_numpy(x, y, **kw)
        self.assertEqual(json.dumps(m1, sort_keys=True), json.dumps(m2, sort_keys=True))
        fit = {"backend": "numpy", "serial": m1, "model": None}
        pred = Q.predict_gbdt(fit, np.array([[0.1, 0.5], [0.9, 0.5]]))
        self.assertLess(pred[0], 0.1)
        self.assertGreater(pred[1], 0.9)
        self.assertLess(float(np.mean((Q.predict_gbdt(fit, x) - y) ** 2)), 0.01)

    def test_backend_choice(self):
        self.assertEqual(Q.gbdt_backend("numpy"), "numpy")
        self.assertIn(Q.gbdt_backend("auto"), ("sklearn", "numpy"))
        with self.assertRaises(ValueError):
            Q.gbdt_backend("forest")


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
        violations = check_files([CORE, RUN_FLOW])
        self.assertEqual([str(v) for v in violations], [])

    def test_random_draws_only_in_split_or_train_functions(self):
        for path in (CORE, RUN_FLOW):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
                ok = fn.name.startswith(("split_", "train_"))
                for node in ast.walk(fn):
                    if isinstance(node, ast.Call):
                        name = ast.unparse(node.func)
                        if "random" in name or "default_rng" in name:
                            self.assertTrue(ok, f"{path.name}:{fn.name} draws random numbers ({name})")

    def test_flow_decides_only_through_the_gate_spec(self):
        text = RUN_FLOW.read_text(encoding="utf-8")
        self.assertIn("decide_gate(", text)
        self.assertNotIn("ctx.decide(", text)
        self.assertIn("GATE_SPEC.evaluate", text)

    def test_flow_has_no_module_end_alias_and_no_repo_root_reads(self):
        tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
        self.assertIsInstance(tree.body[-1], ast.If)
        self.assertNotIn("fc.REPO", RUN_FLOW.read_text(encoding="utf-8"))
        self.assertIn("relative_to(ctx.root)", RUN_FLOW.read_text(encoding="utf-8"))

    def test_flow_declares_the_pipeline_and_the_gate(self):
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
