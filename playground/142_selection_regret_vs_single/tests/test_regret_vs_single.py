"""
Idea 142: small tests, on small fixtures. No full run, no tool, no GPU, no training, no torch. Costs here are test
fixtures and never reach a flow.

  python -m pytest -q playground/142_selection_regret_vs_single/tests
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

import regret_vs_single_core as Q  # noqa: E402
import run_flow as F  # noqa: E402

D = F.D
CFG = json.loads((IDEA / "configs" / "selector.json").read_text(encoding="utf-8"))


def _unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def _ring(n, y=0.0):
    """n unit directions on a ring at height y."""
    a = np.arange(n) * 2.0 * np.pi / n
    r = math.sqrt(1.0 - y * y)
    return np.stack([r * np.cos(a), np.full(n, y), r * np.sin(a)], axis=1)


# -- best single ----------------------------------------------------------------------------

def test_best_single_reads_training_rows_only():
    costs = np.array([[1.0, 2.0], [1.0, 2.0], [9.0, 0.1], [9.0, 0.1], [9.0, 0.1]])
    assert Q.best_single(costs, np.array([0, 1])) == 0
    assert Q.best_single(costs, np.arange(5)) == 1


def test_best_single_skips_an_entrant_not_measured_everywhere_and_ties_keep_the_lower():
    costs = np.array([[0.1, 2.0, 2.0], [np.inf, 2.0, 2.0]])
    assert Q.best_single(costs, np.array([0, 1])) == 1


def test_best_single_refuses_when_nothing_is_measured():
    with pytest.raises(ValueError):
        Q.best_single(np.array([[np.inf, 1.0], [1.0, np.inf]]), np.array([0, 1]))
    with pytest.raises(ValueError):
        Q.best_single(np.ones((2, 2)), np.array([], np.int64))


# -- the abstain rule -----------------------------------------------------------------------

def test_distinct_directions_drops_the_repeats_of_other_shells():
    ring = _ring(8)
    assert len(Q.distinct_directions(np.concatenate([ring, ring, ring]))) == 8


def test_threshold_is_factor_times_the_training_spacing():
    ring = _ring(36)  # 10 degrees apart
    assert Q.abstain_threshold_deg(np.concatenate([ring, ring]), 3.0) == pytest.approx(30.0, abs=1e-6)
    assert Q.abstain_threshold_deg(ring, 1.5) == pytest.approx(15.0, abs=1e-6)


def test_threshold_refuses_bad_inputs():
    with pytest.raises(ValueError):
        Q.abstain_threshold_deg(_ring(36), 0.0)
    with pytest.raises(ValueError):
        Q.abstain_threshold_deg(_ring(1), 3.0)


def test_abstain_mask_is_true_only_far_from_every_training_direction():
    ring = _ring(36)
    views = _unit([[1.0, 0.05, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.0]])  # near the ring, the pole, 45 degrees up
    mask = Q.abstain_mask(views, ring, 30.0)
    assert mask.tolist() == [False, True, True]
    assert Q.nearest_angle_deg(views[1:2], ring)[0] == pytest.approx(90.0)


def test_abstain_reads_no_cost():
    """The rule's signature takes directions only: there is nothing held-out to peek at."""
    import inspect
    assert set(inspect.signature(Q.abstain_mask).parameters) == {"directions", "train_directions", "threshold_deg"}
    assert set(inspect.signature(Q.abstain_threshold_deg).parameters) == {"train_directions", "factor"}


def test_local_single_takes_the_nearest_training_views_of_the_same_shell():
    east, west = _unit([[1.0, 0.0, 0.0]]), _unit([[-1.0, 0.0, 0.0]])
    train_dirs = np.concatenate([east, east, west, west])
    train_shells = np.array([0, 1, 0, 1])
    # East: entrant 0 wins at shell 0 and entrant 1 at shell 1. West: entrant 2 wins at both.
    train_costs = np.array([[1.0, 5.0, 9.0], [5.0, 1.0, 9.0], [9.0, 9.0, 1.0], [9.0, 9.0, 1.0]])
    views = _unit([[1.0, 0.1, 0.0], [1.0, 0.1, 0.0], [-1.0, 0.1, 0.0]])
    picks = Q.local_single(views, np.array([0, 1, 1]), train_dirs, train_shells, train_costs, 1, fallback=7)
    assert picks.tolist() == [0, 1, 2]


