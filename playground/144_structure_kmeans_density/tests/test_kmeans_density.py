"""
Idea 144: small tests, on small fixtures. No full run, no tool, no GPU, no training. Costs here are test fixtures and
never reach a flow.

  python -m pytest -q playground/144_structure_kmeans_density/tests
"""
from __future__ import annotations

import json
import math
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
import kmeans_density_core as Q  # noqa: E402
import run_flow as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "kmeans_density.json").read_text(encoding="utf-8"))
D, SWAP = Q.D, Q.SWAP


def _sphere(count: int) -> np.ndarray:
    """`count` unit directions on a Fibonacci spiral: deterministic, near-even."""
    i = np.arange(count) + 0.5
    y = 1.0 - 2.0 * i / count
    r = np.sqrt(1.0 - y * y)
    phi = i * math.pi * (3.0 - math.sqrt(5.0))
    return np.stack([r * np.cos(phi), y, r * np.sin(phi)], axis=1)


def _fixture(directions: int = 200, radii=(1.0, 2.0, 4.0)):
    """Views = shells x directions (view = shell * directions + direction). Column 0 (SAH) costs 2.0 everywhere,
    column 1 costs 1.0 where x > 0 and 3.2 elsewhere, column 2 the reverse. The best single is the SAH column."""
    d = _sphere(directions)
    dirs = np.tile(d, (len(radii), 1))
    rad = np.repeat(np.asarray(radii, np.float64), directions)
    shells = np.repeat(np.arange(len(radii)), directions)
    keys = SWAP.view_keys(dirs, rad)
    positive = dirs[:, 0] > 0.0
    costs = np.stack([np.full(len(dirs), 2.0), np.where(positive, 1.0, 3.2), np.where(positive, 3.2, 1.0)], axis=1)
    ids = np.tile(np.arange(directions), len(radii))
    return keys, costs, ids, shells, dirs


PARAMS = dict(candidates=[2, 4, 8, 16], iters=25, min_views=12, abstain_factor=1.0, per_side=8, k_reference=8)


# -- Hamerly ----------------------------------------------------------------------------------

@pytest.mark.parametrize("n,k,d,seed", [(400, 8, 4, 1), (300, 1, 4, 2), (900, 32, 4, 3), (40, 40, 3, 4), (600, 16, 2, 5)])
def test_hamerly_gives_lloyds_clustering(n, k, d, seed):
    x = np.sin(np.arange(n * d, dtype=np.float64).reshape(n, d) * (0.37 + seed)) * 2.0  # deterministic points
    start = SWAP.split_kmeans_centres(x, k, seed)
    centres, labels = SWAP.kmeans(x, start, 25)
    h_centres, h_labels, stats = Q.hamerly_kmeans(x, start, 25)
    assert np.array_equal(centres, h_centres)
    assert np.array_equal(labels, h_labels)
    assert stats["assign_steps"] == 26
    assert stats["distances_possible"] == n * k * 26
    assert 0 < stats["distances_computed"] <= stats["distances_possible"]
    assert 0.0 <= stats["skipped_share"] < 1.0


def test_hamerly_skips_distances_on_separated_clusters():
    keys, *_ = _fixture()
    start = SWAP.split_kmeans_centres(keys, 8, 1)
    _, _, stats = Q.hamerly_kmeans(keys, start, 25)
    assert stats["skipped_share"] > 0.3
    assert stats["distances_computed"] >= len(keys) * 8  # the first assignment computes every distance


def test_hamerly_keeps_an_empty_clusters_centre_and_refuses_bad_input():
    x = np.array([[0.0, 0.0], [0.1, 0.0], [5.0, 5.0]])
    start = np.array([[0.0, 0.0], [5.0, 5.0], [100.0, 100.0]])
    centres, labels, _ = Q.hamerly_kmeans(x, start, 5)
    ref_centres, ref_labels = SWAP.kmeans(x, start, 5)
    assert np.array_equal(centres, ref_centres) and np.array_equal(labels, ref_labels)
    assert np.array_equal(centres[2], [100.0, 100.0])
    with pytest.raises(ValueError):
        Q.hamerly_kmeans(np.zeros((0, 2)), start, 1)
    with pytest.raises(ValueError):
        Q.hamerly_kmeans(x, np.zeros((2, 3)), 1)


