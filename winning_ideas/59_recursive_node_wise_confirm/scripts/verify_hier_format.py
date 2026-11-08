"""
Independent verifier for the `NOSPHIE` v1 hierarchical dataset format.

WHY THIS FILE EXISTS, AND WHY IT DUPLICATES A READER ON PURPOSE
--------------------------------------------------------------
`tools/training/nosp_hier_schema.py` is the training-side reader and
`HierarchicalDatasetFile::Read` is the engine-side reader. This module is a
THIRD implementation, written from the field list and the validation rules in
`include/nosp/spatial/HierarchicalDatasetExporter.hpp` alone, and it exists to
audit the other two rather than to replace them:

  * a bug shared by the writer and its own reader is invisible to both; a
    re-derivation that disagrees is the only cheap way to see it;
  * the flow can therefore verify the `.hier` file it is about to measure
    WITHOUT importing the training code that produced it;
  * the reference fixture the C++ suite emits can be checked here before any
    Python-side reader is trusted with it.

It deliberately implements the format from the documented layout
(64-byte header / 52-byte view / 684-byte node, magic "NOSPHIE\\0", CRC32 over
the payload) instead of importing the dtypes, so it cannot inherit a mistake.

Exit codes: 0 valid, 1 invalid (every problem is printed), 2 usage error.
"""
from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path
from typing import List

MAGIC = b"NOSPHIE\x00"
VERSION = 1
HEADER_SIZE = 64
VIEW_SIZE = 52
NODE_SIZE = 684
CANDIDATE_COUNT = 153
POSE_SIZE = 36
INVALID_NODE = 0xFFFFFFFF

# CameraPoseRecord (36 bytes) is EIGHT floats followed by a uint32_t, not nine
# floats: posXYZ, rotWXYZ, fov, then viewpointId as an integer.
POSE_FORMAT = "<8fI"

# Header: magic 8s, version H, reserved16 H, viewCount I, nodeCount I,
# candidateCount I, nodeRecordSize I, ct f, ci f, payloadCrc32 I, reserved 24s
HEADER_FORMAT = "<8sHHIIIIffI24s"

# View record: CameraPoseRecord 36 (9 floats), nodeCount I, firstNodeIndex I,
# appliedDepth I, footprint f
VIEW_FORMAT = "<9fIII f".replace(" ", "")
VIEW_TAIL_FORMAT = "<III f".replace(" ", "")

# Node record fields we need to read, in offset order. costVector (153 floats)
# is only size-checked, never interpreted.
NODE_PREFIX_FORMAT = "<6fIIIIiffffBBBBII"


def _check(problems: List[str], condition: bool, message: str) -> bool:
    if not condition:
        problems.append(message)
    return condition