def test_local_single_pools_over_the_neighbours_and_falls_back():
    train_dirs = _unit([[1.0, 0.0, 0.0], [1.0, 0.2, 0.0], [-1.0, 0.0, 0.0]])
    train_costs = np.array([[1.0, 4.0], [6.0, 2.0], [0.1, 9.0]])
    view = _unit([[1.0, 0.1, 0.0]])
    # Two nearest pooled: entrant 0 costs 7, entrant 1 costs 6.
    assert Q.local_single(view, np.array([0]), train_dirs, np.zeros(3, int), train_costs, 2, 9).tolist() == [1]
    # A shell with no training view, and a neighbourhood where nothing is measured: the fallback.
    assert Q.local_single(view, np.array([3]), train_dirs, np.zeros(3, int), train_costs, 2, 9).tolist() == [9]
    unmeasured = np.array([[np.inf, 1.0], [1.0, np.inf], [1.0, 1.0]])
    assert Q.local_single(view, np.array([0]), train_dirs, np.zeros(3, int), unmeasured, 2, 9).tolist() == [9]
    with pytest.raises(ValueError):
        Q.local_single(view, np.array([0]), train_dirs, np.zeros(3, int), train_costs, 0, 9)


# -- the policy and its shares --------------------------------------------------------------

def test_policy_picks_and_sources():
    net = np.array([0, 1, 2, 3])
    abstain = np.array([False, True, False, True])
    local = np.array([5, 6, 7, 8])
    picks, sources = Q.policy_picks("network_only", net, abstain, 9, local)
    assert picks.tolist() == [0, 1, 2, 3] and set(sources) == {"network"}
    picks, sources = Q.policy_picks("abstain_best_single", net, abstain, 9, local)
    assert picks.tolist() == [0, 9, 2, 9] and sources.tolist() == ["network", "best_single", "network", "best_single"]
    picks, sources = Q.policy_picks("abstain_local_single", net, abstain, 9, local)
    assert picks.tolist() == [0, 6, 2, 8] and sources.tolist() == ["network", "local_single", "network", "local_single"]
    with pytest.raises(ValueError):
        Q.policy_picks("oracle", net, abstain, 9, local)
    with pytest.raises(ValueError):
        Q.policy_picks("network_only", net, abstain[:2], 9, local)


def test_shares_sum_to_one_and_match_the_shared_helper():
    sources = ["network", "network", "local_single", "best_single"]
    shares = Q.shares(sources)
    assert shares == {"network": 0.5, "local_single": 0.25, "best_single": 0.25}
    assert sum(shares.values()) == pytest.approx(1.0)
    assert D.path_shares(sources, Q.SOURCES) == shares
    assert Q.shares([]) == {name: 0.0 for name in Q.SOURCES}
    with pytest.raises(ValueError):
        Q.shares(["network", "guess"])


# -- scoring --------------------------------------------------------------------------------

def test_score_reports_both_baselines():
    costs = np.array([[1.0, 2.0], [4.0, 2.0]])
    out = Q.score(np.array([0, 1]), costs, single=1, global_best_costs=np.array([1.0, 4.0]))
    assert out["pooled_cost"] == pytest.approx(1.5)
    assert out["ratio_vs_best_single"] == pytest.approx(1.5 / 2.0)
    assert out["ratio_vs_global_best"] == pytest.approx(1.5 / 2.5)
    assert out["oracle_vs_best_single"] == pytest.approx(0.75)
    assert out["best_single_vs_global_best"] == pytest.approx(2.0 / 2.5)
    assert out["picked_away_from_single"] == pytest.approx(0.5)
    assert out["unmeasured_choices"] == 0


def test_score_of_the_constant_policy_is_exactly_one():
    costs = np.array([[1.0, 2.0], [4.0, 2.0], [3.0, 7.0]])
    out = Q.score(np.array([1, 1, 1]), costs, single=1, global_best_costs=costs[:, 0])
    assert out["ratio_vs_best_single"] == 1.0 and out["picked_away_from_single"] == 0.0


