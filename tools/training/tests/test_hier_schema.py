"""
Schema tests for the NOSPHIE v1 hierarchical dataset reader
(tools/training/tests/test_hier_schema.py).

Contract: ``playground/09_recursive_node_wise_predictor/CONTRACT.md`` §3.1 and
§3.7. Three independent layers of coverage:

1. **Packed-layout pins.** ``itemsize`` and byte-offset assertions for the
   64/52/684 record layout. These fail loudly if a field is reordered, because a
   reordered field would read a C++-written file shifted and parse "successfully"
   with wrong numbers.

2. **Cross-language round trip** against the committed fixture
   ``tools/training/tests/fixtures/hier_export_fixture.hier``, produced by the
   C++ ``nosp_hier_datagen --fixture``. These tests are the ONLY proof that the
   Python reader agrees with the C++ writer, and they SKIP with an explicit
   reason while that fixture is absent (the C++ workstream owns it). The fixture
   bytes are never synthesized here -- doing so would defeat the entire point of
   a cross-language check.

3. **The corruption matrix.** Every rejection path is driven and asserted to
   raise ``HierDatasetError`` (a ``ValueError``) naming its own condition.

On (3): reaching a rejection path needs a well-formed file to corrupt, and the
committed fixture does not exist yet, so this module builds a MINIMAL
structurally-valid payload with the module's own dtypes
(``_build_hier_bytes``) purely as a test input. That helper is NOT the fixture,
is never written to ``fixtures/``, and no cross-language claim is made from it:
it exists so the validation order and the error wording are verified now rather
than after the C++ binary lands. Section 2 additionally repeats two of the same
corruptions on a byte-copy of the REAL fixture whenever it is present.
"""

from __future__ import annotations

import json
import math
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from nosp_hier_schema import (  # noqa: E402
    HIER_NODE_SIZE_V2,
    HIER_NODE_V2_DTYPE,
    HIER_VERSION_V2,
    hier_node_dtype,
    HIER_CANDIDATE_COUNT,
    HIER_HEADER_FORMAT,
    HIER_HEADER_SIZE,
    HIER_INVALID_NODE,
    HIER_MAGIC,
    HIER_NODE_DTYPE,
    HIER_NODE_SIZE,
    HIER_VERSION,
    HIER_VIEW_DTYPE,
    HIER_VIEW_SIZE,
    HierDatasetError,
    HierDatasetNotFoundError,
    describe_hier_dataset,
    expected_hier_file_size,
    load_hier_dataset,
)
from nosp_hier_features import (  # noqa: E402
    CAMERA_FEATURE_COUNT,
    CAMERA_FEATURE_ORDER,
    HIER_MAX_DEPTH,
    NODE_FEATURE_COUNT,
    NODE_FEATURE_ORDER,
    HierFeatureError,
    build_dataset_samples,
    build_view_samples,
    camera_feature_vector,
    camera_from_pose_record,
    classify_triangle_sides,
    dominant_pca_axis,
    load_obj_mesh,
    node_feature_vector,
    parse_obj_mesh,
    reconstruct_triangle_subsets,
)
import eval_recursive_predictor as eval_cli  # noqa: E402
from nosp_schema import load_nosp_dataset  # noqa: E402

TESTS_DIR = Path(__file__).resolve().parent
FIXTURE = TESTS_DIR / "fixtures" / "hier_export_fixture.hier"
_FIXTURE_MISSING_REASON = (
    "cross-language fixture tools/training/tests/fixtures/hier_export_fixture.hier "
    "is absent: it is produced by the C++ workstream via "
    "`nosp_hier_datagen --mesh external/3d/bunny.obj.txt --out <tmp>.hier "
    "--fixture tools/training/tests/fixtures/hier_export_fixture.hier`. "
    "These tests are written against it and intentionally do not synthesize its "
    "bytes in Python."
)


# ---------------------------------------------------------------------------
# 1. Packed-layout pins
# ---------------------------------------------------------------------------


def test_layout_sizes_and_dtypes():
    """64/52/684 with 153 candidates -- the C++ static_asserts, mirrored."""
    assert HIER_MAGIC == b"NOSPHIE\0"
    assert HIER_VERSION == 1
    assert HIER_HEADER_SIZE == 64
    assert HIER_VIEW_SIZE == 52
    assert HIER_NODE_SIZE == 684
    assert HIER_CANDIDATE_COUNT == 153
    assert HIER_INVALID_NODE == 0xFFFFFFFF

    assert struct.calcsize(HIER_HEADER_FORMAT) == HIER_HEADER_SIZE
    assert HIER_VIEW_DTYPE.itemsize == HIER_VIEW_SIZE
    assert HIER_NODE_DTYPE.itemsize == HIER_NODE_SIZE
    assert HIER_NODE_DTYPE["costVector"].itemsize == 4 * HIER_CANDIDATE_COUNT


def test_view_record_byte_offsets():
    """Field offsets must equal the C++ struct's or every later field shifts."""
    expected = {"pose": 0, "nodeCount": 36, "firstNodeIndex": 40,
                "appliedDepth": 44, "footprint": 48}
    for name, offset in expected.items():
        assert HIER_VIEW_DTYPE.fields[name][1] == offset, name
    # The shared camera pose record keeps the flat v2 layout (frozen elsewhere).
    assert HIER_VIEW_DTYPE["pose"].itemsize == 36


def test_node_record_byte_offsets():
    expected = {"boxMin": 0, "boxMax": 12, "viewIndex": 24, "nodeIndex": 28,
                "depth": 32, "parent": 36, "axis": 40, "t": 44, "cost": 48,
                "sahCost": 52, "headroomPct": 56, "nearTie": 60, "isLeaf": 61,
                "_reserved8": 62, "triCount": 64, "rayCount": 68,
                "costVector": 72}
    for name, offset in expected.items():
        assert HIER_NODE_DTYPE.fields[name][1] == offset, name
    assert 72 + 4 * HIER_CANDIDATE_COUNT == HIER_NODE_SIZE


def test_layout_dtypes_are_packed():
    """
    Packed: the fields account for every byte of ``itemsize``, so no padding word
    can be hiding between them. A missing ``align=False`` or an inserted pad would
    break this, and a padded record would misread every field after the pad.
    """
    def packed_field_bytes(dtype) -> int:
        return sum(dtype[name].itemsize for name in dtype.names)

    for dtype in (HIER_VIEW_DTYPE, HIER_NODE_DTYPE):
        assert dtype.isalignedstruct is False, dtype
        assert packed_field_bytes(dtype) == dtype.itemsize, (
            dtype, packed_field_bytes(dtype))
        for name in dtype.names:
            field_dtype = dtype[name].base
            if field_dtype.kind == "V":       # the nested camera pose record
                assert packed_field_bytes(field_dtype) == field_dtype.itemsize

    # Signedness matters: `axis` is int32 (-1 means leaf) and `t` is float32.
    assert HIER_NODE_DTYPE["axis"].base.kind == "i"
    assert HIER_NODE_DTYPE["axis"].base.itemsize == 4
    assert HIER_NODE_DTYPE["t"].base.kind == "f"
    assert HIER_NODE_DTYPE["t"].base.itemsize == 4
    for name in ("viewIndex", "nodeIndex", "depth", "parent", "triCount",
                 "rayCount"):
        assert HIER_NODE_DTYPE[name].base.kind == "u", name
    for name in ("nearTie", "isLeaf"):
        assert HIER_NODE_DTYPE[name].base.itemsize == 1, name


def test_layout_is_little_endian_on_the_wire():
    """
    Endianness asserted on BYTES, not on ``dtype.byteorder``: NumPy reports ``'='``
    for a little-endian explicit dtype on a little-endian host, so the descriptor
    cannot distinguish `<u4` from native. Packing a known value and inspecting the
    bytes can, and it is the property the C++ `#pragma pack` reader depends on.
    """
    node = np.zeros(1, dtype=HIER_NODE_DTYPE)
    node[0]["viewIndex"] = 0x01020304
    node[0]["axis"] = -2
    node[0]["t"] = 1.0
    raw = node.tobytes()

    offset = HIER_NODE_DTYPE.fields["viewIndex"][1]
    assert raw[offset:offset + 4] == b"\x04\x03\x02\x01"
    offset = HIER_NODE_DTYPE.fields["axis"][1]
    assert raw[offset:offset + 4] == b"\xfe\xff\xff\xff"
    offset = HIER_NODE_DTYPE.fields["t"][1]
    assert raw[offset:offset + 4] == struct.pack("<f", 1.0)

    # The header packs little-endian too: magic, then version as 01 00.
    header = struct.pack(HIER_HEADER_FORMAT, HIER_MAGIC, HIER_VERSION, 0, 1, 2,
                         HIER_CANDIDATE_COUNT, HIER_NODE_SIZE, 1.0, 1.2, 0,
                         b"\x00" * 24)
    assert header[:8] == b"NOSPHIE\0"
    assert header[8:10] == b"\x01\x00"


def test_expected_file_size_helper():
    assert expected_hier_file_size(0, 0) == 64
    assert expected_hier_file_size(3, 8) == 64 + 52 * 3 + 684 * 8


# ---------------------------------------------------------------------------
# Synthetic-but-minimal input for the validation matrix
#
# NOT the cross-language fixture. See the module docstring: this exists so the
# corruption matrix is verified before the C++ producer lands.
# ---------------------------------------------------------------------------


def _node(view_index: int, node_index: int, depth: int, parent: int, axis: int,
          t: float, is_leaf: int, tri_count: int, ray_count: int,
          cost: float = 0.0) -> Dict:
    return {"viewIndex": view_index, "nodeIndex": node_index, "depth": depth,
            "parent": parent, "axis": axis, "t": t, "isLeaf": is_leaf,
            "triCount": tri_count, "rayCount": ray_count, "cost": cost,
            "boxMin": np.asarray([0.0, 0.0, 0.0], dtype=np.float32),
            "boxMax": np.asarray([1.0, 1.0, 1.0], dtype=np.float32)}


def _default_payload() -> Tuple[List[Dict], List[Dict]]:
    """
    Two views / four nodes: view 0 is a depth-1 tree (root split, two leaves),
    view 1 is a single leaf root. Leaf costs are +inf, which the format
    documents as the EXPECTED value for unmeasured leaves.
    """
    inf = float("inf")
    views = [
        {"nodeCount": 3, "firstNodeIndex": 0, "appliedDepth": 1, "footprint": 0.42},
        {"nodeCount": 1, "firstNodeIndex": 3, "appliedDepth": 0, "footprint": 0.05},
    ]
    nodes = [
        _node(0, 0, 0, HIER_INVALID_NODE, 1, 0.5, 0, 120, 40, cost=1234.5),
        _node(0, 1, 1, 0, -1, 0.5, 1, 70, 25, cost=inf),
        _node(0, 2, 1, 0, -1, 0.5, 1, 50, 15, cost=inf),
        _node(1, 0, 0, HIER_INVALID_NODE, -1, 0.5, 1, 120, 12, cost=inf),
    ]
    return views, nodes


def _build_hier_bytes(views: Optional[List[Dict]] = None,
                      nodes: Optional[List[Dict]] = None,
                      *,
                      version: int = HIER_VERSION,
                      record_size: int = HIER_NODE_SIZE,
                      candidate_count: int = HIER_CANDIDATE_COUNT,
                      magic: bytes = HIER_MAGIC,
                      crc_override: Optional[int] = None,
                      truncate: int = 0) -> bytes:
    """Pack a minimal NOSPHIE payload. Test input only -- see the module docstring."""
    if views is None or nodes is None:
        views, nodes = _default_payload()

    view_array = np.zeros(len(views), dtype=HIER_VIEW_DTYPE)
    for i, view in enumerate(views):
        view_array[i]["pose"]["posX"] = 0.1 * (i + 1)
        view_array[i]["pose"]["posY"] = 0.2
        view_array[i]["pose"]["posZ"] = 0.3
        view_array[i]["pose"]["rotW"] = 1.0
        view_array[i]["pose"]["fov"] = 45.0
        view_array[i]["pose"]["viewpointId"] = i
        for key, value in view.items():
            view_array[i][key] = value

    node_array = np.zeros(len(nodes), dtype=hier_node_dtype(version))
    for i, node in enumerate(nodes):
        for key, value in node.items():
            node_array[i][key] = value

    payload = view_array.tobytes() + node_array.tobytes()
    crc = (zlib.crc32(payload) & 0xFFFFFFFF) if crc_override is None else crc_override
    header = struct.pack(HIER_HEADER_FORMAT, magic, version, 0, len(views),
                         len(nodes), candidate_count, record_size, 1.0, 1.2, crc,
                         b"\x00" * 24)
    blob = header + payload
    if truncate:
        blob = blob[:-truncate]
    return blob


