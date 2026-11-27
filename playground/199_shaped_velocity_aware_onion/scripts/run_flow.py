"""Idea 199 -- shaped, velocity-aware onion cache. STEP 1: the count (a measurement; nothing is trained, nothing is timed).

  run_all.bat --quick     one mesh per size tier, 4 anchors, one seed, 2 views per path: wiring only, never a result
  run_all.bat --full      every mesh, 36 anchors, 3 seeds, every view of 180's held paths (--full is required)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 07_summary):
  source    every file read from another idea is pinned; 101's rig and unit; 165's frozen zone; 180's layer-1 store
            (K and ring) and 149's tool arguments
  probes    per mesh: 36 anchors (rows of 149's held views); per anchor the probes of six directions (sideways and
            radial, 10 steps each: 0.005 to 2.56) and four sideways diagonals (10 steps); 12 path-created points; every replay frame
            of 180's held paths. One pose CSV and one registry per mesh.
  truth     idea 149's tool, labels mode, ONE call per mesh over every pose of that mesh: visible pixels per part
  anchors   idea 149's tool, infer mode, ONE call per mesh and seed over the anchors, the path-check points and the
            replay frames; the stored answer is kept as packed hidden bits (logits deleted)
  reaches   per anchor, seed and margin: the own wrongly hidden share, the raw ladder reaches, the guarded reaches
            (diagonal guard), the medians per band, the path-created check
  replay    untimed replay on 180's held paths: winner 180's own rule (K 1, ring, arc2 prefetch, from its trace), a
            2 degree zone at capacity 4 (LRU), plane arms at capacity 4, momentum arms, the even-zone reference per shaped arm
  summary   the go rule per tier (raw reaches, worst seed), the validity gate, summary.md

The verdict is validity only. The go / no-go read-out is printed in summary.md and never decides the verdict.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

sys.dont_write_bytecode = True  # no __pycache__ in idea 149's or 180's folders or here

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (_shared, read only)
import shape_core as SC  # noqa: E402  (this idea's pure helpers)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "shaped_onion.json").read_text(encoding="utf-8"))
CFG_SHA = fc.sha256_file(IDEA / "configs" / "shaped_onion.json")  # in PARAMS.common: a config-only change is not resumed
TOOL = REPO / CFG["tool"]
DIRS = SC.DIRS
RADIAL = SC.RADIAL
STEPS_SIDE = tuple(float(s) for s in CFG["ladder"]["steps_sideways"])
STEPS_RAD = tuple(float(s) for s in CFG["ladder"]["steps_radial"])
BOUND_UNITS = float(CFG["ladder"]["bounding_radius_units"])
QUADS = tuple((str(a), str(b)) for a, b in CFG["diagonal"]["quadrants"])
SHRINK = float(CFG["diagonal"]["shrink_margin"])
MARGINS = tuple(float(m) for m in CFG["margins_pct_points"])
GO_MARGIN = float(CFG["go_margin_pct_points"])
GO_THRESHOLD = float(CFG["go_rule"]["threshold"])
CAP_LIMIT = float(CFG["capped"]["limit_share"])
EDGES = tuple(float(e) for e in CFG["bands"]["edges_units"])
BAND_NAMES = list(CFG["bands"]["names"])
UP = tuple(float(v) for v in CFG["frustum"]["up"])
FOVY = float(CFG["frustum"]["fovy_deg"])
FRAMES = int(CFG["replay"]["frames_per_view"])
SPEEDS = list(CFG["replay"]["speeds_deg_per_frame"].items())  # (label, file name)
ARMS_CFG = CFG["arms"]
CAPACITY = int(ARMS_CFG["store_capacity"])
ZONE_GRID = tuple(float(z) for z in ARMS_CFG["even_zone_grid_deg"])
SPHERE_ZONE = float(ARMS_CFG["sphere"]["zone_deg"])
SPHERE_SHELLS = float(ARMS_CFG["sphere"]["shells_per_octave"])
EVEN_BASES = ("shaped", "shaped_leave1.2", "shaped_momentum_lead1", "shaped_momentum_lead4")
MESH_TIER = {m: t for t, ms in CFG["tiers"].items() for m in ms}
MESH_ORDER = [m for ms in CFG["tiers"].values() for m in ms]
ALL_MESHES = list(MESH_ORDER)
PART_RECORD_BYTES = 48  # idea 149's PART_DTYPE: 16 + 16 + 4 + 4 + 4 + 4
DECLARED = ("MEASUREMENT ONLY. PASS means the count is valid, never a win. The go / no-go read-out of the lopsidedness "
            "rule is reported in summary.md and never decides the verdict.")
GATE = (
    "Idea 199 count validity gate (measurement only, step 1). Validity: for every run (one per mesh and seed), the pins "
    "match, every replay path of 180's held paths is replayed on all of its frames for every arm, the labels and the "
    "stored answers cover every pose the flow asked for, and every wrongly hidden share lies between 0 and 1. The raw "
    "reach ratios, the go rule per tier (worst seed; a censored radial reach gives only an upper bound and needs the "
    "cautious ratio at least 2), the guarded reaches, the stale shares, the coverage volumes and the path-point check "
    "are reported in the detail and never decide the verdict. PASS means the count is valid, never a win."
)
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1), Criterion("finished", "==", 1), Criterion("covered", "==", 1),
              Criterion("shares_in_unit", "==", 1)),
    quantifier_phrase="for every run",
    min_units=1,
    model_scored=False,
    baseline="none: the count is checked for validity only",
    notes="validity of the count only; reaches, ratios, stale shares and the path-point check are reported, never gated",
)

PATH_DIR = REPO / "winning_ideas" / "_output" / "180_two_layer_prefetch_onion" / "full" / "05_paths"
RULE180 = REPO / "winning_ideas" / "180_two_layer_prefetch_onion" / "scripts"
CFG180 = REPO / "winning_ideas" / "180_two_layer_prefetch_onion" / "configs" / "two_layer.json"
HELD_DIR = REPO / "playground" / "_output" / "149_gpu_resident_visibility" / "full" / "03_labels"
POSES95 = REPO / "playground" / "_output" / "95_occlusion_mesh_size_tiers" / "full" / "05_costs"
NETS = REPO / "playground" / "_output" / "149_gpu_resident_visibility" / "full" / "05_export"
STATE101 = REPO / "playground" / "_output" / "101_occlusion_query_skip" / "full" / "state.json"
CFG149 = REPO / "playground" / "149_gpu_resident_visibility" / "configs" / "gpu_resident_visibility.json"
CFG165 = REPO / "playground" / "165_configurable_onion_cache" / "configs" / "configurable_onion_cache.json"
VIS_CORE = REPO / "playground" / "149_gpu_resident_visibility" / "scripts" / "visibility_core.py"

_MEM: Dict[str, Any] = {}


# -- stage plumbing (as idea 200) -------------------------------------------------------------------------------------

def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout. Past the limit the stage is a step failure."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # handed back to the caller unchanged
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        t0 = time.perf_counter()
        out = with_timeout(name, lambda: body(ctx), limit(name))
        (ctx.stage_dir / "elapsed.json").write_text(
            json.dumps({"stage": name, "seconds": round(time.perf_counter() - t0, 2)}), encoding="utf-8")
        return out
    return Stage(name, fn, doc)


def run_tool(cmd: Sequence[Any], log: Path, timeout_s: float, label: str) -> float:
    """Run idea 149's tool with its own timeout. Past the timeout, only that process and its children are killed
    (taskkill /T /F on that pid on Windows) and the step fails. Returns the seconds the call took."""
    argv = [str(c) for c in cmd]
    t0 = time.perf_counter()
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    try:
        out, _ = proc.communicate(timeout=float(timeout_s))
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, text=True)
        else:
            proc.kill()
        proc.communicate()
        raise fc.StepFailed(f"{label}: the tool passed its {timeout_s:.0f} s limit; pid {proc.pid} and its children "
                            "were killed")
    dt = time.perf_counter() - t0
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(out or "", encoding="utf-8")
    tail = "\n".join((out or "").strip().splitlines()[-6:])
    if tail:
        print(tail, flush=True)
    print(f"  {label}: exit {proc.returncode} ({dt:.1f} s)", flush=True)
    if proc.returncode != 0:
        raise fc.StepFailed(f"{label}: command failed with exit {proc.returncode}")
    return dt


def _tool_calls_write(ctx: Context, calls: List[Dict[str, Any]]) -> None:
    (ctx.stage_dir / "tool_calls.json").write_text(json.dumps(calls, indent=2), encoding="utf-8")


# -- pins and loaders -------------------------------------------------------------------------------------------------

def pin_problems(pins: Dict[str, str]) -> Tuple[List[str], List[str]]:
    """(unpinned, bad): an empty pin is unpinned (INCOMPLETE); a changed file is bad (ERROR)."""
    unpinned: List[str] = []
    bad: List[str] = []
    for rel, want in pins.items():
        path = REPO / rel
        want = str(want).strip()
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            bad.append(f"{rel} is missing")
        else:
            got = fc.sha256_file(path)
            if got != want:
                bad.append(f"{rel} is {got}, pinned {want}")
    return unpinned, bad


def _find_pairs(obj: Any, a: str, b: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if isinstance(obj, dict):
        if a in obj and b in obj:
            out.append(obj)
        for v in obj.values():
            out += _find_pairs(v, a, b)
    elif isinstance(obj, list):
        for v in obj:
            out += _find_pairs(v, a, b)
    return out


def _find_key(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find_key(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key(v, key)
            if r is not None:
                return r
    return None


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise fc.StepFailed(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses in the loaded file look their module up by name
    spec.loader.exec_module(mod)
    return mod


def _V() -> Any:
    """Idea 149's visibility_core by path (read only): unpack_weights and zcut."""
    if "V" not in _MEM:
        _MEM["V"] = _load_module("visibility_core_149_for_199", VIS_CORE)
    return _MEM["V"]


