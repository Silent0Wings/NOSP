"""Idea 169 on the user's mesh: the sun shadow table of one mesh, filled on the GPU, in a one-mesh scene.

Winner 169 stores, per mesh, 256 sun-direction cells (a 16 x 16 octahedral map) x the mesh's groups: a byte says whether the group
can cast into the sun map when the sun is in that cell. The recorded tables are filled by the winner's C++ tool
(winning_ideas/169.../ tool, built in build-variants/x169, GPU depth renders, run here exactly as the winner's run_flow does):

    fill_table      --sub 6 --margin 1: 6 x 6 sub-directions per cell and one margin cell; the texel of the sun map is the finest of the
                    three scenes' (S10, S40, S160 of the session), as in the recorded fill
    fill_selfcheck  200 random sun directions (20 in a quick session): the groups the table wrongly drops are reported, not a gate

The fill is the same for quick and full sessions (its settings are the winner's); a quick session only checks fewer directions.

Output: 03_tables/mesh.sun.bin (X169SUN1) and 03_tables/mesh.sun.bin.sha256 (what the app checks the table against), the one-mesh
scene under scene/ (ideas/scene.py), 04_check/fill_check.txt.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import scene as sc
from .common import REPO, Stage, StageFailed, mesh_name_of, require_binary, sha256_of

TOOL_DIR = REPO / "build-variants" / "x169" / "bin"
TOOL = "nosp_x169_scene_shadow_tables.exe"
CONFIG = REPO / "winning_ideas" / "169_scene_shadow_tables" / "configs" / "scene_shadow_tables.json"
TABLE = "03_tables/mesh.sun.bin"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    return {"quick": quick, "max_group": 64, "sub": int(cfg["table_fill"]["sub"]), "margin": int(cfg["table_fill"]["margin"]),
            "check_directions": 20 if quick else int(cfg["fill_check"]["directions"]), "check_seed": int(cfg["fill_check"]["seed"]),
            "scene_sizes": list(sc.SIZES), "scene": "one mesh, idea 166's grid", "base_session": None}


def expected_files(idea: str, sess) -> List[str]:
    return [TABLE, TABLE + ".sha256", "04_check/fill_check.txt"] + sc.scene_files()


def stages(idea: str, s: Dict[str, Any], state: Optional[Dict[str, Any]] = None) -> List[Stage]:
    """scene, fill, check. `state` (optional) is the dict the stages share: 175 passes its own to hand the check stage the
    FILL_DONE line of a 169 table it copied instead of filling."""
    state = {} if state is None else state

    def scene_stage(sess) -> None:
        L, _ = sc.modules()
        centre, unit = sc.bbox_rig(L.read_obj_vertices(sess.mesh))
        state["rig"] = (centre, unit)
        report = sc.write_scene(sess, centre, unit)
        sess.log("scene: " + ", ".join(k + " " + str(v["objects"]) + " objects" for k, v in report.items()))
        state["report"] = report

    def tool_files(sess) -> List[Path]:
        centre, unit = state["rig"] if "rig" in state else (None, None)
        if centre is None:
            m = json.loads((sess.out / "scene" / "scene_manifest.json").read_text(encoding="utf-8"))["pool"][sc.POOL_NAME]
            centre, unit = m["rig_centre"], m["unit_radius"]
        scenes = sc.tool_scene_texts(sess)
        d = sess.stage_dir("scene/tool")
        mesh = str(sess.mesh).replace("\\", "/")
        table = str(sess.out / TABLE).replace("\\", "/")
        (d / "meshes.txt").write_text(f"0 {mesh} {int(s['max_group'])} " + " ".join(f"{v:.9g}" for v in centre) +
                                      f" {unit:.9g} {table}\n", encoding="utf-8")
        return scenes

    def fill(sess) -> None:
        exe = require_binary(TOOL, TOOL_DIR)
        scenes = tool_files(sess)
        sess.stage_dir("03_tables")
        out = sess.run([exe, "--mode", "fill_table", "--meshes", sess.out / "scene" / "tool" / "meshes.txt", "--mesh", 0, "--scenes",
                        ",".join(str(p).replace("\\", "/") for p in scenes), "--sub", s["sub"], "--margin", s["margin"],
                        "--out", sess.out / TABLE])
        done = [ln for ln in out.splitlines() if "FILL_DONE" in ln]
        if not done or not (sess.out / TABLE).is_file():
            raise StageFailed("the sun-table fill wrote no table")
        (sess.out / (TABLE + ".sha256")).write_text(sha256_of(sess.out / TABLE) + "\n", encoding="ascii")
        state["fill"] = done[-1].split("FILL_DONE", 1)[1].strip()
        sess.log("fill: " + state["fill"])

    def check(sess) -> None:
        exe = require_binary(TOOL, TOOL_DIR)
        scenes = tool_files(sess)
        out = sess.run([exe, "--mode", "fill_selfcheck", "--meshes", sess.out / "scene" / "tool" / "meshes.txt", "--mesh", 0,
                        "--scenes", ",".join(str(p).replace("\\", "/") for p in scenes), "--table", sess.out / TABLE,
                        "--directions", s["check_directions"], "--seed", s["check_seed"]])
        lines = [ln for ln in out.splitlines() if "FILL_CHECK" in ln]
        if len(lines) != 1:
            raise StageFailed(f"expected one FILL_CHECK line, found {len(lines)}")
        d = sess.stage_dir("04_check")
        (d / "fill_check.txt").write_text(lines[0] + "\n", encoding="utf-8")
        sc.drop_tool_scene_texts(sess)
        kept = ""
        if "kept_share_pct" in state.get("fill", ""):
            kept = [t for t in state["fill"].split() if t.startswith("kept_share_pct=")][0].split("=")[1]
        prior = [x for x in sess.info.get("summary", []) if x]
        sess.info["summary"] = prior + [
            f"169 on your mesh: a sun table of 256 sun cells x the mesh's groups" + (f" (a cell keeps {kept} % of the groups on average)" if kept else "") + ", filled on the GPU.",
            "FILL_CHECK on " + str(s["check_directions"]) + " random suns: " + lines[0].split("FILL_CHECK", 1)[1].strip()[:140],
            sc.summary_line(idea, state.get("report", {})) if state.get("report") and not prior else ""]
        sess.info["summary"] = [x for x in sess.info["summary"] if x]
        sess.log(lines[0])

    return [Stage("scene", scene_stage), Stage("fill", fill), Stage("check", check)]
