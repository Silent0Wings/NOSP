"""
NOSPHIE v1 hierarchical dataset reader (tools/training/nosp_hier_schema.py).

Strict NumPy mirror of the C++ ``HierarchicalDatasetFile`` reader. This is the
Python half of ``CONTRACT.md`` §3.1 (playground
``09_recursive_node_wise_predictor``): the SAME packed little-endian layout, the
SAME validation order and one actionable ``ValueError`` sentence per rejection.

File layout (frozen, ``include/nosp/spatial/HierarchicalDatasetExporter.hpp``)::

    HierarchicalDatasetHeader   64 bytes
    | viewCount x ViewRecord    52 bytes each
    | nodeCount x NodeRecord   684 bytes each   (costVector[153] inside)

    expected file size = 64 + 52 * viewCount + 684 * nodeCount

This is an INDEPENDENTLY versioned contract (``kHierDatasetVersion``), NOT the
flat v2 ``kDatasetSchemaVersion``: ``tools/training/nosp_schema.py`` and the flat
v2 record are untouched by this module (plan §1.3 non-goals).

Validation order (identical to ``HierarchicalDatasetFile::Read``):

    1. missing file
    2. size < 64
    3. magic
    4. version
    5. nodeRecordSize
    6. candidateCount
    7. exact size 64 + 52*viewCount + 684*nodeCount
    8. payload zlib.crc32
    9. structural rules (view counts sum, firstNodeIndex arithmetic, per-view
       preorder grouping, parent iff/else rules, depth <= appliedDepth,
       isLeaf == (axis < 0), <= 2 children per parent)

Every rejection raises a ``HierDatasetError`` (a ``ValueError``); the missing
file case raises ``HierDatasetNotFoundError``, which is ALSO a
``FileNotFoundError`` so callers of either convention are served.

There is deliberately **no writer** for this format here (contract §3.1): the
only producer is the C++ exporter / ``nosp_hier_datagen`` CLI, and a Python
writer would be a second source of truth for a byte layout that must stay
identical across languages.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import NamedTuple, Tuple, Union

import numpy as np

from nosp_schema import CAMERA_POSE_DTYPE

# --- Frozen format constants (mirror of the C++ header) ----------------------

#: ``HierarchicalDatasetHeader::magic`` — "NOSPHIE\0".
HIER_MAGIC = b"NOSPHIE\0"
#: ``kHierDatasetVersion``.
HIER_VERSION = 1
#: ``sizeof(HierarchicalDatasetHeader)``.
HIER_HEADER_SIZE = 64
#: ``sizeof(HierarchicalViewRecord)``.
HIER_VIEW_SIZE = 52
#: ``sizeof(HierarchicalNodeRecord)``.
HIER_NODE_SIZE = 684
#: Frozen axis sweep: stepCount 50 -> 3 * 51 candidates (cf. ``kExpectedCandidateCount``).
HIER_CANDIDATE_COUNT = 153

#: ``kInvalidLabelNode`` — the "no parent" sentinel (0xFFFFFFFF).
HIER_INVALID_NODE = 0xFFFFFFFF

# Header struct format, field for field identical to the C++ POD:
#   magic: 8s | version: H | reserved16: H | viewCount: I | nodeCount: I
#   candidateCount: I | nodeRecordSize: I | ct: f | ci: f | payloadCrc32: I
#   reserved: 24s
HIER_HEADER_FORMAT = "<8sHHIIIIffI24s"
assert struct.calcsize(HIER_HEADER_FORMAT) == HIER_HEADER_SIZE, (
    f"Hier header format size {struct.calcsize(HIER_HEADER_FORMAT)} != {HIER_HEADER_SIZE}")

#: The frozen flat-v2 camera pose record (36 bytes), shared verbatim with the
#: hierarchical view record — reused, never re-declared (contract §3.1).
HIER_VIEW_DTYPE = np.dtype([
    ("pose", CAMERA_POSE_DTYPE),
    ("nodeCount", "<u4"),
    ("firstNodeIndex", "<u4"),
    ("appliedDepth", "<u4"),
    ("footprint", "<f4"),
], align=False)
assert HIER_VIEW_DTYPE.itemsize == HIER_VIEW_SIZE, (
    f"HierarchicalViewRecord size {HIER_VIEW_DTYPE.itemsize} != {HIER_VIEW_SIZE}")

#: Packed node record. Field order and byte offsets are the C++ struct's; a
#: single reordered field would shift every later offset and silently misread a
#: C++-written file.
HIER_NODE_DTYPE = np.dtype([
    ("boxMin", "<f4", (3,)),
    ("boxMax", "<f4", (3,)),
    ("viewIndex", "<u4"),
    ("nodeIndex", "<u4"),
    ("depth", "<u4"),
    ("parent", "<u4"),
    ("axis", "<i4"),
    ("t", "<f4"),
    ("cost", "<f4"),
    ("sahCost", "<f4"),
    ("headroomPct", "<f4"),
    ("nearTie", "u1"),
    ("isLeaf", "u1"),
    ("_reserved8", "2u1"),
    ("triCount", "<u4"),
    ("rayCount", "<u4"),
    ("costVector", f"<{HIER_CANDIDATE_COUNT}f4"),
], align=False)
assert HIER_NODE_DTYPE.itemsize == HIER_NODE_SIZE, (
    f"HierarchicalNodeRecord size {HIER_NODE_DTYPE.itemsize} != {HIER_NODE_SIZE}")

#: Version 2 (multi-level-mixed-family-labels, C++ ``HierarchicalNodeRecordV2``):
#: the v1 record followed by the node's winning family, its params and the
#: per-family best costs. Internal nodes: axis 0..2 with familyId 0, or axis 3
#: with familyId 1..4. Leaves: axis -1, familyId 0.
HIER_VERSION_V2 = 2
HIER_NODE_SIZE_V2 = 724
HIER_NODE_V2_DTYPE = np.dtype(HIER_NODE_DTYPE.descr + [
    ("familyId", "<u2"),
    ("_reserved16", "<u2"),
    ("params", "<f4", (4,)),
    ("perFamilyBestCost", "<f4", (5,)),
], align=False)
assert HIER_NODE_V2_DTYPE.itemsize == HIER_NODE_SIZE_V2, (
    f"HierarchicalNodeRecordV2 size {HIER_NODE_V2_DTYPE.itemsize} != {HIER_NODE_SIZE_V2}")
SUPPORTED_HIER_VERSIONS = (HIER_VERSION, HIER_VERSION_V2)


def hier_node_size(version: int) -> int:
    return HIER_NODE_SIZE_V2 if version == HIER_VERSION_V2 else HIER_NODE_SIZE


def hier_node_dtype(version: int) -> np.dtype:
    return HIER_NODE_V2_DTYPE if version == HIER_VERSION_V2 else HIER_NODE_DTYPE


class HierDatasetError(ValueError):
    """A ``.hier`` file is missing, malformed, truncated, corrupt or inconsistent."""


class HierDatasetNotFoundError(HierDatasetError, FileNotFoundError):
    """The ``.hier`` path does not exist.

    Deliberately both a ``ValueError`` (every rejection in this reader is one,
    per contract §3.1) and a ``FileNotFoundError`` (what callers of the flat
    ``nosp_schema`` reader already catch).
    """


class HierarchicalHeader(NamedTuple):
    """Decoded 64-byte header."""

    magic: bytes
    version: int
    reserved16: int
    view_count: int
    node_count: int
    candidate_count: int
    node_record_size: int
    ct: float
    ci: float
    payload_crc32: int
    reserved: bytes

    @property
    def expected_file_size(self) -> int:
        """``64 + 52 * viewCount + nodeSize * nodeCount`` (684 in v1, 724 in v2)."""
        return expected_hier_file_size(self.view_count, self.node_count, self.version)


def expected_hier_file_size(view_count: int, node_count: int, version: int = HIER_VERSION) -> int:
    """Exact byte size implied by a (validated) header's counts."""
    return HIER_HEADER_SIZE + HIER_VIEW_SIZE * view_count + hier_node_size(version) * node_count