def _tlc() -> Any:
    """Winner 180's two-layer rule module by path (read only). It imports predict_rule from its own folder, which is
    appended to the path (both files are pinned)."""
    if "tlc" not in _MEM:
        if str(RULE180) not in sys.path:
            sys.path.append(str(RULE180))
        _MEM["tlc"] = _load_module("two_layer_rule_180_for_199", RULE180 / "two_layer_rule.py")
    return _MEM["tlc"]


def mesh_info(mesh: str) -> Dict[str, Any]:
    """Rig centre, unit radius and tool mesh arguments of one mesh, from idea 101's state (its source stage)."""
    state = json.loads(STATE101.read_text(encoding="utf-8"))
    m = state["stages"]["source"]["outputs"]["meshes"][mesh]
    return {"rig": np.asarray(m["rig_centre"], float), "unit": float(m["unit_radius"]),
            "mesh_args": [str(a) for a in m["mesh_args"]]}


def tool_common(mesh_args: List[str], rig: np.ndarray, unit: float) -> List[str]:
    t = CFG["tool_common"]
    return [*mesh_args, "--max-group", str(int(t["max_group"])),
            "--rig", ",".join(f"{v:.9g}" for v in rig), "--unit", f"{unit:.9g}",
            "--width", str(int(t["width"])), "--height", str(int(t["height"])),
            "--hiz-base", str(int(t["hiz_base"])), "--hiz-levels", str(int(t["hiz_levels"]))]


