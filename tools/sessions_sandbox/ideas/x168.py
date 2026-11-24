"""Ideas 168 and 174 on the user's mesh: winner 168's stored per-mesh table in a one-mesh scene (174 adds the GPU bin pass).

168 draws, per object, only the groups its mesh's stored table lists for the key of the camera's direction and distance in the
object's own frame. The table is idea 132's (288 keys x the mesh's groups), which idea 145's chain already makes for one mesh
(keep/drop network on the GPU, then the bucket table, in the same T168 file): a 168 session is a 145 session plus the scene. With a
finished 145 session on the same mesh its files are copied; else 145's stages run first inside this session (same code, settings).
174 is 168's table plus a GPU compute pass that decides the normal bins of every kept object: the bins are built by the app at load
(src/features/GpuBins174.cpp) from the mesh's groups, so a 174 session stores the same table and records that.

Output: everything of a 145 session (05_table/<mesh>/table_seed1337.tbl is the table) plus
    scene/meshes_168.txt              idea 168's mesh table, one line: index, mesh.obj, max group, rig centre, unit, the table file
    scene/S10|S40|S160.scene.txt, paths, scene_manifest.json   the one-mesh scene (ideas/scene.py)
    06_bins/bins.json                 174 only
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import scene as sc
from . import x145
from .common import Stage, StageFailed, copy_base_files, find_base, base_settings_of, mesh_name_of

BASE_IDEA = "145"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x145.settings("145", quick, seeds)
    s.update({"base_idea": BASE_IDEA, "base_session": None, "scene_sizes": list(sc.SIZES), "scene": "one mesh, idea 166's grid"})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        keep = {k: s[k] for k in ("scene_sizes", "scene")}
        s.update(base_settings_of(base))
        s.update(keep)
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)


def expected_files(idea: str, sess) -> List[str]:
    files = x145.expected_files("145", sess) + ["scene/meshes_168.txt"] + sc.scene_files()
    return files + (["06_bins/bins.json"] if idea == "174" else [])


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def scene_stage(sess) -> None:
        m = mesh_name_of(sess.mesh_src)
        centre, unit = sc.read_rig(sess)
        report = sc.write_scene(sess, centre, unit)
        table = f"05_table/{m}/table_seed{x145.SEED}.tbl"
        if not (sess.out / table).is_file():
            raise StageFailed(f"the 145 table {table} is missing")
        d = sess.stage_dir("scene")
        line = f"0 mesh.obj {int(s['max_group'])} " + " ".join(f"{v:.9g}" for v in centre) + f" {unit:.9g} {table}"
        (d / "meshes_168.txt").write_text("# idea 168 mesh table of a session: index path max_group rig_x rig_y rig_z unit table\n"
                                          + line + "\n", encoding="utf-8")
        meta = json.loads((sess.out / "05_table" / m / "table.json").read_text(encoding="utf-8"))
        hint = (f"table of {x145.KEYS} buckets" + (f", {meta['filled_from_training']} filled from training" if "filled_from_training" in meta else ""))
        sess.info["summary"] = [f"{idea} on your mesh: {hint}; each object looks up the row of its camera key (direction and distance in its own frame).",
                                sc.summary_line(idea, report)]
        if idea == "174":
            b = sess.stage_dir("06_bins")
            (b / "bins.json").write_text(json.dumps({
                "note": "the normal bins are built by the app at load from the mesh's groups (GpuBins174.cpp); the GPU compute pass "
                        "decides them per kept object each frame: no trained data, nothing to store",
                "table": table}, indent=1), encoding="utf-8")
            sess.info["summary"].append("174 adds a GPU pass that decides the normal bins of every kept object (built by the app at load).")
        sess.log("scene: " + ", ".join(k + " " + str(v["objects"]) + " objects" for k, v in report.items()) + "; table " + table)

    own = [Stage("scene", scene_stage)]
    if s.get("base_session"):
        def reuse(sess) -> None:
            copy_base_files(sess, Path(s["_base_path"]))

        return [Stage("reuse", reuse)] + own
    return x145.chain(s) + own