def _write(tmp_path: Path, blob: bytes, name: str = "case.hier") -> Path:
    path = tmp_path / name
    path.write_bytes(blob)
    return path


def _repack_with_payload_edits(base_views: List[Dict], base_nodes: List[Dict],
                               **overrides) -> bytes:
    """Rebuild a payload with edited records and a RECOMPUTED CRC."""
    return _build_hier_bytes(base_views, base_nodes, **overrides)


# ---------------------------------------------------------------------------
# 3. Corruption matrix -- header-level rejections
# ---------------------------------------------------------------------------


def test_missing_file_raises_value_error_and_filenotfound(tmp_path):
    with pytest.raises(HierDatasetError) as excinfo:
        load_hier_dataset(tmp_path / "nope.hier")
    # Every rejection in this reader is a ValueError (contract §3.1)...
    assert isinstance(excinfo.value, ValueError)
    # ...and the missing-file case stays catchable as FileNotFoundError.
    assert isinstance(excinfo.value, FileNotFoundError)
    assert "File does not exist" in str(excinfo.value)


def test_truncated_below_header(tmp_path):
    path = _write(tmp_path, b"NOSPHIE\0" + b"\x00" * 10)
    with pytest.raises(HierDatasetError, match="smaller than header"):
        load_hier_dataset(path)


def test_bad_magic(tmp_path):
    path = _write(tmp_path, _build_hier_bytes(magic=b"NOTSPHIE"))
    with pytest.raises(HierDatasetError, match="Invalid magic identifier"):
        load_hier_dataset(path)


def test_wrong_version(tmp_path):
    path = _write(tmp_path, _build_hier_bytes(version=HIER_VERSION_V2 + 1))
    with pytest.raises(HierDatasetError, match="Unsupported hierarchical dataset version"):
        load_hier_dataset(path)


def test_wrong_node_record_size(tmp_path):
    path = _write(tmp_path, _build_hier_bytes(record_size=672))
    with pytest.raises(HierDatasetError, match="Node record size mismatch"):
        load_hier_dataset(path)


def test_wrong_candidate_count(tmp_path):
    path = _write(tmp_path, _build_hier_bytes(candidate_count=150))
    with pytest.raises(HierDatasetError, match="Unsupported candidate count"):
        load_hier_dataset(path)


def test_truncated_payload(tmp_path):
    """A file cut short fails the exact-size check, before any CRC work."""
    path = _write(tmp_path, _build_hier_bytes(truncate=8))
    with pytest.raises(HierDatasetError, match="File size corruption"):
        load_hier_dataset(path)


def test_extra_trailing_bytes(tmp_path):
    path = _write(tmp_path, _build_hier_bytes() + b"\x00" * 4)
    with pytest.raises(HierDatasetError, match="File size corruption"):
        load_hier_dataset(path)


def test_bit_flip_in_payload_reports_crc(tmp_path):
    """A single flipped payload bit must be caught by the CRC, not by structure."""
    blob = bytearray(_build_hier_bytes())
    flipped_index = HIER_HEADER_SIZE + HIER_VIEW_SIZE * 2 + 20   # inside a node record
    blob[flipped_index] ^= 0x01
    path = _write(tmp_path, bytes(blob))
    with pytest.raises(HierDatasetError, match="CRC32 checksum mismatch"):
        load_hier_dataset(path)


def test_crc_override_mismatch(tmp_path):
    path = _write(tmp_path, _build_hier_bytes(crc_override=0xDEADBEEF))
    with pytest.raises(HierDatasetError, match="CRC32 checksum mismatch"):
        load_hier_dataset(path)


# ---------------------------------------------------------------------------
# 3. Corruption matrix -- structural rejections (CRC recomputed on purpose)
# ---------------------------------------------------------------------------


def test_view_counts_do_not_sum(tmp_path):
    """Per-view counts are each plausible but do not add up to the header's total."""
    views, nodes = _default_payload()
    views[0]["nodeCount"] = 1
    views[1]["firstNodeIndex"] = 1
    views[1]["nodeCount"] = 1            # 1 + 1 = 2 != header nodeCount 4
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="view node counts sum to 2, header says 4"):
        load_hier_dataset(path)


def test_bad_first_node_index(tmp_path):
    views, nodes = _default_payload()
    views[1]["firstNodeIndex"] = 7       # must equal the running total (3)
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="view 1 firstNodeIndex is 7"):
        load_hier_dataset(path)


def test_node_count_overruns_payload(tmp_path):
    views, nodes = _default_payload()
    views[0]["nodeCount"] = 99
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="nodeCount overruns the payload"):
        load_hier_dataset(path)


def test_malformed_parent_link_forward_reference(tmp_path):
    """A parent at or above its own index breaks the preorder guarantee."""
    views, nodes = _default_payload()
    nodes[1]["parent"] = 2               # sibling, not an ancestor: 2 >= 1
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError,
                       match="not below it in preorder"):
        load_hier_dataset(path)


def test_malformed_parent_link_missing_root_parent(tmp_path):
    """A non-root node with the invalid sentinel as its parent."""
    views, nodes = _default_payload()
    nodes[1]["parent"] = HIER_INVALID_NODE
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="has no parent"):
        load_hier_dataset(path)


def test_root_with_a_real_parent(tmp_path):
    views, nodes = _default_payload()
    nodes[0]["parent"] = 0
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="must have an invalid parent"):
        load_hier_dataset(path)


def test_third_child_is_rejected(tmp_path):
    """Binary-tree arity: a third child under one parent is structural corruption."""
    views, nodes = _default_payload()
    views[0]["nodeCount"] = 4
    views[1]["firstNodeIndex"] = 4
    third_child = _node(0, 3, 1, 0, -1, 0.5, 1, 10, 4, cost=float("inf"))
    view1_node = _node(1, 0, 0, HIER_INVALID_NODE, -1, 0.5, 1, 120, 12,
                       cost=float("inf"))
    nodes = nodes[:3] + [third_child, view1_node]
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="more than two children"):
        load_hier_dataset(path)


def test_node_index_out_of_preorder(tmp_path):
    views, nodes = _default_payload()
    nodes[2]["nodeIndex"] = 1            # position 2 must carry nodeIndex 2
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="out of preorder position"):
        load_hier_dataset(path)


def test_view_index_mismatch(tmp_path):
    views, nodes = _default_payload()
    nodes[3]["viewIndex"] = 0            # belongs to view 1's record range
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="carries viewIndex 0"):
        load_hier_dataset(path)


def test_depth_exceeds_applied_depth(tmp_path):
    views, nodes = _default_payload()
    views[0]["appliedDepth"] = 0
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="exceeds view appliedDepth"):
        load_hier_dataset(path)


def test_is_leaf_axis_disagreement(tmp_path):
    views, nodes = _default_payload()
    nodes[1]["isLeaf"] = 0               # axis is -1, so it must be a leaf
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="isLeaf/axis disagree"):
        load_hier_dataset(path)


def test_axis_negative_but_marked_internal(tmp_path):
    views, nodes = _default_payload()
    nodes[1]["axis"] = 2                 # leaf flag says leaf, axis says internal
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="isLeaf/axis disagree"):
        load_hier_dataset(path)


# ---------------------------------------------------------------------------
# Semantic-range hardening (the INDEPENDENT verifier's rules)
#
# `verify_hier_format.py` re-derives the format from the C++ header instead of
# importing these dtypes, and it tests five value-range rules that
# `HierarchicalDatasetFile::Read` does NOT. `nosp_hier_schema` mirrors the C++
# reader by contract, so these are an ADDITIONAL pass, kept in their own function
# so the frozen C++ order and wording stay byte-comparable. Each rule below is
# taken from the verifier's `verify()`, and each is asserted here.
# ---------------------------------------------------------------------------


def test_semantic_axis_outside_0_2(tmp_path):
    """`SplitPlane` can only index axis 0..2, so a record outside it is corrupt."""
    views, nodes = _default_payload()
    nodes[0]["axis"] = 7                 # still internal, so isLeaf/axis agree
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="axis 7 is not 0..2"):
        load_hier_dataset(path)


def test_semantic_t_above_one(tmp_path):
    views, nodes = _default_payload()
    nodes[0]["t"] = 1.5
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError,
                       match=r"t 1\.5 is outside the normalized \[0, 1\] range"):
        load_hier_dataset(path)


def test_semantic_t_below_zero(tmp_path):
    views, nodes = _default_payload()
    nodes[0]["t"] = -0.25
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError,
                       match=r"t -0\.25 is outside the normalized \[0, 1\] range"):
        load_hier_dataset(path)


def test_semantic_internal_node_with_zero_triangles(tmp_path):
    """`ValidateSplit` rejects an empty side, so no real split record looks like this."""
    views, nodes = _default_payload()
    nodes[0]["triCount"] = 0
    nodes[0]["axis"] = 0                 # keep it internal
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="an internal node owns 0 triangles"):
        load_hier_dataset(path)


def test_semantic_near_tie_out_of_range(tmp_path):
    """`nearTie` is a boolean record field, not a count."""
    views, nodes = _default_payload()
    nodes[0]["nearTie"] = 7
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError, match="nearTie is 7, expected 0 or 1"):
        load_hier_dataset(path)


def test_semantic_root_depth_not_zero(tmp_path):
    views, nodes = _default_payload()
    views[0]["appliedDepth"] = 2
    nodes[0]["depth"] = 1                # passes depth <= appliedDepth, but a root is 0
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    with pytest.raises(HierDatasetError,
                       match="the root's depth is 1, expected 0"):
        load_hier_dataset(path)


def test_semantic_boundary_values_still_load(tmp_path):
    """The hardening must not reject the LEGAL ends of each range."""
    views, nodes = _default_payload()
    nodes[0]["axis"] = 2
    nodes[0]["t"] = 0.0
    nodes[0]["nearTie"] = 1
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes))
    header, _views, loaded = load_hier_dataset(path)
    assert int(loaded["axis"][0]) == 2
    assert float(loaded["t"][0]) == 0.0
    assert int(loaded["nearTie"][0]) == 1
    assert header.node_count == 4

    nodes[0]["t"] = 1.0
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes),
                  "upper.hier")
    _header, _views, loaded = load_hier_dataset(path)
    assert float(loaded["t"][0]) == 1.0


# ---------------------------------------------------------------------------
# Cross-check against the INDEPENDENT verifier
#
# `playground/09_recursive_node_wise_predictor/scripts/verify_hier_format.py`
# implements the format a third time, from the C++ header rather than from these
# dtypes. A disagreement between it and this reader is a real finding, so both
# directions are pinned below: agreement on real files, and agreement on every
# rule the two share.
# ---------------------------------------------------------------------------

VERIFIER = (REPO_ROOT / "playground" / "09_recursive_node_wise_predictor"
            / "scripts" / "verify_hier_format.py")


def _run_verifier(path: Path):
    """(exit_code, [problem lines]) from the independent verifier."""
    proc = subprocess.run([sys.executable, str(VERIFIER), str(path)],
                          capture_output=True, text=True, cwd=str(REPO_ROOT))
    problems = [ln.strip() for ln in (proc.stdout or "").splitlines()
                if ln.strip().startswith("- ")]
    return proc.returncode, problems


def _verifier_available() -> bool:
    return VERIFIER.is_file()


@pytest.mark.skipif(not _verifier_available(), reason="independent verifier absent")
def test_independent_verifier_agrees_on_the_committed_fixture():
    """
    The strongest available cross-check: a third implementation, written from the
    C++ header, must call the fixture VALID exactly as this reader does.
    """
    if not FIXTURE.is_file():
        pytest.skip(_FIXTURE_MISSING_REASON)
    code, problems = _run_verifier(FIXTURE)
    assert code == 0, f"independent verifier rejected the fixture: {problems}"
    # ...and this reader accepts it.
    header, views, nodes = load_hier_dataset(FIXTURE)
    assert header.view_count == 3 and header.node_count == 8