# -- density, headroom, k ---------------------------------------------------------------------

def test_cluster_density_statistics():
    dens = Q.cluster_density(np.array([0, 0, 0, 1, 3, 3]), 5)
    assert dens["sizes"] == [3, 1, 0, 2, 0]
    assert (dens["empty_clusters"], dens["views_min"], dens["views_max"]) == (2, 1, 3)
    assert dens["views_median"] == 2.0 and dens["views_mean"] == 2.0
    with pytest.raises(ValueError):
        Q.cluster_density(np.array([], np.int64), 3)


def test_region_density_counts_the_unseen_cap():
    _, _, _, _, dirs = _fixture()
    held = dirs[:, 1] > 0.7
    region = Q.region_density(dirs, ~held, held)
    assert region["cells_total"] == 96
    assert sum(region["train_per_cell"]) == int((~held).sum())
    assert region["heldout_views"] == int(held.sum())
    assert 0 < region["heldout_views_in_cells_without_training"] <= region["heldout_views"]
    mask = Q.unseen_cell_mask(dirs, ~held, np.nonzero(held)[0])
    assert int(mask.sum()) == region["heldout_views_in_cells_without_training"]
    # Interleaved folds hold out directions spread over the sphere: a far smaller share falls in unseen cells.
    inter = (np.arange(len(dirs)) % 200) % 5 == 0
    spread = Q.region_density(dirs, ~inter, inter)
    assert spread["heldout_share_in_cells_without_training"] < region["heldout_share_in_cells_without_training"]
    assert spread["cells_with_training_views"] > region["cells_with_training_views"]


def test_headroom_marks_a_mesh_with_nothing_to_win():
    _, costs, *_ = _fixture()
    rows = np.arange(len(costs))
    room = Q.headroom(costs, rows, 0, 0.005)
    assert room["ceiling_vs_single"] == pytest.approx(0.5) and not room["no_headroom"]
    flat = np.stack([np.full(10, 2.0), np.full(10, 2.004)], axis=1)
    none = Q.headroom(flat, np.arange(10), 0, 0.005)
    assert none["ceiling_vs_single"] == pytest.approx(1.0) and none["no_headroom"]
    assert Q.headroom(flat, np.arange(10), 1, 0.005)["no_headroom"]  # 0.2 % of room is under the 0.5 % mark


def test_k_grows_with_the_training_density():
    dense, *_ = _fixture(directions=200)
    sparse, *_ = _fixture(directions=20)
    k_dense = Q.choose_k(dense, [2, 4, 8, 16], 1, 25, 12)
    k_sparse = Q.choose_k(sparse, [2, 4, 8, 16], 1, 25, 12)
    assert k_dense["density_met"] and k_sparse["density_met"]
    assert k_dense["k"] > k_sparse["k"]
    for chosen in (k_dense, k_sparse):
        dens = Q.cluster_density(chosen["fit"]["labels"], chosen["k"])
        assert dens["views_min"] >= 12 and dens["empty_clusters"] == 0
    assert [t["k"] for t in k_dense["tried"]] == [2, 4, 8, 16]


def test_k_is_none_when_no_candidate_meets_the_density():
    keys, *_ = _fixture(directions=20)
    chosen = Q.choose_k(keys, [8, 16, 500], 1, 25, 1000)
    assert not chosen["density_met"] and chosen["k"] is None and chosen["fit"] is None
    assert chosen["tried"][-1]["reason"].startswith("only")
    with pytest.raises(ValueError):
        Q.choose_k(keys, [], 1, 25, 1)


# -- abstain, exact pick, table -----------------------------------------------------------------

