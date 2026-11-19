"""
Idea 130 (view-parameter grid classifier): pure unit tests of grid_classifier_core (per-normal costs, regret
and weights, the decoders, the network-must-decide guard, the ablation, the split and cost summaries), and text
checks of the config, the gate, the rule-9 lint, the flow's structure and the launcher. No torch, no GPU, no
built tool, no real training, no network: these tests run anywhere. Plan:
.ignore/implementation/plan_view_param_grid_classifier.md.

Run from the repository root:

    python -m pytest -q playground/130_view_param_grid_classifier/tests
"""
from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
ROOT = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(ROOT / "playground" / "_shared"))

import grid_classifier_core as G  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
from rule9_patterns import check_file  # type: ignore # noqa: E402

CFG = json.loads((IDEA / "configs" / "grid_classifier.json").read_text(encoding="utf-8"))
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "grid_classifier_core.py"
RUN_ALL = IDEA / "run_all.bat"
README = IDEA / "README.md"
IDEA16_OB = ROOT / CFG["oriented_bunny"]
IDEA16_RUN_FLOW = ROOT / "playground" / "16_view_conditioned_parameter_predictor" / "scripts" / "run_flow.py"
K = int(CFG["offset_count"])


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


OB = _load_module("test130_idea16_oriented_bunny", IDEA16_OB)


# -- gate and config ---------------------------------------------------------------------------------

def test_gate_is_idea16_gate_verbatim():
    """The core's gate sentence equals idea 16's GATE_DESCRIPTION (its string literal in run_flow.py)."""
    tree = ast.parse(IDEA16_RUN_FLOW.read_text(encoding="utf-8"))
    found = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "GATE_DESCRIPTION" for t in node.targets):
            found = ast.literal_eval(node.value)
    assert found is not None, "idea 16's GATE_DESCRIPTION not found"
    assert G.GATE == found


def test_gate_spec_matches_the_gate_sentence():
    assert spec_consistency_errors(G.GATE_SPEC.to_dict(), G.GATE) == []


def test_gate_spec_is_idea16_criteria():
    crit = [(c.metric, c.op, c.threshold) for c in G.GATE_SPEC.criteria]
    assert crit == [("nosp_vs_aa_ratio", "<=", 1.0), ("nosp_vs_pca_ratio", "<=", 1.0),
                    ("inference_latency_us", "<", 100.0)]
    assert G.GATE_SPEC.quantifier == "every" and G.GATE_SPEC.min_units == 1


def test_gate_is_marked_proposed_in_config_and_core():
    assert CFG["gate"] == G.GATE
    assert CFG["gate_status"] == "PROPOSED"
    assert G.DECLARED.startswith("PROPOSED")


def test_config_pins_are_empty_or_sha256():
    values = list(CFG["pins"].values()) + [CFG["tool_sha256"]]
    for v in values:
        assert v == "" or re.fullmatch(r"[0-9a-f]{64}", v), f"bad pin {v!r}"


def test_config_roots_are_not_empty():
    for key in ("tool", "oriented_bunny", "plan"):
        assert CFG[key], f"config {key} is empty"
    assert CFG["reference"]["regress_snap_verdict"]
    assert all(path for path in CFG["pins"]), "every pinned path must be named (its value may be empty)"


def test_config_reused_files_exist():
    assert IDEA16_OB.is_file(), "idea 16's oriented_bunny.py is missing"
    assert (ROOT / CFG["plan"]).is_file(), "this idea's plan is missing"


def test_config_has_the_smoothness_weight_and_no_pin_for_idea16_verdict():
    assert float(CFG["network"]["lambda_smooth"]) > 0.0
    assert "playground/_output/16_view_conditioned_parameter_predictor/full/verdict.json" not in CFG["pins"]


def test_config_modes_are_small_and_consistent():
    assert CFG["quick"]["views"] < CFG["full"]["views"]
    assert CFG["quick"]["epochs"] < CFG["full"]["epochs"]
    assert CFG["common"]["split"] == "interleaved"


# -- constants shared with idea 16 ----------------------------------------------------------------------------

def test_constants_agree_with_idea16():
    assert G.T_LO == OB.T_LO and G.T_HI == OB.T_HI
    assert G.FAMILY_ID == OB.FAMILY_ID
    assert OB.icosphere_normals().shape[0] == G.NORMALS == 21


# -- costs, regret, weights ---------------------------------------------------------------------------------------

