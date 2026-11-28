"""Tests of idea 219's `.ksplat` header reader (Python side): a hand-made three-bucket file (one partly filled), a
two-section file, broken files, the bucket index rule, the centre formula, half floats, the size table. The scene
files on disk are checked too when they are there (skipped when absent). No tool, no GPU, no bytecode."""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import ksplat_header as KH  # noqa: E402

REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))


def make_file(sections, *, level=1, max_sections=None, version=(0, 1), header_splats=None) -> bytes:
    """A small in-memory .ksplat file. sections: dicts with bucket_size, full, partial (list of lengths), spare
    (unused record slots), sh_degree. Records are zero bytes; only the headers and the bucket data matter here."""
    max_sections = max_sections or len(sections)
    head = bytearray(KH.HEADER_BYTES)
    sec_heads = bytearray(KH.SECTION_HEADER_BYTES * max_sections)
    data = bytearray()
    total = 0
    total_max = 0
    for i, s in enumerate(sections):
        count = s["full"] * s["bucket_size"] + sum(s["partial"])
        max_count = count + s.get("spare", 0)
        buckets = s["full"] + len(s["partial"])
        base = KH.SECTION_HEADER_BYTES * i
        struct.pack_into("<IIII", sec_heads, base, s.get("splat_count", count), max_count, s["bucket_size"], buckets)
        struct.pack_into("<f", sec_heads, base + 16, 5.0)
        struct.pack_into("<H", sec_heads, base + 20, 12)
        struct.pack_into("<I", sec_heads, base + 24, 32767)
        struct.pack_into("<II", sec_heads, base + 32, s["full"], len(s["partial"]))
        struct.pack_into("<H", sec_heads, base + 40, s.get("sh_degree", 0))
        data += struct.pack(f"<{len(s['partial'])}I", *s["partial"])
        for b in range(buckets):
            data += struct.pack("<fff", float(b), 2.0 * b, -1.0 * b)
        data += bytes(KH.bytes_per_splat(level, s.get("sh_degree", 0)) * max_count)
        total += count
        total_max += max_count
    head[0], head[1] = version
    struct.pack_into("<IIII", head, 4, max_sections, len(sections), total_max,
                     total if header_splats is None else header_splats)
    struct.pack_into("<H", head, 20, level)
    return bytes(head) + bytes(sec_heads) + bytes(data)


THREE_BUCKETS = {"bucket_size": 4, "full": 2, "partial": [3], "spare": 1}


def test_a_three_bucket_file_with_one_partly_filled_bucket_passes_every_check():
    hd = KH.parse_bytes(make_file([THREE_BUCKETS]))
    assert hd["problems"] == []
    assert (hd["version_major"], hd["version_minor"]) == (0, 1)
    assert hd["compression_level"] == 1 and hd["section_count"] == 1 and hd["splat_count"] == 11
    sec = hd["sections"][0]
    assert sec["splat_count"] == 11 and sec["max_splat_count"] == 12
    assert sec["bucket_size"] == 4 and sec["bucket_count"] == 3
    assert sec["full_bucket_count"] == 2 and sec["partial_bucket_count"] == 1 and sec["partial_lengths"] == [3]
    assert sec["bucket_block_size"] == 5.0 and sec["compression_scale_range"] == 32767
    assert sec["bytes_per_splat"] == 24
    assert sec["data_offset"] == 4096 + 1024
    assert sec["size_bytes"] == 24 * 12 + 12 * 3 + 4 * 1
    assert hd["expected_file_bytes"] == hd["file_bytes"]


def test_a_two_section_file_places_the_second_section_right_after_the_first():
    second = {"bucket_size": 4, "full": 1, "partial": [2, 1]}
    hd = KH.parse_bytes(make_file([THREE_BUCKETS, second], max_sections=3))
    assert hd["problems"] == []
    assert hd["max_section_count"] == 3 and hd["section_count"] == 2 and hd["splat_count"] == 11 + 7
    first, sec = hd["sections"]
    assert first["data_offset"] == 4096 + 3 * 1024  # the data starts after every section header slot
    assert sec["data_offset"] == first["data_offset"] + first["size_bytes"]
    assert sec["partial_lengths"] == [2, 1] and sec["splat_count"] == 7


