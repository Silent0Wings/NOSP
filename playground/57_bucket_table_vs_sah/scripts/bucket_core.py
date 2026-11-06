"""
Idea 57: the file formats and the arithmetic of the gate, on measured costs. No tool runs here.

  .nospbkt          read and write the runtime bucket table (BucketPartitionCache.hpp layout), so the
                    best single tree can be replayed as a one-entry table by the same tool
  axis candidate    candidate c -> its world plane, the float32 arithmetic of AxisCandidatePlane
  best single tree  the candidate with the lowest pooled dataset cost over the selection poses
  block bootstrap   30-frame blocks drawn within each replay path, the same draws for every arm

A replay frame is not an independent sample: the paths are smooth, so neighbouring frames repeat. The
bootstrap therefore draws whole blocks, and draws them within each path so that every resample keeps
all six paths at their own weight.
"""
from __future__ import annotations

import csv
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

Ci = Tuple[float, float, float]  # (pooled ratio, CI low, CI high)
NO_CI: Ci = (float("nan"), float("nan"), float("nan"))

# -- .nospbkt (include/nosp/spatial/BucketPartitionCache.hpp) ---------------------------

BKT_MAGIC = b"NOSPBKT\0"
BKT_VERSION = 1
BKT_FACES = 6
BKT_RESOLUTION = 64
_HEADER = struct.Struct("<8sIQQfffIII")  # magic, version, meshHash, provenanceHash, center[3], faces, res, count
_PLANE = struct.Struct("<ffff")          # normal[3], d
CUBE_BYTES = BKT_FACES * BKT_RESOLUTION * BKT_RESOLUTION


@dataclass(frozen=True)
class BucketFile:
    mesh_hash: int
    provenance_hash: int
    center: Tuple[float, float, float]
    planes: Tuple[Tuple[float, float, float, float], ...]  # float32 values, slot order
    cube: bytes


def read_nospbkt(path: Path) -> BucketFile:
    """Parse and verify a .nospbkt exactly as BucketPartitionCache::Load does, trees aside."""
    raw = Path(path).read_bytes()
    if len(raw) < _HEADER.size + 4:
        raise ValueError(f"{path}: {len(raw)} bytes, too short for a .nospbkt")
    if zlib.crc32(raw[:-4]) & 0xFFFFFFFF != struct.unpack("<I", raw[-4:])[0]:
        raise ValueError(f"{path}: CRC-32 mismatch")
    magic, version, mesh_hash, prov, cx, cy, cz, faces, res, count = _HEADER.unpack_from(raw, 0)
    if magic != BKT_MAGIC or version != BKT_VERSION or faces != BKT_FACES or res != BKT_RESOLUTION:
        raise ValueError(f"{path}: not a version-{BKT_VERSION} 6x64x64 .nospbkt")
    if not 1 <= count <= 255 or len(raw) != _HEADER.size + count * _PLANE.size + CUBE_BYTES + 4:
        raise ValueError(f"{path}: {count} buckets do not match its size {len(raw)}")
    planes = tuple(_PLANE.unpack_from(raw, _HEADER.size + k * _PLANE.size) for k in range(count))
    cube = raw[_HEADER.size + count * _PLANE.size:-4]
    if max(cube) >= count:
        raise ValueError(f"{path}: the cube map names a bucket outside its {count} planes")
    return BucketFile(mesh_hash, prov, (cx, cy, cz), planes, cube)


def nospbkt_bytes(template: BucketFile, planes: Sequence[Sequence[float]], cube: bytes) -> bytes:
    """A .nospbkt with the template's mesh hash, provenance hash and look centre, and these planes
    and cube map. The CRC is zlib's CRC-32, which is nosp::math::Crc32."""
    if not 1 <= len(planes) <= 255 or len(cube) != CUBE_BYTES or max(cube) >= len(planes):
        raise ValueError(f"{len(planes)} planes and a {len(cube)}-byte cube map do not make a table")
    body = _HEADER.pack(BKT_MAGIC, BKT_VERSION, template.mesh_hash, template.provenance_hash, *template.center,
                        BKT_FACES, BKT_RESOLUTION, len(planes))
    body += b"".join(_PLANE.pack(*p) for p in planes) + bytes(cube)
    return body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)


def single_tree_bytes(template: BucketFile, plane: Sequence[float]) -> bytes:
    """A one-entry table: one plane, every cube-map cell on it. The replay then never flips."""
    return nospbkt_bytes(template, [plane], bytes(CUBE_BYTES))


# -- axis candidates (src/spatial/RetentionMatrix.cpp, MeshSplitter.cpp) -----------------