def read_poses95(mesh: str) -> Dict[int, Tuple[np.ndarray, np.ndarray, np.ndarray, float]]:
    """Idea 95's pose table of one mesh: index -> (eye, target, up, fovy)."""
    out: Dict[int, Tuple[np.ndarray, np.ndarray, np.ndarray, float]] = {}
    with (POSES95 / mesh / "poses.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(ln for ln in fh if not ln.startswith("#")):
            out[int(row["index"])] = (np.array([float(row[k]) for k in ("px", "py", "pz")]),
                                      np.array([float(row[k]) for k in ("tx", "ty", "tz")]),
                                      np.array([float(row[k]) for k in ("ux", "uy", "uz")]),
                                      float(row["fovy"]))
    return out


def read_held(mesh: str) -> List[int]:
    return [int(x) for x in (HELD_DIR / mesh / "held_rows.txt").read_text(encoding="utf-8").split()]


def read_path_views(path: Path) -> List[Tuple[int, np.ndarray]]:
    """180's held path file: lines 'view,frame,x,y,z' (no rig line). Returns [(view, eyes (frames, 3))] in file order."""
    views: Dict[int, Dict[int, List[float]]] = {}
    order: List[int] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("view"):
                continue
            v, k, x, y, z = s.split(",")
            v, k = int(v), int(k)
            if v not in views:
                views[v] = {}
                order.append(v)
            views[v][k] = [float(x), float(y), float(z)]
    out: List[Tuple[int, np.ndarray]] = []
    for v in order:
        frames = views[v]
        if sorted(frames) != list(range(FRAMES)):
            raise fc.StepFailed(f"{path.name}: view {v} does not hold frames 0 to {FRAMES - 1}")
        out.append((v, np.asarray([frames[k] for k in range(FRAMES)], float)))
    return out


def zc_of(mesh: str, seed: int) -> float:
    """The logit below which the stored network hides a part: idea 149's zcut of its hide threshold."""
    key = ("zc", mesh, int(seed))
    if key not in _MEM:
        blob = (NETS / mesh / f"seed{seed}_all.x149net").read_bytes()
        net = _V().unpack_weights(blob)
        _MEM[key] = float(_V().zcut(float(net["hide_threshold"])))
    return _MEM[key]


def load_counts(meta: Dict[str, Any]) -> np.ndarray:
    n, p = int(meta["rows"]), int(meta["parts"])
    a = np.fromfile(meta["counts"], np.uint32)
    if a.size != n * p:
        raise fc.StepFailed(f"counts of {meta['counts']} hold {a.size} values, expected {n} x {p}")
    return a.reshape(n, p)


def load_hidden(meta: Dict[str, Any]) -> Tuple[np.ndarray, Dict[int, int]]:
    """The stored answers as hidden flags (rows x parts, bool) and the pose row -> position map."""
    rows = [int(r) for r in json.loads(Path(meta["rows_file"]).read_text(encoding="utf-8"))]
    shape = (len(rows), int(meta["parts"]))
    packed = np.load(meta["hidden"])
    return SC.unpack_bits(packed, shape), {r: i for i, r in enumerate(rows)}


def _jload(path: Any) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# -- 01 source ------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    pins: Dict[str, str] = CFG["pins"]
    missing = [rel for rel in pins if not (REPO / rel).is_file()]
    if missing:
        raise Incomplete(f"not set up: {len(missing)} input(s) missing, for example {missing[0]}")
    unpinned, bad = pin_problems(pins)
    if bad:
        raise fc.StepFailed("pinned files changed: " + "; ".join(bad[:6]))
    if unpinned:
        raise Incomplete("the run is not set up: " + "; ".join(unpinned[:6]) + f" (and {max(0, len(unpinned) - 6)} more)")
    cfg165 = json.loads(CFG165.read_text(encoding="utf-8"))
    if not any(float(d["zone_deg"]) == 2.0 and float(d["shells_per_octave"]) == 2.0
               for d in _find_pairs(cfg165, "zone_deg", "shells_per_octave")
               if not isinstance(d["zone_deg"], list)):
        raise fc.StepFailed("165's configured zone and shells differ from winner 180's 2 degrees and 2.0 shells")
    cfg180 = json.loads(CFG180.read_text(encoding="utf-8"))
    v2 = cfg180["v2_setting"]
    if int(v2["K"]) != 1 or v2["store"] != "ring" or float(v2["zone_deg"]) != SPHERE_ZONE:
        raise fc.StepFailed(f"180's winner store is K {v2['K']}, {v2['store']}; expected K 1, ring, zone 2")
    if int(cfg180["onion_setting"]["K"]) != CAPACITY:
        raise fc.StepFailed(f"180 records winner 165's tuned K as {cfg180['onion_setting']['K']}; this flow uses {CAPACITY}")
    grad = (REPO / "winning_ideas" / "165_configurable_onion_cache" / "GRADUATION.md").read_text(encoding="utf-8")
    if "4 anchors" not in grad:
        raise fc.StepFailed("165's GRADUATION.md no longer records its tuned setting of 4 anchors")
    cfg149 = json.loads(CFG149.read_text(encoding="utf-8"))
    for k, v in CFG["tool_common"].items():
        got = _find_key(cfg149, k)
        if got is None:
            raise fc.StepFailed(f"149's config has no {k}")
        if float(got) != float(v):
            raise fc.StepFailed(f"149's {k} is {got}, this idea passes {v}")
    for m in ctx.p["meshes"]:
        mesh_info(m)  # raises if 101's state has no entry
    print(f"  {len(pins)} pinned inputs; 165's tuned capacity {CAPACITY} and 180's winner store (K 1, ring) and 149's tool "
          "arguments agree", flush=True)
    return {"pins_match": True, "pins_n": len(pins)}


# -- 02 probes ------------------------------------------------------------------------------------------------------

def probe_block(eye: np.ndarray, tgt: np.ndarray, up: np.ndarray, fov: float, rig: np.ndarray, radius: float,
                add: Callable) -> Dict:
    """Rows of one anchor's probes. axis[direction][step] and diag['right-up'][step] are row numbers in the pose CSV,
    or None for a radial probe whose camera would stand inside the bounding sphere (not rendered: a failed step)."""
    pe = SC.probe_eyes(eye, rig, up, STEPS_SIDE, STEPS_RAD, QUADS)
    axis: Dict[str, List[Optional[int]]] = {}
    for n in DIRS:
        rows_n: List[Optional[int]] = []
        for e in pe["axis"][n]:
            if n in RADIAL and SC.inside_bounding(e, rig, radius):
                rows_n.append(None)
            else:
                rows_n.append(add(e, tgt, up, fov))
        axis[n] = rows_n
    diag = {k: [add(e, tgt, up, fov) for e in pe["diag"][k]] for k in pe["diag"]}
    return {"axis": axis, "diag": diag}


WINNER_FIELDS = ("K", "zone_deg", "shells_per_octave", "store", "mode", "lead", "split", "share", "margin",
                 "use_accel", "keep_retired", "window", "min_outcomes", "sleep_frames", "miss_ahead", "wide_steps",
                 "zone_max_deg", "chain", "chain_frames", "same_frame", "retire_miss")


def winner_config() -> Any:
    """Winner 180's rule configuration exactly as its configs/two_layer.json records it (v2_setting and layer2; see
    SC.winner_fields). Built with the rule's own dataclass, which validates it."""
    c180 = json.loads(CFG180.read_text(encoding="utf-8"))
    fields = SC.winner_fields(c180["v2_setting"], c180["layer2"], WINNER_FIELDS)
    return _tlc().TwoLayerConfig(**fields)


def winner_trace(eyes: np.ndarray, rig: np.ndarray, unit: float) -> List[Tuple[bool, Any, Any, List[Tuple[float, ...]]]]:
    """Winner 180's rule on one path (one cold pass from frame 0). Per frame: (hit, served eye key, layer-1 miss eye
    key or None, prefetch eye keys started in that frame). A hit is a frame with no layer-1 network run; the served
    eye is the stored point that held the frame (for a spare or a retired list, the point that was promoted)."""
    T = _tlc()
    cache = T.TwoLayerCache(winner_config(), tuple(float(v) for v in rig), float(unit))
    out: List[Tuple[bool, Any, Any, List[Tuple[float, ...]]]] = []
    for f in range(eyes.shape[0]):
        e = tuple(float(v) for v in eyes[f])
        r = cache.step(e, f)
        hit = int(r["runs"]) == 0
        key_here = tuple(float(v) for v in cache.eye[r["slot"]])
        served = key_here if hit else None
        miss = None if hit else key_here
        pf = [tuple(float(v) for v in a) for a in r["anchors"]]
        out.append((hit, served, miss, pf))
    return out


def split_sample_rng(block: str, mesh: str) -> Any:
    """The seeded generator that picks which held views are anchors, or which path frames are checked (a split of the
    views by a fixed seed and the mesh's index; no measured value is drawn)."""
    return np.random.default_rng([int(CFG[block]["sample_seed"]), MESH_ORDER.index(mesh)])


def body_probes(ctx: Context) -> Dict[str, Any]:
    P = ctx.p
    stage = ctx.stage_dir
    reg_paths: Dict[str, str] = {}
    pose_csvs: Dict[str, str] = {}
    for mesh in P["meshes"]:
        info = mesh_info(mesh)
        rig, unit = info["rig"], info["unit"]
        radius = BOUND_UNITS * unit
        poses = read_poses95(mesh)
        held = read_held(mesh)
        rows: List[Tuple[Any, Any, Any, float]] = []

        def add(e: Any, t: Any, u: Any, fv: float) -> int:
            rows.append((np.asarray(e, float), np.asarray(t, float), np.asarray(u, float), float(fv)))
            return len(rows) - 1

        rng = split_sample_rng("anchors", mesh)
        k = min(int(P["anchors"]), len(held))
        pick = sorted(int(i) for i in rng.choice(len(held), size=k, replace=False))
        anchors: List[Dict[str, Any]] = []
        for i in pick:
            r = held[i]
            eye, tgt, up, fv = poses[r]
            ent = {"row": add(eye, tgt, up, fv), "eye": eye.tolist(), "dist_units": SC.distance(eye, rig) / unit}
            ent.update(probe_block(eye, tgt, up, fv, rig, radius, add))
            anchors.append(ent)
        # the replay frames of 180's held paths (every view of each speed file; quick mode: the first views)
        paths: Dict[str, List[Dict[str, Any]]] = {}
        for speed, fname in SPEEDS:
            recs = read_path_views(PATH_DIR / mesh / fname)
            if P["views"] is not None:
                recs = recs[:int(P["views"])]
            paths[speed] = []
            for v, eyes in recs:
                frows = [add(eyes[f], rig, UP, FOVY) for f in range(FRAMES)]
                paths[speed].append({"view": v, "rows": frows, "eyes": eyes.tolist()})
        # path-created points: a seeded draw of replay frames, probed exactly
        flat = [(sp, i, f) for sp in paths for i in range(len(paths[sp])) for f in range(FRAMES)]
        rng_pc = split_sample_rng("path_check", mesh)
        pc_n = min(int(P["pathcheck"]), len(flat))
        pathcheck: List[Dict[str, Any]] = []
        for j in sorted(int(x) for x in rng_pc.choice(len(flat), size=pc_n, replace=False)):
            sp, i, f = flat[j]
            rec = paths[sp][i]
            eye = np.asarray(rec["eyes"][f], float)
            ent = {"row": rec["rows"][f], "eye": eye.tolist(), "dist_units": SC.distance(eye, rig) / unit,
                   "speed": sp, "view": rec["view"], "frame": f}
            ent.update(probe_block(eye, rig, np.asarray(UP), FOVY, rig, radius, add))
            pathcheck.append(ent)
        # winner 180's own rule on each replay path: its decisions depend on eyes only, so the trace is pure Python.
        # Every eye where it runs the network (a layer-1 miss, a prefetch) gets a pose row for the tool.
        row_of: Dict[Tuple[float, ...], int] = {}
        winner_rows: List[int] = []

        def row_for(key: Tuple[float, ...]) -> int:
            if key not in row_of:
                row_of[key] = add(np.asarray(key, float), rig, UP, FOVY)
                winner_rows.append(row_of[key])
            return row_of[key]

        for sp in paths:
            for rec in paths[sp]:
                trace = winner_trace(np.asarray(rec["eyes"], float), rig, unit)
                w_hit, w_srow, w_mrow, w_pf = [], [], [], []
                for hit, served, miss_key, pf_keys in trace:
                    if miss_key is not None:
                        row_for(miss_key)
                    for k in pf_keys:
                        row_for(k)
                    w_hit.append(bool(hit))
                    if hit:
                        if served not in row_of:
                            raise fc.StepFailed(f"{mesh}: a winner hit serves an eye the rule never ran")
                        w_srow.append(row_of[served])
                    else:
                        w_srow.append(-1)
                    w_mrow.append(row_of[miss_key] if miss_key is not None else -1)
                    w_pf.append(len(pf_keys))
                rec["winner"] = {"hit": w_hit, "served_row": w_srow, "miss_row": w_mrow, "prefetch": w_pf}
        csv_path = stage / f"poses_{mesh}.csv"
        n = SC.write_pose_csv(csv_path, rows)
        all_path_rows = [r for sp in paths for rec in paths[sp] for r in rec["rows"]]
        reg = {"mesh": mesh, "tier": MESH_TIER[mesh], "rig": rig.tolist(), "unit": unit, "n_rows": n,
               "anchors": anchors, "pathcheck": pathcheck, "paths": paths,
               "anchor_rows": [a["row"] for a in anchors], "pathcheck_rows": [p["row"] for p in pathcheck],
               "path_rows": all_path_rows, "winner_rows": winner_rows}
        reg_file = stage / f"registry_{mesh}.json"
        reg_file.write_text(json.dumps(reg), encoding="utf-8")
        reg_paths[mesh] = str(reg_file)
        pose_csvs[mesh] = str(csv_path)
        print(f"  {mesh}: {len(anchors)} anchors, {len(pathcheck)} path-created points, "
              f"{len(all_path_rows)} replay frames, {n} poses", flush=True)
    return {"registry": reg_paths, "pose_csv": pose_csvs}


# -- 03 truth -------------------------------------------------------------------------------------------------------

def body_truth(ctx: Context) -> Dict[str, Any]:
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built")
    stage = ctx.stage_dir
    calls: List[Dict[str, Any]] = []
    truth: Dict[str, Dict[str, Any]] = {}
    for mesh in ctx.p["meshes"]:
        reg = _jload(ctx.out["registry"][mesh])
        info = mesh_info(mesh)
        n = int(reg["n_rows"])
        rows_file = stage / f"{mesh}_truth_rows.txt"
        rows_file.write_text("".join(f"{i}\n" for i in range(n)), encoding="utf-8")
        prefix = stage / f"{mesh}_truth"
        cmd = [TOOL, "--mode", "labels", *tool_common(info["mesh_args"], info["rig"], info["unit"]),
               "--poses", ctx.out["pose_csv"][mesh], "--rows", rows_file, "--out", prefix]
        dt = run_tool(cmd, stage / f"{mesh}_truth.log", limit("truth"), f"{mesh} labels")
        calls.append({"stage": "truth", "mesh": mesh, "mode": "labels", "rows": n, "seconds": round(dt, 2)})
        Path(f"{prefix}_flags.bin").unlink(missing_ok=True)  # not used by this count
        parts_path = Path(f"{prefix}_parts.bin")
        parts_bytes = parts_path.stat().st_size
        if parts_bytes % PART_RECORD_BYTES:
            raise fc.StepFailed(f"{mesh}: the tool's parts file is not whole 48-byte records")
        p = parts_bytes // PART_RECORD_BYTES
        counts = Path(f"{prefix}_counts.bin")
        if counts.stat().st_size != n * p * 4:
            raise fc.StepFailed(f"{mesh}: counts file has {counts.stat().st_size} bytes, expected {n} x {p} x 4")
        truth[mesh] = {"counts": str(counts), "parts": p, "rows": n}
    _tool_calls_write(ctx, calls)
    return {"truth": truth}


# -- 04 anchors (the stored answers, kept as packed bits) ----------------------------------------------------------

def body_anchors(ctx: Context) -> Dict[str, Any]:
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built")
    stage = ctx.stage_dir
    calls: List[Dict[str, Any]] = []
    infer: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for mesh in ctx.p["meshes"]:
        reg = _jload(ctx.out["registry"][mesh])
        info = mesh_info(mesh)
        rows = sorted(set(reg["anchor_rows"]) | set(reg["pathcheck_rows"]) | set(reg["path_rows"])
                      | set(reg["winner_rows"]))
        rows_json = stage / f"{mesh}_infer_rows.json"
        rows_json.write_text(json.dumps(rows), encoding="utf-8")
        rows_txt = stage / f"{mesh}_infer_rows.txt"
        rows_txt.write_text("".join(f"{r}\n" for r in rows), encoding="utf-8")
        p = int(ctx.out["truth"][mesh]["parts"])
        infer[mesh] = {}
        for seed in ctx.p["seeds"]:
            net = NETS / mesh / f"seed{seed}_all.x149net"
            prefix = stage / f"{mesh}_s{seed}"
            cmd = [TOOL, "--mode", "infer", *tool_common(info["mesh_args"], info["rig"], info["unit"]),
                   "--poses", ctx.out["pose_csv"][mesh], "--rows", rows_txt, "--weights", net, "--out", prefix]
            dt = run_tool(cmd, stage / f"{mesh}_s{seed}_infer.log", limit("anchors"), f"{mesh} infer seed {seed}")
            calls.append({"stage": "anchors", "mesh": mesh, "mode": f"infer seed {seed}", "rows": len(rows),
                          "seconds": round(dt, 2)})
            logits_path = Path(f"{prefix}_logits.bin")
            if logits_path.stat().st_size != len(rows) * p * 4:
                raise fc.StepFailed(f"{mesh} seed {seed}: logits hold {logits_path.stat().st_size} bytes, expected "
                                    f"{len(rows)} x {p} x 4")
            logits = np.fromfile(logits_path, np.float32).reshape(len(rows), p)
            hidden = logits < zc_of(mesh, seed)  # hidden when the logit is below the zcut
            packed_path = stage / f"{mesh}_s{seed}_hidden.npy"
            np.save(packed_path, SC.pack_bits(hidden))
            logits_path.unlink()  # the packed hidden flags replace the float answers on disk
            infer[mesh][str(seed)] = {"hidden": str(packed_path), "rows_file": str(rows_json), "parts": p,
                                      "shape": [len(rows), p]}
    _tool_calls_write(ctx, calls)
    return {"infer": infer}


# -- 05 reaches -------------------------------------------------------------------------------------------------------

REACH_FIELDS = (["tier", "mesh", "seed", "anchor_view", "margin", "dist_units"]
                + [f"reach_{n}_raw" for n in DIRS] + [f"reach_{n}" for n in DIRS]
                + ["censored_mask", "diagonal_fails", "geometry_fails", "anchor_wrong_pixel_share", "group", "toward_ceiling",
                   "quadrants_shrunk"])


def band_medians(items: Sequence[Tuple[int, Sequence[float], float]]) -> Dict[str, Any]:
    """Per band: the median of each reach in units of the unit radius (reach fraction times distance in units)."""
    by_band: Dict[int, List[List[float]]] = {}
    everything: List[List[float]] = []
    for b, r6, du in items:
        v = [float(x) * float(du) for x in r6]
        by_band.setdefault(int(b), []).append(v)
        everything.append(v)
    return {"all": np.median(np.asarray(everything), axis=0).tolist() if everything else None,
            "by_band": {str(b): np.median(np.asarray(v), axis=0).tolist() for b, v in by_band.items()},
            "count_by_band": {str(b): len(v) for b, v in by_band.items()}}


def body_reaches(ctx: Context) -> Dict[str, Any]:
    stage = ctx.stage_dir
    rows_out: List[Dict[str, Any]] = []
    medians: Dict[str, Dict[str, Any]] = {}
    pathcheck: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []
    for mesh in ctx.p["meshes"]:
        reg = _jload(ctx.out["registry"][mesh])
        C = load_counts(ctx.out["truth"][mesh])
        medians[mesh] = {}
        for seed in ctx.p["seeds"]:
            H, pos = load_hidden(ctx.out["infer"][mesh][str(seed)])
            shares_ok = True
            anchor_items: List[Tuple[int, List[float], List[float], float]] = []   # band, raw, guarded, dist
            n_path = 0
            for group, ents in (("anchor", reg["anchors"]), ("pathcheck", reg["pathcheck"])):
                for e in ents:
                    hid = H[pos[e["row"]]]
                    s0 = SC.wrong_share(hid, C[e["row"]])
                    sax: Dict[str, List[Optional[float]]] = {
                        n: [None if r is None else SC.wrong_share(hid, C[r]) for r in e["axis"][n]] for n in DIRS}
                    sdg = {k: [SC.wrong_share(hid, C[r]) for r in e["diag"][k]] for k in e["diag"]}
                    geom = sum(1 for n in RADIAL for r in e["axis"][n] if r is None)
                    shares_ok = shares_ok and 0.0 <= s0 <= 1.0 and all(
                        x is None or 0.0 <= x <= 1.0 for v in list(sax.values()) for x in v) and all(
                        0.0 <= x <= 1.0 for v in sdg.values() for x in v)
                    band = SC.band_of(e["dist_units"], EDGES)
                    for m in MARGINS:
                        thr = s0 + m / 100.0
                        raw6, cens = [], []
                        for n in DIRS:
                            steps = STEPS_RAD if n in RADIAL else STEPS_SIDE
                            rch, c = SC.reach_from_series(steps, [x is not None and x <= thr for x in sax[n]])
                            raw6.append(rch)
                            cens.append(c)
                        qp = {k: [x <= thr for x in sdg[k]] for k in sdg}
                        fails, guarded6, shr = SC.guard_diagonals(raw6, STEPS_SIDE, qp, QUADS, SHRINK)
                        rows_out.append({
                            "tier": MESH_TIER[mesh], "mesh": mesh, "seed": seed, "anchor_view": e["row"],
                            "margin": m, "dist_units": e["dist_units"],
                            **{f"reach_{n}_raw": raw6[i] for i, n in enumerate(DIRS)},
                            **{f"reach_{n}": guarded6[i] for i, n in enumerate(DIRS)},
                            "censored_mask": SC.censored_mask(cens), "diagonal_fails": fails,
                            "geometry_fails": geom, "anchor_wrong_pixel_share": s0, "group": group,
                            "toward_ceiling": SC.toward_ceiling(e["dist_units"], STEPS_RAD, BOUND_UNITS),
                            "quadrants_shrunk": ";".join(shr)})
                        if m == GO_MARGIN:
                            if group == "anchor":
                                anchor_items.append((band, raw6, guarded6, e["dist_units"]))
                            else:
                                pathcheck.append({"mesh": mesh, "seed": seed, "band": band, "raw6": raw6,
                                                  "dist_units": e["dist_units"]})
                                n_path += 1
            medians[mesh][str(seed)] = {
                "raw": band_medians([(b, r, du) for b, r, _g, du in anchor_items]),
                "guarded": band_medians([(b, g, du) for b, _r, g, du in anchor_items])}
            checks.append({"mesh": mesh, "seed": seed,
                           "covered": int(len(anchor_items) == len(reg["anchors"]) and n_path == len(reg["pathcheck"])),
                           "shares_in_unit": int(shares_ok)})
    # path-point check: raw reaches of the path-created points against the band median of the raw anchor reaches
    devs: List[float] = []
    for p in pathcheck:
        med = medians[p["mesh"]][str(p["seed"])]["raw"]
        ref = med["by_band"].get(str(p["band"]), med["all"])
        for i, r in enumerate(p["raw6"]):
            u = float(r) * p["dist_units"]
            m_u = float(ref[i]) if ref is not None else float("nan")
            devs.append(abs(u - m_u) / m_u if m_u > 0 else float("nan"))
    devs_a = np.asarray(devs, float)
    have = bool(np.isfinite(devs_a).any())
    pc_summary = {"points": len(pathcheck),
                  "deviation_median": float(np.nanmedian(devs_a)) if have else None,
                  "deviation_p90": float(np.nanpercentile(devs_a, 90)) if have else None,
                  "reference": "raw band medians of the anchors at the 1-point margin, same mesh and seed"}
    med_file = stage / "medians.json"
    med_file.write_text(json.dumps(medians, indent=1), encoding="utf-8")
    pc_file = stage / "pathcheck.json"
    pc_file.write_text(json.dumps(pc_summary, indent=1), encoding="utf-8")
    checks_file = stage / "checks.json"
    checks_file.write_text(json.dumps(checks, indent=1), encoding="utf-8")
    csv_file = stage / "reaches.csv"
    with csv_file.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=REACH_FIELDS)
        w.writeheader()
        for r in rows_out:
            w.writerow(r)
    return {"reaches_csv": str(csv_file), "medians_json": str(med_file), "pathcheck_json": str(pc_file),
            "checks_json": str(checks_file), "reach_rows": len(rows_out)}