def verify(path: Path) -> List[str]:
    """Return every problem found; an empty list means the file is valid."""
    problems: List[str] = []

    if not path.is_file():
        return [f"file does not exist: {path}"]
    blob = path.read_bytes()
    if not _check(problems, len(blob) >= HEADER_SIZE,
                  f"file is {len(blob)} bytes, smaller than the {HEADER_SIZE}-byte header"):
        return problems

    (magic, version, _reserved16, view_count, node_count, candidate_count,
     node_record_size, ct, ci, payload_crc32, _reserved) = \
        struct.unpack(HEADER_FORMAT, blob[:HEADER_SIZE])

    _check(problems, magic == MAGIC, f"magic is {magic!r}, expected {MAGIC!r}")
    _check(problems, version == VERSION, f"version is {version}, expected {VERSION}")
    _check(problems, node_record_size == NODE_SIZE,
           f"nodeRecordSize is {node_record_size}, expected {NODE_SIZE}")
    _check(problems, candidate_count == CANDIDATE_COUNT,
           f"candidateCount is {candidate_count}, expected {CANDIDATE_COUNT} (frozen 153-cell sweep)")

    expected = HEADER_SIZE + VIEW_SIZE * view_count + NODE_SIZE * node_count
    if not _check(problems, len(blob) == expected,
                  f"size is {len(blob)} bytes, expected {expected} "
                  f"(64 + 52*{view_count} + 684*{node_count})"):
        return problems

    payload = blob[HEADER_SIZE:]
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if not _check(problems, actual_crc == payload_crc32,
                  f"payload CRC32 is {payload_crc32:#010x}, computed {actual_crc:#010x}"):
        return problems  # everything below would be read from corrupt bytes

    # --- views -------------------------------------------------------------
    views = []
    for v in range(view_count):
        off = HEADER_SIZE + v * VIEW_SIZE
        pose = struct.unpack(POSE_FORMAT, blob[off:off + POSE_SIZE])
        vc, first, applied_depth, footprint = struct.unpack(
            VIEW_TAIL_FORMAT, blob[off + POSE_SIZE:off + VIEW_SIZE])
        views.append({"pose": pose, "nodeCount": vc, "firstNodeIndex": first,
                      "appliedDepth": applied_depth, "footprint": footprint})

    _check(problems, sum(v["nodeCount"] for v in views) == node_count,
           f"view node counts sum to {sum(v['nodeCount'] for v in views)}, "
           f"header says {node_count}")
    running = 0
    for v, view in enumerate(views):
        if not _check(problems, view["firstNodeIndex"] == running,
                      f"view {v}: firstNodeIndex is {view['firstNodeIndex']}, "
                      f"expected {running} (views are contiguous and in order)"):
            continue
        running += view["nodeCount"]

    # --- nodes -------------------------------------------------------------
    #
    # ARITY is part of the contract, not a nicety: `HierarchicalNodeRecord`
    # describes a BINARY tree, and both the C++ reader and the training reader
    # reject a parent with more than two children. Without this rule a third
    # child of one parent passes silently here, which would make this verifier
    # accept a file neither real reader would (found by cross-checking against
    # `nosp_hier_schema.py`; pinned by the Python suite's
    # `test_known_divergence_verifier_missing_the_binary_tree_arity_rule`, which
    # now asserts the two agree).
    node_base = HEADER_SIZE + view_count * VIEW_SIZE
    child_count: dict = {}
    for v, view in enumerate(views):
        for n in range(view["nodeCount"]):
            if view["firstNodeIndex"] + n >= node_count:
                problems.append(f"view {v} node {n}: index beyond header nodeCount")
                return problems
            off = node_base + (view["firstNodeIndex"] + n) * NODE_SIZE
            (_bx, _by, _bz, _bxx, _byy, _bzz, view_index, node_index, depth,
             parent, axis, t, cost, _sah, _headroom, near_tie, is_leaf,
             _r8a, _r8b, tri_count, ray_count) = struct.unpack(
                NODE_PREFIX_FORMAT, blob[off:off + struct.calcsize(NODE_PREFIX_FORMAT)])

            where = f"view {v} node {n}"
            _check(problems, view_index == v,
                   f"{where}: viewIndex is {view_index}, expected {v}")
            _check(problems, node_index == n,
                   f"{where}: nodeIndex is {node_index}, expected {n} (preorder within the view)")
            _check(problems, is_leaf == (1 if axis < 0 else 0),
                   f"{where}: isLeaf={is_leaf} but axis={axis} "
                   f"(the rule is isLeaf == (axis < 0))")
            _check(problems, depth <= view["appliedDepth"],
                   f"{where}: depth {depth} exceeds the view's appliedDepth "
                   f"{view['appliedDepth']}")
            if n == 0:
                _check(problems, parent == INVALID_NODE,
                       f"{where}: the root's parent is {parent}, expected 0xFFFFFFFF")
                _check(problems, depth == 0, f"{where}: the root's depth is {depth}, expected 0")
            else:
                _check(problems, parent != INVALID_NODE,
                       f"{where}: parent is 0xFFFFFFFF, but only nodeIndex 0 may be a root")
                _check(problems, parent != INVALID_NODE and parent < n,
                       f"{where}: parent is {parent}, which is not a valid index "
                       f"below {n} in the same view")
                if parent != INVALID_NODE and parent < n:
                    key = (v, parent)
                    child_count[key] = child_count.get(key, 0) + 1
            if axis >= 0:
                _check(problems, 0 <= axis <= 2, f"{where}: axis {axis} is not 0..2")
                _check(problems, 0.0 <= t <= 1.0,
                       f"{where}: t {t} is outside the normalized [0, 1] range")
                _check(problems, tri_count > 0,
                       f"{where}: an internal node owns 0 triangles")
            _check(problems, 0.0 <= near_tie <= 1,
                   f"{where}: nearTie is {near_tie}, expected 0 or 1")
            _ = (cost, ray_count)  # +inf leaf costs are expected; rayCount is informational

    for (v, p), count in sorted(child_count.items()):
        _check(problems, count <= 2,
               f"view {v} node {p} is the parent of {count} nodes, but the tree is "
               f"BINARY (at most 2 children per parent)")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("hier", type=Path, help="path to the .hier file to verify")
    a = ap.parse_args(argv)

    if not a.hier.is_file():
        print(f"USAGE: no such file: {a.hier}", file=sys.stderr)
        return 2

    problems = verify(a.hier)
    if problems:
        print(f"INVALID {a.hier} ({len(problems)} problem(s)):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"VALID {a.hier} ({a.hier.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
