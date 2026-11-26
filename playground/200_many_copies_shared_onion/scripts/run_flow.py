"""Idea 200 -- many copies of one mesh share one onion cache. STEP 1: the count (a measurement; nothing is trained).

  run_all.bat --quick     two scenes, two paths, every setting: wiring only, never a result
  run_all.bat --full      every scene and path, every setting (--full is required)
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_source ... 06_summary):
  source     every file read from another idea is pinned; 165's frozen setting and 149's tool arguments are cross-checked
  scenes     idea 166's layouts read and rebuilt with 166's functions (sha256 when stored, else transforms); the
             single-mesh variants (every copy T100k_1, same centres and yaws); the 640-copy layout S640 with its camera
             paths built by 166's camera_paths.build_paths on that layout
  count      the cache replay for every scene, path, setting and cache model (48 settings: zone, shells, leave scale,
             capacity): hits, misses, distinct network calls, zero-call frames, entries and bytes. The hit records of the
             shared model at unbounded capacity, shells 2.0, leave scale 1.0 are kept for the holes stage.
  holes      a seeded sample of hits served from a stored entry (split_hole_sample): the network at the stored eye (3
             seeds, torch on CUDA, inference only) against idea 149's tool at the actual eye. Reported only.
  gpu_infer  torch CUDA time for batch sizes 1, 4, 16, 64, transfers included. Reported only.
  summary    validity gate (GateSpec, one row per replay run), aggregate and gap tables, the go / stop read-out

The verdict is validity only. The count never decides a win.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

sys.dont_write_bytecode = True  # no __pycache__ in idea 149's or 166's folders or here

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = Path(__file__).resolve().parent
SHARED = REPO / "playground" / "_shared"
for _p in (SHARED, SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (_shared, read only)
import copies_core as CC  # noqa: E402  (this idea's pure helpers)
import lod_core as LC  # noqa: E402  (this idea's second count: distance-aware zone, budget, rules)
from gate_spec import Criterion, GateSpec  # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402  (_shared, read only)

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "many_copies.json").read_text(encoding="utf-8"))
FRAMES = int(CFG["frames"])
PART_RECORD_BYTES = 48  # idea 149's PART_DTYPE: 16 + 16 + 4 + 4 + 4 + 4
POOL: List[str] = list(CFG["pool"])
RIG_MESH = str(CFG["rig_mesh"])
MODELS = ("per_object", "shared")
DECLARED = "MEASUREMENT ONLY. PASS means the count is valid, never a win."
GATE = (
    "Idea 200 count validity gate (measurement only, step 1). Validity: for every run (one per scene, path, zone "
    "setting, shells setting, leave scale, capacity and cache model), the pins match, the replay finished on all 600 "
    "frames, its lookups equal the frustum-kept copy-frames, and its hit rate lies between 0 and 1. The hit rates, network "
    "calls, cache bytes, gaps, the holes table and the GPU times are reported in the detail and the key metrics and never "
    "decide the verdict. PASS means the count is valid, never a win. Tested for copies that are moved and rotated (and "
    "uniformly scaled in principle); no stretch (non-uniform scale), no deformation; idea 166's scene has no scaling "
    "at all. The second count's replays (distance-aware zone, and the budget runs) are checked by the same rules, and "
    "the budget runs also by: answers per frame at most the budget, and fresh, answered, stale and unculled lookups "
    "adding up to the kept copies every frame."
)
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1), Criterion("finished", "==", 1),
              Criterion("lookups_equal_kept", "==", 1), Criterion("hit_rate_in_unit", "==", 1),
              Criterion("answered_within_budget", "==", 1), Criterion("split_identity", "==", 1)),
    quantifier_phrase="for every run",
    min_units=1,
    model_scored=False,
    baseline="none: the count is checked for validity only, no model or cache is compared with a baseline",
    notes="validity of the count only; hit rates, calls, bytes, gaps, holes and GPU times are reported, never gated",
)

W166 = REPO / "playground" / "_output" / "166_real_scene_harness" / "scene_build"
CODE166 = REPO / "playground" / "166_real_scene_harness" / "scripts"
TOOL = REPO / CFG["tool"]
LABELS = REPO / "playground" / "_output" / "149_gpu_resident_visibility" / "full" / "03_labels"
NETS = REPO / "playground" / "_output" / "149_gpu_resident_visibility" / "full" / "05_export"
STATE101 = REPO / "playground" / "_output" / "101_occlusion_query_skip" / "full" / "state.json"
CFG149 = REPO / "playground" / "149_gpu_resident_visibility" / "configs" / "gpu_resident_visibility.json"
CFG165 = REPO / "playground" / "165_configurable_onion_cache" / "configs" / "configurable_onion_cache.json"
VIS_CORE = REPO / "playground" / "149_gpu_resident_visibility" / "scripts" / "visibility_core.py"

_MEM: Dict[str, Any] = {}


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
        return with_timeout(name, lambda: body(ctx), limit(name))
    return Stage(name, fn, doc)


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
    """Every dict in a JSON tree that holds both keys a and b."""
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
    """The value of the first dict key found anywhere in a JSON tree, or None."""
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
    spec.loader.exec_module(mod)
    return mod


def _sl() -> Any:
    """Idea 166's layout module, loaded by path (read only; its file is never edited). Its folder joins sys.path so
    that its own `from seeded import SeededStream` resolves. The 640-copy size is registered in its SIZES table at run
    time; the file itself is not changed."""
    if "sl" not in _MEM:
        if str(CODE166) not in sys.path:
            sys.path.insert(0, str(CODE166))
        mod = _load_module("scene_layout_166_for_200", CODE166 / "scene_layout.py")
        for name, dims in CFG["layout_sizes"].items():
            mod.SIZES.setdefault(name, (int(dims[0]), int(dims[1]), int(dims[2])))
        _MEM["sl"] = mod
    return _MEM["sl"]


def _cp() -> Any:
    """Idea 166's camera_paths module, by path (read only)."""
    if "cp" not in _MEM:
        if str(CODE166) not in sys.path:
            sys.path.insert(0, str(CODE166))
        _MEM["cp"] = _load_module("camera_paths_166_for_200", CODE166 / "camera_paths.py")
    return _MEM["cp"]


def _V() -> Any:
    """Idea 149's visibility_core by path (read only): features, unpack_weights, zcut, read_parts."""
    if "V" not in _MEM:
        _MEM["V"] = _load_module("visibility_core_149_for_200", VIS_CORE)
    return _MEM["V"]


def _layout_json(name: str) -> Dict[str, Any]:
    return json.loads((W166 / f"{name}.json").read_text(encoding="utf-8"))


def _pool() -> Dict[str, Any]:
    return _layout_json("S10")["pool"]


