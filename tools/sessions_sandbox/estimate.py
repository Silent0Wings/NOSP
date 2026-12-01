"""Time estimate of a session (train_session.py --estimate): seconds per stage and in total, for one idea on one mesh.

Two sources, the second preferred when it exists:
  1. A model. Quick runs: the stage seconds measured on assets/models/curved_torus.obj.txt (768 triangles), scaled for the
     mesh. Full runs: the winners' recorded stage seconds (winning_ideas/_output/<idea>/full/state.json, on the bunny, about
     69 000 triangles), scaled by the settings (views x rays, views x epochs) against the recorded run's and by the mesh size.
     A stage that works on the mesh grows with the square root of the triangle count (the labellers and measurers are
     tree-based; checked only on the tori and the bunny, so it is a rough scale), a training stage does not depend on it.
  2. Past sessions (sessions/*/session.json, status done, same idea, same quick flag, triangles within a factor of 2):
     the median seconds per stage, each moved to this mesh by the model's ratio for that stage.
Ideas 145, 147, 125, 149, 160, 165, 168, 169, 171, 174, 175, 164 and the scene stages are fitted on the app's real sessions of
2026-11-23 and 2026-11-24 (%LOCALAPPDATA%/NOSP/sessions; the measured values are copied in tests/sessions_real.json, which
tests/test_sessions.py checks the model against: wall time within 30 %, or 1 s for runs of a few seconds); the others still rest
on the quick torus runs and the winners' recorded runs.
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
BASE["14"] = {"poses": (0.22, 0.1, "fixed"), "select": (1.3, 311.9, "mesh"), "picks": (0.01, 0.5, "fixed")}  # full: the winner's 6000 poses; quick: the torus sessions of 2026-11-23
BASE["59"], BASE["61"] = BASE["09"], BASE["47"]
# work of a full run against the recorded run's, per stage kind (09: 240 views; 59: 1024 views, same rays and epochs)
FULL_WORK = {"09": 1.0, "59": 1024 / 240, "47": 1.0, "61": 1024 / 240, "56": 1.0, "75": 1.0, "14": 1.0}

# Ideas that build on a session of another idea: (base idea, own stage, quick seconds on the torus, recorded full seconds, kind).
# With a finished base session on the mesh the base's stages become one "reuse" copy; without it the base's stages run first.
FOLLOW = {"160": ("149", "onion", 0.1, 0.2, "onion"), "165": ("149", "onion", 0.1, 0.2, "onion"),  # see X149_ONION_*
          "62": ("56", "rejitter", 0.7, 168.6, "mesh"),     # winner 62's score stage: 168.6 s on the bunny, 972 views, 3 seeds
          "81": ("75", "time", 0.3, 60.0, "mesh"),        # idea 80's timer, 50 repeats; the winner's units took 13 to 286 s
          "191": ("75", "time", 0.3, 60.0, "mesh"),       # 191: 81 timed again in the fast power mode (the same timer and pick)
          "180": ("149", "two_layer", 0.2, 0.4, "onion")}  # winner 180's two-layer replay: Python per frame, the 149 network runs on a miss
REUSE_SECONDS = {True: 0.05, False: 0.1}   # the copy of a base session: 0.01 to 0.13 s in every real session

# Idea 149 (and the chain of 160, 165, 171, 175 without a base session), fitted on the app's real full sessions of 2026-11-23
# (RTX 3080 laptop GPU, stage_seconds of session.json): 20 triangles (160): labels 2.5, train 3.1, guard 1.1; 11 102 (175 on
# dragon_res4): labels 2.9, train 4.2, guard 1.1; 672 768 (165 on 1.obj): rig-poses 0.9, labels 7.0, train 6.5, guard 2.9;
# 5 382 144 (165 on 2.obj): rig-poses 7.3, labels 43.2, train 132.2, guard 72.4. rig-poses and labels grow with the triangles;
# train and guard have a fixed start-up plus a term that grows faster than the triangles (both about triangles ^ 1.75 between the
# last two meshes: the per-pose part masks no longer fit the GPU's caches). The old model (train = poses x epochs x parts against
# the torus) said 25.7 h for the 2.obj run that took 264 s; it is replaced. Quick runs: the torus quick session (labels 3.5, train
# 3.3, guard 1.1, 2026-11-23) for the fixed part; their mesh terms are scaled by the work against a full run (poses, poses x
# epochs, held views), not measured on a large mesh.
# The earlier "first run of the day" term (labels 17.7 s instead of 3.1 once after idle) did not show again: the 160 run of
# 2026-11-23 21:08, after 3.5 h idle, had labels 2.5 s. It is no longer added or reported.
# Refit 2026-11-24 with the bunny (4968: labels 2.5, train 2.5, guard 0.85) and dragon_res1 (871 414: rig-poses 0.87, labels 6.3,
# train 5.9, guard 2.3) sessions: the labels grow by about 5e-6 s per triangle (7.5e-6 said dragon_res1 labels 9.0 s).
X149_QUICK = {"labels": 3.3, "train": 3.3, "guard": 1.1}
X149_FULL = {"labels": 2.5, "train": 2.7, "guard": 0.95}
X149_RIG_PER_TRI, X149_LABELS_PER_TRI = 1.1e-6, 5.0e-6
X149_TRAIN_COEF, X149_TRAIN_POW = 5.2, 1.9     # seconds x (triangles / 1e6) ^ power, above the fixed part
X149_GUARD_COEF, X149_GUARD_POW = 2.45, 2.0
X149_ONION_FIXED, X149_ONION_PER_TRI = 0.2, 1.1e-7  # 160 / 165's onion stage: 0.2 s at 20 and 672k triangles, 0.8 s at 5.38M
X149_SETTINGS = {True: (96, 20, 8), False: (1024, 12, 48)}  # poses, epochs, held views
RUNNER_FIXED_S, RUNNER_PER_TRI = 2.5, 1.0e-6  # the runner's own start (python, torch, CUDA check, mesh copy and hash): wall minus stages
                                              # was 2.1 to 3.6 s on the small meshes and 8 s on 5.38M triangles


def x149_stages(quick: bool, tris: int) -> List[Dict[str, Any]]:
    poses, epochs, held = X149_SETTINGS[quick]
    fposes, fepochs, fheld = X149_SETTINGS[False]
    pose_w, train_w, held_w = (poses + held) / (fposes + fheld), poses * epochs / (fposes * fepochs), held / fheld
    base = X149_QUICK if quick else X149_FULL
    m = max(tris, 1) / 1e6
    return [{"name": "rig-poses", "seconds": X149_RIG_PER_TRI * tris * pose_w},
            {"name": "labels", "seconds": base["labels"] + X149_LABELS_PER_TRI * tris * pose_w},
            {"name": "train", "seconds": base["train"] + X149_TRAIN_COEF * m ** X149_TRAIN_POW * train_w},
            {"name": "export", "seconds": 0.05},
            {"name": "guard", "seconds": base["guard"] + X149_GUARD_COEF * m ** X149_GUARD_POW * held_w}]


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
# Full: until 2026-11-24 the winners' recorded stage seconds on the nine tier meshes (mean 240 673 triangles: idea 136's labels
# 59.5 s / 9, train 1386.6 s / 30 networks, idea 132's table 518 s / 27), scaled by the mesh; that said 226 s for dragon_res1, where
# the session took 47 s, so the full stages are now fitted on the app's sessions (X145_SESSION_FULL). The 4 h the todo names for 132 is its timed benchmark (timing 2074 s + measure 10 682 s over
# 27 units, on the GPU, for the gate); a session never runs it, so it is not part of the estimate. A 147 session adds nothing to
# 145's (its bins are built by the app); a 125 session adds 125's three small stages.
X145_QUICK = {"poses": 0.22, "groups": 0.24, "labels": 0.44, "train": 4.5, "table": 0.1, "tree": 0.01, "paths": 0.05, "weights": 0.1}
# Full sessions, refit 2026-11-24 on the app's real sessions:
# 145 on dragon_res1 (871 414 triangles): poses 0.84, groups 2.7, labels 21.1, train 19.1, table 3.3; 125 on 1.obj (672 768):
# poses 1.25, groups 2.9, labels 24.2, train 18.5, tree 0.09, paths 0.08, weights 4.9; Dragons.obj (3330, failed after three
# trainings): poses 0.29, groups 0.42, labels 5.0; the bunny (4968, stopped after groups: nothing to learn): poses 0.24, groups 0.25.
# (fixed seconds, seconds per triangle) per stage.
X145_SESSION_FULL = {"poses": (0.25, 1.0e-6), "groups": (0.3, 3.0e-6), "labels": (4.5, 2.3e-5), "train": (15.0, 4.5e-6),
                     "table": (0.5, 3.2e-6), "tree": (0.1, 0.0), "paths": (0.1, 0.0), "weights": (0.5, 6.6e-6)}
EARLY_STOP_TRIS = 10000       # below this a 145-chain mesh may hide nothing from any view: the session then stops after groups


def _linear(fit: tuple, tris: int) -> float:
    return fit[0] + fit[1] * max(tris, 0)


def x145_stages(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if settings.get("base_session"):
        out.append({"name": "reuse", "seconds": REUSE_SECONDS[quick]})
    else:
        q = X145_QUICK
        mesh = _mesh_scale(tris, QUICK_REF_TRIS)
        if quick:
            out.append({"name": "poses", "seconds": q["poses"]})
            out.append({"name": "groups", "seconds": q["groups"] * mesh})
            out.append({"name": "labels", "seconds": q["labels"] * mesh})
            out.append({"name": "train", "seconds": q["train"]})
            if idea != "125":
                out.append({"name": "table", "seconds": q["table"]})
        else:
            names = ["poses", "groups", "labels", "train"] + ([] if idea == "125" else ["table"])
            out += [{"name": n, "seconds": _linear(X145_SESSION_FULL[n], tris)} for n in names]
    if idea == "147":
        out.append({"name": "bins", "seconds": 0.05})
    if idea == "125":
        for n in ("tree", "paths", "weights"):
            out.append({"name": n, "seconds": X145_QUICK[n] if quick else _linear(X145_SESSION_FULL[n], tris)})
    return out


# The scene winners (168, 169, 171, 174, 164, 175). Refit 2026-11-24 on the app's real sessions.
# The one-mesh scene (ideas/scene.py: three layouts of 10, 40 and 160 copies and 27 camera paths): 2.9 s on the torus, 2.5 s on the
# bunny, 2.8 to 3.3 s on dragon_res1 (871 414 triangles); the 20.9 s of 1.obj (2026-11-23) did not show again.
# The sun-table fill (the winner's GPU tool, 76 176 depth renders over the three layouts): 12.8 s on the torus (768 triangles),
# 16.8 and 17.6 s on the bunny (4968), 1040.8 and 1033.2 s on dragon_res1 (871 414): 12.8 s + 1.18 s per 1000 triangles above the
# torus, close to linear. Two runs of the evening of 2026-11-23 were 1.8 and 2.1 times slower than that: 45.2 s on dragon_res4
# (11 102) and 1672.9 s on 1.obj (672 768; the earlier fit through them said 36 min for dragon_res1, 17.4 min real). They stay in
# the test's list as the known slow runs (tests/sessions_real.json, with the reason); the estimate's note says the fill can
# take up to about twice as long.
# The check stage (200 random suns, 20 in a quick session): 1.0 s on the torus, 1.9 s on the bunny, 5.2 to 6.6 s at 672k to 871k.
# 175 with a finished 169 session of the same mesh and fill settings copies its table (fill = a file copy; ideas/x171.py).
X_SCENE_FIXED_S, X_SCENE_PER_TRI = 2.7, 4.0e-7
X169_FILL_FIXED_S, X169_FILL_PER_TRI = 12.8, 1.18e-3
X169_FILL_SLOW_FACTOR = 2.1   # the slowest real fills against this model: 1.8 and 2.1 times (2026-11-23 evening)
X169_FILL_REUSE_S = 0.1
X169_CHECK_FIXED_S, X169_CHECK_PER_TRI = 1.2, 5.5e-6
X164_SCENE_S, X164_SCENE_PER_TRI = 0.04, 6.4e-7   # 0.03 s on the torus, 0.05 s on the bunny, 0.61 s on dragon_res1
X164_TABLE_S, X164_TABLE_MB_LOW, X164_TABLE_MB_HIGH = 38.0, 298.0, 463.0   # the app's fill at open: 32 s recorded (nine meshes), 43 s and 298 MB measured on the torus, quick


def x169_fill_seconds(tris: int) -> float:
    return X169_FILL_FIXED_S + X169_FILL_PER_TRI * max(tris - QUICK_REF_TRIS, 0)


def scene_seconds(tris: int) -> float:
    return X_SCENE_FIXED_S + X_SCENE_PER_TRI * tris


def x169_stages(quick: bool, tris: int, reuse: bool = False) -> List[Dict[str, Any]]:
    fill = X169_FILL_REUSE_S if reuse else x169_fill_seconds(tris)
    return [{"name": "fill", "seconds": fill}, {"name": "check", "seconds": X169_CHECK_FIXED_S + X169_CHECK_PER_TRI * tris}]


# Ideas 183, 212 and 205 (ported in the app, 2026-11-27). NOT yet measured on this machine: each number is read off the winner's
# recorded quick or full state.json (playground/_output/<idea>/) and scaled by its own work (views, paths, triangles). A session
# writes its real stage seconds into session.json; refit these constants on the first real sessions (as for 149 above).
# 183 (curved field, GPU): the x179 tool's labels (one pass per view, grows with the triangles), the atlas fit on CUDA (the
# winner's quick run: 27.2 s for 256 views; the unit term sqrt(triangles / 1e5) above 100k is a guess), the widened-mask pick
# (cheap), and the check against the CPU reference (the winner's quick run: 11.0 s for 16 views).
# the labels: 2 tool launches (the fixed part), then the winner's measured rate 0.0119 s per view and million triangles (quick_rates.json)
X183_LABEL_FIXED_S, X183_LABEL_PER_VIEW_S, X183_LABEL_PER_VIEW_PER_TRI = 2.0, 0.004, 1.2e-8
X183_TRAIN_FIXED_S, X183_TRAIN_PER_256_S = 5.0, 22.2
X183_CHECK_FIXED_S, X183_CHECK_PER_VIEW_S = 3.0, 0.5
X183_WIDEN_S = 1.0
X183_SETTINGS = {True: (256, 12, 16), False: (2048, 108, 16)}   # train views, held-out views, check views (quick, full)
# 212 (batched shared cache): the scene of the copies (two sizes, one layout each: about 3 s) and idea 149's chain on the training
# poses (the same network recipe; the labels cover 1.6 to 16 units, a wider range than 149's 9.5, so a little more work).
X212_SCENE_FIXED_S, X212_SCENE_PER_TRI = 3.0, 2.0e-6
# 205 (growth rule, no network, CPU): prepare (the x79 tool per mesh, grows with the triangles), tree (the x184 build), motion
# (96 paths of 32 frames), replay (two arms on 32 paths; winner 205's calibration: about 20 s per arm at 10 rounds on 100k triangles).
X205_PREPARE_FIXED_S, X205_PREPARE_PER_TRI = 0.5, 1.0e-5
X205_TREE_FIXED_S, X205_TREE_PER_TRI = 0.2, 1.0e-6
X205_MOTION_PER_100K_S = 5.0
X205_REPLAY_PER_ARM_10_ROUNDS_S = 20.4


def x183_stages(quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    train_v, held_v, check_v = X183_SETTINGS[quick]
    train_v = int(settings.get("train_views", train_v))
    held_v = int(settings.get("held_views", held_v))
    check_v = int(settings.get("check_views", check_v))
    scale = max(1.0, math.sqrt(max(tris, 1) / 1.0e5))
    views = train_v + held_v
    return [{"name": "rig", "seconds": 1.0 + 1.0e-6 * tris},
            {"name": "labels", "seconds": X183_LABEL_FIXED_S + views * (X183_LABEL_PER_VIEW_S + X183_LABEL_PER_VIEW_PER_TRI * tris)},
            {"name": "train", "seconds": X183_TRAIN_FIXED_S + X183_TRAIN_PER_256_S * (train_v / 256.0) * scale},
            {"name": "widen", "seconds": X183_WIDEN_S},
            {"name": "check", "seconds": X183_CHECK_FIXED_S + X183_CHECK_PER_VIEW_S * check_v}]


def x212_stages(quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    chain = [st for st in x149_stages(quick, tris) if st["name"] != "guard"]   # rig-poses, labels, train, export
    return chain[:1] + [{"name": "scene", "seconds": X212_SCENE_FIXED_S + X212_SCENE_PER_TRI * tris}] + chain[1:]


def x205_stages(quick: bool, tris: int) -> List[Dict[str, Any]]:
    reps = 3 if quick else 10
    return [{"name": "prepare", "seconds": X205_PREPARE_FIXED_S + X205_PREPARE_PER_TRI * tris},
            {"name": "tree", "seconds": X205_TREE_FIXED_S + X205_TREE_PER_TRI * tris},
            {"name": "motion", "seconds": max(0.5, X205_MOTION_PER_100K_S * tris / 1.0e5)},
            {"name": "replay", "seconds": max(1.0, 2 * X205_REPLAY_PER_ARM_10_ROUNDS_S * (reps / 10.0) * tris / 1.0e5)},
            {"name": "report", "seconds": 0.1}]


# Ideas 222, 223 and 220 (added 2026-11-29; NOT yet measured on this machine).
# 222: idea 218's recorded 2 x 32 training (configs/timed.json small_network: 90 s at 5406 cells, 470 s at 38276, one training),
# a line through the two; cells taken as triangles / 64 (an assumption, not on record); three candidates on seed 1337.
X222_ONE_FIXED_S, X222_ONE_PER_CELL_S = 27.5, 0.01156
X222_CANDIDATES, X222_CELL_TRIANGLES = 3, 64.0
X222_QUICK_EPOCH_SHARE = 20.0 / 400.0
# 220: no training; a file check and a read of the record (not recorded: allowances only).
X220_SCENE_S, X220_LEVELS_S = 10.0, 1.0
# 232 (winner 232 on one splat scene, added 2026-11-30): CPU renders by idea 230's tool, so the time follows the splat count
# and the number of views. Fitted on winner 232's own full run (2026-11-30, 512 x 512): truth 314 s for 432 views of bonsai
# (866 thousand splats) and 605 s for the garden (3.1 million); the views stage 239 s a scene for 528 views; the policy stage
# of the record also rendered its calibration arms, which this session does in "check". Quick is 30 views at 256 x 256.
# Second point, a real session of 2026-11-30 on the trimmed bonsai (176 thousand splats, 432 views): views 54.6 s, truth
# 105.8 s, policy 1.6 s, check 29.6 s. The lines below go through both points; the garden and the stump (3 million splats)
# come out 23 % and 71 % high, since the time follows the splats in view more than the splats in the file.
X232_SCENE_FIXED_S, X232_SCENE_PER_SPLAT_S = 4.0, 2.0e-6
X232_VIEW_FIXED_S, X232_VIEW_PER_SPLAT_S = 0.045, 0.47e-6       # one emitted view (its guard render and the retries)
X232_TRUTH_FIXED_S, X232_TRUTH_PER_SPLAT_S = 0.15, 0.50e-6      # one view at the eight stop levels
X232_RENDER_FIXED_S, X232_RENDER_PER_SPLAT_S = 0.12, 0.50e-6    # one picture of the check (three arms a view)
X232_POLICY_S = {False: 10.0, True: 5.0}                         # the tree fit and the cache (CPU, as the record)
X232_QUICK_RENDER_SHARE = 0.4                                    # 256 x 256 against 512 x 512, with the fixed load
X232_DEFAULT_SPLATS = 1000000                                    # when the file is not a splat scene or cannot be read
# 231 (winner 231 on one splat scene, added 2026-12-01): scene and views as 232; truth as 232 with the per-cell pass; the
# policy stage is the winner's own (tree fits, network on the GPU, zone answers, calibration and route renders). Fitted on
# winner 231's own full run (2026-11-30, 384 + 48 views at 512 x 512): policy 2543 s on bonsai (0.87 M splats), 2254 s on
# truck (1.21 M), 2637 s on stump (3.06 M), 3696 s on garden (3.14 M), and on two real sessions on the trimmed bonsai
# (0.18 M splats, 2026-12-01): policy 726 s at the full sizes, 68 s at the quick sizes. A fixed part plus a part per splat,
# capped at the slowest recorded scene; it reads 0.98 to 1.45 times the six measured values.
X231_TRUTH_FACTOR = 1.0                                          # the per-cell pass, against 232's truth (105 s measured, 113 s read)
X231_POLICY_FIXED_S, X231_POLICY_PER_SPLAT_S, X231_POLICY_MAX_S = 600.0, 2.2e-3, 3700.0
X231_POLICY_QUICK_S = 70.0
# 213 (mixed scene of finished 212 meshes): no training. Two stages, collect and scene; both are allowances, NOT measured
# (no 213 session exists yet): 5 s each, said here so that a real run can replace them.
X213_COLLECT_S, X213_SCENE_S = 30.0, 60.0   # measured 14 s in all for two 100k meshes (2026-11-29); nine large meshes are hashed and read, so these are generous
# 223 (the shadow rays of 183's field, added 2026-11-29). x183_stages gives 371 s for the 345 944-triangle mesh, while the two real
# 223 sessions of 2026-11-29 on that mesh took, per stage in seconds: full rig 1.28, labels 5.16, train 4.23, widen 0.31, check
# 1.64 (12.6 s); quick rig 2.09, labels 2.70, train 2.14, widen 0.05, check 1.45 (8.4 s). The fit rests on two runs of one mesh:
# rig and labels are scaled by the triangle count from that mesh, the other stages are taken as fixed.
X223_REF_TRIS = 345944
X223_FULL = {"rig": 1.28, "labels": 5.16, "train": 4.23, "widen": 0.31, "check": 1.64}
X223_QUICK = {"rig": 2.09, "labels": 2.70, "train": 2.14, "widen": 0.05, "check": 1.45}
X223_LARGE_TRIS = 871414
X223_FULL_LARGE = {"rig": 2.5, "labels": 9.61, "train": 8.73, "widen": 0.59, "check": 2.47}   # a real 183 session on the dragon


def x223_stages(quick: bool, tris: int) -> List[Dict[str, Any]]:
    """The fitted 223 stages (X223_FULL or X223_QUICK, see above); 183's own x183_stages is not used for 223."""
    if quick:
        m = X223_QUICK
        mesh = max(tris, 1) / X223_REF_TRIS
        return [{"name": "rig", "seconds": m["rig"] * mesh}, {"name": "labels", "seconds": m["labels"] * mesh},
                {"name": "train", "seconds": m["train"]}, {"name": "widen", "seconds": m["widen"]},
                {"name": "check", "seconds": m["check"]}]
    # Full run: every stage grows with the mesh. A line through the two real full sessions of 2026-11-29 (the 183 adapter):
    # 345944 triangles (X223_FULL) and 871414 triangles (X223_FULL_LARGE); never below the smaller mesh's measured time.
    out = []
    for name in ("rig", "labels", "train", "widen", "check"):
        lo, hi = X223_FULL[name], X223_FULL_LARGE[name]
        slope = (hi - lo) / float(X223_LARGE_TRIS - X223_REF_TRIS)
        out.append({"name": name, "seconds": max(0.25 * lo, lo + slope * (tris - X223_REF_TRIS))})
    return out


