"""Idea 164 on the user's mesh: tiled light lists with a wide camera-pose table, for one mesh with idea 106's light set.

Winner 164 has no network. For a mesh it needs the scene of idea 106: 128 point lights placed in a ball around the mesh, camera views
on the far shells (the training views that set the table's ranges, the held-out views that are the camera path) and a per-view offset
of the light ball. The app fills the table itself when the session is opened (tiled164::FillTable, 186 432 cells, 32 s and 387 to
463 MB on the recorded nine meshes (43 s and 298 MB on the torus in a quick session), whatever their size: the table depends on the lights and the views, not on the triangles).
This session writes the scene inputs by idea 106's own functions (tiled_light_lists_core, imported read only: the same seeds, the
light radius shares, the cap rule), for the session's mesh:

    rig centre     the centre of the mesh's bounding box; unit radius 3 x half the diagonal (the rule of idea 149's adapter)
    region radius  the largest distance from the rig centre to a vertex (idea 106's mesh_extent)
    lights         128 (settings.lights), uniform in the region ball, radius 5 to 15 % of the region
    held-out views the far shells of 2, 4 and 8 unit radii, directions above y = 0.7 (idea 95's cap, as the recorded 108 = 36 x 3)
    training views 1024 (128 in a quick session) on the same shells below the cap, idea 106's split_views

The table's memory grows with the number of lights; the app refuses a table above 512 MB (the winner's limit). `--lights N` sets the
count (up to 140, about the most the limit holds); the estimate says what N costs.

Output: 01_scene/lights.csv, train_cameras.csv, train_offsets.csv, held_out_cameras.csv, held_out_offsets.csv, scene.json.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import REPO, SHARED, Stage, StageFailed, add_paths, mesh_name_of

SCRIPTS_106 = REPO / "playground" / "106_tiled_light_lists" / "scripts"
CONFIG_106 = REPO / "playground" / "106_tiled_light_lists" / "configs" / "tiled_light_lists.json"
HOST_SCALES = (2.0, 4.0, 8.0)
CAP_MIN_Y = 0.7
HELD_SEED = 20261641
MAX_LIGHTS = 140                # the most the 512 MB table limit holds at the largest recorded table (463 MB at 128 lights)
TABLE_MB_AT_128 = 463.0         # the largest of the nine recorded wide tables (387 to 463 MB); 298 MB measured on the torus, quick
OFFSET_SEEDS = {"train": 20261121, "held_out": 20261122}   # idea 106's run_flow
FULL = {"train_views": 1024, "held_dirs": 36}
QUICK = {"train_views": 128, "held_dirs": 12}


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    cfg = json.loads(CONFIG_106.read_text(encoding="utf-8"))
    s = {"quick": quick, "lights": 128, "light_offset_share": float(cfg["light_offset_share"]), "scene_seed": int(cfg["scene"]["seed"]),
         "light_radius_share": list(cfg["scene"]["light_radius_share"]), "host_scales": list(HOST_SCALES), "cap_min_y": CAP_MIN_Y,
         "fovy": 45.0, "base_session": None}
    s.update(QUICK if quick else FULL)
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    if getattr(args, "lights", None) is not None:
        n = int(args.lights)
        if not 1 <= n <= MAX_LIGHTS:
            raise StageFailed(f"164: lights must be 1 to {MAX_LIGHTS}: the table grows with the lights and the app refuses one above "
                              f"512 MB (about {TABLE_MB_AT_128:.0f} MB at 128); got {n}")
        s["lights"] = n


def expected_files(idea: str, sess) -> List[str]:
    return [f"01_scene/{n}" for n in ("lights.csv", "train_cameras.csv", "train_offsets.csv", "held_out_cameras.csv",
                                       "held_out_offsets.csv", "scene.json")]


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def scene_stage(sess) -> None:
        add_paths(SHARED, SCRIPTS_106)
        import tiled_light_lists_core as Q  # type: ignore
        from . import x149

        name = mesh_name_of(sess.mesh_src)
        verts = Q.obj_vertices(sess.mesh)
        rig = x149.rig_of(verts)
        centre, unit = rig["rig_centre"], float(rig["unit_radius"])
        radius = Q.mesh_extent(verts, centre)
        distances = [unit * k for k in s["host_scales"]]
        lights = Q.split_lights(Q.mesh_seed(s["scene_seed"], name), int(s["lights"]), centre, radius, tuple(s["light_radius_share"]))
        d = sess.stage_dir("01_scene")
        Q.write_lights(d / "lights.csv", lights)
        share = float(s["light_offset_share"])
        n_train = int(s["train_views"])
        cams = Q.split_views(Q.mesh_seed(Q.TRAIN_SEED, name), n_train, centre, distances)
        Q.write_cameras(d / "train_cameras.csv", cams)
        Q.write_offsets(d / "train_offsets.csv", Q.view_offsets(Q.mesh_seed(OFFSET_SEEDS["train"], name), n_train, radius, share))
        dirs = x149.held_directions(int(s["held_dirs"]), HELD_SEED)
        rows = []
        for u in dirs:
            for dist in distances:
                eye = np.asarray(centre) + u * dist
                rows.append([*eye, *centre, float(s["fovy"])])
        held = np.asarray(rows, np.float64)
        Q.write_cameras(d / "held_out_cameras.csv", held)
        Q.write_offsets(d / "held_out_offsets.csv", Q.view_offsets(Q.mesh_seed(OFFSET_SEEDS["held_out"], name), len(held), radius, share))
        mb = TABLE_MB_AT_128 * int(s["lights"]) / 128.0
        (d / "scene.json").write_text(json.dumps({
            "rig_centre": centre, "unit_radius": unit, "region_radius": radius, "lights": int(s["lights"]), "fovy": float(s["fovy"]),
            "distances": distances, "train_views": n_train, "held_out_views": int(len(held)),
            "table_estimate_mb": mb, "rule": "idea 106's tiled_light_lists_core (seeds, shares), imported read only"}, indent=1), encoding="utf-8")
        sess.info["summary"] = [
            f"164 on your mesh: {int(s['lights'])} point lights around it, {len(held)} held-out camera views as the path.",
            f"The app builds the pose table when you open the session: up to about {mb:.0f} MB and 30 to 45 s (the limit is 512 MB)."]
        sess.log(f"{len(lights)} lights, region radius {radius:.4g}, {n_train} training and {len(held)} held-out views, unit radius {unit:.4g}")

    return [Stage("scene", scene_stage)]
