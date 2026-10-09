"""Reader for `.nospdp` v1 — the Model 3 depth-and-plane dataset.

Contract: `.ignore/implementation/depthplane_frozen_contract.md` section 3, and
its C++ counterpart `include/nosp/spatial/DepthPlaneDatasetFile.hpp`. The three
size constants below are asserted against that header's `static_assert`s by
`tools/training/tests/test_model3_depth_plane.py`, so the two languages cannot
drift apart silently.

Layout (all little-endian, packed — no padding anywhere):

    DepthPlaneHeader   64 bytes
    DepthPlaneRecord   4468 bytes, recordCount times

      offset  field
      ------  ---------------------------------------------------------------
      0       pose                    8 x float32 + uint32 (viewpointId) = 36
      36      sahCost                 float32
      40      costByBudget            float32[4]      C(D), +inf where unmeasured
      56      planesByBudget          uint8[4]        0, 1, 3, 7
      60      bestBudgetByLambda      uint8[5]        argmin_D [C(D)/C_SAH + l*planes(D)]
      65      nodeCount               uint8           COUNT of present slots
      66      (reserved)              uint8[2]
      68      footprint               float32
      72      nodes                   7 x DepthPlaneNodeRecord
                axis      int8       -1 => absent
                present   uint8
                (reserved) uint8[2]
                t         float32    node-local offset in [0.05, 0.95]
                cost      float32
                headroomPct float32
                costVector float32[153]

Why the record is read as one numpy structured array rather than record by
record: a 1000-view dataset is ~4.5 MB, the whole point of a fixed-size record
format is that the reader can memory-map it, and per-record Python parsing would
be the slowest thing in the training pipeline for no benefit.
"""
from __future__ import annotations

import json
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

# --- frozen sizes (mirrored from DepthPlaneDatasetFile.hpp) -------------------
HEADER_SIZE = 64
NODE_RECORD_SIZE = 628
RECORD_SIZE = 4468
CANDIDATE_COUNT = 153
MAX_NODES = 7
BUDGET_COUNT = 4
LAMBDA_COUNT = 5
MAGIC = b"NOSPDP\x00\x00"
VERSION = 1
BUDGET_MODE_SYMMETRIC = 0

#: Number of forced planes a symmetric budget D uses: 0 for D = 0, else 2^D - 1.
PLANES_BY_BUDGET = (0, 1, 3, 7)


def budget_plane_count(budget: int) -> int:
    """Forced plane count for a symmetric depth budget (0 for D = 0)."""
    return 0 if budget == 0 else (1 << budget) - 1


def _node_dtype() -> np.dtype:
    return np.dtype([
        ("axis", "i1"),
        ("present", "u1"),
        ("_pad", "u1", (2,)),
        ("t", "<f4"),
        ("cost", "<f4"),
        ("headroomPct", "<f4"),
        ("costVector", "<f4", (CANDIDATE_COUNT,)),
    ])


def _record_dtype() -> np.dtype:
    return np.dtype([
        ("posX", "<f4"), ("posY", "<f4"), ("posZ", "<f4"),
        ("rotW", "<f4"), ("rotX", "<f4"), ("rotY", "<f4"), ("rotZ", "<f4"),
        ("fov", "<f4"), ("viewpointId", "<u4"),
        ("sahCost", "<f4"),
        ("costByBudget", "<f4", (BUDGET_COUNT,)),
        ("planesByBudget", "u1", (BUDGET_COUNT,)),
        ("bestBudgetByLambda", "u1", (LAMBDA_COUNT,)),
        ("nodeCount", "u1"),
        ("_pad", "u1", (2,)),
        ("footprint", "<f4"),
        ("nodes", _node_dtype(), (MAX_NODES,)),
    ])


class DepthPlaneSchemaError(RuntimeError):
    """Raised on any deviation from the frozen `.nospdp` layout."""


@dataclass
class DepthPlaneDataset:
    """One parsed `.nospdp` file."""

    records: np.ndarray
    header: Dict[str, Any]
    path: Path
    provenance: Optional[Dict[str, Any]] = None

    def __len__(self) -> int:
        return int(self.records.shape[0])

    @property
    def sah(self) -> np.ndarray:
        """C_SAH per view (float32)."""
        return self.records["sahCost"]

    @property
    def cost_by_budget(self) -> np.ndarray:
        """C(D) per view, shape (N, 4); +inf where a budget was unmeasured."""
        return self.records["costByBudget"]

    @property
    def lambda_grid(self) -> np.ndarray:
        return np.asarray(self.header["lambdaGrid"], dtype=np.float32)

    def radius(self) -> np.ndarray:
        """Camera distance from the centroid of all camera positions.

        The orbit rig orbits the mesh bounds centre, so the centroid of the
        positions is that centre to within the rig's own sampling error — good
        enough to separate distance SHELLS, which is all it is used for.
        """
        pos = np.stack([self.records["posX"], self.records["posY"], self.records["posZ"]], axis=1)
        return np.linalg.norm(pos - pos.mean(axis=0, keepdims=True), axis=1)

    def planes(self) -> np.ndarray:
        """The preorder (axis, t) plane table, shape (N, 7, 2) as (axis, t)."""
        nodes = self.records["nodes"]
        axis = nodes["axis"].astype(np.float32)
        t = nodes["t"].astype(np.float32)
        return np.stack([axis, t], axis=-1)