def load_hier_dataset(filepath: Union[str, Path]
                      ) -> Tuple[HierarchicalHeader, np.ndarray, np.ndarray]:
    """
    Load and strictly validate a ``NOSPHIE`` v1 hierarchical dataset.

    Returns ``(header, views, nodes)`` where ``views`` is an
    ``HIER_VIEW_DTYPE`` array of length ``header.view_count`` and ``nodes`` is an
    ``HIER_NODE_DTYPE`` array of length ``header.node_count``.

    Validation runs in the C++ reader's exact order and every rejection raises
    ``HierDatasetError`` (a ``ValueError``) carrying one actionable sentence;
    ``HierDatasetNotFoundError`` (also a ``FileNotFoundError``) covers the
    missing-file case.
    """
    path = Path(filepath)
    if not path.is_file():
        raise HierDatasetNotFoundError(
            f"File does not exist: {path} -- build it with nosp_hier_datagen "
            f"--mesh <obj> --out {path}")

    file_size = path.stat().st_size
    if file_size < HIER_HEADER_SIZE:
        raise HierDatasetError(
            f"File size smaller than header ({file_size} bytes) -- a NOSPHIE "
            f"header alone is {HIER_HEADER_SIZE} bytes, so this is not a "
            f"hierarchical dataset")

    with path.open("rb") as f:
        header_bytes = f.read(HIER_HEADER_SIZE)
        (
            magic,
            version,
            reserved16,
            view_count,
            node_count,
            candidate_count,
            node_record_size,
            ct,
            ci,
            payload_crc32,
            reserved,
        ) = struct.unpack(HIER_HEADER_FORMAT, header_bytes)

        if magic != HIER_MAGIC:
            raise HierDatasetError(
                f"Invalid magic identifier: expected {HIER_MAGIC!r} "
                f"(NOSPHIE hierarchical dataset), got {magic!r}")

        if version not in SUPPORTED_HIER_VERSIONS:
            raise HierDatasetError(
                f"Unsupported hierarchical dataset version {version} (found) vs "
                f"1 or 2 (supported by this build); regenerate the dataset "
                f"with the current exporter instead of reinterpreting this file")

        if node_record_size != hier_node_size(version):
            raise HierDatasetError(
                f"Node record size mismatch: header says {node_record_size}, "
                f"compiled record is {hier_node_size(version)} for version {version}")

        if candidate_count != HIER_CANDIDATE_COUNT:
            raise HierDatasetError(
                f"Unsupported candidate count {candidate_count} (found) vs "
                f"{HIER_CANDIDATE_COUNT} (expected); the per-node cost vector "
                f"layout is pinned to the frozen 153-candidate sweep")

        expected_size = expected_hier_file_size(view_count, node_count, version)
        if file_size != expected_size:
            raise HierDatasetError(
                f"File size corruption: expected {expected_size} bytes, got "
                f"{file_size} bytes")

        payload_bytes = f.read(expected_size - HIER_HEADER_SIZE)
        if len(payload_bytes) != expected_size - HIER_HEADER_SIZE:
            raise HierDatasetError(
                f"Unexpected EOF while reading records: expected "
                f"{expected_size - HIER_HEADER_SIZE} payload bytes, got "
                f"{len(payload_bytes)}")

    actual_crc = (zlib.crc32(payload_bytes) & 0xFFFFFFFF) if payload_bytes else 0
    if actual_crc != payload_crc32:
        raise HierDatasetError(
            f"CRC32 checksum mismatch: header says {payload_crc32}, calculated "
            f"{actual_crc}")

    header = HierarchicalHeader(
        magic=magic,
        version=version,
        reserved16=reserved16,
        view_count=view_count,
        node_count=node_count,
        candidate_count=candidate_count,
        node_record_size=node_record_size,
        ct=ct,
        ci=ci,
        payload_crc32=payload_crc32,
        reserved=reserved,
    )

    view_bytes = HIER_VIEW_SIZE * view_count
    views = np.frombuffer(payload_bytes, dtype=HIER_VIEW_DTYPE, count=view_count,
                          offset=0)
    nodes = np.frombuffer(payload_bytes, dtype=hier_node_dtype(version), count=node_count,
                          offset=view_bytes)
    _validate_hier_structure(header, views, nodes)
    _validate_hier_semantic_ranges(header, views, nodes)
    return header, views, nodes


