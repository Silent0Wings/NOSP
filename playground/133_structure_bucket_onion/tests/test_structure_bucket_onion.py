"""
Idea 133 (bucket of structures, k-means view buckets, onion envelope): pure tests of the core on small fixtures, of the
gate and its declaration, of the config pins, and of the rule-9 and layout checks of the flow. No tool, no GPU, no
real training, no measured data: these tests run anywhere.

  python -m pytest -q playground/133_structure_bucket_onion/tests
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
PLAN = PLAYGROUND.parent / ".ignore" / "implementation" / "plan_structure_bucket_onion.md"
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(PLAYGROUND / "_shared"))

import structure_bucket_onion_core as Q  # noqa: E402
from gate_spec import spec_consistency_errors  # type: ignore # noqa: E402
import run_flow as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "bucket_onion.json").read_text(encoding="utf-8"))
SHA = re.compile(r"^[0-9a-f]{64}$")
RUN_FLOW = IDEA / "scripts" / "run_flow.py"
CORE = IDEA / "scripts" / "structure_bucket_onion_core.py"


# -- the gate and its declaration ----------------------------------------------------------

def _plan_gate() -> str:
    lines = PLAN.read_text(encoding="utf-8").splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("> for every mesh category"))
    return lines[start][2:]


def test_gate_is_the_plans_section_2_gate_verbatim():
    assert F.GATE == _plan_gate()
    assert CFG["gate"] == _plan_gate()
    assert F.GATE.endswith("the onion's lookup skip rate.")


def test_gate_is_marked_proposed_in_config_and_flow():
    assert "PROPOSED" in CFG["gate_status"] and "[ambigious]" in CFG["gate_status"]
    assert "[need revision]" in CFG["gate_status"]


def test_gate_spec_quotes_the_gate_and_names_the_units():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []
    assert F.GATE_SPEC.min_units == len(CFG["categories"]) == 4
    assert F.GATE_SPEC.baseline_nested is True


def _rows(median: float, upper: float, groups=None):
    return [{"unit": g, "worst_family_median_ratio": median, "worst_family_ci_upper": upper}
            for g in (groups or CFG["categories"])]


def test_gate_passes_when_every_category_is_below_one_on_both_ends():
    assert F.GATE_SPEC.evaluate(_rows(0.99, 0.999), expected=4).verdict == "PASS"


def test_gate_fails_at_the_bound_because_the_bound_is_strict():
    assert F.GATE_SPEC.evaluate(_rows(1.0, 0.9), expected=4).verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(_rows(0.9, 1.0), expected=4).verdict == "FAIL"


def test_gate_fails_when_a_category_is_missing_or_nan():
    assert F.GATE_SPEC.evaluate(_rows(0.9, 0.95, groups=list(CFG["categories"])[:3]), expected=4).verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(_rows(float("nan"), 0.9), expected=4).verdict == "FAIL"


def test_worst_takes_nan_when_any_value_is_nan():
    assert F._worst([0.5, 0.9]) == 0.9
    assert np.isnan(F._worst([0.5, float("nan")]))


# -- config pins and sources ---------------------------------------------------------------

def test_pins_are_empty_or_64_hex_and_the_tool_pin_too():
    pins = list(CFG["pins"].values()) + [CFG["tool_sha256"]]
    for value in pins:
        assert value == "" or SHA.match(value), value


def test_source_roots_are_named_and_reuse_only_72_and_85_records():
    assert CFG["panel_module"] == "playground/72_baseline_panel/scripts/baseline_panel.py"
    assert CFG["records"]["run"].startswith("playground/_output/85_root_bvh_scene_type/")
    assert CFG["records"]["manifest"] and CFG["records"]["mesh_dir"]
    assert all(isinstance(v, str) and v for v in CFG["pins"])
    assert CFG["panel_tool"] and CFG["structsel"]


def test_families_are_the_seven_countable_members_of_the_panel():
    assert len(CFG["families"]) == 7
    assert len(set(CFG["families"])) == 7
    assert CFG["families"][0] == "default-sah"


def test_categories_cover_idea_85_meshes_in_six_types():
    types = sorted(t for cats in CFG["categories"].values() for t in cats)
    assert types == ["architecture", "clutter", "interior", "lowpoly", "organic", "thin"]
    assert CFG["expected_meshes"] == 48
    assert CFG["min_meshes_per_category"] == 6


def test_seeds_and_gate_numbers_are_fixed():
    assert CFG["seeds"] == [1, 2, 3]
    assert CFG["bootstrap_resamples"] == 10000
    assert CFG["bootstrap_seed"] == 20261109
    assert CFG["ci_level"] == 0.95
    assert CFG["gate_bound"] == 1.0


# -- pose keys and costs ---------------------------------------------------------------------

def _poses(directions: np.ndarray, radii: np.ndarray, target=(0.0, 0.0, 0.0)):
    eye = np.asarray(target) + directions * radii[:, None]
    return {"index": np.arange(len(radii), dtype=np.int64), "eye": eye,
            "target": np.tile(np.asarray(target, float), (len(radii), 1)), "radius": radii}


def test_pose_keys_are_unit_directions_and_log_distance_in_shell_order():
    d = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    poses = _poses(np.vstack([d, d]), np.array([0.4, 0.4, 8.0, 8.0]))
    pk = Q.pose_keys(poses, 2)
    assert np.allclose(np.linalg.norm(pk["dir_keys"], axis=1), 1.0)
    assert np.allclose(pk["keys"][:, 3], np.log([0.4, 0.4, 8.0, 8.0]))
    assert pk["dirs"].tolist() == [0, 1, 0, 1]
    assert pk["shells"].tolist() == [0, 0, 1, 1]


def test_pose_keys_refuse_a_radius_column_that_does_not_match():
    poses = _poses(np.array([[0.0, 0.0, 1.0]]), np.array([2.0]))
    poses["radius"] = np.array([3.0])
    with pytest.raises(ValueError):
        Q.pose_keys(poses, 1)


def test_pose_keys_refuse_a_count_that_is_not_whole_shells():
    poses = _poses(np.array([[0.0, 0.0, 1.0]] * 3), np.array([1.0, 1.0, 1.0]))
    with pytest.raises(ValueError):
        Q.pose_keys(poses, 2)


def test_clean_costs_refuses_missing_or_non_positive_entries():
    assert Q.clean_costs(np.array([[1.0, 2.0]])).shape == (1, 2)
    with pytest.raises(ValueError):
        Q.clean_costs(np.array([[1.0, np.nan]]))
    with pytest.raises(ValueError):
        Q.clean_costs(np.array([[0.0, 1.0]]))


def test_pooled_ratio_is_nan_unless_every_value_is_finite():
    assert Q.pooled_ratio(np.array([1.0, 2.0]), np.array([2.0, 2.0])) == pytest.approx(0.75)
    assert np.isnan(Q.pooled_ratio(np.array([np.inf]), np.array([1.0])))


def test_best_family_is_the_lowest_pooled_column_and_a_tie_keeps_the_lower():
    costs = np.array([[2.0, 1.0, 3.0], [2.0, 3.0, 1.0], [2.0, 1.0, 3.0]])
    assert Q.best_family(costs, np.array([0, 1, 2])) == 1
    assert Q.best_family(np.array([[1.0, 1.0], [1.0, 1.0]]), np.array([0, 1])) == 0


# -- splits, inner split, paths, draws (random only inside split_*) -----------------------------

def test_cap_holds_out_whole_directions_with_y_above_the_threshold_on_every_shell():
    directions = np.array([[0.0, 0.9, 0.4], [0.0, 0.2, 0.9], [0.0, 0.8, -0.5], [1.0, 0.0, 0.0]])
    dirs = np.arange(12) % 4
    dkeys = np.tile(directions, (3, 1))
    train, held, held_dirs = Q.split_held_rows(dirs, dkeys, "cap_holdout", stride=5, cap_threshold=0.7)
    assert held_dirs.tolist() == [0, 2]
    assert set(dirs[held].tolist()) == {0, 2}
    assert len(held) == 6 and len(train) == 6
    assert np.intersect1d(train, held).size == 0


def test_held_rows_interleaved_takes_every_stride_th_view():
    dirs = np.arange(20) % 5  # 5 directions per shell, so view i = shell * 5 + direction and a direction stays in one fold
    dkeys = np.tile(np.eye(3)[[0, 1, 2, 0, 1]], (4, 1))
    train, held, _ = Q.split_held_rows(dirs, dkeys, "interleaved", stride=5, cap_threshold=0.7)
    assert held.tolist() == [0, 5, 10, 15]
    assert len(train) == 16


def test_a_direction_spanning_both_folds_is_refused():
    dirs = np.arange(20) % 4  # interleaved with stride 5 puts direction 0,1,2,3 across folds
    dkeys = np.tile(np.eye(3)[[0, 1, 2, 0]], (5, 1))
    with pytest.raises(ValueError):
        Q.split_held_rows(dirs, dkeys, "interleaved", stride=5, cap_threshold=0.7)


def test_the_cap_protocol_is_the_repository_rule_and_the_config_has_no_seeded_draw():
    assert CFG["cap_threshold"] == 0.7
    assert "cap_directions" not in CFG and "cap_seed" not in CFG


def test_inner_split_is_deterministic_and_leaves_no_overlap():
    dirs = np.arange(16) % 8
    train = np.arange(16)
    fit, val = Q.inner_split(train, dirs)
    assert np.intersect1d(fit, val).size == 0
    assert sorted(np.concatenate([fit, val]).tolist()) == train.tolist()
    fit2, val2 = Q.inner_split(train, dirs)
    assert np.array_equal(val, val2)


def test_split_paths_walk_the_pool_and_do_not_repeat_until_it_is_used_up():
    keys = np.array([[float(i), 0.0, 0.0, 0.0] for i in range(10)])
    pool = np.arange(10)
    paths = Q.split_paths(keys, pool, 2, 10, 5)
    assert paths.shape == (2, 10)
    for row in paths:
        assert sorted(row.tolist()) == list(range(10))
    again = Q.split_paths(keys, pool, 2, 10, 5)
    assert np.array_equal(paths, again)


def test_bootstrap_draws_are_indices_with_the_requested_shape():
    draws = Q.split_bootstrap_draws(7, 50, 3)
    assert draws.shape == (50, 7)
    assert draws.min() >= 0 and draws.max() <= 6
    assert np.array_equal(draws, Q.split_bootstrap_draws(7, 50, 3))


def test_kmeans_starts_are_distinct_training_rows():
    x = np.arange(20, dtype=float).reshape(10, 2)
    c = Q.split_kmeans_centres(x, 4, 1)
    assert c.shape == (4, 2)
    assert len({tuple(r) for r in c}) == 4
    with pytest.raises(ValueError):
        Q.split_kmeans_centres(x, 11, 1)


# -- buckets, k choice ---------------------------------------------------------------------

def _two_group_fixture():
    """Eight training views in two directional groups. Family 1 is cheap on group A, family 2 on group B."""
    dirs_a = np.array([[1.0, 0.0, 0.0], [0.99, 0.1, 0.0], [0.98, 0.0, 0.2], [0.97, 0.1, 0.1]])
    dirs_b = np.array([[0.0, 0.0, 1.0], [0.1, 0.0, 0.99], [0.0, 0.2, 0.98], [0.1, 0.1, 0.97]])
    dirs = np.vstack([dirs_a, dirs_b, dirs_a[:2], dirs_b[:2]])
    keys = np.concatenate([dirs, np.full((len(dirs), 1), np.log(2.0))], axis=1)
    costs = np.zeros((len(dirs), 3))
    costs[:8] = np.array([[3.0, 1.0, 3.0]] * 4 + [[3.0, 3.0, 1.0]] * 4)
    costs[8:] = np.array([[3.0, 1.0, 3.0]] * 2 + [[3.0, 3.0, 1.0]] * 2)
    return keys, costs


def test_two_buckets_pick_the_cheap_family_of_each_group():
    keys, costs = _two_group_fixture()
    rows = np.arange(8)
    b = Q.train_view_buckets(keys, costs, rows, 2, 1, 10)
    assert sorted(b["families"].tolist()) == [1, 2]
    fam, _ = Q.lookup(keys[[0, 4]], b["centres"], b["families"])
    assert fam.tolist() == [1, 2]


def test_choose_k_keeps_the_smaller_k_on_a_tie_and_skips_k_above_the_fit_size():
    keys, costs = _two_group_fixture()
    fit, val = np.arange(6), np.arange(6, 8)
    k, tried = Q.choose_k(keys, costs, fit, val, [1, 2, 99], 1, 10)
    assert 99 not in tried
    assert k in tried and tried[k] == min(tried.values())
    k_one, tried_one = Q.choose_k(keys, costs, fit, val, [1], 1, 10)
    assert k_one == 1


def test_collapsed_means_one_family_across_buckets():
    assert Q.collapsed(np.array([2, 2, 2]))
    assert not Q.collapsed(np.array([2, 1]))


# -- envelopes and the onion switch -----------------------------------------------------------

def test_radial_is_distance_in_direction_and_log_distance_and_sectors_stay_in_range():
    centre = np.array([1.0, 0.0, 0.0, 0.0])
    keys = np.array([[1.0, 0.0, 0.0, 0.3], [0.0, 1.0, 0.0, 0.0], [1.0, 0.0, 0.0, -0.5]])
    r, bins = Q.radial(keys, centre)
    assert r[0] == pytest.approx(0.3)
    assert r[1] == pytest.approx(np.sqrt(2.0))
    assert np.all((bins >= 0) & (bins < Q.BINS))


def _envelope_fixture(invalid_at: float | None):
    """One bucket at (1, 0, 0, 0). Probes move away in direction only (log distance 0), so they share one sector and
    their radius is their direction distance 0, 0.1, 0.2, 0.3. The bucket's family 0 costs 3 on the probe at
    `invalid_at` and 1 elsewhere; family 1 costs 1 everywhere (the best), so family 0 is invalid only there."""
    centre = np.array([1.0, 0.0, 0.0, 0.0])
    offsets = np.array([0.0, 0.1, 0.2, 0.3])
    keys = np.concatenate([np.stack([np.ones(4), offsets, np.zeros(4)], axis=1), np.zeros((4, 1))], axis=1)
    costs = np.ones((4, 2))
    if invalid_at is not None:
        costs[np.isclose(offsets, invalid_at), 0] = 3.0
    return keys, costs, centre, np.arange(4)


def test_envelope_is_the_largest_probe_radius_when_the_family_stays_valid():
    keys, costs, centre, rows = _envelope_fixture(None)
    env = Q.fit_envelopes(keys, costs, centre[None, :], np.array([0]), rows, 0.02)
    _, bins = Q.radial(keys[:1], centre)
    assert env[0, bins[0]] == pytest.approx(0.3)


def test_envelope_stops_at_the_first_invalid_probe_radius():
    keys, costs, centre, rows = _envelope_fixture(0.2)
    env = Q.fit_envelopes(keys, costs, centre[None, :], np.array([0]), rows, 0.02)
    _, bins = Q.radial(keys[:1], centre)
    assert env[0, bins[0]] == pytest.approx(0.2)


def test_onion_keeps_the_bucket_inside_its_envelope_and_looks_up_outside():
    centres = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 5.0]])
    families = np.array([0, 1])
    costs = np.full((4, 2), 1.0)
    rows = np.arange(4)
    keys_seq = np.array([[1.0, 0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.05], [0.0, 0.0, 1.0, 5.0], [0.0, 0.0, 1.0, 5.0]])
    env = np.zeros((2, Q.BINS))
    env[0, :] = 1.0  # bucket 0 is valid everywhere near its centre
    out = Q.run_onion(keys_seq, rows, costs, centres, families, env)
    # frame 0: lookup -> bucket 0; frame 1: inside bucket 0's envelope (hit); frame 2: outside it, lookup -> bucket 1
    # (a swap); frame 3: bucket 1's envelope is 0, and a zero distance is not strictly inside it, so it looks up again
    assert out["families"].tolist() == [0, 0, 1, 1]
    assert out["hits"] == 1
    assert out["lookups"] == 3
    assert out["swaps"] == 1


def test_onion_with_empty_envelopes_is_the_plain_lookup_every_frame():
    centres = np.array([[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 5.0]])
    families = np.array([0, 1])
    costs = np.full((3, 2), 1.0)
    keys_seq = np.array([[1.0, 0.0, 0.0, 0.0], [1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 5.0]])
    on = Q.run_onion(keys_seq, np.arange(3), costs, centres, families, np.zeros((2, Q.BINS)))
    look = Q.run_lookup(keys_seq, np.arange(3), costs, centres, families)
    assert on["hits"] == 0
    assert on["families"].tolist() == look["families"].tolist() == [0, 0, 1]
    assert look["swaps"] == on["swaps"] == 1


# -- gate statistics ----------------------------------------------------------------------------

def test_draw_ratios_pool_the_resampled_directions():
    sel = np.array([2.0, 4.0, 0.0, 0.0])
    fam = np.array([4.0, 4.0, 0.0, 0.0])
    held = np.array([0, 1])
    draws = np.array([[0, 0], [0, 1], [1, 1]])  # positions into held: direction 0 twice, then 0 and 1, then 1 twice
    r = Q.draw_ratios(sel, fam, held, draws)
    assert r.tolist() == pytest.approx([4.0 / 8.0, 6.0 / 8.0, 8.0 / 8.0])


def test_category_median_ci_takes_the_median_over_meshes_and_percentiles_over_draws():
    point, lo, hi = Q.category_median_ci([0.9, 0.5, 0.7], np.array([[0.9] * 4, [0.5] * 4, [0.7] * 4]), 0.95)
    assert point == pytest.approx(0.7)
    assert lo == pytest.approx(0.7) and hi == pytest.approx(0.7)


# -- flow and core: layout and rule 9 ----------------------------------------------------------

def _random_calls(tree: ast.AST):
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


@pytest.mark.parametrize("path", [CORE, RUN_FLOW])
def test_random_draws_live_only_in_split_or_train_functions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for text, fname in _random_calls(tree):
        assert fname is not None and (fname.startswith("split_") or fname.startswith("train_")), \
            f"{path.name}: {text} outside a split_ or train_ function"


def test_run_flow_ends_with_the_entry_point_and_has_no_module_end_alias():
    tree = ast.parse(RUN_FLOW.read_text(encoding="utf-8"))
    last = tree.body[-1]
    assert isinstance(last, ast.If)
    assert ast.unparse(last.test) == "__name__ == '__main__'"


def test_each_stage_creates_its_own_output_folder_before_writing():
    text = RUN_FLOW.read_text(encoding="utf-8")
    for name in ("source", "panel", "buckets", "envelopes", "guard", "score", "summary"):
        start = text.index(f"def {name}_stage()")
        nxt = text.find("\ndef ", start + 1)
        body = text[start: nxt if nxt != -1 else len(text)]
        assert "mkdir(parents=True, exist_ok=True)" in body, name


def test_stage_outputs_are_relative_to_the_run_root_and_read_back_from_it():
    text = RUN_FLOW.read_text(encoding="utf-8")
    assert "_rel(ctx" in text
    assert text.count("ctx.root / ctx.out[") >= 6


def test_the_core_module_name_is_not_used_by_another_idea():
    hits = [p for p in PLAYGROUND.glob("*/scripts/structure_bucket_onion_core.py") if p.parent.parent != IDEA]
    assert hits == []


def test_run_flow_does_not_write_into_other_idea_folders():
    text = RUN_FLOW.read_text(encoding="utf-8")
    assert '"playground/' not in text  # every source path comes from the config
    assert "CFG[\"panel_module\"]" in text and "CFG[\"records\"]" in text
