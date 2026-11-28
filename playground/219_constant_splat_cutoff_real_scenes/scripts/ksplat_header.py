"""Idea 219 - the `.ksplat` header, read from Python (standard library only).

A mirror of the header part of cpp/src/x219_ksplat.cpp, for the flow's `source` checks and for the tests. It reads
the 4096-byte file header, the 1024-byte section headers and each section's partly filled bucket lengths. No splat
is decoded here.

Layout (little endian), plan_219 section 3.2:
  file header: version major (byte 0), minor (1), max section count (u32 at 4), section count (8), max splat count
    (12), splat count (16), compression level (u16 at 20), scene centre (3 x f32 at 24), harmonics range (f32 at 36, 40)
  section header: splat count (u32 at 0), max splat count (4), bucket size (8), bucket count (12), bucket block size
    (f32 at 16), bucket storage bytes (u16 at 20), compression scale range (u32 at 24), full bucket count (32),
    partly filled bucket count (36), harmonics degree (u16 at 40)
  section data: partly filled lengths (u32 each), bucket centres (3 x f32 each), then max splat count records
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence

HEADER_BYTES = 4096
SECTION_HEADER_BYTES = 1024
DEFAULT_SCALE_RANGE = 32767
SH_VALUES = {0: 0, 1: 9, 2: 24}


def bytes_per_splat(level: int, sh_degree: int) -> int:
    """Bytes of one splat record: 44 / 80 / 140 at level 0, 24 / 42 / 72 at level 1, 24 / 33 / 48 at level 2."""
    if level not in (0, 1, 2) or sh_degree not in SH_VALUES:
        raise ValueError(f"unknown compression level {level} or harmonics degree {sh_degree}")
    base = 44 if level == 0 else 24
    per_value = {0: 4, 1: 2, 2: 1}[level]
    return base + per_value * SH_VALUES[sh_degree]


def section_size(bytes_per: int, max_splats: int, bucket_count: int, partial_count: int, bucket_bytes: int = 12) -> int:
    """Bytes of one section: records, bucket centres, partly filled bucket lengths."""
    return int(bytes_per) * int(max_splats) + int(bucket_bytes) * int(bucket_count) + 4 * int(partial_count)


def half_to_float(h: int) -> float:
    """An IEEE 754 half float (16 bits) as a Python float."""
    return struct.unpack("<e", struct.pack("<H", int(h) & 0xFFFF))[0]


def bucket_index(i: int, bucket_size: int, full_bucket_count: int, partial_lengths: Sequence[int]) -> int:
    """The bucket of local splat index i: floor(i / bucket size) inside the full buckets; beyond them, a walk over
    the partly filled lengths, starting at bucket `full bucket count`. ValueError when i is past the last splat."""
    i = int(i)
    full = int(full_bucket_count) * int(bucket_size)
    if i < 0:
        raise ValueError("a splat index cannot be negative")
    if i < full:
        return i // int(bucket_size)
    end = full
    for k, length in enumerate(partial_lengths):
        end += int(length)
        if i < end:
            return int(full_bucket_count) + k
    raise ValueError(f"splat index {i} is past the last bucket")


def centre_value(u: int, scale_range: int, block_size: float, bucket_centre: float) -> float:
    """One axis of a centre at levels 1 and 2: (u - R) x (block size / 2 / R) + bucket centre."""
    r = int(scale_range) or DEFAULT_SCALE_RANGE
    return (int(u) - r) * (float(block_size) / 2.0 / r) + float(bucket_centre)


def parse(read_at: Callable[[int, int], bytes], file_size: int) -> Dict[str, Any]:
    """Parse the headers through read_at(offset, count). Returns the header as a dict with a "sections" list and a
    "problems" list (empty when every round-number check holds). Never raises on a bad file: it reports."""
    problems: List[str] = []
    out: Dict[str, Any] = {"file_bytes": int(file_size), "sections": [], "problems": problems}
    if file_size < HEADER_BYTES:
        problems.append("file is shorter than the 4096-byte header")
        return out
    head = read_at(0, HEADER_BYTES)
    out["version_major"], out["version_minor"] = head[0], head[1]
    (out["max_section_count"], out["section_count"], out["max_splat_count"],
     out["splat_count"]) = struct.unpack_from("<IIII", head, 4)
    out["compression_level"] = struct.unpack_from("<H", head, 20)[0]
    out["scene_centre"] = list(struct.unpack_from("<fff", head, 24))
    out["sh_min"], out["sh_max"] = struct.unpack_from("<ff", head, 36)
    if (out["version_major"], out["version_minor"]) != (0, 1):
        problems.append(f"version is {out['version_major']}.{out['version_minor']}, expected 0.1")
    level = out["compression_level"]
    if level not in (0, 1, 2):
        problems.append(f"unknown compression level {level}")
        return out
    n_max, n_sec = out["max_section_count"], out["section_count"]
    if n_sec == 0 or n_sec > n_max or n_max > 65536:
        problems.append(f"bad section counts ({n_sec} of {n_max})")
        return out
    headers_end = HEADER_BYTES + SECTION_HEADER_BYTES * n_max
    if file_size < headers_end:
        problems.append("file is shorter than its section headers")
        return out
    offset = headers_end
    splat_sum = 0
    for s in range(n_sec):
        h = read_at(HEADER_BYTES + SECTION_HEADER_BYTES * s, 44)
        sec: Dict[str, Any] = {}
        (sec["splat_count"], sec["max_splat_count"], sec["bucket_size"],
         sec["bucket_count"]) = struct.unpack_from("<IIII", h, 0)
        sec["bucket_block_size"] = struct.unpack_from("<f", h, 16)[0]
        sec["bucket_storage_bytes"] = struct.unpack_from("<H", h, 20)[0]
        sec["compression_scale_range"] = struct.unpack_from("<I", h, 24)[0]
        sec["full_bucket_count"], sec["partial_bucket_count"] = struct.unpack_from("<II", h, 32)
        sec["sh_degree"] = struct.unpack_from("<H", h, 40)[0]
        where = f"section {s}: "
        if sec["sh_degree"] not in SH_VALUES:
            problems.append(where + f"unknown harmonics degree {sec['sh_degree']}")
            return out
        sec["bytes_per_splat"] = bytes_per_splat(level, sec["sh_degree"])
        if sec["splat_count"] > sec["max_splat_count"]:
            problems.append(where + "splat count above its max splat count")
        if level >= 1 and sec["bucket_storage_bytes"] != 12:
            problems.append(where + f"bucket storage is {sec['bucket_storage_bytes']} bytes, expected 12")
        if level >= 1 and sec["bucket_size"] == 0:
            problems.append(where + "bucket size is 0")
        if sec["full_bucket_count"] + sec["partial_bucket_count"] > sec["bucket_count"]:
            problems.append(where + "full plus partly filled buckets exceed the bucket count")
        sec["data_offset"] = offset
        sec["size_bytes"] = section_size(sec["bytes_per_splat"], sec["max_splat_count"], sec["bucket_count"],
                                         sec["partial_bucket_count"], sec["bucket_storage_bytes"])
        if offset + sec["size_bytes"] > file_size:
            problems.append(where + "its data runs past the end of the file")
            out["sections"].append(sec)
            return out
        raw = read_at(offset, 4 * sec["partial_bucket_count"])
        sec["partial_lengths"] = list(struct.unpack_from(f"<{sec['partial_bucket_count']}I", raw, 0))
        held = sec["full_bucket_count"] * sec["bucket_size"] + sum(sec["partial_lengths"])
        if level >= 1 and held != sec["splat_count"]:
            problems.append(where + f"full buckets x bucket size + partly filled lengths = {held}, but the splat "
                                    f"count is {sec['splat_count']}")
        splat_sum += sec["splat_count"]
        offset += sec["size_bytes"]
        out["sections"].append(sec)
    out["expected_file_bytes"] = offset
    if offset != file_size:
        problems.append(f"section sizes add up to {offset} bytes, the file has {file_size}")
    if splat_sum != out["splat_count"]:
        problems.append(f"section splat counts add up to {splat_sum}, the header says {out['splat_count']}")
    return out


def parse_bytes(data: bytes) -> Dict[str, Any]:
    """Parse an in-memory file (the tests build a small one)."""
    return parse(lambda off, n: data[off:off + n], len(data))


def read_header(path: Path) -> Dict[str, Any]:
    """Parse the headers of a file on disk; only the headers and the partly filled lengths are read."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as fh:
        def read_at(off: int, n: int) -> bytes:
            fh.seek(off)
            return fh.read(n)
        return parse(read_at, size)
