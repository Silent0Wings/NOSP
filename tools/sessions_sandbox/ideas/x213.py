"""Idea 213 on your meshes: a mixed scene of copies of several meshes, each one trained with idea 212 (the app's feature 213).

No training and no GPU work happen here. The meshes are the finished idea 212 sessions of the user (one session per mesh name).
Two stages:
    collect  the finished ("done", not quick) idea 212 sessions in the sessions root, the newest per mesh name: at least two
             (fewer stops the session with "train at least two meshes with idea 212 first") and at most nine (the newest nine).
             Writes 01_collect/meshes.json: per mesh its name, its session folder (absolute), and the relative names of the
             mesh, network and manifest files inside that folder, with their sha256.
    scene    a mixed scene of 160 copies and one of 640 copies over those meshes: idea 166's layout rule (the harness's
             scene_layout.build_layout, imported read only, same seeds and limits) with a pool of the collected meshes, so the
             meshes take turns (balanced to within one copy). One camera path each (idea 166's camera_paths, the same limits).
             Writes 02_scenes/.

The --mesh argument the runner requires is ignored: the meshes come from the idea 212 sessions. The summary says so.

Layout the app opens (dataroot::ResolveIdeaPath("213", <name>) reads these):
    01_collect/meshes.json
    02_scenes/S160.scene.txt, 02_scenes/S160.mix_1.path.txt, 02_scenes/S640.scene.txt, 02_scenes/S640.mix_1.path.txt
    02_scenes/scene_manifest.json      idea 166's manifest shape: pool[<mesh name>] = sha256, triangles, rig_centre, unit_radius,
                                       radius, network_sha256; scenes = counts
The scene text: "mesh K <name>.obj  # sha256 H" (K in the collect order) and one "obj K <16 transform values> <6 box values>" line
per copy. The mesh files themselves stay in their 212 session folders; the app reads them through meshes.json.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import scene as sc
from .common import REPO, Stage, StageFailed, sha256_of

IDEA = "213"
BASE_IDEA = "212"
SIZES = ("S160", "S640")
MIN_MESHES, MAX_MESHES = 2, 9
CONFIG200 = REPO / "playground" / "200_many_copies_shared_onion" / "configs" / "many_copies.json"
COLLECT = "01_collect/meshes.json"
SCENES = "02_scenes"
MANIFEST = f"{SCENES}/scene_manifest.json"
NAME_OK = re.compile(r"[A-Za-z0-9_-]+")


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    """No training: the settings say so and name the base idea whose sessions make the meshes."""
    return {"quick": bool(quick), "model": "none: no training and no GPU work (the meshes are the idea 212 sessions')",
            "base_idea": BASE_IDEA, "base_session": None, "seeds": [], "sizes": list(SIZES),
            "meshes": f"the newest done idea 212 session per mesh name, {MIN_MESHES} to {MAX_MESHES} meshes"}


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    """The runner's hook: keeps the sessions root in the settings, where the collect stage reads it."""
    s["sessions_dir"] = str(sessions_dir)


def expected_files(idea: str, sess) -> List[str]:
    """The files the app reads from this session."""
    return [COLLECT] + [f"{SCENES}/{z}.{k}" for z in SIZES for k in ("scene.txt", "mix_1.path.txt")] + [MANIFEST]


def _register_s640(L) -> None:
    """Idea 200 registers S640 in idea 166's size table; the same entry here (read from its config, never copied)."""
    cfg = json.loads(CONFIG200.read_text(encoding="utf-8"))
    for name, dims in cfg["layout_sizes"].items():
        L.SIZES.setdefault(name, (int(dims[0]), int(dims[1]), int(dims[2])))