OFFSET_COUNT = 51
STEP_COUNT = 50
CANDIDATE_COUNT = 3 * OFFSET_COUNT


def axis_candidate(candidate: int) -> Tuple[int, int, np.float32]:
    """(axis, step, offset). The offset is float(step) / float(50), in float32 as AxisCandidateOf."""
    if not 0 <= int(candidate) < CANDIDATE_COUNT:
        raise ValueError(f"candidate {candidate} outside [0, {CANDIDATE_COUNT})")
    axis, step = divmod(int(candidate), OFFSET_COUNT)
    return axis, step, np.float32(step) / np.float32(STEP_COUNT)


def axis_candidate_plane(candidate: int, low: Sequence[float], high: Sequence[float]) -> Tuple[float, float, float, float]:
    """SplitPlane::AxisAligned(axis, bounds, offset): a unit axis normal and d = float(lo + t * (hi - lo))
    evaluated in double from float32 inputs. `low`/`high` are the float32 scene bounds."""
    axis, _, offset = axis_candidate(candidate)
    lo, hi = np.float64(np.float32(low[axis])), np.float64(np.float32(high[axis]))
    d = np.float32(lo + np.float64(offset) * (hi - lo))
    normal = [0.0, 0.0, 0.0]
    normal[axis] = 1.0
    return normal[0], normal[1], normal[2], float(d)


def plane_bytes(plane: Sequence[float]) -> bytes:
    return _PLANE.pack(*plane)


def look_centre(low: Sequence[float], high: Sequence[float]) -> Tuple[float, float, float]:
    """(min + max) * 0.5 per axis, in float32, as nosp_bucket_select writes it."""
    return tuple(float((np.float32(lo) + np.float32(hi)) * np.float32(0.5)) for lo, hi in zip(low, high))  # type: ignore


# -- the best single tree --------------------------------------------------------------