def test_an_unmeasured_choice_makes_the_ratio_nan():
    costs = np.array([[np.inf, 2.0], [4.0, 2.0]])
    out = Q.score(np.array([0, 0]), costs, single=1, global_best_costs=np.array([2.0, 2.0]))
    assert out["unmeasured_choices"] == 1 and math.isnan(out["ratio_vs_best_single"])
    assert math.isnan(Q.ratio(1.0, 0.0)) and math.isnan(Q.pooled(np.array([])))


# -- the baked table ------------------------------------------------------------------------

def _baked(per_side=2, shell_logs=(0.0, 1.0)):
    edges = D.band_edges(shell_logs, len(shell_logs))
    dirs, logs = D.key_centres(per_side, edges, shell_logs)
    return edges, dirs, logs


def test_baked_entries_store_no_copy_of_the_best_single():
    entries = Q.baked_entries(np.array([2, 5, 1]), ["network", "best_single", "local_single"])
    assert entries.tolist() == [2, Q.NO_ANSWER, 1] and entries.dtype == np.int32
    assert Q.NO_ANSWER == D.NO_ANSWER
    with pytest.raises(ValueError):
        Q.baked_entries(np.array([-2]), ["network"])
    with pytest.raises(ValueError):
        Q.baked_entries(np.array([1, 2]), ["network"])


def test_baked_table_at_its_centres_equals_the_policy(tmp_path):
    """Build the table from a policy evaluated at every key centre, write it, read it, look the centres up again."""
    edges, dirs, logs = _baked()
    shells = D.band_index(logs, edges)
    net = (np.arange(len(dirs)) % 4).astype(np.int64)             # a fixture "network": any deterministic pick
    abstain = Q.abstain_mask(dirs, _ring(12, 0.0), 40.0)
    assert abstain.any() and not abstain.all()
    picks, sources = Q.policy_picks("abstain_best_single", net, abstain, 3, np.zeros(len(net), np.int64))
    grid = D.GridTable(2, edges, Q.baked_entries(picks, sources))
    path = tmp_path / "t.table"
    D.write_grid_table(path, grid)
    back = D.read_grid_table(path)
    answers, hit = D.lookup(back, dirs, logs, fallback=3)
    assert np.array_equal(answers, picks)
    assert np.array_equal(hit, ~abstain)
    usage = Q.table_usage(back.entries, hit)
    assert usage["keys"] == 6 * 4 * 2 and usage["keys_with_answer"] == int((~abstain).sum())
    assert usage["share_table"] + usage["share_best_single"] == pytest.approx(1.0)
    assert set(shells.tolist()) == {0, 1}


def test_baked_lookup_parity_on_float32_poses(tmp_path):
    """The flow's parity check: the lookup on the float32 poses the tool reads equals the lookup on their doubles."""
    edges, _, _ = _baked(per_side=3, shell_logs=(-1.0, 0.0, 1.0))
    grid = D.GridTable(3, edges, (np.arange(6 * 9 * 3) % 5 - 1).astype(np.int32))
    views = _unit([[0.3, 0.9, -0.2], [-0.7, 0.1, 0.6], [0.2, -0.3, 0.9], [1.0, 0.0, 0.0]])
    logs = np.array([-1.0, 0.0, 1.0, 0.4])
    file = tmp_path / "poses.f32"
    assert D.write_poses_f32(file, views, logs) == 4
    d32, l32 = D.poses_from_f32(file)
    a, _ = D.lookup(grid, d32, l32, 2)
    b, _ = D.lookup(grid, views, logs, 2)
    assert np.array_equal(a, b)
    assert np.all(a >= 0)


def test_local_policy_bakes_an_answer_in_every_key():
    edges, dirs, logs = _baked()
    net = np.ones(len(dirs), np.int64)
    abstain = np.ones(len(dirs), bool)
    picks, sources = Q.policy_picks("abstain_local_single", net, abstain, 3, np.full(len(dirs), 2))
    assert np.all(Q.baked_entries(picks, sources) == 2)


# -- the gate rows and the original-gate reading ---------------------------------------------

def _results(regret_cost, ce_cost, vs_global, vs_single, oracle=0.94):
    unit = {"regret": {"pooled_cost": regret_cost, "ratio_vs_global_best": vs_global, "ratio_vs_best_single": vs_single,
                       "oracle_vs_best_single": oracle},
            "ce": {"pooled_cost": ce_cost, "ratio_vs_global_best": vs_global, "ratio_vs_best_single": vs_single,
                   "oracle_vs_best_single": oracle}}
    return {"interleaved": {"1": unit, "2": unit}, "cap_holdout": {"1": unit, "2": unit}}