def test_cluster_radii_and_the_abstain_rule():
    x = np.array([[0.0, 0.0], [1.0, 0.0], [10.0, 0.0], [10.0, 2.0]])
    centres = np.array([[0.5, 0.0], [10.0, 1.0], [50.0, 50.0]])
    labels = np.array([0, 0, 1, 1])
    radii = Q.cluster_radii(x, centres, labels)
    assert np.allclose(radii, [0.5, 1.0, 0.0])
    columns = np.array([3, 4, 5])
    keys = np.array([[0.9, 0.0],     # inside cluster 0's footprint
                     [2.0, 0.0],     # nearest is cluster 0, but 1.5 away: abstains
                     [10.0, 1.5],    # inside cluster 1
                     [49.0, 50.0]])  # nearest is the empty cluster (radius 0): abstains
    pick, served = Q.exact_pick(keys, centres, columns, radii, 1.0, 7)
    assert served.tolist() == [True, False, True, False]
    assert pick.tolist() == [3, 7, 4, 7]
    wider, wide_served = Q.exact_pick(keys, centres, columns, radii, 3.0, 7)
    assert wide_served.tolist() == [True, True, True, False] and wider[1] == 3
    with pytest.raises(ValueError):
        Q.exact_pick(keys, centres, columns, radii, -1.0, 7)


def test_shell_log_radii_is_one_value_per_shell():
    radii = np.array([1.0, 1.0 + 1e-12, 2.0, 2.0, 4.0])
    shells = np.array([0, 0, 1, 1, 2])
    logs = Q.shell_log_radii(radii, shells)
    assert logs.shape == (3,) and np.allclose(logs, np.log([1.0, 2.0, 4.0]))
    with pytest.raises(ValueError):
        Q.shell_log_radii(np.array([1.0, 1.0]), np.array([0, 1]))


def test_table_equals_the_exact_rule_on_its_key_centres():
    keys, costs, _, shells, _ = _fixture()
    fit = Q.fit_from_seed(keys, 8, 1, 25)
    columns = SWAP.cluster_structures(costs, fit["labels"], 8, 0)
    radii = Q.cluster_radii(keys, fit["centres"], fit["labels"])
    logs = Q.shell_log_radii(np.exp(keys[:, 3]), shells)
    table = Q.build_table(fit["centres"], columns, radii, 1.0, 8, logs)
    assert table.per_side == 8 and table.bands == 3 and len(table.entries) == 6 * 64 * 3
    dirs, key_logs = D.key_centres(8, table.edges, logs)
    centre_keys = np.concatenate([dirs, key_logs[:, None]], axis=1)
    exact, served = Q.exact_pick(centre_keys, fit["centres"], columns, radii, 1.0, 0)
    picked, hit = Q.table_pick(table, centre_keys, 0)
    assert np.array_equal(hit, served) and np.array_equal(picked, exact)
    assert np.array_equal(np.asarray(table.entries) == D.NO_ANSWER, ~served)


def test_table_without_a_fit_answers_nothing():
    table = Q.build_table(None, None, None, 1.0, 4, np.log([1.0, 2.0]))
    assert np.all(np.asarray(table.entries) == D.NO_ANSWER) and len(table.entries) == 96 * 2
    pick, hit = Q.table_pick(table, np.array([[1.0, 0.0, 0.0, 0.0]]), 5)
    assert pick.tolist() == [5] and not hit.any()


def test_table_roundtrips_through_idea_141s_file(tmp_path):
    keys, costs, _, shells, _ = _fixture()
    fit = Q.fit_from_seed(keys, 4, 1, 25)
    table = Q.build_table(fit["centres"], SWAP.cluster_structures(costs, fit["labels"], 4, 0),
                          Q.cluster_radii(keys, fit["centres"], fit["labels"]), 1.0, 4,
                          Q.shell_log_radii(np.exp(keys[:, 3]), shells))
    path = tmp_path / "table.bin"
    D.write_grid_table(path, table)
    back = D.read_grid_table(path)
    assert back.per_side == 4 and np.array_equal(back.entries, table.entries) and np.array_equal(back.edges, table.edges)


# -- evaluate -----------------------------------------------------------------------------------