def read_dataset(path: Path | str, *, expect_complete: bool = True) -> DepthPlaneDataset:
    """Read and fully validate a `.nospdp` v1 file.

    Validation mirrors `DepthPlaneDatasetFile::Read` exactly and in the same
    order, so a file this reader accepts is one that the C++ writer would have
    accepted too. Every failure names what was wrong rather than raising a bare
    struct error.
    """
    path = Path(path)
    raw = path.read_bytes()
    if len(raw) < HEADER_SIZE:
        raise DepthPlaneSchemaError(
            f"{path}: file is {len(raw)} bytes, smaller than the {HEADER_SIZE}-byte header")

    (
        magic, version, budget_mode, record_count, candidate_count,
        max_nodes, record_size, ct, ci, payload_crc, lambda_count,
    ) = struct.unpack_from("<8sHHIIIIffII", raw, 0)
    lambda_grid = list(struct.unpack_from("<5f", raw, 44))

    if magic != MAGIC:
        raise DepthPlaneSchemaError(f"{path}: bad magic {magic!r}, expected {MAGIC!r}")
    if version != VERSION:
        raise DepthPlaneSchemaError(
            f"{path}: .nospdp version {version}, this reader implements {VERSION}. The record "
            f"layout changed; regenerate the dataset instead of reinterpreting this file.")
    if budget_mode != BUDGET_MODE_SYMMETRIC:
        raise DepthPlaneSchemaError(
            f"{path}: budgetMode {budget_mode} is not the symmetric mode "
            f"({BUDGET_MODE_SYMMETRIC}) this reader implements")
    if record_size != RECORD_SIZE:
        raise DepthPlaneSchemaError(
            f"{path}: recordSize {record_size} != compiled {RECORD_SIZE}")
    if candidate_count != CANDIDATE_COUNT:
        raise DepthPlaneSchemaError(
            f"{path}: candidateCount {candidate_count} != frozen {CANDIDATE_COUNT}; the per-node "
            f"cost vectors would be misaligned")
    if max_nodes != MAX_NODES:
        raise DepthPlaneSchemaError(f"{path}: maxNodes {max_nodes} != {MAX_NODES}")
    if lambda_count != LAMBDA_COUNT:
        raise DepthPlaneSchemaError(f"{path}: lambdaCount {lambda_count} != {LAMBDA_COUNT}")

    expected = HEADER_SIZE + record_count * RECORD_SIZE
    if len(raw) != expected:
        raise DepthPlaneSchemaError(
            f"{path}: size {len(raw)} != expected {expected} "
            f"({HEADER_SIZE} + {record_count} x {RECORD_SIZE})")

    payload = raw[HEADER_SIZE:]
    if payload:
        actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
        if actual_crc != payload_crc:
            raise DepthPlaneSchemaError(
                f"{path}: CRC32 mismatch: header {payload_crc:#010x}, computed {actual_crc:#010x}")

    dtype = _record_dtype()
    if dtype.itemsize != RECORD_SIZE:
        raise DepthPlaneSchemaError(
            f"numpy record dtype is {dtype.itemsize} bytes, the contract fixes {RECORD_SIZE}")
    records = np.frombuffer(payload, dtype=dtype, count=record_count) if record_count else \
        np.zeros(0, dtype=dtype)

    _validate_records(path, records)

    header = {
        "version": version, "budgetMode": budget_mode, "recordCount": record_count,
        "candidateCount": candidate_count, "maxNodes": max_nodes, "recordSize": record_size,
        "ct": ct, "ci": ci, "payloadCrc32": payload_crc, "lambdaGrid": lambda_grid,
    }

    prov_path = Path(str(path) + ".provenance.json")
    provenance: Optional[Dict[str, Any]] = None
    if prov_path.is_file():
        try:
            provenance = json.loads(prov_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            provenance = None
        if expect_complete and provenance is not None and not provenance.get("complete"):
            raise DepthPlaneSchemaError(
                f"{prov_path}: provenance is not marked complete; the dataset generation was "
                f"interrupted, so its records may be a partial run")

    return DepthPlaneDataset(records=records, header=header, path=path, provenance=provenance)


def _validate_records(path: Path, records: np.ndarray) -> None:
    """Structural invariants, re-checked on read.

    These are the same rules `DepthPlaneDatasetFile::Write` refuses to write and
    `::Read` refuses to accept. Checking them here too means a hand-edited or
    truncated-by-a-copy file cannot smuggle an inconsistent node table into
    training on a machine where only the Python side runs.
    """
    if records.shape[0] == 0:
        return

    axis = records["nodes"]["axis"]
    present = records["nodes"]["present"]

    bad_axis = (axis < -1) | (axis > 2)
    if bad_axis.any():
        r, s = np.argwhere(bad_axis)[0]
        raise DepthPlaneSchemaError(
            f"{path}: record {r} node {s} has axis {axis[r, s]}, outside {{-1, 0, 1, 2}}")

    inconsistent = (present != 0) != (axis >= 0)
    if inconsistent.any():
        r, s = np.argwhere(inconsistent)[0]
        raise DepthPlaneSchemaError(
            f"{path}: record {r} node {s} is inconsistent: present={present[r, s]} "
            f"with axis={axis[r, s]}")

    # Ancestor closure: children 2i+1 and 2i+2 of slot i may only be present when
    # slot i is. Without it a forced plane could be resolved against a box reached
    # down a different path than the one the labeler measured.
    for slot in range(1, MAX_NODES):
        parent = (slot - 1) // 2
        violation = (present[:, slot] != 0) & (present[:, parent] == 0)
        if violation.any():
            r = int(np.argwhere(violation)[0][0])
            raise DepthPlaneSchemaError(
                f"{path}: record {r} node {slot} is present but its parent slot {parent} is not; "
                f"the node table must be ancestor-closed")

    counts = present.astype(np.int64).sum(axis=1)
    mismatch = counts != records["nodeCount"].astype(np.int64)
    if mismatch.any():
        r = int(np.argwhere(mismatch)[0][0])
        raise DepthPlaneSchemaError(
            f"{path}: record {r} declares nodeCount {records['nodeCount'][r]} but has "
            f"{counts[r]} present slots")

    planes_wrong = records["planesByBudget"].astype(np.int64) != np.asarray(PLANES_BY_BUDGET)
    if planes_wrong.any():
        r, d = np.argwhere(planes_wrong)[0]
        raise DepthPlaneSchemaError(
            f"{path}: record {r} budget {d} declares "
            f"{records['planesByBudget'][r, d]} planes, contract fixes {PLANES_BY_BUDGET[d]}")

    # C_SAH IS budget 0 by definition; a drift here would corrupt every ratio in
    # the audit and the eval, so it is refused rather than tolerated.
    if not np.array_equal(records["costByBudget"][:, 0].view(np.uint32),
                          records["sahCost"].view(np.uint32)):
        bad = np.argwhere(records["costByBudget"][:, 0].view(np.uint32) !=
                          records["sahCost"].view(np.uint32))[0][0]
        raise DepthPlaneSchemaError(
            f"{path}: record {bad} costByBudget[0] is not bit-identical to sahCost; budget 0 IS "
            f"the SAH baseline")


def summarize(ds: DepthPlaneDataset) -> Dict[str, Any]:
    """Cheap descriptive statistics, used by tests and the flow's sanity stage.

    Deliberately reports only what is IN the file. It never substitutes a
    plausible-looking constant for a missing measurement.
    """
    if len(ds) == 0:
        return {"views": 0}
    sah = ds.sah.astype(np.float64)
    costs = ds.cost_by_budget.astype(np.float64)
    finite = np.isfinite(costs)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratios = np.where(finite & (sah[:, None] > 0), costs / np.maximum(sah[:, None], 1e-30),
                          np.nan)
    out: Dict[str, Any] = {
        "views": len(ds),
        "meanSahCost": float(np.nanmean(sah)),
        "meanRatioByBudget": [float(np.nanmean(ratios[:, d])) if np.any(~np.isnan(ratios[:, d]))
                              else None for d in range(BUDGET_COUNT)],
        "finiteFractionByBudget": [float(finite[:, d].mean()) for d in range(BUDGET_COUNT)],
        "meanNodeCount": float(ds.records["nodeCount"].astype(np.float64).mean()),
        "presentSlotFraction": [
            float((ds.records["nodes"]["present"][:, s] != 0).mean()) for s in range(MAX_NODES)
        ],
        "lambdaGrid": list(ds.lambda_grid),
        "bestBudgetHistogram": {
            str(d): int((ds.records["bestBudgetByLambda"][:, 0] == d).sum())
            for d in range(BUDGET_COUNT)
        },
    }
    return out