# -- 06 replay (untimed numpy and the pinned winner-180 rule) ---------------------------------------------------------

def zone_arm_name(z: float) -> str:
    return "zone2deg_cap4" if float(z) == SPHERE_ZONE else f"zone_{z:g}"


def replay_arms() -> List[Tuple[str, Dict[str, Any]]]:
    arms: List[Tuple[str, Dict[str, Any]]] = [
        ("winner180_rule", {"kind": "winner"}),
        ("zone2deg_cap4", {"kind": "sphere", "zone": SPHERE_ZONE, "shells": SPHERE_SHELLS, "K": CAPACITY,
                           "leave": 1.0, "lead": 0.0}),
    ]
    for name in ("shaped", "shaped_leave1.2", "shaped_momentum_lead1", "shaped_momentum_lead4"):
        a = ARMS_CFG[name]
        arms.append((name, {"kind": "plane", "K": CAPACITY, "leave": float(a["leave_scale"]),
                            "lead": float(a["lead_frames"])}))
    for z in ZONE_GRID:
        if float(z) != SPHERE_ZONE:
            arms.append((zone_arm_name(z), {"kind": "sphere", "zone": float(z), "shells": SPHERE_SHELLS,
                                            "K": CAPACITY, "leave": 1.0, "lead": 0.0}))
    return arms