def _validate_hier_semantic_ranges(header: HierarchicalHeader,
                                   views: np.ndarray,
                                   nodes: np.ndarray) -> None:
    """
    ADDITIONAL hardening pass, run AFTER the C++-ordered checks above.

    These five conditions are NOT tested by ``HierarchicalDatasetFile::Read`` (and
    therefore were not tested by the mirror above): they are value-range rules
    that a real labeler can never violate but a corrupt or hand-edited file can.
    Each is taken from the INDEPENDENT verifier
    ``playground/09_recursive_node_wise_predictor/scripts/verify_hier_format.py``,
    which re-derives the format from ``HierarchicalDatasetExporter.hpp`` rather
    than importing these dtypes:

    * ``axis`` outside 0..2 - ``SplitPlane`` can only index an axis 0..2;
    * ``t`` outside [0, 1] - the labeler's offset is a normalized in-box offset;
    * an internal node owning 0 triangles - ``ValidateSplit`` rejects an empty
      side, so no successful split record can look like this;
    * ``nearTie`` outside {0, 1} - the record field is a boolean;
    * a root whose ``depth`` is not 0.

    Deliberately placed in a SEPARATE function so the frozen C++ order and its
    error wording stay byte-comparable, and so a reviewer can see exactly what is
    additional to the engine's own reader. Rejecting these is strictly more
    conservative: every file the C++ reader accepts and that a correct labeler
    could have produced still loads.
    """
    for i in range(header.view_count):
        view = views[i]
        first = int(view["firstNodeIndex"])
        count = int(view["nodeCount"])
        for j in range(count):
            node = nodes[first + j]
            axis = int(node["axis"])
            t = float(node["t"])
            if axis < 0:
                continue
            where = f"view {i} node {j}"
            max_axis = 3 if header.version == HIER_VERSION_V2 else 2
            if not 0 <= axis <= max_axis:
                raise HierDatasetError(
                    f"Semantic validation failed: {where} axis {axis} is not 0..{max_axis}")
            if header.version == HIER_VERSION_V2:
                fam = int(node["familyId"])
                if fam > 4 or (axis == 3) != (fam != 0):
                    raise HierDatasetError(
                        f"Semantic validation failed: {where} axis {axis} disagrees with "
                        f"familyId {fam} (axis 3 iff a non-axis family 1..4)")
            if not 0.0 <= t <= 1.0:
                raise HierDatasetError(
                    f"Semantic validation failed: {where} t {t} is outside the "
                    f"normalized [0, 1] range")
            if int(node["triCount"]) <= 0:
                raise HierDatasetError(
                    f"Semantic validation failed: {where} an internal node owns 0 "
                    f"triangles")
    for i in range(header.view_count):
        view = views[i]
        first = int(view["firstNodeIndex"])
        count = int(view["nodeCount"])
        for j in range(count):
            node = nodes[first + j]
            near_tie = int(node["nearTie"])
            if near_tie not in (0, 1):
                raise HierDatasetError(
                    f"Semantic validation failed: view {i} node {j} nearTie is "
                    f"{near_tie}, expected 0 or 1")
            if j == 0 and int(node["depth"]) != 0:
                raise HierDatasetError(
                    f"Semantic validation failed: view {i} node 0 the root's depth "
                    f"is {int(node['depth'])}, expected 0")


