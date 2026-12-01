"""
Idea 241 (owner's answer 2026-12-01, "Build the arm and run"): idea 240's comparison with the arm it lacked. Ideas 239 and
240 timed their fair live baselines as mask draws that issue NO query. Here the tool (winner 145's, copied into this
folder with one more arm kind) has live culling that never waits: each frame reads the previous frame's query results
without waiting, draws what passed with one multi-draw, and issues this frame's queries for the next frame. Arms live_nw
(one query per group) and live_nw16 (one query per 16 groups). Everything below is idea 240's, kept:

Idea 240 (owner request 2026-11-30): idea 239's comparison on CAMERA PATHS with consecutive frames. Idea 239's 108 views are
scattered held-out directions, so its "previous view" is an unrelated direction. Here each path is one great-circle arc of
108 consecutive frames at a fixed distance from the mesh's rig centre (the mesh centre, as idea 145's poses), at 0.5 deg
per frame (slow) or 2.0 deg per frame (fast).

The rules new here, numpy only. The table's lookup is idea 132's (bucket_answer_core: direction and shell to idea 73's
cube cell x band key, then answers[key]); the shell rule is idea 132's export_masks._nearest; the live-visible rules reuse
idea 239's fair_live_core (groups_of, check_bits, previous_view_mask).

    PATH_FRAMES, PATHS          frames per path and the step per frame (deg) of each path
    split_path_plane            the arc's start direction and plane from the path seed (the only random draws)
    path_directions            unit view direction of each frame, from the plane
    path_eyes, nearest_shell    camera positions at the host distance; shell id of each frame (idea 132's rule)
    poses_text                  the tool's poses.csv (idea 145's header, 14 columns, rows in path order)
    lookup_keep                 the table's keep mask per frame: pose -> direction and shell -> key -> answers[key]
    live_prev2_mask             row k = visible k-1 OR visible k-2 (row 0 and row 1 use visible 0)
    holes_against               groups visible on a frame that a mask does not draw (reported only)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
for _p in (_PLAYGROUND / "_shared", _PLAYGROUND / "132_bucket_answer_table" / "scripts",
           _PLAYGROUND / "239_table_vs_fair_live" / "scripts", _PLAYGROUND / "145_table_vs_live_occlusion" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
import bucket_answer_core as Q  # noqa: E402  (idea 132's table: keys and the fill; pure functions)
import fair_live_core as FL  # type: ignore # noqa: E402,F401  (idea 239: groups_of, check_bits, previous_view_mask)

PATH_FRAMES = 108
PATHS: Dict[str, float] = {"slow": 0.5, "fast": 2.0}  # degrees of camera rotation per frame

LIVE = "live"
LIVE16 = "live16"
PREV = "live_prev"
PREV2 = "live_prev2"
TABLE = "table"
NW = "live_nw"      # idea 241: never-waiting live culling, one query per group
NW16 = "live_nw16"  # idea 241: never-waiting live culling, one query per 16 groups
NW_ARMS: Tuple[str, ...] = (NW, NW16)
LIVE_TOKENS: Tuple[str, ...] = ("live=live", "live16=live:16", "live_nw=prev", "live_nw16=prev:16")
ARMS: Tuple[str, ...] = ("full", "full_b", LIVE, LIVE16, NW, NW16, PREV, PREV2, TABLE)
UNITS_EXPECTED = 6  # three meshes x two paths

GATE = ("for every path of every mesh of the short run (two camera paths of 108 consecutive frames on each of T100k_1, "
        "T250k_1, T500k_1), with idea 145's tool and timing settings: the pooled A/A control of the frame cost (full_b over "
        "full, summed over the frames, per path over its frames) within 0.25 % of 1 with a bootstrap CI half-width of at most "
        "0.5 % (10000 resamples, seed 20261109), and the pinned inputs and every stage hold. PASS when every path holds these. "
        "The ratios of the table against the never-waiting live cullers live_nw and live_nw16 (the measurement of this "
        "idea), against the mask baselines live_prev and live_prev2, against the faster of the two waiting live cullers, "
        "and the holes of each arm are reported and never gated.")

DECLARED = ("Declared 2026-12-01 by the main session as idea 241 (the owner's answer: build the arm and run), before any "
            "run: idea 240's paths, frames and timing settings, with a copy of winner 145's tool that adds live culling "
            "that never waits for a query (live_nw, live_nw16); the reading rule, fixed here: the table is compared with "
            "the FASTER of live_nw and live_nw16 on each mesh and path; the gate is validity only, the ratios are the "
            "measurement")

GATE_SPEC = GateSpec(
    quantifier="every", unit="path",
    criteria=(Criterion("aa_abs_dev", "<=", 0.0025), Criterion("aa_half_width", "<=", 0.005)),
    quantifier_phrase="for every path of every mesh",
    min_units=UNITS_EXPECTED,
    model_scored=False,
    baseline="the faster of live_nw and live_nw16 (live culling that never waits); also the faster of live and live16, "
             "and the mask baselines live_prev and live_prev2",
    notes="validity only: per path, the pooled A/A control (full_b over full) within 0.25 % of 1 with a half-width of at "
          "most 0.5 %; the ratios and holes are reported")


def split_path_plane(seed: int, span_deg: float, y_max: float) -> Tuple[np.ndarray, np.ndarray]:
    """Start direction u and the in-plane direction v of the arc, from the path seed. The arc u cos t + v sin t for t in
    [0, span] keeps |y| <= y_max (the camera's up axis stays usable). Random draws only here (name starts with split)."""
    rng = np.random.default_rng(int(seed))
    thetas = np.radians(np.linspace(0.0, float(span_deg), 3601))
    for _ in range(10000):
        a = rng.normal(size=3)
        b = rng.normal(size=3)
        u = a / np.linalg.norm(a)
        w = b - float(b @ u) * u
        n = float(np.linalg.norm(w))
        if n < 1e-6:
            continue
        v = w / n
        y = np.cos(thetas) * u[1] + np.sin(thetas) * v[1]
        if float(np.max(np.abs(y))) <= y_max:
            return u, v
    raise ValueError("no arc plane keeps |y| within y_max for this seed")


def path_directions(u: np.ndarray, v: np.ndarray, step_deg: float, frames: int) -> np.ndarray:
    """(frames, 3) unit view directions of the arc: frame k is at angle k x step_deg from u."""
    th = np.radians(float(step_deg) * np.arange(int(frames), dtype=np.float64))
    return np.cos(th)[:, None] * np.asarray(u, np.float64)[None, :] + np.sin(th)[:, None] * np.asarray(v, np.float64)[None, :]


def path_eyes(rig: np.ndarray, distance: float, dirs: np.ndarray) -> np.ndarray:
    return np.asarray(rig, np.float64).reshape(1, 3) + float(distance) * np.asarray(dirs, np.float64)


def nearest_shell(dist: np.ndarray, distances: np.ndarray, rel_tol: float = 1e-3) -> np.ndarray:
    """Shell id (index into the host's distances) of each distance: the nearest, as idea 132's export_masks._nearest.
    ValueError unless each distance sits on a host distance (the table is filled from views at those distances only)."""
    d = np.asarray(dist, np.float64).reshape(-1)
    c = np.asarray(distances, np.float64).reshape(-1)
    shell = np.argmin(np.abs(d[:, None] - c[None, :]), axis=1).astype(np.int64)
    on = np.abs(d - c[shell]) <= rel_tol * c[shell]
    if not on.all():
        raise ValueError("a path frame is not on a host distance; the table is filled from host-distance views only")
    return shell


def poses_text(eyes: np.ndarray, target: np.ndarray, fovy: float, comment: str) -> str:
    """The tool's poses.csv: a comment line, idea 145's header, one row per frame in path order (index = row number).
    Columns as the tool's reader (ReadPosesCsv): px,py,pz eye; tx,ty,tz target (the rig centre); ux,uy,uz up (0,1,0);
    fovy; azimuth_deg = atan2(dz, dx); elevation_deg = asin(dy / r); radius r (the same convention as idea 95's poses.csv)."""
    t = np.asarray(target, np.float64).reshape(3)
    lines = [f"# {comment}", "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"]
    for k, e in enumerate(np.asarray(eyes, np.float64)):
        vec = e - t
        r = float(np.linalg.norm(vec))
        el = float(np.degrees(np.arcsin(vec[1] / r)))
        az = float(np.degrees(np.arctan2(vec[2], vec[0])) % 360.0)
        vals = [f"{x:.9g}" for x in (*e, *t)] + ["0", "1", "0", f"{float(fovy):.9g}", f"{az:.9g}", f"{el:.9g}", f"{r:.9g}"]
        lines.append(f"{k}," + ",".join(vals))
    return "\n".join(lines) + "\n"


def lookup_keep(answers: np.ndarray, dirs: np.ndarray, shells: np.ndarray, mode: str = Q.KEY_MODE) -> Tuple[np.ndarray, np.ndarray]:
    """The table's answer per frame: key = idea 73's cell x band key of (direction, shell) (idea 132's Q.view_keys), then
    answers[key]. Returns (keep (frames, G) uint8, keys (frames,)). ValueError on a non-binary answer."""
    keys = np.asarray(Q.view_keys({"direction": np.asarray(dirs, np.float64), "shell": np.asarray(shells, np.int64)}, mode),
                      np.int64)
    keep = np.ascontiguousarray(np.asarray(answers, np.uint8)[keys])
    if np.setdiff1d(np.unique(keep), np.asarray([0, 1], np.uint8)).size:
        raise ValueError("table answers must be 0 or 1")
    return keep, keys


def live_prev2_mask(visible: Any) -> np.ndarray:
    """live_prev2, the tool's mask format (frames x G uint8, 1 = draw): row k = visible[k-1] OR visible[k-2]. Row 0 and
    row 1 have fewer than two previous frames: row 0 = visible[0], row 1 = visible[0]."""
    v = np.asarray(visible, np.uint8)
    if v.ndim != 2 or v.shape[0] < 1:
        raise ValueError("visible must be a non-empty (frames x groups) array")
    out = np.empty_like(v)
    out[0] = v[0]
    if v.shape[0] > 1:
        out[1] = v[0]
    if v.shape[0] > 2:
        out[2:] = v[1:-1] | v[:-2]
    return np.ascontiguousarray(out)


def holes_against(visible: Any, mask: Any) -> np.ndarray:
    """Per frame, the groups visible on that frame (the live culler's result) that the mask does not draw. int64."""
    v = np.asarray(visible, np.uint8)
    m = np.asarray(mask, np.uint8)
    if v.shape != m.shape:
        raise ValueError(f"visible {v.shape} and mask {m.shape} differ")
    return np.count_nonzero((v == 1) & (m == 0), axis=1).astype(np.int64)