def test_evaluate_wins_on_seen_directions():
    keys, costs, ids, shells, dirs = _fixture()
    test = ids % 5 == 0
    res = Q.evaluate(keys, costs, ids, shells, ~test, test, 1, **PARAMS)
    assert res["density_met"] and res["k"] in PARAMS["candidates"]
    assert res["single_column"] == 0
    assert res["arms"]["table"]["vs_single"] < 1.0
    assert res["arms"]["exact"]["vs_single"] < 1.0
    assert res["ceiling_vs_single"] == pytest.approx(0.5)
    assert res["heldout_views_in_unseen_cells"] < 0.25 * res["heldout_views"]
    for arm in ("table", "exact", "kmeans71"):
        shares = res["arms"][arm]["shares"]
        assert shares["cluster"] + shares["single"] == pytest.approx(1.0)
        assert sum(res["arms"][arm]["picks_by_column"]) == res["heldout_views"]
        assert len(res["rows"][f"{arm}_cost"]) == res["heldout_views"]
    assert res["arms"]["kmeans71"]["shares"]["single"] == 0.0  # idea 71's arm never abstains
    assert res["reference"]["density"]["k"] == 8
    assert 0.0 <= res["table_exact_agreement"] <= 1.0
    assert res["table_keys"] == 6 * 64 * 3 and 0 < res["table_keys_answered"] <= res["table_keys"]


def test_evaluate_scores_exactly_the_picks_it_reports():
    keys, costs, ids, shells, _ = _fixture()
    test = ids % 5 == 0
    res = Q.evaluate(keys, costs, ids, shells, ~test, test, 2, **PARAMS)
    held = res["rows"]["heldout"]
    assert np.array_equal(held, np.nonzero(test)[0])
    for arm in ("table", "exact", "kmeans71"):
        pick = res["rows"][f"{arm}_pick"]
        assert np.array_equal(res["rows"][f"{arm}_cost"], costs[held, pick])
        assert res["arms"][arm]["vs_single"] == pytest.approx(costs[held, pick].sum() / costs[held, 0].sum())


def test_far_views_abstain_and_pay_the_best_single():
    """Train on one hemisphere only; the held-out views on the far side are outside every cluster's footprint."""
    keys, costs, ids, shells, dirs = _fixture()
    train = dirs[:, 1] < -0.2
    test = dirs[:, 1] > 0.7
    res = Q.evaluate(keys, costs, ids, shells, train, test, 1, **PARAMS)
    table = res["arms"]["table"]
    assert res["arms"]["exact"]["shares"]["single"] == 1.0
    assert res["arms"]["exact"]["vs_single"] == 1.0  # every view abstains: exactly the best single, which `< 1` fails
    assert table["shares"]["single"] > 0.9
    assert table["abstain_share_in_unseen_cells"] > 0.9
    assert res["arms"]["kmeans71"]["shares"]["cluster"] == 1.0


def test_evaluate_falls_back_everywhere_when_the_density_is_not_met():
    keys, costs, ids, shells, _ = _fixture(directions=20)
    test = ids % 5 == 0
    params = dict(PARAMS, min_views=10_000)
    res = Q.evaluate(keys, costs, ids, shells, ~test, test, 1, **params)
    assert not res["density_met"] and res["k"] is None and res["density"] is None and res["hamerly"] is None
    assert res["arms"]["table"]["vs_single"] == 1.0 and res["arms"]["table"]["shares"]["single"] == 1.0
    assert res["table_keys_answered"] == 0 and res["model"]["centres"] is None


def test_evaluate_refuses_bad_inputs():
    keys, costs, ids, shells, _ = _fixture(directions=20)
    test = ids % 5 == 0
    with pytest.raises(ValueError):
        Q.evaluate(keys, costs, ids, shells, test, test, 1, **PARAMS)
    bad = costs.copy()
    bad[0, 1] = np.inf
    with pytest.raises(ValueError):
        Q.evaluate(keys, bad, ids, shells, ~test, test, 1, **PARAMS)
    with pytest.raises(ValueError):
        Q.evaluate(keys, costs, ids, shells, np.zeros(len(keys), bool), test, 1, **PARAMS)


# -- gate rows (owner proposal accepted, item 64) and the original gate reading -------------------

def test_original_row_is_the_worst_seed_and_nan_fails():
    row = Q.original_row("bunny", [{"ratio": 0.90, "ci_high": 0.95}, {"ratio": 0.93, "ci_high": 0.94}])
    assert row == {"unit": "bunny", "ratio_vs_best_single": 0.93, "ratio_vs_best_single_ci_upper": 0.95}
    assert F.original_passes(row)
    nan_row = Q.original_row("bunny", [{"ratio": 0.90, "ci_high": 0.95}, {"ratio": float("nan"), "ci_high": 0.94}])
    assert math.isnan(nan_row["ratio_vs_best_single"]) and not F.original_passes(nan_row)
    assert math.isnan(Q.worst_of([]))