BOUNDS = {"interleaved": 0.985, "cap_holdout": 1.0}
ORIGINAL = {"max_ratio_vs_global_best": 0.985, "max_ratio_vs_ce": 1.0}
BOTH = ("interleaved", "cap_holdout")


def _with_cap(res, vs_single):
    """The same results with another shipped-policy / best-single ratio on cap_holdout."""
    res["cap_holdout"] = {s: {a: {**u, "ratio_vs_best_single": vs_single} for a, u in unit.items()}
                          for s, unit in res["cap_holdout"].items()}
    return res


def test_gate_rows_carry_the_split_limit_and_the_excess():
    rows = Q.gate_rows(_with_cap(_results(94.6, 94.5, 0.946, 0.95), 1.0), BOTH, (1, 2), BOUNDS)
    assert [r["unit"] for r in rows] == ["interleaved/1", "interleaved/2", "cap_holdout/1", "cap_holdout/2"]
    assert [r["bound"] for r in rows] == [0.985, 0.985, 1.0, 1.0]
    assert rows[0]["ratio_vs_best_single"] == 0.95
    assert rows[0]["excess_vs_best_single_limit"] == pytest.approx(0.95 - 0.985)
    assert rows[2]["excess_vs_best_single_limit"] == 0.0 and rows[2]["ok"]   # exactly on the limit passes (<=)
    assert rows[0]["regret_vs_ce"] == pytest.approx(94.6 / 94.5)             # reported, not a criterion
    result = F.GATE_SPEC.evaluate(rows, expected=4)
    assert result.verdict == "PASS" and result.passed == 4
    assert [F.GATE_SPEC.unit_passes(r) for r in rows] == [r["ok"] for r in rows]


def test_gate_limits_differ_per_split():
    # 0.99 against the best single: over the interleaved limit (0.985), under the cap_holdout one (1.0).
    rows = Q.gate_rows(_results(1.0, 1.0, 1.0, 0.99), BOTH, (1,), BOUNDS)
    assert [F.GATE_SPEC.unit_passes(r) for r in rows] == [False, True]
    assert F.GATE_SPEC.evaluate(rows, expected=2).verdict == "FAIL"
    lose = Q.gate_rows(_results(1.0, 1.0, 1.0, 1.001), BOTH, (1,), BOUNDS)
    assert not any(F.GATE_SPEC.unit_passes(r) for r in lose)


def test_gate_nan_fails_too_few_units_fail_and_a_missing_limit_raises():
    nan_rows = Q.gate_rows(_results(1.0, 1.0, 1.0, math.nan), BOTH, (1, 2), BOUNDS)
    assert all(math.isnan(r["excess_vs_best_single_limit"]) and not r["ok"] for r in nan_rows)
    assert F.GATE_SPEC.evaluate(nan_rows, expected=4).verdict == "FAIL"
    good = Q.gate_rows(_results(1.0, 1.0, 1.0, 0.9), BOTH, (1, 2), BOUNDS)
    assert F.GATE_SPEC.evaluate(good[:2], expected=4).verdict == "FAIL"  # too few units can never pass
    with pytest.raises(ValueError):
        Q.gate_rows(_results(1.0, 1.0, 1.0, 0.9), ("interleaved",), (1,), {"cap_holdout": 1.0})


def test_gate_does_not_read_regret_vs_ce():
    # Idea 46's own outcome: regret loses to CE by 0.1 %. The owner's gate (item 64) only reports that.
    res = _with_cap(_results(94.6, 94.5, 0.946, 0.95), 1.0)
    rows = Q.gate_rows(res, BOTH, (1, 2), BOUNDS)
    assert F.GATE_SPEC.evaluate(rows, expected=4).verdict == "PASS"
    reading = Q.original_reading(res, BOTH, (1, 2), ORIGINAL)
    assert reading["would_be"] == "FAIL" and reading["passed"] == 0   # the original gate would still fail


