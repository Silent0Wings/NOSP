"""Idea 220 on the user's splat scene: a presence check and the recorded numbers of the opacity stop. Trains nothing.

No training exists for idea 220: the stop level is a setting of the renderer (winner 220's gated arm stop_t03: a pixel stops
at 97 % opaque). This session renders nothing either. It has two stages:
    scene   checks that the splat scene file (the runner copies it into the session folder) is present, and says whether its
            sha256 is one of the four recorded scenes of winner 220 (configs/opacity_stop.json)
    levels  writes 01_levels/<m>/stop_levels.json: the five stop levels (their spec, the opacity each stops at, the record's
            role), the gated arm, the recorded numbers of winner 220 copied from its summary.md (time ratio, 95 % range and
            saving for every arm of every scene, and the deciding lines), and the quality level (35 dB)

Recorded numbers: winning_ideas/_output/220_opacity_stop_real_scenes/full/reports/summary.md (read only, parsed as written).
Caveats: the runner's own device check comes first and needs CUDA, as for every session. The scene file is copied into the
session folder by the runner (a copy of the whole scene file, a few hundred MB for the recorded scenes).
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence

from .common import WINNERS, Stage, StageFailed, mesh_name_of, read_json

IDEA_220 = WINNERS / "220_opacity_stop_real_scenes"
CONFIG = IDEA_220 / "configs" / "opacity_stop.json"
SUMMARY = WINNERS / "_output" / "220_opacity_stop_real_scenes" / "full" / "reports" / "summary.md"
ARM_ROW = re.compile(r"^\| (full_twin|stop_t\d+) \| [^|]*\| ([0-9.]+) \| ([0-9.]+) to ([0-9.]+) \| (-?[0-9.]+) % \|", re.M)


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    """No training: the settings say so and name the record the numbers come from."""
    return {"quick": bool(quick), "model": "none: no training (the stop level is a setting of the renderer)",
            "recorded_in": "winning_ideas/_output/220_opacity_stop_real_scenes/full/reports/summary.md",
            "base_idea": "", "seeds": []}


def expected_files(idea: str, sess) -> List[str]:
    """The file the app reads from this session."""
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


def _scene(sess) -> None:
    """The scene file is present; its sha256 (the runner's) is compared with the recorded scenes."""
    path = sess.mesh_src
    if not path.is_file():
        raise StageFailed(f"the splat scene file is missing: {path}")
    cfg = read_json(CONFIG)
    name = scene_of(cfg, str(sess.info.get("mesh_sha256") or ""))
    sess.info["scene_match"] = name
    text = (f"scene file present: {path.name}, {path.stat().st_size} bytes; "
            + (f"it is the recorded scene {name} of winner 220" if name else
               "its sha256 is not one of the recorded scenes, so the recorded numbers are the record's, not this scene's"))
    sess.info["summary"] = [text]
    sess.log(text)


def _levels(sess) -> None:
    """Writes the stop levels and the recorded numbers of winner 220 as one JSON file."""
    if not SUMMARY.is_file():
        raise StageFailed(f"the record is missing: {SUMMARY}")
    m = mesh_name_of(sess.mesh_src)
    cfg = read_json(CONFIG)
    text = SUMMARY.read_text(encoding="utf-8")
    doc = {"idea": "220", "scene_file": sess.mesh_src.name, "scene_sha256": sess.info.get("mesh_sha256"),
           "recorded_scene": sess.info.get("scene_match"), "gated_arm": cfg["gated_arm"],
           "stop_levels": stop_levels(cfg), "quality_level_db": cfg["quality"]["level_db"],
           "recorded": recorded_numbers(text), "deciding_lines": deciding_lines(text),
           "recorded_in": "winning_ideas/_output/220_opacity_stop_real_scenes/full/reports/summary.md",
           "note": "copied from the record; this session measured nothing"}
    d = sess.stage_dir(f"01_levels/{m}")
    (d / "stop_levels.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    sess.info["summary"] = list(sess.info.get("summary", [])) + [
        f"five stop levels written; gated arm {cfg['gated_arm']} (a pixel stops at 97 % opaque)"]
    sess.log("stop levels and the recorded numbers written")


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Two stages, both watched (their limits come from estimate.py's model for idea 220)."""
    return [Stage("scene", _scene, watch=True), Stage("levels", _levels, watch=True)]
