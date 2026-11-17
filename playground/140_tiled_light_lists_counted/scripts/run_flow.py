"""
Idea 140 - idea 106's learned tile light lists, with the inference counted (2026-11-16, owner request). Idea 106 PASSED
(learned build about 30 us against the exact build about 70 us per view) with its network run offline in PyTorch and never
timed. This flow keeps idea 106's gate word for word (the owner's to confirm) and reports beside it, per tier, the COUNTED
ratio: (view inputs + inference or table lookup + fallback decision + learned build) / (exact build), for three arms:

    1  idea 106's own networks, exported to ONNX and run in this idea's C++ tool by ONNX Runtime (thread count measured and
       chosen per model, FP16 and INT8 copies tried with their thresholds re-calibrated and their holes re-measured);
    2  a build-time keep-mask table per view direction x distance band (32 768 bits per entry), O(1) lookup, filled from
       idea 106's networks, with the exact build as the fallback for a miss, an empty or an unsure bucket;
    3  a much smaller network (hidden 32 by default), trained here on idea 106's labels, run by a hand-written AVX2 MLP.

Every counted unit is timed in the same interleaved rounds as idea 106's units (the exact build, its A/A twin, the learned
build, the two ablations), and a profile pass splits it into phases (features, lookup, infer, traverse) for the shared
phases.csv. Plan: .ignore/implementation/plan_tiled_light_lists_counted.md.

How the reuse works. Idea 106's flow is loaded by path under a private name (it loads idea 96's, and through it 95, 93,
92 ...); nothing of theirs is rebound or edited. Idea 106's FINISHED run of the same mode is read, never re-run: its scene
(lights, cameras, offsets), labels, networks (.pt), ablation thresholds and ablation probabilities, each file pinned here.
From idea 106's flow: its core (Q106: tile features, the CSV checks, the guard), idea 93's pooled statistic (P), idea 56's
draws (K), idea 73's CI constants (BAR), idea 95's tiers (Z), idea 92's renderer and disk checks (G).

    source      the pins (idea 106's code, config, state.json and every file of its run read here), read, not re-run
    tool        this idea's tool at its pin, then --self-check
    train       per mesh and seed, the small network on idea 106's training labels (torch, CPU)
    export      per mesh and seed: idea 106's network as ONNX (FP32, FP16, INT8), the small network as ONNX and MLP file;
                each export checked against the numpy forward of the same weights
    calibrate   per mesh and arm, the logit threshold on idea 106's calibration views (budget 0.1 % of the visible pairs)
    table       per mesh and seed, the keep-mask table: bucket fill, its threshold, the calibrated unsure rule, the status
    threads     per mesh, the tool in --mode threads: ONNX Runtime Run time at 1, 4 and 8 threads, the fastest kept
    time        per mesh, the tool in --mode time: idea 106's units and the counted units, then the profile pass
    verify      the tool's logits against Python's ONNX Runtime, its table keys against Python's, the phase sums
    score       idea 106's guard, the pooled A/A control and gate; the counted ratios, shares, phases (reported)
    summary     the gate (GateSpec, one row per tier) and gate_summary.md with the counted lines

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import counted_core as C  # noqa: E402  (this idea's pure functions)
import flow_common as fc  # type: ignore # noqa: E402
import phase_timing as PT  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "tiled_light_lists_counted.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F106 = _load("idea106_flow", CFG["idea106_flow"])
Q106 = C.Q106
P, K, BAR, Z, G = F106.P, F106.K, F106.BAR, F106.Z, F106.G
guarded = F106.guarded

GATE = C.GATE
DECLARED = C.DECLARED
GATE_SPEC = C.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
W, H, TILE = int(CFG["image"]["width"]), int(CFG["image"]["height"]), int(CFG["image"]["tile"])
L = Q106.LIGHTS
ABLATIONS = [str(a) for a in CFG["ablations"]]          # idea 106's const and dist: reported, never gated
BIG = [str(v) for v in CFG["big_variants"]]             # idea 106's network: fp32 (gated), fp16, int8
FAMILIES = [*BIG, "table", "small"]                     # the counted arm families


def _net(seed: Any) -> str:
    return f"net_seed{int(seed)}"           # the gated build-only unit (idea 106's name)


def _model(variant: str, seed: Any) -> str:
    return f"{variant}_seed{int(seed)}"     # a model id of the tool


def _cnt(family: str, seed: Any) -> str:
    return f"cnt_{family}_seed{int(seed)}"  # a counted unit


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _tiles() -> int:
    across, down = Q106.grid_shape(W, H, TILE)
    return across * down


def _src_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def _src(ctx: Context, rel: str) -> Path:
    """A file of idea 106's finished run (paths in its state.json are relative to its run root)."""
    return _src_root(ctx) / rel


def _csv(path: Path, width: int) -> np.ndarray:
    return np.loadtxt(path, delimiter=",", skiprows=1).reshape(-1, width)


def _scene(ctx: Context, mesh: str, split: str) -> Tuple[np.ndarray, np.ndarray]:
    sc = ctx.out["src"]["scene"][mesh][split]
    return _csv(_src(ctx, sc["cameras"]), 7), _csv(_src(ctx, sc["offsets"]), 3)