def _validate_hier_structure(header: HierarchicalHeader,
                             views: np.ndarray,
                             nodes: np.ndarray) -> None:
    """
    Structural rules, checked only AFTER the CRC has passed (the C++ order).

    View node counts sum to ``header.node_count``; ``firstNodeIndex`` arithmetic;
    node records grouped per view in view order with ``nodeIndex`` 0..count-1;
    ``parent`` invalid iff ``nodeIndex == 0``, else a valid index BELOW it in the
    same view; at most two children per parent; ``depth <= appliedDepth``;
    ``isLeaf == (axis < 0)``.
    """
    # --- Pass 1: per-view node ranges (mirrors the C++ running counter) -----
    running = 0
    for i in range(header.view_count):
        view = views[i]
        first = int(view["firstNodeIndex"])
        count = int(view["nodeCount"])
        if first != running:
            raise HierDatasetError(
                f"Structural validation failed: view {i} firstNodeIndex is {first}, "
                f"expected {running}")
        if count > header.node_count - running:
            raise HierDatasetError(
                f"Structural validation failed: view {i} nodeCount overruns the "
                f"payload (nodeCount {count} > remaining {header.node_count - running})")
        running += count
    if running != header.node_count:
        raise HierDatasetError(
            f"Structural validation failed: view node counts sum to {running}, "
            f"header says {header.node_count}")

    # --- Pass 2: per-node invariants, in view order -------------------------
    for i in range(header.view_count):
        view = views[i]
        first = int(view["firstNodeIndex"])
        count = int(view["nodeCount"])
        applied_depth = int(view["appliedDepth"])
        # Children are counted PER PARENT across the whole preorder: a run-based
        # counter would miss a third child whose siblings are interrupted by
        # another parent's subtree (the C++ comment says exactly this).
        child_count = np.zeros(count, dtype=np.uint8)
        for j in range(count):
            node = nodes[first + j]
            view_index = int(node["viewIndex"])
            if view_index != i:
                raise HierDatasetError(
                    f"Structural validation failed: node {j} of view {i} carries "
                    f"viewIndex {view_index}")
            node_index = int(node["nodeIndex"])
            if node_index != j:
                raise HierDatasetError(
                    f"Structural validation failed: nodeIndex {node_index} out of "
                    f"preorder position {j} in view {i}")
            depth = int(node["depth"])
            if depth > applied_depth:
                raise HierDatasetError(
                    f"Structural validation failed: node depth {depth} exceeds view "
                    f"appliedDepth {applied_depth} (view {i} node {j})")
            axis = int(node["axis"])
            is_leaf = int(node["isLeaf"])
            if (is_leaf != 0) != (axis < 0):
                raise HierDatasetError(
                    f"Structural validation failed: node {j} isLeaf/axis disagree "
                    f"(isLeaf={is_leaf}, axis={axis})")

            parent = int(node["parent"])
            if j == 0:
                if parent != HIER_INVALID_NODE:
                    raise HierDatasetError(
                        f"Structural validation failed: root node of view {i} must "
                        f"have an invalid parent, got {parent}")
            else:
                if parent == HIER_INVALID_NODE:
                    raise HierDatasetError(
                        f"Structural validation failed: non-root node {j} of view "
                        f"{i} has no parent")
                if parent >= j:
                    raise HierDatasetError(
                        f"Structural validation failed: node {j} parent {parent} is "
                        f"not below it in preorder (parent must precede child)")
                child_count[parent] += 1
                if child_count[parent] > 2:
                    raise HierDatasetError(
                        f"Structural validation failed: node {parent} has more than "
                        f"two children")