def _s640() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The S640 layout (166's build_layout at the registered size, finished with its sha256) and its camera paths
    (166's build_paths; the same path list and 600 frames). Checked with 166's own path and view-share limits."""
    if "s640" not in _MEM:
        sl = _sl()
        cp = _cp()
        fin = sl.finish_layout(sl.build_layout("S640", _pool()))
        doc = cp.build_paths(fin)
        problems = cp.check_paths(doc, fin)
        if problems:
            raise fc.StepFailed(f"S640 paths break 166's limits: {problems[:4]}")
        shares_problems = cp.check_view_shares(cp.path_view_shares(fin, doc))
        if shares_problems:
            # 166 tuned its view-share limits (0.25 to 0.70 of the objects in view) for 10 to 160 objects; a 640-object
            # layout is four times wider, so fewer of its objects are in view. For this count that is a property of the
            # scene, not a fault: it is printed and carried in the summary, and S640 is read with that note.
            print(f"  note, S640 paths are outside 166's view-share limits: {shares_problems[:4]}", flush=True)
            _MEM["s640_note"] = [str(x) for x in shares_problems]
        _MEM["s640"] = (fin, doc)
    return _MEM["s640"]


def _objects(layout: str) -> List[Dict[str, Any]]:
    if layout in ("S10", "S40", "S160"):
        return _layout_json(layout)["objects"]
    if layout == "S640":
        return _s640()[0]["objects"]
    raise fc.StepFailed(f"unknown layout {layout}")


def _parts_count(mesh: str) -> int:
    path = LABELS / mesh / "train_parts.bin"
    size = path.stat().st_size
    if size % PART_RECORD_BYTES:
        raise fc.StepFailed(f"{path.name} of {mesh} is not a whole number of 48-byte records")
    return size // PART_RECORD_BYTES


def scene_spec(name: str) -> Dict[str, Any]:
    for s in CFG["scenes"]:
        if s["name"] == name:
            return s
    raise fc.StepFailed(f"scene {name} is not in the config")


def build_scene(name: str) -> Dict[str, Any]:
    """The copies of one scene: object-frame transforms, centres (world), the mesh of each copy, its local rig and unit
    radius, and the parts count of each mesh. Single-mesh variants keep 166's centres and yaws; every copy is T100k_1."""
    scenes = _MEM.setdefault("scenes", {})
    if name in scenes:
        return scenes[name]
    spec = scene_spec(name)
    pool = _pool()
    objs = _objects(spec["layout"])
    C = len(objs)
    if C != int(spec["copies"]):
        raise fc.StepFailed(f"{name}: {C} copies, the config says {spec['copies']}")
    if spec["single"]:
        sl = _sl()
        pm = pool[RIG_MESH]
        ms = [sl.object_transform(pm["rig_centre"], pm["box_min"][1], o["sphere"]["centre"][0],
                                  o["sphere"]["centre"][2], o["yaw"]) for o in objs]
        M = np.asarray(ms, np.float64).reshape(C, 4, 4)
        mesh = np.zeros(C, np.int64)
        parts_mesh = np.asarray([_parts_count(RIG_MESH)], np.int64)
        rig = np.tile(np.asarray(pm["rig_centre"], np.float64), (C, 1))
        unit = np.full(C, float(pm["unit_radius"]))
        radius = np.full(C, float(pm["radius"]))
    else:
        M = np.asarray([o["transform"] for o in objs], np.float64).reshape(C, 4, 4)
        mesh = np.asarray([POOL.index(o["mesh"]) for o in objs], np.int64)
        parts_mesh = np.asarray([_parts_count(m) for m in POOL], np.int64)
        rig = np.asarray([pool[o["mesh"]]["rig_centre"] for o in objs], np.float64)
        unit = np.asarray([float(pool[o["mesh"]]["unit_radius"]) for o in objs], np.float64)
        radius = np.asarray([float(pool[o["mesh"]]["radius"]) for o in objs], np.float64)
    centres = np.einsum("cij,cj->ci", M[:, :3, :3], rig) + M[:, :3, 3]
    sc = {"name": name, "paths_from": spec["paths_from"], "single": bool(spec["single"]), "copies": C,
          "M": M, "centres": centres, "rig": rig, "unit": unit, "radius": radius, "mesh": mesh,
          "parts_mesh": parts_mesh, "parts_copy": parts_mesh[mesh]}
    scenes[name] = sc
    return sc


def path_xyz(paths_from: str, pname: str) -> Tuple[np.ndarray, np.ndarray]:
    """Eyes and view directions (FRAMES, 3) of one camera path: from 166's text file, or for S640 from the paths built
    by 166's build_paths (the same rows)."""
    if paths_from == "S640":
        doc = _s640()[1]
        rows = next(p["frames"] for p in doc["paths"] if p["name"] == pname)
        arr = np.asarray(rows, np.float64)
    else:
        arr = np.loadtxt(W166 / f"{paths_from}.{pname}.path.txt", usecols=range(6), ndmin=2)
    if arr.shape != (FRAMES, 6):
        raise fc.StepFailed(f"{paths_from}.{pname}: {arr.shape}, expected ({FRAMES}, 6)")
    return arr[:, :3].copy(), arr[:, 3:6].copy()


def _cap_of(v: Any) -> Optional[int]:
    return None if v is None else int(v)


def cap_label(cap: Optional[int]) -> str:
    return "none" if cap is None else str(cap)


def settings_grid() -> List[Tuple[float, float, float, Optional[int]]]:
    s = CFG["settings"]
    return [(float(z), float(sp), float(L), _cap_of(c)) for z in s["zone_deg"] for sp in s["shells_per_octave"]
            for L in s["leave_scale"] for c in s["capacity"]]


def model_arrays(sc: Dict[str, Any], model: str) -> Tuple[np.ndarray, np.ndarray]:
    """(table of each copy, parts of each table) for the two cache models."""
    if model == "per_object":
        return np.arange(sc["copies"], dtype=np.int64), sc["parts_copy"]
    if model == "shared":
        return sc["mesh"], sc["parts_mesh"]
    raise fc.StepFailed(f"unknown model {model}")


def split_hole_sample(total: int, n: int, seed: int) -> np.ndarray:
    """Seeded sample without replacement of the hit positions (sorted). All hits when there are fewer than n."""
    rng = np.random.default_rng(int(seed))
    k = min(int(n), int(total))
    if k <= 0:
        return np.zeros(0, np.int64)
    return np.sort(rng.choice(int(total), size=k, replace=False)).astype(np.int64)


def _mesh_args() -> List[str]:
    state = json.loads(STATE101.read_text(encoding="utf-8"))
    return [str(a) for a in state["stages"]["source"]["outputs"]["meshes"][RIG_MESH]["mesh_args"]]


def _tool_common(mesh_args: List[str], rig: np.ndarray, unit: float) -> List[str]:
    t = CFG["tool_common"]
    return [*mesh_args, "--max-group", str(int(t["max_group"])),
            "--rig", ",".join(f"{v:.9g}" for v in rig), "--unit", f"{unit:.9g}",
            "--width", str(int(t["width"])), "--height", str(int(t["height"])),
            "--hiz-base", str(int(t["hiz_base"])), "--hiz-levels", str(int(t["hiz_levels"]))]


def train_distance_range() -> Tuple[float, float]:
    """The distance range (in units of the mesh's unit radius) of 149's training cameras: read from 149's config
    (key distance_units; idea 149's labels stage places each training eye at unit * distance_units[0..1])."""
    cfg149 = json.loads(CFG149.read_text(encoding="utf-8"))
    du = _find_key(cfg149, "distance_units")
    if not isinstance(du, list) or len(du) != 2:
        raise fc.StepFailed("149's config has no distance_units pair")
    return float(du[0]), float(du[1])


def cuda_logits(torch: Any, t: Dict[str, Any], X: np.ndarray) -> np.ndarray:
    """Network forward on CUDA only: X (B, parts, inputs) float32 -> logits (B, parts). Transfers and read-back are
    inside the call (the timing of gpu_infer depends on this)."""
    if not torch.cuda.is_available():
        raise fc.StepFailed("CUDA disappeared during a run; no CPU fallback")
    x = torch.from_numpy(np.ascontiguousarray(X)).to("cuda")
    with torch.no_grad():
        h = torch.relu(x @ t["w1"].T + t["b1"])
        h = torch.relu(h @ t["w2"].T + t["b2"])
        y = h @ t["w3"] + t["b3"][0]
    out = y.reshape(X.shape[0], X.shape[1]).cpu().numpy()
    torch.cuda.synchronize()
    return out


def _load_net(torch: Any, seed: int) -> Tuple[Dict[str, Any], float, np.ndarray]:
    """(tensors on CUDA, zcut of its hide threshold, embedding) of one stored network (idea 149's X149NET1 blob)."""
    blob = (NETS / RIG_MESH / f"seed{seed}_all.x149net").read_bytes()
    net = _V().unpack_weights(blob)
    zc = float(_V().zcut(float(net["hide_threshold"])))
    emb = np.asarray(net["emb"], np.float32)
    t = {k: torch.from_numpy(np.ascontiguousarray(np.asarray(v, np.float32))).to("cuda")
         for k, v in net.items() if k != "hide_threshold"}
    return t, zc, emb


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
        raise Incomplete("the run is not set up: " + "; ".join(unpinned[:6]))
    cfg165 = json.loads(CFG165.read_text(encoding="utf-8"))
    frozen = CFG["frozen_setting"]

    def _num(x: Any) -> float:
        try:
            return float(x)
        except (TypeError, ValueError):
            return float("nan")  # a grid list, not a single setting

    if not any(_num(d["zone_deg"]) == float(frozen["zone_deg"])
               and _num(d["shells_per_octave"]) == float(frozen["shells_per_octave"])
               for d in _find_pairs(cfg165, "zone_deg", "shells_per_octave")):
        raise fc.StepFailed("165's configured zone and shells differ from this idea's frozen setting")
    cfg149 = json.loads(CFG149.read_text(encoding="utf-8"))
    for k, v in CFG["tool_common"].items():
        got = _find_key(cfg149, k)
        if got is None:
            raise fc.StepFailed(f"149's config has no {k}")
        if float(got) != float(v):
            raise fc.StepFailed(f"149's {k} is {got}, this idea passes {v}")
    lo, hi = train_distance_range()
    print(f"  {len(pins)} pinned inputs; 165's frozen setting and 149's tool arguments agree; 149 trains at "
          f"{lo} to {hi} units", flush=True)
    return {"pins_match": True, "pins_n": len(pins), "train_range_units": [lo, hi]}


# -- 02 scenes --------------------------------------------------------------------------------------------------------

def body_scenes(ctx: Context) -> Dict[str, Any]:
    pool = _pool()
    sl = _sl()
    diffs: Dict[str, float] = {}
    sha_checks: Dict[str, Any] = {}
    for size in ("S10", "S40", "S160"):
        lay = sl.build_layout(size, pool)
        stored_json = _layout_json(size)
        stored = np.asarray([o["transform"] for o in stored_json["objects"]], np.float64)
        rebuilt = np.asarray([o["transform"] for o in lay["objects"]], np.float64)
        diffs[size] = float(np.max(np.abs(stored - rebuilt)))
        if diffs[size] > 1e-9:
            raise fc.StepFailed(f"166's {size} does not rebuild from its own functions (max diff {diffs[size]:.3g})")
        if "sha256" in stored_json:
            got = sl.finish_layout(lay)["sha256"]
            sha_checks[size] = got == stored_json["sha256"]
            if not sha_checks[size]:
                raise fc.StepFailed(f"166's {size}: rebuilt sha256 differs from the stored one")
        else:
            sha_checks[size] = "no sha256 stored: transform check only"
    fin, doc = _s640()
    cp = _cp()
    cp.write_paths(doc, ctx.stage_dir / "paths_S640.json")
    rows = []
    for spec in CFG["scenes"]:
        if spec["name"] not in ctx.p["scenes"]:
            continue
        sc = build_scene(spec["name"])
        rows.append({"scene": sc["name"], "copies": sc["copies"], "single_mesh": int(sc["single"]),
                     "paths_from": sc["paths_from"], "meshes_used": int(len(set(sc["mesh"].tolist())))})
        print(f"  {sc['name']}: {sc['copies']} copies, {rows[-1]['meshes_used']} mesh(es), paths from "
              f"{sc['paths_from']}", flush=True)
    (ctx.stage_dir / "scene_index.json").write_text(json.dumps({"rows": rows, "rebuild_max_abs_diff": diffs,
                                                                "rebuild_sha256_check": sha_checks,
                                                                "s640_layout_sha256": fin["sha256"]},
                                                               indent=2), encoding="utf-8")
    return {"scenes": [r["scene"] for r in rows], "rebuild_max_abs_diff": diffs, "rebuild_sha256": sha_checks}


# -- 03 count ---------------------------------------------------------------------------------------------------------

COUNT_FIELDS = ["scene", "copies", "single_mesh", "path", "zone_deg", "shells_per_octave", "leave_scale", "capacity",
                "model", "frames", "frustum_kept_lookups", "lookups", "hits", "held_hits", "hit_rate", "misses",
                "network_calls", "calls_per_frame", "zero_call_frames", "zero_call_share", "entries_end",
                "cache_bytes_end", "lookups_equal_kept", "hit_rate_in_unit", "finished", "pins_match"]


def body_count(ctx: Context) -> Dict[str, Any]:
    fr = CFG["frustum"]
    frozen = CFG["frozen_setting"]
    frozen_spo = float(frozen["shells_per_octave"])
    s = CFG["settings"]
    rows: List[Dict[str, Any]] = []
    hits_kept = 0
    for sname in ctx.p["scenes"]:
        spec = scene_spec(sname)
        sc = build_scene(sname)
        C = sc["copies"]
        R, t = CC.copy_frames(sc["M"])
        for pname in ctx.p["paths"]:
            eyes, dirs = path_xyz(spec["paths_from"], pname)
            kept = CC.frustum_kept(sc["centres"], sc["radius"], eyes, dirs, fovy_deg=float(fr["fovy_deg"]),
                                   aspect=float(fr["aspect"]), near=float(fr["near"]), far=float(fr["far"]))
            eo = CC.object_frame_eyes(eyes, R, t)
            F = eo.shape[0]
            flat = eo.reshape(-1, 3)
            rig_b = np.broadcast_to(sc["rig"][None], (F, C, 3)).reshape(-1, 3)
            unit_b = np.broadcast_to(sc["unit"][None], (F, C)).reshape(-1)
            kept_total = int(kept.sum())
            for zone in s["zone_deg"]:
                for spo in s["shells_per_octave"]:
                    keys = CC.zone_keys(flat, rig_b, unit_b, float(zone), float(spo)).reshape(F, C)  # once per zone
                    for L in s["leave_scale"]:
                        for cap in s["capacity"]:
                            capv = _cap_of(cap)
                            for model in MODELS:
                                cache_of, parts_cache = model_arrays(sc, model)
                                keep_hits = (sc["single"] and model == "shared" and capv is None
                                             and float(L) == 1.0 and float(spo) == frozen_spo)
                                res = CC.replay(eo, keys, kept, cache_of, sc["rig"], parts_cache, float(zone),
                                                float(spo), float(L), capacity=capv, record=keep_hits)
                                if keep_hits:
                                    _MEM.setdefault("hits", {}).setdefault((sname, float(zone)), []).append(
                                        res.pop("hit_records"))
                                    hits_kept += 1
                                hr = CC.hit_rate(res["hits"], res["lookups"])
                                rows.append({
                                    "scene": sname, "copies": C, "single_mesh": int(sc["single"]), "path": pname,
                                    "zone_deg": float(zone), "shells_per_octave": float(spo), "leave_scale": float(L),
                                    "capacity": cap_label(capv), "model": model,
                                    "frames": res["frames"], "frustum_kept_lookups": res["frustum_kept_lookups"],
                                    "lookups": res["lookups"], "hits": res["hits"], "held_hits": res["held_hits"],
                                    "hit_rate": hr, "misses": res["misses"], "network_calls": res["network_calls"],
                                    "calls_per_frame": res["network_calls"] / float(F),
                                    "zero_call_frames": res["zero_call_frames"],
                                    "zero_call_share": res["zero_call_frames"] / float(F),
                                    "entries_end": res["entries_end"], "cache_bytes_end": res["cache_bytes_end"],
                                    "lookups_equal_kept": int(res["lookups"] == kept_total),
                                    "hit_rate_in_unit": int(0.0 <= hr <= 1.0),
                                    "finished": int(res["frames"] == FRAMES and F == FRAMES), "pins_match": 1,
                                })
            print(f"  {sname} {pname}: {kept_total} kept copy-frames over {F} frames", flush=True)
    path = ctx.stage_dir / "count_rows.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COUNT_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in COUNT_FIELDS})
    return {"count_rows": str(path), "rows": len(rows), "hit_record_sets": hits_kept}


# -- 04 holes (a sample of served masks against the tool's truth; reported only) --------------------------------------

HOLE_FIELDS = ["scene", "zone_deg", "shells_per_octave", "leave_scale", "capacity", "group", "pairs",
               "visible_parts", "wrong_parts_majority", "wrong_share_parts", "wrong_share_pixels"]


def body_holes(ctx: Context) -> Dict[str, Any]:
    try:
        import torch  # lazy: this stage alone runs the network, on CUDA
    except ImportError as exc:
        raise Incomplete(f"torch is not importable ({exc}); the holes stage runs the network on CUDA only") from exc
    if not torch.cuda.is_available():
        raise Incomplete("CUDA is not visible to torch; the holes stage runs the network on CUDA only (no CPU fallback)")
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built")
    HC = CFG["holes"]
    stage = ctx.stage_dir
    fc.run([TOOL, "--mode", "selfcheck"], log=stage / "selfcheck.log")
    mesh_args = _mesh_args()
    tinfo = _pool()[RIG_MESH]
    rig_T = np.asarray(tinfo["rig_centre"], np.float64)
    unit_T = float(tinfo["unit_radius"])
    edges = tuple(float(v) for v in HC["band_edges"])
    band_names = list(HC["band_names"])
    t_lo, t_hi = train_distance_range()
    cap = _cap_of(HC["capacity"])
    spo_h = float(HC["shells_per_octave"])
    L_h = float(HC["leave_scale"])
    fr = CFG["frustum"]
    singles = [s["name"] for s in CFG["scenes"] if s["single"] and s["name"] in ctx.p["scenes"]]
    pairs: List[Dict[str, Any]] = []
    poses: List[Tuple[np.ndarray, np.ndarray]] = []
    pose_uid: Dict[Tuple[str, int, int, int], int] = {}
    reuse = {"from_count_stage": 0, "replayed": 0}
    for sname in singles:
        spec = scene_spec(sname)
        sc = build_scene(sname)
        R, t = CC.copy_frames(sc["M"])
        C = sc["copies"]
        per_path = []
        for pname in ctx.p["paths"]:
            eyes, dirs = path_xyz(spec["paths_from"], pname)
            kept = CC.frustum_kept(sc["centres"], sc["radius"], eyes, dirs, fovy_deg=float(fr["fovy_deg"]),
                                   aspect=float(fr["aspect"]), near=float(fr["near"]), far=float(fr["far"]))
            per_path.append((CC.object_frame_eyes(eyes, R, t), CC.object_frame_dirs(dirs, R), kept))
        for zone in HC["zone_deg"]:
            zone = float(zone)
            stored_hits = _MEM.get("hits", {}).get((sname, zone))
            if stored_hits is not None and len(stored_hits) == len(per_path):
                hit_lists = stored_hits
                reuse["from_count_stage"] += 1
            else:
                hit_lists = []
                model_mesh, parts_cache = model_arrays(sc, "shared")
                for eo, do, kept in per_path:
                    F = eo.shape[0]
                    rig_b = np.broadcast_to(sc["rig"][None], (F, C, 3)).reshape(-1, 3)
                    unit_b = np.broadcast_to(sc["unit"][None], (F, C)).reshape(-1)
                    keys = CC.zone_keys(eo.reshape(-1, 3), rig_b, unit_b, zone, spo_h).reshape(F, C)
                    res = CC.replay(eo, keys, kept, model_mesh, sc["rig"], parts_cache, zone, spo_h, L_h,
                                    capacity=cap, record=True)
                    hit_lists.append(res["hit_records"])
                reuse["replayed"] += 1
            counts = [len(h) for h in hit_lists]
            offs = np.cumsum([0] + counts)
            picks = split_hole_sample(int(offs[-1]), int(ctx.p["holes_pairs"]), int(HC["seed"]))
            for g in picks.tolist():
                pi = int(np.searchsorted(offs, g, side="right") - 1)
                f, c, sf, scp = (int(v) for v in hit_lists[pi][g - int(offs[pi])])
                eo, do, _ = per_path[pi]
                ae, ad = eo[f, c].copy(), do[f, c].copy()
                uid_key = (sname, pi, f, c)
                if uid_key not in pose_uid:
                    pose_uid[uid_key] = len(poses)
                    poses.append((ae, ad))
                dist_u = float(np.linalg.norm(ae - rig_T)) / unit_T
                band = int(CC.band_of_distance(np.asarray([dist_u]), edges)[0])
                pairs.append({"scene": sname, "zone": zone, "uid": pose_uid[uid_key], "band": band,
                              "inside": bool(t_lo <= dist_u <= t_hi),
                              "s_eye": eo[sf, scp].copy(), "s_dir": do[sf, scp].copy()})
            print(f"  {sname} zone {zone}: {int(offs[-1])} hits, {len(picks)} sampled", flush=True)
    n_poses = len(poses)
    if n_poses == 0:
        raise Incomplete("no hit was sampled: the holes stage has nothing to compare")
    # truth: idea 149's tool, labels mode, one call for every sampled actual pose (mesh-alone, object frame)
    csv_path = stage / "truth_poses.csv"
    with csv_path.open("w", encoding="utf-8") as fh:
        fh.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n")
        for i, (e, d) in enumerate(poses):
            tg = e + d
            fh.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{tg[0]:.9g},{tg[1]:.9g},{tg[2]:.9g},0,1,0,"
                     f"{float(HC['fovy_deg']):.9g}\n")
    rows_path = stage / "truth_rows.txt"
    rows_path.write_text("".join(f"{i}\n" for i in range(n_poses)), encoding="utf-8")
    fc.run([TOOL, "--mode", "labels", *_tool_common(mesh_args, rig_T, unit_T), "--poses", str(csv_path),
            "--rows", str(rows_path), "--out", str(stage / "truth")], log=stage / "truth.log")
    V = _V()
    P = _parts_count(RIG_MESH)
    raw = np.fromfile(stage / "truth_counts.bin", np.uint32)
    if raw.size != n_poses * P:
        raise fc.StepFailed(f"the tool wrote {raw.size} counts, expected {n_poses} x {P}")
    counts = raw.reshape(n_poses, P)
    vis_all = counts > 0
    # the tool's own parts file, if it writes one, must equal the pinned train_parts.bin (count and order)
    truth_parts = stage / "truth_parts.bin"
    pinned_parts = LABELS / RIG_MESH / "train_parts.bin"
    if truth_parts.is_file():
        parts_check = {"written": True, "parts": truth_parts.stat().st_size // PART_RECORD_BYTES,
                       "pinned_parts": P, "count_equal": truth_parts.stat().st_size == pinned_parts.stat().st_size,
                       "bytes_equal": truth_parts.read_bytes() == pinned_parts.read_bytes()}
    else:
        parts_check = {"written": False}
    parts = V.read_parts(pinned_parts)
    nets = [(int(s),) + _load_net(torch, int(s)) for s in HC["net_seeds"]]
    seeds_n = len(nets)
    seed_labels = [str(s) for s, _t, _z, _e in nets]
    acc: Dict[Tuple[str, float, float, float, Any, str], List[float]] = {}
    B = 64
    for start in range(0, len(pairs), B):
        chunk = pairs[start:start + B]
        geo = np.stack([V.features(parts, p["s_eye"], p["s_dir"], rig_T, unit_T) for p in chunk]).astype(np.float32)
        hidden = []
        for _seed, t_net, zc, emb in nets:
            emb_b = np.broadcast_to(emb[None], (geo.shape[0],) + emb.shape)
            X = np.concatenate([geo, emb_b], axis=2).astype(np.float32)
            hidden.append(cuda_logits(torch, t_net, X) < zc)
        majority = np.sum(np.stack(hidden), axis=0) * 2 > seeds_n
        for k, p in enumerate(chunk):
            vis = vis_all[p["uid"]]
            cnt = counts[p["uid"]].astype(np.int64)
            wrong = majority[k] & vis
            vals = [1.0, float(vis.sum()), float(wrong.sum()), float(cnt[vis].sum()), float(cnt[wrong].sum())]
            vals += [float((hidden[j][k] & vis).sum()) for j in range(seeds_n)]
            groups = ["all", band_names[p["band"]], "inside_trained_range" if p["inside"] else "outside_trained_range"]
            for grp in groups:
                key = (p["scene"], p["zone"], spo_h, L_h, cap_label(cap), grp)
                a = acc.setdefault(key, [0.0] * (5 + seeds_n))
                for i, v in enumerate(vals):
                    a[i] += v
    out_rows: List[Dict[str, Any]] = []
    for (scene, zone, spo, L, capl, grp), a in sorted(acc.items()):
        vp = a[1] or 1.0
        vx = a[3] or 1.0
        row = {"scene": scene, "zone_deg": zone, "shells_per_octave": spo, "leave_scale": L, "capacity": capl,
               "group": grp, "pairs": int(a[0]), "visible_parts": int(a[1]), "wrong_parts_majority": int(a[2]),
               "wrong_share_parts": a[2] / vp, "wrong_share_pixels": a[4] / vx}
        for j, lab in enumerate(seed_labels):
            row[f"wrong_share_seed{lab}"] = a[5 + j] / vp
        out_rows.append(row)
    fields = HOLE_FIELDS + [f"wrong_share_seed{lab}" for lab in seed_labels]
    holes_csv = stage / "holes_rows.csv"
    with holes_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in out_rows:
            w.writerow(r)
    return {"holes_csv": str(holes_csv), "holes_pairs": len(pairs), "truth_poses": n_poses,
            "net_seeds": seed_labels, "holes_reuse": reuse, "truth_parts_check": parts_check,
            "train_range_units": [t_lo, t_hi]}


# -- 05 gpu_infer (reported only; CUDA, no CPU fallback) ----------------------------------------------------------------

def body_gpu_infer(ctx: Context) -> Dict[str, Any]:
    try:
        import torch
    except ImportError as exc:
        raise Incomplete(f"torch is not importable ({exc}); the timing needs the GPU") from exc
    if not torch.cuda.is_available():
        raise Incomplete("CUDA is not visible to torch; the GPU timing needs CUDA (no CPU fallback)")
    G = CFG["gpu"]
    V = _V()
    parts = V.read_parts(LABELS / RIG_MESH / "train_parts.bin")
    tinfo = _pool()[RIG_MESH]
    rig_T = np.asarray(tinfo["rig_centre"], np.float64)
    unit_T = float(tinfo["unit_radius"])
    t_net, _zc, emb = _load_net(torch, int(G["net_seed"]))
    sc = build_scene("S10_T100k1")
    eyes, dirs = path_xyz("S10", "mix_1")
    R, t0 = CC.copy_frames(sc["M"][:1])
    eo = CC.object_frame_eyes(eyes, R, t0)[:, 0, :]
    do = CC.object_frame_dirs(dirs, R)[:, 0, :]
    maxb = int(max(G["batches"]))
    geo = np.stack([V.features(parts, eo[f], do[f], rig_T, unit_T) for f in range(maxb)]).astype(np.float32)
    X_all = np.concatenate([geo, np.broadcast_to(emb[None], (maxb,) + emb.shape)], axis=2).astype(np.float32)
    results = []
    for b in G["batches"]:
        X = np.ascontiguousarray(X_all[:int(b)])
        for _ in range(int(G["warmup"])):
            cuda_logits(torch, t_net, X)
        times = []
        for _ in range(int(G["reps"])):
            t_start = time.perf_counter()
            cuda_logits(torch, t_net, X)
            times.append((time.perf_counter() - t_start) * 1.0e6)
        med = float(np.median(times))
        results.append({"batch": int(b), "per_call_us_median": med, "per_item_us_median": med / int(b),
                        "per_call_us_min": float(min(times)), "reps": int(G["reps"]),
                        "includes": "host-to-device copy, forward on CUDA, device-to-host read-back"})
        print(f"  batch {b}: {med:.1f} us per call, {med / int(b):.2f} us per item", flush=True)
    path = ctx.stage_dir / "gpu_infer.json"
    path.write_text(json.dumps({"torch": torch.__version__, "device": torch.cuda.get_device_name(0),
                                "net": f"seed{G['net_seed']}_all.x149net of {RIG_MESH}", "results": results},
                               indent=2), encoding="utf-8")
    return {"gpu_json": str(path)}


# -- 06 summary (the deciding stage) ----------------------------------------------------------------------------------

def _f(x: Any, nd: int = 3) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


def _read(path: str) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def aggregate(rows: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Per (scene, setting, model): totals over the paths. Hit rate and calls per frame are totals over all frames."""
    groups: Dict[Tuple[str, str, str, str, str, str, str], Dict[str, Any]] = {}
    for r in rows:
        key = (r["scene"], r["copies"], r["zone_deg"], r["shells_per_octave"], r["leave_scale"], r["capacity"], r["model"])
        g = groups.setdefault(key, {"lookups": 0, "hits": 0, "calls": 0, "frames": 0, "zero": 0, "kept": 0,
                                    "entries": [], "bytes": [], "single": r["single_mesh"]})
        g["lookups"] += int(r["lookups"])
        g["hits"] += int(r["hits"])
        g["calls"] += int(r["network_calls"])
        g["frames"] += int(r["frames"])
        g["zero"] += int(r["zero_call_frames"])
        g["kept"] += int(r["frustum_kept_lookups"])
        g["entries"].append(float(r["entries_end"]))
        g["bytes"].append(float(r["cache_bytes_end"]))
    out = []
    for key, g in groups.items():
        scene, copies, zone, spo, L, capl, model = key
        frames = max(g["frames"], 1)
        out.append({"scene": scene, "copies": int(copies), "single_mesh": int(g["single"]), "zone_deg": float(zone),
                    "shells_per_octave": float(spo), "leave_scale": float(L), "capacity": capl, "model": model,
                    "hit_rate": CC.hit_rate(g["hits"], g["lookups"]), "calls_per_frame": g["calls"] / frames,
                    "zero_call_share": g["zero"] / frames, "kept_per_frame": g["kept"] / frames,
                    "entries_mean": float(np.mean(g["entries"])), "cache_mb_mean": float(np.mean(g["bytes"])) / 1.0e6})
    out.sort(key=lambda a: (a["scene"], a["zone_deg"], a["shells_per_octave"], a["leave_scale"],
                            a["capacity"], a["model"]))
    return out


def gaps(agg: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Shared minus per-object, for every scene and setting: in hit rate and in network calls per frame."""
    idx: Dict[Tuple[Any, ...], Dict[str, Dict[str, Any]]] = {}
    for a in agg:
        k = (a["scene"], a["copies"], a["zone_deg"], a["shells_per_octave"], a["leave_scale"], a["capacity"])
        idx.setdefault(k, {})[a["model"]] = a
    out = []
    for k, d in idx.items():
        if "shared" not in d or "per_object" not in d:
            continue
        sh, po = d["shared"], d["per_object"]
        out.append({"scene": k[0], "copies": k[1], "single_mesh": sh["single_mesh"], "zone_deg": k[2],
                    "shells_per_octave": k[3], "leave_scale": k[4], "capacity": k[5],
                    "shared_hit_rate": sh["hit_rate"], "per_object_hit_rate": po["hit_rate"],
                    "gap_hit_rate": sh["hit_rate"] - po["hit_rate"],
                    "shared_calls_per_frame": sh["calls_per_frame"], "per_object_calls_per_frame": po["calls_per_frame"],
                    "gap_calls_per_frame": sh["calls_per_frame"] - po["calls_per_frame"]})
    out.sort(key=lambda g: (g["scene"], g["zone_deg"], g["shells_per_octave"], g["leave_scale"], g["capacity"]))
    return out


def body_summary(ctx: Context) -> Dict[str, Any]:
    rows = _read(ctx.out["count_rows"])
    expected = len(ctx.p["scenes"]) * len(ctx.p["paths"]) * len(settings_grid()) * len(MODELS)
    gate_rows = []
    for r in rows:
        gate_rows.append({
            "unit": (f"{r['scene']}/{r['path']}/z{r['zone_deg']}/s{r['shells_per_octave']}/L{r['leave_scale']}/"
                     f"c{r['capacity']}/{r['model']}"),
            "pins_match": 1.0 if ctx.out["pins_match"] else 0.0,
            "finished": float(r["finished"]), "lookups_equal_kept": float(r["lookups_equal_kept"]),
            "hit_rate_in_unit": float(r["hit_rate_in_unit"]),
            "answered_within_budget": 1.0, "split_identity": 1.0,
        })
    new_rows, new_planned = lod_gate_rows(ctx)
    gate_rows += new_rows
    expected += new_planned
    result = GATE_SPEC.evaluate(gate_rows, expected=expected)
    agg = aggregate(rows)
    gap_rows = gaps(agg)
    frozen = CFG["frozen_setting"]
    fz_zone, fz_spo = float(frozen["zone_deg"]), float(frozen["shells_per_octave"])
    fz_L, fz_cap = float(frozen["leave_scale"]), cap_label(_cap_of(frozen["capacity"]))

    def pick(scene: str, model: str, zone: float, spo: float, L: float, capl: str) -> Optional[Dict[str, Any]]:
        for a in agg:
            if (a["scene"] == scene and a["model"] == model and a["zone_deg"] == zone and a["shells_per_octave"] == spo
                    and a["leave_scale"] == L and a["capacity"] == capl):
                return a
        return None

    singles = [a for a in agg if a["single_mesh"] == 1 and a["model"] == "shared" and a["zone_deg"] == fz_zone
               and a["shells_per_octave"] == fz_spo and a["leave_scale"] == fz_L and a["capacity"] == fz_cap]
    singles.sort(key=lambda a: a["copies"])
    head_rows = [(s["copies"], s["scene"], pick(s["scene"], "per_object", fz_zone, fz_spo, fz_L, fz_cap), s)
                 for s in singles]
    hits_seq = [h[3]["hit_rate"] for h in head_rows]
    counts_ok = [h[3]["calls_per_frame"] < h[2]["calls_per_frame"] for h in head_rows if h[2] is not None]
    rises = len(hits_seq) >= 2 and all(hits_seq[i + 1] >= hits_seq[i] for i in range(len(hits_seq) - 1)) \
        and hits_seq[-1] > hits_seq[0]
    go = bool(rises and counts_ok and all(counts_ok))
    scale_ok = all(counts_ok) if counts_ok else False
    # how many single-mesh settings show the same pattern (reported, not used to choose)
    pattern_settings = 0
    settings_seen = sorted({(a["zone_deg"], a["shells_per_octave"], a["leave_scale"], a["capacity"]) for a in agg})
    for z, sp, lv, cp_ in settings_seen:
        sh = sorted([a for a in agg if a["single_mesh"] == 1 and a["model"] == "shared" and a["zone_deg"] == z
                     and a["shells_per_octave"] == sp and a["leave_scale"] == lv and a["capacity"] == cp_],
                    key=lambda a: a["copies"])
        po = sorted([a for a in agg if a["single_mesh"] == 1 and a["model"] == "per_object" and a["zone_deg"] == z
                     and a["shells_per_octave"] == sp and a["leave_scale"] == lv and a["capacity"] == cp_],
                    key=lambda a: a["copies"])
        if len(sh) >= 2 and len(sh) == len(po):
            rise = all(sh[i + 1]["hit_rate"] >= sh[i]["hit_rate"] for i in range(len(sh) - 1)) and \
                sh[-1]["hit_rate"] > sh[0]["hit_rate"]
            below = all(s_["calls_per_frame"] < p_["calls_per_frame"] for s_, p_ in zip(sh, po))
            if rise and below:
                pattern_settings += 1

    holes = _read(ctx.out["holes_csv"]) if ctx.out.get("holes_csv") else []
    gpu = json.loads(Path(ctx.out["gpu_json"]).read_text(encoding="utf-8")) if ctx.out.get("gpu_json") else {}
    rep = ctx.root / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    for name, data in (("aggregate.csv", agg), ("gaps.csv", gap_rows)):
        with (rep / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0].keys()) if data else ["scene"])
            w.writeheader()
            for a in data:
                w.writerow(a)

    # holes read-out: share of the sampled pairs outside 149's trained distance range, per scene
    outside_share: Dict[str, float] = {}
    by_scene: Dict[str, Dict[str, float]] = {}
    for h in holes:
        if float(h["zone_deg"]) != fz_zone or float(h["shells_per_octave"]) != fz_spo:
            continue
        by_scene.setdefault(h["scene"], {})[h["group"]] = float(h["pairs"])
    for scene, d in by_scene.items():
        tot = d.get("all", 0.0)
        outside_share[scene] = (d.get("outside_trained_range", 0.0) / tot) if tot else float("nan")

    for copies, scene, po, sh in head_rows:
        ctx.metrics[f"hit_rate_shared_{copies}"] = float(sh["hit_rate"])
        if po is not None:
            ctx.metrics[f"hit_rate_per_object_{copies}"] = float(po["hit_rate"])
            ctx.metrics[f"calls_per_frame_shared_{copies}"] = float(sh["calls_per_frame"])
            ctx.metrics[f"calls_per_frame_per_object_{copies}"] = float(po["calls_per_frame"])
    ctx.metrics["settings_with_go_pattern"] = float(pattern_settings)

    Ls: List[str] = [
        f"# Idea 200 summary ({ctx.mode} run): many copies, one shared onion cache (step 1, the count)", "",
        DECLARED, "",
        f"**Validity (gate, deciding): {result.verdict}.** {result.detail}", "",
        "**Scope.** Copies moved, rotated and uniformly scaled in principle; no stretch, no deformation, and idea 166's "
        "scene has no scaling at all. Camera paths from idea 166 (S640: built by 166's build_paths on the S640 layout). "
        "Frustum 45 degrees, near 0.1, far 4000, square. The count stops at the cache: a copy hidden behind another "
        "object is the scene's own depth test and is not counted here. No frame time is claimed. Per-object is one cache "
        "per scene object: the same key, ball, capacity and eviction rule as the shared cache, so the only difference is "
        "who shares it. Ideas 167 and 171 use other slot rules (64 direct-mapped slots; 4 ring anchors).", "",
        f"## Headline: hit rate of the shared cache against the number of copies (frozen setting: zone 2, shells 2.0, "
        f"leave 1.0, capacity {fz_cap})", "",
        "Single-mesh scenes (every copy T100k_1). Hit rate and network calls per frame are totals over the 9 paths. "
        "Copy counts differ in their paths, so the rise with copies alone can be geometry; the gap below is the "
        "like-for-like comparison.", "",
        "| copies | shared hit rate | per-object hit rate | gap (shared minus per-object) | shared calls per frame | "
        "per-object calls per frame | gap in calls per frame | shared cache (MB) |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for copies, scene, po, sh in head_rows:
        g_hit = sh["hit_rate"] - po["hit_rate"] if po else float("nan")
        g_call = sh["calls_per_frame"] - po["calls_per_frame"] if po else float("nan")
        Ls.append(f"| {copies} | {_f(sh['hit_rate'])} | {_f(po['hit_rate']) if po else 'n/a'} | {_f(g_hit)} | "
                  f"{_f(sh['calls_per_frame'], 2)} | {_f(po['calls_per_frame'], 2) if po else 'n/a'} | "
                  f"{_f(g_call, 2)} | {_f(sh['cache_mb_mean'], 2)} |")
    Ls += ["", "## Gap per scene and setting (shared minus per-object)", "",
           "Mean over all settings of each scene, with the range. Every setting is in `reports/gaps.csv` and "
           "`reports/summary.json`.", "",
           "| scene | settings | mean gap in hit rate | min gap | max gap | mean gap in calls per frame | min | max |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for scene in sorted({g["scene"] for g in gap_rows}):
        gs = [g for g in gap_rows if g["scene"] == scene]
        gh = [g["gap_hit_rate"] for g in gs]
        gc = [g["gap_calls_per_frame"] for g in gs]
        Ls.append(f"| {scene} | {len(gs)} | {_f(np.mean(gh))} | {_f(min(gh))} | {_f(max(gh))} | "
                  f"{_f(np.mean(gc), 2)} | {_f(min(gc), 2)} | {_f(max(gc), 2)} |")
    Ls += ["", "## Holes: visible parts served hidden from a stored entry (sampled; reported, not gated)", "",
           "The mask the cache would serve (the network at the stored eye, majority of 3 seeds, CUDA) against idea 149's "
           "tool at the actual eye. Shared cache, unbounded capacity, shells 2.0, leave scale 1.0. Share = wrongly hidden / "
           "visible parts. 'Outside' = the actual eye lies outside 149's trained distance range.", ""]
    if holes:
        Ls += ["| scene | zone (deg) | group | pairs | wrong share of visible parts | wrong share of visible pixels |",
               "|---|---:|---|---:|---:|---:|"]
        for h in holes:
            if h["group"] in ("all", "inside_trained_range", "outside_trained_range"):
                Ls.append(f"| {h['scene']} | {float(h['zone_deg']):g} | {h['group']} | {h['pairs']} | "
                          f"{_f(h['wrong_share_parts'], 4)} | {_f(h['wrong_share_pixels'], 4)} |")
        Ls += ["", "Share of sampled pairs outside 149's trained distance range (frozen zone): "
               + ", ".join(f"{k} {_f(100 * v, 1)} %" for k, v in outside_share.items()) + "."]
        tpc = ctx.out.get("truth_parts_check") or {}
        Ls.append("Tool's parts file against the pinned train_parts.bin: " + (
            "not written by the tool (no truth_parts.bin)." if not tpc.get("written") else
            f"{tpc['parts']} parts vs {tpc['pinned_parts']} pinned; count equal {tpc['count_equal']}; "
            f"bytes (count and order) equal {tpc['bytes_equal']}."))
    else:
        Ls.append("The holes stage wrote no rows.")
    Ls += ["", "## GPU batch timing (torch on CUDA; transfers and read-back included; reported only)", ""]
    if gpu.get("results"):
        Ls += ["| batch | per call (us, median) | per item (us) |", "|---:|---:|---:|"]
        for r in gpu["results"]:
            Ls.append(f"| {r['batch']} | {_f(r['per_call_us_median'], 1)} | {_f(r['per_item_us_median'], 2)} |")
    else:
        Ls.append("No GPU timing was written.")
    Ls += ["", "## Read-out (go / stop)", "",
           ("**GO**" if go else "**STOP**") + ": go if, in the single-mesh scenes at the frozen setting, the shared cache's "
           "hit rate rises with the copy count and its network calls per frame are below the per-object arm's at every "
           "copy count.",
           f"- hit rate rises with the copy count: {'yes' if rises else 'no'}.",
           f"- shared calls per frame below per-object at every copy count: {'yes' if scale_ok else 'no'}.",
           f"- single-mesh settings (of {len(settings_seen)}) where the same pattern holds: {pattern_settings}. "
           "Reported for information; the read-out uses the frozen setting only.", "",
           "## What the count does not cover", "",
           "- A copy hidden behind a different object: the scene's own depth test, not counted here.",
           "- Frame time: no time is claimed. The GPU rows are per call and per item only.",
           "- Copies moved and rotated (uniform scale in principle only); no stretch, no deformation.",
           "- Holes: a sample of hits (400 per single-mesh scene and zone); the truth is the mesh alone (idea 149's tool), "
           "not the scene with other objects; the sample is at unbounded capacity only.", "",
           "A passing validity gate means the count is valid. It never means that a method wins.", ""]
    Ls += new_summary_sections(ctx)
    report = rep / "summary.md"
    report.write_text("\n".join(Ls), encoding="utf-8")
    (rep / "summary.json").write_text(json.dumps({
        "verdict": result.verdict, "go": go, "rises": rises, "calls_below_at_every_copy_count": scale_ok,
        "single_mesh_settings_with_pattern": pattern_settings, "settings_total": len(settings_seen),
        "headline": [{"copies": c, "scene": s, "shared_hit_rate": sh["hit_rate"],
                      "per_object_hit_rate": (po["hit_rate"] if po else None),
                      "shared_calls_per_frame": sh["calls_per_frame"],
                      "per_object_calls_per_frame": (po["calls_per_frame"] if po else None)}
                     for c, s, po, sh in head_rows],
        "gaps": gap_rows, "holes_outside_trained_range_share_frozen_zone": outside_share,
        "holes_reuse": ctx.out.get("holes_reuse"), "truth_parts_check": ctx.out.get("truth_parts_check"),
        "rebuild_sha256": ctx.out.get("rebuild_sha256"),
    }, indent=2, default=float), encoding="utf-8")
    print(f"  validity: {result.verdict} ({result.passed}/{result.total} replay runs); read-out: "
          f"{'GO' if go else 'STOP'}", flush=True)
    if ctx.mode == "quick":
        raise Incomplete("quick run: two scenes and two paths, wiring only, never a verdict")
    return ctx.decide_gate(result, report="reports/summary.md", note=DECLARED)


# -- second count (2026-11-26): distance-aware zone, inference budget, pixel-weighted holes ----------------------------
# New stages and summary sections only: the first count's stages above are not changed.

LC_SPO = float(CFG["lod"]["shells_per_octave"])


def _div(a: float, b: float) -> float:
    return float(a) / float(b) if b else 0.0


def _pct(x: float) -> str:
    return "n/a" if not math.isfinite(float(x)) else f"{100.0 * float(x):.1f} %"


def _lod_grid() -> List[Dict[str, Any]]:
    g = CFG["lod"]
    out: List[Dict[str, Any]] = []
    for d0 in g["d0"]:
        for p in g["p"]:
            for zmax in g["zmax"]:
                for L in g["leave_scale"]:
                    out.append({"z0": float(g["z0"]), "d0": float(d0), "p": float(p), "zmax": float(zmax),
                                "L": float(L),
                                "label": f"lod d0={float(d0):g} p={float(p):g} zmax={float(zmax):g} L={float(L):g}"})
    return out


def _fixed_arm(zone: float, L: float = 1.0) -> Dict[str, Any]:
    """A constant zone: z0 = zmax = zone (the clamp is then constant), as in the first count."""
    return {"z0": float(zone), "d0": 1.0, "p": 1.0, "zmax": float(zone), "L": float(L),
            "label": f"fixed zone {float(zone):g} L={float(L):g}"}


def _prep(sname: str, pname: str) -> Tuple[Dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    """Scene, object-frame eyes and directions (F, C, 3), and the frustum-kept mask (F, C) of one path."""
    spec = scene_spec(sname)
    sc = build_scene(sname)
    R, t = CC.copy_frames(sc["M"])
    eyes, dirs = path_xyz(spec["paths_from"], pname)
    fr = CFG["frustum"]
    kept = CC.frustum_kept(sc["centres"], sc["radius"], eyes, dirs, fovy_deg=float(fr["fovy_deg"]),
                           aspect=float(fr["aspect"]), near=float(fr["near"]), far=float(fr["far"]))
    return sc, CC.object_frame_eyes(eyes, R, t), CC.object_frame_dirs(dirs, R), kept


def _arm_row(sname: str, sc: Dict[str, Any], pname: str, arm: Dict[str, Any], model: str, budget: Optional[int],
             res: Dict[str, Any], F: int, kept_total: int) -> Dict[str, Any]:
    cat = res["cat_tot"]
    lookups = int(res["lookups"])
    hits = int(cat[0] + cat[1])
    hr = _div(hits, lookups)
    st = res["stale_angles"]
    sr = res["stale_runs"]
    return {
        "scene": sname, "copies": sc["copies"], "single_mesh": int(sc["single"]), "path": pname,
        "setting": arm["label"], "z0": arm["z0"], "d0": arm["d0"], "p": arm["p"], "zmax": arm["zmax"],
        "leave_scale": arm["L"], "capacity": "none", "model": model,
        "budget": "none" if budget is None else int(budget),
        "frames": res["frames"], "frustum_kept_lookups": kept_total, "lookups": lookups,
        "fresh_held": int(cat[0]), "fresh_table": int(cat[1]), "hits": hits, "hit_rate": hr,
        "answered": int(cat[2]), "stale": int(cat[3]), "unculled": int(cat[4]),
        "fresh_share": hr, "answered_share": _div(cat[2], lookups), "stale_share": _div(cat[3], lookups),
        "unculled_share": _div(cat[4], lookups),
        "misses": res["misses"], "network_calls": res["network_calls"],
        "calls_per_frame": _div(res["network_calls"], F), "max_calls_per_frame": res["max_calls_per_frame"],
        "zero_call_frames": res["zero_call_frames"], "zero_call_share": _div(res["zero_call_frames"], F),
        "entries_end": res["entries_end"], "cache_bytes_end": res["cache_bytes_end"],
        "stale_angle_mean_deg": float(st.mean()) if st.size else 0.0,
        "stale_angle_p95_deg": float(np.percentile(st, 95)) if st.size else 0.0,
        "stale_frames_mean": float(sr.mean()) if sr.size else 0.0,
        "stale_frames_p95": float(np.percentile(sr, 95)) if sr.size else 0.0,
        "budget_violations": res["budget_violations"], "identity_violations": res["identity_violations"],
        "lookups_equal_kept": int(lookups == kept_total), "hit_rate_in_unit": int(0.0 <= hr <= 1.0),
        "finished": int(F == FRAMES and res["frames"] == FRAMES), "pins_match": 1,
        "answered_within_budget": int(res["budget_violations"] == 0),
        "split_identity": int(res["identity_violations"] == 0 and int(cat.sum()) == kept_total),
    }


def _write_rows(path: Path, rows: List[Dict[str, Any]]) -> None:
    keys = list(rows[0].keys()) if rows else ["scene"]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def body_count_lod(ctx: Context) -> Dict[str, Any]:
    """The distance-aware zone grid, both cache models, every scene and path; no budget; unbounded capacity."""
    grid = _lod_grid()
    rows: List[Dict[str, Any]] = []
    hist: Dict[str, Dict[int, int]] = {}
    nearest: Dict[str, int] = {}
    for sname in ctx.p["scenes"]:
        for pname in ctx.p["paths"]:
            sc, eo, do, kept = _prep(sname, pname)
            F = eo.shape[0]
            kept_total = int(kept.sum())
            dist_u = np.linalg.norm(eo - sc["rig"][None], axis=2) / sc["unit"][None]
            shells = np.floor(np.log2(np.maximum(dist_u, 1e-12)) * LC_SPO).astype(np.int64)[kept]
            if shells.size:
                vals, cnts = np.unique(shells, return_counts=True)
                hh = hist.setdefault(sname, {})
                for v, cc in zip(vals.tolist(), cnts.tolist()):
                    hh[v] = hh.get(v, 0) + int(cc)
                nearest[sname] = min(nearest.get(sname, 10 ** 9), int(vals.min()))
            pre_cache: Dict[Tuple[float, float, float], Any] = {}  # keys per (d0, p, zmax), shared by L and model
            for model in MODELS:
                cache_of, parts = model_arrays(sc, model)
                for arm in grid:
                    zk = (arm["d0"], arm["p"], arm["zmax"])
                    if zk not in pre_cache:
                        pre_cache[zk] = LC.precompute_keys(eo, sc["rig"], sc["unit"], arm["z0"], arm["d0"],
                                                           arm["p"], arm["zmax"], LC_SPO)
                    res = LC.lod_replay(eo, kept, cache_of, sc["rig"], sc["unit"], parts, arm["z0"], arm["d0"],
                                        arm["p"], arm["zmax"], LC_SPO, arm["L"], budget=None, capacity=None,
                                        pre=pre_cache[zk])
                    rows.append(_arm_row(sname, sc, pname, arm, model, None, res, F, kept_total))
            print(f"  {sname} {pname}: {len(grid)} lod settings x 2 models", flush=True)
    lod_path = ctx.stage_dir / "lod_rows.csv"
    _write_rows(lod_path, rows)
    shell_rows: List[Dict[str, Any]] = []
    uniq = sorted({(a["d0"], a["p"], a["zmax"]) for a in grid})
    for sname, hh in sorted(hist.items()):
        total = float(sum(hh.values()))
        for s in sorted(hh):
            for d0, p, zmax in uniq:
                z = float(LC.zone_of_shell(s, CFG["lod"]["z0"], d0, p, zmax, LC_SPO))
                shell_rows.append({"scene": sname, "shell": s, "lower_edge_units": 2.0 ** (s / LC_SPO),
                                   "share_of_kept_copies": hh[s] / total, "d0": d0, "p": p, "zmax": zmax,
                                   "zone_deg": z})
    shell_path = ctx.stage_dir / "lod_shell_table.csv"
    if shell_rows:
        _write_rows(shell_path, shell_rows)
    return {"lod_rows": str(lod_path), "lod_shell_table": str(shell_path), "nearest_shell": nearest,
            "lod_rows_n": len(rows)}


def body_count_budget(ctx: Context) -> Dict[str, Any]:
    """Fixed zone 2 and the best distance-aware setting, shared model, budgets None (unbudgeted), 1, 4, 16."""
    z0 = float(CFG["lod"]["z0"])
    nearest = {k: int(v) for k, v in ctx.out["nearest_shell"].items()}
    key = "S640_T100k1" if "S640_T100k1" in nearest else "S10_T100k1"
    if key not in nearest:
        raise Incomplete("no nearest occupied shell for the choice of the distance-aware setting")
    frozen_L = float(CFG["frozen_setting"]["leave_scale"])
    lod_rows = [r for r in _read(ctx.out["lod_rows"]) if r["scene"] == key and r["model"] == "shared"
                and float(r["leave_scale"]) == frozen_L]  # leave scale 1.2 rows are reported, not chosen
    best = LC.choose_best(lod_rows, nearest[key], z0, LC_SPO)
    best["scene_used"] = key
    print(f"  choice of the distance-aware setting (made before any holes): {best['label']}; {best['rule']}; "
          f"{best['candidates']} candidates; {best['calls_per_frame']:.3f} shared calls per frame at {key}; "
          f"zone at the nearest occupied shell (shell {best['nearest_shell']}) = {best['zone_at_nearest']:g}", flush=True)
    arms = [_fixed_arm(2.0), dict(best)]
    budgets: List[Optional[int]] = [None] + [int(b) for b in CFG["budget"]["B"]]
    rows: List[Dict[str, Any]] = []
    groups: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for sname in ctx.p["scenes"]:
        for pname in ctx.p["paths"]:
            sc, eo, do, kept = _prep(sname, pname)
            F = eo.shape[0]
            kept_total = int(kept.sum())
            cache_of, parts = model_arrays(sc, "shared")
            for arm in arms:
                for B in budgets:
                    res = LC.lod_replay(eo, kept, cache_of, sc["rig"], sc["unit"], parts, arm["z0"], arm["d0"],
                                        arm["p"], arm["zmax"], LC_SPO, arm["L"], budget=B, capacity=None)
                    rows.append(_arm_row(sname, sc, pname, arm, "shared", B, res, F, kept_total))
                    bl = "none" if B is None else str(int(B))
                    g = groups.setdefault((sname, arm["label"], bl), {
                        "frames": 0, "lookups": 0, "tot": np.zeros(5, np.int64), "calls": 0, "calls_max": 0,
                        "angles": [], "runs": [], "shell": np.zeros((N_SHELL_OUT, 5), np.int64), "viol": 0,
                        "ident": 0, "kept": 0})
                    g["frames"] += F
                    g["lookups"] += int(res["lookups"])
                    g["tot"] += res["cat_tot"]
                    g["calls"] += int(res["network_calls"])
                    g["calls_max"] = max(g["calls_max"], int(res["max_calls_per_frame"]))
                    g["angles"].append(res["stale_angles"])
                    g["runs"].append(res["stale_runs"])
                    g["shell"] += res["shell_cat"][:N_SHELL_OUT]
                    g["viol"] += int(res["budget_violations"])
                    g["ident"] += int(res["identity_violations"])
                    g["kept"] += kept_total
    # reconciliation: the unbudgeted fixed zone 2 arm against the first count's rows (not a gate)
    first = [r for r in _read(ctx.out["count_rows"]) if r["model"] == "shared" and r["capacity"] == "none"
             and float(r["zone_deg"]) == 2.0 and float(r["shells_per_octave"]) == 2.0 and float(r["leave_scale"]) == 1.0]
    recon: Dict[str, Any] = {}
    for sname in ctx.p["scenes"]:
        g = groups.get((sname, _fixed_arm(2.0)["label"], "none"))
        fr_rows = [r for r in first if r["scene"] == sname]
        if g is None or not fr_rows:
            continue
        mine_h = int(g["tot"][0] + g["tot"][1])
        mine_c = int(g["calls"])
        first_h = sum(int(r["hits"]) for r in fr_rows)
        first_c = sum(int(r["network_calls"]) for r in fr_rows)
        recon[sname] = {"hits_mine": mine_h, "hits_first_count": first_h, "calls_mine": mine_c,
                        "calls_first_count": first_c, "equal": bool(mine_h == first_h and mine_c == first_c)}
    # parity: the unbudgeted fixed zone 2 replay must reproduce the first count's hits and calls in every scene
    bad_parity = [s for s, v in recon.items() if not v["equal"]]
    if bad_parity:
        raise fc.StepFailed(f"lod replay differs from the first count in {bad_parity}: {recon}")
    # summaries per group (budget summary, shell split)
    sum_rows: List[Dict[str, Any]] = []
    shell_rows2: List[Dict[str, Any]] = []
    for (sname, arm_label, bl), g in sorted(groups.items()):
        ang = np.concatenate(g["angles"]) if g["angles"] else np.zeros(0)
        runs_a = np.concatenate(g["runs"]) if g["runs"] else np.zeros(0, np.int64)
        lk = max(g["lookups"], 1)
        sum_rows.append({
            "scene": sname, "arm": arm_label, "budget": bl, "frames": g["frames"], "lookups": g["lookups"],
            "answered_calls_per_frame": _div(g["calls"], g["frames"]), "max_calls_per_frame": g["calls_max"],
            "fresh_share": _div(g["tot"][0] + g["tot"][1], lk), "answered_share": _div(g["tot"][2], lk),
            "stale_share": _div(g["tot"][3], lk), "unculled_share": _div(g["tot"][4], lk),
            "stale_angle_mean_deg": float(ang.mean()) if ang.size else 0.0,
            "stale_angle_p95_deg": float(np.percentile(ang, 95)) if ang.size else 0.0,
            "stale_frames_mean": float(runs_a.mean()) if runs_a.size else 0.0,
            "stale_frames_p95": float(np.percentile(runs_a, 95)) if runs_a.size else 0.0,
            "budget_violations": g["viol"], "identity_violations": g["ident"],
        })
        for s in range(N_SHELL_OUT):
            tot = g["shell"][s]
            n_s = int(tot.sum())
            if n_s == 0:
                continue
            shell_rows2.append({"scene": sname, "arm": arm_label, "budget": bl, "shell": s - SHELL_OFF_OUT,
                                "lower_edge_units": 2.0 ** ((s - SHELL_OFF_OUT) / LC_SPO), "lookups": n_s,
                                "fresh_share": _div(tot[0] + tot[1], n_s), "answered_share": _div(tot[2], n_s),
                                "stale_share": _div(tot[3], n_s), "unculled_share": _div(tot[4], n_s)})
    rep_rows = rows
    b_path = ctx.stage_dir / "budget_rows.csv"
    _write_rows(b_path, rep_rows)
    s_path = ctx.stage_dir / "budget_summary.csv"
    _write_rows(s_path, sum_rows)
    h_path = ctx.stage_dir / "budget_shell.csv"
    _write_rows(h_path, shell_rows2)
    return {"budget_rows": str(b_path), "budget_summary": str(s_path), "budget_shell": str(h_path),
            "best_lod": best, "budget_reconcile": recon, "budget_rows_n": len(rep_rows)}


N_SHELL_OUT = LC.N_SHELL
SHELL_OFF_OUT = LC.SHELL_OFF


def split_hole_sample_lod(total: int, n: int, seed: int) -> np.ndarray:
    """Seeded sample without replacement of the served lookups (sorted positions). All when fewer than n."""
    rng = np.random.default_rng(int(seed))
    k = min(int(n), int(total))
    if k <= 0:
        return np.zeros(0, np.int64)
    return np.sort(rng.choice(int(total), size=k, replace=False)).astype(np.int64)


def body_holes_lod(ctx: Context) -> Dict[str, Any]:
    """Pixel-weighted holes for the single-mesh scenes listed in holes_lod: four arms; served lookups only."""
    try:
        import torch  # lazy: this stage alone runs the network, on CUDA
    except ImportError as exc:
        raise Incomplete(f"torch is not importable ({exc}); the holes stage runs the network on CUDA only") from exc
    if not torch.cuda.is_available():
        raise Incomplete("CUDA is not visible to torch; the holes_lod stage runs the network on CUDA only (no CPU fallback)")
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built")
    H = CFG["holes_lod"]
    stage = ctx.stage_dir
    best = dict(ctx.out["best_lod"])
    B_arm = int(H["budget_B"])
    arms: List[Tuple[str, Dict[str, Any], Optional[int]]] = [
        ("fixed_zone_2", _fixed_arm(2.0), None),
        ("fixed_zone_16", _fixed_arm(16.0), None),
        ("best_lod", best, None),
        (f"best_lod_budget_{B_arm}", best, B_arm),
    ]
    fc.run([TOOL, "--mode", "selfcheck"], log=stage / "selfcheck.log")
    mesh_args = _mesh_args()
    tinfo = _pool()[RIG_MESH]
    rig_T = np.asarray(tinfo["rig_centre"], np.float64)
    unit_T = float(tinfo["unit_radius"])
    edges = tuple(float(v) for v in H["band_edges"])
    band_names = list(H["band_names"])
    if ctx.mode == "quick":
        scenes = [s for s in ctx.p["scenes"] if scene_spec(s)["single"]][:1]
        n_arm = int(ctx.p["holes_pairs"])
    else:
        scenes = [s for s in H["scenes"] if s in ctx.p["scenes"]]
        n_arm = int(H["pairs_per_arm"])
    if not scenes:
        raise Incomplete("no holes_lod scene is in this run")
    pairs: List[Dict[str, Any]] = []
    poses: List[Tuple[np.ndarray, np.ndarray]] = []
    pose_uid: Dict[Tuple[str, int, int, int], int] = {}
    arm_info: Dict[Tuple[str, str], Dict[str, int]] = {}
    spo = LC_SPO
    for sname in scenes:
        prepped = [_prep(sname, pname) for pname in ctx.p["paths"]]
        sc = prepped[0][0]
        cache_of, parts = model_arrays(sc, "shared")
        for arm_name, arm, B in arms:
            served: List[np.ndarray] = []
            lookups_t = 0
            unc_t = 0
            for _s, eo, do, kept in prepped:
                res = LC.lod_replay(eo, kept, cache_of, sc["rig"], sc["unit"], parts, arm["z0"], arm["d0"], arm["p"],
                                    arm["zmax"], spo, arm["L"], budget=B, capacity=None, record=True)
                ev = res["events"]
                lookups_t += int(res["lookups"])
                unc_t += int(res["cat_tot"][4])
                served.append(ev[ev[:, 4] != 4])
            counts = [len(x) for x in served]
            offs = np.cumsum([0] + counts)
            picks = split_hole_sample_lod(int(offs[-1]), n_arm, int(H["seed"]))
            for g in picks.tolist():
                pi = int(np.searchsorted(offs, g, side="right") - 1)
                f, c, sf, scp, cat = (int(v) for v in served[pi][g - int(offs[pi])])
                _s, eo, do, _k = prepped[pi]
                ae = eo[f, c].copy()
                ad = do[f, c].copy()
                uk = (sname, pi, f, c)
                if uk not in pose_uid:
                    pose_uid[uk] = len(poses)
                    poses.append((ae, ad))
                dist_u = float(np.linalg.norm(ae - rig_T)) / unit_T
                band = int(CC.band_of_distance(np.asarray([dist_u]), edges)[0])
                pairs.append({"scene": sname, "arm": arm_name, "uid": pose_uid[uk], "band": band, "cat": cat,
                              "s_eye": eo[sf, scp].copy(), "s_dir": do[sf, scp].copy()})
            arm_info[(sname, arm_name)] = {"lookups": lookups_t, "unculled": unc_t, "served": int(offs[-1])}
            print(f"  {sname} {arm_name}: {int(offs[-1])} served lookups, {len(picks)} sampled", flush=True)
    if not poses:
        raise Incomplete("no served lookup was sampled: holes_lod has nothing to compare")
    csv_path = stage / "truth_poses_lod.csv"
    with csv_path.open("w", encoding="utf-8") as fh:
        fh.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n")
        for i, (e, d) in enumerate(poses):
            tg = e + d
            fh.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{tg[0]:.9g},{tg[1]:.9g},{tg[2]:.9g},0,1,0,"
                     f"{float(CFG['holes']['fovy_deg']):.9g}\n")
    rows_path = stage / "truth_rows_lod.txt"
    rows_path.write_text("".join(f"{i}\n" for i in range(len(poses))), encoding="utf-8")
    fc.run([TOOL, "--mode", "labels", *_tool_common(mesh_args, rig_T, unit_T), "--poses", str(csv_path),
            "--rows", str(rows_path), "--out", str(stage / "truth_lod")], log=stage / "truth_lod.log")
    P = _parts_count(RIG_MESH)
    raw = np.fromfile(stage / "truth_lod_counts.bin", np.uint32)
    if raw.size != len(poses) * P:
        raise fc.StepFailed(f"the tool wrote {raw.size} counts, expected {len(poses)} x {P}")
    counts = raw.reshape(len(poses), P)
    vis_all = counts > 0
    V = _V()
    parts_arr = V.read_parts(LABELS / RIG_MESH / "train_parts.bin")
    pinned_parts = LABELS / RIG_MESH / "train_parts.bin"
    truth_parts = stage / "truth_lod_parts.bin"  # written by the tool only when it writes a parts file
    if truth_parts.is_file():
        parts_check = {"written": True, "parts": truth_parts.stat().st_size // PART_RECORD_BYTES,
                       "pinned_parts": P, "count_equal": truth_parts.stat().st_size == pinned_parts.stat().st_size,
                       "bytes_equal": truth_parts.read_bytes() == pinned_parts.read_bytes()}
    else:
        parts_check = {"written": False}
    nets = [_load_net(torch, int(s)) for s in CFG["holes"]["net_seeds"]]
    acc: Dict[Tuple[str, str, str], Dict[str, float]] = {}
    for start in range(0, len(pairs), 64):
        chunk = pairs[start:start + 64]
        geo = np.stack([V.features(parts_arr, p["s_eye"], p["s_dir"], rig_T, unit_T) for p in chunk]).astype(np.float32)
        hidden = []
        for t_net, zc, emb in nets:
            X = np.concatenate([geo, np.broadcast_to(emb[None], (geo.shape[0],) + emb.shape)], axis=2).astype(np.float32)
            hidden.append(cuda_logits(torch, t_net, X) < zc)
        majority = np.sum(np.stack(hidden), axis=0) * 2 > len(nets)
        for k, p in enumerate(chunk):
            vis = vis_all[p["uid"]]
            cnt = counts[p["uid"]].astype(np.int64)
            wrong = majority[k] & vis
            v_parts = float(vis.sum())
            w_parts = float(wrong.sum())
            v_px = float(cnt[vis].sum())
            w_px = float(cnt[wrong].sum())
            for grp in ("all", band_names[p["band"]]):
                a = acc.setdefault((p["scene"], p["arm"], grp), {
                    "pairs": 0.0, "lw_parts": [], "lv_parts": [], "lw_px": [], "lv_px": []})
                a["pairs"] += 1
                a["lw_parts"].append(w_parts)
                a["lv_parts"].append(v_parts)
                a["lw_px"].append(w_px)
                a["lv_px"].append(v_px)
    out_rows: List[Dict[str, Any]] = []
    for (scene, arm_name, grp), a in sorted(acc.items()):
        info = arm_info.get((scene, arm_name), {"lookups": 0, "unculled": 0, "served": 0})
        out_rows.append({
            "scene": scene, "arm": arm_name, "group": grp, "pairs": int(a["pairs"]),
            "mean_wrong_share_parts": LC.mean_share(a["lw_parts"], a["lv_parts"]),
            "mean_wrong_share_pixels": LC.mean_share(a["lw_px"], a["lv_px"]),
            "pooled_pixel_share": LC.pooled_share(a["lw_px"], a["lv_px"]),
            "pooled_part_share": LC.pooled_share(a["lw_parts"], a["lv_parts"]),
            "arm_lookups": info["lookups"], "arm_served_share": _div(info["served"], info["lookups"]),
            "arm_unculled_share": _div(info["unculled"], info["lookups"]),
        })
    holes_metrics = {f"{r['arm']}|{r['scene']}": r["pooled_pixel_share"] for r in out_rows if r["group"] == "all"}
    h_path = stage / "holes_lod_rows.csv"
    _write_rows(h_path, out_rows)
    return {"holes_lod_rows": str(h_path), "holes_lod_pairs": len(pairs), "holes_lod_poses": len(poses),
            "holes_lod_parts_check": parts_check, "holes_lod_metrics": holes_metrics}


def lod_gate_rows(ctx: Context) -> Tuple[List[Dict[str, Any]], int]:
    """Validity rows of the new replays (the same criteria as the first count, plus the budget checks)."""
    rows: List[Dict[str, Any]] = []
    pins = 1.0 if ctx.out["pins_match"] else 0.0
    for tag, path in (("lod", ctx.out["lod_rows"]), ("budget", ctx.out["budget_rows"])):
        for r in _read(path):
            rows.append({
                "unit": f"{tag}/{r['scene']}/{r['path']}/{r['setting']}/budget {r['budget']}/{r['model']}",
                "pins_match": pins, "finished": float(r["finished"]),
                "lookups_equal_kept": float(r["lookups_equal_kept"]),
                "hit_rate_in_unit": float(r["hit_rate_in_unit"]),
                "answered_within_budget": float(r["answered_within_budget"]),
                "split_identity": float(r["split_identity"]),
            })
    n_scene_paths = len(ctx.p["scenes"]) * len(ctx.p["paths"])
    planned = n_scene_paths * len(_lod_grid()) * len(MODELS) + n_scene_paths * 2 * (1 + len(CFG["budget"]["B"]))
    return rows, planned


def new_summary_sections(ctx: Context) -> List[str]:
    """The three new summary sections, each with one plain sentence on the effect and a 'what this does not say' line."""
    lod = _read(ctx.out["lod_rows"])
    bsum = _read(ctx.out["budget_summary"])
    bshell = _read(ctx.out["budget_shell"])
    holes = _read(ctx.out["holes_lod_rows"])
    best = ctx.out["best_lod"]
    first = _read(ctx.out["count_rows"])
    lines: List[str] = []
    summ: Dict[str, Any] = {"best_lod": best, "budget_reconcile": ctx.out.get("budget_reconcile", {})}

    def pool(rows: List[Dict[str, str]], keyf: Callable[[Dict[str, str]], Optional[str]]) -> Dict[Tuple[str, str], Dict[str, float]]:
        out: Dict[Tuple[str, str], Dict[str, float]] = {}
        for r in rows:
            k = keyf(r)
            if k is None:
                continue
            a = out.setdefault(k, {"lookups": 0.0, "hits": 0.0, "calls": 0.0, "frames": 0.0, "zero": 0.0,
                                   "entries": 0.0, "bytes": 0.0, "n": 0.0})
            a["lookups"] += float(r["lookups"])
            a["hits"] += float(r["hits"])
            a["calls"] += float(r["network_calls"])
            a["frames"] += float(r["frames"])
            a["zero"] += float(r["zero_call_frames"])
            a["entries"] += float(r["entries_end"])
            a["bytes"] += float(r["cache_bytes_end"])
            a["n"] += 1.0
        return out

    def first_key(r: Dict[str, str]) -> Optional[str]:
        if r["model"] != "shared" or r["capacity"] != "none" or float(r["shells_per_octave"]) != 2.0:
            return None
        if float(r["zone_deg"]) not in (2.0, 16.0):
            return None
        return f"fixed zone {float(r['zone_deg']):g} L={float(r['leave_scale']):g}"

    def lod_key(r: Dict[str, str]) -> Optional[str]:
        return r["setting"] if r["model"] == "shared" else None

    fa = pool(first, lambda r: (r["scene"], first_key(r)) if first_key(r) else None)
    la = pool(lod, lambda r: (r["scene"], lod_key(r)) if lod_key(r) else None)
    best_label = best["label"]
    scenes_all = sorted({k[0] for k in fa} | {k[0] for k in la})

    def stats(a: Dict[str, float]) -> Tuple[float, float, float, float, float]:
        return (_div(a["hits"], a["lookups"]), _div(a["calls"], a["frames"]), _div(a["zero"], a["frames"]),
                _div(a["entries"], a["n"]), _div(a["bytes"], a["n"]) / 1.0e6)

    ns = ctx.out.get("nearest_shell", {}).get("S640_T100k1")
    ns_txt = (f"the nearest occupied shell at S640 is {int(ns)} (lower edge {2.0 ** (int(ns) / LC_SPO):.2f} units)"
              if ns is not None else "no nearest occupied shell was recorded")
    lines += [f"Choice: {best['candidates']} of the 12 settings at leave scale 1.0 keep the zone at the nearest occupied "
              f"shell at z0 (the rule); {ns_txt}. The choice uses leave scale 1.0 only, like the fixed zones.", "",
              "## Distance-aware zone", "",
              "Shared model, shells 2.0, unbounded capacity, every path pooled per scene. Fixed zones 2 and 16 degrees "
              "are read from the first count (not recomputed). Best = " + best["label"] + " (" + RULE_SHORT + ").", "",
              "| scene | arm | hit rate | network calls per frame | share of frames with no call | entries (mean per "
              "path) | cache MB (mean per path) |", "|---|---|---:|---:|---:|---:|---:|"]
    for s in scenes_all:
        arms_here = [("fixed zone 2 degrees L=1", fa.get((s, "fixed zone 2 L=1"))),
                     ("fixed zone 16 degrees L=1", fa.get((s, "fixed zone 16 L=1"))),
                     (f"best distance-aware ({best['label']})", la.get((s, best_label)))]
        for lab, a in arms_here:
            if a is None:
                continue
            h, c, z, e, m = stats(a)
            lines.append(f"| {s} | {lab} | {_pct(h)} | {c:.2f} | {_pct(z)} | {e:.0f} | {m:.2f} |")
    f2 = fa.get(("S640_T100k1", "fixed zone 2 L=1"))
    bs = la.get(("S640_T100k1", best_label))
    if f2 and bs:
        c2, cb = stats(f2)[1], stats(bs)[1]
        h2, hb = stats(f2)[0], stats(bs)[0]
        lines += ["", f"At S640 the best distance-aware setting needs {cb:.2f} network calls per frame against {c2:.2f} "
                  f"for the fixed 2 degree zone ({_pct(_div(c2 - cb, c2))} fewer), with a hit rate of {_pct(hb)} against "
                  f"{_pct(h2)}."]
        summ["S640_calls_fixed2"] = c2
        summ["S640_calls_best"] = cb
    lines += ["", "Distribution of copies by distance shell and the zone each shell gets (S640, best setting and zone 2):", ""]
    if ctx.out.get("lod_shell_table"):
        for r in _read(ctx.out["lod_shell_table"]):
            if r["scene"] == "S640_T100k1" and float(r["d0"]) == float(best["d0"]) and float(r["p"]) == float(best["p"]) \
                    and float(r["zmax"]) == float(best["zmax"]):
                lines.append(f"- shell {r['shell']} (lower edge {float(r['lower_edge_units']):.2f} units): "
                             f"{_pct(float(r['share_of_kept_copies']))} of kept copies, zone {float(r['zone_deg']):g} "
                             f"degrees (fixed 2 degrees: 2).")
    lines += ["", "What this does not say: no frame time; uniform scale only, no stretch, no deformation; the cache "
              "stops at the mask, and the network was trained for 1.6 to 9.5 units.", ""]

    # budget
    lines += ["## Inference budget with priority by screen size", "",
              "Shared model. Per frame at most B network answers; misses ranked by screen size (largest first). Unanswered "
              "misses are served stale (held entry) or unculled (no mask). Budget none = the unbudgeted run of the same setting. "
              "Stale frames count kept frames only (frames in which the copy is in view).",
              "", "| scene | arm | budget | answered calls per frame (max) | fresh share | answered this frame share | "
              "stale share | unculled share | stale angle mean / p95 (deg) | stale frames mean / p95 |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in bsum:
        if r["scene"] not in ("S160_T100k1", "S640_T100k1"):
            continue
        lines.append(f"| {r['scene']} | {r['arm']} | {r['budget']} | {float(r['answered_calls_per_frame']):.2f} "
                     f"({r['max_calls_per_frame']}) | {_pct(r['fresh_share'])} | {_pct(r['answered_share'])} | "
                     f"{_pct(r['stale_share'])} | "
                     f"{_pct(r['unculled_share'])} | {float(r['stale_angle_mean_deg']):.2f} / "
                     f"{float(r['stale_angle_p95_deg']):.2f} | {float(r['stale_frames_mean']):.2f} / "
                     f"{float(r['stale_frames_p95']):.2f} |")
    bsel = {(r["arm"], r["budget"]): r for r in bsum if r["scene"] == "S640_T100k1"}
    bb = bsel.get((best_label, "4"))
    bn = bsel.get((best_label, "none"))
    bf = bsel.get((_fixed_arm(2.0)["label"], "none"))
    if bb and bn and bf:
        lines += ["", f"At S640 with 4 answers per frame, the best distance-aware setting serves {_pct(bb['fresh_share'])} of "
                  f"its lookups fresh (unbudgeted: {_pct(bn['fresh_share'])}; fixed zone 2 unbudgeted: "
                  f"{_pct(bf['fresh_share'])}), with {_pct(bb['stale_share'])} stale and {_pct(bb['unculled_share'])} unculled.",
                  f"Fresh {_pct(bb['fresh_share'])} + answered this frame {_pct(bb['answered_share'])} + stale "
                  f"{_pct(bb['stale_share'])} + unculled {_pct(bb['unculled_share'])} = "
                  f"{_pct(float(bb['fresh_share']) + float(bb['answered_share']) + float(bb['stale_share']) + float(bb['unculled_share']))}; "
                  "an answered miss gets a fresh mask in the same frame."]
        summ["S640_budget4_fresh"] = float(bb["fresh_share"])
    near_far = [r for r in bshell if r["scene"] == "S640_T100k1" and r["arm"] == best_label and r["budget"] == "4"]
    if near_far:
        lines += ["", "Priority by distance at S640 (best setting, budget 4): fresh share by distance shell, near first:", ""]
        for r in sorted(near_far, key=lambda x: float(x["lower_edge_units"])):
            lines.append(f"- shell {r['shell']} (lower edge {float(r['lower_edge_units']):.2f} units): {int(r['lookups'])} "
                         f"lookups, fresh {_pct(r['fresh_share'])}, stale {_pct(r['stale_share'])}, unculled "
                         f"{_pct(r['unculled_share'])}")
    rec = ctx.out.get("budget_reconcile", {})
    if rec:
        ok = all(v.get("equal") for v in rec.values())
        lines += ["", f"Check: the unbudgeted fixed zone 2 run reproduces the first count's hits and calls: "
                  f"{'yes, in every scene' if ok else 'NO: see summary.json'}."]
    lines += ["", "What this does not say: no frame time; uniform scale only, no stretch, no deformation; the network was "
              "trained for 1.6 to 9.5 units; a stale mask is the mask of an earlier eye, and its error is not measured here.", ""]

    # holes
    lines += ["## Holes weighted by screen pixels", "",
              "Single-mesh scenes; served lookups only (fresh and stale; unculled copies carry no mask). Truth: idea 149's "
              "tool renders the mesh alone at the copy's actual eye (1024 by 1024 image, 45 degree field), so a pixel is a "
              "pixel of that image. Pooled = sum of wrongly hidden pixels over the sum of visible pixels.", "",
              "| scene | arm | group | pairs | mean wrong share of visible parts | mean wrong share of visible pixels | "
              "pooled screen-weighted pixel share | served share of lookups | unculled share |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in holes:
        lines.append(f"| {r['scene']} | {r['arm']} | {r['group']} | {r['pairs']} | {_pct(r['mean_wrong_share_parts'])} | "
                     f"{_pct(r['mean_wrong_share_pixels'])} | {_pct(r['pooled_pixel_share'])} | "
                     f"{_pct(r['arm_served_share'])} | {_pct(r['arm_unculled_share'])} |")
    hsel = {(r["arm"], r["group"]): r for r in holes if r["scene"] == "S640_T100k1"}
    hb = hsel.get((f"best_lod_budget_{int(CFG['holes_lod']['budget_B'])}", "all"))
    h2 = hsel.get(("fixed_zone_2", "all"))
    hbest = hsel.get(("best_lod", "all"))
    if hb and h2:
        extra = f", against {_pct(hbest['pooled_pixel_share'])} unbudgeted for the best setting" if hbest else ""
        lines += ["", f"At S640, the pooled screen-weighted share of wrongly hidden pixels is "
                  f"{_pct(hb['pooled_pixel_share'])} with a budget of 4 answers per frame, against "
                  f"{_pct(h2['pooled_pixel_share'])} for the fixed 2 degree zone{extra}."]
        summ["S640_holes_pooled_budget4"] = float(hb["pooled_pixel_share"])
        summ["S640_holes_pooled_fixed2"] = float(h2["pooled_pixel_share"])
    lines += ["", "What this does not say: no frame time; uniform scale only, no stretch, no deformation; the sample is 400 "
              "served lookups per arm and scene (unculled lookups are not in the pooled figure, their share is reported); "
              "the network was trained for 1.6 to 9.5 units, and the near band below 4 units and the far band above 9.5 "
              "units are reported as they are.", ""]
    # headline numbers for the verdict's key metrics (S640, shared model)
    s2 = fa.get(("S640_T100k1", "fixed zone 2 L=1"))
    s16 = fa.get(("S640_T100k1", "fixed zone 16 L=1"))
    sb = la.get(("S640_T100k1", best_label))
    for tag, a in (("fixed2", s2), ("fixed16", s16), ("best", sb)):
        if a:
            ctx.metrics[f"calls_per_frame_S640_{tag}"] = float(stats(a)[1])
    hm = ctx.out.get("holes_lod_metrics") or {}
    for tag, arm in (("fixed2", "fixed_zone_2"), ("fixed16", "fixed_zone_16"), ("best", "best_lod")):
        v = hm.get(f"{arm}|S640_T100k1")
        if v is not None and math.isfinite(float(v)):
            ctx.metrics[f"pooled_pixel_wrong_share_S640_{tag}"] = float(v)
    if bb:
        ctx.metrics["stale_share_S640_best_B4"] = float(bb["stale_share"])
        ctx.metrics["unculled_share_S640_best_B4"] = float(bb["unculled_share"])
    (ctx.root / "reports" / "summary_second_count.json").write_text(json.dumps(summ, indent=2, default=float),
                                                                    encoding="utf-8")
    return lines


RULE_SHORT = "fewest shared calls per frame at S640 with the zone at the nearest occupied shell still 2 degrees; ties to the smaller zmax"

# -- wiring -----------------------------------------------------------------------------------------------------------

PARAMS = Params(
    full=dict(scenes=[s["name"] for s in CFG["scenes"]], paths=list(CFG["paths"]),
              holes_pairs=int(CFG["holes"]["pairs_per_scene_setting"])),
    quick=dict(scenes=list(CFG["quick"]["scenes"]), paths=list(CFG["quick"]["paths"]),
               holes_pairs=int(CFG["quick"]["pairs_per_scene_setting"])),
    common=dict(),
)
STAGES = [
    _stage("source", body_source, "every pinned input present and at its pin; 165's frozen setting; 149's tool arguments"),
    _stage("scenes", body_scenes, "166's layouts read and rebuilt; single-mesh variants; S640 and its paths"),
    _stage("count", body_count, "cache replay for every scene, path, setting (48) and cache model"),
    _stage("holes", body_holes, "a seeded sample of served masks against idea 149's tool at the actual eye (reported)"),
    _stage("gpu_infer", body_gpu_infer, "torch CUDA time for batch sizes 1, 4, 16, 64 (reported)"),
    _stage("count_lod", body_count_lod, "distance-aware zone grid (24 settings), both models, every scene and path"),
    _stage("count_budget", body_count_budget, "per-frame answer budget (1, 4, 16) for fixed zone 2 and the best distance-aware setting"),
    _stage("holes_lod", body_holes_lod, "pixel-weighted holes for S160 and S640: four arms, served lookups, CUDA network, tool truth (reported)"),
    _stage("summary", body_summary, "validity gate, aggregate and gap tables, go / stop read-out, summary.md"),
]
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["gpu_infer"])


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
        print("FULL RUN: every scene and path at every setting. The estimates are in configs/many_copies.json; "
              "stages resume.", flush=True)
        for name, rec in CFG["stages"].items():
            print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                  f"{rec['device']})", flush=True)
    PIPE.main([a for a in argv if a != "--full"])
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