def _geometry(ctx: Context, mesh: str) -> Tuple[np.ndarray, float]:
    src = ctx.out["src"]
    return np.asarray(src["meshes"][mesh]["rig_centre"], np.float64), float(src["scene"][mesh]["region_radius"])


def _features(ctx: Context, mesh: str, split: str) -> np.ndarray:
    """(V, tiles, 7) float32: idea 106's tile_features of a split, about each view's light ball."""
    cams, offs = _scene(ctx, mesh, split)
    centre, radius = _geometry(ctx, mesh)
    return Q106.tile_features(cams, Q106.tile_rects(W, H, TILE), W, H, centre[None, :] + offs, radius)


def _view_keys(ctx: Context, mesh: str, split: str) -> Tuple[np.ndarray, np.ndarray]:
    cams, offs = _scene(ctx, mesh, split)
    centre, radius = _geometry(ctx, mesh)
    return C.view_geometry(cams, centre[None, :] + offs, radius)


def _labels(ctx: Context, mesh: str, split: str) -> np.ndarray:
    info = ctx.out["src"]["labels"][mesh][split]
    raw = np.fromfile(_src(ctx, info["labels"]), np.uint8)
    return raw.reshape(int(info["views"]), _tiles(), L).astype(bool)


def _pin_problems(pins: Dict[str, str]) -> tuple:
    unpinned: List[str] = []
    broken: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            unpinned.append(f"{rel} is not pinned")
        elif not path.is_file():
            broken.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            broken.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return unpinned, broken


# -- Python inference (build time only: calibration, table fill, checks) ---------------------------------------------------

def _session(path: Path) -> Any:
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = int(CFG["build_threads"])
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return ort.InferenceSession(str(path), so, providers=["CPUExecutionProvider"])


def _logits(ctx: Context, info: Dict[str, Any], feats: np.ndarray) -> np.ndarray:
    """(V, tiles, lights) float32 logits of (V, tiles, 7) inputs. A batch model runs in large chunks (one call per chunk,
    never a loop of single rows). INT8 has no batch model: its activations are quantised per call over the whole input, so
    only the deployed shape (one view of 256 rows) gives the deployed answer, and it runs one call per view."""
    v, t, _ = feats.shape
    if info.get("batch"):
        sess = _session(ctx.root / info["batch"])
        rows = feats.reshape(-1, feats.shape[-1])
        step = int(CFG["batch_rows"])
        out = np.concatenate([sess.run(["logits"], {"x": rows[i:i + step]})[0] for i in range(0, rows.shape[0], step)])
        return out.reshape(v, t, -1).astype(np.float32)
    sess = _session(ctx.root / info["fixed"])
    return np.stack([sess.run(["logits"], {"x": feats[i]})[0] for i in range(v)]).astype(np.float32)


# -- stages ---------------------------------------------------------------------------------------------------------

def _source_files(st: Dict[str, Any], seeds: List[int]) -> List[str]:
    """Every file of idea 106's run this flow reads, relative to its run root."""
    files: List[str] = []
    for mesh in st["order"]:
        sc = st["scene"][mesh]
        files.append(sc["lights"])
        for split in ("calibrate", "train", "held_out"):
            files += [sc[split]["cameras"], sc[split]["offsets"]]
        files += [st["labels"][mesh][s]["labels"] for s in ("calibrate", "train")]
        files += [st["models"][mesh][str(s)] for s in seeds]
        files += [st["probs"][mesh]["probs"][a] for a in ABLATIONS]
    return files


def source_stage() -> Stage:
    """Idea 106's finished run of the same mode, read: its state.json and every file used here pinned, then its stage
    outputs taken as they are. Empty pins end INCOMPLETE and write pins_needed.json (the current digests) for the main
    session; a changed pinned file is StepFailed."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        state_path = fc.REPO / state_rel
        if not state_path.is_file():
            raise Incomplete(f"idea 106's {ctx.mode} run has no state.json ({state_rel})")
        stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        need = ("source", "scene", "labels", "train", "calibrate", "probs")
        missing = [s for s in need if s not in stages]
        if missing:
            raise Incomplete(f"idea 106's {ctx.mode} run lacks its stages {missing}")
        st: Dict[str, Any] = {}
        for s in need:
            st.update(stages[s]["outputs"])
        seeds = [int(s) for s in ctx.p["seeds"]]
        files = [f"{run['root']}/{rel}" for rel in _source_files(st, seeds)]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **{f: run["input_pins"].get(f, "") for f in files}}
        unpinned, broken = _pin_problems(pins)
        if broken:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(broken[:5]))
        if unpinned:
            digests = {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in pins}
            needed = ctx.stage_dir / "pins_needed.json"
            needed.write_text(json.dumps(digests, indent=1), encoding="utf-8")
            raise Incomplete(f"pins are empty, the run is INCOMPLETE until the main session fills them ({len(unpinned)} "
                             f"files; the current digests are in {_rel(ctx, needed)}): " + "; ".join(unpinned[:3]))
        if sorted(st["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 106 has {sorted(st['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        absent = [s for s in seeds if any(str(s) not in st["models"][m] for m in st["order"])]
        if absent:
            raise fc.StepFailed(f"idea 106's run has no network for seeds {absent}")
        print(f"  idea 106's {ctx.mode} run: {len(st['order'])} meshes, {len(files)} pinned files read")
        return {"src": st}
    return Stage("source", guarded(fn), "the pins and idea 106's recorded run (scene, labels, networks, ablations), read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/140_tiled_light_lists_counted/cpp/"
                             f"build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/tiled_light_lists_counted.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def train_permutation(n: int, gen: Any) -> Any:
    """One epoch's minibatch order (torch.randperm, seeded generator); rule-9 lint: draws only inside train_*/split_*."""
    import torch
    return torch.randperm(n, generator=gen)


