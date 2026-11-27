"""Idea 209, run 2: the test paths are nine kinds x three seed offsets, unique, and apart from run 1's and training offsets.
Text and arithmetic only."""
from __future__ import annotations

import json
import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CFG = json.loads((IDEA / "configs" / "many_copies_timed.json").read_text(encoding="utf-8"))
RUN1_OFFSET = 2090
TRAIN_OFFSET = int(CFG["path_seed_offset_train"])


def test_nine_kinds_from_idea_166():
    kinds = CFG["path_names_166"]
    assert len(kinds) == 9 and len(set(kinds)) == 9


def test_three_offsets_apart_from_run_one_and_training():
    offs = [int(o) for o in CFG["path_seed_offsets_test"]]
    assert len(offs) == 3 and len(set(offs)) == 3
    assert RUN1_OFFSET not in offs and TRAIN_OFFSET not in offs


def test_twenty_seven_unique_names_named_kind_o_offset():
    names = CFG["sets"][CFG["walk_set"]]
    assert len(names) == 27 and len(set(names)) == 27
    for n in names:
        assert re.fullmatch(r"[a-z]+_\d+_o\d+", n), n


def test_quick_sets_are_a_subset_of_the_full_names():
    quick = CFG["quick"]["sets"][CFG["walk_set"]]
    assert set(quick) <= set(CFG["sets"][CFG["walk_set"]]) and len(quick) == 2


def test_timing_limits_for_ten_arms_over_run_two_paths():
    t = CFG["stages"]["timing"]
    assert t["estimate_minutes"] == 90 and t["timeout_seconds"] == 3 * 3600


def test_minimum_paths_per_size_is_twenty():
    assert CFG["min_paths_per_size"] == 20