def test_original_reading_is_idea_46s_gate_and_decides_nothing():
    reading = Q.original_reading(_results(94.0, 94.5, 0.94, 0.95), BOTH, (1, 2), ORIGINAL)
    assert reading["would_be"] == "PASS" and reading["passed"] == reading["total"] == 4
    assert set(reading["rows"][0]) == {"unit", "ratio_vs_global_best", "ratio_vs_ce", "ok"}
    assert reading["rows"][0]["ratio_vs_ce"] == pytest.approx(94.0 / 94.5)
    # The same rows through idea 46's own GateSpec give the same answer per unit.
    assert [F.H.GATE_SPEC.unit_passes(r) for r in reading["rows"]] == [r["ok"] for r in reading["rows"]]
    lose_ce = Q.original_reading(_results(94.6, 94.5, 0.946, 0.95), BOTH, (1, 2), ORIGINAL)
    assert [F.H.GATE_SPEC.unit_passes(r) for r in lose_ce["rows"]] == [False] * 4 == [r["ok"] for r in lose_ce["rows"]]
    over = Q.original_reading(_results(94.0, 94.5, 0.99, 0.95), BOTH, (1,), ORIGINAL)
    assert over["passed"] == 0
    nan = Q.original_reading(_results(math.nan, 94.5, math.nan, 0.95), BOTH, (1,), ORIGINAL)
    assert nan["would_be"] == "FAIL" and all(math.isnan(r["ratio_vs_ce"]) for r in nan["rows"])
    assert Q.original_reading(_results(1.0, 1.0, 1.0, 1.0), (), (), ORIGINAL)["would_be"] == "FAIL"


# -- the flow's own pieces ------------------------------------------------------------------