def describe_hier_dataset(header: HierarchicalHeader,
                          views: np.ndarray,
                          nodes: np.ndarray) -> str:
    """One human-readable summary line set for a validated dataset (CLI output)."""
    lines = [
        f"magic={header.magic!r} version={header.version} "
        f"views={header.view_count} nodes={header.node_count} "
        f"candidateCount={header.candidate_count} "
        f"nodeRecordSize={header.node_record_size} "
        f"ct={header.ct} ci={header.ci} "
        f"crc32={header.payload_crc32:#010x} "
        f"bytes={header.expected_file_size}",
    ]
    for i in range(header.view_count):
        view = views[i]
        first = int(view["firstNodeIndex"])
        count = int(view["nodeCount"])
        leaves = int(np.count_nonzero(nodes["isLeaf"][first:first + count])) if count else 0
        infinite = (int(np.count_nonzero(np.isinf(nodes["cost"][first:first + count])))
                    if count else 0)
        lines.append(
            f"  view {i}: nodes={count} firstNodeIndex={first} "
            f"appliedDepth={int(view['appliedDepth'])} "
            f"footprint={float(view['footprint']):.6f} "
            f"pos=({float(view['pose']['posX']):.6f}, "
            f"{float(view['pose']['posY']):.6f}, "
            f"{float(view['pose']['posZ']):.6f}) "
            f"fov={float(view['pose']['fov']):.6f} "
            f"viewpointId={int(view['pose']['viewpointId'])} "
            f"leaves={leaves} infCosts={infinite}")
    return "\n".join(lines)


def main(argv=None) -> int:
    """
    Read-only smoke entry point: validate and describe a ``.hier`` file.

    Exit 0 on success, 2 on usage error, 3 when the file cannot be read.
    Never writes anything, and never synthesizes a dataset (this module has no
    writer by contract).
    """
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python tools/training/nosp_hier_schema.py <path.hier>",
              file=sys.stderr)
        return 2
    path = Path(args[0])
    try:
        header, views, nodes = load_hier_dataset(path)
    except HierDatasetError as exc:
        print(f"[hier] FAILED {path}: {exc}", file=sys.stderr)
        return 3
    print(f"[hier] {path}")
    print(describe_hier_dataset(header, views, nodes))
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI smoke path
    raise SystemExit(main())