def replay_winner(wins: Dict[str, Any], rows: List[int], cnt: np.ndarray, H: np.ndarray, pos: Dict[int, int]) -> Dict[str, float]:
    """Winner 180's rule on one path, from the trace recorded in the probes stage. A hit serves the answer of the
    stored eye that held the frame (its served row); stale and own shares are counted on hit frames. Prefetch runs
    (network runs at predicted eyes) are counted as network work beside the layer-1 misses."""
    F = len(rows)
    hits = misses = 0
    wrong = own = vis_sum = 0.0
    prefetch = 0
    for f in range(F):
        c = cnt[f].astype(np.int64)
        vis = c > 0
        prefetch += int(wins["prefetch"][f])
        if wins["hit"][f]:
            hits += 1
            srow = int(wins["served_row"][f])
            wrong += float(c[H[pos[srow]] & vis].sum())
            own += float(c[H[pos[rows[f]]] & vis].sum())
            vis_sum += float(c[vis].sum())
        else:
            misses += 1
    return {"frames": F, "hits": hits, "misses": misses, "wrong": wrong, "own": own, "vis": vis_sum,
            "lead_out": 0, "lead_checked": 0, "prefetch": prefetch}


def replay_path(eyes: np.ndarray, cnt: np.ndarray, masks: np.ndarray, arm: Dict[str, Any], rig: np.ndarray,
                unit: float, med: Dict[str, Any], up: Tuple[float, float, float]) -> Dict[str, float]:
    """One cache of K slots (first empty slot, then least recently used: winner 165's order), one path. A miss stores a
    cached point at the frame's eye with the network answer there (masks[f]) and, for plane arms, the per-band median
    guarded reach of the mesh and seed. A hit is decided on the current eye: the held point is tested first with the
    leave scale, the others with 1. Momentum arms only choose the holder among containing points (lead point).
    Stale wrongly hidden pixels are counted on hit frames; the network's own answer at the same frames is counted too."""
    F = eyes.shape[0]
    K = int(arm["K"]) if arm.get("K") else F
    plane = arm["kind"] == "plane"
    momentum = float(arm["lead"]) > 0.0
    filled = np.zeros(K, bool)
    E = np.zeros((K, 3))
    M = np.zeros((K, 3, 3))
    D = np.ones(K)
    INV = np.ones((K, 6))
    SRC = np.full(K, -1)
    held = -1
    used = np.full(K, -1, np.int64)   # last-use clock per slot (winner 165's lru)
    clock = 0
    hits = misses = 0
    wrong = own = vis_sum = 0.0
    lead_out = lead_checked = 0
    for f in range(F):
        e = eyes[f]
        prev = eyes[f - 1] if f > 0 else None
        lead_pt = SC.lead_point(e, prev, arm["lead"])
        idx = -1
        sel = np.flatnonzero(filled)
        if sel.size:
            hp = int(np.flatnonzero(sel == held)[0]) if (held >= 0 and filled[held]) else -1
            lead_in = None
            if plane:
                scale = np.ones(sel.size)
                if hp >= 0:
                    scale[hp] = float(arm["leave"])
                inside = SC.plane_values(SC.frac_many(e, E[sel], M[sel], D[sel]), INV[sel], scale) <= 1.0 + 1e-12
                if momentum:
                    lead_in = SC.plane_values(SC.frac_many(lead_pt, E[sel], M[sel], D[sel]), INV[sel],
                                              scale) <= 1.0 + 1e-12
                    lead_checked += 1
                    if not bool(lead_in.any()):
                        lead_out += 1
            else:
                inside = SC.sphere_inside_many(e, E[sel], rig, arm["zone"], arm["shells"])
            pos = SC.pick_holder(inside, hp, lead_in, E[sel], e)
            if pos >= 0:
                idx = int(sel[pos])
        c = cnt[f].astype(np.int64)
        vis = c > 0
        if idx >= 0:
            hits += 1
            held = idx
            clock += 1
            used[idx] = clock
            wrong += float(c[masks[SRC[idx]] & vis].sum())
            own += float(c[masks[f] & vis].sum())
            vis_sum += float(c[vis].sum())
        else:
            misses += 1
            slot = SC.lru_slot(filled, used)
            clock += 1
            used[slot] = clock
            du = SC.distance(e, rig) / unit
            E[slot] = e
            D[slot] = SC.distance(e, rig)
            if plane:
                b = SC.band_of(du, EDGES)
                units = med["by_band"].get(str(b), med["all"])
                M[slot] = SC.frame_matrix(e, rig, up)
                INV[slot] = SC.inverse_reaches(np.asarray(units, float) / du)
            SRC[slot] = f
            filled[slot] = True
            held = slot
    return {"frames": F, "hits": hits, "misses": misses, "wrong": wrong, "own": own, "vis": vis_sum,
            "lead_out": lead_out, "lead_checked": lead_checked}


ACC_KEYS = ("frames", "hits", "misses", "wrong", "own", "vis", "lead_out", "lead_checked", "prefetch")