def train_small(torch: Any, x: Any, y: Any, seed: int) -> Any:
    """The small network of one mesh and seed: idea 106's recipe (BCE with the label-balance positive weight, Adam) with
    the hidden widths of CFG['small']['hidden']."""
    sm = CFG["small"]
    torch.manual_seed(int(seed))
    layers: List[Any] = []
    width = x.shape[1]
    for h in sm["hidden"]:
        layers += [torch.nn.Linear(width, int(h)), torch.nn.ReLU()]
        width = int(h)
    layers.append(torch.nn.Linear(width, L))
    net = torch.nn.Sequential(*layers)
    pos = y.mean(dim=0).clamp(min=1e-6)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=((1.0 - pos) / pos).clamp(max=float(sm["max_pos_weight"])))
    opt = torch.optim.Adam(net.parameters(), lr=float(sm["learning_rate"]))
    gen = torch.Generator().manual_seed(int(seed))
    n, batch = x.shape[0], int(sm["batch"])
    for _epoch in range(int(sm["epochs"])):
        perm = train_permutation(n, gen)
        for i in range(0, n, batch):
            idx = perm[i:i + batch]
            opt.zero_grad()
            loss = loss_fn(net(x[idx]), y[idx])
            loss.backward()
            opt.step()
    return net.eval()


