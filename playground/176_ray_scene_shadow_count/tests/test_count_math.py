"""Idea 176: tests of the pure arithmetic of the count (gain %, strongest baseline, bootstrap, decision line)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import count_math as cm  # noqa: E402


def test_gain_percent_is_positive_when_rule_is_cheaper():
    assert cm.gain_percent(90.0, 100.0) == pytest.approx(10.0)
    assert cm.gain_percent(105.0, 100.0) == pytest.approx(-5.0)


def test_gain_percent_rejects_a_zero_baseline():
    with pytest.raises(ValueError):
        cm.gain_percent(1.0, 0.0)


def test_strongest_baseline_is_lowest_total_and_ties_keep_first():
    assert cm.strongest_baseline({"sah_default": 30.0, "bvh_index": 20.0, "best_panel": 19.5}) == "best_panel"
    assert cm.strongest_baseline({"a": 5.0, "b": 5.0}) == "a"


def test_decision_line_switches_at_two_percent():
    above = cm.decision_line(2.5, 2.1, 2.9)
    assert above.endswith("above 2 %: ask the owner about a timed build")
    assert above.startswith("counted gain against the strongest baseline: 2.50 % (range 2.10 to 2.90)")
    under = cm.decision_line(-0.25, -0.30, -0.19)
    assert under.endswith("under 2 %: rest")


def test_bootstrap_range_of_identical_arrays_is_zero():
    rng = np.random.default_rng(0)
    base = [rng.uniform(1.0, 2.0, size=500), rng.uniform(1.0, 2.0, size=300)]
    lo, hi = cm.bootstrap_gain(base, base, n_boot=50, seed=1)
    assert lo == pytest.approx(0.0) and hi == pytest.approx(0.0)