def x222_stages(quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    base = x183_stages(quick, tris, settings)            # rig, labels, train, widen, check
    cells = max(1.0, tris / X222_CELL_TRIANGLES)
    one = X222_ONE_FIXED_S + X222_ONE_PER_CELL_S * cells
    share = X222_QUICK_EPOCH_SHARE if quick else 1.0
    return [base[0], base[1], {"name": "train", "seconds": X222_CANDIDATES * one * share}, base[4]]


# A stage's time limit: twice its estimate, never under TIMEOUT_FLOOR_S (a tool or a Python start is that long even for a
# few-second stage). The runner stops a child tool that passes it (status failed, with the reason in session.json).
TIMEOUT_FACTOR, TIMEOUT_FLOOR_S = 2.0, 30.0


def timeout_of(idea: str, stage: str, quick: bool, tris: int, settings: Dict[str, Any]) -> float:
    for st in model(idea, quick, tris, settings):
        if st["name"] == stage:
            return max(TIMEOUT_FLOOR_S, TIMEOUT_FACTOR * float(st["seconds"]))
    raise KeyError(f"idea {idea} has no stage {stage!r} in its estimate")


def scene_model(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if idea in ("168", "174"):
        out = model("145", quick, tris, settings)   # reuse (a base 145 session in settings) or the whole chain
        return out + [{"name": "scene", "seconds": scene_seconds(tris)}]
    if idea == "169":
        return [{"name": "scene", "seconds": scene_seconds(tris)}] + x169_stages(quick, tris)
    if idea in ("171", "175"):
        out = model("149", quick, tris, settings) if not settings.get("base_session") else [{"name": "reuse", "seconds": REUSE_SECONDS[quick]}]
        out.append({"name": "scene", "seconds": scene_seconds(tris)})
        if idea == "175":
            out += x169_stages(quick, tris, bool(settings.get("sun_base_session"))) + [{"name": "summary", "seconds": 0.0}]
        return out
    return [{"name": "scene", "seconds": X164_SCENE_S + X164_SCENE_PER_TRI * tris}]   # 164


def _mesh_scale(tris: int, ref: int) -> float:
    return max(1.0, math.sqrt(max(tris, 1) / ref)) if tris > ref else max(0.25, math.sqrt(max(tris, 1) / ref))


# The full dataset stage of idea 75 (also the base of 81 and 191): 240 directions x 6 shells = 1440 views of 64 x 64 rays.
# Measured 2026-11-29: 108.2 s on a 4968-triangle mesh, and 0.2 views a second on a 345944-triangle mesh (about 2 hours),
# so the time is close to linear in the triangle count; the old model gave a fixed 1.1 s. Above about 165 thousand
# triangles this stage alone passes one hour.
X75_FULL_DATASET_FIXED_S, X75_FULL_DATASET_PER_TRI_S = 1.1, 108.2 / 4968.0
X81_FULL_TIME_MIN_S = 100.2


def model(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The stages of one session, with the measured full dataset time of idea 75 put in (see the constants above)."""
    out = _model(idea, quick, tris, settings)
    if not quick and idea in ("75", "81", "191"):
        for stage in out:
            if stage["name"] == "dataset":
                stage["seconds"] = max(stage["seconds"], X75_FULL_DATASET_FIXED_S + X75_FULL_DATASET_PER_TRI_S * tris)
            # the timer of 81 and 191 has a fixed part (50 repeats over 216 views): 100.2 s measured on a
            # 4968-triangle mesh on 2026-11-29, where the scaled model gave 16 s
            if stage["name"] == "time" and idea in ("81", "191"):
                stage["seconds"] = max(stage["seconds"], X81_FULL_TIME_MIN_S)
    return out


def _model(idea: str, quick: bool, tris: int, settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if idea == "222":
        return x222_stages(quick, tris, settings)
    if idea == "223":
        return x223_stages(quick, tris)
    if idea == "220":
        return [{"name": "scene", "seconds": X220_SCENE_S}, {"name": "levels", "seconds": X220_LEVELS_S}]
    if idea in ("232", "238"):   # 238 is winner 232's session at a 28 dB floor: the same stages and sizes
        splats = int(settings.get("splats") or 0) or X232_DEFAULT_SPLATS
        views = int(settings.get("train", 384)) + int(settings.get("calib", 48))
        share = X232_QUICK_RENDER_SHARE if quick else 1.0
        return [{"name": "scene", "seconds": X232_SCENE_FIXED_S + X232_SCENE_PER_SPLAT_S * splats},
                {"name": "views", "seconds": views * (X232_VIEW_FIXED_S + X232_VIEW_PER_SPLAT_S * splats)},
                {"name": "truth", "seconds": 10.0 + share * views * (X232_TRUTH_FIXED_S + X232_TRUTH_PER_SPLAT_S * splats)},
                {"name": "policy", "seconds": X232_POLICY_S[bool(quick)]},
                {"name": "check", "seconds": 5.0 + share * 3 * int(settings.get("calib", 48)) *
                 (X232_RENDER_FIXED_S + X232_RENDER_PER_SPLAT_S * splats)}]
    if idea == "231":
        splats = int(settings.get("splats") or 0) or X232_DEFAULT_SPLATS
        views = int(settings.get("train", 384)) + int(settings.get("calib", 48))
        share = X232_QUICK_RENDER_SHARE if quick else 1.0
        policy = X231_POLICY_QUICK_S if quick else min(X231_POLICY_MAX_S, X231_POLICY_FIXED_S + X231_POLICY_PER_SPLAT_S * splats)
        return [{"name": "scene", "seconds": X232_SCENE_FIXED_S + X232_SCENE_PER_SPLAT_S * splats},
                {"name": "views", "seconds": views * (X232_VIEW_FIXED_S + X232_VIEW_PER_SPLAT_S * splats)},
                {"name": "truth", "seconds": 10.0 + X231_TRUTH_FACTOR * share * views *
                 (X232_TRUTH_FIXED_S + X232_TRUTH_PER_SPLAT_S * splats)},
                {"name": "policy", "seconds": policy},
                {"name": "check", "seconds": 5.0 + share * 3 * int(settings.get("calib", 48)) *
                 (X232_RENDER_FIXED_S + X232_RENDER_PER_SPLAT_S * splats)}]
    if idea == "213":
        return [{"name": "collect", "seconds": X213_COLLECT_S}, {"name": "scene", "seconds": X213_SCENE_S}]
    if idea in ("183", "190"):   # 190 is 183 timed again in the fast power mode: the same field
        # Measured 2026-11-29: a real 190 session (the 183 adapter) on a 345944-triangle mesh took 18 s in all, where
        # x183_stages predicted 371 s; 223 runs the same five stages, so its fitted stages are used (two runs, one mesh).
        return x223_stages(quick, tris)
    if idea in ("212", "209", "211"):   # 209 and 211 are 212's training and batched call
        return x212_stages(quick, tris, settings)
    if idea == "205":
        return x205_stages(quick, tris)
    if idea in ("168", "174", "169", "171", "175", "164"):
        return scene_model(idea, quick, tris, settings)
    if idea in FOLLOW:
        base, name, q, full, kind = FOLLOW[idea]
        if settings.get("base_session"):
            out.append({"name": "reuse", "seconds": REUSE_SECONDS[quick]})
        else:
            out = _model(base, quick, tris, settings)
        ref = QUICK_REF_TRIS if quick else FULL_REF_TRIS
        sec = q if quick else full
        if kind == "onion":
            sec = sec + X149_ONION_PER_TRI * tris
        elif kind == "mesh":
            sec = sec * _mesh_scale(tris, ref)
        out.append({"name": name, "seconds": sec})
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
        return x149_stages(quick, tris)
    ref = QUICK_REF_TRIS if quick else FULL_REF_TRIS
    for name, (q, full, kind) in BASE[idea].items():
        base = q if quick else full * (FULL_WORK[idea] if kind != "fixed" else 1.0)
        if kind == "mesh":
            sec = base * _mesh_scale(tris, ref)
        else:
            sec = base
        out.append({"name": name, "seconds": sec})
    return out


def from_history(idea: str, quick: bool, tris: int, settings: Dict[str, Any],
                 sessions_dir: Path) -> Optional[Dict[str, List[float]]]:
    """Past done sessions of this idea (same quick flag, triangles within a factor of 2): their stage seconds, each moved to this
    mesh by the model's own ratio for that stage (the model's seconds here over its seconds at the past session's triangles)."""
    per_stage: Dict[str, List[float]] = {}
    here = {st["name"]: st["seconds"] for st in model(idea, quick, tris, settings)}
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
        there = {st["name"]: st["seconds"] for st in model(idea, quick, int(t), settings)}
        copied = bool(d.get("settings", {}).get("sun_base_session"))
        for name, sec in (d.get("stage_seconds") or {}).items():
            if name == "fill" and copied != bool(settings.get("sun_base_session")):
                continue   # a copied 169 table (about 0.1 s) says nothing about a fill, and a fill nothing about a copy
            ratio = here[name] / there[name] if there.get(name, 0.0) > 0.05 and name in here else 1.0
            per_stage.setdefault(name, []).append(float(sec) * ratio)
    return per_stage if count else None


def _approx(seconds: float) -> str:
    """"40 s", "28 min", "3.3 h": a time for a note."""
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"


def estimate(idea: str, quick: bool, tris: int, settings: Dict[str, Any], sessions_dir: Path) -> Dict[str, Any]:
    stages = model(idea, quick, tris, settings)
    hist = from_history(idea, quick, tris, settings, sessions_dir)
    source = "model"
    if hist:
        for st in stages:
            if st["name"] in hist:
                st["seconds"] = statistics.median(hist[st["name"]])
        source = "model + median of past sessions"
    # the start of the runner (python, torch import, CUDA check, the mesh copied and hashed) before the first stage
    stages.insert(0, {"name": "device check", "seconds": RUNNER_FIXED_S + RUNNER_PER_TRI * tris})
    for st in stages:
        st["seconds"] = round(st["seconds"], 1)
    out = {"idea": idea, "quick": quick, "triangles": tris, "source": source, "stages": stages,
           "total_seconds": round(sum(st["seconds"] for st in stages), 1)}
    notes: List[str] = []
    if idea in ("168", "174", "169", "171", "175", "164"):
        out["scaling"] = ("the recorded scene is nine meshes of 100k to 500k triangles; a session's scene is copies of your one mesh "
                          "(S10, S40, S160), so draw numbers are for one geometry repeated")
    if idea == "175" and settings.get("sun_base_session"):
        notes.append(f"the sun table is copied from your 169 session {settings['sun_base_session']} (same mesh and fill settings), "
                     "not filled again")
    elif idea in ("169", "175"):
        fill = next(st["seconds"] for st in stages if st["name"] == "fill")
        notes.append(f"the sun-table fill (GPU tool, 256 sun cells) takes about {_approx(fill)} on this mesh, up to about "
                     f"{_approx(fill * X169_FILL_SLOW_FACTOR)} on a slow run, and prints nothing until it ends "
                     f"(17 min measured on 871k triangles)")
    if idea in ("145", "147", "125", "168", "174") and not settings.get("base_session") and tris < EARLY_STOP_TRIS:
        notes.append("may stop early if the mesh hides nothing (a small or open mesh often does: the session then ends after "
                     "its groups stage, in a few seconds, with nothing to learn)")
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
        out["note"] = "; ".join(notes)
    if idea in ("145", "147", "125"):
        out["scaling"] = ("full: fitted on the app's real sessions (dragon_res1 871414 triangles, 1.obj 672768, Dragons.obj 3330); "
                          "132's recorded 4 h is its timed benchmark (12756 s over 27 units), not the table build, and is not in "
                          "this estimate")
    return out


def estimate_all(ideas: List[str], load_module: Any, args: Any, mesh_src: Path, tris: int,
                 sessions_dir: Path) -> Dict[str, Any]:
    """Every idea, quick and full, in one call (the app asks for the whole list at once: one Python start, the mesh read once).
    An idea whose settings cannot be made has {"error": ...} in place of the estimate."""
    out: List[Dict[str, Any]] = []
    for idea in ideas:
        mod = load_module(idea)
        for quick in (True, False):
            try:
                settings = mod.settings(idea, quick, None)
                if hasattr(mod, "configure"):
                    args.quick = quick
                    mod.configure(settings, idea, args, mesh_src, sessions_dir)
                out.append(estimate(idea, quick, tris, settings, sessions_dir))
            except Exception as exc:  # one idea's failure does not hide the others
                out.append({"idea": idea, "quick": quick, "error": str(exc)})
    return {"triangles": tris, "estimates": out}