@pytest.mark.skipif(not _verifier_available(), reason="independent verifier absent")
def test_independent_verifier_agrees_on_every_shared_rejection(tmp_path):
    """
    For each condition BOTH implementations detect, both must reject. This is the
    agreement half of the cross-check; the known remaining divergence is pinned by
    its own test below.
    """
    cases = {
        "bad_magic": lambda v, n: None,
        "isLeaf_axis_disagree": lambda v, n: n[1].update(isLeaf=0),
        "parent_not_below": lambda v, n: n[1].update(parent=2),
        "root_bad_parent": lambda v, n: n[0].update(parent=0),
        "depth_exceeds_applied": lambda v, n: n[1].update(depth=2),
        "axis_out_of_range": lambda v, n: n[0].update(axis=7),
        "t_above_one": lambda v, n: n[0].update(t=1.5),
        "nearTie_out_of_range": lambda v, n: n[0].update(nearTie=7),
        "internal_tricount_zero": lambda v, n: n[0].update(triCount=0),
        "root_depth_nonzero": lambda v, n: n[0].update(depth=1),
    }
    for name, mutate in cases.items():
        views, nodes = _default_payload()
        if mutate is not None:
            mutate(views, nodes)
        blob = _repack_with_payload_edits(views, nodes)
        if name == "bad_magic":
            blob = _build_hier_bytes(views, nodes, magic=b"NOTSPHIE")
        path = _write(tmp_path, blob, f"{name}.hier")

        code, problems = _run_verifier(path)
        assert code != 0, f"{name}: the verifier accepted a corrupt file"
        with pytest.raises(HierDatasetError):
            load_hier_dataset(path)


@pytest.mark.skipif(not _verifier_available(), reason="independent verifier absent")
def test_binary_tree_arity_rule_is_enforced_by_both_readers(tmp_path):
    """
    A parent with THREE children must be rejected by BOTH readers.

    This began as a pinned KNOWN DIVERGENCE: the independent verifier had no
    arity rule, so it accepted a tree neither this reader nor
    `HierarchicalDatasetFile::Read` accepts -- it was not a complete oracle.
    The verifier has since gained the rule (CONTRACT 3.1.1 puts binary arity in
    the format/structural tier), so this test now asserts agreement.
    """
    views, nodes = _default_payload()
    views[0]["nodeCount"] = 4
    views[1]["firstNodeIndex"] = 4
    nodes = nodes[:3] + [
        _node(0, 3, 1, 0, -1, 0.5, 1, 10, 4, cost=float("inf")),
        _node(1, 0, 0, HIER_INVALID_NODE, -1, 0.5, 1, 120, 12, cost=float("inf")),
    ]
    path = _write(tmp_path, _repack_with_payload_edits(views, nodes), "arity.hier")

    with pytest.raises(HierDatasetError, match="more than two children"):
        load_hier_dataset(path)

    code, problems = _run_verifier(path)
    assert code != 0, "the independent verifier must reject a 3-child tree"
    assert any("BINARY" in p or "at most 2 children" in p for p in problems), problems


# ---------------------------------------------------------------------------
# The synthetic payload itself must be ACCEPTED, or the matrix above would be
# asserting rejections for the wrong reason.
# ---------------------------------------------------------------------------


def test_synthetic_validation_input_is_valid(tmp_path):
    """
    Guards the corruption matrix: the unmodified synthetic payload must load.
    Explicitly NOT a cross-language claim -- it only proves the corruption cases
    above fail for the reason each test names.
    """
    path = _write(tmp_path, _build_hier_bytes())
    header, views, nodes = load_hier_dataset(path)
    assert header.magic == HIER_MAGIC
    assert header.version == HIER_VERSION
    assert header.view_count == 2
    assert header.node_count == 4
    assert header.candidate_count == HIER_CANDIDATE_COUNT
    assert header.node_record_size == HIER_NODE_SIZE
    assert views.shape == (2,)
    assert nodes.shape == (4,)
    assert header.expected_file_size == path.stat().st_size
    # Leaf costs round-trip as +inf, which the format documents as expected.
    assert np.isinf(nodes["cost"][1])
    assert np.isinf(nodes["cost"][2])
    assert np.isinf(nodes["cost"][3])
    assert np.isfinite(nodes["cost"][0])
    assert describe_hier_dataset(header, views, nodes)


# ---------------------------------------------------------------------------
# 2. Cross-language round trip on the committed C++ fixture
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_loads_and_matches_its_own_header():
    """The committed fixture: header arithmetic, CRCs and counts all agree."""
    header, views, nodes = load_hier_dataset(FIXTURE)
    file_size = FIXTURE.stat().st_size

    assert header.magic == HIER_MAGIC
    assert header.version == HIER_VERSION
    assert header.candidate_count == HIER_CANDIDATE_COUNT
    assert header.node_record_size == HIER_NODE_SIZE
    assert header.expected_file_size == file_size
    assert views.shape == (header.view_count,)
    assert nodes.shape == (header.node_count,)
    # Contract §2.3: the fixture is the deterministic 3-view / 8-node payload.
    assert header.view_count == 3
    assert header.node_count == 8


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_view_records_are_grouped_and_ordered():
    """
    The real committed fixture is 3 views / 8 nodes: view 0 = 7 nodes
    (appliedDepth 3), view 1 = 1 node, view 2 = 0 nodes. An EMPTY view is legal --
    the C++ writer documents "invalid/empty labels are allowed and contribute
    nodeCount 0" -- so the grouping assertions must accept a zero-node range and
    still check the ``firstNodeIndex`` arithmetic across it.
    """
    header, views, nodes = load_hier_dataset(FIXTURE)
    running = 0
    for i in range(header.view_count):
        view = views[i]
        assert int(view["firstNodeIndex"]) == running
        count = int(view["nodeCount"])
        if count > 0:
            assert np.array_equal(nodes["nodeIndex"][running:running + count],
                                  np.arange(count))
            assert np.all(nodes["viewIndex"][running:running + count] == i)
            assert np.all(nodes["depth"][running:running + count]
                          <= int(view["appliedDepth"]))
        running += count
    assert running == header.node_count


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_parent_links_form_a_binary_tree():
    header, views, nodes = load_hier_dataset(FIXTURE)
    for i in range(header.view_count):
        first = int(views[i]["firstNodeIndex"])
        count = int(views[i]["nodeCount"])
        if count == 0:
            continue                      # an empty label carries no tree
        assert int(nodes["parent"][first]) == HIER_INVALID_NODE
        child_counts: Dict[int, int] = {}
        for j in range(1, count):
            parent = int(nodes["parent"][first + j])
            assert HIER_INVALID_NODE != parent
            assert parent < j
            child_counts[parent] = child_counts.get(parent, 0) + 1
            assert child_counts[parent] <= 2


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_counts_match_the_documented_fixture_payload():
    """
    Contract §2.3 fixes the committed fixture as the deterministic 3-view/8-node
    payload; these are the numbers this repository's own copy actually carries.
    """
    header, views, _nodes = load_hier_dataset(FIXTURE)
    assert header.view_count == 3
    assert header.node_count == 8
    assert [int(views[i]["nodeCount"]) for i in range(3)] == [7, 1, 0]
    assert [int(views[i]["appliedDepth"]) for i in range(3)] == [3, 1, 0]
    assert int(views[0]["firstNodeIndex"]) == 0
    assert int(views[1]["firstNodeIndex"]) == 7
    assert int(views[2]["firstNodeIndex"]) == 8
    # Leaf costs are +inf, the documented EXPECTED value for an unmeasured leaf.
    assert int(np.count_nonzero(np.isinf(_nodes["cost"][0:7]))) == 4
    assert int(np.count_nonzero(_nodes["isLeaf"][0:7])) == 4


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_leaf_costs_are_infinite_and_internal_costs_are_finite():
    """`+inf` is the documented EXPECTED value for an unmeasured leaf cost."""
    _header, _views, nodes = load_hier_dataset(FIXTURE)
    leaf_mask = nodes["isLeaf"] != 0
    internal_mask = ~leaf_mask

    assert leaf_mask.any() or internal_mask.any(), "fixture has no nodes"
    if leaf_mask.any():
        assert np.all(np.isinf(nodes["cost"][leaf_mask]))
        assert np.all(nodes["cost"][leaf_mask] > 0)      # +inf, never -inf
    if internal_mask.any():
        assert np.all(np.isfinite(nodes["cost"][internal_mask]))
        # Contract: `axis < 0` iff leaf, already enforced by the reader.
        assert np.all(nodes["axis"][internal_mask] >= 0)
        assert np.all(nodes["axis"][internal_mask] <= 2)


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_cost_vector_is_present_exactly_for_internal_nodes():
    """
    The C++ writer copies the 153-float cost vector only when `axis >= 0`; a leaf
    record's vector stays zero. This is the field-exact check that the packed
    array is not offset by one element.
    """
    _header, _views, nodes = load_hier_dataset(FIXTURE)
    vectors = nodes["costVector"]
    assert vectors.shape == (int(nodes.shape[0]), HIER_CANDIDATE_COUNT)
    internal = nodes["axis"] >= 0
    if internal.any():
        # At least one scored candidate must be finite for a scored node.
        assert np.any(np.isfinite(vectors[internal]))
    if (~internal).any():
        assert np.all(vectors[~internal] == 0.0)


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_views_pose_records_are_finite():
    _header, views, _nodes = load_hier_dataset(FIXTURE)
    for name in ("posX", "posY", "posZ", "rotW", "rotX", "rotY", "rotZ", "fov"):
        assert np.all(np.isfinite(views["pose"][name])), name
    # Unit quaternions, as the orbit rig produces.
    norms = np.sqrt(sum(views["pose"][c].astype(np.float64) ** 2
                        for c in ("rotW", "rotX", "rotY", "rotZ")))
    assert np.allclose(norms, 1.0, atol=1e-4)


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_bit_flip_is_caught(tmp_path):
    """The corruption matrix, run against REAL C++ bytes rather than synthetic ones."""
    blob = bytearray(FIXTURE.read_bytes())
    flip_at = HIER_HEADER_SIZE + HIER_VIEW_SIZE * 2
    blob[flip_at] ^= 0x80
    path = _write(tmp_path, bytes(blob), "fixture_flipped.hier")
    with pytest.raises(HierDatasetError, match="CRC32 checksum mismatch"):
        load_hier_dataset(path)


@pytest.mark.skipif(not FIXTURE.is_file(), reason=_FIXTURE_MISSING_REASON)
def test_fixture_wrong_version_is_caught(tmp_path):
    blob = bytearray(FIXTURE.read_bytes())
    struct.pack_into("<H", blob, 8, HIER_VERSION + 7)
    path = _write(tmp_path, bytes(blob), "fixture_version.hier")
    with pytest.raises(HierDatasetError, match="Unsupported hierarchical dataset version 8"):
        load_hier_dataset(path)


# ---------------------------------------------------------------------------
# Feature reconstruction (nosp_hier_features, contract §3.2/§3.3)
#
# These exercise the ONE assertion that ties this Python code to the C++
# labeler: a node's reconstructed triangle subset must equal the record's
# triCount. The inputs are built in memory here (no .hier file is written), and
# the mesh is parsed from OBJ TEXT by this repository's parser mirror.
# ---------------------------------------------------------------------------

BUNNY_OBJ = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"

#: Two triangles strictly left of x = 0.5, two strictly right. Axis-0 split at
#: t = 0.5 over the union bounds x in [0.1, 0.9] lands exactly on x = 0.5.
_TWO_SIDED_OBJ = """\
# a two-sided quad pair for the classification tests
v 0.10 0.00 0.0
v 0.20 0.00 0.0
v 0.15 0.10 0.0
v 0.20 0.20 0.0
v 0.30 0.20 0.0
v 0.25 0.30 0.0
v 0.70 0.00 0.0
v 0.80 0.00 0.0
v 0.75 0.10 0.0
v 0.80 0.20 0.0
v 0.90 0.20 0.0
v 0.85 0.30 0.0
f 1 2 3
f 4 5 6
f 7 8 9
f 10 11 12
"""


def test_node_and_camera_feature_orders_are_frozen():
    assert len(NODE_FEATURE_ORDER) == NODE_FEATURE_COUNT == 24
    assert len(CAMERA_FEATURE_ORDER) == CAMERA_FEATURE_COUNT == 12
    assert len(set(NODE_FEATURE_ORDER)) == 24       # no duplicate slot
    assert len(set(CAMERA_FEATURE_ORDER)) == 12
    # The §3.3 order, spot-checked at the boundaries that are easy to get wrong.
    assert NODE_FEATURE_ORDER[0:3] == ("aabb_center_x", "aabb_center_y", "aabb_center_z")
    assert NODE_FEATURE_ORDER[6] == "primitive_count"
    assert NODE_FEATURE_ORDER[10:16] == ("cov_xx", "cov_yy", "cov_zz", "cov_xy",
                                        "cov_xz", "cov_yz")
    assert NODE_FEATURE_ORDER[16:19] == ("pca_axis_x", "pca_axis_y", "pca_axis_z")
    assert NODE_FEATURE_ORDER[19] == "pca_extent"
    assert NODE_FEATURE_ORDER[20:24] == ("depth", "projected_screen_size",
                                         "ray_fraction", "volume_fraction")
    assert CAMERA_FEATURE_ORDER[9:12] == ("distance", "fovy", "footprint")


