"""Ideas 146 and 162 on the user's mesh: shadow casters from a table over light poses, found from measured labels.

Both winners build the same table (162 reads 146's training labels and only swaps the flat baseline for a tuned one), so a 162
session is a copy of a 146 session of the same mesh (or the same stages run under the 162 name when there is none).

The recorded run reads idea 109's groups and light poses of nine merged meshes. For one mesh the adapter derives them with the
same rule and the same tools:

    02_groups/groups_*       idea 109's tool, --mode groups (idea 79's BuildGroups, at most 64 triangles per group); the rig centre is
                             the middle of the mesh's bounding box (idea 95's rig centre is exactly that), R the largest vertex
                             distance from it
    03_poses/*.csv           idea 109's split_light_poses (read-only import): the golden-spiral directions on two shells (1.25 R,
                             1.75 R); held out: the winner's 64 directions, seed 20261114; training: the winner's seed 4242 (the
                             seed the app opens), 4096 directions per shell (256 in a quick session)
    04_labels/*_visible.bin  idea 146's tool, --mode labels (GPU: a depth prepass, one samples-passed query per group): which
                             groups own a shadow texel, per light pose
    05_table/table_seed4242.bin   the table: per cell (2 shell bins x 16 x 16 direction bins; 4 x 4 in a quick session) the union of
                             the groups visible from the training poses in it (shadow_table_core.build_table), in the layout
                             Feature146CasterTable reads (X146TBL1)
    05_table/table.json      the held-out answer: hit rate, kept share against the light frustum, the groups the table drops
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import x149
from .common import (REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, base_settings_of, copy_base_files, find_base,
                     read_json, require_binary)

FOLDERS = {"146": "146_shadow_caster_table_frustum", "162": "162_shadow_caster_table_tuned_baseline"}
CONFIG = WINNERS / FOLDERS["146"] / "configs" / "shadow_table.json"
SCRIPTS = WINNERS / FOLDERS["146"] / "scripts"
Q109_SCRIPTS = REPO / "playground" / "109_shadow_caster_culling" / "scripts"
TOOLS = {"146": REPO / "build-variants" / "x146" / "bin", "162": REPO / "build-variants" / "x162" / "bin",
         "109": REPO / "build-variants" / "x109" / "bin"}
SEED = 4242      # the training seed the app opens (table_seed4242.bin); one of the winner's three
MAX_GROUP = 64   # idea 95's max_group
LIGHT_COLUMNS = ["pose", "split", "shell", "direction_id", "x", "y", "z"]
BASE_IDEA = "146"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    cfg = read_json(CONFIG)
    lp, tab = cfg["light_poses"], cfg["table"]
    s: Dict[str, Any] = {"quick": quick, "shells": list(lp["shells"]), "fovy": lp["fovy"], "map_size": lp["map_size"],
                         "near_factor": lp["near_factor"], "far_factor": lp["far_factor"], "heldout_seed": lp["heldout_seed"],
                         "directions_heldout": lp["directions_heldout"], "max_group": MAX_GROUP,
                         "shell_edges": list(tab["shell_edges"]), "min_poses_per_cell": tab["min_poses_per_cell"],
                         "directions_train": lp["quick_directions_train"] if quick else lp["directions_train"],
                         "dir_bins": tab["quick_dir_bins"] if quick else tab["dir_bins"]}
    s["seeds"] = [SEED]  # no network and no random start: the seed draws the training light poses
    s["base_session"] = None
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    """162 reuses a finished 146 session of the same mesh (same table, same labels); 146 has nothing to configure."""
    if idea != "162":
        return
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        s.update(base_settings_of(base))
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)


def expected_files(idea: str, sess) -> List[str]:
    return ["02_groups/groups_group_of.bin", "02_groups/groups_boxes.bin", "02_groups/groups_radius.txt",
            "03_poses/heldout_lights.csv", "03_poses/train_lights.csv", "04_labels/heldout_visible.bin",
            "04_labels/train_visible.bin", f"05_table/table_seed{SEED}.bin", "05_table/table.json"]


def _modules():
    add_paths(SHARED, SCRIPTS, Q109_SCRIPTS)
    import shadow_caster_culling_core as Q109  # type: ignore
    import shadow_table_core as T  # type: ignore

    return Q109, T


def _write_lights(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LIGHT_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in LIGHT_COLUMNS})


def _read_lights(path: Path) -> np.ndarray:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return np.asarray([[float(r["x"]), float(r["y"]), float(r["z"])] for r in rows], np.float64).reshape(-1, 3)


def _mask(path: Path, rows: int, groups: int) -> np.ndarray:
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise StageFailed(f"{path.name} has {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    if idea == "162" and s.get("base_session"):
        def reuse(sess) -> None:
            copy_base_files(sess, Path(s["_base_path"]))

        return [Stage("reuse", reuse)]

    tool = TOOLS["146"] / "nosp_x146_shadow_table.exe"

    def rig_of(sess) -> List[float]:
        return x149.rig_of(x149.read_vertices(sess.mesh))["rig_centre"]

    def radius_of(sess) -> float:
        return float((sess.out / "02_groups" / "groups_radius.txt").read_text(encoding="utf-8").strip())

    def pass_args(sess, T, lights: Path, rig: Sequence[float], radius: float) -> List[Any]:
        return ["--mesh", sess.mesh, "--group-of", sess.out / "02_groups" / "groups_group_of.bin", "--lights", lights,
                "--rig", ",".join(T.text9(v) for v in rig), "--fovy", s["fovy"], "--map", s["map_size"],
                "--near", T.text9(s["near_factor"] * radius), "--far", T.text9(s["far_factor"] * radius)]

    def groups(sess) -> None:
        Q109, T = _modules()
        d = sess.stage_dir("02_groups")
        rig = rig_of(sess)
        sess.run([require_binary("nosp_x109_shadow_caster_culling.exe", TOOLS["109"]), "--mode", "groups", "--mesh", sess.mesh,
                  "--max-group", s["max_group"], "--rig", ",".join(T.text9(v) for v in rig), "--out", d / "groups"])
        group_of = np.fromfile(d / "groups_group_of.bin", np.int32)
        if group_of.size != sess.info["triangles"]:
            raise StageFailed(f"the group map has {group_of.size} entries for {sess.info['triangles']} triangles")
        if not radius_of(sess) > 0.0:
            raise StageFailed("the mesh's bounding radius is not positive")
        sess.log(f"{int(group_of.max()) + 1} groups, bounding radius {radius_of(sess):.4f}")

    def poses(sess) -> None:
        Q109, T = _modules()
        d = sess.stage_dir("03_poses")
        rig, radius = rig_of(sess), radius_of(sess)
        for name, seed, directions in (("heldout", s["heldout_seed"], s["directions_heldout"]),
                                       ("train", s["seeds"][0], s["directions_train"])):
            rows = Q109.split_light_poses(rig, radius, s["shells"], int(directions), int(seed), name)
            _write_lights(d / f"{name}_lights.csv", rows)
            sess.log(f"{name}: {len(rows)} light poses ({directions} directions x {len(s['shells'])} shells, seed {seed})")

    def labels(sess) -> None:
        Q109, T = _modules()
        d = sess.stage_dir("04_labels")
        rig, radius = rig_of(sess), radius_of(sess)
        n_groups = int(np.fromfile(sess.out / "02_groups" / "groups_group_of.bin", np.int32).max()) + 1
        exe = require_binary(tool.name, tool.parent)
        for i, name in enumerate(("heldout", "train")):
            lights = sess.out / "03_poses" / f"{name}_lights.csv"
            count = len(_read_lights(lights))
            sess.check_cancel()
            sess.run([exe, "--mode", "labels", *pass_args(sess, T, lights, rig, radius), "--out", d / name])
            produced = d / f"{name}_visible.bin"
            if not produced.is_file() or produced.stat().st_size != count * n_groups:
                raise StageFailed(f"{produced.name} is missing or is not {count} poses x {n_groups} groups")
            sess.set_fraction((i + 1) / 2)

    def table(sess) -> None:
        Q109, T = _modules()
        d = sess.stage_dir("05_table")
        rig, radius = rig_of(sess), radius_of(sess)
        n_groups = int(np.fromfile(sess.out / "02_groups" / "groups_group_of.bin", np.int32).max()) + 1
        edges, dir_bins = [float(v) for v in s["shell_edges"]], int(s["dir_bins"])
        n_cells = T.cell_count(edges, dir_bins)
        exe = require_binary(tool.name, tool.parent)

        def cells_of(name: str) -> np.ndarray:
            lights = sess.out / "03_poses" / f"{name}_lights.csv"
            out = d / f"{name}_cells.bin"
            sess.run([exe, "--mode", "cells", "--lights", lights, "--rig", ",".join(T.text9(v) for v in rig), "--radius",
                      T.text9(radius), "--dir-bins", dir_bins, "--shell-edges", ",".join(T.text9(v) for v in edges), "--out", out])
            cells = np.fromfile(out, np.int32)
            xyz = _read_lights(lights)
            if cells.size != len(xyz):
                raise StageFailed(f"{out.name} holds {cells.size} cells for {len(xyz)} poses")
            mirror = T.cell_of(xyz, [T.f32_of_text(v) for v in rig], T.f32_of_text(radius), edges, dir_bins)
            if np.mean(mirror != cells) > 0.001:
                raise StageFailed(f"the numpy cell rule differs from the tool's on {int(np.count_nonzero(mirror != cells))} poses")
            return cells

        held_cells, train_cells = cells_of("heldout"), cells_of("train")
        held_n, train_n = len(held_cells), len(train_cells)
        visible_train = _mask(sess.out / "04_labels" / "train_visible.bin", train_n, n_groups)
        visible_held = _mask(sess.out / "04_labels" / "heldout_visible.bin", held_n, n_groups)
        poses_in, offsets, indices = T.build_table(visible_train, train_cells, n_cells, int(s["min_poses_per_cell"]))
        path = d / f"table_seed{SEED}.bin"
        T.write_table(path, n_groups, dir_bins, rig, radius, edges, poses_in, offsets, indices)
        back = T.read_table(path)
        if back["groups"] != n_groups or not np.array_equal(back["indices"], indices):
            raise StageFailed("the table file does not read back as written")
        # the held-out answer: the cell's groups AND the light frustum (idea 109's numpy mask, the winner's frustum rule)
        boxes = np.fromfile(sess.out / "02_groups" / "groups_boxes.bin", np.float32).reshape(-1, 6).astype(np.float64)
        near, far = s["near_factor"] * radius, s["far_factor"] * radius
        frustum = Q109.frustum_keep_mask(_read_lights(sess.out / "03_poses" / "heldout_lights.csv"), rig, float(s["fovy"]),
                                         near, far, boxes[:, :3], boxes[:, 3:]).astype(bool)
        answer, hit = T.table_rows(n_groups, poses_in, offsets, indices, held_cells)
        kept = T.final_keep(answer, frustum)
        filled = poses_in > 0
        report = {"groups": n_groups, "cells": int(n_cells), "filled_cells": int(np.count_nonzero(filled)),
                  "train_poses": int(train_n), "heldout_poses": int(held_n), "hit_rate_heldout": T.hit_rate(hit),
                  "kept_share_heldout": float(kept.mean()), "frustum_kept_share_heldout": float(frustum.mean()),
                  "oracle_kept_share_heldout": float(visible_held.mean()), "hole_share_heldout": T.hidden_share(kept, visible_held),
                  "table_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "seed": SEED,
                  "undecided": T.table_reasons(kept, frustum, hit), "dir_bins": dir_bins, "shell_edges": edges}
        (d / "table.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        line = (f"{idea}: {report['filled_cells']} of {n_cells} table cells filled; on {held_n} held-out light poses the table "
                f"keeps {100 * report['kept_share_heldout']:.1f} % of the {n_groups} groups (the light frustum alone "
                f"{100 * report['frustum_kept_share_heldout']:.1f} %, the exact visible set {100 * report['oracle_kept_share_heldout']:.1f} %), "
                f"hit rate {100 * report['hit_rate_heldout']:.0f} %, {100 * report['hole_share_heldout']:.2f} % of the visible groups dropped")
        sess.info["summary"] = [line, "The table is a lookup on the CPU; the GPU draws only the groups it lists."]
        sess.log(line)

    return [Stage("groups", groups), Stage("poses", poses), Stage("labels", labels), Stage("table", table)]