def test_gate_is_the_owners_accepted_proposal():
    assert "best single structure of the training views" in F.GATE
    assert "<= 0.985 on interleaved and <= 1.0 on cap_holdout" in F.GATE
    assert (F.GATE_SPEC.quantifier, F.GATE_SPEC.unit, F.GATE_SPEC.min_units) == ("every", "seed x split", 6)
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert [(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria] == [("excess_vs_best_single_limit", "<=", 0.0)]
    assert "best single structure of the training views" in F.GATE_SPEC.baseline
    assert F.GATE_BOUNDS == CFG["gate"]["max_ratio_vs_best_single"] == {"interleaved": 0.985, "cap_holdout": 1.0}
    assert CFG["gate"]["regret_vs_ce"] == "reported"
    for text in (CFG["gate_status"], F.DECLARED, F.GATE_SPEC.notes):
        assert "owner proposal accepted, item 64" in text
    assert "gate_proposal" not in CFG and "gate_max_ratio_vs_ce" not in CFG


def test_original_gate_reading_keeps_idea_46s_text_and_criteria():
    assert F.ORIGINAL_GATE_TEXT == F.H.GATE and F.GATE != F.H.GATE
    limits = {c.metric: (c.op, c.threshold) for c in F.H.GATE_SPEC.criteria}
    assert limits == {"ratio_vs_global_best": ("<=", F.ORIGINAL_GATE["max_ratio_vs_global_best"]),
                      "ratio_vs_ce": ("<=", F.ORIGINAL_GATE["max_ratio_vs_ce"])}
    assert CFG["original_gate"]["max_ratio_vs_global_best"] == F.H.CFG["gate_max_ratio_vs_global_best"] == 0.985
    assert CFG["original_gate"]["max_ratio_vs_ce"] == F.H.CFG["gate_max_ratio_vs_ce"] == 1.0


def test_folds_seeds_and_arms_are_idea_46s():
    assert F.SPLITS == ("interleaved", "cap_holdout") and F.NET_ARMS == ("ce", "regret")
    assert F.PIPE.params.common["seeds"] == [1337, 7, 42] if hasattr(F.PIPE, "params") else True
    assert F.SHIPPED_NET == "regret" and F.SHIPPED in Q.POLICIES


def test_config_pins_are_empty_or_sha256_and_cover_the_borrowed_files():
    pins = CFG["pins"]
    assert all(re.fullmatch(r"(|[0-9a-f]{64})", v) for v in pins.values())
    # (each pin is empty or 64 hex; the main session fills them)
    for needed in ("playground/46_per_view_selection_regret_loss/scripts/selector_core.py",
                   "playground/46_per_view_selection_regret_loss/scripts/train_selector.py",
                   "playground/141_selection_calibrated_fallback/scripts/decision_timing.py", D.TOOL_REL):
        assert needed in pins
    actual = F.pinned_sha256()
    assert set(actual) == set(pins)
    assert all(re.fullmatch(r"[0-9a-f]{64}|absent", v) for v in actual.values())


def test_check_pins_accepts_empty_and_refuses_a_mismatch_or_a_bad_shape():
    actual = {"a": "0" * 64}
    F.check_pins({"a": ""}, actual)
    F.check_pins({"a": "0" * 64}, actual)
    with pytest.raises(F.fc.StepFailed):
        F.check_pins({"a": "1" * 64}, actual)
    with pytest.raises(F.fc.StepFailed):
        F.check_pins({"a": "not-a-hash"}, actual)


def test_check_config():
    F.check_config(CFG, 6)
    with pytest.raises(ValueError):
        F.check_config(CFG, 5)  # one band per shell
    with pytest.raises(ValueError):
        F.check_config({**CFG, "shipped_policy": "oracle"}, 6)
    with pytest.raises(ValueError):
        F.check_config({**CFG, "shipped_net_arm": "ce"}, 6)
    with pytest.raises(ValueError):
        F.check_config({**CFG, "gate": {"max_ratio_vs_best_single": {"interleaved": 0.985}}}, 6)


def test_batched_choices_is_one_call_and_refuses_bad_logits():
    calls = []

    def selector(x):
        calls.append(x.shape)
        return np.stack([x[:, 0], -x[:, 0], np.zeros(len(x)), np.zeros(len(x))], axis=1)

    x = np.array([[1.0, 0, 0, 0], [-1.0, 0, 0, 0], [2.0, 0, 0, 0]], np.float32)
    assert F.batched_choices(selector, x, 4).tolist() == [0, 1, 0]
    assert calls == [(3, 4)]
    with pytest.raises(ValueError):
        F.batched_choices(lambda v: np.zeros((len(v), 3)), x, 4)
    with pytest.raises(ValueError):
        F.batched_choices(lambda v: np.full((len(v), 4), np.nan), x, 4)


def test_timing_arms_and_command(tmp_path):
    arms = F.timing_arms((1, 4, 8))
    assert [n for n, _ in arms] == ["net_t1", "net_t4", "net_t8", "netbatch_t1", "netbatch_t4", "netbatch_t8", "table", "single"]
    assert dict(arms)["net_t4"] == "net:4" and dict(arms)["netbatch_t8"] == "netbatch:8"
    cmd = D.timing_command(tmp_path / "tool.exe", poses=tmp_path / "p.f32", rows=10, arms=arms, out_prefix=tmp_path / "o",
                           onnx=tmp_path / "m.onnx", out_dim=4, table=tmp_path / "t.table", fallback=2, repeats=3)
    assert cmd.count("--arm") == 8 and "netbatch_t1=netbatch:1" in cmd
    assert cmd[cmd.index("--fallback") + 1] == "2" and cmd[cmd.index("--out-dim") + 1] == "4"
    assert cmd[cmd.index("--in-name") + 1] == F.C.INPUT_NAME and cmd[cmd.index("--out-name") + 1] == F.C.OUTPUT_NAME
    assert "--dump-answers" in cmd
    with pytest.raises(ValueError):  # a net arm without its model
        D.timing_command(tmp_path / "tool.exe", poses=tmp_path / "p.f32", rows=10, arms=arms, out_prefix=tmp_path / "o",
                         table=tmp_path / "t.table", fallback=2)


def _summary(net=(900.0, 700.0, 800.0), batch=(60.0, 30.0, 40.0), table=4.0, single=1.0):
    out = {f"net_t{t}": {"median_ns_per_view": v} for t, v in zip((1, 4, 8), net)}
    out.update({f"netbatch_t{t}": {"median_ns_per_view": v} for t, v in zip((1, 4, 8), batch)})
    out.update({"table": {"median_ns_per_view": table}, "single": {"median_ns_per_view": single}})
    return out


def test_counted_lines_pick_threads_by_measurement_and_add_the_decision_time():
    scored = {"policy_cost": np.array([90.0, 90.0]), "policy_picks": np.array([0, 0]),
              "baked_cost": np.array([95.0, 95.0]), "baked_picks": np.array([0, 1]),
              "single_cost": np.array([100.0, 100.0]), "single": np.int64(1)}
    prices = np.array([1e-5, 1e-5])  # ms per unit: 100 units = 1000 ns
    out = F.counted_lines(scored, _summary(), (1, 4, 8), prices)
    assert out["picked"] == {"network_per_view": "net_t4", "network_batched": "netbatch_t4"}
    per_view = out["paths"]["network_per_view"]
    assert per_view["walk_ratio"] == pytest.approx(0.9)
    assert per_view["counted_ratio"] == pytest.approx((900.0 + 700.0) / 1000.0)   # the saving is lost to inference
    assert out["paths"]["network_batched"]["counted_ratio"] == pytest.approx(0.93)
    baked = out["paths"]["baked_table"]
    assert baked["arm"] == "table" and baked["counted_ratio"] == pytest.approx((950.0 + 4.0) / 1000.0)
    assert 0.0 < baked["decision_share"] < 0.01
    assert out["single_ns_per_view"] == 1.0


def test_counted_lines_without_prices_report_the_decision_time_only():
    scored = {"policy_cost": np.ones(2), "policy_picks": np.zeros(2, int), "baked_cost": np.ones(2),
              "baked_picks": np.zeros(2, int), "single_cost": np.ones(2), "single": np.int64(0)}
    out = F.counted_lines(scored, _summary(), (1, 4, 8), None)
    assert out["paths"]["baked_table"] == {"arm": "table", "decision_ns_per_view": 4.0}
    assert "counted_ratio" not in out["paths"]["network_per_view"]
    with pytest.raises(ValueError):  # a thread count the tool did not time
        F.counted_lines(scored, {k: v for k, v in _summary().items() if k != "net_t8"}, (1, 4, 8), None)


def test_run_policy_on_a_fold_context():
    """The flow's glue on a fixture fold: a ring of training directions, one view on it and one at the pole."""
    ring = _ring(36)
    fold = {"single": 1, "threshold_deg": Q.abstain_threshold_deg(ring, 3.0), "train_directions": ring,
            "train_shells": np.zeros(36, np.int64), "train_costs": np.tile([[3.0, 2.0, 1.0]], (36, 1))}
    views = _unit([[1.0, 0.02, 0.0], [0.0, 1.0, 0.0]])
    net = np.array([0, 0])
    shells = np.zeros(2, np.int64)
    assert F.run_policy("network_only", net, views, shells, fold)[0].tolist() == [0, 0]
    picks, sources = F.run_policy("abstain_best_single", net, views, shells, fold)
    assert picks.tolist() == [0, 1] and sources.tolist() == ["network", "best_single"]
    picks, sources = F.run_policy("abstain_local_single", net, views, shells, fold)
    assert picks.tolist() == [0, 2] and sources.tolist() == ["network", "local_single"]


def test_flow_declares_its_stages_in_order_and_the_readme_carries_the_dated_line():
    names = [s.name for s in F.PIPE.stages]
    assert names == ["poses", "select", "precheck", "train", "score", "bake", "timing", "summary"]
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    assert "2026-11-16" in readme and "owner request" in readme
    assert "gate: owner proposal accepted, item 64" in readme and F.GATE in readme and F.ORIGINAL_GATE_TEXT in readme
    plan = (F.fc.REPO / ".ignore" / "implementation" / "plan_selection_regret_vs_single.md").read_text(encoding="utf-8")
    assert "2026-11-16" in plan and F.GATE in plan and "gate: owner proposal accepted, item 64" in plan


def test_random_draws_only_in_split_functions():
    """Rule 9: this idea draws no random number at all."""
    for name in ("regret_vs_single_core.py", "run_flow.py"):
        text = (IDEA / "scripts" / name).read_text(encoding="utf-8")
        assert "np.random" not in text and "default_rng" not in text and "import random" not in text


def test_distinct_directions_merges_float_noise_copies_and_threshold_is_positive():
    rng = np.random.default_rng(0)
    base = rng.normal(size=(50, 3))
    base /= np.linalg.norm(base, axis=1, keepdims=True)
    copies = [base + rng.normal(scale=1e-8, size=base.shape) for _ in range(6)]  # one direction at 6 shells
    d = np.concatenate([c / np.linalg.norm(c, axis=1, keepdims=True) for c in copies])
    assert len(Q.distinct_directions(d)) == 50
    assert Q.abstain_threshold_deg(d, 3.0) > 1.0  # the 2026-11-17 bug gave 0.00 deg