def test_obj_parser_mirrors_the_cpp_loader_on_the_canonical_bunny():
    """
    The Python OBJ mirror must load the canonical asset exactly as
    ``nosp::render::LoadObjMesh`` does: 2503 `v` records, 4968 `f` records, ZERO
    rejected faces, and 4968 triangles -- the triangle count `nosp_schema.py`'s
    ``BUNNY_TRIANGLE_COUNT`` pins for the same file.
    """
    if not BUNNY_OBJ.is_file():
        pytest.skip(f"canonical mesh {BUNNY_OBJ} is absent")
    mesh = load_obj_mesh(BUNNY_OBJ)

    assert mesh.vertex_records == 2503
    assert mesh.face_records == 4968
    assert mesh.rejected_faces == 0
    assert mesh.malformed_vertices == 0
    assert mesh.fan_triangulated_faces == 0
    assert mesh.triangle_count == 4968

    from nosp_schema import BUNNY_TRIANGLE_COUNT
    assert mesh.triangle_count == BUNNY_TRIANGLE_COUNT

    # The C++ comment calls the bunny's bounding-sphere radius "R ~ 0.125".
    assert 0.124 < float(mesh.bounding_radius) < 0.125


def test_obj_parser_tolerates_and_rejects_as_documented():
    """Fan triangulation, index forms, negative indices, and the rejection counter."""
    mesh = parse_obj_mesh(
        "# comment\n"
        "\n"
        "   \n"
        "v 0 0 0 1.0\n"          # extra component ignored
        "v 1 0 0\n"
        "v 1 1 0\n"
        "v 0 1 0\n"
        "vt 0.5 0.5\n"
        "vn 0 0 1\n"
        "g quad\n"
        "f 1/1/1 2/2/1 3/3/1 4/4/1\n"   # quad -> fan -> 2 triangles
        "f 1//1 2//1 3//1\n"            # v//vn form
        "f -4 -3 -2\n"                  # negative (relative) indices
        "f 1 2\n"                       # <3 corners -> rejected
        "f 1 2 99\n"                    # out-of-range index -> rejected
        "f 1 0 2\n"                     # index 0 is not a valid OBJ index
    )
    assert mesh.vertex_records == 4
    assert mesh.face_records == 6
    assert mesh.fan_triangulated_faces == 1
    assert mesh.rejected_faces == 3
    assert mesh.triangle_count == 2 + 1 + 1

    malformed = parse_obj_mesh("v 0 0 0\nv 1 abc 0\nv nan 0 0\nf 1 2 3\n")
    assert malformed.malformed_vertices == 2
    assert malformed.vertex_records == 1
    assert malformed.face_records == 1
    assert malformed.triangle_count == 0     # the face referenced missing vertices


def _pose_record_for_direction(position, direction):
    """Encode a view direction exactly as BatchDataCollector::MakePoseRecord /
    hier_datagen.cpp do: yaw = atan2(dz, dx), pitch = asin(dy),
    q = Ry(yaw) * Rx(pitch), canonicalized to qw >= 0."""
    d = np.asarray(direction, dtype=np.float64)
    d = d / np.linalg.norm(d)
    yaw = np.arctan2(d[2], d[0])
    pitch = np.arcsin(d[1])
    cy, sy = np.cos(yaw * 0.5), np.sin(yaw * 0.5)
    cp, sp = np.cos(pitch * 0.5), np.sin(pitch * 0.5)
    w, x, y, z = cy * cp, cy * sp, sy * cp, -sy * sp
    if w < 0.0:
        w, x, y, z = -w, -x, -y, -z
    pose = np.zeros((), dtype=HIER_VIEW_DTYPE["pose"])
    pose["posX"], pose["posY"], pose["posZ"] = position
    pose["rotW"], pose["rotX"], pose["rotY"], pose["rotZ"] = w, x, y, z
    pose["fov"] = 45.0
    return pose