def test_broken_files_are_reported_not_accepted():
    good = make_file([THREE_BUCKETS])
    assert any("section sizes add up" in p for p in KH.parse_bytes(good + b"\0")["problems"])
    assert any("shorter" in p for p in KH.parse_bytes(good[:100])["problems"])
    assert any("version" in p for p in KH.parse_bytes(make_file([THREE_BUCKETS], version=(1, 0)))["problems"])
    wrong_count = dict(THREE_BUCKETS, splat_count=10)
    assert any("partly filled lengths" in p for p in KH.parse_bytes(make_file([wrong_count]))["problems"])
    assert any("header says" in p for p in KH.parse_bytes(make_file([THREE_BUCKETS], header_splats=99))["problems"])
    assert any("runs past the end" in p or "section sizes" in p for p in KH.parse_bytes(good[:-8])["problems"])


def test_the_bucket_index_rule():
    # two full buckets of 4, then partly filled buckets of 3 and 2
    got = [KH.bucket_index(i, 4, 2, [3, 2]) for i in range(13)]
    assert got == [0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 3, 3]
    with pytest.raises(ValueError):
        KH.bucket_index(13, 4, 2, [3, 2])
    with pytest.raises(ValueError):
        KH.bucket_index(-1, 4, 2, [3, 2])


def test_the_centre_formula_stays_within_half_a_block_of_the_bucket_centre():
    assert KH.centre_value(32767, 32767, 5.0, 1.25) == 1.25
    assert KH.centre_value(0, 32767, 5.0, 1.25) == pytest.approx(1.25 - 2.5)
    assert KH.centre_value(65534, 32767, 5.0, 1.25) == pytest.approx(1.25 + 2.5)
    step = KH.centre_value(32768, 32767, 5.0, 0.0)
    assert step == pytest.approx(5.0 / 2.0 / 32767) and 0.00007 < step < 0.00008
    assert KH.centre_value(32768, 0, 5.0, 0.0) == step  # a stored range of 0 means the default range


def test_half_floats():
    assert KH.half_to_float(0x3C00) == 1.0
    assert KH.half_to_float(0xC000) == -2.0
    assert KH.half_to_float(0x0000) == 0.0
    assert KH.half_to_float(0x3555) == pytest.approx(1.0 / 3.0, rel=1e-3)
    assert KH.half_to_float(0x0001) == pytest.approx(2.0 ** -24)
    assert KH.half_to_float(0x7C00) == float("inf")


def test_bytes_per_splat_table():
    assert [KH.bytes_per_splat(0, d) for d in (0, 1, 2)] == [44, 80, 140]
    assert [KH.bytes_per_splat(1, d) for d in (0, 1, 2)] == [24, 42, 72]
    assert [KH.bytes_per_splat(2, d) for d in (0, 1, 2)] == [24, 33, 48]
    with pytest.raises(ValueError):
        KH.bytes_per_splat(3, 0)
    with pytest.raises(ValueError):
        KH.bytes_per_splat(1, 3)


def test_section_size_formula():
    assert KH.section_size(24, 12, 3, 1) == 24 * 12 + 12 * 3 + 4
    assert KH.section_size(48, 10, 0, 0) == 480


@pytest.mark.parametrize("scene", [*CFG["scenes"], CFG["quick_scene"]], ids=lambda s: s["name"])
def test_the_scene_files_on_disk_pass_the_header_checks(scene):
    path = REPO / scene["file"]
    if not path.is_file():
        pytest.skip(f"{scene['file']} is not on disk")
    hd = KH.read_header(path)
    assert hd["problems"] == []
    assert hd["splat_count"] == scene["splats"]
    assert all(s["bytes_per_splat"] == 24 for s in hd["sections"])
    assert hd["expected_file_bytes"] == path.stat().st_size


HIGH_FILES = {"bonsai": 956101, "truck": 1556875, "garden": 3758190, "stump": 3759899}  # plan section 3.2


@pytest.mark.parametrize("scene", sorted(HIGH_FILES))
def test_the_high_files_on_disk_pass_the_size_formula_too(scene):
    # Not used by this idea (level 2, harmonics degree 2, 48 bytes per splat); they check the size formula only.
    path = REPO / f"external/splat_scenes/markkellogg/{scene}/{scene}_high.ksplat"
    if not path.is_file():
        pytest.skip(f"{path.name} is not on disk")
    hd = KH.read_header(path)
    assert hd["problems"] == []
    assert hd["splat_count"] == HIGH_FILES[scene] and hd["compression_level"] == 2
    assert all(s["bytes_per_splat"] == 48 for s in hd["sections"])
    assert hd["expected_file_bytes"] == path.stat().st_size


def test_the_trimmed_file_is_the_multi_section_one_when_it_is_on_disk():
    path = REPO / CFG["quick_scene"]["file"]
    if not path.is_file():
        pytest.skip("bonsai_trimmed.ksplat is not on disk")
    assert KH.read_header(path)["section_count"] == 14
