"""Idea 213, audit fixes: the FNV prime survives the rename, the parity key compares the listed count, exactly 27 paths and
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
    "cpp/src/x213_batch.hpp", "cpp/src/x213_shared.hpp", "cpp/src/nosp_x213_many_copies.cpp")}


def _row(arm: str, listed: int, hash_: str = "77") -> dict:
    return {"arm": arm, "frame": "0", "owner": "1", "key": "7", "eye_x": "1", "eye_y": "2", "eye_z": "3",
            "fwd_x": "0", "fwd_y": "0", "fwd_z": "0", "listed": str(listed), "hash": hash_, "check_hash": "-1"}


def test_fnv_prime_is_the_real_prime_and_no_rename_damage_is_left_in_the_hash_code():
    # The FNV-1a 64-bit prime is 1099511628211. A blind number replace once changed its last digits (in idea 212 too);
    # the literal must be the real prime in both headers, and no other spelling of it may remain.
    assert "1099511628211ULL" in CPP["cpp/src/x213_batch.hpp"]
    assert "1099511628211ULL" in CPP["cpp/src/x213_shared.hpp"]
    for text in CPP.values():
        assert "1099511628212" not in text and "1099511628213" not in text


def test_fix_a_a_freed_buffer_is_reused_only_for_the_same_part_capacity():
    # Decision 324: freed GPU buffers of all meshes went back to one list; an answer for a large mesh could get a small
    # mesh's buffer. The free list now stores each pair's part capacity, the reuse needs an exact match, and the capacity
    # is asserted before RunCull writes the list.
    shared = CPP["cpp/src/x213_shared.hpp"]
    assert "struct SharedFreeBuf" in shared and "std::uint32_t parts = 0;" in shared
    # One free list per part count (O(1) pop), with the capacity assert on the popped pair before RunCull.
    assert "std::map<std::uint32_t, std::vector<SharedFreeBuf>> freeBufs;" in shared
    assert "std::vector<SharedFreeBuf>& freeList = st.freeBufs[wantParts];" in shared
    assert "freeList.pop_back();" in shared
    assert 'if (b.parts < wantParts) Fail("shared arm: a free buffer is smaller than the mesh\'s part list");' in shared
    assert shared.index("if (b.parts < wantParts)") < shared.index("m.sc->RunCull(prog, p.cam, e->cmd, 0, e->counter, 0);")
    assert "st.freeBufs[e->parts].push_back(SharedFreeBuf{ e->cmd, e->counter, e->parts });" in shared
    assert "for (auto& b : kv.second) {" in shared and "gl.DeleteBuffers(1, &b.cmd);" in shared
    assert "gl.DeleteBuffers(1, &b.counter);" in shared


def test_timed_allocations_are_counted_and_the_pools_are_reserved_outside_the_timer():
    # Audit item 3: the reserve runs after priming and before the timer; the allocations inside the timed frames are summed
    # per arm and written to the stats output as timed_allocs (shared, per_copy and the batch arms).
    shared = CPP["cpp/src/x213_shared.hpp"]
    batch = CPP["cpp/src/x213_batch.hpp"]
    main = CPP["cpp/src/nosp_x213_many_copies.cpp"]
    assert "void SharedReserve(SharedState& st, const MeshList& meshes, std::size_t perMesh)" in shared
    assert "void BatchReserve(BatchState& st, const MeshList& meshes)" in batch
    assert "st.allocs++;" in shared and "st.allocs++;" in batch
    assert "std::uint64_t allocs = 0;" in shared and "std::uint64_t allocs = 0;" in batch
    shared_block = main[main.index("SharedPrime(shs, rig, meshes, path, start"):main.index("timedAllocs[arm] += shs.allocs - allocsBefore;")]
    assert "SharedReserve(shs, meshes, static_cast<std::size_t>(shs.budget));" in shared_block
    assert shared_block.index("SharedReserve(") < shared_block.index("allocsBefore = shs.allocs")
    batch_block = main[main.index("BatchPrime(bs, rig, meshes, path, start"):main.index("timedAllocs[arm] += bs.allocs - allocsBefore;")]
    assert "BatchReserve(bs, meshes);" in batch_block and batch_block.index("BatchReserve(") < batch_block.index("allocsBefore = bs.allocs")
    assert main.count('" timed_allocs=" << timedAllocs[arm]') == 2  # the shared and the batch stats lines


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
    cpp = CPP["cpp/src/nosp_x213_many_copies.cpp"]
    assert "covered += m.sc->mesh.parts[g].count;" in cpp
    assert "const std::uint32_t want = scratch[5 * k];" in cpp


def test_tables_168_frame_time_is_max_of_gpu_and_decide_plus_submit():
    cpp = CPP["cpp/src/nosp_x213_many_copies.cpp"]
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
