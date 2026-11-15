"""
Idea 128: small tests, on small fixtures. No full run, no tool, no GPU, no training. Costs here are test fixtures and
never reach a flow.

  python -m pytest -q playground/128_direction_keyed_structure_swap/tests
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(PLAYGROUND / "_shared"))

import gate_spec  # noqa: E402
import direction_keyed_swap_core as Q  # noqa: E402
import run_flow as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "direction_swap.json").read_text(encoding="utf-8"))


def _fixture(extra_unseen: bool = False):
    """Eight training views and two held-out views (plus one unseen-cell view when asked).
    Group A points along +x, group B along -x: different direction cells. Column 0 is SAH (2.0 everywhere).
    Column 1 costs 1.0 on A and 3.0 on B; column 2 is the reverse. Pooled over training, SAH, col 1 and col 2 tie at 16."""
    a_dirs = [[1.0, 0.01 * i, 0.0] for i in range(4)]
    b_dirs = [[-1.0, 0.01 * i, 0.0] for i in range(4)]
    held_dirs = [[1.0, 0.005, 0.0], [-1.0, 0.005, 0.0]]
    entrant_costs = [[1.0, 3.0]] * 4 + [[3.0, 1.0]] * 4 + [[1.0, 3.0], [3.0, 1.0]]
    dirs = a_dirs + b_dirs + held_dirs
    n_train = 8
    if extra_unseen:
        dirs = dirs + [[0.0, 0.0, 1.0]]          # a z-face cell that no training view uses
        entrant_costs = entrant_costs + [[2.0, 1.0]]
    costs = Q.SWAP.clean_table(np.array(entrant_costs, dtype=np.float64), np.full(len(dirs), 2.0))
    directions = np.array(dirs, dtype=np.float64)
    train = np.zeros(len(dirs), dtype=bool)
    train[:n_train] = True
    test = ~train
    return costs, directions, np.arange(len(dirs), dtype=np.int64), train, test


def test_each_direction_cell_keeps_its_cheapest_column_and_the_held_out_view_takes_it():
    costs, dirs, ids, train, test = _fixture()
    res = Q.evaluate(costs, dirs, ids, train, test, per_side=4)
    rows = res.pop("rows")
    assert res["single_column"] == 0                       # pooled tie at 16: the lower column (SAH) wins
    assert rows["picks"].tolist() == [1, 2]                # held A -> column 1 (cell A), held B -> column 2 (cell B)
    assert rows["table_cost"].tolist() == [1.0, 1.0]
    assert res["picks_by_column"] == [0, 1, 1]
    assert res["table_vs_single"] == pytest.approx(0.5)
    assert res["table_vs_sah"] == pytest.approx(0.5)


def test_the_table_cannot_beat_the_per_view_ceiling():
    costs, dirs, ids, train, test = _fixture()
    res = Q.evaluate(costs, dirs, ids, train, test, per_side=4)
    assert res["oracle_vs_single"] == pytest.approx(0.5)
    assert res["table_vs_single"] >= res["oracle_vs_single"] - 1e-12


def test_the_fit_reads_training_rows_only():
    costs, dirs, ids, train, test = _fixture()
    first = Q.evaluate(costs, dirs, ids, train, test, per_side=4)
    changed = costs.copy()
    changed[test] = 9.0 * changed[test]
    second = Q.evaluate(costs=changed, directions=dirs, direction_ids=ids, train=train, test=test, per_side=4)
    assert first["single_column"] == second["single_column"]
    assert first["picks_by_column"] == second["picks_by_column"]
    assert first["cells_with_training_views"] == second["cells_with_training_views"]


def test_cell_usage_counts_cells_and_views_per_cell():
    costs, dirs, ids, train, test = _fixture()
    res = Q.evaluate(costs, dirs, ids, train, test, per_side=4)
    assert res["cells_total"] == 96                        # 6 faces x 4 x 4, idea 65's table
    assert res["cells_with_training_views"] == 2
    assert res["views_per_cell_min"] == 4 and res["views_per_cell_max"] == 4
    assert res["views_per_cell_median"] == 4.0
    assert res["cells_used_by_heldout"] == 2
    assert res["heldout_cells_unseen_in_training"] == 0
    assert res["train_views"] == 8 and res["heldout_views"] == 2


def test_a_held_out_view_in_an_unseen_cell_takes_a_filled_cells_column():
    costs, dirs, ids, train, test = _fixture(extra_unseen=True)
    res = Q.evaluate(costs, dirs, ids, train, test, per_side=4)
    rows = res.pop("rows")
    assert res["heldout_cells_unseen_in_training"] == 1
    assert rows["picks"][-1] in (1, 2)                     # the nearest filled cell is a training cell
    assert res["empty_cells"] == 94


def test_evaluate_refuses_costs_that_were_not_cleaned_and_overlapping_masks():
    costs, dirs, ids, train, test = _fixture()
    bad = costs.copy()
    bad[0, 1] = np.inf
    with pytest.raises(ValueError):
        Q.evaluate(bad, dirs, ids, train, test, per_side=4)
    with pytest.raises(ValueError):
        Q.evaluate(costs, dirs, ids, train, train, per_side=4)


def test_the_swap_and_table_modules_are_loaded_from_their_own_ideas():
    assert Q.SWAP.__file__.replace("\\", "/").endswith("playground/71_structure_kmeans_swap/scripts/swap_core.py")
    assert Q.TABLE.__file__.replace("\\", "/").endswith("playground/65_structure_bucket_table/scripts/table_core.py")
    assert Q.SWAP.direction_keep(20, 10, 5).tolist() == [0, 5, 10, 15]


def _gate_rows(ratio: float, upper: float, meshes=None):
    return [{"unit": m, "ratio_vs_best_single": ratio, "ratio_vs_best_single_ci_upper": upper}
            for m in (meshes or F.MESHES)]


def test_gate_is_idea_71s_gate_quoted_verbatim_and_names_the_units():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE.startswith("for every mesh (bunny, dragon_res4, dragon_res3), one value per mesh")
    assert "k-means" not in F.GATE and "worst of 3" not in F.GATE
    assert "direction-cell pick cost" in F.GATE
    assert F.GATE_SPEC.min_units == 3
    assert F.GATE_SPEC.baseline_nested is True
    assert gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []


def test_gate_passes_just_below_the_bound():
    assert F.GATE_SPEC.evaluate(_gate_rows(0.99999, 0.999999), expected=3).verdict == "PASS"


def test_gate_fails_at_the_bound_because_the_bound_is_strict():
    assert F.GATE_SPEC.evaluate(_gate_rows(1.0, 0.9), expected=3).verdict == "FAIL"


def test_gate_fails_when_the_ci_upper_bound_reaches_the_bound():
    assert F.GATE_SPEC.evaluate(_gate_rows(0.9, 1.0), expected=3).verdict == "FAIL"


def test_gate_fails_with_a_mesh_missing():
    result = F.GATE_SPEC.evaluate(_gate_rows(0.9, 0.95, meshes=F.MESHES[:2]), expected=3)
    assert result.verdict == "FAIL"
    assert "only 2/3" in result.detail


def test_gate_fails_on_a_nan_row():
    assert F.GATE_SPEC.evaluate(_gate_rows(float("nan"), 0.9), expected=3).verdict == "FAIL"


def test_config_gate_is_the_run_flow_gate_and_is_declared_in_owner_decisions():
    assert CFG["gate"] == F.GATE
    assert CFG["gate_status"] == "declared, owner_decisions item 36, 2026-11-15"


def test_config_matches_idea_71_and_idea_65_where_the_plan_keeps_them():
    swap = json.loads((PLAYGROUND / "71_structure_kmeans_swap" / "configs" / "swap.json").read_text(encoding="utf-8"))
    table = json.loads((PLAYGROUND / "65_structure_bucket_table" / "configs" / "table.json").read_text(encoding="utf-8"))
    for key in ("splits", "gated_split", "entrants", "gate_bound", "eye_match_tolerance", "shells",
                "directions_per_shell", "bootstrap_resamples", "bootstrap_seed", "ci_level", "meshes", "datasets",
                "dataset_dir", "default_column", "quick_stride", "quick_bootstrap_resamples"):
        assert CFG[key] == swap[key], key
    assert CFG["cells_per_side"] == table["cells_per_side"] == 4


def test_pins_are_empty_or_64_lowercase_hex():
    for key, value in CFG["pins"].items():
        assert value == "" or re.fullmatch(r"[0-9a-f]{64}", value), key
    assert CFG["pins"]["tool_sha256"] == ""


def test_source_roots_are_not_empty_and_the_reused_configs_exist():
    for key in ("dataset_dir", "table_config", "swap_config"):
        assert isinstance(CFG[key], str) and CFG[key].strip(), key
    for block in ("upstream", "kmeans_arm"):
        for key, value in CFG[block].items():
            assert isinstance(value, str) and value.strip(), f"{block}.{key}"
    assert (PLAYGROUND.parent / CFG["table_config"]).is_file()
    assert (PLAYGROUND.parent / CFG["swap_config"]).is_file()


def _random_calls(path: Path):
    """(call text, enclosing function name or None) of every call that draws random numbers."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            text = ast.unparse(node.func)
            if "random" in text or "default_rng" in text:
                cur, fname = node, None
                while cur in parents:
                    cur = parents[cur]
                    if isinstance(cur, ast.FunctionDef):
                        fname = cur.name
                        break
                yield text, fname


@pytest.mark.parametrize("name", ["direction_keyed_swap_core.py", "run_flow.py"])
def test_random_draws_live_only_in_split_functions(name):
    for text, fname in _random_calls(IDEA / "scripts" / name):
        assert fname is not None and fname.startswith("split_"), f"{name}: {text} outside a split_ function"


def test_run_all_returns_the_flow_exit_code_after_the_integrity_check():
    text = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert "check_integrity.bat" in text
    assert "exit /b %errorlevel%" in text
    assert "run_flow.py" in text
