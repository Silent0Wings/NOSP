"""Idea 212, audit fixes: the FNV prime survives the rename, the parity key compares the listed count, exactly 27 paths and
3 seeds, the worst seed, the tables_168 holes walk and the tables_168 frame formula. No GPU, no tool, no random draws."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
SHARED = IDEA.parent / "_shared"
for _p in (SCRIPTS, SHARED):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import batch_core as B  # noqa: E402

CFG = json.loads((IDEA / "configs" / "many_copies_timed.json").read_text(encoding="utf-8"))
CPP = {p: (IDEA / p).read_text(encoding="utf-8") for p in (
    "cpp/src/x212_batch.hpp", "cpp/src/x212_shared.hpp", "cpp/src/nosp_x212_many_copies.cpp")}


def _row(arm: str, listed: int, hash_: str = "77") -> dict:
    return {"arm": arm, "frame": "0", "owner": "1", "key": "7", "eye_x": "1", "eye_y": "2", "eye_z": "3",
            "fwd_x": "0", "fwd_y": "0", "fwd_z": "0", "listed": str(listed), "hash": hash_, "check_hash": "-1"}


def test_fnv_prime_is_the_real_prime_and_no_rename_damage_is_left_in_the_hash_code():
    # The FNV-1a 64-bit prime is 1099511628211. The rename from idea 211 once turned it into ...212.
    assert "1099511628211ULL" in CPP["cpp/src/x212_batch.hpp"]
    assert "1099511628211ULL" in CPP["cpp/src/x212_shared.hpp"]
    for text in CPP.values():
        assert "1099511628212" not in text


def test_parity_key_compares_the_listed_count():
    # Same owner, key, eye and hash, but a different listed count: the rule must see it (FAIL), and equal rows PASS.
    assert B.parity_verdict([_row("shared", 3), _row("shared_batch", 4)])[0] == "FAIL"
    assert B.parity_verdict([_row("shared", 3), _row("shared_batch", 3)])[0] == "PASS"


def test_exactly_27_paths_and_3_seeds_are_required_by_config_and_flow_text():
    assert CFG["min_paths_per_size"] == 27
    assert len(CFG["seeds"]) == 3
    flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    assert "exactly {MIN_PATHS} are required" in flow
    assert "if found[\"skipped\"]:" in flow  # a rejected path stops the scenes stage, named
    assert "if len(vals) != MIN_PATHS" in flow or "if len(vals) != MIN_PATHS:" in flow
    assert "if len(per_seed) != len(CFG[\"seeds\"])" in flow


def test_worst_of_is_the_largest_seed_and_nan_when_a_value_is_missing():
    assert B.worst_of([0.9, 1.2, 1.1]) == 1.2
    assert math.isnan(B.worst_of([0.9, float("nan"), 1.1]))
    assert math.isnan(B.worst_of([]))


def test_tables_168_holes_walk_the_run_of_parts_each_command_covers():
    cpp = CPP["cpp/src/nosp_x212_many_copies.cpp"]
    assert "covered += m.sc->mesh.parts[g].count;" in cpp
    assert "const std::uint32_t want = scratch[5 * k];" in cpp


def test_tables_168_frame_time_is_max_of_gpu_and_decide_plus_submit():
    cpp = CPP["cpp/src/nosp_x212_many_copies.cpp"]
    line = [ln for ln in cpp.splitlines() if "const double frame = " in ln][0]
    assert 'arm == "tables_168"' in cpp[cpp.index("const double frame = "):cpp.index("const double frame = ") + 200]
    assert "std::max(gpu, decide + submit)" in cpp
    assert line  # the formula line exists


def test_flow_says_it_is_my_correction_and_the_holes_are_warm():
    flow = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
    assert "My correction, in the baseline's favour" in flow
    assert "HOLE_ARMS_TOOL" in flow and "--prime-frames\", str(CFG[\"timing\"][\"prime_frames\"])" in flow
    assert "not profiled" in flow
    assert "then over seeds" not in flow