def body_replay(ctx: Context) -> Dict[str, Any]:
    stage = ctx.stage_dir
    arms = replay_arms()
    acc: Dict[Tuple[str, str, str], Dict[str, float]] = {}
    checks: List[Dict[str, Any]] = []
    for mesh in ctx.p["meshes"]:
        reg = _jload(ctx.out["registry"][mesh])
        C = load_counts(ctx.out["truth"][mesh])
        rig = np.asarray(reg["rig"], float)
        unit = float(reg["unit"])
        tier = MESH_TIER[mesh]
        meds = _jload(ctx.out["medians_json"])[mesh]
        for seed in ctx.p["seeds"]:
            H, pos = load_hidden(ctx.out["infer"][mesh][str(seed)])
            med = meds[str(seed)]["guarded"]
            finished = True
            for speed, _fname in SPEEDS:
                for rec in reg["paths"][speed]:
                    rows = rec["rows"]
                    eyes = np.asarray(rec["eyes"], float)
                    cnt = C[rows]
                    masks = H[[pos[r] for r in rows]]
                    if len(rows) != FRAMES or eyes.shape[0] != FRAMES:
                        finished = False
                    for name, arm in arms:
                        if arm["kind"] == "winner":
                            res = replay_winner(rec["winner"], rows, cnt, H, pos)
                        else:
                            res = replay_path(eyes, cnt, masks, arm, rig, unit, med, UP)
                        a = acc.setdefault((tier, speed, name), {k: 0.0 for k in ACC_KEYS})
                        for k in ACC_KEYS:
                            a[k] += float(res.get(k, 0.0))  # arms without a prefetch layer report none
                        if res["frames"] != FRAMES:
                            finished = False
                    print(f"  {mesh} seed {seed} speed {speed} view {rec['view']} replayed", flush=True)
            checks.append({"mesh": mesh, "seed": seed, "finished": int(finished)})
    # even-zone reference: one per shaped arm, per tier and speed: the LARGEST grid zone whose stale share is at most
    # the shaped arm's share (never above); if even 2 degrees is above, the row says so
    even_info: Dict[Tuple[str, str, str], Tuple[float, str]] = {}

    def stale(tier: str, speed: str, name: str) -> Optional[float]:
        a = acc.get((tier, speed, name))
        return a["wrong"] / a["vis"] if a and a["vis"] > 0 else None

    for tier in CFG["tiers"]:
        for speed, _f in SPEEDS:
            for base in EVEN_BASES:
                target = stale(tier, speed, base)
                if target is None:
                    continue
                z = SC.largest_zone_at_most([(zz, stale(tier, speed, zone_arm_name(zz))) for zz in ZONE_GRID], target)
                if z is not None:
                    note = ""
                else:
                    z = SPHERE_ZONE
                    note = "even 2 degree zone is above this shaped share (no grid zone is at most it)"
                acc[(tier, speed, f"even_wide__{base}")] = dict(acc[(tier, speed, zone_arm_name(z))])
                even_info[(tier, speed, base)] = (z, note)
    rows_out: List[Dict[str, Any]] = []
    for (tier, speed, name), a in sorted(acc.items()):
        fr = a["frames"] or 1.0
        vis = a["vis"]
        st = a["wrong"] / vis if vis > 0 else 0.0
        ow = a["own"] / vis if vis > 0 else 0.0
        zone, note = "", ""
        if name.startswith("even_wide__"):
            zone, note = even_info[(tier, speed, name[len("even_wide__"):])]
        rows_out.append({"tier": tier, "path": speed, "arm": name, "hit_rate": a["hits"] / fr,
                         "runs_per_frame": a["misses"] / fr, "stale_wrong_pixel_share": st,
                         "own_wrong_pixel_share": ow, "excess_over_own": st - ow,
                         "lead_outside_share": (a["lead_out"] / a["lead_checked"]) if a["lead_checked"] else "",
                         "lead_outside_frames": int(a["lead_out"]) if a["lead_checked"] else "",
                         "prefetch_runs_per_frame": a["prefetch"] / fr,
                         "frames": int(a["frames"]), "hits": int(a["hits"]), "misses": int(a["misses"]),
                         "even_zone_deg": zone, "even_zone_note": note})
    fields = ["tier", "path", "arm", "hit_rate", "runs_per_frame", "stale_wrong_pixel_share",
              "own_wrong_pixel_share", "excess_over_own", "lead_outside_share", "lead_outside_frames",
              "prefetch_runs_per_frame", "frames",
              "hits", "misses",
              "even_zone_deg", "even_zone_note"]
    csv_file = stage / "replay.csv"
    with csv_file.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows_out:
            w.writerow(r)
    checks_file = stage / "replay_checks.json"
    checks_file.write_text(json.dumps(checks, indent=1), encoding="utf-8")
    return {"replay_csv": str(csv_file), "replay_checks": str(checks_file), "replay_rows": len(rows_out)}


# -- 07 summary (the deciding stage) -----------------------------------------------------------------------------------