def _done_212_sessions(root: Path, own: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Every finished, not quick idea 212 session of the root (not this one), newest first; and the reasons of the skipped ones."""
    found: List[Dict[str, Any]] = []
    skipped: List[str] = []
    entries = sorted(root.glob("*/session.json")) if root.is_dir() else []
    for sj in entries:
        folder = sj.parent
        if folder.resolve() == own:
            continue
        try:
            d = json.loads(sj.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("idea") != BASE_IDEA or d.get("status") != "done" or d.get("settings", {}).get("quick"):
            continue
        name = str(d.get("mesh_name") or "")
        if not NAME_OK.fullmatch(name):
            skipped.append(f"{folder.name}: its mesh name {name!r} is not a plain name")
            continue
        rels = {"mesh": "mesh.obj", "network": f"05_export/{name}/seed1337_all.x149net", "manifest": "scene/scene_manifest.json"}
        missing = [rel for rel in rels.values() if not (folder / rel).is_file()]
        if missing:
            skipped.append(f"{folder.name}: files missing ({', '.join(missing)})")
            continue
        found.append({"name": name, "folder": folder, "started": str(d.get("started") or ""), "rels": rels,
                      "mesh_sha256": str(d.get("mesh_sha256") or "")})
    found.sort(key=lambda x: (x["started"], x["folder"].name), reverse=True)
    return found, skipped


def _collect(sess) -> None:
    """Finds the newest done idea 212 session per mesh name and writes 01_collect/meshes.json."""
    root = Path(sess.settings.get("sessions_dir") or sess.out.parent)
    found, skipped = _done_212_sessions(root, sess.out.resolve())
    newest: Dict[str, Dict[str, Any]] = {}
    for item in found:  # newest first: the first one per name is kept
        newest.setdefault(item["name"], item)
    chosen = list(newest.values())[:MAX_MESHES]
    if len(chosen) < MIN_MESHES:
        raise StageFailed(f"train at least two meshes with idea 212 first (found {len(chosen)} finished mesh"
                          f"{'' if len(chosen) == 1 else 'es'} in {root})")
    meshes: List[Dict[str, Any]] = []
    for item in sorted(chosen, key=lambda x: x["name"]):
        mesh_sha = sha256_of(item["folder"] / item["rels"]["mesh"])
        if item["mesh_sha256"] and mesh_sha != item["mesh_sha256"]:
            skipped.append(f"{item['folder'].name}: its mesh changed after training")
            continue
        entry: Dict[str, Any] = {"name": item["name"], "session": str(item["folder"]), "mesh": item["rels"]["mesh"],
                                 "mesh_sha256": mesh_sha}
        for key in ("network", "manifest"):
            rel = item["rels"][key]
            entry[key] = rel
            entry[f"{key}_sha256"] = sha256_of(item["folder"] / rel)
        meshes.append(entry)
    if len(meshes) < MIN_MESHES:
        raise StageFailed(f"train at least two meshes with idea 212 first ({len(meshes)} usable after the checks)")
    doc = {"idea": IDEA, "base_idea": BASE_IDEA, "sessions_root": str(root), "meshes": meshes, "skipped": skipped,
           "rule": "the newest done, not quick idea 212 session per mesh name, at most nine"}
    (sess.stage_dir("01_collect") / "meshes.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    names = ", ".join(m["name"] for m in meshes)
    sess.info["summary"] = [f"Collected {len(meshes)} meshes trained with idea 212: {names}."]
    sess.log(f"collected {len(meshes)} meshes: {names}; skipped {len(skipped)}")


def _pool_entry(L, m: Dict[str, Any]) -> Dict[str, Any]:
    """One mesh's pool entry for the layout: the 212 manifest's numbers and the box of the mesh file."""
    folder = Path(m["session"])
    pool_one = json.loads((folder / m["manifest"]).read_text(encoding="utf-8"))["pool"]["mesh"]
    verts = L.read_obj_vertices(folder / m["mesh"])
    return {"path": f"{m['name']}.obj", "sha256": m["mesh_sha256"], "triangles": int(pool_one["triangles"]),
            "rig_centre": [float(v) for v in pool_one["rig_centre"]], "unit_radius": float(pool_one["unit_radius"]),
            "radius": float(pool_one["radius"]), "box_min": verts.min(axis=0).tolist(), "box_max": verts.max(axis=0).tolist()}


def _scene(sess) -> None:
    """The mixed scenes of 160 and 640 copies and their camera paths, over the collected meshes."""
    doc = json.loads((sess.out / COLLECT).read_text(encoding="utf-8"))
    meshes = doc["meshes"]
    names = [m["name"] for m in meshes]
    L, C = sc.modules()
    _register_s640(L)
    pool = {m["name"]: _pool_entry(L, m) for m in meshes}
    index = {n: k for k, n in enumerate(names)}
    d = sess.stage_dir(SCENES)
    saved_pool = L.POOL
    L.POOL = names  # build_layout reads the pool's names at call time: the collected meshes take turns over the cells
    report: Dict[str, Any] = {}
    try:
        for size in SIZES:
            sess.check_cancel()
            layout = L.finish_layout(L.build_layout(size, pool))
            problems = L.check_layout(layout)
            if problems:
                raise StageFailed(f"{size}: the mixed layout breaks a limit of idea 166: {problems[:3]}")
            paths = C.build_paths(layout)
            problems = C.check_paths(paths, layout)
            if problems:
                raise StageFailed(f"{size}: a camera path breaks a limit of idea 166: {problems[:3]}")
            # The harness builds nine camera paths per size; the session keeps the one named mix_1, as a 212 session does.
            chosen = [p for p in paths["paths"] if p.get("name") == "mix_1"]
            if len(chosen) != 1:
                names_found = [str(p.get("name")) for p in paths["paths"]]
                raise StageFailed(f"{size}: no camera path named mix_1 among {names_found}")
            lines = [f"# mixed scene {size} of a 213 session ({len(names)} meshes, idea 166's layout rule, meshes in turn): "
                     f"layout sha256 {layout['sha256']}, {layout['objects_n']} objects, {layout['triangles_total']} triangles"]
            lines += [f"mesh {k} {m['name']}.obj  # sha256 {m['mesh_sha256']}" for k, m in enumerate(meshes)]
            for o in layout["objects"]:
                flat = " ".join(f"{float(o['transform'][r][c]):.9g}" for r in range(4) for c in range(4))
                box = " ".join(f"{v:.9g}" for v in (*o["box_world"]["min"], *o["box_world"]["max"]))
                lines.append(f"obj {index[o['mesh']]} {flat} {box}")
            (d / f"{size}.scene.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
            for p in chosen:
                rows = [" ".join(f"{v:.6f}" for v in row) for row in p["frames"]]
                (d / f"{size}.mix_1.path.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
            report[size] = {"objects": int(layout["objects_n"]), "triangles": int(layout["triangles_total"]),
                            "paths": 1, "redraws": int(layout["redraws_total"]),
                            "geometry_counts": layout["geometry_counts"]}
    finally:
        L.POOL = saved_pool
    manifest = {"pool": {n: {**{k: pool[n][k] for k in ("sha256", "triangles", "rig_centre", "unit_radius", "radius")},
                             "network_sha256": meshes[index[n]]["network_sha256"]} for n in names},
                "meshes": names, "scenes": report,
                "rule": "idea 166 scene_layout.build_layout and camera_paths.build_paths with a pool of the collected meshes"}
    (d / "scene_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    counts = ", ".join(f"{s} {v['objects']} copies" for s, v in report.items())
    sess.info["summary"] = [
        f"213 on your meshes: {len(names)} meshes trained with idea 212 ({', '.join(names)}), copies of each in turn; "
        "no training here, each mesh keeps its own batched cache.",
        f"Scene: {counts} on idea 166's grid and camera paths. The --mesh file is ignored: the meshes come from the idea 212 sessions.",
    ]
    sess.log("scene: " + counts)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Two stages, both in this process (no child tool): the runner arms the watchdog for each."""
    return [Stage("collect", _collect, watch=True), Stage("scene", _scene, watch=True)]
