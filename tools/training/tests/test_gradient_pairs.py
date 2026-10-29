"""records.bin v2 (pair slots) and v1 compatibility of nosp_gradient_schema.

partitioner-gradient-algorithm-depth, sub-task `pair-collection`.

Two kinds of test:
  * synthetic: a v2 file packed here with struct from the documented layout
    (include/nosp/spatial/GradientRecordsV2.hpp), never with the reader;
  * binary round trip: the real `nosp_partitioner_gradient` writes a --smoke
    [--pairs] collection and the reader decodes it. Skipped unless
    NOSP_PARTITIONER_GRADIENT_EXE points at a built binary (run it from the
    repository root: it loads external/3d/bunny.obj.txt).

The v1 sha pin below is the sha256 of `--smoke` records.bin measured BEFORE the
--pairs mode was added. If the labeler / bucket / bunny legitimately changes, the
pin changes with it (re-measure and update); a change without such a cause means
the v1 writer drifted.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import numpy as np
import pytest

import nosp_gradient_schema as gs

REPO_ROOT = Path(__file__).resolve().parents[3]
V1_SMOKE_SHA256 = "c8b7607625fb5a094390b06b1a6ff21b0506f98a2960b9be626aa8d888c644b3"

HEADER_V2_LITERAL = "<8s10I4dQ8fII16H16H16H16H1536s32H32H32H32H32H32Q"

C, P, LEVELS = 2, 3, 2
SLOT_ENTRANT = [0, 3, 3]
SLOT_RUNG = [0, 0, 1]


def _pose(i):
    return struct.pack("<7fBBHI", 1.0 + i, 0.5, 0.5, 0.0, 0.0, 0.0, 2.0, i % LEVELS, 0, 0, i)


def write_v2(path: Path, *, entrants_rung_count=(1, 4)) -> None:
    labels = [b"bruteforce", b"flatbvh-sah-d4", b"flatbvh-sah-d6"]
    labels_blob = b"".join(x.ljust(48, b"\0") for x in labels + [b""] * 29)

    def pad(vals, n):
        return list(vals) + [0] * (n - len(vals))

    head = struct.pack(
        HEADER_V2_LITERAL,
        b"NSPGRD01", 2, 0, C, 3, P, LEVELS, 8, 4, 1, 4,
        1.0, 1.2, 1.0, 1.0, 0xABCDEF,
        *pad([0.6, 2.0], 8),
        2, 0,
        *pad([0, 3], 16), *pad([0, 1], 16), *pad([0, 1], 16), *pad(entrants_rung_count, 16),
        labels_blob,
        *pad(SLOT_ENTRANT, 32), *pad(SLOT_RUNG, 32), *pad([0, 4, 6], 32), *pad([0, 4, 6], 32),
        *pad([2, 2, 3], 32),  # flags: measured; slot 2 also default
        *pad([100, 200, 300], 32),
    )
    assert len(head) == 2368
    body = bytearray()
    for p in range(P):
        body += _pose(p)
        for _c in range(C):
            for s in range(3):
                body += struct.pack("<4Q", 10 + 5 * (s == 0), 20, 30 + s, 40)
        for _c in range(C):
            body += struct.pack("<4Q", 0, 0, 0, 0)
        for winner in (1, 2):  # W_ray then W_cull labels
            for _c in range(C):
                body += struct.pack("<HIfd", winner, 1 << winner, 0.0, 1.0)
        body += bytes([0, 1, 0, 3])  # bestRay [cell][entrant]
        body += bytes([0, 2, 0, 0])  # bestCull
    blob = head + bytes(body)
    path.write_bytes(blob + struct.pack("<I", zlib.crc32(blob) & 0xFFFFFFFF))


def test_v2_header_size_pinned():
    assert gs.HEADER_SIZE_V2 == 2368
    assert struct.calcsize(HEADER_V2_LITERAL) == 2368
    assert struct.calcsize(gs.HEADER_FORMAT_V2) == struct.calcsize(HEADER_V2_LITERAL)
    assert gs.HEADER_SIZE == 922  # v1 untouched


def test_synthetic_v2_round_trip(tmp_path):
    f = tmp_path / "records.bin"
    write_v2(f)
    d = gs.read_gradient_records(f)
    assert d.version == 2 and d.is_pairs
    assert d.slot_count == 3 and d.pose_count == P and d.cell_count == C
    assert d.slot_labels == ("bruteforce", "flatbvh-sah-d4", "flatbvh-sah-d6")
    assert d.slot_entrant_ids == (0, 3, 3)
    assert d.slot_rungs == (0, 0, 1)
    assert d.slot_requested == (0, 4, 6)
    assert d.slot_is_default_rung == (False, False, True)
    assert d.slot_memory_bytes == (100, 200, 300)
    assert d.entrant_ids == (0, 3) and d.entrant_rung_count == (1, 4)
    assert d.best_rung_ray.shape == (P, C, 2) and d.best_rung_ray[0].tolist() == [[0, 1], [0, 3]]
    assert d.best_rungs("W_cull")[2].tolist() == [[0, 2], [0, 0]]
    assert int(d.winners("W_ray")[0, 0]) == 1 and int(d.winners("W_cull")[0, 0]) == 2
    assert d.costs("W_ray").shape == (P, C, 3)


def test_v2_slot_rung_outside_ladder_refused(tmp_path):
    f = tmp_path / "records.bin"
    write_v2(f, entrants_rung_count=(1, 1))  # slot 2 claims rung 1 of a 1-rung ladder
    with pytest.raises(gs.GradientFormatError, match="outside its entrant"):
        gs.read_gradient_records(f)


def test_v2_crc_and_truncation_refused(tmp_path):
    f = tmp_path / "records.bin"
    write_v2(f)
    data = bytearray(f.read_bytes())
    data[3000] ^= 0xFF
    f.write_bytes(bytes(data))
    with pytest.raises(gs.GradientFormatError, match="CRC32"):
        gs.read_gradient_records(f)
    write_v2(f)
    f.write_bytes(f.read_bytes()[:1000])
    with pytest.raises(gs.GradientFormatError):
        gs.read_gradient_records(f)


def test_unknown_version_refused(tmp_path):
    f = tmp_path / "records.bin"
    write_v2(f)
    data = bytearray(f.read_bytes())
    data[8:12] = struct.pack("<I", 3)
    data[-4:] = struct.pack("<I", zlib.crc32(bytes(data[:-4])) & 0xFFFFFFFF)
    f.write_bytes(bytes(data))
    with pytest.raises(gs.GradientFormatError, match="unsupported version 3"):
        gs.read_gradient_records(f)


# ---------------------------------------------------------------------------
# Binary round trip (C++ writer -> Python reader)
# ---------------------------------------------------------------------------

EXE = os.environ.get("NOSP_PARTITIONER_GRADIENT_EXE", "")
needs_exe = pytest.mark.skipif(not (EXE and Path(EXE).exists()),
                               reason="set NOSP_PARTITIONER_GRADIENT_EXE to a built nosp_partitioner_gradient")


def run_exe(*args):
    return subprocess.run([EXE, *map(str, args)], cwd=REPO_ROOT, capture_output=True, text=True, check=True)


@pytest.fixture(scope="module")
def pairs_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("pairs_smoke")
    run_exe("--smoke", "--pairs", "--out", out)
    return out


@needs_exe
def test_v1_smoke_records_unchanged_by_pairs_mode(tmp_path):
    run_exe("--smoke", "--out", tmp_path)
    sha = hashlib.sha256((tmp_path / "records.bin").read_bytes()).hexdigest()
    assert sha == V1_SMOKE_SHA256
    d = gs.read_gradient_records(tmp_path)
    assert d.version == 1 and not d.is_pairs and d.best_rung_ray is None
    assert d.slot_rungs == (0,) * d.slot_count


@needs_exe
def test_cpp_v2_written_and_read(pairs_dir):
    d = gs.read_gradient_records(pairs_dir)
    assert d.version == 2 and d.is_pairs
    # --smoke --pairs: BruteForce (no knob, 1 rung) + 2 rungs each of FlatBvhSah, PcaOriented.
    assert d.entrant_ids == (0, 3, 8) and d.slot_count == 5
    assert d.slot_entrant_ids == (0, 3, 3, 8, 8)
    assert d.slot_rungs == (0, 0, 1, 0, 1)
    assert sum(d.slot_is_default_rung) == 3  # exactly one default rung per entrant
    assert all(m > 0 for m in d.slot_memory_bytes)
    for w in gs.WORKLOADS:
        costs = d.costs(w)
        # Stored pair winner == argmin over pair slots (strict < : lowest slot wins ties).
        assert np.array_equal(costs.argmin(axis=2), d.winners(w).astype(np.int64))
        # Stored bestRungPerEntrant == per-entrant argmin recomputed from the raw counters.
        best = d.best_rungs(w)
        for e, eid in enumerate(d.entrant_ids):
            cols = [s for s in range(d.slot_count) if d.slot_entrant_ids[s] == eid]
            local = costs[:, :, cols].argmin(axis=2)
            expect = np.asarray(d.slot_rungs)[np.asarray(cols)[local]]
            assert np.array_equal(best[:, :, e], expect), (w, eid)


@needs_exe
def test_cpp_v2_thread_invariant(pairs_dir, tmp_path):
    run_exe("--smoke", "--pairs", "--threads", "4", "--out", tmp_path)
    assert (tmp_path / "records.bin").read_bytes() == (pairs_dir / "records.bin").read_bytes()


@needs_exe
def test_gate_d_on_smoke_pairs(pairs_dir, tmp_path):
    out = tmp_path / "audit"
    res = run_exe("--depth-audit", pairs_dir, "--out", out)
    assert "Gate D: depth audit" in res.stdout
    for tag in ("W_ray", "W_cull"):
        md = (out / f"depth_audit_{tag}.md").read_text()
        assert "Verdict:" in md and "(a) pair oracle" in md
        assert (out / f"depth_audit_{tag}.json").stat().st_size > 0
    # Independent recomputation of the pooled pair oracle (row a) from the reader.
    d = gs.read_gradient_records(pairs_dir)
    oracle = d.costs("W_ray").min(axis=2).sum()
    assert f"{oracle:.3f}" in (out / "depth_audit_W_ray.md").read_text()


@needs_exe
def test_depth_audit_refuses_v1(tmp_path):
    run_exe("--smoke", "--out", tmp_path)
    res = subprocess.run([EXE, "--depth-audit", str(tmp_path)], cwd=REPO_ROOT, capture_output=True, text=True)
    assert res.returncode == 1 and "version 1" in res.stderr