def pooled_candidate_costs(costs: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """Per candidate, the sum of its measured cost over `rows`. A rejected (+inf) or missing (NaN)
    cost anywhere makes that candidate's sum +inf, so it can never be the single tree."""
    sub = np.asarray(costs, np.float64)[np.asarray(rows, np.int64)]
    if not len(sub):
        raise ValueError("no selection pose to pool over")
    summed = sub.sum(axis=0)
    summed[~np.isfinite(summed)] = np.inf
    return summed


def best_single_candidate(costs: np.ndarray, rows: np.ndarray) -> int:
    """The one candidate with the lowest pooled cost over `rows`; ties go to the lower id."""
    pooled = pooled_candidate_costs(costs, rows)
    if not np.isfinite(pooled).any():
        raise ValueError("every candidate is rejected on some selection pose")
    return int(np.argmin(pooled))


def selection_rows(assignment_csv: Path) -> np.ndarray:
    """The selection (non-held-out) pose indices, as nosp_bucket_select itself marked them."""
    with open(assignment_csv, newline="", encoding="utf-8") as f:
        rows = [(int(r["pose_index"]), int(r["heldout"])) for r in csv.DictReader(f)]
    if [p for p, _ in rows] != list(range(len(rows))):
        raise ValueError(f"{assignment_csv}: pose_index is not 0..{len(rows) - 1}")
    return np.array([p for p, held in rows if not held], np.int64)


# -- replay rows ---------------------------------------------------------------------------

def read_replay_csv(path: Path) -> Dict[str, np.ndarray]:
    """{"cost": cost_tree, "sah": cost_sah} per frame, in frame order."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if [int(r["frame"]) for r in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: frames are not 0..{len(rows) - 1}")
    return {"cost": np.array([float(r["cost_tree"]) for r in rows]), "sah": np.array([float(r["cost_sah"]) for r in rows])}


def read_bucket_csv(path: Path) -> Dict[str, np.ndarray]:
    """{"active", "flipped", "held"} per frame from PREFIX_<path>_buckets.csv."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return {k: np.array([int(r[k]) for r in rows], np.int64) for k in ("active", "flipped", "held")}


# -- the block bootstrap -----------------------------------------------------------------

def split_block_draws(paths: int, blocks: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, paths, blocks) block positions, drawn with replacement within each path. Rule 9 keeps
    random draws in functions named split*: these pick which measured blocks a resample holds, never a cost."""
    if paths < 1 or blocks < 1 or resamples < 1:
        raise ValueError(f"cannot bootstrap {paths} paths x {blocks} blocks {resamples} times")
    return np.random.default_rng(seed).integers(0, blocks, size=(resamples, paths, blocks))


def block_sums(values: np.ndarray, block: int) -> np.ndarray:
    """(paths, frames) -> (paths, frames // block) sums. Frames must split into whole blocks."""
    values = np.asarray(values, np.float64)
    paths, frames = values.shape
    if block < 1 or frames % block:
        raise ValueError(f"{frames} frames do not split into blocks of {block}")
    return values.reshape(paths, frames // block, block).sum(axis=2)


def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline). NaN, which no criterion accepts, unless every value is finite."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all()) or baseline.sum() <= 0.0:
        return float("nan")
    return float(cost.sum() / baseline.sum())


def ratio_ci(cost: np.ndarray, baseline: np.ndarray, block: int, draws: np.ndarray, level: float) -> Ci:
    """Pooled ratio over (paths, frames) and its percentile CI. Each resample takes, in every path, the
    blocks `draws` names; the same draws serve every arm, so the ratio stays paired."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    if cost.shape != baseline.shape or cost.ndim != 2:
        raise ValueError(f"cost {cost.shape} and baseline {baseline.shape} must be the same (paths, frames)")
    point = pooled_ratio(cost, baseline)
    if not np.isfinite(point):
        return NO_CI
    num, den = block_sums(cost, block), block_sums(baseline, block)
    if draws.shape[1:] != num.shape:
        raise ValueError(f"draws cover {draws.shape[1:]} (paths, blocks), the rows are {num.shape}")
    rows = np.arange(num.shape[0])[None, :, None]
    resampled = num[rows, draws].sum(axis=(1, 2)) / den[rows, draws].sum(axis=(1, 2))
    tail = 100.0 * (1.0 - level) / 2.0
    return point, float(np.percentile(resampled, tail)), float(np.percentile(resampled, 100.0 - tail))


def mean_frame_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """The lead's statistic: the mean over frames of cost / SAH. Reported, never gated."""
    cost, baseline = np.asarray(cost, np.float64).ravel(), np.asarray(baseline, np.float64).ravel()
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all()) or (baseline <= 0.0).any():
        return float("nan")
    return float(np.mean(cost / baseline))


def _stack(arm: Mapping[str, Mapping[str, Sequence[float]]], paths: Sequence[str], key: str) -> np.ndarray:
    return np.array([np.asarray(arm[p][key], np.float64) for p in paths])


def measure_mesh(arms: Mapping[str, Mapping[str, Mapping[str, Any]]], paths: Sequence[str], *, block: int,
                 draws: np.ndarray, level: float) -> Dict[str, Any]:
    """Every ratio of one mesh from its replay rows: arms = {"bucket"|"single": {path: {"cost", "sah",
    "flips", "used"}}}. Both arms must have traced the same SAH tree on the same rays."""
    bucket, single = arms["bucket"], arms["single"]
    sah = _stack(bucket, paths, "sah")
    if not np.array_equal(sah, _stack(single, paths, "sah")):
        raise ValueError("the bucket and single-tree replays did not trace the same SAH rows")
    b, s = _stack(bucket, paths, "cost"), _stack(single, paths, "cost")
    measured: Dict[str, Any] = {
        "frames": int(sah.shape[1]), "paths": list(paths),
        "bucket_vs_sah": ratio_ci(b, sah, block, draws, level),
        "single_vs_sah": ratio_ci(s, sah, block, draws, level),
        "bucket_vs_single": ratio_ci(b, s, block, draws, level),
        "bucket_mean_frame_ratio": mean_frame_ratio(b, sah),
        "single_mean_frame_ratio": mean_frame_ratio(s, sah),
        "sah_share_per_path": [float(x) for x in sah.sum(axis=1) / sah.sum()],
        "per_path": {},
    }
    for k, p in enumerate(paths):
        measured["per_path"][p] = {
            "bucket_vs_sah": pooled_ratio(b[k], sah[k]), "single_vs_sah": pooled_ratio(s[k], sah[k]),
            "bucket_vs_single": pooled_ratio(b[k], s[k]), "bucket_mean_frame_ratio": mean_frame_ratio(b[k], sah[k]),
            "flips": int(bucket[p].get("flips", 0)), "buckets_used": int(bucket[p].get("used", 0))}
    return measured


def gate_rows(measured: Mapping[str, Mapping[str, Any]], meshes: Sequence[str]) -> List[Dict[str, Any]]:
    """One row per gated mesh. A mesh with no measurement gets no row, so the gate counts it missing."""
    rows = []
    for mesh in meshes:
        if mesh not in measured:
            continue
        point, _, upper = measured[mesh]["bucket_vs_sah"]
        rows.append({"unit": mesh, "ratio_vs_sah": point, "ratio_vs_sah_ci_upper": upper,
                     "ratio_vs_single_ci_upper": measured[mesh]["bucket_vs_single"][2]})
    return rows