def train_stage() -> Stage:
    """Per mesh and seed, the small network on idea 106's training views and labels (the same inputs and recipe as idea
    106's networks, smaller hidden layers)."""
    def fn(ctx: Context):
        import torch  # the training stage only
        small: Dict[str, Dict[str, str]] = {}
        for mesh in ctx.out["src"]["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            x = torch.from_numpy(_features(ctx, mesh, "train").reshape(-1, 7))
            y = torch.from_numpy(_labels(ctx, mesh, "train").reshape(-1, L).astype(np.float32))
            small[mesh] = {}
            for seed in ctx.p["seeds"]:
                net = train_small(torch, x, y, int(seed))
                path = folder / f"small_seed{int(seed)}.pt"
                torch.save(net.state_dict(), path)
                small[mesh][str(int(seed))] = _rel(ctx, path)
                print(f"  {mesh} seed {seed}: small network {CFG['small']['hidden']} on {x.shape[0]} tile rows")
        return {"small_models": small}
    return Stage("train", guarded(fn), "per mesh and seed, the small network on idea 106's training labels (torch, CPU)")


def _export_one(folder: Path, name: str, layers: List[Tuple[np.ndarray, np.ndarray]], variant: str,
                check_rows: np.ndarray) -> Dict[str, Any]:
    """One model file set: the fixed-shape ONNX the tool runs, the batch ONNX Python runs (not for INT8), and, for the
    small network, the MLP file. FP32 must match the numpy forward of the same weights (else StepFailed); a variant ONNX
    Runtime cannot load is recorded unavailable, never a crash."""
    import onnx
    tiles = _tiles()
    fixed32 = C.onnx_model(layers, tiles)
    batch32 = C.onnx_model(layers, None)
    info: Dict[str, Any] = {"variant": variant, "available": True, "reason": "", "macs": C.multiply_adds(layers, tiles),
                            "hidden": [int(w.shape[0]) for w, _ in layers[:-1]]}
    fixed, batch = folder / f"{name}_fixed.onnx", folder / f"{name}_batch.onnx"
    try:
        if variant in ("fp32", "small"):
            onnx.save(fixed32, str(fixed))
            onnx.save(batch32, str(batch))
        elif variant == "fp16":
            onnx.save(C.to_fp16(fixed32), str(fixed))
            onnx.save(C.to_fp16(batch32), str(batch))
        elif variant == "int8":
            src = folder / f"{name}_fp32src.onnx"
            onnx.save(fixed32, str(src))
            C.to_int8(src, fixed)
            src.unlink()
            batch = None
        else:
            raise ValueError(f"unknown variant {variant}")
        _session(fixed)  # ONNX Runtime must load what the tool will load
    except Exception as e:  # noqa: BLE001  (an unsupported precision is a recorded result, not a crash)
        if variant in ("fp32", "small"):
            raise
        return {**info, "available": False, "reason": f"{type(e).__name__}: {e}"[:300]}
    info["fixed"] = fixed.as_posix()
    info["batch"] = batch.as_posix() if batch is not None else None
    if variant in ("fp32", "small"):
        got = _session(batch).run(["logits"], {"x": check_rows})[0]
        diff = C.max_abs_diff(got, C.mlp_forward(layers, check_rows))
        info["export_max_abs_diff"] = diff
        if diff > float(CFG["export_tol"]):
            raise fc.StepFailed(f"{name}: ONNX Runtime differs from the numpy forward by {diff:.3g}")
    if variant == "small":
        info["mlp"] = C.write_mlp(folder / f"{name}.mlp", layers).as_posix()
    return info


def export_stage() -> Stage:
    """Per mesh and seed: idea 106's network (its .pt, read) as ONNX FP32, FP16 and INT8; the small network as ONNX and
    MLP file. Paths are stored relative to this run's root."""
    def fn(ctx: Context):
        import torch
        models: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in ctx.out["src"]["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            feats = _features(ctx, mesh, "calibrate").reshape(-1, 7)
            check = feats[:: max(1, feats.shape[0] // int(CFG["export_check_rows"]))][: int(CFG["export_check_rows"])]
            models[mesh] = {}
            for seed in ctx.p["seeds"]:
                s = str(int(seed))
                big = C.layers_from_state_dict(torch.load(_src(ctx, ctx.out["src"]["models"][mesh][s]), map_location="cpu"))
                small = C.layers_from_state_dict(torch.load(ctx.root / ctx.out["small_models"][mesh][s], map_location="cpu"))
                entry: Dict[str, Any] = {}
                for variant in BIG:
                    entry[variant] = _export_one(folder, _model(variant, seed), big, variant, check)
                entry["small"] = _export_one(folder, _model("small", seed), small, "small", check)
                for info in entry.values():
                    for key in ("fixed", "batch", "mlp"):
                        if info.get(key):
                            info[key] = _rel(ctx, Path(info[key]))
                models[mesh][s] = entry
                print(f"  {mesh} seed {s}: " + ", ".join(f"{v} {'ok' if i['available'] else 'unavailable'}"
                                                         for v, i in entry.items()))
        return {"models": models}
    return Stage("export", guarded(fn), "per mesh and seed: ONNX FP32 / FP16 / INT8 of idea 106's network, the small network")


def calibrate_stage() -> Stage:
    """Per mesh and arm, the logit threshold on idea 106's calibration views (at most the budget of the visible pairs
    dropped), and the trained log-distance range (idea 106's training views) that the counted network arms check."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        budget = float(CFG["budget"])
        for mesh in ctx.out["src"]["order"]:
            feats = _features(ctx, mesh, "calibrate")
            visible = _labels(ctx, mesh, "calibrate")
            _, train_logr = _view_keys(ctx, mesh, "train")
            lo, hi = C.log_range(train_logr, float(CFG["range_margin"]))
            z: Dict[str, float] = {}
            drop: Dict[str, float] = {}
            for seed in ctx.p["seeds"]:
                for variant, info in ctx.out["models"][mesh][str(int(seed))].items():
                    if not info["available"]:
                        continue
                    scores = _logits(ctx, info, feats)
                    zt = C.choose_logit_threshold(scores, visible, budget)
                    z[_model(variant, seed)] = zt
                    drop[_model(variant, seed)] = C.dropped_share(scores, visible, zt)
            out[mesh] = {"z": z, "calibration_drop": drop, "range": [lo, hi]}
            print(f"  {mesh}: log r range [{lo:.4f}, {hi:.4f}], " + ", ".join(f"{k} {v:.4f}" for k, v in z.items()))
        return {"calibration": out}
    return Stage("calibrate", guarded(fn), "per mesh and arm, the logit threshold on the calibration views; the trained range")


def table_stage() -> Stage:
    """Per mesh and seed, the keep-mask table (plan 3.3): every bucket filled from idea 106's network (FP32) at its fixed
    sample points (max and min logit per pair), the table threshold calibrated on the calibration views it serves, the
    unsure rule calibrated on the per-view hole tail, the status (confident, unsure, empty) and the file."""
    def fn(ctx: Context):
        tc = CFG["table"]
        ps, nb, n = int(tc["per_side"]), int(tc["bands"]), int(tc["samples_per_axis"])
        rects = Q106.tile_rects(W, H, TILE)
        out: Dict[str, Any] = {}
        for mesh in ctx.out["src"]["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            lo, hi = ctx.out["calibration"][mesh]["range"]
            sdirs, slogr = C.bucket_samples(ps, nb, lo, hi, n)
            kk = sdirs.shape[0]
            cdirs, clogr = _view_keys(ctx, mesh, "calibrate")
            ckeys = C.table_key(cdirs, clogr, ps, nb, lo, hi)
            tdirs, tlogr = _view_keys(ctx, mesh, "train")
            tkeys = C.table_key(tdirs, tlogr, ps, nb, lo, hi)
            counts = np.bincount(tkeys[tkeys >= 0], minlength=kk).astype(np.int64)  # training views per bucket
            visible = _labels(ctx, mesh, "calibrate")
            out[mesh] = {}
            for seed in ctx.p["seeds"]:
                info = ctx.out["models"][mesh][str(int(seed))]["fp32"]
                mx = np.empty((kk, _tiles(), L), np.float32)
                mn = np.empty((kk, _tiles(), L), np.float32)
                chunk = max(1, int(CFG["batch_rows"]) // (n ** 3 * _tiles()))
                for k0 in range(0, kk, chunk):
                    k1 = min(kk, k0 + chunk)
                    feats = C.sample_features(sdirs[k0:k1].reshape(-1, 3), slogr[k0:k1].reshape(-1), rects, W, H)
                    lg = _logits(ctx, info, feats).reshape(k1 - k0, n ** 3, _tiles(), L)
                    mx[k0:k1], mn[k0:k1] = lg.max(axis=1), lg.min(axis=1)
                hit = ckeys >= 0
                if not hit.any():
                    raise fc.StepFailed(f"{mesh}: no calibration view falls inside the table's range")
                zt = C.choose_logit_threshold(mx[ckeys[hit]], visible[hit], float(CFG["budget"]))
                mask = mx >= zt
                unsure = C.unsure_share(mx, mn, zt)
                rows = np.flatnonzero(hit & (counts[ckeys.clip(min=0)] >= int(tc["min_views"])))
                vis_n = visible[rows].reshape(rows.size, -1).sum(axis=1)
                holes = (visible[rows] & ~mask[ckeys[rows]]).reshape(rows.size, -1).sum(axis=1)
                share = np.where(vis_n > 0, holes / np.maximum(vis_n, 1), 0.0)
                umax = C.choose_unsure_max(unsure[ckeys[rows]], share, float(tc["hole_view_p95_max"]))
                status = C.bucket_status(counts, unsure, umax, int(tc["min_views"]))
                path = C.write_table(folder / f"table_seed{int(seed)}.bin", ps, nb, lo, hi, status, mask)
                served = C.served_mask(ckeys, status)
                out[mesh][str(int(seed))] = {
                    "table": _rel(ctx, path), "z": zt, "unsure_max": umax, "entries": kk,
                    "bytes": int(path.stat().st_size), "bits_per_entry": _tiles() * L,
                    "status_counts": {k: int((status == v).sum()) for k, v in (("confident", 0), ("unsure", 1), ("empty", 2))},
                    "calibration_served_share": float(served.mean()),
                    "calibration_kept_share": float(mask[ckeys[served]].mean()) if served.any() else None}
                print(f"  {mesh} seed {seed}: table z {zt:.4f}, unsure max {umax:.3f}, serves "
                      f"{100.0 * served.mean():.1f} % of the calibration views")
        return {"tables": out}
    return Stage("table", guarded(fn), "per mesh and seed, the keep-mask table (fill, threshold, unsure rule, status)")


def _ort_models(ctx: Context, mesh: str) -> Dict[str, str]:
    """model id -> fixed ONNX path of every available ONNX Runtime model of a mesh (idea 106's network variants)."""
    out: Dict[str, str] = {}
    for seed in ctx.p["seeds"]:
        for variant in BIG:
            info = ctx.out["models"][mesh][str(int(seed))][variant]
            if info["available"]:
                out[_model(variant, seed)] = str(ctx.root / info["fixed"])
    return out


def _common_args(ctx: Context, mesh: str) -> List[str]:
    sc = ctx.out["src"]["scene"][mesh]
    centre, radius = _geometry(ctx, mesh)
    return ["--lights", str(_src(ctx, sc["lights"])), "--cameras", str(_src(ctx, sc["held_out"]["cameras"])),
            "--offsets", str(_src(ctx, sc["held_out"]["offsets"])), "--centre", ",".join(repr(float(c)) for c in centre),
            "--region-radius", repr(radius), "--width", str(W), "--height", str(H), "--tile", str(TILE)]


def threads_stage() -> Stage:
    """Per mesh, the ONNX Runtime Run time of every model at each thread count (1, 4, 8), measured by the tool on the
    held-out views; the fastest median is kept per model and logged (plan 3.4)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["src"]["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            args = [TOOL, "--mode", "threads", *_common_args(ctx, mesh), "--out", folder / "run",
                    "--threads-list", ",".join(str(int(t)) for t in CFG["threads"]),
                    "--warmup", str(int(CFG["threads_warmup"])), "--repeats", str(int(CFG["threads_repeats"]))]
            if CFG["ort_allow_spinning"]:
                args.append("--allow-spinning")
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            for mid, path in _ort_models(ctx, mesh).items():
                args += ["--model", f"{mid}=ort:{path}"]
            proc = fc.run([str(a) for a in args], log=folder / "threads.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            picked = C.pick_threads(C.read_threads_csv(folder / "run_threads.csv"))
            out[mesh] = picked
            print(f"  {mesh}: threads " + ", ".join(f"{m} {p['threads']} ({p['median_ns'] / 1000.0:.1f} us)"
                                                    for m, p in picked.items()))
        return {"threads": out}
    return Stage("threads", guarded(fn), "per mesh, ONNX Runtime at 1, 4 and 8 threads; the fastest per model is kept")


def _arms(ctx: Context, mesh: str) -> Tuple[List[str], List[str], List[str]]:
    """(model flags, arm flags, unit names) of one mesh's timed run."""
    cal = ctx.out["calibration"][mesh]
    models, arms, units = [], [], ["full", "full_b"]
    for seed in ctx.p["seeds"]:
        s = str(int(seed))
        entry = ctx.out["models"][mesh][s]
        if not entry["fp32"]["available"]:
            raise fc.StepFailed(f"{mesh} seed {s}: the FP32 export is unavailable; the gated arm cannot run")
        for variant in BIG:
            if not entry[variant]["available"]:
                continue
            mid = _model(variant, seed)
            threads = int(ctx.out["threads"][mesh][mid]["threads"])
            models.append(f"{mid}=ort:{ctx.root / entry[variant]['fixed']}:{threads}")
            arms.append(f"{_cnt(variant, seed)}=counted:{mid}:{C.threshold_text(cal['z'][mid])}")
            units.append(_cnt(variant, seed))
        mid = _model("small", seed)
        models.append(f"{mid}=mlp:{ctx.root / entry['small']['mlp']}")
        arms.append(f"{_net(seed)}=build:{_model('fp32', seed)}:{C.threshold_text(cal['z'][_model('fp32', seed)])}")
        arms.append(f"{_cnt('small', seed)}=counted:{mid}:{C.threshold_text(cal['z'][mid])}")
        arms.append(f"{_cnt('table', seed)}=table:{ctx.root / ctx.out['tables'][mesh][s]['table']}")
        units += [_net(seed), _cnt("small", seed), _cnt("table", seed)]
    probs = ctx.out["src"]["probs"][mesh]["probs"]
    taus = ctx.out["src"]["calibration"][mesh]["taus"]
    for a in ABLATIONS:
        arms.append(f"{a}=probs:{_src(ctx, probs[a])}:{float(taus[a])!r}")
        units.append(a)
    return models, arms, units


def time_stage() -> Stage:
    """Per mesh, the tool in --mode time: idea 106's units (full, full_b, net_seedS, const, dist) and the counted units,
    in the same interleaved rounds, then the profile pass of the counted units and the logits dumps."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        for mesh in ctx.out["src"]["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            models, arms, units = _arms(ctx, mesh)
            lo, hi = ctx.out["calibration"][mesh]["range"]
            args = [TOOL, "--mode", "time", *_common_args(ctx, mesh), "--out", folder / "run",
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                    "--inner", str(int(CFG["inner"])), "--inner-counted", str(int(CFG["inner_counted"])),
                    "--profile-reps", str(int(CFG["profile_reps"])), "--order-seed", str(int(CFG["order_seed"])),
                    "--range", f"{lo!r}:{hi!r}", "--dump-views", str(int(CFG["dump_views"]))]
            if CFG["ort_allow_spinning"]:
                args.append("--allow-spinning")
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            for m in models:
                args += ["--model", m]
            for a in arms:
                args += ["--arm", a]
            proc = fc.run([str(a) for a in args], log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            lights_path = folder / "run_lights.csv"
            if not lights_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {lights_path.name} (exit {proc.returncode})")
            header, rows = C.read_counted_csv(lights_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = Q106.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                            repeats=ctx.p["repeats"], inner=int(CFG["inner"]),
                                            allow_battery=bool(CFG["allow_battery"]))
            problems += C.counted_header_problems(header, inner_counted=int(CFG["inner_counted"]),
                                                  profile_reps=int(CFG["profile_reps"]))
            views = int(ctx.out["src"]["probs"][mesh]["views"])
            problems += Q106.rows_problems(rows, views, units)
            if problems:
                raise fc.StepFailed(f"{mesh}: run_lights.csv: " + "; ".join(problems))
            for m in models:  # the model files the tool ran (the verdict's recorded predictions)
                mid, _, spec = m.partition("=")
                path = Path(spec.split(":", 1)[1].rsplit(":", 1)[0] if spec.startswith("ort:") else spec.split(":", 1)[1])
                provenance.append({"mesh": mesh, "model": mid, "file": _rel(ctx, path),
                                   "model_sha256": fc.sha256_file(path), "predictions": _rel(ctx, lights_path)})
            timed[mesh] = {"lights": _rel(ctx, lights_path), "phases_view": _rel(ctx, folder / "run_phases_view.csv"),
                           "header": dict(header), "units": units, "dump_prefix": _rel(ctx, folder / "run_dump_")}
            print(f"  {mesh}: {views} views timed for {len(units)} units")
        return {"timed": timed, "prediction_provenance": provenance}
    return Stage("time", guarded(fn), "per mesh, the tool in --mode time (idea 106's units and the counted units)")


def verify_stage() -> Stage:
    """The tool's inference against Python's: its dumped logits of the first views per model (FP32 and the small network
    must agree within logit_check_tol, else StepFailed; FP16 and INT8 reported), its table keys against Python's keys
    (mismatches reported), and the profile pass against the gated times (the shared 5 % consistency, reported)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        tol = float(CFG["logit_check_tol"])
        for mesh in ctx.out["src"]["order"]:
            t = ctx.out["timed"][mesh]
            feats = _features(ctx, mesh, "held_out")
            d = min(int(CFG["dump_views"]), feats.shape[0])
            diffs: Dict[str, float] = {}
            failures: List[str] = []
            for seed in ctx.p["seeds"]:
                for variant, info in ctx.out["models"][mesh][str(int(seed))].items():
                    if not info["available"] or d == 0:
                        continue
                    mid = _model(variant, seed)
                    dump = np.fromfile(ctx.root / f"{t['dump_prefix']}{mid}.bin", np.float32).reshape(d, _tiles(), L)
                    diffs[mid] = C.max_abs_diff(dump, _logits(ctx, info, feats[:d]))
                    if variant in ("fp32", "small") and diffs[mid] > tol:
                        failures.append(f"{mid} {diffs[mid]:.3g}")
            if failures:
                raise fc.StepFailed(f"{mesh}: the tool's logits differ from Python's ONNX Runtime by more than {tol}: "
                                    + ", ".join(failures))
            _, rows = C.read_counted_csv(ctx.root / t["lights"])
            dirs, logr = _view_keys(ctx, mesh, "held_out")
            lo, hi = ctx.out["calibration"][mesh]["range"]
            tc = CFG["table"]
            want = C.table_key(dirs, logr, int(tc["per_side"]), int(tc["bands"]), lo, hi)
            mismatch = {}
            for seed in ctx.p["seeds"]:
                got = {r["view"]: r["key"] for r in rows if r["arm"] == _cnt("table", seed)}
                mismatch[str(int(seed))] = int(sum(1 for v, k in got.items() if k != int(want[v])))
            out[mesh] = {"logit_max_abs_diff": diffs, "key_mismatches": mismatch}
            print(f"  {mesh}: logits within {max(diffs.values()) if diffs else 0.0:.2g}, key mismatches {mismatch}")
        return {"verify": out}
    return Stage("verify", guarded(fn), "the tool's logits and table keys against Python's; the phase sums (reported)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        src = ctx.out["src"]
        order = list(src["order"])
        ids = np.asarray(src["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [_net(s) for s in seeds]
        pairs = _tiles() * L
        blocked: List[str] = []
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        phase_out: List[Dict[str, object]] = []
        phase_check: Dict[str, Any] = {}
        for mesh in order:
            info = src["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            t = ctx.out["timed"][mesh]
            _, rows = C.read_counted_csv(ctx.root / t["lights"])
            vph = C.read_view_phases(ctx.root / t["phases_view"])
            stats = {a: Q106.arm_stats(rows, a, len(views)) for a in t["units"]}
            guard = Q106.degenerate_problems({a: stats[a] for a in nets}, stats["full"], pairs)
            share = Q106.kept_share_problems(stats["full"]["kept"], pairs, float(CFG["kept_share_min"]),
                                             float(CFG["kept_share_max"]))
            blocked += [f"{mesh}: {p}" for p in guard + share]
            sums[mesh] = {a: P.direction_sums(stats[a]["median"], directions, ids) for a in stats}
            kept_full = float(np.mean(stats["full"]["kept"]))
            fam: Dict[str, Any] = {}
            for family in FAMILIES:
                arms = [_cnt(family, s) for s in seeds if _cnt(family, s) in stats]
                if not arms:
                    continue
                prof = {a: [r for r in vph if r["arm"] == a] for a in arms}
                for s in seeds:
                    a = _cnt(family, s)
                    if a not in stats:
                        continue
                    for row in C.phase_rows(vph, rows, mesh=mesh, seed=s, arm=a):
                        phase_out.append(row)
                        if row["event"] == "all":
                            phase_check[f"{mesh}/{a}"] = PT.consistency(row, int(row["cpu_total_ns"]))
                fam[family] = {
                    "arms": arms,
                    "ratio_worst_seed": max(float(sums[mesh][a].sum() / sums[mesh]["full"].sum()) for a in arms),
                    "hole_share": float(np.mean([np.mean(stats[a]["holes"]) for a in arms]) / max(kept_full, 1.0)),
                    "tested": float(np.mean([np.mean(stats[a]["tests"]) for a in arms])),
                    "paths": {k: float(np.mean([C.path_shares(rows, a)[k] for a in arms])) for k in ("model", "table", "exact")},
                    "phases_us": {p: float(np.mean([np.mean([r[f"{p}_ns"] for r in prof[a]]) for a in arms])) / 1000.0
                                  for p in ("features", "lookup", "infer", "traverse")},
                }
            per_mesh[mesh] = {
                "tier": info["tier"], "pairs": pairs, "kept_full": kept_full, "kept_share_full": kept_full / pairs,
                "exact_us": float(np.mean(stats["full"]["median"])) / 1000.0,
                "net_build_us": float(np.mean([np.mean(stats[a]["median"]) for a in nets])) / 1000.0,
                "hole_share_net": float(np.mean([np.mean(stats[a]["holes"]) for a in nets]) / max(kept_full, 1.0)),
                "ratio_worst_seed": max(float(sums[mesh][a].sum() / sums[mesh]["full"].sum()) for a in nets),
                "ratio_ablation": {a: float(sums[mesh][a].sum() / sums[mesh]["full"].sum()) for a in ABLATIONS},
                "families": fam,
                "threads": {m: p["threads"] for m, p in ctx.out["threads"][mesh].items()},
                "tables": ctx.out["tables"][mesh],
            }
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(arms_of: Dict[str, List[str]], meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in arms_of[m]] for m in meshes},
                                      {m: sums[m]["full"] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if src["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled({m: nets for m in meshes}, meshes)
            ablation = {a: pooled({m: [a] for m in meshes}, meshes) for a in ABLATIONS}
            counted: Dict[str, Any] = {}
            for family in FAMILIES:
                if all(family in per_mesh[m]["families"] for m in meshes):
                    c = pooled({m: per_mesh[m]["families"][family]["arms"] for m in meshes}, meshes)
                    hole = float(np.mean([per_mesh[m]["families"][family]["hole_share"] for m in meshes]))
                    ref = float(np.mean([per_mesh[m]["hole_share_net"] for m in meshes]))
                    c.update({"hole_share": hole, "keeps_quality": C.quality_flag(hole, ref, float(CFG["quality_hole_slack"])),
                              "survives": bool(np.isfinite(c["ci_upper"]) and c["ci_upper"] < 1.0)})
                    counted[family] = c
                    ctx.metrics[f"counted_ratio_{family}_{unit}"] = round(float(c["median"]), 9)
                    ctx.metrics[f"counted_ci_upper_{family}_{unit}"] = round(float(c["ci_upper"]), 9)
                else:
                    counted[family] = None
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "ablation": ablation, "counted": counted}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: learned build / exact {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}); counted "
                  + ", ".join(f"{k} {_f(v['median']) if v else 'n/a'}" for k, v in counted.items())
                  + f"; A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: src["meshes"][m]["tier"] for m in order}, order)
        phases_csv = PT.write_csv(ctx.stage_dir / "phases.csv", phase_out, phases_na=C.PHASES_NA)
        out = {"units": units, "per_mesh": per_mesh, "blocked": blocked, "phase_consistency": phase_check,
               "verify": ctx.out["verify"], "phases_csv": _rel(ctx, phases_csv)}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if blocked or problems:
            parts = [f"degenerate or unfair run: {'; '.join(blocked)}" if blocked else "", "; ".join(problems)]
            raise Incomplete("BLOCKED: " + " | ".join(p for p in parts if p))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "idea 106's guard, A/A control and gate; the counted ratios, shares and phases")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = []
        for unit, u in units.items():
            fastest = min(u["ablation"][a]["median"] for a in ABLATIONS)
            if u["gate"]["median"] >= fastest:
                unearned.append(f"{unit} (learned {_f(u['gate']['median'])}, fastest ablation {_f(fastest)})")
        passed_tiers = [r["unit"] for r in rows if GATE_SPEC.unit_passes(r)]
        unearned_pass = [t for t in passed_tiers if any(x.startswith(t + " ") for x in unearned)]
        decision = f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
        if result.verdict == "PASS" and unearned_pass:
            decision = ("Decision: PASS UNEARNED, the learned list is at least as slow as a constant or distance-rule list in: "
                        + "; ".join(unearned) + ".")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate (idea 106's, copied): {GATE}", "",
                 DECLARED + ".", "", decision, "",
                 "| tier | meshes | learned build / exact (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | "
                 "constant / exact | distance / exact | gate | unearned |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c, ab = u["gate"], u["control"], u["ablation"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(ab['const']['median'])} | {_f(ab['dist']['median'])} | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | "
                         f"{'yes' if any(x.startswith(row['unit'] + ' ') for x in unearned) else 'no'} |")
        lines += ["", "## With the inference counted (reported beside the gate, never gated)", "",
                  "Counted = view inputs + inference (or table lookup) + fallback decision + learned build, per view, "
                  "timed in the same rounds as the gate's units; pooled worst seed over the tier's meshes, same CI. "
                  "'survives' = counted CI upper < 1.", "",
                  "| tier | arm | counted / exact | CI lower | CI upper | survives | hole share | keeps quality |",
                  "|---|---|---:|---:|---:|---|---:|---|"]
        for unit, u in units.items():
            for family, c in u["counted"].items():
                if c is None:
                    lines.append(f"| {unit} | {family} | n/a | | | | | |")
                    continue
                lines.append(f"| {unit} | {family} | {_f(c['median'])} | {_f(c['ci_lower'])} | {_f(c['ci_upper'])} | "
                             f"{'yes' if c['survives'] else 'no'} | {100.0 * c['hole_share']:.2f} % | "
                             f"{'yes' if c['keeps_quality'] else 'no'} |")
        lines += ["", "## Per mesh: inference (or lookup) + learned build vs exact build", ""]
        for m, s in per_mesh.items():
            lines.append(f"- {m} ({s['tier']}): exact {s['exact_us']:.1f} us, learned build (idea 106's network) "
                         f"{s['net_build_us']:.1f} us, gated ratio {_f(s['ratio_worst_seed'])}; threads "
                         + ", ".join(f"{k} {v}" for k, v in s["threads"].items()))
            for family, f in s["families"].items():
                lines.append("  - " + C.counted_line(
                    family, {"median": f["ratio_worst_seed"], "ci_lower": float("nan"), "ci_upper": float("nan")},
                    None, f["paths"], {k: 1000.0 * v for k, v in f["phases_us"].items()}, None)
                    + f"; holes {100.0 * f['hole_share']:.2f} %")
        lines += ["", "## Checks (reported)", "",
                  f"- Tool logits vs Python ONNX Runtime and table keys: see scores.json 'verify'.",
                  f"- Phase sums vs gated per-call times (shared 5 % rule): "
                  f"{sum(1 for v in scores['phase_consistency'].values() if v['ok'])} of "
                  f"{len(scores['phase_consistency'])} counted arms consistent; phases.csv: {scores['phases_csv']}.",
                  "", "## What this does not say", "",
                  "- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.",
                  "- A counted sample repeats one view's path (inner-counted calls); a real frame calls it once, so caches "
                  "are warmer here than in a frame.",
                  "- ONNX Runtime at more than one thread uses more cores than the single-thread exact build.",
                  "- 'Late' answers do not exist in this synchronous tool; the fallback covers out-of-range, empty and unsure "
                  "views only.",
                  f"- Quick runs use the quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("; PASS UNEARNED in " + ", ".join(unearned_pass) if unearned_pass else "")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _pinned_digests() -> Dict[str, str]:
    rels = [*CFG["pins"], CFG["tool"], *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
            *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in rels}


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256=_pinned_digests()),
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=C.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), train_stage(), export_stage(), calibrate_stage(), table_stage(), threads_stage(),
          time_stage(), verify_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
