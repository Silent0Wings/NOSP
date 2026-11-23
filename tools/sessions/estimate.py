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

# Idea 149: measured on the torus (quick): rig-poses 0.1, labels 17.7 (two tool launches of 8.6 s, 0.5 s of work), train 5.8,
# export 0, guard 1.3. Training work is poses x epochs x parts; labels work is poses.
X149_QUICK = {"rig-poses": 0.1, "labels_fixed": 17.2, "labels_work": 0.5, "train": 5.8, "export": 0.05, "guard": 1.25}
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


def _mesh_scale(tris: int, ref: int) -> float:
    return max(1.0, math.sqrt(max(tris, 1) / ref)) if tris > ref else max(0.25, math.sqrt(max(tris, 1) / ref))


def model(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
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
    return {"idea": idea, "quick": quick, "triangles": tris, "source": source, "stages": stages,
            "total_seconds": round(sum(st["seconds"] for st in stages), 1)}
