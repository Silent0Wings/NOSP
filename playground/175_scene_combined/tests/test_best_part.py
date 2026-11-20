"""Idea 175: the best-part comparison, the conditional table and their wording. Made-up numbers; no GPU."""
import conftest  # noqa: F401

import flow_math as F


def test_best_part_rows_per_size_against_one_single_winner():
    per_run = {}
    walk = []
    size_of = {}
    seed_of = {}
    for size, base in (("S10", 100.0), ("S40", 200.0)):
        for seed in (1337, 2024, 7):
            for path in ("mix_1", "mix_2"):
                key = f"{size}_walk_through_{path}_seed{seed}"
                walk.append(key)
                size_of[key] = size
                seed_of[key] = seed
                per_run[key] = {"comb_a": {"frame_ns": 0.9 * base}, "only_171": {"frame_ns": base}}
    rows = F.best_part_rows(per_run, walk, "comb_a", "only_171", ["S10", "S40"], size_of, seed_of, (200, 175))
    assert [r["size"] for r in rows] == ["S10", "S40"]
    assert all(abs(r["median"] - 0.9) < 1e-12 for r in rows)
    assert all(r["pairs"] == 6 for r in rows)


def test_best_part_sentence_says_faster_or_not():
    faster = F.best_part_sentence("comb_a", "only_171", "S10", 0.90, 0.93)
    assert faster.startswith("At S10, comb_a is faster than only_171")
    assert "10.0 % shorter" in faster
    slower = F.best_part_sentence("comb_b", "only_169", "S160", 1.04, 1.06)
    assert "not faster than only_169" in slower
    assert "4.0 % longer" in slower


def test_conditional_rows_beat_both_only_when_both_medians_are_below_one():
    rows = F.conditional_rows({
        ("S10", "slow", "comb_a"): {"plain": [0.9, 0.95], "all_all": [0.92, 0.94]},
        ("S40", "slow", "comb_a"): {"plain": [1.1, 1.2], "all_all": [0.9, 0.95]},
    })
    by_size = {r["size"]: r for r in rows}
    assert by_size["S10"]["beats_both"] is True
    assert by_size["S40"]["beats_both"] is False


def test_conditional_wording_never_says_only_when_the_arm_wins_everywhere():
    rows = [{"size": "S10", "set": "slow", "arm": "comb_a", "beats_both": True, "camera_turn_deg_per_frame": 0.2},
            {"size": "S40", "set": "slow", "arm": "comb_a", "beats_both": True, "camera_turn_deg_per_frame": 0.2}]
    item = F.conditional_summary(rows, ["comb_a"])[0]
    assert item["wins_every_cell"] is True
    assert "only" not in item["text"].lower()
    assert "every cell measured" in item["text"]


def test_conditional_wording_lists_the_cells_it_loses():
    rows = [{"size": "S10", "set": "fast", "arm": "comb_b", "beats_both": True},
            {"size": "S160", "set": "fast", "arm": "comb_b", "beats_both": False}]
    item = F.conditional_summary(rows, ["comb_b"])[0]
    assert "beats both baselines on fast at S10" in item["text"]
    assert "does not beat both on fast at S160" in item["text"]
    assert item["wins_every_cell"] is False


def test_conditional_summary_of_an_unmeasured_arm():
    item = F.conditional_summary([], ["only_168"])[0]
    assert item["text"] == "not measured"
