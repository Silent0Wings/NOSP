"""Reader for the .nospdsb v1 dataset (cpp/include/nosp/dsb/DsbDatasetFile.hpp; little-endian).

Header : "NOSPDSB\\0" | u32 version=1 | u32 descriptorDims=35 | u32 candidateSpace=870 | u32 rowCount |
         u8[32] configHash | u8[32] binarySha256
Row    : char[16] sceneId | u8 face | u8[32] sceneHash | f32 descriptor[35] | u32 searchedCount |
         searchedCount x {u32 id, f64 ray, f64 cull, u8 refused} (21 bytes, packed) |
         u32 winner | f64 staticRay | f64 staticCull | u32 tieCount + tieCount x u32
Footer : u32 crc32 over every preceding byte (zlib.crc32 == nosp::math::Crc32).
"""
from __future__ import annotations

import hashlib
import math
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import numpy as np

MAGIC = b"NOSPDSB\x00"
VERSION = 1
DESCRIPTOR_DIMS = 35
ROOT_T_STEPS = 19
CANDIDATE_SPACE = (1 + 3 * ROOT_T_STEPS) * 5 * 3
ALPHA_COUNT, LEAF_COUNT = 5, 3
T_LO, T_SPAN = 0.1, 0.8

CAND_DTYPE = np.dtype([("id", "<u4"), ("ray", "<f8"), ("cull", "<f8"), ("refused", "u1")])
assert CAND_DTYPE.itemsize == 21, "candidate record must be 21 packed bytes"
_HEADER = struct.Struct("<8s4I32s32s")
assert _HEADER.size == 88
assert CANDIDATE_SPACE == 870


class DsbFormatError(Exception):
    pass


@dataclass
class DsbRow:
    scene_id: str
    face: int
    scene_hash: bytes
    descriptor: np.ndarray            # float32 [35]
    searched: np.ndarray              # CAND_DTYPE [k]
    winner: int
    static_ray: float
    static_cull: float
    tie_ids: List[int] = field(default_factory=list)


@dataclass
class DsbDataset:
    version: int
    descriptor_dims: int
    candidate_space: int
    config_hash: bytes
    binary_sha256: bytes
    rows: List[DsbRow]
    file_sha256: str = ""

    def descriptors(self) -> np.ndarray:
        return np.stack([r.descriptor for r in self.rows]).astype(np.float32)


def decompose(cid: int):
    """candidate id -> (root_mode 0..3, t_step or -1, alpha, leaf). Mirrors FromCandidateIndex."""
    if not 0 <= cid < CANDIDATE_SPACE:
        raise ValueError(f"candidate id {cid} outside [0, {CANDIDATE_SPACE})")
    leaf = cid % LEAF_COUNT
    rest = cid // LEAF_COUNT
    alpha = rest % ALPHA_COUNT
    block = rest // ALPHA_COUNT
    if block == 0:
        return 0, -1, alpha, leaf
    return 1 + (block - 1) // ROOT_T_STEPS, (block - 1) % ROOT_T_STEPS, alpha, leaf


def compose(mode: int, t_step: int, alpha: int, leaf: int) -> int:
    block = 0 if mode == 0 else 1 + (mode - 1) * ROOT_T_STEPS + t_step
    return (block * ALPHA_COUNT + alpha) * LEAF_COUNT + leaf


def t_value(step: int) -> float:
    return T_LO + T_SPAN * step / (ROOT_T_STEPS - 1)


def round_half_up(x: float) -> int:
    """std::round / lround for x >= 0 (the C++ decode), not Python's half-to-even round."""
    return math.floor(x + 0.5)


def snap_t_step(t: float) -> int:
    s = round_half_up((min(max(t, T_LO), T_LO + T_SPAN) - T_LO) / T_SPAN * (ROOT_T_STEPS - 1))
    return int(min(max(s, 0), ROOT_T_STEPS - 1))