def test_per_normal_costs_takes_the_cheapest_offset_of_each_normal():
    rng = np.random.default_rng(3)
    costs = rng.uniform(1.0, 9.0, size=(4, G.NORMALS * K))
    per = G.per_normal_costs(costs, K)
    assert per.shape == (4, G.NORMALS)
    for v in range(4):
        for n in range(G.NORMALS):
            assert per[v, n] == costs[v, n * K:(n + 1) * K].min()


def test_per_normal_costs_rejects_bad_shape_and_a_normal_without_any_finite_cost():
    with pytest.raises(ValueError):
        G.per_normal_costs(np.ones((2, G.NORMALS * K + 1)), K)
    # one degenerate candidate is skipped: the normal keeps its cheapest finite offset
    some = np.full((1, G.NORMALS * K), 5.0)
    some[0, 3] = np.nan
    some[0, 4] = 2.0
    assert G.per_normal_costs(some, K)[0, 0] == pytest.approx(2.0)
    # a normal whose 25 offsets are all degenerate has no measured cost: an error
    dead = np.full((1, G.NORMALS * K), 5.0)
    dead[0, 0:K] = np.inf
    with pytest.raises(ValueError):
        G.per_normal_costs(dead, K)


def test_regret_treats_degenerate_classes_as_the_views_largest_finite_regret():
    costs = np.array([[5.0, np.nan, 3.0, 4.0]])
    reg = G.regret_matrix(costs, np.array([10.0]))
    assert np.all(np.isfinite(reg))
    assert reg[0].tolist() == pytest.approx([0.2, 0.2, 0.0, 0.1])   # nan takes the row's max finite regret (0.2)
    with pytest.raises(ValueError):
        G.regret_matrix(np.array([[np.nan, np.inf]]), np.array([1.0]))


def test_regret_is_zero_at_the_cheapest_class_and_in_sah_units():
    costs = np.array([[5.0, 3.0, 4.0], [2.0, 2.0, 7.0]])
    sah = np.array([10.0, 4.0])
    reg = G.regret_matrix(costs, sah)
    assert reg[0].tolist() == pytest.approx([0.2, 0.0, 0.1])
    assert reg[1].tolist() == pytest.approx([0.0, 0.0, 1.25])
    assert reg.min() == 0.0


def test_regret_rejects_nonpositive_sah():
    with pytest.raises(ValueError):
        G.regret_matrix(np.ones((1, 3)), np.array([0.0]))


def test_view_weights_average_one_over_training_views():
    sah = np.array([2.0, 4.0, 6.0, 100.0])
    w = G.view_weights(sah, [0, 1, 2])
    assert float(w[:3].mean()) == pytest.approx(1.0)
    assert w[3] == pytest.approx(100.0 / 4.0)
    with pytest.raises(ValueError):
        G.view_weights(sah, [])


# -- decoders (CSV v1 root rows: viewId, family, normal, t, 0, 0) ----------------------------------------------

def test_decode_grid_rows_takes_the_argmax_class_and_its_offset():
    logits = np.zeros((3, G.NORMALS))
    logits[0, 4] = 2.0
    logits[1, 20] = 1.0
    logits[2, 0] = 5.0
    offsets = np.full((3, G.NORMALS), 0.5)
    offsets[0, 4] = 0.3
    offsets[1, 20] = 2.0            # out of range: clipped to T_HI
    offsets[2, 0] = -1.0            # out of range: clipped to T_LO
    rows = G.decode_grid_rows({"class_logits": logits, "offset": offsets}, [10, 11, 12])
    assert [r[:3] for r in rows] == [[10, 3, 4], [11, 3, 20], [12, 3, 0]]
    assert [r[3] for r in rows] == pytest.approx([0.3, G.T_HI, G.T_LO])
    assert all(len(r) == 6 and r[4:] == [0.0, 0.0] for r in rows)


def test_decode_grid_rows_rejects_wrong_width():
    with pytest.raises(ValueError):
        G.decode_grid_rows({"class_logits": np.zeros((1, 5)), "offset": np.zeros((1, 5))}, [0])


def test_candidate_offset_spans_the_family_range():
    assert G.candidate_offset(0, K) == pytest.approx(G.T_LO)
    assert G.candidate_offset(K - 1, K) == pytest.approx(G.T_HI)
    grid = [G.candidate_offset(k, K) for k in range(K)]
    assert all(b > a for a, b in zip(grid, grid[1:]))


def test_decode_joint_rows_splits_the_joint_index():
    logits = np.zeros((2, G.NORMALS * K))
    logits[0, 7 * K + 3] = 1.0      # normal 7, offset bin 3
    logits[1, 20 * K + (K - 1)] = 1.0
    rows = G.decode_joint_rows({"joint_logits": logits}, [5, 6], K)
    assert rows[0][:3] == [5, 3, 7]
    assert rows[0][3] == pytest.approx(G.candidate_offset(3, K))
    assert rows[1][:3] == [6, 3, 20]
    assert rows[1][3] == pytest.approx(G.T_HI)