def test_original_gate_reading_is_idea_71s_and_fails_a_ratio_of_exactly_one():
    """Idea 71's criteria (< 1 and CI upper < 1 on cap_holdout), reported only: a perfect abstain gives exactly 1."""
    assert not F.original_passes(Q.original_row("m", [{"ratio": 1.0, "ci_high": 1.0}] * 3))
    assert F.original_passes(Q.original_row("m", [{"ratio": 0.97, "ci_high": 0.99}] * 3))
    assert not F.original_passes(Q.original_row("m", [{"ratio": 0.97, "ci_high": 1.0}] * 3))
    swap = json.loads((PLAYGROUND / "71_structure_kmeans_swap" / "configs" / "swap.json").read_text(encoding="utf-8"))
    assert F.BOUND == swap["gate_bound"] == 1.0 and F.GATED == swap["gated_split"] == "cap_holdout"
    assert F.ORIGINAL_GATE == CFG["original_gate"]["text"] and "cap_holdout" in F.ORIGINAL_GATE


def test_gate_reading_limits_with_and_without_headroom():
    seen_win = {"ratio": 0.95, "ci_high": 0.97}
    abstained = {"ratio": 1.0, "ci_high": 1.0}
    win = Q.gate_reading("m", seen_win, abstained, False)
    assert win["passes"] and (win["seen_ok"], win["seen_ci_ok"], win["unseen_ok"]) == (True, True, True)
    assert F.GATE_SPEC.unit_passes(win)
    harm = Q.gate_reading("m", seen_win, {"ratio": 1.01, "ci_high": 1.02}, False)  # harm on unseen
    assert not harm["passes"] and not harm["unseen_ok"] and not F.GATE_SPEC.unit_passes(harm)
    ci = Q.gate_reading("m", {"ratio": 0.99, "ci_high": 1.0}, abstained, False)  # CI touches 1
    assert ci["seen_ok"] and not ci["seen_ci_ok"] and not F.GATE_SPEC.unit_passes(ci)
    no_win = Q.gate_reading("m", abstained, abstained, False)  # headroom, but no win
    assert not no_win["seen_ok"] and not F.GATE_SPEC.unit_passes(no_win)
    flat = Q.gate_reading("m", abstained, abstained, True)
    assert flat["passes"] and flat["rule"].startswith("do no harm") and flat["seen_ci_ok"]
    assert F.GATE_SPEC.unit_passes(flat)   # no headroom: 1.0 on both is a pass, no CI asked
    assert not F.GATE_SPEC.unit_passes(Q.gate_reading("m", {"ratio": 1.001, "ci_high": 1.0}, abstained, True))
    assert not F.GATE_SPEC.unit_passes(Q.gate_reading("m", abstained, {"ratio": 1.001, "ci_high": 1.0}, True))


def test_gate_reading_nan_fails():
    abstained = {"ratio": 1.0, "ci_high": 1.0}
    nan = float("nan")
    for seen, unseen, flat in (({"ratio": nan, "ci_high": 1.0}, abstained, True),
                               ({"ratio": nan, "ci_high": 0.9}, abstained, False),
                               ({"ratio": 0.9, "ci_high": nan}, abstained, False),
                               ({"ratio": 0.9, "ci_high": 0.95}, {"ratio": nan, "ci_high": nan}, False),
                               (abstained, {"ratio": nan, "ci_high": nan}, True)):
        row = Q.gate_reading("m", seen, unseen, flat)
        assert not row["passes"] and not F.GATE_SPEC.unit_passes(row)
    for key in ("seen_ok", "seen_ci_ok", "unseen_ok"):   # a row without a metric never passes
        row = Q.gate_reading("m", {"ratio": 0.9, "ci_high": 0.95}, abstained, False)
        del row[key]
        assert not F.GATE_SPEC.unit_passes(row)


