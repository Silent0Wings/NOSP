"""Idea 165: the standard gate's arithmetic on synthetic arrays (arithmetic checks only; no measurement here)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import gate_math as G  # noqa: E402


def arrays(ratio, seeds=3, meshes=3, views=12, spread=0.0, seed=0):
    """Base frame times 1.0 per view; onion = ratio (seed-dependent by +spread for seed 0 only)."""
    rng = np.random.default_rng(seed)
    base = np.ones((seeds, meshes, views)) * (1.0 + 0.01 * rng.random((seeds, meshes, views)))
    onion = base * ratio
    onion[0] = onion[0] * (1.0 + spread)
    return onion, base


def test_pooled_ratio_is_sum_ratio():
    o = np.array([[1.0, 2.0, 3.0]])
    b = np.array([[2.0, 2.0, 2.0]])
    assert G.pooled_ratio(o, b)[0] == 6.0 / 6.0
    assert G.pooled_ratio(o, b, np.array([0, 2]))[0] == 4.0 / 4.0


def test_worst_seed_is_the_largest_ratio():
    onion, base = arrays(0.9, spread=0.2)  # seed 0 is the worst (ratio 1.08)
    seeds = G.worst_seed_choice(onion, base)
    assert np.all(seeds == 0)


def test_tier_passes_when_clearly_below_both_baselines():
    onion, base = arrays(0.8)
    res = G.gate_tier(onion, base)
    assert res["median"] < 1 and res["ci"]["hi"] < 1 and res["passed"]


def test_tier_fails_when_median_is_above_one():
    onion, base = arrays(1.05)
    res = G.gate_tier(onion, base)
    assert res["median"] > 1 and not res["passed"]


def test_bootstrap_interval_is_narrow_for_constant_ratio():
    onion, base = arrays(0.8)
    t = G.tier_ratio(onion, base)
    ci = G.bootstrap_upper(t["o"], t["b"], n=500)
    assert ci["lo"] <= 0.8 <= ci["hi"] and ci["half_width"] < 0.01


def test_aa_control_incomplete_when_off_by_more_than_limit():
    a1, _ = arrays(1.0, seed=1)
    a2, _ = arrays(1.02, seed=2)
    aa = G.aa_check(a1, a2)
    assert not aa["ok"]
    onion, base = arrays(0.8)
    assert G.decide_tier(onion, base, base, aa) == "INCOMPLETE"


def test_aa_control_ok_for_identical_arms():
    a, b = arrays(1.0, seed=3)
    aa = G.aa_check(a, b)
    assert aa["ok"]


def test_decide_tier_pass_needs_both_baselines():
    onion, base_strong = arrays(0.8, seed=4)
    base_whole_fast = onion * 0.7  # the whole-mesh draw is faster here than the onion: the onion must lose
    aa = {"ok": True}
    assert G.decide_tier(onion, base_strong, base_strong, aa) == "PASS"
    assert G.decide_tier(onion, base_strong, base_whole_fast, aa) == "FAIL"


def test_holes_are_a_share_only():
    assert G.holes_report([1, 0], [10, 10]) == 0.05
    assert G.holes_report([0], [0]) == 0.0


def test_gate_sentence_names_the_tier_and_the_protocol():
    s = G.gate_sentence("T100k", 3)
    assert "T100k" in s and "per-view-reset" in s and "95 %" in s