def test_decode_joint_rows_rejects_wrong_width():
    with pytest.raises(ValueError):
        G.decode_joint_rows({"joint_logits": np.zeros((1, G.NORMALS))}, [0], K)


# -- ablation and constants --------------------------------------------------------------------------------------

def test_most_common_class_and_constant_offset():
    normals = np.array([3, 3, 7, 3, 7])
    t = np.array([0.1, 0.5, 0.9, 0.3, 0.2])
    assert G.most_common_class(normals) == 3
    assert G.constant_offset(normals, t, 3) == pytest.approx(0.3)
    assert G.constant_offset(normals, t, 7) == pytest.approx(0.55)
    with pytest.raises(ValueError):
        G.constant_offset(normals, t, 0)


def test_constant_rows_repeat_one_class_for_every_view():
    rows = G.constant_rows([4, 5, 6], 9, 0.4)
    assert [r[:3] for r in rows] == [[4, 3, 9], [5, 3, 9], [6, 3, 9]]
    assert all(r[3] == pytest.approx(0.4) for r in rows)


# -- network-must-decide guard -------------------------------------------------------------------------------------

def test_guard_flags_a_network_that_picks_one_class_for_every_view():
    truth = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    pred = np.full(10, 1)
    problems = G.network_problems(pred, truth, most_common=1, classes=G.NORMALS, share_max=0.9)
    assert any("for every view" in p for p in problems)
    assert any("takes 100.0 %" in p for p in problems)


def test_guard_flags_accuracy_not_above_the_most_common_class():
    truth = np.array([0, 0, 0, 0, 0, 0, 1, 2, 3, 4])   # class 0 is 60 % of the views: the baseline is 0.6
    right = np.array([0, 0, 0, 0, 0, 0, 1, 2, 3, 9])   # 9 of 10 right: above the baseline, no problem
    assert G.network_problems(right, truth, most_common=0, classes=G.NORMALS, share_max=0.9) == []
    wrong = np.array([1, 1, 1, 1, 1, 1, 2, 3, 4, 5])   # 0 of 10 right: below the baseline
    problems = G.network_problems(wrong, truth, most_common=0, classes=G.NORMALS, share_max=0.9)
    assert any("not above always predicting class 0" in p for p in problems)


def test_guard_accepts_a_network_that_decides_and_beats_the_baseline():
    rng = np.random.default_rng(11)
    truth = rng.integers(0, G.NORMALS, size=200)
    pred = truth.copy()
    assert G.network_problems(pred, truth, most_common=int(np.bincount(truth).argmax()),
                              classes=G.NORMALS, share_max=0.9) == []


def test_guard_rejects_mismatched_lengths():
    with pytest.raises(ValueError):
        G.network_problems(np.array([1, 2]), np.array([1]), 0, classes=G.NORMALS, share_max=0.9)


# -- splits and cost summaries ------------------------------------------------------------------------------------

def test_split_check_counts_and_rejects_overlap_or_empty():
    assert G.split_check({"train": [0, 1], "val": [2], "test": [3, 4]}) == {"train": 2, "val": 1, "test": 2}
    with pytest.raises(ValueError):
        G.split_check({"train": [0, 1], "val": [1], "test": [3]})
    with pytest.raises(ValueError):
        G.split_check({"train": [0], "val": [], "test": [3]})


def test_common_views_need_every_table_and_no_degenerate_row():
    a = {0: {"degenerate": 0.0}, 1: {"degenerate": 0.0}, 2: {"degenerate": 1.0}}
    b = {0: {"degenerate": 0.0}, 2: {"degenerate": 0.0}}
    assert G.common_views([0, 1, 2, 3], [a, b]) == [0]
    assert G.common_views([0, 1], [a]) == [0, 1]


def test_ratio_table_is_sum_over_reference_sum():
    costs = {"aa_sah": np.array([2.0, 2.0]), "nosp": np.array([1.0, 3.0]), "pca": np.array([4.0, 0.0])}
    r = G.ratio_table(costs, "aa_sah")
    assert r["aa_sah"] == pytest.approx(1.0)
    assert r["nosp"] == pytest.approx(1.0)
    assert r["pca"] == pytest.approx(1.0)
    assert G.ratio_table({"aa_sah": np.array([2.0, 2.0]), "pca": np.array([8.0, 0.0])}, "aa_sah")["pca"] \
        == pytest.approx(2.0)
    with pytest.raises(ValueError):
        G.ratio_table({"aa_sah": np.array([0.0])}, "aa_sah")