def test_gate_spec_agrees_with_the_reading_and_needs_every_mesh():
    abstained = {"ratio": 1.0, "ci_high": 1.0}
    wins = [Q.gate_reading(m, {"ratio": 0.97, "ci_high": 0.99}, abstained, False) for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(wins, expected=len(F.MESHES)).verdict == "PASS"
    assert F.GATE_SPEC.evaluate(wins[:2], expected=len(F.MESHES)).verdict == "FAIL"  # a missing mesh never passes
    ties = [Q.gate_reading(m, abstained, abstained, False) for m in F.MESHES]
    result = F.GATE_SPEC.evaluate(ties, expected=len(F.MESHES))
    assert result.verdict == "FAIL" and result.passed == 0   # headroom and no win
    flat = [Q.gate_reading(m, abstained, abstained, True) for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(flat, expected=len(F.MESHES)).verdict == "PASS"
    for row in wins + ties + flat:
        assert F.GATE_SPEC.unit_passes(row) == row["passes"]


def _cell(ratio: float, high: float):
    return {"arms": {"table": {"vs_single": ratio}}, "ci": {"table": {"low": ratio, "high": high}}}


def test_flow_gate_rows_and_original_rows():
    cells = {m: {"interleaved": {str(s): _cell(0.95 + 0.01 * i, 0.98) for i, s in enumerate(F.SEEDS)},
                 "cap_holdout": {str(s): _cell(1.0, 1.0) for s in F.SEEDS}} for m in F.MESHES}
    cells["bunny"]["cap_holdout"]["2"] = _cell(None, None)  # a NaN written as null
    original = F.original_rows(cells)
    assert [r["unit"] for r in original] == list(F.MESHES)
    assert math.isnan(original[0]["ratio_vs_best_single"]) and original[1]["ratio_vs_best_single"] == 1.0
    assert not any(F.original_passes(r) for r in original)   # idea 71's strict < 1 on the cap
    headroom = {m: {"interleaved": {"train": {"no_headroom": m == "dragon_res3"}}} for m in F.MESHES}
    rows = F.gate_rows(cells, headroom)
    by_mesh = {r["unit"]: r for r in rows}
    assert [r["unit"] for r in rows] == list(F.MESHES)
    assert not F.GATE_SPEC.unit_passes(by_mesh["bunny"])            # an unmeasured seed never passes
    assert F.GATE_SPEC.unit_passes(by_mesh["dragon_res4"]) and by_mesh["dragon_res4"]["seen_ratio"] == pytest.approx(0.97)
    assert F.GATE_SPEC.unit_passes(by_mesh["dragon_res3"]) and by_mesh["dragon_res3"]["no_headroom"]
    result = F.GATE_SPEC.evaluate(rows, expected=len(F.MESHES))
    assert result.verdict == "FAIL" and result.passed == 2


def test_gate_rows_no_headroom_mesh_passes_when_it_does_no_harm():
    cells = {m: {"interleaved": {str(s): _cell(1.0, 1.0) for s in F.SEEDS},
                 "cap_holdout": {str(s): _cell(1.0, 1.0) for s in F.SEEDS}} for m in F.MESHES}
    headroom = {m: {"interleaved": {"train": {"no_headroom": True}}} for m in F.MESHES}
    assert F.GATE_SPEC.evaluate(F.gate_rows(cells, headroom), expected=len(F.MESHES)).verdict == "PASS"


# -- the flow's wiring --------------------------------------------------------------------------

def test_gate_is_the_accepted_proposal_and_the_rest_is_idea_71s():
    assert F.GATE == CFG["gate"] and F.GATE != CFG["original_gate"]["text"]
    assert "item 64" in CFG["gate_status"] and "owner proposal accepted" in CFG["gate_status"]
    assert "item 64" in F.DECLARED and "gate_proposal" not in CFG
    for phrase in ("interleaved", "cap_holdout", "< 1", "<= 1.0", "0.5 %", "no headroom", "worst of 3 k-means seeds"):
        assert phrase in F.GATE, phrase
    assert F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.unit == "mesh" and F.GATE_SPEC.min_units == 3
    assert [(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria] == [
        ("seen_ok", ">=", 1.0), ("seen_ci_ok", ">=", 1.0), ("unseen_ok", ">=", 1.0)]
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert not gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE)
    assert F.RULE["seen_split"] == "interleaved"
    assert F.RULE["unseen_split"] == "cap_holdout" and F.RULE["harm_bound"] == 1.0 and CFG["min_headroom"] == 0.005
    swap = json.loads((PLAYGROUND / "71_structure_kmeans_swap" / "configs" / "swap.json").read_text(encoding="utf-8"))
    for key in ("meshes", "splits", "gated_split", "seeds", "entrants", "default_column", "gate_bound", "kmeans_iters",
                "bootstrap_resamples", "bootstrap_seed", "ci_level", "datasets", "upstream", "directions_per_shell"):
        assert CFG[key] == swap[key], key
    assert CFG["k_reference"] == swap["k_clusters"]
    # The original gate is idea 71's sentence with "k-means-pick" reworded to "table-pick".
    host = (PLAYGROUND / "71_structure_kmeans_swap" / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    for piece in ("taking the worst of 3 k-means seeds", "pooled k-means-pick cost / pooled best-single-structure cost"):
        assert piece in host and piece.replace("k-means-pick", "table-pick") in CFG["original_gate"]["text"]
    plan = IDEA.parents[1] / ".ignore" / "implementation" / "plan_structure_kmeans_density.md"
    for path in (IDEA / "README.md", plan):
        text = path.read_text(encoding="utf-8")
        assert "gate: owner proposal accepted, item 64" in text, path.name
        assert "owner to confirm" not in text and "not in force" not in text, path.name


def test_config_pins_are_empty_and_well_formed():
    assert CFG["pins"] and all(v == "" or (len(v) == 64 and set(v) <= set("0123456789abcdef")) for v in CFG["pins"].values())  # filled by the main session 2026-11-16
    if all(v == "" for v in CFG["pins"].values()):  # before the main session fills them (2026-11-16)
        assert F.pin_errors(CFG["pins"], lambda key: None) == []
    for key in CFG["pins"]:
        if key != "tool_sha256":
            assert (F.fc.REPO / key).is_file(), key
    good = "a" * 64
    assert F.pin_errors({"x": good}, lambda key: good) == []
    assert "pinned" in F.pin_errors({"x": good}, lambda key: "b" * 64)[0]
    assert "missing" in F.pin_errors({"x": good}, lambda key: None)[0]
    assert "not a 64-character" in F.pin_errors({"x": "ABC"}, lambda key: None)[0]


def test_pipeline_stages_and_params():
    assert [s.name for s in F.PIPE.stages] == ["inputs", "headroom", "density", "score", "timing", "summary"]
    assert F.COLUMNS[0] == "default-sah" and len(F.COLUMNS) == 8
    assert sorted(CFG["k_candidates"]) == [4, 8, 16, 32, 64, 128]
    assert CFG["min_views_per_cluster"] == 48 and CFG["abstain_factor"] > 0


def test_timing_command_is_built_from_idea_141s_contract(tmp_path):
    arms = F.timing_arms(True)
    assert [name for name, _ in arms] == ["table", "single", "centre_loop"] and arms[2][1] == "knn:1"
    assert [name for name, _ in F.timing_arms(False)] == ["table", "single"]
    knn = D.write_knn_files(tmp_path / "c", np.zeros((3, 4)), np.array([0, 1, 2]))
    cmd = D.timing_command(tmp_path / "tool.exe", poses=tmp_path / "p.f32", rows=7, arms=arms, out_prefix=tmp_path / "out",
                           knn=knn, table=tmp_path / "t.bin", fallback=2, repeats=3)
    text = " ".join(cmd)
    for part in ("--arm table=table", "--arm single=single", "--arm centre_loop=knn:1", "--knn-rows 3", "--fallback 2",
                 "--rows 7", "--repeats 3", "--dump-answers"):
        assert part in text
    with pytest.raises(ValueError):
        D.timing_command(tmp_path / "tool.exe", poses=tmp_path / "p.f32", rows=7, arms=arms, out_prefix=tmp_path / "out",
                         table=tmp_path / "t.bin", fallback=2)  # a centre loop without its centres


def test_table_answers_match_the_float32_pose_file(tmp_path):
    """The parity the timing stage checks: the lookup on the tool's float32 poses, widened to double."""
    keys, costs, ids, shells, _ = _fixture()
    test = ids % 5 == 0
    res = Q.evaluate(keys, costs, ids, shells, ~test, test, 1, **PARAMS)
    held = res["rows"]["heldout"]
    path = tmp_path / "poses.f32"
    assert D.write_poses_f32(path, keys[held, :3], keys[held, 3]) == len(held)
    answers, _ = D.lookup(res["model"]["table"], *D.poses_from_f32(path), res["single_column"])
    assert (answers != res["rows"]["table_pick"]).mean() < 0.05  # float32 rounding moves at most a few edge views


def test_counted_ratio_adds_the_decision_time():
    cost, base = np.array([10.0, 10.0]), np.array([20.0, 20.0])
    price = np.array([1e-3, 2e-3])  # ms per unit of columns 0 and 1
    free = D.counted_ratio(cost, np.array([1, 1]), base, 0, price, 0.0)
    assert free["walk_ratio"] == pytest.approx(1.0) and free["counted_ratio"] == pytest.approx(1.0)
    slow = D.counted_ratio(cost, np.array([1, 1]), base, 0, price, 2000.0)
    assert slow["counted_ratio"] == pytest.approx(1.1) and slow["decision_share"] == pytest.approx(2000.0 / 22000.0)


def test_jsonable_and_fmt():
    out = F.jsonable({"a": np.float64("nan"), "b": np.int64(3), "c": np.array([1.0, np.inf]), "d": np.bool_(True), "e": None})
    assert out == {"a": None, "b": 3, "c": [1.0, None], "d": True, "e": None}
    json.dumps(out, allow_nan=False)
    assert F.fmt(None) == "n/a" and F.fmt(float("nan")) == "n/a" and F.fmt(0.5, 2) == "0.50"
    assert math.isnan(F.nan(None)) and F.nan(2) == 2.0


def test_summary_renders_with_untimed_meshes():
    def unit(ratio):
        arm = {"vs_single": ratio, "vs_sah": 1.0, "shares": {"cluster": 0.4, "single": 0.6},
               "abstain_share_in_unseen_cells": None, "abstain_share_in_seen_cells": 0.6}
        return {"arms": {"table": arm, "exact": arm}, "ci": {"table": {"low": ratio, "high": ratio}},
                "hamerly": None, "ceiling_vs_single": 0.9, "table_exact_agreement": 1.0}
    cells = {m: {sp: {str(s): unit(0.99) for s in F.SEEDS} for sp in F.SPLITS} for m in F.MESHES}
    part = {"ceiling_vs_single": 0.9, "no_headroom": False}
    headroom = {m: {sp: {"best_single": "default-sah", "train": part, "heldout": part} for sp in F.SPLITS} for m in F.MESHES}
    region = {"cells_with_training_views": 80, "cells_total": 96, "train_views_per_cell_min": 1,
              "train_views_per_cell_median": 50.0, "train_views_per_cell_max": 90, "heldout_views": 900,
              "heldout_views_in_cells_without_training": 500}
    seed = {"k": None, "reference": None, "chosen": None}
    density = {m: {sp: {"train_views": 5100, "regions": region, "seeds": {str(s): seed for s in F.SEEDS}}
                   for sp in F.SPLITS} for m in F.MESHES}
    timing = {m: {sp: {"ns_per_view": {"table": 4.0, "single": 1.0}, "counted": None, "float32_pick_differs": 0}
                  for sp in F.SPLITS} for m in F.MESHES}
    rows = F.gate_rows(cells, headroom)
    text = "\n".join(F.summary_lines("quick", cells, headroom, density, timing, rows, F.original_rows(cells), 64))
    assert F.NOT_VERDICT in text and "not timed: no recorded time per unit" in text
    assert "gate: owner proposal accepted, item 64" in text and "Would pass 3/3 meshes" in text
    assert "density not met" in text and "| bunny | 0.99000 | 0.99000 | pass |" in text   # the original reading's row
    assert "| bunny | win on seen directions, do no harm on unseen | 0.99000 | 0.99000 | 0.99000 | pass |" in text


def test_random_draws_only_in_split_functions():
    """Rule 9: this idea's scripts draw no random number themselves (idea 71's split_kmeans_centres does)."""
    for name in ("kmeans_density_core.py", "run_flow.py"):
        text = (IDEA / "scripts" / name).read_text(encoding="utf-8")
        assert not re.search(r"np\.random\.|default_rng|random\.seed|torch\.rand", text), name
