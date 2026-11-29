"""Idea 220 on the user's splat scene: a presence check and the recorded numbers of the opacity stop. Trains nothing.

No training exists for idea 220: the stop level is a setting of the renderer (winner 220's gated arm stop_t03: a pixel stops
at 97 % opaque). This session renders nothing either. It has two stages:
    scene   checks that the splat scene file (the runner copies it into the session folder) is a .ksplat that the core's reader
            accepts (the header and section checks of OpacityStop220.cpp; no splat is decoded), and says whether its sha256 is
            one of the four recorded scenes of winner 220 (configs/opacity_stop.json) or is the user's own scene
    levels  writes 01_levels/<m>/stop_levels.json: the five stop levels (their spec, the opacity each stops at, the record's
            role), the gated arm, the quality level (35 dB), and, for a recorded scene only, the recorded numbers of winner
            220 copied from its summary.md (time ratio, 95 % range and saving for every arm of every scene, and the deciding lines)

Recorded numbers: winning_ideas/_output/220_opacity_stop_real_scenes/full/reports/summary.md (read only, parsed as written).
Caveats: the runner's own device check comes first and needs CUDA, as for every session. The scene file is copied into the
session folder by the runner (a copy of the whole scene file, a few hundred MB for the recorded scenes).
"""
from __future__ import annotations

import json
import math
import re
import struct
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .common import WINNERS, Stage, StageFailed, mesh_name_of, read_json

IDEA_220 = WINNERS / "220_opacity_stop_real_scenes"
CONFIG = IDEA_220 / "configs" / "opacity_stop.json"
SUMMARY = WINNERS / "_output" / "220_opacity_stop_real_scenes" / "full" / "reports" / "summary.md"
ARM_ROW = re.compile(r"^\| (full_twin|stop_t\d+) \| [^|]*\| ([0-9.]+) \| ([0-9.]+) to ([0-9.]+) \| (-?[0-9.]+) % \|", re.M)
KSPLAT_HEADER_BYTES = 4096          # the file header (the core's kKsplatHeaderBytes)
KSPLAT_SECTION_HEADER_BYTES = 1024  # one section header (the core's kKsplatSectionHeaderBytes)


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    """No training: the settings say so and name the record the numbers come from."""
    return {"quick": bool(quick), "model": "none: no training (the stop level is a setting of the renderer)",
            "recorded_in": "winning_ideas/_output/220_opacity_stop_real_scenes/full/reports/summary.md",
            "base_idea": "", "seeds": []}


def expected_files(idea: str, sess) -> List[str]:
    """The file the app reads from this session (the same file for a recorded scene and for the user's own scene)."""
    return [f"01_levels/{mesh_name_of(sess.mesh_src)}/stop_levels.json"]


def scene_of(cfg: Dict[str, Any], sha: str) -> Optional[str]:
    """The name of the recorded scene whose sha256 is `sha`, else None (the quick scene counts as bonsai's trimmed copy)."""
    for scene in list(cfg["scenes"]) + [cfg["quick_scene"]]:
        if scene["sha256"] == sha:
            return scene["name"]
    return None


