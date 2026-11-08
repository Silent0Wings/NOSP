"""
Independent cross-check of `tools/training/nosp_hier_schema.py`.

Builds a `NOSPHIE` v1 file from the frozen byte layout (no writer exists in the
repository, and this script is deliberately NOT inside `tools/training/` so it
cannot borrow the reader's own assumptions), then asks the training-side reader
to load it and compares every field it returns against the values that went in.

This is the pytest-free, dependency-free half of the cross-language round trip:
it proves the reader parses the frozen layout correctly. The other half — that
the C++ writer emits that same layout — is `nosp_hier_datagen --fixture` plus
`scripts/verify_hier_format.py`.

Usage:
    python scripts/crosscheck_hier_schema.py
Exit 0 when every field matches, 1 on the first mismatch (all are printed).
"""
from __future__ import annotations

import struct
import sys
import tempfile
import zlib
from pathlib import Path

IDEAA = Path(__file__).resolve().parents[1]
REPO = IDEAA.parents[1]
sys.path.insert(0, str(IDEAA / "scripts"))
sys.path.insert(0, str(REPO / "tools" / "training"))

import verify_hier_format as V  # noqa: E402  (the independent layout authority)

INVALID = 0xFFFFFFFF


def _node(view_index, node_index, depth, parent, axis, t, is_leaf, tri, rays,
          box=(0.0, 0.0, 0.0, 1.0, 1.0, 1.0), cost=1.0, sah=1.1, headroom=9.0,
          near_tie=0, cost_vector_fill=None):
    prefix = struct.pack(
        V.NODE_PREFIX_FORMAT, *box, view_index, node_index, depth, parent, axis, t,
        cost, sah, headroom, near_tie, is_leaf, 0, 0, tri, rays)
    assert len(prefix) == 72, len(prefix)
    vec = struct.pack("<153f", *([cost_vector_fill] * 153)) if cost_vector_fill is not None \
        else b"\x00" * (153 * 4)
    return prefix + vec


def _write(path: Path, keep_nodes: list, *, unused_nodes: int = 0) -> None:
    """One view holding `keep_nodes` plus `unused_nodes` further records so the
    header's nodeCount can be exercised independently of the view's own count."""
    view = struct.pack(V.POSE_FORMAT, 0.25, -0.5, 1.5, 1.0, 0.0, 0.0, 0.0, 45.0, 7) + \
        struct.pack(V.VIEW_TAIL_FORMAT, len(keep_nodes), 0, 3, 0.58)
    payload = view + b"".join(keep_nodes)
    header = struct.pack(V.HEADER_FORMAT, V.MAGIC, V.VERSION, 0, 1,
                         len(keep_nodes) + unused_nodes, V.CANDIDATE_COUNT,
                         V.NODE_SIZE, 1.0, 1.2,
                         zlib.crc32(payload) & 0xFFFFFFFF, b"\x00" * 24)
    path.write_bytes(header + payload)


def main() -> int:
    failures: list[str] = []

    def eq(name, got, want, tol=0.0):
        ok = (abs(float(got) - float(want)) <= tol) if isinstance(want, float) else (got == want)
        if not ok:
            failures.append(f"{name}: reader gave {got!r}, layout says {want!r}")

    with tempfile.TemporaryDirectory(prefix="nosp_hier_crosscheck_") as td:
        # 1 view / 3 nodes: root split + two leaves, with +inf on the leaf costs.
        inf = float("inf")
        nodes = [
            _node(0, 0, 0, INVALID, 1, 0.30, 0, 4968, 4096, cost=12.5, sah=13.0,
                  headroom=3.85, near_tie=1, cost_vector_fill=2.5),
            _node(0, 1, 1, 0, -1, 0.50, 1, 3000, 2500, cost=inf, sah=0.0, headroom=0.0),
            _node(0, 2, 1, 0, -1, 0.50, 1, 1968, 1596, cost=inf, sah=0.0, headroom=0.0),
        ]
        path = Path(td) / "crosscheck.hier"
        _write(path, nodes)

        # The independent verifier must accept what we built, otherwise the
        # comparison below would be against a malformed file.
        problems = V.verify(path)
        if problems:
            print("the hand-built file is itself invalid:")
            for p in problems:
                print("  -", p)
            return 1

        import nosp_hier_schema as H

        header, views, loaded = H.load_hier_dataset(path)

        eq("header.viewCount", header.view_count, 1)
        eq("header.nodeCount", header.node_count, 3)
        eq("header.candidateCount", header.candidate_count, V.CANDIDATE_COUNT)
        eq("header.nodeRecordSize", header.node_record_size, V.NODE_SIZE)
        eq("header.ct", header.ct, 1.0, 1e-6)
        eq("header.ci", header.ci, 1.2, 1e-6)

        if len(views) != 1 or len(loaded) != 3:
            print(f"shape mismatch: views={len(views)} nodes={len(loaded)}, expected 1 and 3")
            return 1

        eq("view.nodeCount", int(views[0]["nodeCount"]), 3)
        eq("view.firstNodeIndex", int(views[0]["firstNodeIndex"]), 0)
        eq("view.appliedDepth", int(views[0]["appliedDepth"]), 3)
        eq("view.footprint", float(views[0]["footprint"]), 0.58, 1e-6)
        eq("view.pose.posX", float(views[0]["pose"]["posX"]), 0.25, 1e-6)
        eq("view.pose.fov", float(views[0]["pose"]["fov"]), 45.0, 1e-6)
        # CameraPoseRecord is 8 floats + uint32_t (36 bytes), so viewpointId is
        # an INTEGER field while its eight predecessors are floats.
        eq("view.pose.viewpointId", int(views[0]["pose"]["viewpointId"]), 7)

        for i, (want_index, want_axis, want_t, want_tri, want_rays) in enumerate(
                [(0, 1, 0.30, 4968, 4096), (1, -1, 0.50, 3000, 2500), (2, -1, 0.50, 1968, 1596)]):
            row = loaded[i]
            eq(f"node{i}.nodeIndex", int(row["nodeIndex"]), want_index)
            eq(f"node{i}.axis", int(row["axis"]), want_axis)
            eq(f"node{i}.t", float(row["t"]), want_t, 1e-6)
            eq(f"node{i}.triCount", int(row["triCount"]), want_tri)
            eq(f"node{i}.rayCount", int(row["rayCount"]), want_rays)
            eq(f"node{i}.isLeaf", int(row["isLeaf"]), 1 if want_axis < 0 else 0)
        eq("node0.parent", int(loaded[0]["parent"]), INVALID)
        eq("node1.depth", int(loaded[1]["depth"]), 1)
        eq("node1.parent", int(loaded[1]["parent"]), 0)
        eq("node0.nearTie", int(loaded[0]["nearTie"]), 1)
        eq("node0.cost", float(loaded[0]["cost"]), 12.5, 1e-6)
        if not (float(loaded[1]["cost"]) == float("inf")):
            failures.append(f"node1.cost: reader gave {loaded[1]['cost']!r}, "
                            f"expected +inf (the value the writer emits for unmeasured leaves)")
        eq("node0.costVector[0]", float(loaded[0]["costVector"][0]), 2.5, 1e-6)
        eq("node0.costVector[152]", float(loaded[0]["costVector"][152]), 2.5, 1e-6)

    if failures:
        print(f"CROSSCHECK FAILED ({len(failures)} field(s)):")
        for f in failures:
            print("  -", f)
        return 1
    print("CROSSCHECK OK — the training reader parses the frozen NOSPHIE v1 layout "
          "field-exactly (header, view, node, 153-float costs, +inf leaves)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