def _f(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if np.isnan(v):
        return "n/a"
    return "inf" if np.isinf(v) and v > 0 else f"{v:.{nd}f}"


def _read(path: str) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _ratio_of_row(r: Dict[str, str], censor_to_max: bool = False) -> float:
    raw = [float(r[f"reach_{n}_raw"]) for n in DIRS]
    if censor_to_max:
        cm = int(r["censored_mask"])
        for i, n in enumerate(DIRS):
            if n in RADIAL and (cm >> i) & 1:
                raw[i] = max(STEPS_RAD)
    return SC.lopsided_ratio(raw)


def _med(vals: Sequence[float]) -> float:
    ok = [float(v) for v in vals if not np.isnan(float(v))]
    return float(np.median(ok)) if ok else float("nan")


def _group_stats(sel: List[Dict[str, str]]) -> Dict[str, Any]:
    """One group of anchor rows (a tier and seed, a band, or all): medians of the declared ratio (the go rule's), of
    sideways over away alone and of sideways over toward alone; the toward ceiling at the group's median distance; the
    share of toward reaches at their geometric ceiling; the capped share per direction."""
    raw = [[float(r[f"reach_{n}_raw"]) for n in DIRS] for r in sel]
    side = [float(np.mean(x[2:])) for x in raw]
    return {"n": len(sel), "shares": SC.capped_shares([int(r["censored_mask"]) for r in sel]),
            "declared": _med([_ratio_of_row(r) for r in sel]),
            "side_away": _med([SC.ratio_pair(sd, x[1]) for sd, x in zip(side, raw)]),
            "side_toward": _med([SC.ratio_pair(sd, x[0]) for sd, x in zip(side, raw)]),
            "ceiling": SC.toward_ceiling(float(np.median([float(r["dist_units"]) for r in sel])), STEPS_RAD, BOUND_UNITS),
            "geo": float(np.mean([abs(x[0] - float(r["toward_ceiling"])) < 1e-12 for x, r in zip(raw, sel)]))}


def body_summary(ctx: Context) -> Dict[str, Any]:
    rep = ctx.root / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    rows = _read(ctx.out["reaches_csv"])
    replay = _read(ctx.out["replay_csv"])
    pc = _jload(ctx.out["pathcheck_json"])
    checks = _jload(ctx.out["checks_json"])
    rchecks = _jload(ctx.out["replay_checks"])
    seeds = [int(s) for s in ctx.p["seeds"]]
    stage_secs: List[Dict[str, Any]] = []
    tool_calls: List[Dict[str, Any]] = []
    for d in sorted(ctx.root.glob("0*_*")):
        if (d / "elapsed.json").is_file():
            stage_secs.append(_jload(d / "elapsed.json"))
        if (d / "tool_calls.json").is_file():
            tool_calls += _jload(d / "tool_calls.json")
    Ls: List[str] = ["# Idea 199, step 1: the count (shaped validity region)", "", DECLARED, "",
                     "The go rule reads the RAW ladder reaches (the diagonal guard only changes the replay). Only ladder "
                     "points on or inside the plane are tested; the diagonals are sideways quadrants only, with no "
                     "radial-sideways diagonals.", ""]
    if ctx.mode == "quick":
        Ls += ["QUICK RUN: one mesh per tier, few anchors, one seed, two views per path. Wiring only, never a result.", ""]
    # the go rule per tier: per seed median of the raw sideways over radial ratio; the worst seed's median is read
    go_tier: Dict[str, Dict[str, Any]] = {}
    Ls += ["## Lopsidedness per tier: raw reaches, median over anchors, per seed (1-point margin)", "",
           "Sideways = mean of left, right, up, down; radial = mean of toward, away. A radial mean of 0 with sideways "
           "above 0 is an infinite ratio (kept). The go rule reads the worst seed's median per tier.", "",
           "| tier | " + " | ".join(f"seed {s}" for s in seeds) + " | worst seed median | anchors | infinite | NaN | "
           "median anchor censored radial | verdict |",
           "|---|" + "---:|" * len(seeds) + "---:|---:|---:|---:|---|"]
    tiers = list(CFG["tiers"].keys())
    for tier in tiers:
        per_seed: Dict[int, float] = {}
        anchors_sel = [r for r in rows if r["tier"] == tier and r["group"] == "anchor"
                       and float(r["margin"]) == GO_MARGIN]
        if not anchors_sel:
            continue
        n_inf = n_nan = 0
        for s in seeds:
            sel = [r for r in anchors_sel if int(r["seed"]) == s]
            vals = [_ratio_of_row(r) for r in sel]
            n_inf += sum(1 for v in vals if np.isinf(v))
            n_nan += sum(1 for v in vals if np.isnan(v))
            ok = [v for v in vals if not np.isnan(v)]
            per_seed[s] = float(np.median(ok)) if ok else float("nan")
        worst_seed = min(seeds, key=lambda s: (np.nan_to_num(per_seed[s], nan=-np.inf)))
        worst = per_seed[worst_seed]
        worst_rows = [r for r in anchors_sel if int(r["seed"]) == worst_seed and not np.isnan(_ratio_of_row(r))]
        median_row = min(worst_rows, key=lambda r: abs(np.nan_to_num(_ratio_of_row(r), posinf=1e300) -
                                                       np.nan_to_num(worst, posinf=1e300))) if worst_rows else None
        censored = False
        if median_row is not None:
            cm = int(median_row["censored_mask"])
            censored = bool((cm >> DIR_I("toward")) & 1 or (cm >> DIR_I("away")) & 1)
        cautious = _ratio_of_row(median_row, censor_to_max=True) if median_row is not None else float("nan")
        tier_pass, verdict = SC.tier_verdict(float(worst), censored, float(cautious), GO_THRESHOLD)
        go_tier[tier] = {"worst": worst, "worst_seed": worst_seed, "censored": censored, "cautious": cautious,
                         "pass": tier_pass, "label": verdict}
        Ls.append(f"| {tier} | " + " | ".join(_f(per_seed[s]) for s in seeds) +
                  f" | {_f(worst)} (seed {worst_seed}) | {len(anchors_sel)} | {n_inf} | {n_nan} | "
                  f"{'yes' if censored else 'no'} | {verdict} |")
    # capped reaches: a reach that passed the largest step (censored) is only a lower bound. Shares per direction, tier
    # and seed, anchors at the 1-point margin; the status line reads them (the go rule does not)
    anc = [r for r in rows if r["group"] == "anchor" and float(r["margin"]) == GO_MARGIN]
    stats_ts: List[Tuple[str, int, Dict[str, Any]]] = []
    stats_tsb: List[Tuple[str, int, int, Dict[str, Any]]] = []
    for tier in tiers:
        for s in seeds:
            sel = [r for r in anc if r["tier"] == tier and int(r["seed"]) == s]
            if not sel:
                continue
            stats_ts.append((tier, s, _group_stats(sel)))
            for b in range(len(BAND_NAMES)):
                selb = [r for r in sel if SC.band_of(float(r["dist_units"]), EDGES) == b]
                if selb:
                    stats_tsb.append((tier, s, b, _group_stats(selb)))
    stats_b: List[Tuple[int, Dict[str, Any]]] = []
    for b in range(len(BAND_NAMES)):
        selb = [r for r in anc if SC.band_of(float(r["dist_units"]), EDGES) == b]
        if selb:
            stats_b.append((b, _group_stats(selb)))
    # the status reads every capped share (tier and seed, tier seed band, band): any direction over the limit
    cap_ok, cap_label = SC.capped_status([x[-1]["shares"] for x in stats_ts + stats_tsb + stats_b], CAP_LIMIT)
    geo_all = _group_stats(anc)["geo"] if anc else float("nan")
    cap_label = f"{cap_label}; toward capped by geometry on {100 * geo_all:.1f} % of anchors"
    go = len(go_tier) == len(tiers) and all(v["pass"] for v in go_tier.values())
    Ls += ["", "## Read-out", "",
           ("**GO**" if go else "**NO GO**") + ": go if the worst seed's median sideways over radial raw reach ratio at "
           f"the 1-point margin is at least {GO_THRESHOLD:g} in EVERY size tier. A tier whose median anchor has a censored "
           "radial reach gives only an upper bound and passes only if its cautious ratio (censored reach held at the "
           "largest step) is still at least 2.", "",
           f"Ratio status: **{cap_label}**. A direction counts as capped when more than {CAP_LIMIT * 100:.0f} % of its "
           f"anchor reaches (1-point margin) passed the largest ladder step, in any tier, seed or direction (table below). "
           "A capped reach is only a lower bound, so a capped ratio is not a measurement of the shape.", ""]
    # per tier and margin: the table of the whole anchor group
    Ls += ["## Lopsidedness per tier and margin (all seeds pooled, raw reaches)", "",
           "| tier | margin (points) | anchors | median ratio | share at or above 2 | median left/right | median up/down | "
           "censored share (toward, away, left, right, up, down) | diagonal failures per anchor | geometry failures per "
           "anchor | plane volume over winner volume |", "|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|"]
    wv = SC.winner_volume(SPHERE_ZONE, SPHERE_SHELLS)
    for tier in tiers:
        for m in MARGINS:
            sel = [r for r in rows if r["tier"] == tier and r["group"] == "anchor" and float(r["margin"]) == m]
            if not sel:
                continue
            r6 = [[float(r[f"reach_{n}_raw"]) for n in DIRS] for r in sel]
            ratios = np.asarray([SC.lopsided_ratio(x) for x in r6], float)
            fin = ratios[~np.isnan(ratios)]
            lr = np.asarray([x[2] / x[3] if x[3] > 0 else np.nan for x in r6])
            ud = np.asarray([x[4] / x[5] if x[5] > 0 else np.nan for x in r6])
            cens = np.asarray([[(int(r["censored_mask"]) >> i) & 1 for i in range(6)] for r in sel], float)
            dfail = float(np.mean([float(r["diagonal_fails"]) for r in sel]))
            gfail = float(np.mean([float(r["geometry_fails"]) for r in sel]))
            vol = np.asarray([SC.plane_volume(x) / wv for x in r6], float)
            Ls.append(f"| {tier} | {m:g} | {len(sel)} | {_f(np.median(fin) if fin.size else float('nan'))} | "
                      f"{_f(np.mean(fin >= GO_THRESHOLD) if fin.size else float('nan'))} | {_f(np.nanmedian(lr))} | "
                      f"{_f(np.nanmedian(ud))} | " + ", ".join(_f(c, 2) for c in np.mean(cens, axis=0)) +
                      f" | {_f(dfail, 2)} | {_f(gfail, 2)} | {_f(np.nanmedian(vol), 1)} |")
    # capped reaches per direction, tier and seed (1-point margin, anchors)
    Ls += ["", "## Capped reaches (passed the largest step), per direction, tier and seed", "",
           f"Share of anchor reaches at the 1-point margin that passed the largest ladder step (censored; "
           f"{max(STEPS_RAD):g} radial, {max(STEPS_SIDE):g} sideways). Over {CAP_LIMIT * 100:.0f} % in any cell: "
           "still capped, ratio not trustworthy.", "",
           "| tier | seed | " + " | ".join(DIRS) + " | toward at ceiling |", "|---|---:|" + "---:|" * (len(DIRS) + 1)]
    for tier, s, st in stats_ts:
        Ls.append(f"| {tier} | {s} | " + " | ".join(_f(x, 3) for x in st["shares"]) + f" | {_f(st['geo'], 3)} |")
    Ls += ["", "## Capped shares per distance band (all tiers and seeds pooled)", "",
           "Toward ceiling: the geometric ceiling of the toward reach at the band's median anchor distance (the largest toward "
           "step that keeps the eye in front of the object and outside the bounding sphere). Toward at ceiling: the share "
           "of anchors whose toward reach equals that ceiling for their own distance.", "",
           "| band | anchors | toward ceiling | toward at ceiling | " + " | ".join(f"capped {d}" for d in DIRS) + " |",
           "|---|---:|---:|---:|" + "---:|" * len(DIRS)]
    for b, st in stats_b:
        Ls.append(f"| {BAND_NAMES[b]} | {st['n']} | {_f(st['ceiling'], 2)} | {_f(st['geo'], 3)} | "
                  + " | ".join(_f(x, 3) for x in st["shares"]) + " |")
    Ls += ["", "## Ratios and capped shares per tier, seed and distance band (1-point margin, anchors)", "",
           "The go rule's declared ratio is unchanged and still decides. Alone, sideways over away and sideways over toward "
           "show what each radial reach does. The toward reach is capped by geometry: its ceiling can be the limit, so a "
           "short toward reach lowers the radial mean and can raise the declared ratio up to about twice the "
           "sideways-over-away value. Medians over anchors; a zero denominator gives infinity (kept).", "",
           "| tier | seed | band | anchors | declared ratio | sideways over away | sideways over toward | toward ceiling | "
           "toward at ceiling | " + " | ".join(f"capped {d}" for d in DIRS) + " |",
           "|---|---:|---|---:|---:|---:|---:|---:|---:|" + "---:|" * len(DIRS)]
    for tier, s, b, st in stats_tsb:
        Ls.append(f"| {tier} | {s} | {BAND_NAMES[b]} | {st['n']} | {_f(st['declared'])} | {_f(st['side_away'])} | "
                  f"{_f(st['side_toward'])} | {_f(st['ceiling'], 2)} | {_f(st['geo'], 3)} | "
                  + " | ".join(_f(x, 3) for x in st["shares"]) + " |")
    # path-created points
    Ls += ["", "## Path-created points against the band median (raw reaches, 1-point margin)", "",
           f"{pc['points']} points checked (12 per mesh in full mode). Deviation = |reach - band median| / band median, over "
           f"the six raw reaches. Median {_f(pc['deviation_median'])}, 90th percentile {_f(pc['deviation_p90'])}.", ""]
    # replay
    Ls += ["## Replay on 180's held paths (untimed)", "",
           f"Capacity {CAPACITY} with least-recently-used eviction (winner 165's tuned store) for every arm except "
           "winner180_rule, which runs winner 180's own configuration (K 1, ring, arc2 prefetch). Stale share = "
           "wrongly hidden pixels over visible pixels on hit frames; own = the network's answer at the same frames; "
           "excess = stale minus own. Lead share = share of frames whose lead point lies outside every stored region "
           "(momentum arms only).", "",
           "| tier | speed (deg/frame) | arm | hit rate | runs per frame | stale share | own share | excess over own | "
           "lead outside share | even zone (deg) | note |", "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in replay:
        Ls.append(f"| {r['tier']} | {r['path']} | {r['arm']} | {_f(r['hit_rate'])} | {_f(r['runs_per_frame'])} | "
                  f"{_f(r['stale_wrong_pixel_share'], 4)} | {_f(r['own_wrong_pixel_share'], 4)} | "
                  f"{_f(r['excess_over_own'], 4)} | {_f(r['lead_outside_share'])} | {r['even_zone_deg']} | "
                  f"{r['even_zone_note']} |")
    ok_units = sum(1 for c in checks if c["covered"] and c["shares_in_unit"])
    Ls += ["", "## Validity", "", f"Mesh and seed units with covered poses and shares in [0, 1]: {ok_units} of {len(checks)}."]
    Ls += ["", "## Time (reported only)", "", "| stage | seconds |", "|---|---:|"]
    for s in stage_secs:
        Ls.append(f"| {s['stage']} | {_f(s['seconds'], 1)} |")
    Ls += ["", "| tool call | rows | seconds | rows per second |", "|---|---:|---:|---:|"]
    for c in tool_calls:
        Ls.append(f"| {c['mesh']} {c['mode']} | {c['rows']} | {_f(c['seconds'], 1)} | "
                  f"{_f(c['rows'] / max(c['seconds'], 1e-9), 1)} |")
    Ls += ["", "## What the count does not cover", "",
           "- Frame time: nothing is timed here. The tool rows above are timing of the tool calls only.",
           "- Far probes: at 8 units the away 2.56 probe leaves the object about 43 pixels in radius (1024 by 1024 image, "
           "45 degree fovy). Small parts drop to zero pixels there, so their holes weigh nothing, which favours long away "
           "reaches.",
           "- Sideways and diagonal probes orbit the eye round the object centre at constant distance (since 2026-11-27); "
           "the first count shifted the eye, which also moved it away by sqrt(1 + q^2).",
           "- The stored answers and the truth are idea 149's tool, not a render of the full scene.",
           "- A radial probe past the object (toward 1.28 and 2.56) is kept when its camera stands outside the bounding sphere; it is "
           "a camera on the far side, judged by position only.",
           "- Momentum: the lead point only chooses among containing stored points; with capacity 4 that choice can act, "
           "and the lead outside share and frame counts show how often the lead point lies in no stored region.",
           "- Winner 180's rule runs its arc2 prefetch from its own trace (decisions depend on eyes only); the replay has "
           "no frame time, and the prefetch runs are counted as network work, not timed.",
           "- Winner 165's tuned zone is 4 degrees; the sphere and shaped arms here use the 2 degree zone of winner 180 at "
           "capacity 4, so the like-for-like reference is zone2deg_cap4.", "",
           "A passing validity gate means the count is valid. It never means that a method wins.", ""]
    report = rep / "summary.md"
    report.write_text("\n".join(Ls), encoding="utf-8")
    (rep / "summary.json").write_text(json.dumps({"go": go, "go_tiers": go_tier, "capped_status": cap_label, "capped_trustworthy": cap_ok,
                                                  "pathcheck": {k: v for k, v in pc.items() if k != "rows"}},
                                                 indent=2, default=float), encoding="utf-8")
    gate_rows: List[Dict[str, float]] = []
    for c in checks:
        rc = next((r for r in rchecks if r["mesh"] == c["mesh"] and r["seed"] == c["seed"]), {"finished": 0})
        gate_rows.append({
            "unit": f"{c['mesh']}/seed{c['seed']}",
            "pins_match": 1.0 if ctx.out.get("pins_match") else 0.0,
            "finished": float(rc["finished"]), "covered": float(c["covered"]),
            "shares_in_unit": float(c["shares_in_unit"]),
        })
    expected = len(ctx.p["meshes"]) * len(ctx.p["seeds"])
    result = GATE_SPEC.evaluate(gate_rows, expected=expected)
    print(f"  validity: {result.verdict} ({result.passed}/{result.total} runs); read-out: "
          f"{'GO' if go else 'NO GO'}", flush=True)
    if ctx.mode == "quick":
        raise Incomplete("quick run: one mesh per tier, few anchors, wiring only, never a verdict")
    return ctx.decide_gate(result, report="reports/summary.md", note=DECLARED)


def DIR_I(name: str) -> int:
    return SC.DIR_INDEX[name]


# -- wiring -----------------------------------------------------------------------------------------------------------

PARAMS = Params(
    full=dict(meshes=list(ALL_MESHES), seeds=[int(s) for s in CFG["seeds"]],
              anchors=int(CFG["anchors"]["per_mesh"]), views=None,
              pathcheck=int(CFG["path_check"]["points_per_mesh"])),
    quick=dict(meshes=list(CFG["quick"]["meshes"]), seeds=[int(s) for s in CFG["quick"]["seeds"]],
               anchors=int(CFG["quick"]["anchors"]), views=int(CFG["quick"]["views"]),
               pathcheck=int(CFG["quick"]["path_check_points"])),
    common=dict(config_sha256=CFG_SHA),
)
STAGES = [
    _stage("source", body_source, "every pinned input present and at its pin; 165's frozen setting; 180's store; 149's tool arguments"),
    _stage("probes", body_probes, "anchors, their probes, path-created points and replay frames: one pose CSV per mesh"),
    _stage("truth", body_truth, "idea 149's tool, labels mode, one call per mesh: visible pixels per part at every pose"),
    _stage("anchors", body_anchors, "idea 149's tool, infer mode, one call per mesh and seed: the stored answers, packed"),
    _stage("reaches", body_reaches, "raw and guarded reaches per anchor, seed and margin; band medians; path-point check"),
    _stage("replay", body_replay, "untimed replay on 180's held paths: winner-180 rule, plane arms, momentum, even zones"),
    _stage("summary", body_summary, "go rule per tier (worst seed), validity gate, summary.md"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=[])


def _main(argv: List[str]) -> int:
    introspect = "--list" in argv or "--describe-gate" in argv
    full, quick = "--full" in argv, "--quick" in argv
    if full and quick:
        print("use --quick (smoke) or --full (long), not both", flush=True)
        return 1
    if not introspect and not (full or quick):
        print("usage: run_all.bat --quick | --full   (--full is required for the long run; --list shows the stages)",
              flush=True)
        return 1
    if full:
        print("FULL RUN: every mesh, 36 anchors, 3 seeds, every view of 180's held paths. The estimates are in "
              "configs/shaped_onion.json; stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