def stop_levels(cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The five stop arms: spec, the opacity a pixel stops at (1 - level), and the record's role text."""
    out: List[Dict[str, Any]] = []
    for arm in cfg["arms"]:
        if not str(arm["spec"]).startswith("stop:"):
            continue
        level = float(str(arm["spec"]).split(":", 1)[1])
        out.append({"arm": arm["name"], "spec": arm["spec"], "stop_level": level,
                    "stop_at_opacity_percent": round(100.0 * (1.0 - level), 6), "gated": arm["name"] == cfg["gated_arm"],
                    "role": arm["role"]})
    return out


def recorded_numbers(text: str) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Per scene and arm: the time ratio, its 95 % range and the saving, read from the arms tables of summary.md."""
    start, end = text.find("## Arms (per scene)"), text.find("## Time by part")
    if start < 0 or end <= start:
        raise StageFailed("summary.md has no arms section to read")
    out: Dict[str, Dict[str, Dict[str, float]]] = {}
    for part in re.split(r"^### ", text[start:end], flags=re.M)[1:]:
        scene, _, body = part.partition("\n")
        rows = {m.group(1): {"time_ratio": float(m.group(2)), "range_low": float(m.group(3)),
                             "range_high": float(m.group(4)), "saving_percent": float(m.group(5))}
                for m in ARM_ROW.finditer(body)}
        if len(rows) != 6:  # full blend and the five stop levels
            raise StageFailed(f"summary.md: {len(rows)} arm rows for {scene.strip()}, 6 expected")
        out[scene.strip()] = rows
    return out


def deciding_lines(text: str) -> List[str]:
    """The bullet lines of the summary's deciding section, as the record writes them (bold marks removed)."""
    start = text.find("## Deciding numbers")
    if start < 0:
        raise StageFailed("summary.md has no deciding section")
    end = text.find("\n## ", start + 1)
    block = text[start:end if end > 0 else len(text)]
    return [ln[2:].replace("**", "") for ln in block.splitlines() if ln.startswith("- **")]


def bytes_per_splat(level: int, sh_degree: int) -> int:
    """Bytes of one splat record for a compression level (0, 1, 2) and a harmonics degree (0, 1, 2); 0 when unknown."""
    if level > 2 or sh_degree > 2:
        return 0
    base = 44 if level == 0 else 24
    per_value = 4 if level == 0 else (2 if level == 1 else 1)
    values = 0 if sh_degree == 0 else (9 if sh_degree == 1 else 24)
    return base + per_value * values


def check_ksplat(path: Path) -> Dict[str, int]:
    """The header and section checks of the core's .ksplat reader (OpacityStop220.cpp, ParseHeader): version 0.1, a known
    compression level and harmonics degree, the section counts, the bucket fields, the section sizes adding up to the file
    size, and the splat counts adding up to the header's. Reads the headers and the partly filled bucket lengths only; no
    splat is decoded. Raises StageFailed with the reason."""
    size = path.stat().st_size
    with open(path, "rb") as f:
        head = f.read(KSPLAT_HEADER_BYTES)
        if len(head) < KSPLAT_HEADER_BYTES:
            raise StageFailed(f"not a .ksplat scene: shorter than the {KSPLAT_HEADER_BYTES}-byte header ({size} bytes)")
        version_major, version_minor = head[0], head[1]
        max_sections = struct.unpack_from("<I", head, 4)[0]
        section_count = struct.unpack_from("<I", head, 8)[0]
        splat_count = struct.unpack_from("<I", head, 16)[0]
        level = struct.unpack_from("<H", head, 20)[0]
        if version_major != 0 or version_minor != 1:
            raise StageFailed(f"not a .ksplat scene: version {version_major}.{version_minor}, expected 0.1")
        if level > 2:
            raise StageFailed(f"not a .ksplat scene: unknown compression level {level}")
        if section_count == 0 or section_count > max_sections or max_sections > 65536:
            raise StageFailed("not a .ksplat scene: bad section counts")
        headers_end = KSPLAT_HEADER_BYTES + KSPLAT_SECTION_HEADER_BYTES * max_sections
        if size < headers_end:
            raise StageFailed("not a .ksplat scene: shorter than its section headers")
        f.seek(KSPLAT_HEADER_BYTES)
        table = f.read(KSPLAT_SECTION_HEADER_BYTES * max_sections)
        offset = headers_end
        splat_sum = 0
        for s in range(section_count):
            h = KSPLAT_SECTION_HEADER_BYTES * s
            where = f"section {s}: "
            splat_c = struct.unpack_from("<I", table, h + 0)[0]
            max_splat = struct.unpack_from("<I", table, h + 4)[0]
            bucket_size = struct.unpack_from("<I", table, h + 8)[0]
            bucket_count = struct.unpack_from("<I", table, h + 12)[0]
            block_size = struct.unpack_from("<f", table, h + 16)[0]
            storage = struct.unpack_from("<H", table, h + 20)[0]
            full = struct.unpack_from("<I", table, h + 32)[0]
            partial = struct.unpack_from("<I", table, h + 36)[0]
            sh_degree = struct.unpack_from("<H", table, h + 40)[0]
            bps = bytes_per_splat(level, sh_degree)
            if bps == 0:
                raise StageFailed(f"not a .ksplat scene: {where}unknown harmonics degree")
            if splat_c > max_splat:
                raise StageFailed(f"not a .ksplat scene: {where}splat count above its max splat count")
            if level >= 1:
                if storage != 12:
                    raise StageFailed(f"not a .ksplat scene: {where}bucket storage is not 12 bytes")
                if bucket_size == 0 or not block_size > 0.0 or not math.isfinite(block_size):
                    raise StageFailed(f"not a .ksplat scene: {where}bad bucket size or block size")
            if full + partial > bucket_count:
                raise StageFailed(f"not a .ksplat scene: {where}full plus partly filled buckets exceed the bucket count")
            size_bytes = bps * max_splat + storage * bucket_count + 4 * partial
            if offset + size_bytes > size:
                raise StageFailed(f"not a .ksplat scene: {where}its data runs past the end of the file")
            partial_sum = 0
            if partial:
                f.seek(offset)
                partial_sum = sum(struct.unpack("<%dI" % partial, f.read(4 * partial)))
            if level >= 1 and full * bucket_size + partial_sum != splat_c:
                raise StageFailed(f"not a .ksplat scene: {where}bucket lengths do not add up to the splat count")
            splat_sum += splat_c
            offset += size_bytes
        if offset != size:
            raise StageFailed("not a .ksplat scene: section sizes do not add up to the file size")
        if splat_sum != splat_count:
            raise StageFailed("not a .ksplat scene: section splat counts do not add up to the header's count")
        if splat_count == 0:
            raise StageFailed("not a .ksplat scene: the scene holds no splats")
    return {"splats": splat_count, "sections": section_count, "compression_level": level}


def _scene(sess) -> None:
    """The scene file is a .ksplat the core's reader accepts; its sha256 (the runner's) says whether it is a recorded scene."""
    path = sess.mesh_src
    if not path.is_file():
        raise StageFailed(f"the splat scene file is missing: {path}")
    header = check_ksplat(path)
    cfg = read_json(CONFIG)
    name = scene_of(cfg, str(sess.info.get("mesh_sha256") or ""))
    sess.info["scene_match"] = name
    case = (f"recorded scene {name} of winner 220 (its recorded numbers apply)" if name else
            "your own scene (its sha256 is not one of the recorded scenes, so no recorded numbers apply)")
    text = (f"scene file present and a valid .ksplat: {path.name}, {path.stat().st_size} bytes, {header['splats']} splats, "
            f"{header['sections']} section(s), compression level {header['compression_level']}; {case}")
    sess.info["summary"] = [text]
    sess.log(text)


def _levels(sess) -> None:
    """Writes the stop levels as one JSON file; the recorded numbers of winner 220 only when the scene is a recorded one."""
    m = mesh_name_of(sess.mesh_src)
    cfg = read_json(CONFIG)
    recorded = sess.info.get("scene_match")
    numbers: Optional[Dict[str, Any]] = None
    lines: Optional[List[str]] = None
    if recorded:
        if not SUMMARY.is_file():
            raise StageFailed(f"the record is missing: {SUMMARY}")
        text = SUMMARY.read_text(encoding="utf-8")
        numbers, lines = recorded_numbers(text), deciding_lines(text)
    doc = {"idea": "220", "case": "recorded" if recorded else "own", "scene_file": sess.mesh_src.name,
           "scene_sha256": sess.info.get("mesh_sha256"), "recorded_scene": recorded, "gated_arm": cfg["gated_arm"],
           "stop_levels": stop_levels(cfg), "quality_level_db": cfg["quality"]["level_db"],
           "recorded": numbers, "deciding_lines": lines,
           "recorded_in": "winning_ideas/_output/220_opacity_stop_real_scenes/full/reports/summary.md" if recorded else None,
           "note": ("copied from the record for this recorded scene; this session measured nothing" if recorded else
                    "your own scene: no recorded numbers apply; this session measured nothing")}
    d = sess.stage_dir(f"01_levels/{m}")
    (d / "stop_levels.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    sess.info["summary"] = list(sess.info.get("summary", [])) + [
        f"five stop levels written; gated arm {cfg['gated_arm']} (a pixel stops at 97 % opaque)",
        "recorded numbers of winner 220 written" if recorded else "no recorded numbers written: your own scene"]
    sess.log("stop levels written" + (" and the recorded numbers" if recorded else ""))


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Two stages, both watched (their limits come from estimate.py's model for idea 220)."""
    return [Stage("scene", _scene, watch=True), Stage("levels", _levels, watch=True)]
