"""Gate v2 back-test: SYNTHETIC data only. No real output is read or scored here."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import backtest as bt  # noqa: E402

R = 2000  # resamples in tests (the frozen run uses bt.RESAMPLES = 10000)


def make_mesh(name, ratio, n_dirs=60, shells=3, noise=0.01, seeds=("1", "2", "3"), seed=0, oracle=None,
              base_scale=100.0, seed_shift=None):
    rng = np.random.default_rng(seed)
    n = n_dirs * shells
    clusters = np.tile(np.arange(n_dirs), shells)
    base = base_scale * (1.0 + rng.random(n))
    arms, bases = {}, {}
    for i, s in enumerate(seeds):
        r = ratio + (seed_shift[i] if seed_shift else 0.0)
        arms[s] = base * (r + noise * rng.standard_normal(n))
        bases[s] = base
    orc = None if oracle is None else base * oracle
    return bt.MeshData(name, arms, bases, clusters, oracle=orc)


def stats(mesh, key=(1,)):
    return bt.mesh_bootstrap(mesh, R, key)


def exact_mesh(name, ratio, spread, n_dirs=60, shells=3, seeds=("1",)):
    """Pooled ratio exactly `ratio`: directions alternate ratio*(1+spread) / ratio*(1-spread), baseline 1."""
    n = n_dirs * shells
    clusters = np.tile(np.arange(n_dirs), shells)
    sign = np.where(clusters % 2 == 0, 1.0, -1.0)
    base = np.ones(n)
    arm = ratio * (1.0 + spread * sign)
    return bt.MeshData(name, {s: arm.copy() for s in seeds}, {s: base for s in seeds}, clusters)


# --- bootstrap ---------------------------------------------------------------------------------
def test_bootstrap_is_seeded_and_deterministic():
    m = make_mesh("a", 0.99)
    a, b, c = stats(m, (5,)), stats(m, (5,)), stats(m, (6,))
    assert np.array_equal(a.boot_ratio, b.boot_ratio)
    assert not np.array_equal(a.boot_ratio, c.boot_ratio)
    assert a.ci_lower < a.point < a.ci_upper


def test_bootstrap_resamples_whole_directions():
    # two views per direction whose ratios cancel exactly: per direction the pooled ratio is 1.
    n_dirs = 50
    base = np.ones(2 * n_dirs)
    arm = np.concatenate([np.full(n_dirs, 0.5), np.full(n_dirs, 1.5)])
    clustered = bt.MeshData("c", {"-": arm}, {"-": base}, np.tile(np.arange(n_dirs), 2))
    per_view = bt.MeshData("v", {"-": arm}, {"-": base}, np.arange(2 * n_dirs))
    sc, sv = stats(clustered), stats(per_view)
    assert np.ptp(sc.boot_ratio) < 1e-12          # whole directions: zero spread
    assert np.ptp(sv.boot_ratio) > 0.1            # views resampled alone: spread


def test_bootstrap_draws_match_an_independent_reimplementation():
    m = make_mesh("a", 0.98, n_dirs=20, shells=2, seeds=("x",))
    st = bt.mesh_bootstrap(m, 300, (9,), chunk=1000)
    _, inv = np.unique(m.clusters, return_inverse=True)
    L = np.bincount(inv, m.arm["x"]); B = np.bincount(inv, m.baseline["x"])
    idx = bt._rng(9).integers(0, len(L), size=(300, len(L)))
    assert np.allclose(st.boot_ratio, L[idx].sum(1) / B[idx].sum(1))


def test_gate_p_resamples_meshes():
    ms = [stats(make_mesh(f"m{i}", r, noise=0.0), (i,)) for i, r in enumerate((0.9, 1.0, 1.1))]
    for s in ms:
        assert np.ptp(s.boot_ratio) < 1e-12
    p = bt.gate_p(ms, (3,))
    eq = p["variants"]["equal"]
    assert eq["point"] == pytest.approx(1.0)
    assert eq["ci_lower"] < 0.97 and eq["ci_upper"] > 1.03   # spread from the mesh draw alone
    assert p["pass"] is False


def test_seeds_pooled_and_worst_reported():
    m = make_mesh("a", 0.98, noise=0.0, seed_shift=[-0.01, 0.0, 0.03])
    s = stats(m)
    assert s.point == pytest.approx(np.mean([0.97, 0.98, 1.01]), abs=1e-9)  # equal baselines: pooled = mean
    assert s.worst_seed == "3" and s.worst_point == pytest.approx(1.01)
    assert s.seeds_consistent is False and s.seeds_side == "both"


def test_no_seed_marking():
    m = make_mesh("a", 0.98, seeds=(bt.NO_SEED,))
    s = stats(m)
    assert s.has_seeds is False and s.worst_point is None and s.seeds_consistent is None


def test_mean_of_per_view_vs_pooled():
    base = np.array([1.0, 1000.0]); arm = np.array([0.5, 1000.0])   # cheap view gains 50 %, costly view ties
    s = stats(bt.MeshData("a", {"-": arm}, {"-": base}, np.arange(2)))
    assert s.point == pytest.approx(1000.5 / 1001.0)
    assert s.perview_point == pytest.approx(0.75)


# --- weighting -----------------------------------------------------------------------------------
def test_equal_vs_cost_weight():
    small = stats(make_mesh("small", 0.95, noise=0.001, base_scale=1.0), (1,))
    big = stats(make_mesh("big", 1.01, noise=0.001, base_scale=1000.0, seed=1), (2,))
    p = bt.gate_p([small, big], (4,))
    assert p["variants"]["equal"]["point"] == pytest.approx(0.98, abs=2e-3)
    assert p["variants"]["cost"]["point"] > 1.0
    assert p["variants"]["cost"]["point"] == pytest.approx(
        (small.point_num + big.point_num) / (small.point_den + big.point_den))


def test_three_mesh_median_share():
    ms = [stats(make_mesh(f"m{i}", r, noise=0.02, seed=i), (i,)) for i, r in enumerate((0.97, 1.0, 1.03))]
    med = bt.gate_p(ms, (7,))["variants"]["median"]
    assert 0.0 < med["share_below_1"] < 1.0
    assert med["point"] == pytest.approx(np.median([s.point for s in ms]))


# --- loss guard (item 68 + addendum) --------------------------------------------------------------
@pytest.mark.parametrize("point,lower,strict,margin", [
    (1.0015, 0.998, False, False),
    (1.0030, 0.999, False, True),     # margin form trips on the point
    (1.0010, 1.0004, True, True),     # CI lower above 1: both trip
    (0.9900, 0.9800, False, False),
])
def test_guard_forms(point, lower, strict, margin):
    g = bt.guard_check(point, lower)
    assert g["strict_trips"] is strict and g["margin_trips"] is margin


def test_guard_boundary_flag():
    assert bt.guard_check(1.0020164, 0.995)["on_boundary"] is True       # next to 1.002
    assert bt.guard_check(0.99, 0.9997)["on_boundary"] is True           # CI lower next to 1
    assert bt.guard_check(0.99, 0.98)["on_boundary"] is False


def test_guard_blocks_a_pooled_pass():
    good = [stats(make_mesh(f"g{i}", 0.95, noise=0.005, seed=i), (i,)) for i in range(3)]
    bad = stats(make_mesh("bad", 1.004, noise=0.1, seed=5), (9,))       # point above 1.002, CI lower below 1
    assert bad.ci_lower < 1.0 < bad.point - bt.GUARD_MARGIN
    p = bt.gate_p(good + [bad], (1,))
    assert p["variants"]["equal"]["pass_no_guard"] is True
    assert p["guard_margin_trips"] is True and p["pass"] is False
    assert p["pass_strict_guard"] is True                               # the strict form alone would pass


def test_calibration_report():
    obs = {("74", "curved_torus"): {**bt.guard_check(1.0037, 0.999), "point": 1.0037, "ci_lower": 0.999},
           ("76", "curved_torus"): {**bt.guard_check(1.0020164, 0.9990), "point": 1.0020164, "ci_lower": 0.999}}
    rows = {r["idea"]: r for r in bt.check_calibration(obs)}
    assert rows["74"]["status"] == "held"
    assert rows["76"]["status"] == "BROKEN" and rows["76"]["on_boundary"] is True   # raw compare, not tuned
    assert rows["69"]["status"] == "not scored"


def test_aa_margin_and_alt_margin_changes_verdict():
    assert bt.aa_margin([0.0005, 0.0006, 0.0018, None]) == pytest.approx(0.0006)
    good = [make_mesh(f"g{i}", 0.95, noise=0.005, seed=i) for i in range(3)]
    edge = make_mesh("edge", 1.0012, noise=0.02, seed=8)
    idea = bt.IdeaData("x", "x", "c", "b", v1={"verdict": "FAIL"}, groups=[bt.GroupData("g", good + [edge])])
    r = bt.score_idea(idea, resamples=R, alt_margin=0.0006)
    assert r["outcome_p"] == "PASS" and r["outcome_p_alt_margin"] == "FAIL"


# --- gate C (Holm) --------------------------------------------------------------------------------
def test_holm_adjust_known_values():
    assert np.allclose(bt.holm_adjust([0.01, 0.02, 0.03]), [0.03, 0.04, 0.04])
    assert np.allclose(bt.holm_adjust([0.04, 0.001]), [0.04, 0.002])


def test_gate_c_needs_every_mesh_after_correction():
    clear = [stats(make_mesh(f"c{i}", 0.95, noise=0.005, seed=i), (i,)) for i in range(3)]
    assert bt.gate_c(clear)["pass"] is True
    weak = stats(make_mesh("w", 0.999, noise=0.02, seed=5), (5,))
    c = bt.gate_c(clear + [weak])
    assert c["pass"] is False and c["per_mesh"]["w"]["reject_holm"] is False


def test_holm_stricter_than_uncorrected():
    s = [stats(make_mesh("a", 0.95, noise=0.005), (1,)), stats(make_mesh("b", 0.95, noise=0.005, seed=2), (2,))]
    s[1].p_one_sided = 0.02          # passes alone at 0.025, not after Holm (needs 0.0125 at rank 1 or 0.025 at rank 2)
    s[0].p_one_sided = 0.02
    c = bt.gate_c(s)
    assert c["pass_uncorrected"] is True and c["pass"] is False


# --- degenerate rules (f) -------------------------------------------------------------------------
def test_degenerate_nodes_visited():
    m = make_mesh("a", 0.95); m.nodes_visited = {"1": 1.0, "2": 1.07, "3": 1.0}
    assert any("nodes visited" in f for f in bt.mesh_degenerate_flags(stats(m)))


def test_degenerate_same_answer():
    base = np.ones(1000); arm = base.copy(); arm[:5] = 0.5      # gains on 0.5 % of views only
    same = {"-": arm == base}
    s = stats(bt.MeshData("a", {"-": arm}, {"-": base}, np.arange(1000), same_answer=same))
    assert s.same_answer_share == pytest.approx(0.995)
    assert any("same answer" in f for f in bt.mesh_degenerate_flags(s))


def test_degenerate_exact_one_zero_spread():
    base = np.ones(50)
    s = stats(bt.MeshData("a", {"1": base.copy(), "2": base.copy()}, {"1": base, "2": base}, np.arange(50)))
    assert any("exactly 1.0000" in f for f in bt.mesh_degenerate_flags(s))
    s2 = stats(make_mesh("b", 1.0, noise=0.01))
    assert not bt.mesh_degenerate_flags(s2)


def test_group_degenerate_needs_majority():
    def tie(name):
        m = make_mesh(name, 0.98); m.nodes_visited = {"1": 1.0}; return stats(m)
    live = stats(make_mesh("live", 0.98))
    assert bt.group_degenerate([tie("a"), live, stats(make_mesh("l2", 0.98))])[0] is False
    assert bt.group_degenerate([tie("a"), tie("b"), live])[0] is True


def test_combine_outcomes():
    assert bt.combine_outcomes(["PASS", "DEGENERATE"]) == "DEGENERATE"
    assert bt.combine_outcomes(["DEGENERATE", "FAIL"]) == "FAIL"
    assert bt.combine_outcomes(["PASS", "PASS"]) == "PASS"


# --- leave one mesh out (k), seed consistency (n) -------------------------------------------------
def test_leave_one_mesh_out_detects_a_carried_pass():
    # 3 carriers and 3 flat meshes pass (a resample with no carrier is rarer than 2.5 %); dropping a
    # carrier leaves 2 of 5 and the pass no longer holds (a mesh-level resample alone cannot show this).
    ms = [stats(exact_mesh(f"carrier{i}", 0.95, 0.001), (i,)) for i in range(3)] + \
         [stats(exact_mesh(f"flat{i}", 1.0, 0.01), (10 + i,)) for i in range(3)]
    p = bt.gate_p(ms, (1,))
    assert p["pass"] is True
    drops = {d["dropped"]: d["pass"] for d in p["loo"]["drops"]}
    assert drops["carrier0"] is False and p["loo"]["pass_every_drop"] is False


def test_seed_consistency():
    assert bt.seed_consistency([1.0030, 1.0035, 1.0037]) == (True, "above")
    assert bt.seed_consistency([0.99, 0.98]) == (True, "below")
    assert bt.seed_consistency([0.99, 1.01]) == (False, "both")
    assert bt.seed_consistency([0.99]) == (None, None)


# --- bucket rubric (g) ----------------------------------------------------------------------------
def U(**kw):
    return bt.UnitEvidence(**{"name": "u", **kw})


def test_bucket_each_label():
    assert bt.assign_bucket([U(value=0.97, ci_upper=0.98)])["bucket"] == "pass"
    near = U(value=0.99876, ci_lower=0.997, ci_upper=1.00057, seed_values=[1.00167, 0.99844, 0.99617])
    assert bt.assign_bucket([near])["bucket"] == "near miss"
    loss = U(value=1.01287, ci_lower=1.011, ci_upper=1.0147)
    assert bt.assign_bucket([loss])["bucket"] == "real loss"
    consistent = U(value=1.0037, ci_lower=0.999, ci_upper=1.008, seed_values=[1.0030, 1.0035, 1.0037])
    assert bt.assign_bucket([consistent])["bucket"] == "real loss"      # rule (n): consistent small loss
    ceiling = U(value=0.9973, threshold=0.97, op="<=", ci_upper=0.998, oracle_ratio=0.9965)
    assert bt.assign_bucket([ceiling])["bucket"] == "ceiling-limited"
    seedvar = U(value=0.389, threshold=0.514, op=">", seed_values=[0.389, 0.785, 0.637, 0.809, 0.848, 0.70, 0.676, 0.70])
    assert bt.assign_bucket([seedvar])["bucket"] == "seed variance"
    tie = U(value=1.0, ci_lower=1.0, ci_upper=1.0, nodes_visited=1.0)
    assert bt.assign_bucket([tie, tie, U(value=1.01, ci_lower=1.005)])["bucket"] == "structural tie"
    mixed = bt.assign_bucket([loss, near])
    assert mixed["bucket"] == "mixed" and "loss" in mixed["reason"] and "near" in mixed["reason"]
    assert bt.assign_bucket([U(value=0.98, ci_upper=0.99)], outcome="DEGENERATE")["bucket"] == "degenerate"


def test_bucket_records_evidence_fields():
    b = bt.assign_bucket([U(value=1.01287, ci_lower=1.011, ci_upper=1.0147, oracle_ratio=0.98)])
    e = b["evidence"][0]
    for k in ("value", "threshold", "ci_lower", "ci_upper", "seed_values", "oracle_ratio", "label", "reason"):
        assert k in e


# --- controls (h), one-sidedness (m) --------------------------------------------------------------
def fake_102_tie_idea():
    """102-like: the learned walk stops at the root on most meshes and equals the distance rule."""
    groups = []
    for t in ("T1", "T2"):
        meshes = []
        for i in range(3):
            base = 1000.0 * (1 + np.random.default_rng(i).random(1000))
            arm = base.copy()
            arm[:5] *= 0.5                        # 0.5 % of views gain: pooled ratio < 1 with CI upper < 1
            meshes.append(bt.MeshData(f"{t}_{i}", {"1": arm}, {"1": base}, np.arange(1000),
                                      same_answer={"1": arm == base}, nodes_visited={"1": 1.0}))
        groups.append(bt.GroupData(t, meshes))
    return bt.IdeaData("102", "fake", "c", "distance", v1={"verdict": "FAIL"}, groups=groups)


def test_fake_102_tie_is_degenerate_and_a_tie_passing_candidate_is_rejected():
    r = bt.score_idea(fake_102_tie_idea(), resamples=R)
    assert r["outcome_p"] == "DEGENERATE" and r["bucket"]["bucket"] == "structural tie"
    # a candidate that ignores the degenerate rules would PASS the middle mesh's tier on ratio alone
    assert r["groups"][0]["gate_p"]["variants"]["equal"]["pass_no_guard"] is True
    outcomes = {"102": "PASS", "46/cap_holdout": "DEGENERATE", "67": "FAIL", "04": bt.PRECHECK, "41": bt.PRECHECK}
    ctl = bt.check_controls(outcomes)
    moves = {"rescues": ["66"], "demotions": ["43"]}
    d = bt.decide_candidate(ctl, moves)
    assert d["candidate_p_accepted"] is False and d["chosen_gate"].startswith("C")
    outcomes["102"] = "DEGENERATE"
    assert bt.decide_candidate(bt.check_controls(outcomes), moves)["candidate_p_accepted"] is True


def test_missing_control_counts_as_broken():
    ctl = bt.check_controls({"102": "FAIL"})
    assert not all(c["holds"] for c in ctl)


def test_one_sided_rescues_only_is_rejected():
    rows = [{"idea": "66", "v1": "FAIL", "p": "PASS"}, {"idea": "56", "v1": "PASS", "p": "PASS"},
            {"idea": "9", "v1": "PASS", "p": "DEGENERATE"}]
    m = bt.count_moves(rows, "p")
    assert m["rescues"] == ["66"] and m["demotions"] == [] and m["to_degenerate"] == ["9"]
    assert m["sidedness"].startswith("one-sided: candidate rejected")
    ok_ctl = [{"target": "t", "holds": True, "got": "FAIL", "allowed": ["FAIL"]}]
    d = bt.decide_candidate(ok_ctl, m)
    assert d["candidate_p_accepted"] is False and "no past PASS demoted" in d["reasons"][0]
    rows.append({"idea": "43", "v1": "PASS", "p": "FAIL"})
    m2 = bt.count_moves(rows, "p")
    assert m2["sidedness"] == "two-sided" and bt.decide_candidate(ok_ctl, m2)["candidate_p_accepted"] is True


def test_demotion_of_a_rule_shaping_idea_is_not_independent():
    rows = [{"idea": "66", "v1": "FAIL", "p": "PASS"}, {"idea": "56", "v1": "PASS", "p": "FAIL"}]
    m = bt.count_moves(rows, "p")
    assert m["demotions"] == ["56"] and m["independent_demotions"] == []
    assert m["sidedness"].startswith("one-sided")
    ok_ctl = [{"target": "t", "holds": True, "got": "FAIL", "allowed": ["FAIL"]}]
    d = bt.decide_candidate(ok_ctl, m)
    assert d["candidate_p_accepted"] is False and "rule-shaping" in d["reasons"][0]


def test_unresolvable_is_not_a_move():
    m = bt.count_moves([{"idea": "43", "v1": "PASS", "p": bt.UNRESOLVABLE}], "p")
    assert m["demotions"] == [] and m["to_unresolvable"] == ["43"]


# --- (q) charged headline, (v) charged < 1 required ----------------------------------------------
def test_charged_ratio_is_the_headline_and_required():
    meshes = []
    for i in range(3):
        m = make_mesh(f"m{i}", 0.99, noise=0.002, seed=i)
        m.selection_cost = {s: 0.03 * m.baseline[s] for s in m.seeds}      # 3 % selection time charged
        meshes.append(m)
    g = bt.score_group(bt.GroupData("tier", meshes, measure="timed", aa_half_width=0.0005), R)
    assert g["charged"] is True and g["charged_ok"] is False
    assert g["gate_p"]["point"] == pytest.approx(1.02, abs=2e-3)               # charged headline
    assert g["beside"]["uncharged_equal_mean"] == pytest.approx(0.99, abs=2e-3)  # uncharged beside
    assert g["outcome_p"] == "FAIL"                                            # clear: half-width << gain


# --- (r) proxy-only PASS -------------------------------------------------------------------------
def test_proxy_only_pass_flag():
    meshes = [make_mesh(f"m{i}", 0.995, noise=0.002, seed=i) for i in range(3)]
    idea = bt.IdeaData("x", "x", "c", "SAH", v1={"verdict": "PASS"}, groups=[bt.GroupData("cap", meshes)],
                       timed_followup="58: 1.024-1.034 charged")
    r = bt.score_idea(idea, resamples=R)
    assert r["outcome_p"] == "PASS"
    assert r["proxy_flags"]["v2_proxy_only_pass"] and r["proxy_flags"]["v1_proxy_only_pass"]
    idea.timed_check = True
    assert not bt.score_idea(idea, resamples=R)["proxy_flags"]["v2_proxy_only_pass"]
    big = bt.IdeaData("y", "y", "c", "SAH", v1={"verdict": "PASS"},
                      groups=[bt.GroupData("cap", [make_mesh(f"b{i}", 0.95, seed=i) for i in range(3)])])
    assert not bt.score_idea(big, resamples=R)["proxy_flags"]["v2_proxy_only_pass"]


# --- (s) power rule, (u) per-measurement margin, (x) 120-like example -------------------------------
def test_power_rule_unresolvable_for_timed_only():
    unres, half = bt.power_unresolvable(1.0129, 0.993, 1.0332)       # the 120 T250k example (x)
    assert unres is True and half == pytest.approx(0.0201)
    assert bt.power_unresolvable(1.03, 1.025, 1.035)[0] is False
    noisy = [exact_mesh(f"n{i}", 1.004, 0.3) for i in range(3)]
    timed = bt.score_group(bt.GroupData("t", noisy, measure="timed", aa_half_width=0.02), R)
    counted = bt.score_group(bt.GroupData("t", noisy, measure="counted"), R)
    assert timed["outcome_p"] == bt.UNRESOLVABLE and counted["outcome_p"] == "FAIL"


def test_x_example_not_clearly_a_loss_under_strict_form():
    g = bt.guard_check(1.0129, 0.993, margin=None)
    assert g["strict_trips"] is False and g["margin_trips"] is False
    assert "strict form only" in g["margin_source"]


def test_timed_margin_is_the_aa_half_width():
    meshes = [make_mesh(f"m{i}", 0.96, noise=0.002, seed=i) for i in range(2)] + \
             [exact_mesh("edge", 1.0012, 0.02, seeds=("1", "2", "3"))]
    timed = bt.score_group(bt.GroupData("t", meshes, measure="timed", aa_half_width=0.0005), R)
    assert timed["gate_p"]["guards"]["edge"]["margin"] == 0.0005 and "A/A" in timed["margin_applied"]
    assert timed["gate_p"]["guards"]["edge"]["margin_trips"] is True        # 1.0012 > 1.0005
    counted = bt.score_group(bt.GroupData("t", meshes), R)
    assert counted["gate_p"]["guards"]["edge"]["margin_trips"] is False      # 1.0012 < 1.002
    assert "counted-cost margin" in counted["margin_applied"]
    none = bt.score_group(bt.GroupData("t", meshes, measure="timed"), R)
    assert none["gate_p"]["guards"]["edge"]["margin"] is None


# --- (w) strongest model-free baseline ------------------------------------------------------------
def test_strongest_model_free_baseline_is_used():
    meshes = []
    for i in range(3):
        m = make_mesh(f"m{i}", 0.80, noise=0.002, seed=i)                     # learned 0.80 x declared
        m.alt_baselines = {"exact early stop": {bt.NO_SEED: 0.82 * m.baseline["1"]}}   # model-free 0.82 x declared
        meshes.append(m)
    g = bt.score_group(bt.GroupData("tier", meshes), R)
    assert g["baseline_used"] == "exact early stop"
    assert g["gate_p"]["point"] == pytest.approx(0.80 / 0.82, abs=3e-3)
    assert g["beside"]["vs_declared_equal_mean"] == pytest.approx(0.80, abs=3e-3)
    for m in meshes:
        m.alt_baselines = {"weak constant": {bt.NO_SEED: 1.1 * m.baseline["1"]}}
    assert bt.score_group(bt.GroupData("tier", meshes), R)["baseline_used"] == "declared"


# --- pre-check ideas (o), headroom section (p) ----------------------------------------------------
def precheck_idea():
    m = make_mesh("bunny", 0.995, noise=0.003, seed_shift=[0.001, 0.005, 0.0])   # ceiling cannot reach 0.99
    return bt.IdeaData("41", "fake41", "c", "M0", threshold=0.99, threshold_op="<=", v1={"verdict": "FAIL"},
                       groups=[bt.GroupData("heldout", [m])], precheck=True)


def test_precheck_idea_is_not_scored_and_is_a_ceiling_control():
    r = bt.score_idea(precheck_idea(), resamples=R)
    assert r["status"] == "stopped at pre-check" and r["outcome_p"] == bt.PRECHECK and r["outcome_c"] == bt.PRECHECK
    assert "groups" in r and r["groups"] == []                 # no gate ratio computed
    assert r["bucket"]["bucket"] == "ceiling-limited"
    s = bt.summarize_run([r], [])
    assert s["moves_p"]["rescues"] == [] and s["moves_p"]["demotions"] == []
    c41 = [c for c in s["controls_p"] if c["target"] == "41"][0]
    assert c41["holds"] is True


def test_headroom_section_with_seeds_and_oracle():
    hs = bt.headroom_section(precheck_idea(), R)
    h = hs[0]
    assert h["recorded"] and h["has_seeds"] and set(h["seed_ratios"]) == {"1", "2", "3"}
    assert h["best_seed"] == "3" and h["ci_lower"] <= h["pooled_ratio"] <= h["ci_upper"]
    m = make_mesh("o", 0.99, oracle=0.97)
    idea = bt.IdeaData("x", "x", "c", "b", groups=[bt.GroupData("g", [m, make_mesh("no", 0.99)])])
    hs2 = bt.headroom_section(idea, R)
    assert hs2[0]["pooled_ratio"] == pytest.approx(0.97) and hs2[0]["has_seeds"] is False
    assert hs2[1]["recorded"] is False


def test_full_score_idea_and_report_render():
    meshes = [make_mesh(f"m{i}", 0.98, noise=0.01, seed=i, oracle=0.96) for i in range(3)]
    idea = bt.IdeaData("x", "x", "claim", "SAH", v1={"verdict": "FAIL", "gate": "g", "detail": "d"},
                       groups=[bt.GroupData("cap", meshes)])
    r = bt.score_idea(idea, resamples=R, alt_margin=0.0006)
    assert r["outcome_p"] == "PASS" and r["outcome_c"] == "PASS" and r["bucket"]["bucket"] == "pass"
    s = bt.summarize_run([r], [0.0006])
    text = bt.render_report([r], s, {"commit": "abc"})
    for needle in ("v1 (recorded)", "CI lower", "on boundary", "leave-one-mesh-out", "headroom", "not independent evidence",
                   "rescues ['x']"):
        assert needle in text


# --- loaders never invent -------------------------------------------------------------------------
def test_loader_no_data_and_unreadable(tmp_path):
    assert bt.load_idea("65", tmp_path).status.startswith("no per-direction data")
    assert bt.load_idea("999", tmp_path).status.startswith("no per-direction data")
    assert bt.load_idea("66", tmp_path).status.startswith("unreadable")


def _write_views(path, ids, sah, pred, opt):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# synthetic", "view_id,family_id,sah_cost_dataset,sah_cost_rebuilt,opt_cost,pred_cost,eta,degenerate,order_mismatch_frac"]
    lines += [f"{v},0,{s},{s},{o},{p},0,0,0" for v, s, p, o in zip(ids, sah, pred, opt)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_views_csv_loader_on_synthetic_files(tmp_path):
    reg = bt.Registry("t1", "t1", "c", "SAH", groups={"cap": ["m"]}, seeds=("1", "2"),
                      arm="s/{mesh}_seed{seed}_views.csv", poses="poses.csv")
    base = tmp_path / "t1" / "full"
    ids = [0, 1, 2, 3]
    for s in ("1", "2"):
        _write_views(base / "s" / f"m_seed{s}_views.csv", ids, [10, 10, 20, 20], [9, 10, 19, 20], [8, 9, 18, 19])
    (base / "s" / "m_seed1.json").write_text(json.dumps({"costRatio": 58 / 60}), encoding="utf-8")
    (base / "verdict.json").write_text(json.dumps({"verdict": "FAIL", "detail": "x"}), encoding="utf-8")
    # views 0/2 share a direction (two shells), 1/3 share another
    poses = ["# p", "index,px,py,pz,tx,ty,tz", "0,1,0,0,0,0,0", "1,0,1,0,0,0,0", "2,2,0,0,0,0,0", "3,0,3,0,0,0,0"]
    (base / "poses.csv").write_text("\n".join(poses) + "\n", encoding="utf-8")
    bt.REGISTRY["t1"] = reg
    try:
        idea = bt.load_idea("t1", tmp_path)
        assert idea.status == "ok"
        m = idea.groups[0].meshes[0]
        assert list(m.clusters) == [0, 1, 0, 1]
        assert m.same_answer["1"].tolist() == [False, True, False, True]
        assert m.oracle.tolist() == [8, 9, 18, 19]
        (base / "s" / "m_seed1.json").write_text(json.dumps({"costRatio": 0.5}), encoding="utf-8")
        assert bt.load_idea("t1", tmp_path).status.startswith("unreadable")   # recorded ratio mismatch
    finally:
        del bt.REGISTRY["t1"]


def test_direction_clusters_tolerance():
    d = np.array([[1, 0, 0], [1, 1e-4, 0], [0, 1, 0], [2, 0, 0]], float)
    assert bt.direction_clusters(d).tolist() == [0, 0, 1, 0]


# --- commit-first rule ----------------------------------------------------------------------------
def test_cli_refuses_without_commit_flag(tmp_path, capsys):
    rc = bt.main(["--ideas", "66", "--out", str(tmp_path / "r.md"), "--output-root", str(tmp_path)],
                 git=lambda repo: pytest.fail("git must not be called"))
    assert rc == 2 and "REFUSED" in capsys.readouterr().err
    assert not (tmp_path / "r.md").exists()


def test_cli_refuses_when_not_committed_cleanly(tmp_path):
    rc = bt.main(["--ideas", "66", "--out", str(tmp_path / "r.md"), "--output-root", str(tmp_path), "--i-have-committed"],
                 git=lambda repo: ("abc123", " M tools/gate_v2/backtest.py"))
    assert rc == 3 and not (tmp_path / "r.md").exists()


def test_cli_dry_run_reads_no_cost(tmp_path):
    rc = bt.main(["--ideas", "66", "65", "--out", str(tmp_path / "d.md"), "--output-root", str(tmp_path), "--dry-run"],
                 git=lambda repo: pytest.fail("git must not be called"))
    text = (tmp_path / "d.md").read_text(encoding="utf-8")
    assert rc == 0 and "MISSING" in text and "nothing scored" in text


def test_cli_runs_when_committed_on_empty_root(tmp_path):
    rc = bt.main(["--ideas", "999", "--out", str(tmp_path / "r.md"), "--output-root", str(tmp_path), "--i-have-committed"],
                 git=lambda repo: ("abc123", ""))
    assert rc == 0
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "abc123" in text and "NOT SCORED" in text
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["commit"] == "abc123"


def test_frozen_constants():
    assert (bt.RESAMPLES, bt.BOOT_SEED, bt.GUARD_MARGIN, bt.DEGEN_NODES, bt.DEGEN_SAME) == (10000, 20261109, 0.002, 2.0, 0.99)