def parse_dsb(data: bytes) -> DsbDataset:
    if len(data) < _HEADER.size + 4:
        raise DsbFormatError("file too small")
    magic, version, dims, cspace, nrows, cfg, binsha = _HEADER.unpack_from(data, 0)
    if magic != MAGIC:
        raise DsbFormatError("bad magic")
    if version != VERSION:
        raise DsbFormatError(f"unsupported version {version}")
    if dims != DESCRIPTOR_DIMS:
        raise DsbFormatError(f"descriptor dims {dims} != {DESCRIPTOR_DIMS}")
    if cspace != CANDIDATE_SPACE:
        raise DsbFormatError(f"candidate space {cspace} != {CANDIDATE_SPACE}")
    (crc,) = struct.unpack_from("<I", data, len(data) - 4)
    if zlib.crc32(data[:-4]) & 0xFFFFFFFF != crc:
        raise DsbFormatError("CRC mismatch")
    end = len(data) - 4
    pos = _HEADER.size
    rows: List[DsbRow] = []
    try:
        for _ in range(nrows):
            sid = data[pos:pos + 16].split(b"\x00", 1)[0].decode("ascii", "replace")
            face = data[pos + 16]
            shash = bytes(data[pos + 17:pos + 49])
            pos += 49
            desc = np.frombuffer(data, "<f4", DESCRIPTOR_DIMS, pos).copy()
            pos += 4 * DESCRIPTOR_DIMS
            (k,) = struct.unpack_from("<I", data, pos)
            pos += 4
            if pos + k * CAND_DTYPE.itemsize > end:
                raise DsbFormatError("searched list overruns file")
            searched = np.frombuffer(data, CAND_DTYPE, k, pos).copy()
            pos += k * CAND_DTYPE.itemsize
            winner, sray, scull, tc = struct.unpack_from("<IddI", data, pos)
            pos += 24
            if pos + 4 * tc > end:
                raise DsbFormatError("tie list overruns file")
            ties = list(struct.unpack_from(f"<{tc}I", data, pos)) if tc else []
            pos += 4 * tc
            if winner >= CANDIDATE_SPACE or any(t >= CANDIDATE_SPACE for t in ties) or \
                    (k and int(searched["id"].max()) >= CANDIDATE_SPACE):
                raise DsbFormatError("candidate id out of range")
            rows.append(DsbRow(sid, face, shash, desc, searched, winner, sray, scull, ties))
    except struct.error as exc:
        raise DsbFormatError(f"truncated: {exc}") from exc
    if pos != end:
        raise DsbFormatError(f"{end - pos} trailing bytes before footer")
    return DsbDataset(version, dims, cspace, bytes(cfg), bytes(binsha), rows, hashlib.sha256(data).hexdigest())


def read_dsb(path) -> DsbDataset:
    return parse_dsb(Path(path).read_bytes())


EVAL_SUFFIX = "@E"


def is_eval_row(row: DsbRow) -> bool:
    """Gate-0 / benchmark rows ("<id>@E": the P_L winner scored on P_E) carry evaluation costs, not labels."""
    return row.scene_id.endswith(EVAL_SUFFIX)


def drop_eval_rows(ds: DsbDataset) -> DsbDataset:
    """Dataset without the "@E" rows. Training and export read datasets ONLY through this filter, so evaluation
    rows can never become labels. file_sha256 (the provenance of the file read) is kept."""
    return DsbDataset(ds.version, ds.descriptor_dims, ds.candidate_space, ds.config_hash, ds.binary_sha256,
                      [r for r in ds.rows if not is_eval_row(r)], ds.file_sha256)


def write_dsb(path, ds: DsbDataset) -> None:
    """Writer for tests / synthetic fixtures only (the real writer is the C++ SaveDsbDataset)."""
    out = bytearray(_HEADER.pack(MAGIC, ds.version, ds.descriptor_dims, ds.candidate_space, len(ds.rows),
                                 ds.config_hash, ds.binary_sha256))
    for r in ds.rows:
        out += r.scene_id.encode("ascii")[:16].ljust(16, b"\x00") + bytes([r.face]) + r.scene_hash
        out += np.asarray(r.descriptor, "<f4").tobytes()
        out += struct.pack("<I", len(r.searched)) + np.asarray(r.searched, CAND_DTYPE).tobytes()
        out += struct.pack("<IddI", r.winner, r.static_ray, r.static_cull, len(r.tie_ids))
        out += struct.pack(f"<{len(r.tie_ids)}I", *r.tie_ids)
    out += struct.pack("<I", zlib.crc32(bytes(out)) & 0xFFFFFFFF)
    Path(path).write_bytes(bytes(out))
