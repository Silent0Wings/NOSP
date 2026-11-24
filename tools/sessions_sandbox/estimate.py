"""Time estimate of a session (train_session.py --estimate): seconds per stage and in total, for one idea on one mesh.

Two sources, the second preferred when it exists:
  1. A model. Quick runs: the stage seconds measured on assets/models/curved_torus.obj.txt (768 triangles), scaled for the
     mesh. Full runs: the winners' recorded stage seconds (winning_ideas/_output/<idea>/full/state.json, on the bunny, about
     69 000 triangles), scaled by the settings (views x rays, views x epochs) against the recorded run's and by the mesh size.
     A stage that works on the mesh grows with the square root of the triangle count (the labellers and measurers are
     tree-based; checked only on the tori and the bunny, so it is a rough scale), a training stage does not depend on it.
  2. Past sessions (sessions/*/session.json, status done, same idea, same quick flag, triangles within a factor of 2):
     the median seconds per stage, scaled by the square-root rule for the mesh-dependent stages.
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional

QUICK_REF_TRIS = 768       # curved_torus, the mesh of the measured quick times
FULL_REF_TRIS = 69451      # the bunny, the winners' recorded mesh (approximate)

# stage: (quick seconds on the torus, recorded full seconds on the bunny, kind). kind: mesh (scales with the mesh),
# train (does not), fixed (tool start-up and similar).
BASE: Dict[str, Dict[str, tuple]] = {
    "09": {"hier-datagen": (0.9, 22.4, "mesh"), "train": (8.0, 131.0, "train"), "eval": (0.7, 2.8, "mesh")},
    "47": {"dataset": (0.2, 0.0, "mesh"), "labels": (0.4, 27.0, "mesh"), "choose_root": (0.05, 0.0, "fixed"),
           "label_below_root": (0.45, 18.5, "mesh"), "train_below_root": (7.5, 164.9, "train")},
    "56": {"dataset": (0.9, 249.6, "mesh"), "prepare": (0.01, 0.2, "fixed"), "train": (1.9, 44.8, "train"),
           "picks": (0.06, 0.1, "fixed")},
    "75": {"dataset": (1.1, 0.0, "mesh"), "measure": (0.45, 121.0, "mesh"), "picks": (0.07, 21.6, "fixed")},
}
BASE["14"] = {"poses": (0.3, 0.1, "fixed"), "select": (2.6, 311.9, "mesh"), "picks": (0.1, 0.5, "fixed")}  # full: the winner's 6000 poses
BASE["59"], BASE["61"] = BASE["09"], BASE["47"]
# work of a full run against the recorded run's, per stage kind (09: 240 views; 59: 1024 views, same rays and epochs)
FULL_WORK = {"09": 1.0, "59": 1024 / 240, "47": 1.0, "61": 1024 / 240, "56": 1.0, "75": 1.0, "14": 1.0}

# Ideas that build on a session of another idea: (base idea, own stage, quick seconds on the torus, recorded full seconds, kind).
# With a finished base session on the mesh the base's stages become one "reuse" copy; without it the base's stages run first.
FOLLOW = {"160": ("149", "onion", 0.2, 1.5, "fixed"), "165": ("149", "onion", 0.2, 1.5, "fixed"),
          "62": ("56", "rejitter", 1.0, 168.6, "mesh"),     # winner 62's score stage: 168.6 s on the bunny, 972 views, 3 seeds
          "81": ("75", "time", 1.0, 60.0, "mesh")}          # idea 80's timer, 50 repeats; the winner's units took 13 to 286 s
REUSE_SECONDS = {True: 0.1, False: 3.0}

# Idea 149: measured on the torus (quick), warm GPU (a second run in the same hour): rig-poses 0.03, labels 3.1 (two tool launches
# of 1.3 s, 0.5 s of work), train 2.05, export 0, guard 1.0. The first run after the machine has been idle is slower because the
# CUDA driver, the tool binaries and torch are loaded from cold: labels 17.7 (two launches of 8.6 s), train 5.8, guard 1.3. That
# one-time cost is kept apart (X149_COLD_EXTRA) and reported as "first run of the day up to N s", not folded into the typical time.
# Training work is poses x epochs x parts; labels work is poses.
X149_QUICK = {"rig-poses": 0.05, "labels_fixed": 2.6, "labels_work": 0.5, "train": 2.05, "export": 0.05, "guard": 1.05}
X149_COLD_EXTRA = {"labels": 14.6, "train": 3.75, "guard": 0.25}   # cold minus warm seconds, measured on the torus, fixed per run
COLD_IDEAS = {"149": "149", "160": "149", "165": "149", "171": "149", "175": "149"}
X149_SETTINGS = {True: (96, 20, 8), False: (1024, 12, 48)}  # poses, epochs, held views


# Idea 157 (measured on the torus, quick: 40 views x 6 shells, 16 rays, 3 epochs): dataset 4.3 s (tool start 0.3 s, the rest per view
# and per ray: 16 x 16 rays -> 64 x 64 is 16 times the work), prepare 0.06, train 2.85 (start-up). The winner's one-seed run
# (state.json): 61.9 s of training for both arms, so about 31 s for the bins arm on 6000 views; the session has views x 6 shells.
X157_QUICK = {"dataset_fixed": 0.3, "dataset_work": 4.0, "prepare": 0.06, "train": 2.85}
X157_SETTINGS = {True: (40, 16, 3), False: (240, 64, 100)}  # views per shell, rays, epochs
X157_SHELLS, X157_RECORDED_VIEWS, X157_RECORDED_TRAIN_S, X157_FIXED_TRAIN_S = 6, 6000, 31.0, 10.0

# Ideas 146 and 162: the tool's label rate measured over the winner's full run (state.json: 993.5 s of timed loops for 840.7e6
# light-pose x group pairs) and per launch (quick: 4.4 s for 2 launches with 1.2 s of work). Groups are about triangles / 63.
X146_PAIR_S, X146_LAUNCH_S = 1.18e-6, 1.0
X146_POSES = {True: 128 + 512, False: 128 + 8192}  # held-out + training light poses of the session
X146_QUICK_OTHER = {"groups": 0.3, "poses": 0.1, "table": 0.5}


# Ideas 145, 147 and 125 (one chain: the node keep/drop network, idea 132's table, 125's live-cache files). Quick: measured on the torus
# (768 triangles, 60 directions, 32 x 32 rays, 300 steps, session stage seconds): poses 0.22, groups 0.24, labels 0.44 (two tool
# launches), train 4.5 (3 s of it start-up of torch and the GPU), table 0.1, 125's tree 0.01, paths 0.05, weights 0.1.
# Full: the winners' recorded stage seconds on the nine tier meshes (mean 240 673 triangles), per mesh: idea 136's labels 59.5 s / 9,
# its train 1386.6 s / 30 networks (27 seeds + 3 retries; one retry in nine on average), idea 132's export 260.8 s, keys 106.8 s and
# fill 150.8 s over 27 tables, idea 95's prepare 6.3 s / 9, idea 125's tree 1.0 s / 9 and weights 4.0 s / 9. Mesh-bound stages
# scale with the square root of the triangles (the tracers), network-bound ones with the triangles (the output layer has one unit
# per tree node, about triangles / 32). The 4 h the todo names for 132 is its timed benchmark (timing 2074 s + measure 10 682 s over
# 27 units, on the GPU, for the gate); a session never runs it, so it is not part of the estimate. A 147 session adds nothing to
# 145's (its bins are built by the app); a 125 session adds 125's three small stages.
X145_TIER_TRIS = 240673
X145_QUICK = {"poses": 0.22, "groups": 0.24, "labels": 0.44, "train": 4.5, "table": 0.1, "tree": 0.01, "paths": 0.05, "weights": 0.1}
X145_FULL = {"poses": 0.2, "groups": 6.3 / 9, "labels": 59.5 / 9, "train": 1386.6 / 30, "table": (260.8 + 106.8 + 150.8) / 27,
             "tree": 1.0 / 9, "paths": 0.3, "weights": 4.0 / 9}
X145_RETRY_SHARE = 3 / 27     # networks retrained after the usable-network rule: 3 in 27 of the recorded run
X145_NET_FIXED_S = 15.0       # a training's own start-up and minimum steps (the recorded 46 s average is over 2.7k to 14k nodes)


def x145_stages(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if settings.get("base_session"):
        out.append({"name": "reuse", "seconds": REUSE_SECONDS[quick]})
    else:
        q, f = X145_QUICK, X145_FULL
        ref = QUICK_REF_TRIS if quick else X145_TIER_TRIS
        mesh = _mesh_scale(tris, ref)
        net = max(0.05, tris / ref) if not quick else 1.0
        if quick:
            out.append({"name": "poses", "seconds": q["poses"]})
            out.append({"name": "groups", "seconds": q["groups"] * mesh})
            out.append({"name": "labels", "seconds": q["labels"] * mesh})
            out.append({"name": "train", "seconds": q["train"]})
            if idea != "125":
                out.append({"name": "table", "seconds": q["table"]})
        else:
            out.append({"name": "poses", "seconds": f["poses"]})
            out.append({"name": "groups", "seconds": f["groups"] * mesh})
            out.append({"name": "labels", "seconds": 0.4 + f["labels"] * mesh})
            train = X145_NET_FIXED_S + max(0.0, f["train"] - X145_NET_FIXED_S) * net
            out.append({"name": "train", "seconds": train * (1.0 + X145_RETRY_SHARE)})
            if idea != "125":
                out.append({"name": "table", "seconds": max(0.5, f["table"] * net)})
    if idea == "147":
        out.append({"name": "bins", "seconds": 0.05})
    if idea == "125":
        q, f = X145_QUICK, X145_FULL
        net = 1.0 if quick else max(0.05, tris / X145_TIER_TRIS)
        out.append({"name": "tree", "seconds": q["tree"] if quick else f["tree"] * net})
        out.append({"name": "paths", "seconds": q["paths"] if quick else f["paths"]})
        out.append({"name": "weights", "seconds": q["weights"] if quick else f["weights"] + 3.0 * net})
    return out


# The scene winners (168, 169, 171, 174, 164, 175). The one-mesh scene (ideas/scene.py: three layouts of 10, 40 and 160 copies and
# 27 camera paths) takes 3.3 s on the torus and does not depend on the mesh size (the layout reads the vertices once). Measured on the
# torus, quick: 168 and 174 = a 145 session (reused: 0.1 s) + scene 3.5 s; 169: fill 12 to 14 s, check 1 to 2 s; 164: 0.03 s.
# The sun-table fill is the winner's GPU tool: 76 176 depth renders of the torus in 12 s, and on the recorded meshes about 3 min
# (100k triangles), 5 to 7 min (250k) and 8.5 min (500k): the file times of playground/_output/169_scene_shadow_tables/tables, one
# mesh after the other. Fitted: 12 s + 168 s x ((triangles - 768) / 100 000) ^ 0.6 (100k: 180 s, 250k: 303 s, 500k: 521 s).
X_SCENE_S = 3.3
X169_FILL_FIXED_S, X169_FILL_PER_100K_S, X169_FILL_POWER = 12.0, 168.0, 0.6
X164_TABLE_S, X164_TABLE_MB_LOW, X164_TABLE_MB_HIGH = 38.0, 298.0, 463.0   # the app's fill at open: 32 s recorded (nine meshes), 43 s and 298 MB measured on the torus, quick


def x169_fill_seconds(tris: int) -> float:
    return X169_FILL_FIXED_S + X169_FILL_PER_100K_S * (max(tris - QUICK_REF_TRIS, 0) / 1e5) ** X169_FILL_POWER


def x169_stages(quick: bool, tris: int) -> List[Dict[str, Any]]:
    fill = x169_fill_seconds(tris)
    return [{"name": "fill", "seconds": fill}, {"name": "check", "seconds": 2.0 if quick else 2.0 + 0.1 * fill}]


def scene_model(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if idea in ("168", "174"):
        out = model("145", quick, tris, settings)   # reuse (a base 145 session in settings) or the whole chain
        return out + [{"name": "scene", "seconds": X_SCENE_S}]
    if idea == "169":
        return [{"name": "scene", "seconds": X_SCENE_S}] + x169_stages(quick, tris)
    if idea in ("171", "175"):
        out = model("149", quick, tris, settings) if not settings.get("base_session") else [{"name": "reuse", "seconds": REUSE_SECONDS[quick]}]
        out.append({"name": "scene", "seconds": X_SCENE_S})
        if idea == "175":
            out += x169_stages(quick, tris) + [{"name": "summary", "seconds": 0.0}]
        return out
    return [{"name": "scene", "seconds": 0.03 if quick else 0.15}]   # 164


def _mesh_scale(tris: int, ref: int) -> float:
    return max(1.0, math.sqrt(max(tris, 1) / ref)) if tris > ref else max(0.25, math.sqrt(max(tris, 1) / ref))


def model(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if idea in ("168", "174", "169", "171", "175", "164"):
        return scene_model(idea, quick, tris, settings)
    if idea in FOLLOW:
        base, name, q, full, kind = FOLLOW[idea]
        if settings.get("base_session"):
            out.append({"name": "reuse", "seconds": REUSE_SECONDS[quick]})
        else:
            out = model(base, quick, tris, settings)
        ref = QUICK_REF_TRIS if quick else FULL_REF_TRIS
        sec = q if quick else full
        out.append({"name": name, "seconds": sec * _mesh_scale(tris, ref) if kind == "mesh" else sec})
        return out
    if idea in ("145", "147", "125"):
        return x145_stages(idea, quick, tris, settings)
    if idea in ("146", "162"):
        if settings.get("base_session"):
            return [{"name": "reuse", "seconds": REUSE_SECONDS[quick]}]
        groups = max(2.0, tris / 63.0)
        out.append({"name": "groups", "seconds": 0.2 + tris * 4e-6})
        out.append({"name": "poses", "seconds": X146_QUICK_OTHER["poses"] * (1.0 if quick else 8.0)})
        out.append({"name": "labels", "seconds": 2 * X146_LAUNCH_S + X146_POSES[quick] * groups * X146_PAIR_S})
        out.append({"name": "table", "seconds": X146_QUICK_OTHER["table"] * (1.0 if quick else 4.0) + X146_POSES[quick] * groups * 2e-8})
        return out
    if idea == "157":
        q = X157_QUICK
        views, rays, epochs = X157_SETTINGS[quick]
        qviews, qrays, qepochs = X157_SETTINGS[True]
        mesh = _mesh_scale(tris, QUICK_REF_TRIS)
        work = (views / qviews) * (rays / qrays) ** 2 * mesh
        out.append({"name": "dataset", "seconds": q["dataset_fixed"] + q["dataset_work"] * work})
        out.append({"name": "prepare", "seconds": q["prepare"] * views / qviews})
        if quick:
            out.append({"name": "train", "seconds": q["train"]})
        else:
            rows = views * X157_SHELLS / X157_RECORDED_VIEWS * epochs / 100.0
            out.append({"name": "train", "seconds": X157_FIXED_TRAIN_S + X157_RECORDED_TRAIN_S * rows})
        return out
    if idea == "149":
        q = X149_QUICK
        poses, epochs, held = X149_SETTINGS[quick]
        qposes, qepochs, _ = X149_SETTINGS[True]
        parts = max(1.0, tris / 64.0) / (QUICK_REF_TRIS / 64.0)  # parts against the torus's 24
        mesh = _mesh_scale(tris, QUICK_REF_TRIS)
        out.append({"name": "rig-poses", "seconds": q["rig-poses"]})
        out.append({"name": "labels", "seconds": q["labels_fixed"] + q["labels_work"] * (poses + held) / (qposes + 8) * mesh})
        out.append({"name": "train", "seconds": q["train"] * (poses * epochs) / (qposes * qepochs) * parts})
        out.append({"name": "export", "seconds": q["export"]})
        out.append({"name": "guard", "seconds": q["guard"]})
        return out
    ref = QUICK_REF_TRIS if quick else FULL_REF_TRIS
    for name, (q, full, kind) in BASE[idea].items():
        base = q if quick else full * (FULL_WORK[idea] if kind != "fixed" else 1.0)
        if kind == "mesh":
            sec = base * _mesh_scale(tris, ref)
        else:
            sec = base
        out.append({"name": name, "seconds": sec})
    return out


def from_history(idea: str, quick: bool, tris: int, sessions_dir: Path) -> Optional[Dict[str, List[float]]]:
    per_stage: Dict[str, List[float]] = {}
    count = 0
    for sj in sorted(sessions_dir.glob("*/session.json")) if sessions_dir.is_dir() else []:
        try:
            d = json.loads(sj.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        t = d.get("triangles") or 0
        if d.get("status") != "done" or d.get("idea") != idea or bool(d.get("settings", {}).get("quick")) != quick:
            continue
        if not t or not (0.5 <= t / max(tris, 1) <= 2.0):
            continue
        count += 1
        for name, sec in (d.get("stage_seconds") or {}).items():
            per_stage.setdefault(name, []).append(float(sec) * (math.sqrt(max(tris, 1) / t)))
    return per_stage if count else None


def estimate(idea: str, quick: bool, tris: int, settings: Dict[str, Any], sessions_dir: Path) -> Dict[str, Any]:
    stages = model(idea, quick, tris, settings)
    hist = from_history(idea, quick, tris, sessions_dir)
    source = "model"
    if hist:
        for st in stages:
            if st["name"] in hist:
                st["seconds"] = statistics.median(hist[st["name"]])
        source = "model + median of past sessions"
    # the start of the runner (python, torch import, CUDA check) before the first stage: about 3.5 s measured
    stages.insert(0, {"name": "device check", "seconds": 3.5})
    for st in stages:
        st["seconds"] = round(st["seconds"], 1)
    out = {"idea": idea, "quick": quick, "triangles": tris, "source": source, "stages": stages,
           "total_seconds": round(sum(st["seconds"] for st in stages), 1)}
    notes: List[str] = []
    if idea in COLD_IDEAS and not settings.get("base_session"):
        extra = round(sum(v for k, v in X149_COLD_EXTRA.items() if any(st["name"] == k for st in stages)), 1)
        out["cold_start_extra_seconds"] = extra
        out["total_seconds_cold"] = round(out["total_seconds"] + extra, 1)
        out["cold_note"] = (f"typical (warm GPU) time; the first run after the machine was idle can take up to "
                            f"{out['total_seconds_cold']:g} s: the driver and the tools load from cold once")
    if idea in ("168", "174", "169", "171", "175", "164"):
        out["scaling"] = ("the recorded scene is nine meshes of 100k to 500k triangles; a session's scene is copies of your one mesh "
                          "(S10, S40, S160), so draw numbers are for one geometry repeated")
    if idea in ("169", "175"):
        notes.append(f"the sun-table fill (GPU tool, 256 sun cells) takes {x169_fill_seconds(tris):.0f} s on this mesh: about 3 min at 100k "
                     f"triangles and 8.5 min at 500k on the recorded tables")
    if idea == "164":
        lights = int(settings.get("lights", 128))
        lo, hi = X164_TABLE_MB_LOW * lights / 128.0, X164_TABLE_MB_HIGH * lights / 128.0
        out["app_open_seconds"] = X164_TABLE_S
        out["app_open_memory_mb"] = [round(lo), round(hi)]
        out["table_limit_mb"] = 512
        notes.append(f"the app fills the pose table when you open the session: about 30 to 45 s and {lo:.0f} to {hi:.0f} MB "
                     f"({lights} lights; 298 MB measured on the torus in a quick session, 387 to 463 MB recorded on the nine meshes; "
                     f"the app's limit is 512 MB)")
        if hi > 512:
            notes.append("WARNING: that can pass the app's 512 MB limit; the session would then not open (use fewer lights)")
    if notes:
        out["note"] = "; ".join(notes + ([out["cold_note"]] if "cold_note" in out else []))
    elif "cold_note" in out:
        out["note"] = out["cold_note"]
    if idea in ("145", "147", "125"):
        out["scaling"] = ("recorded stage seconds of ideas 136, 132, 95 and 125 per tier mesh (mean 240673 triangles), scaled by the "
                          "mesh: square root for the tracers, linear for the network; 132's recorded 4 h is its timed benchmark "
                          "(12756 s over 27 units), not the table build (518 s over 27 tables), and is not in this estimate")
    return out