@pytest.mark.parametrize("direction", [
    (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (-1.0, 0.0, 0.0), (0.0, 0.0, -1.0),
    (0.3, -0.5, 0.8), (-0.7, 0.4, -0.2), (0.2, 0.9, -0.4), (-0.01, -0.99, 0.02),
])
def test_camera_decode_inverts_the_record_encoding(direction):
    """The decoded forward IS the direction the record encoded (the camera looks
    where the labeler looked); the earlier -Z quaternion reading was a median 64
    degrees off on the real bunny orbit."""
    pose = _pose_record_for_direction((0.5, -1.0, 2.0), direction)
    camera = camera_from_pose_record(pose)
    expected = np.asarray(direction, dtype=np.float64)
    expected /= np.linalg.norm(expected)
    assert camera.forward == pytest.approx(expected, abs=1e-5)
    expected_up = [0.0, 0.0, -1.0] if abs(expected[1]) > 0.9995 else [0.0, 1.0, 0.0]
    assert camera.up == pytest.approx(expected_up, abs=1e-6)


def test_camera_reconstruction_from_a_pose_record():
    """Identity rotation is yaw = pitch = 0: forward = +X (the record's own
    convention, NOT the TrajectorySmoother -Z basis), up = +Y."""
    pose = np.zeros((), dtype=HIER_VIEW_DTYPE["pose"])
    pose["posX"], pose["posY"], pose["posZ"] = 1.0, 2.0, 3.0
    pose["rotW"] = 1.0
    pose["fov"] = 45.0
    camera = camera_from_pose_record(pose)

    assert np.allclose(camera.position, [1.0, 2.0, 3.0])
    assert np.allclose(camera.forward, [1.0, 0.0, 0.0], atol=1e-6)
    assert np.allclose(camera.up, [0.0, 1.0, 0.0], atol=1e-6)
    assert camera.fovy == 45.0

    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    vector = camera_feature_vector(camera, mesh.center, float(mesh.bounding_radius),
                                  0.25)
    assert vector.shape == (CAMERA_FEATURE_COUNT,)
    assert vector[3:6] == pytest.approx([1.0, 0.0, 0.0], abs=1e-6)
    assert vector[6:9] == pytest.approx([0.0, 1.0, 0.0], abs=1e-6)
    assert vector[10] == pytest.approx(float(np.deg2rad(45.0)), rel=1e-6)
    assert vector[11] == pytest.approx(0.25)


def test_dominant_pca_axis_sign_is_canonicalized():
    """
    Sign rule: flip so the FIRST non-zero component is positive, and when several
    components are zero the LOWEST index among them decides.
    """
    covariance = np.diag([9.0, 1.0, 0.25]).astype(np.float64)
    axis, extent = dominant_pca_axis(covariance)
    assert abs(float(axis[0])) == pytest.approx(1.0, abs=1e-6)
    assert float(axis[0]) > 0.0              # sign-canonicalized, never -1
    assert extent == pytest.approx(3.0, rel=1e-6)

    # Leading components are zero, so the lowest-index non-zero component (index
    # 2) must be the one made positive.
    z_dominant = np.diag([1.0, 2.0, 4.0]).astype(np.float64)
    axis2, extent2 = dominant_pca_axis(z_dominant)
    assert float(axis2[0]) == pytest.approx(0.0, abs=1e-9)
    assert float(axis2[1]) == pytest.approx(0.0, abs=1e-9)
    assert float(axis2[2]) == pytest.approx(1.0, abs=1e-6)
    assert float(axis2[2]) > 0.0
    assert extent2 == pytest.approx(2.0, rel=1e-6)

    # Exact eigenvalue ties are deterministic: the lowest index among the tied
    # maxima wins, for the same input every time.
    tied = np.diag([5.0, 5.0, 1.0]).astype(np.float64)
    first, _ = dominant_pca_axis(tied)
    second, _ = dominant_pca_axis(tied)
    assert np.array_equal(first, second)
    assert float(first[1]) == pytest.approx(1.0, abs=1e-6)   # index 1, the lower tie
    assert float(first[0]) == pytest.approx(0.0, abs=1e-9)


def test_node_feature_vector_reproduces_the_frozen_order():
    """Every §3.3 slot is checked against a hand-computed value."""
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    centroids = mesh.triangle_centroids()
    left = np.flatnonzero(classify_triangle_sides(centroids, 0,
                                                  mesh.bounds_min, mesh.bounds_max,
                                                  0.5))
    right = np.flatnonzero(~classify_triangle_sides(centroids, 0,
                                                   mesh.bounds_min, mesh.bounds_max,
                                                   0.5))
    assert list(left) == [2, 3]
    assert list(right) == [0, 1]

    pose = np.zeros((), dtype=HIER_VIEW_DTYPE["pose"])
    pose["rotW"], pose["fov"] = 1.0, 60.0
    pose["posZ"] = 5.0
    camera = camera_from_pose_record(pose)

    scene_center = mesh.center
    scene_radius = float(mesh.bounding_radius)
    node_bounds_min = np.asarray([0.7, 0.0, 0.0], dtype=np.float32)
    node_bounds_max = np.asarray([0.9, 0.3, 0.0], dtype=np.float32)
    node_triangles = mesh.triangles[left]

    features = node_feature_vector(node_triangles, node_bounds_min, node_bounds_max,
                                   camera, scene_center, scene_radius,
                                   float(mesh.volume), depth=2, ray_count=30,
                                   total_ray_count=120)
    assert features.shape == (NODE_FEATURE_COUNT,)
    assert features.dtype == np.float32

    box_center = (node_bounds_min + node_bounds_max) * np.float32(0.5)
    assert features[0:3] == pytest.approx((box_center - scene_center) / scene_radius,
                                          rel=2e-3, abs=1e-6)
    assert features[3:6] == pytest.approx((node_bounds_max - node_bounds_min) / scene_radius,
                                          rel=2e-3, abs=1e-6)
    assert float(features[6]) == pytest.approx(2 / 1000.0, rel=1e-6)
    # depth / maxDepth and rayCount / rays^2 are exact ratios.
    assert float(features[20]) == pytest.approx(2 / HIER_MAX_DEPTH, rel=1e-6)
    assert float(features[22]) == pytest.approx(30 / 120, rel=1e-6)
    # The node is a z-thin quad, so its volume fraction is 0 (degenerate volume).
    assert float(features[23]) == pytest.approx(0.0)
    # Projected screen size is a fraction, always inside [0, 1].
    assert 0.0 <= float(features[21]) <= 1.0
    # The PCA axis is a unit vector with a positive leading component.
    assert np.linalg.norm(features[16:19].astype(np.float64)) == pytest.approx(1.0, rel=1e-5)


def test_projected_screen_size_is_clipped():
    """Contract §3.3 slot 21: clipped to [0, 1], including for a camera INSIDE the node."""
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    pose = np.zeros((), dtype=HIER_VIEW_DTYPE["pose"])
    pose["rotW"], pose["fov"] = 1.0, 1.0     # a needle-thin FOV blows the projection up
    pose["posX"], pose["posY"], pose["posZ"] = 0.8, 0.15, 0.0
    camera = camera_from_pose_record(pose)
    features = node_feature_vector(mesh.triangles[:2],
                                   np.asarray([0.1, 0.0, 0.0], dtype=np.float32),
                                   np.asarray([0.3, 0.3, 0.0], dtype=np.float32),
                                   camera, mesh.center, float(mesh.bounding_radius),
                                   float(mesh.volume), depth=0, ray_count=1,
                                   total_ray_count=1)
    assert float(features[21]) == pytest.approx(1.0)


# --- Triangle-subset reconstruction (the cross-language assertion) ----------


def _view_records(node_specs, *, applied_depth=1, footprint=0.5):
    """Build (views, nodes) arrays in memory for ONE view. Test input only."""
    views = np.zeros(1, dtype=HIER_VIEW_DTYPE)
    views[0]["pose"]["rotW"] = 1.0
    views[0]["pose"]["fov"] = 45.0
    views[0]["pose"]["posZ"] = 3.0
    views[0]["nodeCount"] = len(node_specs)
    views[0]["firstNodeIndex"] = 0
    views[0]["appliedDepth"] = applied_depth
    views[0]["footprint"] = footprint

    nodes = np.zeros(len(node_specs), dtype=HIER_NODE_DTYPE)
    for index, spec in enumerate(node_specs):
        nodes[index]["viewIndex"] = 0
        nodes[index]["nodeIndex"] = index
        nodes[index]["boxMin"] = np.asarray(spec["boxMin"], dtype=np.float32)
        nodes[index]["boxMax"] = np.asarray(spec["boxMax"], dtype=np.float32)
        nodes[index]["depth"] = spec["depth"]
        nodes[index]["parent"] = spec["parent"]
        nodes[index]["axis"] = spec["axis"]
        nodes[index]["t"] = spec.get("t", 0.5)
        nodes[index]["isLeaf"] = 1 if spec["axis"] < 0 else 0
        nodes[index]["triCount"] = spec["triCount"]
        nodes[index]["rayCount"] = spec.get("rayCount", 10)
        nodes[index]["cost"] = spec.get("cost", float("inf"))
    return views, nodes


#: View 0 of the two-sided mesh: root splits on axis 0 at t = 0.5; left gets the
#: two x > 0.5 triangles, right gets the two x < 0.5 ones.
_DEPTH1_SPEC = [
    {"boxMin": [0.1, 0.0, 0.0], "boxMax": [0.9, 0.3, 0.0], "depth": 0,
     "parent": HIER_INVALID_NODE, "axis": 0, "t": 0.5, "triCount": 4,
     "rayCount": 40, "cost": 900.0},
    {"boxMin": [0.7, 0.0, 0.0], "boxMax": [0.9, 0.3, 0.0], "depth": 1,
     "parent": 0, "axis": -1, "triCount": 2, "rayCount": 20},
    {"boxMin": [0.1, 0.0, 0.0], "boxMax": [0.3, 0.3, 0.0], "depth": 1,
     "parent": 0, "axis": -1, "triCount": 2, "rayCount": 20},
]


def test_reconstruction_matches_record_tricounts():
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    views, nodes = _view_records(_DEPTH1_SPEC)
    subsets = reconstruct_triangle_subsets(nodes, mesh.triangle_count,
                                           mesh.triangle_centroids(), 0)

    assert [sorted(s.tolist()) for s in subsets] == [[0, 1, 2, 3], [2, 3], [0, 1]]
    for index, spec in enumerate(_DEPTH1_SPEC):
        assert int(subsets[index].shape[0]) == spec["triCount"]

    # build_view_samples drives the same walk and emits the frozen tensors.
    samples = build_view_samples(mesh, views, nodes, 0)
    assert samples.node_count == 3
    assert samples.features.shape == (3, NODE_FEATURE_COUNT)
    assert samples.camera.shape == (3, CAMERA_FEATURE_COUNT)
    assert samples.parent_index.tolist() == [-1, 0, 0]
    assert samples.depth.tolist() == [0, 1, 1]
    assert samples.position_in_level.tolist() == [0, 0, 1]
    assert samples.axis.tolist() == [0, -1, -1]
    assert samples.is_leaf.tolist() == [0.0, 1.0, 1.0]
    assert np.isinf(samples.cost[1]) and np.isinf(samples.cost[2])
    # Depth-1 baseline label = the view's ROOT split (contract §3.2).
    assert samples.baseline_axis == 0
    assert samples.baseline_t == pytest.approx(0.5)


#: A mesh whose left-of-x-0.5 cluster has a y range (0.25..0.55) that DIFFERS from
#: the scene's (0.00..0.55). That difference is what makes the next test able to
#: tell a parent-relative plane from a scene-relative one.
_PARENT_RELATIVE_OBJ = """\
v 0.10 0.00 0.0
v 0.20 0.00 0.0
v 0.15 0.10 0.0
v 0.20 0.10 0.0
v 0.30 0.10 0.0
v 0.25 0.20 0.0
v 0.70 0.25 0.0
v 0.80 0.25 0.0
v 0.75 0.35 0.0
v 0.80 0.45 0.0
v 0.90 0.45 0.0
v 0.85 0.55 0.0
f 1 2 3
f 4 5 6
f 7 8 9
f 10 11 12
"""


def test_t_is_normalized_within_the_parent_bounds_not_the_scene():
    """
    Contract §3.2: ``t`` is the offset within the node's OWN bounds. A
    scene-relative plane would give a DIFFERENT answer for the same record, so
    this test fails if the parent's box is not the one used.

    Geometry (preorder indices are the list positions; parents precede children):

        root  x[0.10,0.90] y[0.00,0.55]  axis 0 t 0.5 -> plane x = 0.50
          node1 (left,  x > 0.5)  x[0.70,0.90] y[0.25,0.55]  axis 1 t 0.5
          -> parent-relative plane y = 0.25 + 0.5 * 0.30 = 0.40
          -> scene-relative plane would be y = 0.00 + 0.5 * 0.55 = 0.275
        triangle 2 centroid y = 0.2833 ; triangle 3 centroid y = 0.4833

    Parent-relative: 2 goes right (0.2833 < 0.40), 3 goes left -> 1 / 1.
    Scene-relative : both go left (0.2833 and 0.4833 are >= 0.275) -> 2 / 0,
    which cannot satisfy the grandchildren's ``triCount`` of 1 each.
    """
    mesh = parse_obj_mesh(_PARENT_RELATIVE_OBJ)
    specs = [
        {"boxMin": [0.10, 0.00, 0.0], "boxMax": [0.90, 0.55, 0.0], "depth": 0,
         "parent": HIER_INVALID_NODE, "axis": 0, "t": 0.5, "triCount": 4,
         "rayCount": 40, "cost": 900.0},
        {"boxMin": [0.70, 0.25, 0.0], "boxMax": [0.90, 0.55, 0.0], "depth": 1,
         "parent": 0, "axis": 1, "t": 0.5, "triCount": 2, "rayCount": 20,
         "cost": 300.0},
        {"boxMin": [0.80, 0.45, 0.0], "boxMax": [0.90, 0.55, 0.0], "depth": 2,
         "parent": 1, "axis": -1, "triCount": 1, "rayCount": 10},
        {"boxMin": [0.70, 0.25, 0.0], "boxMax": [0.80, 0.35, 0.0], "depth": 2,
         "parent": 1, "axis": -1, "triCount": 1, "rayCount": 10},
        {"boxMin": [0.10, 0.00, 0.0], "boxMax": [0.30, 0.20, 0.0], "depth": 1,
         "parent": 0, "axis": -1, "triCount": 2, "rayCount": 20},
    ]
    views, nodes = _view_records(specs, applied_depth=2)
    subsets = reconstruct_triangle_subsets(nodes, mesh.triangle_count,
                                           mesh.triangle_centroids(), 0)
    # child[0] is the h >= 0 side, so the left grandchild owns triangle 3.
    assert sorted(subsets[2].tolist()) == [3]
    assert sorted(subsets[3].tolist()) == [2]
    assert sorted(subsets[1].tolist()) == [2, 3]
    assert sorted(subsets[4].tolist()) == [0, 1]

    # Control: the same classification against the SCENE box would put BOTH
    # grandchildren's triangles on the left, so the record above could not be
    # satisfied -- proving the parent box is genuinely the one in use.
    centroids = mesh.triangle_centroids()
    left_side = np.asarray([2, 3])
    scene_mask = classify_triangle_sides(centroids[left_side], 1,
                                         mesh.bounds_min, mesh.bounds_max, 0.5)
    assert scene_mask.tolist() == [True, True]
    parent_mask = classify_triangle_sides(centroids[left_side], 1,
                                          np.asarray([0.70, 0.25, 0.0], dtype=np.float32),
                                          np.asarray([0.90, 0.55, 0.0], dtype=np.float32),
                                          0.5)
    assert parent_mask.tolist() == [False, True]


def test_reconstruction_assertion_names_view_node_and_both_numbers():
    """
    The triCount assertion must FAIL LOUDLY. This is the only tie between this
    Python reconstruction and the C++ labeler, so a silent mismatch would make
    every downstream number meaningless.
    """
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    specs = [dict(spec) for spec in _DEPTH1_SPEC]
    specs[1]["triCount"] = 3                 # record lies about the h >= 0 side
    views, nodes = _view_records(specs)
    with pytest.raises(HierFeatureError) as excinfo:
        reconstruct_triangle_subsets(nodes, mesh.triangle_count,
                                     mesh.triangle_centroids(), 0)
    message = str(excinfo.value)
    assert "view 0" in message
    assert "node 1" in message
    assert "2" in message and "3" in message
    assert "reconstructed triangle count 2 != record triCount 3" in message


def test_reconstruction_rejects_a_leaf_carrying_children():
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    specs = [dict(spec) for spec in _DEPTH1_SPEC]
    specs[0]["axis"] = -1                    # root claims to be a leaf
    views, nodes = _view_records(specs)
    with pytest.raises(HierFeatureError, match="record is a leaf"):
        reconstruct_triangle_subsets(nodes, mesh.triangle_count,
                                     mesh.triangle_centroids(), 0)


def test_reconstruction_rejects_an_internal_node_without_children():
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    specs = [dict(spec) for spec in _DEPTH1_SPEC]
    specs[1]["axis"] = 0                     # a leaf that claims to split
    views, nodes = _view_records(specs)
    with pytest.raises(HierFeatureError, match="record is internal"):
        reconstruct_triangle_subsets(nodes, mesh.triangle_count,
                                     mesh.triangle_centroids(), 0)


def test_classify_triangle_sides_matches_the_plane_convention():
    """``h >= 0`` is the left / ``child[0]`` side, and NaN lands on the right."""
    mesh = parse_obj_mesh(_TWO_SIDED_OBJ)
    centroids = mesh.triangle_centroids()
    mask = classify_triangle_sides(centroids, 0, mesh.bounds_min, mesh.bounds_max, 0.5)
    assert mask.dtype == np.bool_
    assert mask.tolist() == [False, False, True, True]

    nan_centroids = centroids.copy()
    nan_centroids[:, 0] = np.nan
    assert not classify_triangle_sides(nan_centroids, 0, mesh.bounds_min,
                                       mesh.bounds_max, 0.5).any()


# ---------------------------------------------------------------------------
# Gate report assembly (eval_recursive_predictor, contract §3.6)
#
# PURE HELPERS ONLY: JSON parsing, aggregation, the frozen verdict sentence and
# the exit-code mapping. No cost is measured here and none is invented -- the
# scripted JSON below is parser input, never a reported measurement.
# ---------------------------------------------------------------------------


def test_parse_view_records_accepts_json_lines_and_pretty_printed_objects():
    json_lines = ('{"view": 0, "cost_depth2": 10.0, "cost_depth1": 12.0}\n'
                  '{"view": 1, "cost_depth2": 20.0, "cost_depth1": 25.0}\n')
    records = eval_cli.parse_view_records(json_lines)
    assert [r["view"] for r in records] == [0, 1]

    pretty = ('starting\n'
              '{\n  "view": 2,\n  "cost_depth2": 1.0,\n'
              '  "cost_depth1": 2.0\n}\n'
              'done\n')
    records = eval_cli.parse_view_records(pretty)
    assert len(records) == 1
    assert records[0]["view"] == 2
    assert eval_cli.parse_view_records("no json at all") == []


def test_aggregate_mean_ratio_and_gate_columns():
    rows = [
        {"view": 0, "cost_levels": 8.0, "cost_baseline": 10.0, "ratio": 0.8},
        {"view": 1, "cost_levels": 12.0, "cost_baseline": 10.0, "ratio": 1.2},
        {"view": 2, "cost_levels": 9.0, "cost_baseline": 10.0, "ratio": 0.9},
    ]
    summary = eval_cli.aggregate(rows)
    assert summary["views_total"] == 3
    assert summary["views_improved"] == 2
    assert summary["mean_ratio"] == pytest.approx((0.8 + 1.2 + 0.9) / 3)
    assert summary["ratio_of_sums"] == pytest.approx(29.0 / 30.0)
    assert summary["min_ratio"] == pytest.approx(0.8)
    assert summary["max_ratio"] == pytest.approx(1.2)


def test_aggregate_rejects_an_empty_row_set():
    with pytest.raises(eval_cli.MissingInputError, match="no measured view rows"):
        eval_cli.aggregate([])


def test_verdict_line_is_the_frozen_sentence():
    """Exact string, em dash included: the flow greps this line."""
    passing = eval_cli.verdict_line(0.8123)
    assert passing == "GATE: PASS \u2014 mean ratio 0.8123 (< 1.0 required)"
    assert "\u2014" in passing                      # em dash, not a hyphen

    failing = eval_cli.verdict_line(1.0)
    assert failing == "GATE: FAIL \u2014 mean ratio 1.0000 (< 1.0 required)"
    assert eval_cli.verdict_line(1.2).startswith("GATE: FAIL")


def test_gate_exit_code_mapping():
    """Exit 0 passes, 1 fails, 3 refuses to guess -- three distinct codes."""
    assert eval_cli.EXIT_PASS == 0
    assert eval_cli.EXIT_FAIL == 1
    assert eval_cli.EXIT_MISSING_INPUT == 3
    assert eval_cli.EXIT_USAGE == 2
    assert eval_cli.GATE_REQUIRED_RATIO == 1.0


def test_run_evaluator_refuses_without_the_cpp_binary(tmp_path):
    """
    The evaluator must never invent a cost. With the binary absent it raises
    ``MissingInputError`` (the CLI maps that to exit 3) naming the build command,
    and no verdict is written.
    """
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    dummy_hier = tmp_path / "x.hier"
    dummy_hier.write_bytes(b"")
    with pytest.raises(eval_cli.MissingInputError, match="does not exist"):
        eval_cli.run_evaluator(run_dir, dummy_hier, dummy_hier, 2, 1,
                               eval_binary=tmp_path / "nosp_recursive_eval.exe")


def test_run_evaluator_refuses_a_run_dir_without_a_model(tmp_path):
    """A missing model.onnx is an input error (exit 3), never a silent mock run."""
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    fake_binary = tmp_path / "nosp_recursive_eval.exe"
    fake_binary.write_bytes(b"stub-that-must-not-be-run")
    with pytest.raises(eval_cli.MissingInputError, match="no model.onnx"):
        eval_cli.run_evaluator(run_dir, tmp_path / "x.hier", tmp_path / "x.hier",
                               2, 1, eval_binary=fake_binary)


# ---------------------------------------------------------------------------
# The REAL C++ interface (verified against the shipped nosp_recursive_eval)
#
# `nosp_recursive_eval` evaluates every view in the file in ONE invocation and
# prints one JSON object per view (gate costs plus two reference costs), then ONE
# `LATENCY_JSON` line. These tests pin the exact key spellings this CLI depends
# on (no aliases), using a REAL invocation when the binary is present.
# ---------------------------------------------------------------------------


#: One line of the binary's per-view output (structure of the real thing).
REAL_VIEW_JSON = (
    '{"view": 0, "cost_depth1": 779535.625000, "cost_depth2": 753746.437500, '
    '"ratio": 0.966917, "nodes_depth2": 5, "nodes_depth1": 3, '
    '"axis_matches_label": 1, "nodes_compared": 3, '
    '"cost_heuristic": 760000.000000, "cost_label": 740000.000000}'
)

#: The binary's single latency line (structure of the real thing).
REAL_LATENCY_LINE = ('LATENCY_JSON {"level": 4, "mean_us": 295.400, "p50_us": 271.100, '
                     '"p99_us": 744.200, "samples": 200, "runtime": "onnx"}')


def test_row_from_record_reads_the_real_cpp_keys():
    record = json.loads(REAL_VIEW_JSON)
    row = eval_cli.row_from_record(record, 2, 1)
    assert row["view"] == 0
    assert row["cost_levels"] == pytest.approx(753746.437500)
    assert row["cost_baseline"] == pytest.approx(779535.625000)
    # ratio is the quotient of the two measured costs, so it cannot disagree with
    # the two columns printed above it (the tool's own 0.966917 agrees to 1e-6).
    assert row["ratio"] == pytest.approx(753746.437500 / 779535.625000)
    assert row["ratio"] < 1.0


def test_row_from_record_rejects_a_missing_cost_key():
    record = {"view": 1, "cost_depth2": 10.0}
    with pytest.raises(eval_cli.MissingInputError, match="no numeric `cost_depth1`"):
        eval_cli.row_from_record(record, 2, 1)

def test_row_from_record_rejects_a_non_positive_baseline():
    record = {"view": 1, "cost_depth2": 10.0, "cost_depth1": 0.0}
    with pytest.raises(eval_cli.MissingInputError, match="non-positive baseline"):
        eval_cli.row_from_record(record, 2, 1)


def test_normalize_latency_reads_the_latency_json_line():
    text = (REAL_VIEW_JSON + "\n" + REAL_LATENCY_LINE + "\n")
    payload = eval_cli.parse_latency_line(text)
    assert payload is not None and payload["runtime"] == "onnx"
    parsed = eval_cli.normalize_latency(payload)
    assert parsed["level"] == 4
    assert parsed["p99_us"] == pytest.approx(744.2)
    assert parsed["mean_us"] == pytest.approx(295.4)
    assert parsed["samples"] == 200
    assert parsed["runtime"] == "onnx"
    assert parsed["runtime_source"] == "reported by nosp_recursive_eval"


def test_normalize_latency_discards_a_sample_less_payload():
    """A latency object with no samples or a non-finite mean is not a
    measurement, whatever runtime it names: NaN figures, `unmeasured` runtime."""
    parsed = eval_cli.normalize_latency(
        {"level": 4, "p99_us": 26000.0, "mean_us": float("nan"), "samples": 0,
         "runtime": "onnx"})
    assert math.isnan(parsed["p99_us"])
    assert parsed["runtime"] == "unmeasured"
    assert "NOT MEASURED" in parsed["runtime_source"]

    report = _render([{"run_dir": "r", "view": 0, "cost_levels": 1.0,
                       "cost_baseline": 2.0, "ratio": 0.5}], latency=parsed)
    assert re.search(r"^latencyRuntime: unmeasured$", report, re.M)
    assert not re.search(r"^latencyP99_us_D4:", report, re.M)


def test_latency_is_none_when_no_line_is_printed():
    assert eval_cli.parse_latency_line(REAL_VIEW_JSON) is None
    assert eval_cli.normalize_latency(None) is None
    assert eval_cli.DEFAULT_LATENCY_REPEATS == 200
    assert eval_cli.LATENCY_KEY_D4 == "latencyP99_us_D4"


def test_parse_view_records_ignores_the_latency_payload():
    """The LATENCY_JSON object is not a view record (it once inflated the
    reported view count to 49 for a 48-view file)."""
    records = eval_cli.parse_view_records(REAL_VIEW_JSON + "\n" + REAL_LATENCY_LINE + "\n")
    assert len(records) == 1 and records[0]["view"] == 0

# ---------------------------------------------------------------------------
# Orchestrator addendum to §3.6
#
#   * `--latency-repeats N` (default 200) accepted and passed through to
#     `nosp_recursive_eval`;
#   * `latencyRuntime` is the JSON's `"runtime"` field, and a mock-path number
#     must be labelled mock -- never presented as an ONNX number;
#   * `--out` is an absolute file path, written exactly there;
#   * `--dataset` is optional (the flow does not pass it);
#   * the report carries plain, greppable `key: value` tokens on their own lines.
# ---------------------------------------------------------------------------


#: The exact plain-token block the orchestrator specified.
GREPPABLE_KEYS = ("meanRatio", "viewsImproved", "viewsTotal",
                  "axisAccuracy_holdout", "latencyP99_us_D4", "latencyRuntime")

_GREP_BLOCK_RE = {
    "meanRatio": r"^meanRatio: (-?\d+\.\d+)$",
    "viewsImproved": r"^viewsImproved: (\d+)$",
    "viewsTotal": r"^viewsTotal: (\d+)$",
    "axisAccuracy_holdout": r"^axisAccuracy_holdout: (-?\d+\.\d+|nan)$",
    "latencyP99_us_D4": r"^latencyP99_us_D4: (-?\d+\.\d+|nan)$",
    "latencyRuntime": r"^latencyRuntime: (\S+)$",
}


def _render(rows, latency=None, axis_accuracy=0.9310):
    summary = eval_cli.aggregate(rows)
    return eval_cli.render_report(Path("d.hier"), Path("m.obj"),
                                  [Path("out/run_seed7")], rows, summary, 2, 1, None,
                                  axis_accuracy=axis_accuracy, latency=latency)


def test_report_has_the_plain_greppable_token_lines():
    """
    Each of the six keys appears on its OWN line as `key: value`, with no
    backticks and no bullet -- the format the flow parses without guessing.
    """
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 8.0, "cost_baseline": 10.0,
             "ratio": 0.8}]
    latency = {"level": 4, "p99_us": 41.2, "mean_us": 40.0, "p50_us": 39.5,
               "samples": 200, "runtime": "onnx", "runtime_source": "reported"}
    report = _render(rows, latency=latency)
    for key, pattern in _GREP_BLOCK_RE.items():
        assert re.findall(pattern, report, re.M), (
            f"no plain `{key}: value` line on its own line")
    assert re.search(r"^meanRatio: 0\.8000$", report, re.M)
    assert re.search(r"^viewsImproved: 1$", report, re.M)
    assert re.search(r"^viewsTotal: 1$", report, re.M)
    assert re.search(r"^axisAccuracy_holdout: 0\.9310$", report, re.M)
    assert re.search(r"^latencyP99_us_D4: 41\.2000$", report, re.M)
    assert re.search(r"^latencyRuntime: onnx$", report, re.M)
    # Not bulleted, not backticked: a token line starts at column 0.
    for key in GREPPABLE_KEYS:
        assert f"- {key}:" not in report
        assert f"`{key}`:" not in report


