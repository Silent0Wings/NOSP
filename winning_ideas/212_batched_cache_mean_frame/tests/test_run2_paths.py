"""Idea 212: the new camera paths. The seed guard (a new path seed equal to a seed of idea 209 is refused), the path names, and
the arithmetic of the seeds (idea 166's seeds 1..9 added to an offset). Text and arithmetic only."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import scenes_core as S  # noqa: E402

CFG = json.loads((IDEA / "configs" / "many_copies_timed.json").read_text(encoding="utf-8"))
NEW = [int(o) for o in CFG["path_seeds_212"]]
USED_209 = [int(o) for o in CFG["path_seed_offsets_209_used"]]


def test_the_guard_refuses_a_new_seed_equal_to_an_idea_209_seed():
    # idea 209 used offsets 5090, 6090, 7090 (tests), 4090 (training) and 2090 (run 1): the seed 5091 is 5090 + 1
    assert S.clashing_path_seeds([5090], [5090]) == [5091, 5092, 5093, 5094, 5095, 5096, 5097, 5098, 5099]
    assert S.clashing_path_seeds([5090], [4090, 6090]) == []  # 5091..5099 are not 4091..4099 or 6091..6099


def test_the_guard_passes_distinct_seeds_and_names_the_clash_once():
    assert S.clashing_path_seeds([8090, 9090], [5090, 6090, 7090]) == []
    assert S.clashing_path_seeds([4090], [4090, 2090]) == sorted(set(range(4091, 4100)))


def test_the_guard_uses_the_base_seeds_of_idea_166_not_the_offsets_alone():
    # an offset that is not a multiple of the seed spacing still collides: 5093 + 1..9 = 5094..5102, and 5090 + 1..9 = 5091..5099,
    # so 5094..5099 are shared
    assert S.clashing_path_seeds([5093], [5090]) == [5094, 5095, 5096, 5097, 5098, 5099]
    assert S.PATH_BASE_SEEDS == tuple(range(1, 10))


def test_the_new_offsets_are_apart_from_every_idea_209_seed_in_this_config():
    assert S.clashing_path_seeds(NEW, USED_209) == []
    assert len(NEW) == 3 and len(set(NEW)) == 3
    assert set(NEW).isdisjoint(USED_209)


def test_path_seeds_of_is_the_sorted_offset_plus_base_seed_set():
    assert S.path_seeds_of([8090]) == list(range(8091, 8100))
    assert S.path_seeds_of([9090, 8090])[0] == 8091


def test_the_new_path_names_follow_kind_underscore_index_o_offset():
    names = CFG["sets"][CFG["walk_set"]]
    assert len(names) == 27 and len(set(names)) == 27
    for n in names:
        assert re.fullmatch(r"[a-z]+_\d+_o\d+", n), n
    offsets = {n.split("_o")[-1] for n in names}
    assert offsets == {str(o) for o in NEW}


def test_nine_kinds_from_idea_166_and_minimum_27_paths_per_size():
    kinds = CFG["path_names_166"]
    assert len(kinds) == 9 and len(set(kinds)) == 9
    assert CFG["min_paths_per_size"] == 27


def test_timing_limits_are_recorded_for_two_scenes():
    t = CFG["stages"]["timing"]
    assert t["timeout_seconds"] >= 2 * 60 * t["estimate_minutes"]
    assert CFG["stages"]["scenes"]["timeout_seconds"] >= 2 * 60 * CFG["stages"]["scenes"]["estimate_minutes"]