def test_read_views_csv_round_trip(tmp_path):
    path = tmp_path / "views.csv"
    path.write_text("view_id,pred_cost,sah_cost_dataset,opt_cost,degenerate\n"
                    "3,1.5,2.0,1.0,0\n7,4.0,5.0,3.0,1\n", encoding="utf-8")
    table = G.read_views_csv(path)
    assert table[3]["pred_cost"] == 1.5 and table[7]["degenerate"] == 1.0


# -- rule 9 and the flow's structure -------------------------------------------------------------------------------

def test_rule9_lint_is_clean_for_the_scripts():
    assert check_file(CORE) == []
    assert check_file(RUN_FLOW) == []


def _enclosing_function_names(tree: ast.AST):
    """(call node, innermost enclosing function name or '') for every call in the tree."""
    out = []

    def walk(node, fn_name):
        for child in ast.iter_child_nodes(node):
            name = fn_name
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = child.name
            if isinstance(child, ast.Call):
                out.append((child, fn_name))
            walk(child, name)

    walk(tree, "")
    return out


@pytest.mark.parametrize("path", [CORE, RUN_FLOW])
def test_random_draws_only_inside_split_or_train_functions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for call, fn in _enclosing_function_names(tree):
        name = ""
        func = call.func
        while isinstance(func, ast.Attribute):
            name = func.attr if not name else f"{func.attr}.{name}"
            func = func.value
        if isinstance(func, ast.Name):
            name = f"{func.id}.{name}" if name else func.id
        if name.startswith(("np.random", "numpy.random", "random.", "torch.rand")):
            assert fn.startswith(("train", "split")), f"{path.name}: random draw in {fn or '<module>'}"


def test_run_flow_has_no_module_level_alias_at_the_end():
    tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            assert not isinstance(node.value, ast.Name), f"module-level alias at line {node.lineno}"


def test_stage_names_are_unique_and_declared():
    src = RUN_FLOW.read_text(encoding="utf-8")
    # Stage("name", ...) declarations, plus the pipeline's own datagen stage (default name "dataset").
    names = re.findall(r'Stage\("([a-z_]+)"', src) + ["dataset"] * len(re.findall(r'S\.datagen\(families=', src))
    assert len(names) == len(set(names))
    for required in ("source", "split", "train_grid", "export_onnx", "guard", "predict", "eval",
                     "eval_baselines", "verdict"):
        assert required in names, f"stage {required} is not declared"
    assert names.index("guard") < names.index("predict") < names.index("eval")


def test_every_writing_stage_creates_its_own_folder_first():
    tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
    writers = ("write_text(", "np.save(", "torch.save(", "write_predictions_csv(", "export_grid_onnx(",
               "predict(", "fc.run(")
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("stage_"):
            seg = ast.get_source_segment(RUN_FLOW.read_text(encoding="utf-8"), node) or ""
            if any(w in seg for w in writers):
                assert "_out(ctx)" in seg, f"{node.name} writes without _out(ctx)"


def test_stage_outputs_are_read_back_through_ctx_root():
    lines = RUN_FLOW.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines, 1):
        if "ctx.out[" in line:
            assert "fc.REPO" not in line, f"line {i} reads a stage output through fc.REPO"


def test_pins_are_checked_before_any_stage_computes():
    src = RUN_FLOW.read_text(encoding="utf-8")
    assert "_pin_check(dict(CFG[\"pins\"]))" in src
    assert "def stage_source" in src


def test_the_run_flow_has_no_random_fallback_and_uses_only_the_pure_core_helpers():
    src = RUN_FLOW.read_text(encoding="utf-8")
    assert "except ImportError" in src          # torch and onnxruntime are checked, not replaced
    assert "np.random" not in src.replace("np.random.default_rng", "")


# -- launcher and README ---------------------------------------------------------------------------------------

def test_run_all_bat_contract():
    text = RUN_ALL.read_text(encoding="utf-8")
    assert "check_integrity.bat" in text and "--static --write-verdict" in text
    assert "run_flow.py" in text
    assert "exit /b %errorlevel%" in text
    assert text.index("check_integrity.bat") < text.index("run_flow.py")


def test_readme_states_the_proposed_gate_and_not_run():
    text = README.read_text(encoding="utf-8")
    assert "PROPOSED" in text
    assert G.GATE in text
    assert "not run" in text.lower()