def test_greppable_tokens_appear_exactly_once_and_last():
    """
    The six spellings are UNIQUE to the machine-readable block and that block is
    the LAST thing in the document. Both matter: the consumer's pattern is
    ``key[^-\\d]*(-?[\\d.]+)`` and ``[^-\\d]`` matches a newline, so an earlier
    occurrence -- or any digit after an absent value -- would be captured.
    """
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 8.0, "cost_baseline": 10.0,
             "ratio": 0.8}]
    latency = {"level": 4, "p99_us": 12.0, "mean_us": 11.0, "p50_us": 10.0,
               "samples": 200, "runtime": "onnx", "runtime_source": "reported"}
    report = _render(rows, latency=latency)
    for key in GREPPABLE_KEYS:
        assert len(re.findall(rf"^{key}: ", report, re.M)) == 1, (
            f"{key} must appear as a token exactly once")
    # The block starts after the verdict section and runs to EOF.
    block_start = report.index("meanRatio: ")
    assert block_start > report.index("## Verdict")
    assert report.rstrip().endswith("latencyRuntime: onnx")
    # A first-match numeric scan reads the block's own value for every key.
    assert re.search(r"meanRatio[^-\d]*(-?[\d.]+)", report).group(1) == "0.8000"
    assert re.search(r"latencyP99_us_D4[^-\d]*(-?[\d.]+)", report).group(1) == "12.0000"


def test_greppable_block_uses_nan_and_never_leaks_a_later_number():
    """
    With no latency measurement and no accuracy available, the block still
    resolves correctly for the consumer's newline-spanning pattern:

      * `latencyP99_us_D4` is OMITTED (the consumer's grep then finds nothing ->
        NaN, the correct "not measured"); printing `nan` there would let the scan
        run forward into a later number.
      * `axisAccuracy_holdout: nan` is safe because only digit-free text follows
        it -- notably it must NOT be followed by the digit-bearing key name
        `latencyP99_us_D4`.
    """
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 8.0, "cost_baseline": 10.0,
             "ratio": 0.8}]
    report = _render(rows, latency=None, axis_accuracy=None)
    assert re.search(r"^axisAccuracy_holdout: nan$", report, re.M)
    assert re.search(r"^latencyRuntime: unknown$", report, re.M)
    assert not re.search(r"^latencyP99_us_D4:", report, re.M), (
        "an unmeasured D=4 latency must be omitted, not printed as nan")

    # The flow's numeric greps must yield NOTHING for the two absent values...
    assert re.search(r"latencyP99_us_D4[^-\d]*(-?[\d.]+)", report) is None
    assert re.search(r"axisAccuracy_holdout[^-\d]*(-?[\d.]+)", report) is None, (
        "a `nan` accuracy must not adopt a digit from a later line")
    # ...while the two that ARE measured still resolve.
    assert re.search(r"meanRatio[^-\d]*(-?[\d.]+)", report).group(1) == "0.8000"
    assert re.search(r"viewsTotal[^-\d]*(-?[\d.]+)", report).group(1) == "1"


def test_greppable_block_order_is_leak_proof_for_a_nan_accuracy():
    """
    The specific trap that motivated the ordering: `latencyP99_us_D4` is the only
    key whose NAME contains a digit, so it must not follow a token that can be
    `nan`. Asserted structurally, then behaviourally.
    """
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 8.0, "cost_baseline": 10.0,
             "ratio": 0.8}]
    latency = {"level": 4, "p99_us": 7.5, "mean_us": 7.0, "p50_us": 6.5,
               "samples": 200, "runtime": "onnx", "runtime_source": "reported"}
    report = _render(rows, latency=latency, axis_accuracy=None)

    # Scope the scan to the machine-readable block (everything after its marker),
    # so prose lines like "Gate: ..." cannot be mistaken for tokens.
    block = report.split("<!-- machine-readable", 1)[1]
    names = [re.match(r"^([A-Za-z_0-9]+): ", line).group(1)
             for line in block.splitlines() if re.match(r"^[A-Za-z_0-9]+: ", line)]
    assert names == ["latencyP99_us_D4", "meanRatio", "viewsImproved", "viewsTotal",
                     "axisAccuracy_holdout", "latencyRuntime"], names
    # Behaviourally: the nan accuracy still matches nothing.
    assert re.search(r"axisAccuracy_holdout[^-\d]*(-?[\d.]+)", report) is None
    assert re.search(r"latencyP99_us_D4[^-\d]*(-?[\d.]+)", report).group(1) == "7.5000"


def test_greppable_tokens_are_unique_in_the_document():
    """No earlier prose occurrence may shadow the block for a first-match scan."""
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 8.0, "cost_baseline": 10.0,
             "ratio": 0.8}]
    latency = {"level": 4, "p99_us": 12.0, "mean_us": 11.0, "p50_us": 10.0,
               "samples": 200, "runtime": "onnx", "runtime_source": "reported"}
    report = _render(rows, latency=latency)
    for key in GREPPABLE_KEYS:
        assert len(re.findall(rf"^{key}: ", report, re.M)) == 1, (
            f"{key} must appear as a token exactly once")
    block_start = report.index("latencyP99_us_D4: ")
    assert block_start > report.index("## Verdict")
    assert report.rstrip().endswith("latencyRuntime: onnx")
    assert re.search(r"meanRatio[^-\d]*(-?[\d.]+)", report).group(1) == "0.8000"


def test_latency_runtime_labels_a_mock_measurement_as_mock():
    """A mock-path number must never be presented as an ONNX number (addendum)."""
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 8.0, "cost_baseline": 10.0,
             "ratio": 0.8}]
    mock_latency = {"level": 4, "p99_us": 12.0, "mean_us": 11.0, "p50_us": 10.0,
                    "samples": 200, "runtime": "mock",
                    "runtime_source": "reported by nosp_recursive_eval"}
    report = _render(rows, latency=mock_latency)
    assert re.search(r"^latencyRuntime: mock$", report, re.M)
    assert re.search(r"^latencyP99_us_D4: 12\.0000$", report, re.M)
    assert "latencyRuntime: onnx" not in report


def test_real_binary_advertises_the_contract_flags_only():
    """The shipped CLI takes `--latency-repeats` and `--dump-features`; the
    pre-contract `--iterations` spelling is gone and is refused as unknown."""
    if not eval_cli.evaluator_is_runnable():
        pytest.skip(f"the C++ evaluator {eval_cli.EVAL_BINARY} is not runnable")
    help_proc = subprocess.run([str(eval_cli.EVAL_BINARY), "--help"], capture_output=True,
                               text=True, cwd=str(REPO_ROOT), timeout=60)
    help_text = help_proc.stdout + help_proc.stderr
    assert "--latency-repeats" in help_text and "--dump-features" in help_text
    assert "--iterations" not in help_text
    proc = subprocess.run([str(eval_cli.EVAL_BINARY), "--iterations", "4"],
                          capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=60)
    assert proc.returncode == 3 and "unknown flag" in proc.stderr

def test_cli_reports_an_unspawnable_evaluator_as_a_missing_input(tmp_path):
    """
    A binary that exists but cannot be started must produce a MissingInputError
    (exit 3) with an actionable message -- never a traceback, and never a
    verdict. This is a real state here: a concurrent `cmake --build` relinking
    the executable makes Windows fail process creation with ERROR_FILE_CORRUPT
    (WinError 1392, observed in this repository).
    """
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "model.onnx").write_bytes(b"not a graph")
    broken = tmp_path / "broken_eval.exe"      # exists, but is not a program
    broken.write_bytes(b"this is not a PE image")
    hier = tmp_path / "x.hier"
    hier.write_bytes(b"")
    with pytest.raises(eval_cli.MissingInputError, match="failed to run"):
        eval_cli.run_evaluator(run_dir, hier, hier, 2, 1, eval_binary=broken)


def test_evaluator_is_runnable_distinguishes_missing_from_broken(tmp_path):
    assert eval_cli.evaluator_is_runnable(tmp_path / "absent.exe") is False
    broken = tmp_path / "broken.exe"
    broken.write_bytes(b"not a PE image")
    eval_cli._RUNNABLE_CACHE.pop(str(broken), None)
    assert eval_cli.evaluator_is_runnable(broken) is False
    if eval_cli.EVAL_BINARY.is_file():
        # Whatever the current build state, the answer is a definite bool and is
        # cached, so a test guard never re-spawns the binary per test.
        assert isinstance(eval_cli.evaluator_is_runnable(), bool)
        assert str(eval_cli.EVAL_BINARY) in eval_cli._RUNNABLE_CACHE


def test_real_cpp_tests_use_the_runnable_guard():
    """
    The cross-language tests must gate on `evaluator_is_runnable()`, not on
    `is_file()`: a peer's mid-rebuild state (file present, unspawnable) turned the
    suite red before this guard existed.
    """
    source = Path(__file__).read_text(encoding="utf-8")
    assert "eval_cli.evaluator_is_runnable()" in source
    assert "if not eval_cli.EVAL_BINARY.is_file():\n        pytest.skip" not in source


def test_cli_accepts_the_flow_invocation_without_dataset(tmp_path):
    """
    The flow calls: --hier --runs --out --levels --baseline-levels
    --latency-repeats [--mesh]. No --dataset is passed, so it must be optional;
    a missing INPUT must produce exit 3, never an argparse usage error (exit 2).
    """
    argv = ["--hier", str(tmp_path / "a.hier"), "--runs", str(tmp_path / "run"),
            "--out", str(tmp_path / "deep" / "nested" / "report.md"),
            "--levels", "2", "--baseline-levels", "1", "--latency-repeats", "17"]
    exit_code = eval_cli.main(argv)
    assert exit_code == eval_cli.EXIT_MISSING_INPUT, (
        "reaching the missing-input path proves --dataset is optional and the "
        "flow's exact flag set parses")
    assert not (tmp_path / "deep" / "nested" / "report.md").exists(), (
        "no report may be written when nothing was measured")


def test_cli_writes_an_absolute_out_path_and_creates_parents(tmp_path):
    """
    End to end against the SHIPPED binary and the committed fixture: an absolute
    `--out` several directories deep is created and written, and the resulting
    report carries the greppable block.
    """
    if not eval_cli.evaluator_is_runnable():
        pytest.skip(f"the C++ evaluator {eval_cli.EVAL_BINARY} is not runnable "
                    f"(absent, or mid-rebuild: a concurrent cmake relink briefly "
                    f"makes the file unreadable)")
    if not FIXTURE.is_file():
        pytest.skip(_FIXTURE_MISSING_REASON)
    mesh = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"
    if not mesh.is_file():
        pytest.skip(f"canonical mesh {mesh} is absent")

    import torch
    from nosp_train.models_recursive import RecursiveNodeModel, export_onnx

    torch.manual_seed(0)
    run_dir = tmp_path / "run_seed7"
    run_dir.mkdir()
    export_onnx(RecursiveNodeModel(), run_dir / "model.onnx")
    (run_dir / "run.json").write_text(
        json.dumps({"seed": 7, "holdout_view_indices": [0, 1]}), encoding="utf-8")
    (run_dir / "metrics.json").write_text(
        json.dumps({"best_holdout_axis_accuracy": 0.5}), encoding="utf-8")

    out = tmp_path / "a" / "b" / "c" / "gate.md"
    assert not out.exists()
    exit_code = eval_cli.main([
        "--hier", str(FIXTURE), "--mesh", str(mesh),
        "--runs", str(run_dir), "--out", str(out),
        "--levels", "2", "--baseline-levels", "1",
        "--latency-repeats", "4", "--rays", "64"])
    assert exit_code in (eval_cli.EXIT_PASS, eval_cli.EXIT_FAIL), exit_code
    assert out.is_file(), "the absolute --out path must be honoured exactly"
    report = out.read_text(encoding="utf-8")
    # Five keys are ALWAYS emitted. `latencyP99_us_D4` is emitted only when a real
    # per-call distribution was measured: the shipped binary prints a per-view
    # field carrying no `samples` and no finite mean, which the latency rule
    # discards rather than presenting as a p99. Absence of that one token is
    # therefore a legitimate outcome, never a missing requirement.
    for key in ("meanRatio", "viewsImproved", "viewsTotal",
                "axisAccuracy_holdout", "latencyRuntime"):
        assert re.search(rf"^{key}: ", report, re.M), key
    assert re.search(r"^axisAccuracy_holdout: 0\.5000$", report, re.M)
    p99_token = re.search(r"^latencyP99_us_D4: (\S+)$", report, re.M)
    if p99_token is not None:
        assert float(p99_token.group(1)) > 0.0, (
            "an emitted D=4 latency must be a positive measurement")
    assert re.search(r"^latencyRuntime: (onnx|mock|unknown|unmeasured)$", report, re.M)
    assert re.search(r"^GATE: (PASS|FAIL) \u2014 mean ratio \d\.\d{4} "
                     r"\(< 1\.0 required\)$", report, re.M)


def test_real_evaluator_integration_reports_a_real_latency_distribution(tmp_path):
    """
    Against the SHIPPED binary with a real exported graph, the latency comes from
    the LATENCY_JSON line with a real distribution (samples = the requested
    repeats, finite figures) and names the runtime the tool actually measured.
    """
    if not eval_cli.evaluator_is_runnable():
        pytest.skip(f"the C++ evaluator {eval_cli.EVAL_BINARY} is not runnable "
                    f"(absent, or mid-rebuild: a concurrent cmake relink briefly "
                    f"makes the file unreadable)")
    if not FIXTURE.is_file():
        pytest.skip(_FIXTURE_MISSING_REASON)
    mesh = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"
    if not mesh.is_file():
        pytest.skip(f"canonical mesh {mesh} is absent")

    import torch
    from nosp_train.models_recursive import RecursiveNodeModel, export_onnx

    torch.manual_seed(0)
    model_path = export_onnx(RecursiveNodeModel(), tmp_path / "model.onnx")
    records, latency, _stderr = eval_cli.run_evaluator(
        _fake_run_dir(tmp_path, model_path), FIXTURE, mesh, 2, 1, latency_repeats=4)
    assert records
    assert latency is not None
    assert latency["level"] == 4
    assert latency["samples"] == 4
    assert latency["p99_us"] > 0.0 and latency["p99_us"] >= latency["p50_us"]
    assert latency["runtime"] in ("onnx", "mock")
    assert latency["runtime_source"] == "reported by nosp_recursive_eval"

def _fake_run_dir(tmp_path: Path, model_path: Path) -> Path:
    """A minimal run directory holding a real exported graph."""
    run_dir = tmp_path / "run"
    run_dir.mkdir(exist_ok=True)
    (run_dir / "model.onnx").write_bytes(model_path.read_bytes())
    return run_dir


def test_report_marks_the_d4_key_unmeasured_when_the_level_differs():
    rows = [{"run_dir": "r", "view": 0, "cost_levels": 1.0, "cost_baseline": 2.0,
             "ratio": 0.5}]
    summary = eval_cli.aggregate(rows)
    latency = {"level": 2, "p99_us": 33.0, "mean_us": 31.5,
               "p50_us": 31.0, "samples": 5, "runtime": "mock",
               "runtime_source": "reported by nosp_recursive_eval"}
    report = eval_cli.render_report(Path("d.hier"), Path("m.obj"), [Path("r")], rows,
                                    summary, 2, 1, None, latency=latency)
    # A level-2 measurement is NEVER presented as the D=4 figure.
    assert "the evaluator measured level 2, NOT 4" in report
    assert "level-2 P99: 33.000000 us" in report
    assert not re.search(r"^latencyP99_us_D4:", report, re.M)
    assert re.search(r"^latencyP99_us_D4[^-\d]*(-?[\d.]+)", report) is None
    # No D=4 figure was measured, so the runtime token reads `unmeasured` even
    # though the level-2 sample itself is real: the token describes the D=4 slot.
    assert re.search(r"^latencyRuntime: unmeasured$", report, re.M)


def test_real_evaluator_integration(tmp_path):
    """
    Run the SHIPPED ``nosp_recursive_eval.exe`` on the committed fixture with a
    graph this repository just exported, and assert the exact JSON keys the gate
    CLI depends on: per-view costs (gate + references) and one LATENCY_JSON line.
    """
    if not eval_cli.evaluator_is_runnable():
        pytest.skip(f"the C++ evaluator {eval_cli.EVAL_BINARY} is not runnable "
                    f"(absent, or mid-rebuild: a concurrent cmake relink briefly "
                    f"makes the file unreadable)")
    if not FIXTURE.is_file():
        pytest.skip(_FIXTURE_MISSING_REASON)
    mesh = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"
    if not mesh.is_file():
        pytest.skip(f"canonical mesh {mesh} is absent")

    import torch
    from nosp_train.models_recursive import RecursiveNodeModel, export_onnx

    torch.manual_seed(0)
    model_path = export_onnx(RecursiveNodeModel(), tmp_path / "model.onnx")

    proc = subprocess.run(
        [str(eval_cli.EVAL_BINARY), "--hier", str(FIXTURE), "--mesh", str(mesh),
         "--onnx", str(model_path), "--levels", "2", "--baseline-levels", "1",
         "--latency-repeats", "6"],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=300)
    assert proc.returncode == 0, proc.stderr

    records = eval_cli.parse_view_records(proc.stdout)
    assert len(records) >= 1
    for record in records:
        for key in ("view", "cost_depth2", "cost_depth1", "ratio", "nodes_depth2",
                    "nodes_depth1", "axis_matches_label", "nodes_compared",
                    "cost_heuristic", "cost_label"):
            assert key in record, key
        assert "latency_p99_us_D4" not in record
        row = eval_cli.row_from_record(record, 2, 1)
        assert row["cost_baseline"] > 0.0
        assert row["ratio"] > 0.0
        assert row["cost_heuristic"] > 0.0 and row["cost_label"] > 0.0
    latency = eval_cli.normalize_latency(eval_cli.parse_latency_line(proc.stdout))
    assert latency is not None and latency["samples"] == 6

def test_read_holdout_views_requires_run_json(tmp_path):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    with pytest.raises(eval_cli.MissingInputError, match="no run.json"):
        eval_cli.read_holdout_views(run_dir)

    (run_dir / "run.json").write_text(json.dumps({"seed": 1}), encoding="utf-8")
    with pytest.raises(eval_cli.MissingInputError, match="holdout_view_indices"):
        eval_cli.read_holdout_views(run_dir)

    (run_dir / "run.json").write_text(
        json.dumps({"holdout_view_indices": [3, 7, 11]}), encoding="utf-8")
    assert eval_cli.read_holdout_views(run_dir) == [3, 7, 11]


def test_report_renderer_contains_the_gate_columns(tmp_path):
    rows = [
        {"run_dir": "out/run_seed1337", "view": 0, "cost_levels": 8.0,
         "cost_baseline": 10.0, "ratio": 0.8},
        {"run_dir": "out/run_seed7", "view": 1, "cost_levels": 9.5,
         "cost_baseline": 10.0, "ratio": 0.95},
    ]
    summary = eval_cli.aggregate(rows)
    report = eval_cli.render_report(Path("d.hier"), Path("m.obj"),
                                    [Path("out/run_seed1337"), Path("out/run_seed7")],
                                    rows, summary, 2, 1, None)
    for token in ("cost_depth2", "cost_depth1", "ratioOfSums", "meanRatio",
                  "viewsImproved", "viewsTotal"):
        assert token in report, token
    assert "GATE: PASS \u2014 mean ratio %.4f" % summary["mean_ratio"] in report
    assert "run_seed1337" in report and "run_seed7" in report
    assert report.startswith("# Recursive node-wise predictor")


def test_cross_language_feature_parity_on_a_real_hier(tmp_path):
    """
    The frozen 24/12 feature rows TRAINING builds (``build_dataset_samples``)
    must equal the rows the C++ EVALUATOR builds (``nosp_recursive_eval
    --dump-features``) for the same `.hier` and mesh, lane by lane.

    This is the test that would have caught the camera-decode skew: Python once
    read the pose as ``rotate(-Z, q)`` while the record encodes yaw/pitch, which
    left the look direction a median 64 degrees off at training time only.
    Measured on the 48-view full-run file after the fix: every lane within 5e-7.
    """
    if not eval_cli.evaluator_is_runnable():
        pytest.skip(f"the C++ evaluator {eval_cli.EVAL_BINARY} is not runnable")
    datagen = eval_cli.EVAL_BINARY.parent / "nosp_hier_datagen.exe"
    mesh = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"
    if not datagen.is_file() or not mesh.is_file():
        pytest.skip("nosp_hier_datagen or the canonical mesh is absent")

    hier = tmp_path / "parity.hier"
    proc = subprocess.run([str(datagen), "--mesh", str(mesh), "--out", str(hier),
                           "--views", "6", "--rays", "8", "--max-depth", "3"],
                          capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=600)
    assert proc.returncode == 0, proc.stderr
    dump = tmp_path / "features.jsonl"
    proc = subprocess.run([str(eval_cli.EVAL_BINARY), "--hier", str(hier), "--mesh", str(mesh),
                           "--rays", "8", "--latency-repeats", "1",
                           "--dump-features", str(dump)],
                          capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=600)
    assert proc.returncode == 0, proc.stderr

    samples = {s.view_index: s for s in build_dataset_samples(hier, mesh)}
    rows = [json.loads(line) for line in dump.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == sum(s.node_count for s in samples.values())
    for row in rows:
        sample = samples[row["view"]]
        cpp_features = np.asarray(row["features"], dtype=np.float64)
        cpp_camera = np.asarray(row["camera"], dtype=np.float64)
        assert cpp_features == pytest.approx(sample.features[row["node"]], abs=1e-5), (
            f"view {row['view']} node {row['node']}: node features differ")
        assert cpp_camera == pytest.approx(sample.camera[row["node"]], abs=1e-5), (
            f"view {row['view']} node {row['node']}: camera features differ")


# ---------------------------------------------------------------------------
# Version 2 (multi-level-mixed-family-labels)
# ---------------------------------------------------------------------------
def test_v2_layout_extension_offsets():
    assert HIER_NODE_V2_DTYPE.itemsize == 724
    assert HIER_NODE_V2_DTYPE.fields["familyId"][1] == 684
    assert HIER_NODE_V2_DTYPE.fields["params"][1] == 688
    assert HIER_NODE_V2_DTYPE.fields["perFamilyBestCost"][1] == 704
    assert expected_hier_file_size(2, 4, HIER_VERSION_V2) == 64 + 2 * 52 + 4 * 724


def _v2_payload():
    views, nodes = _default_payload()
    nodes[0].update({"axis": 3, "t": 0.38, "familyId": 2,
                     "params": np.asarray([1.0, 0.38, -0.25, 0.0], np.float32),
                     "perFamilyBestCost": np.asarray([1300.0, np.inf, 1234.5, 1250.0, 1400.0], np.float32)})
    return views, nodes


def test_v2_round_trip(tmp_path):
    views, nodes = _v2_payload()
    path = _write(tmp_path, _build_hier_bytes(views, nodes, version=HIER_VERSION_V2,
                                              record_size=HIER_NODE_SIZE_V2))
    header, _, read = load_hier_dataset(path)
    assert header.version == 2 and header.node_record_size == 724
    assert int(read[0]["familyId"]) == 2 and int(read[0]["axis"]) == 3
    assert read[0]["params"].tolist() == pytest.approx([1.0, 0.38, -0.25, 0.0])
    assert read[0]["perFamilyBestCost"][2] == pytest.approx(1234.5)
    assert np.isinf(read[0]["perFamilyBestCost"][1])


def test_v2_axis3_without_family_is_rejected(tmp_path):
    views, nodes = _v2_payload()
    nodes[0]["familyId"] = 0
    path = _write(tmp_path, _build_hier_bytes(views, nodes, version=HIER_VERSION_V2,
                                              record_size=HIER_NODE_SIZE_V2))
    with pytest.raises(HierDatasetError, match="disagrees with familyId"):
        load_hier_dataset(path)


def test_v2_record_size_must_match_version(tmp_path):
    views, nodes = _v2_payload()
    path = _write(tmp_path, _build_hier_bytes(views, nodes, version=HIER_VERSION_V2,
                                              record_size=HIER_NODE_SIZE))
    with pytest.raises(HierDatasetError, match="Node record size mismatch"):
        load_hier_dataset(path)


def test_v1_still_rejects_axis3(tmp_path):
    views, nodes = _default_payload()
    nodes[0]["axis"] = 3
    path = _write(tmp_path, _build_hier_bytes(views, nodes))
    with pytest.raises(HierDatasetError, match="not 0..2"):
        load_hier_dataset(path)


# ---------------------------------------------------------------------------
# 4. Python-side root parity against a fresh `nosp_datagen --hier` run
#    (todo python-cross-check; determinism-contract root-parity-gate).
#    The C++ collector enforces RootParityMismatch while writing; these tests
#    re-check the WRITTEN files with the readers the training pipeline uses.
#    Skips (with the reason) when the binary or the canonical bunny is absent.
# ---------------------------------------------------------------------------

HIER_DATAGEN = REPO_ROOT / "build" / "bin" / "nosp_datagen.exe"
BUNNY_MESH = REPO_ROOT / "external" / "3d" / "bunny.obj.txt"
PARITY_VIEWS = 6
PARITY_RAYS = 16


def _f32_bits(value) -> int:
    """IEEE-754 bit pattern of one float32 (NaN-safe; -0.0 differs from 0.0)."""
    return int(np.asarray(value, dtype=np.float32).view(np.uint32))


def _f32_bits_array(values) -> np.ndarray:
    return np.asarray(values, dtype=np.float32).view(np.uint32)


@pytest.fixture(scope="module")
def hier_datagen_run(tmp_path_factory):
    """A tiny bunny collection (6 views, 16 rays) written by the real CLI with --hier."""
    if not HIER_DATAGEN.is_file():
        pytest.skip(f"nosp_datagen not built: {HIER_DATAGEN} is absent")
    if not BUNNY_MESH.is_file():
        pytest.skip(f"canonical bunny mesh absent: {BUNNY_MESH}")
    out_dir = tmp_path_factory.mktemp("hier_python_cross_check")
    flat = out_dir / "cross_check.nospds"
    proc = subprocess.run(
        [str(HIER_DATAGEN), "--mesh", str(BUNNY_MESH), "--out", str(flat),
         "--views", str(PARITY_VIEWS), "--rays", str(PARITY_RAYS),
         "--threads", "1", "--hier"],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=600)
    assert proc.returncode == 0, proc.stderr
    hier = Path(str(flat) + ".hier")  # datagen writes PATH.hier beside PATH
    assert hier.is_file(), f"nosp_datagen --hier did not write {hier}"
    return flat, hier


def test_hier_root_parity_against_flat_nospds(hier_datagen_run):
    """
    Per view: the tree root (nodes[firstNodeIndex], nodeIndex 0) carries the flat
    record's axis / t / cost / sahCost / nearTie bit-for-bit and its costVector
    bit-identical. A root the labeler demoted to a leaf (axis < 0) is skipped, as
    the C++ gate skips it; it is counted and reported, not excused.
    """
    flat, hier = hier_datagen_run
    _, flat_records = load_nosp_dataset(flat)
    hier_header, views, nodes = load_hier_dataset(hier)
    assert hier_header.view_count == len(flat_records) == PARITY_VIEWS

    compared = demoted = empty = 0
    for v in range(hier_header.view_count):
        rec = flat_records[v]
        assert int(rec["pose"]["viewpointId"]) == v, "flat records are not in view order"
        view = views[v]
        if int(view["nodeCount"]) == 0:
            empty += 1
            continue
        root = nodes[int(view["firstNodeIndex"])]
        assert int(root["nodeIndex"]) == 0 and int(root["parent"]) == HIER_INVALID_NODE, (
            f"view {v}: first node of the range is not a root")
        if int(root["axis"]) < 0:
            demoted += 1
            continue
        compared += 1
        assert int(root["axis"]) == int(rec["bestAxis"]), f"view {v}: axis differs"
        assert _f32_bits(root["t"]) == _f32_bits(rec["bestT"]), f"view {v}: t differs"
        assert _f32_bits(root["cost"]) == _f32_bits(rec["bestCost"]), f"view {v}: cost differs"
        assert _f32_bits(root["sahCost"]) == _f32_bits(rec["sahCost"]), f"view {v}: sahCost differs"
        assert int(root["nearTie"]) == int(rec["nearTie"]), f"view {v}: nearTie differs"
        assert np.array_equal(_f32_bits_array(root["costVector"]),
                              _f32_bits_array(rec["costVector"])), f"view {v}: costVector differs"

    assert compared + demoted + empty == hier_header.view_count
    assert compared >= 1, "no view had a non-demoted root; the parity check would be vacuous"
    print(f"root parity: {compared} compared, {demoted} demoted (skipped), {empty} empty")


def test_hier_view_poses_match_flat_records(hier_datagen_run):
    """The hierarchical view records and the flat records share the pose bytes view by view."""
    flat, hier = hier_datagen_run
    _, flat_records = load_nosp_dataset(flat)
    hier_header, views, _ = load_hier_dataset(hier)
    for v in range(hier_header.view_count):
        assert views[v]["pose"].tobytes() == flat_records[v]["pose"].tobytes(), (
            f"view {v}: pose record differs between .hier and .nospds")
