"""
Idea 160 (owner split decision 2026-11-18): the onion-cache twin of idea 149. Its flow is idea 149's flow, copied
stage for stage (the stages are bound at import to their own idea folder, config and verdict, so 149's module cannot
be imported as is), with three changes: the gate judges V2 alone (scripts/onion_gate.py), its own config and outputs
(playground/_output/160_gpu_visibility_onion_cache/), and the imports of 149's visibility_core.py and cpu_network_rule.py
are loaded from idea 149 and pinned (CFG imported_pins). A fix to idea 149's stage bodies must be ported here by hand.

The tool is idea 149's (build-variants/x149, pinned tool_sha256; not built here). Four variants are arms of one tool,
timed side by side against the three culls computed live on the GPU:

    v1  the network every frame, for all three culls (GPU)
    v2  v1 + onion cache: the network runs only when the camera leaves the validity ball of the stored answer (GPU)
    v3  a table of answers indexed by camera cell; the network runs only on a table miss (GPU)
    v4  frustum and back-face exact every frame, the network only for occlusion and only on a cache miss (GPU)

Stages (the pipeline engine of playground/_shared):

    source      the pins, then idea 101's recorded meshes, rig and held-out far cap views, read, never re-run
    tool        the tool at its pin, then its self-check
    labels      per mesh, on the GPU (the tool): exact visible parts for the training cameras and the held-out views
    train       per mesh, seed and network kind, on the GPU (gpu_train.py): the 'all' and the 'occ' network
    export      the weights in the tool's X149NET1 format, with their sha256
    guard       the shader's logits against torch on a sample; the network must hide something on the held-out views
    estimate    full run: the time estimate scaled from the quick run; a build-time network stage over the limit stops
    timing      per mesh: the tool with whole, live, live_b and v1..v4 per seed; header and rows checked
    score       per tier: the A/A control, every variant against the live baseline and the whole mesh, holes
    summary     gate_summary.md; the decision by GateSpec on V2 alone per tier (declared 2026-11-18); quick never decides

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Plan: .ignore/implementation/plan_gpu_visibility_onion_cache.md. Ideas 125 and 145 (winners) are neither run nor changed.
Idea 149 is the parent: its verdict (best of V1-V4) is its own run; this flow's numbers are an independent repeat.
"""
from __future__ import annotations

import functools
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import onion_gate as OG  # noqa: E402  (this idea's gate: V2 alone)

CONFIG_NAME = "gpu_visibility_onion_cache.json"
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / CONFIG_NAME).read_text(encoding="utf-8"))
TR = CFG["training"]


def _load(name: str, rel: str) -> ModuleType:
    """Import another idea's file under a private name (each idea's flow is called run_flow). Idea 147 does the same."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


# Idea 149's pure rules (arms, cache keys, features, weights, training) and its CPU-work rule, imported, pinned in
# CFG["imported_pins"] and checked by the source stage. Nothing of idea 149 runs at import.
V = _load("idea149_visibility_core_for160", "playground/149_gpu_resident_visibility/scripts/visibility_core.py")
_rule = _load("idea149_cpu_network_rule_for160", "playground/149_gpu_resident_visibility/scripts/cpu_network_rule.py")
cpu_network_guard, network_device, refuse_cpu_training_env = (
    _rule.cpu_network_guard, _rule.network_device, _rule.refuse_cpu_training_env)

# Idea 101's flow gives the pooled statistics ideas 125 and 145 are scored with: idea 87's gpu_core (G), idea 93's
# pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 95's tiers (Z). Read only.
F101 = _load("idea101_flow_for160", CFG["idea101_flow"])
G, P, K, BAR, Z = F101.G, F101.P, F101.K, F101.BAR, F101.Z

GATE, DECLARED, GATE_SPEC = OG.GATE, OG.DECLARED, OG.GATE_SPEC
# The timing setting (owner, 2026-11-18: start with fast): frames inside each warm timer query.
FPS_NAME, FPS_FRAMES, WARM_CYCLES = V.frames_per_sample(CFG)
TOOL = fc.REPO / CFG["tool"]
SRC = CFG["source"]
KINDS = ("all", "occ")


def guarded(fn):
    """A ValueError from a pure rule ends the stage as StepFailed, so the run writes a verdict, not a traceback."""
    @functools.wraps(fn)
    def run(ctx: Context):
        try:
            return fn(ctx)
        except ValueError as exc:
            raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
    return run


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _pin_check(pins: Dict[str, str]) -> None:
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            problems.append(f"{rel} is not pinned")
        elif not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed")
    if problems:
        raise fc.StepFailed("pinned inputs changed or are missing: " + "; ".join(problems[:8]))


def _poses(mesh: str) -> np.ndarray:
    """(poses, 14) of idea 95's poses.csv of a mesh: index, eye, target, up, fovy, azimuth, elevation, radius."""
    return np.loadtxt(fc.REPO / SRC["idea95_root"] / "05_costs" / mesh / "poses.csv", delimiter=",", skiprows=2, ndmin=2)


def _v2_hit(poses: np.ndarray, info: Dict[str, Any], zone: float) -> Dict[str, float]:
    """V2's cache hit rate the cache rule gives on these camera paths at a zone size (degrees): the share of frames
    that reuse the stored list (no network run), cold pass and warm pass, averaged over the views. Computed from the
    recorded camera paths alone (no GPU), with the same rule the tool counts (checked against v1/v2 counts in score)."""
    frames = int(CFG["frames"])
    runs = [V.expected_net_runs(V.path_eyes(p[1:4], p[4:7], p[7:10], frames, float(CFG["path_amp_deg"])),
                                info["rig_centre"], info["unit_radius"], float(zone), float(CFG["shells_per_octave"]))["v2"]
            for p in poses]
    cold = 1.0 - float(np.mean([r[0] for r in runs])) / frames
    warm = 1.0 - float(np.mean([r[1] for r in runs])) / frames
    return {"cold": cold, "warm": warm}


def _tool_common(info: Dict[str, Any]) -> List[str]:
    return [*info["mesh_args"], "--max-group", str(int(CFG["max_group"])),
            "--rig", ",".join(f"{v:.9g}" for v in info["rig_centre"]), "--unit", f"{info['unit_radius']:.9g}",
            "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
            "--hiz-base", str(int(CFG["hiz_base"])), "--hiz-levels", str(int(CFG["hiz_levels"]))]


def _tool_json(proc: Any) -> Dict[str, Any]:
    """The one JSON line the tool prints on stdout for labels and infer (device, rows, seconds)."""
    for line in reversed((proc.stdout or "").splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    raise fc.StepFailed("the tool printed no result line")


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check(CFG["pins"])
        _pin_check(CFG["imported_pins"])  # idea 149's files this flow imports: a change there needs a re-pin here
        state = json.loads((fc.REPO / SRC["idea101_root"] / "state.json").read_text(encoding="utf-8"))
        src = state["stages"]["source"]["outputs"]["meshes"]
        meshes: Dict[str, Any] = {}
        for m in ctx.p["mesh_names"]:
            e = src[m]
            n = int(ctx.p["views"]) or len(e["cap_far_rows"])  # 0 = every held-out view (full run)
            pick = np.linspace(0, len(e["cap_far_rows"]) - 1, n).round().astype(int).tolist()
            meshes[m] = {"tier": e["tier"], "triangles": int(e["triangles"]), "fovy": float(e["fovy"]),
                         "mesh_args": [str(a) for a in e["mesh_args"]], "rig_centre": [float(v) for v in e["rig_centre"]],
                         "unit_radius": float(e["unit_radius"]), "views": [int(e["cap_far_rows"][i]) for i in pick],
                         "direction_id": [int(e["direction_id"][i]) for i in pick],
                         "cap_rows": [int(v) for v in e["cap_far_rows"]]}
        print(f"  idea 101 read: {len(meshes)} mesh(es), {ctx.p['views'] or 'all'} held-out views each")
        return {"meshes": meshes, "order": list(ctx.p["mesh_names"])}
    return Stage("source", guarded(fn), "the pins, then idea 101's recorded meshes and held-out views, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with idea 149's playground/149_gpu_resident_visibility/"
                             "cpp/build_tool.bat (this idea has no cpp/ of its own)")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/{CONFIG_NAME} tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--mode", "selfcheck"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 149's tool at its pin (not rebuilt here), then its self-check")


def labels_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            poses = _poses(m)
            cap = poses[info["cap_rows"]]
            cap_dirs = cap[:, 1:4] - cap[:, 4:7]
            cap_dirs /= np.linalg.norm(cap_dirs, axis=1, keepdims=True)
            unit = info["unit_radius"]
            dirs, dists = V.split_training_directions(int(ctx.p["train_poses"]), cap_dirs, float(TR["cap_margin_deg"]),
                                                      unit * TR["distance_units"][0], unit * TR["distance_units"][1],
                                                      int(TR["pose_seed"]))
            rig = np.asarray(info["rig_centre"])
            eyes = rig + dirs * dists[:, None]
            train_csv = folder / "train_poses.csv"
            with open(train_csv, "w", encoding="utf-8") as f:
                f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n")
                for i, e in enumerate(eyes):
                    f.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{rig[0]:.9g},{rig[1]:.9g},{rig[2]:.9g},0,1,0,{info['fovy']:.9g}\n")
            (folder / "train_rows.txt").write_text("".join(f"{i}\n" for i in range(len(eyes))), encoding="utf-8")
            (folder / "held_rows.txt").write_text("".join(f"{v}\n" for v in info["views"]), encoding="utf-8")
            records = {}
            for name, csv_path, rows in (("train", train_csv, folder / "train_rows.txt"),
                                         ("held", fc.REPO / SRC["idea95_root"] / "05_costs" / m / "poses.csv",
                                          folder / "held_rows.txt")):
                t0 = time.perf_counter()
                proc = fc.run([TOOL, "--mode", "labels", *_tool_common(info), "--poses", str(csv_path), "--rows", str(rows),
                               "--out", str(folder / name)], log=folder / f"{name}.log")
                rec = _tool_json(proc)
                rec["wall_seconds"] = round(time.perf_counter() - t0, 3)
                records[name] = rec
            parts = V.read_parts(folder / "train_parts.bin")
            counts = np.fromfile(folder / "train_counts.bin", np.uint32).reshape(len(eyes), len(parts))
            flags = np.fromfile(folder / "train_flags.bin", np.uint8).reshape(len(eyes), len(parts))
            wrong = int(((counts > 0) & ((flags & 7) != 7)).sum())
            if wrong:
                raise fc.StepFailed(f"{m}: an exact test hides {wrong} (pose, part) rows that have pixels")
            np.save(folder / "train_eyes.npy", eyes)
            out[m] = {"dir": _rel(ctx, folder), "parts": int(len(parts)), "train_poses": int(len(eyes)),
                      "visible_share": float((counts > 0).mean()), "geometric_pass_share": float(((flags & 3) == 3).mean()),
                      "all_exact_pass_share": float(((flags & 7) == 7).mean()), "device": "gpu (the tool: raster + compute)",
                      "records": records}
            print(f"  {m}: {len(parts)} parts, {len(eyes)} training cameras; visible {100 * out[m]['visible_share']:.1f} %, "
                  f"exact tests keep {100 * out[m]['all_exact_pass_share']:.1f} %")
        return {"labels": out}
    return Stage("labels", guarded(fn), "per mesh, on the GPU: exact visible parts for the training cameras and the "
                                        "held-out views (the tool's labels mode)")


def train_stage() -> Stage:
    def fn(ctx: Context):
        network_device("train")  # CUDA only (owner rule 2026-11-18)
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            src = ctx.root / lab["dir"]
            parts = V.read_parts(src / "train_parts.bin")
            eyes = np.load(src / "train_eyes.npy")
            rig = np.asarray(info["rig_centre"])
            fwds = rig - eyes
            fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
            counts = np.fromfile(src / "train_counts.bin", np.uint32).reshape(len(eyes), len(parts))
            flags = np.fromfile(src / "train_flags.bin", np.uint8).reshape(len(eyes), len(parts))
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {}
            for s in ctx.p["seeds"]:
                out[m][str(int(s))] = {}
                for kind in KINDS:
                    target, weight = V.labels_for(kind, counts, flags)
                    fit = V.train_visibility_net(
                        parts, eyes, fwds, target, weight, rig, info["unit_radius"], seed=int(s), hidden=TR["hidden"],
                        emb=int(TR["embedding"]), epochs=int(ctx.p["epochs"]), poses_per_step=int(TR["poses_per_step"]),
                        lr=float(TR["learning_rate"]), wrong_hidden_weight=float(TR["wrong_hidden_weight"]),
                        held_fraction=float(TR["held_fraction"]), max_wrong_share=float(TR["max_wrongly_hidden_share"]))
                    cpu_network_guard(fit["record"], "train")  # CUDA only, quick and full (owner rule 2026-11-18)
                    raw = folder / f"seed{int(s)}_{kind}.raw"
                    raw.write_bytes(fit["blob"])
                    out[m][str(int(s))][kind] = {"raw": _rel(ctx, raw), **fit["record"]}
                    cal = fit["record"]["calibration"]
                    print(f"  {m} seed {s} {kind}: {fit['record']['seconds']} s on {fit['record']['device']}, held loss "
                          f"{fit['record']['best_held_loss']:.4f} (base rate {fit['record']['base_rate_held_loss']:.4f}, "
                          f"{'trained' if fit['record']['trained'] else 'NOT trained'}); calibrated cut "
                          f"{cal['cut']:.3f} hides {100 * cal['hidden_share']:.2f} % of calibration rows, wrongly "
                          f"{100 * cal['wrong_hidden_share']:.2f} %")
        return {"trained": out}
    return Stage("train", guarded(fn), "per mesh, seed and kind, on the GPU: the 'all' network (v1, v2, v3) and the 'occ' "
                                       "network (v4)")


def export_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {}
            for s, kinds in ctx.out["trained"][m].items():
                out[m][s] = {}
                for kind, rec in kinds.items():
                    blob = (ctx.root / rec["raw"]).read_bytes()
                    net = V.unpack_weights(blob)  # the format check: a file the tool would refuse stops here
                    if net["emb"].shape[0] != ctx.out["labels"][m]["parts"]:
                        raise fc.StepFailed(f"{m} seed {s} {kind}: the embedding has the wrong part count")
                    path = folder / f"seed{s}_{kind}.x149net"
                    path.write_bytes(blob)
                    out[m][s][kind] = {"weights": _rel(ctx, path), "sha256": fc.sha256_file(path), "precision": "fp32",
                                       "bytes": len(blob)}
        return {"weights": out}
    return Stage("export", guarded(fn), "the weights in the tool's X149NET1 format (FP32), with their sha256")


def guard_stage() -> Stage:
    def fn(ctx: Context):
        network_device("guard")  # the torch reference runs on the same device
        g = CFG["guard"]
        report: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        problems: List[str] = []
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            src = ctx.root / lab["dir"]
            parts = V.read_parts(src / "train_parts.bin")
            n = len(info["views"])
            counts = np.fromfile(src / "held_counts.bin", np.uint32).reshape(n, len(parts))
            flags = np.fromfile(src / "held_flags.bin", np.uint8).reshape(n, len(parts))
            visible = counts > 0
            asked_of = {"all": np.ones_like(visible, bool), "occ": (flags & 3) == 3}
            # The per-part prior: hide the parts never visible on the training poses (the trivial rule to beat).
            train_counts = np.fromfile(src / "train_counts.bin", np.uint32).reshape(-1, len(parts))
            never = V.never_visible(train_counts > 0)
            poses = _poses(m)[info["views"]]
            eyes = poses[:, 1:4]
            fwds = poses[:, 4:7] - eyes
            fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            report[m] = {"prior": {k: V.prior_stats(never, visible, asked_of[k]) for k in KINDS}}
            for s, kinds in ctx.out["weights"][m].items():
                report[m][s] = {}
                for kind, w in kinds.items():
                    prefix = folder / f"seed{s}_{kind}"
                    proc = fc.run([TOOL, "--mode", "infer", *_tool_common(info), "--poses",
                                   str(fc.REPO / SRC["idea95_root"] / "05_costs" / m / "poses.csv"), "--rows",
                                   str(src / "held_rows.txt"), "--weights", str(ctx.root / w["weights"]), "--out", str(prefix)],
                                  log=folder / f"seed{s}_{kind}.log")
                    rec = _tool_json(proc)
                    logits = np.fromfile(f"{prefix}_logits.bin", np.float32).reshape(n, len(parts))
                    k = min(int(g["roundtrip_poses"]), n)
                    blob = (ctx.root / w["weights"]).read_bytes()
                    ref = V.torch_logits(blob, parts, eyes[:k], fwds[:k], info["rig_centre"], info["unit_radius"])
                    worst = float(np.abs(ref - logits[:k]).max())
                    if worst > float(g["roundtrip_tolerance"]):
                        raise fc.StepFailed(f"{m} seed {s} {kind}: the shader's logits differ from torch by {worst:.5f} "
                                            f"(limit {g['roundtrip_tolerance']})")
                    # The cut is the one the weights file carries: the calibrated threshold of this network.
                    thr = float(V.unpack_weights(blob)["hide_threshold"])
                    cut = V.zcut(thr)
                    asked = asked_of[kind]
                    st = V.share_stats(logits, visible, asked, cut)
                    prior = report[m]["prior"][kind]
                    trained_rec = ctx.out["trained"][m][s][kind]
                    beats = st["hidden_share"] > prior["hidden_share"] and st["wrong_hidden_share"] <= prior["wrong_hidden_share"]
                    report[m][s][kind] = {
                        "hidden_share": st["hidden_share"], "roundtrip_max_abs": worst, "infer_seconds": rec["seconds"],
                        "device": "gpu (compute shader)", "threshold": thr, "cut": cut,
                        "held_hole_share": st["wrong_hidden_share"], "held_truly_hidden_share": float(1.0 - st["visible_asked"] / max(st["asked"], 1)),
                        "calibration": trained_rec["calibration"], "trained": trained_rec["trained"],
                        "prior_hidden_share": prior["hidden_share"], "prior_wrong_hidden_share": prior["wrong_hidden_share"],
                        "beats_prior": bool(beats)}
                    provenance.append({"model_sha256": w["sha256"], "model": w["weights"], "mesh": m, "seed": int(s),
                                       "kind": kind, "predictions": _rel(ctx, Path(f"{prefix}_logits.bin")),
                                       "predictions_sha256": fc.sha256_file(Path(f"{prefix}_logits.bin"))})
                    share = st["hidden_share"]
                    if not trained_rec["trained"]:
                        problems.append(f"{m} seed {s} {kind} NOT TRAINED: held loss {trained_rec['best_held_loss']:.4f} is "
                                        f"not below the constant base rate {trained_rec['base_rate_held_loss']:.4f} "
                                        f"after {len(trained_rec['held_loss_per_epoch'])} epochs")
                    elif not float(g["min_hidden_share"]) <= share <= float(g["max_hidden_share"]):
                        problems.append(f"{m} seed {s} {kind} trained but hides {100 * share:.2f} % of the parts it is asked "
                                        f"about on the held views (calibrated cut {cut:.3f})")
                    print(f"  {m} seed {s} {kind}: hides {100 * share:.2f} % on the held views, wrongly hidden "
                          f"{100 * st['wrong_hidden_share']:.2f} %; prior hides {100 * prior['hidden_share']:.2f} % "
                          f"(wrong {100 * prior['wrong_hidden_share']:.2f} %); "
                          f"{'beats the prior' if beats else 'DOES NOT BEAT the prior'}; shader vs torch {worst:.2e}")
        path = ctx.stage_dir / "guard.json"
        path.write_text(json.dumps(report, indent=1), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems[:6]))
        return {"guard": _rel(ctx, path), "prediction_provenance": provenance}
    return Stage("guard", guarded(fn), "the shader's logits against torch on a sample; the network must hide something")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        arms = len(V.arm_names(CFG["seeds"]))
        rounds = int(CFG["warmup"]) + int(CFG["repeats"])
        full_meshes = Z.group_names()
        formula = {"meshes": len(full_meshes), "arms": arms, "frames": int(CFG["frames"]), "passes": 2, "rounds": rounds,
                   "views": "every held-out view (108 per mesh)"}
        if ctx.mode != "full":
            note = {"mode": ctx.mode, "formula": formula,
                    "note": "the quick run's summary stage writes quick_rates.json; the full run scales from it"}
            (ctx.stage_dir / "estimate.json").write_text(json.dumps(note, indent=1), encoding="utf-8")
            return {"estimate": _rel(ctx, ctx.stage_dir / "estimate.json")}
        rates_path = fc.output_root(IDEA, "quick") / "quick_rates.json"
        r = json.loads(rates_path.read_text(encoding="utf-8")) if rates_path.is_file() else {}
        if not (r.get("complete") is True and float(r.get("train_s_per_row", 0.0)) > 0.0):
            raise Incomplete("unknown: no completed quick run to scale the time estimate from (rule 14); run "
                             "run_all.bat --quick first. Nothing is estimated, so the full run stops here")
        views = {m: len(ctx.out["meshes"][m]["views"]) for m in ctx.out["order"]}
        fit = int(round(int(TR["train_poses"]) * (1.0 - float(TR["held_fraction"]))))
        n_nets = len(CFG["seeds"]) * len(KINDS)
        per_net = {m: ctx.out["labels"][m]["parts"] * fit * int(TR["epochs"]) * float(r["train_s_per_row"]) / 60.0
                   for m in ctx.out["order"]}  # minutes of one network (one mesh, one seed, one kind)
        train_total = sum(per_net[m] * n_nets for m in ctx.out["order"])
        guard_total = len(ctx.out["order"]) * n_nets * float(r["guard_s_per_network"]) / 60.0
        frames_per_mesh = {m: views[m] * arms * rounds * int(CFG["frames"]) * (1 + WARM_CYCLES) for m in views}
        timing_frames = sum(frames_per_mesh.values())
        timing_minutes = (timing_frames * float(r["timing_s_per_frame"]) + len(ctx.out["order"]) * float(r["tool_start_s"])) / 60.0
        network_total = train_total + guard_total
        est = {
            "formula": formula, "scaled_from": str(rates_path),
            "per_network": {"unit": "one mesh, one seed, one kind", "minutes_by_mesh": {m: round(v, 2) for m, v in per_net.items()},
                            "limit_minutes": float(CFG["max_network_stage_minutes"])},
            "train": {"device": "cuda", "minutes_total": round(train_total, 1), "trainings": len(ctx.out["order"]) * n_nets},
            "guard": {"device": "gpu", "minutes_total": round(guard_total, 1)},
            "network_total": {"minutes": round(network_total, 1), "limit_minutes": float(CFG["max_network_total_minutes"])},
            "labels": {"device": "gpu", "minutes": round(sum(x["records"]["train"]["wall_seconds"] + x["records"]["held"]["wall_seconds"]
                                                             for x in ctx.out["labels"].values()) / 60.0, 2), "measured": True},
            "timing": {"device": "gpu", "setting": FPS_NAME, "frames_per_sample": FPS_FRAMES, "frames": timing_frames,
                       "minutes": round(timing_minutes, 1),
                       "note": "scaled from the quick mesh (the smallest tier); larger tiers draw longer: a lower bound"},
        }
        path = ctx.stage_dir / "estimate.json"
        path.write_text(json.dumps(est, indent=1), encoding="utf-8")
        per_limit = float(CFG["max_network_stage_minutes"])
        total_limit = float(CFG["max_network_total_minutes"])
        print(f"  estimate: one network at most {max(per_net.values()):.1f} min (limit {per_limit:.0f} per mesh and seed); "
              f"all networks {network_total:.1f} min (limit {total_limit:.0f})")
        print(f"  estimate: timing with the '{FPS_NAME}' setting ({FPS_FRAMES} frames per sample): about "
              f"{timing_minutes:.1f} min for the full run (scaled from the quick mesh; a lower bound)")
        long = [m for m in per_net if per_net[m] > per_limit]
        if long:
            raise Incomplete(f"a network is estimated over {per_limit:.0f} min per mesh and seed: {long}; fix before the run (rule 14)")
        if network_total > total_limit:
            raise Incomplete(f"all network stages are estimated at {network_total:.0f} min, over {total_limit:.0f} min in total "
                             "(max_network_total_minutes); fix before the run (rule 14)")
        return {"estimate": _rel(ctx, path)}
    return Stage("estimate", guarded(fn), "the time estimate of the network stages and the timing, scaled from the quick run")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        names = V.arm_names(ctx.p["seeds"])
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = folder / "view_rows.txt"
            rows_file.write_text("".join(f"{v}\n" for v in info["views"]), encoding="utf-8")
            weights = {s: {k: ctx.root / w["weights"] for k, w in kinds.items()} for s, kinds in ctx.out["weights"][m].items()}
            arms: List[str] = []
            for spec in V.arm_specs(ctx.p["seeds"], weights):
                arms += ["--arm", spec]
            prefix = folder / "run"
            args = [TOOL, "--mode", "time", *_tool_common(info), "--poses",
                    str(fc.REPO / SRC["idea95_root"] / "05_costs" / m / "poses.csv"), "--rows", str(rows_file),
                    "--out", str(prefix), "--frames", str(int(CFG["frames"])), "--path-amp", str(CFG["path_amp_deg"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--order-seed", str(int(CFG["order_seed"])), "--zone-deg", str(CFG["zone_deg"]),
                    "--shells-per-octave", str(CFG["shells_per_octave"]), "--slots", str(int(CFG["slots"])),
                    "--verify-every", str(int(CFG["verify_every"])), "--verify-mod", str(int(CFG["verify_mod"])),
                    "--fallback-limit", str(int(CFG["fallback_limit"])), "--warm-cycles", str(WARM_CYCLES),
                    "--audit-stride", str(int(CFG["audit_stride"])), *arms]  # no --hide-threshold: each network's own cut
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            t0 = time.perf_counter()
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3, 5))
            seconds = time.perf_counter() - t0
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            if proc.returncode == 5:
                raise Incomplete(f"{m}: BLOCKED: the GL context cannot run the compute passes or the indirect count draw")
            header, arm_info, rows = V.read_time_csv(Path(f"{prefix}_time.csv"))
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the GPU must be the RTX 3080")
            want = {"frames": int(CFG["frames"]), "warmup": int(CFG["warmup"]), "repeats": int(ctx.p["repeats"]),
                    "warm_cycles": WARM_CYCLES,
                    "order_seed": int(CFG["order_seed"]), "slots": int(CFG["slots"]), "verify_every": int(CFG["verify_every"]),
                    "net_precision": "fp32", "net_device": "gpu_compute_shader", "parts": ctx.out["labels"][m]["parts"]}
            bad = [f"{k} is {header.get(k)!r}, expected {v}" for k, v in want.items() if header.get(k) != str(v)]
            if header.get("power") != "ac" and not CFG["allow_battery"]:
                bad.append("the run was not on AC power")
            if bad:
                raise fc.StepFailed(f"{m}: time.csv header: " + "; ".join(bad))
            for arm in names:
                V.column(rows, arm, info["views"], "cold_ns")  # every arm has a row on every view
            timed[m] = {"dir": _rel(ctx, folder), "time": _rel(ctx, Path(f"{prefix}_time.csv")), "header": header,
                        "arms": arm_info, "wall_seconds": round(seconds, 2), "device": "gpu"}
            print(f"  {m}: timed {len(names)} arms on {len(info['views'])} views in {seconds:.0f} s")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with the whole mesh, the live baseline twice and v1..v4 per "
                                        "seed; GPU timer queries, the same path and rounds for every arm")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        names = V.arm_names(seeds)
        per_view: Dict[str, Any] = {}
        per_mesh: Dict[str, Any] = {}
        problems: List[str] = []
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            _, arm_info, rows = V.read_time_csv(ctx.root / timed["time"])
            views = info["views"]
            parts = float(ctx.out["labels"][m]["parts"])
            costs = {a: V.frame_cost(V.column(rows, a, views, "cold_ns"), V.column(rows, a, views, "warm_ns"),
                                     V.column(rows, a, views, "host_submit_ns"), V.column(rows, a, views, "host_decide_ns"), a)
                     for a in names}
            col = lambda a, k: V.column(rows, a, views, k)  # noqa: E731
            arms: Dict[str, Any] = {}
            for a in names:
                frames = float(col(a, "audited_frames").sum())
                vis, vis_px = float(col(a, "visible_parts").sum()), float(col(a, "visible_px").sum())
                holes = float((col(a, "holes_cold") + col(a, "holes_warm")).sum())
                hole_px = float((col(a, "hole_px_cold") + col(a, "hole_px_warm")).sum())
                arms[a] = {
                    "us_per_frame": float(costs[a].mean() / 1000.0), "cold_us": float(col(a, "cold_ns").mean() / 1000.0),
                    "warm_us": float(col(a, "warm_ns").mean() / 1000.0),
                    "host_submit_us": float(col(a, "host_submit_ns").mean() / 1000.0),
                    "host_decide_us": float(col(a, "host_decide_ns").mean() / 1000.0),
                    "net_runs_per_frame_cold": float(col(a, "net_runs_cold").mean() / float(CFG["frames"])),
                    "net_runs_per_frame_warm": float(col(a, "net_runs_warm").mean() / float(CFG["frames"])),
                    "drawn_part_share": float(col(a, "kept_parts").sum() / (frames * parts)) if frames else float("nan"),
                    "hole_part_share": holes / vis if vis else float("nan"),
                    "hole_pixel_share": hole_px / vis_px if vis_px else float("nan"),
                    "holes_per_audited_frame": holes / frames if frames else float("nan"),
                    "verify_model_false_culls": float(col(a, "verify_model_false_culls").sum()),
                    "miss_path": arm_info.get(a, {}).get("miss_path", "")}
            # The cache rules, re-derived from the camera path alone, against what the tool counted (v1 exactly).
            poses = _poses(m)[views]
            v1 = V.arm_name("v1", seeds[0])
            if not np.allclose(col(v1, "net_runs_cold"), float(CFG["frames"])):
                problems.append(f"{m}: v1 did not run its network on every frame")
            expect = [V.expected_net_runs(V.path_eyes(p[1:4], p[4:7], p[7:10], int(CFG["frames"]), float(CFG["path_amp_deg"])),
                                          info["rig_centre"], info["unit_radius"], float(CFG["zone_deg"]),
                                          float(CFG["shells_per_octave"])) for p in poses]
            per_view[m] = {"dirs": np.asarray(info["direction_id"], np.int64), "costs": costs}
            per_mesh[m] = {"tier": info["tier"], "parts": int(parts), "views": len(views), "arms": arms,
                           "truly_visible_part_share": float(col("live", "visible_parts").sum() /
                                                             max(col("live", "audited_frames").sum() * parts, 1.0)),
                           "expected_net_runs_cold": {v: float(np.mean([e[v][0] for e in expect])) for v in V.VARIANTS},
                           "expected_net_runs_warm": {v: float(np.mean([e[v][1] for e in expect])) for v in V.VARIANTS},
                           "v2_hit_expected": _v2_hit(poses, info, float(CFG["zone_deg"])),
                           "v2_hit_zone_sensitivity": {f"{float(z):g}": _v2_hit(poses, info, float(z))
                                                       for z in CFG["zone_sensitivity_deg"]}}

        tiers: Dict[str, List[str]] = {}
        for m in order:
            tiers.setdefault(per_mesh[m]["tier"], []).append(m)
        level = BAR.CI_LEVEL
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        units: Dict[str, Any] = {}
        for unit, meshes in tiers.items():
            ids = np.asarray(sorted(set.intersection(*[set(per_view[m]["dirs"].tolist()) for m in meshes])), np.int64)
            sums: Dict[str, Dict[str, np.ndarray]] = {}
            for m in meshes:
                keep = np.isin(per_view[m]["dirs"], ids)
                sums[m] = {a: P.direction_sums(per_view[m]["costs"][a][keep], per_view[m]["dirs"][keep], ids) for a in names}
            draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
            live = {m: sums[m]["live"] for m in meshes}
            whole = {m: sums[m]["whole"] for m in meshes}
            control = P.pooled_control({m: sums[m]["live_b"] for m in meshes}, live, draws, level, limit, half)
            vs_live = {v: P.pooled_median_ci({m: [sums[m][V.arm_name(v, s)] for s in seeds] for m in meshes}, live, draws, level)
                       for v in V.VARIANTS}
            vs_whole = {v: P.pooled_median_ci({m: [sums[m][V.arm_name(v, s)] for s in seeds] for m in meshes}, whole, draws, level)
                        for v in V.VARIANTS}
            units[unit] = {"meshes": meshes, "directions": int(len(ids)), "control": control, "vs_live": vs_live,
                           "vs_whole": vs_whole,
                           "whole_vs_live": P.pooled_median_ci({m: [whole[m]] for m in meshes}, live, draws, level)}
            for v in V.VARIANTS:
                ctx.metrics[f"{v}_vs_live_{unit}"] = round(float(vs_live[v]["median"]), 9)
            ctx.metrics[f"whole_vs_live_{unit}"] = round(float(units[unit]["whole_vs_live"]["median"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            print(f"  {unit}: " + ", ".join(f"{v} {V.pct(vs_live[v]['median'])}" for v in V.VARIANTS)
                  + f" than live; whole mesh {V.pct(units[unit]['whole_vs_live']['median'])}; A/A {_f(control['median'])}")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %")
        if ctx.mode == "full" and (len(tiers) < V.UNITS_EXPECTED or any(len(ms) < Z.MESHES_PER_TIER for ms in tiers.values())):
            problems.append(f"tiers short of meshes: {sorted(tiers)}")
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"units": units, "per_mesh": per_mesh}, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the A/A control, v1..v4 against the live baseline and the whole mesh "
                                       "(pooled, worst seed, joint CI), holes and network runs")


def _write_quick_rates(ctx: Context) -> None:
    """The quick run's measured rates, for the full run's estimate stage."""
    train = [r for m in ctx.out["trained"].values() for kinds in m.values() for r in kinds.values()]
    rounds = int(CFG["warmup"]) + int(ctx.p["repeats"])
    frames = sum(len(ctx.out["meshes"][m]["views"]) for m in ctx.out["order"]) * len(V.arm_names(ctx.p["seeds"])) * rounds \
        * int(CFG["frames"]) * (1 + WARM_CYCLES)
    wall = sum(t["wall_seconds"] for t in ctx.out["timed"].values())
    guard = json.loads((ctx.root / ctx.out["guard"]).read_text(encoding="utf-8"))
    infer = [k["infer_seconds"] for m in guard.values() for s in m.values() if isinstance(s, dict)
             for k in s.values() if isinstance(k, dict) and "infer_seconds" in k]
    rates = {"complete": True,
             "train_s_per_row": sum(r["seconds"] for r in train) / max(sum(r["network_rows"] for r in train), 1),
             "guard_s_per_network": float(np.mean(infer)) + 3.0, "tool_start_s": 3.0,
             "timing_s_per_frame": max(wall - 3.0 * len(ctx.out["timed"]), 0.0) / max(frames, 1),
             "quick_mesh_parts": {m: ctx.out["labels"][m]["parts"] for m in ctx.out["order"]},
             "quick_epochs": int(ctx.p["epochs"]), "quick_networks": len(train),
             "note": "timing_s_per_frame includes the hole audit and the warm cycles; measured on the quick mesh only"}
    (ctx.root / "quick_rates.json").write_text(json.dumps(rates, indent=1), encoding="utf-8")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        gated = OG.GATED
        for unit, u in units.items():
            g, w = u["vs_live"][gated], u["vs_whole"][gated]
            if not all(np.isfinite(x) for x in (g["median"], g["ci_upper"], w["median"], w["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic of {gated.upper()} is not finite; no verdict is read from it")
        result = OG.gated_result(units)
        faster = OG.faster_than_gated(units)
        declared = bool(CFG["gate"]["declared"])
        no_room = set(CFG["gate"]["no_room_tiers"])
        faster_text = "; ".join(f"{unit}: {', '.join(v.upper() for v in vs)} faster than V2"
                                for unit, vs in faster.items() if vs)
        clean_text = ("a reported variant is faster than the gated one: not a clean pass (" + faster_text + ")."
                      if faster_text else "V2 is the fastest of the four variants in every tier.")
        host_text = ("Host work (idea 149's tool, since 2026-11-18): the validity test and the decision to run the "
                     "network run on the host; their time is measured per frame (host_decide_us) and is INSIDE the gated "
                     "number: frame = max(GPU, host submit) + host decide, the rule of idea 145, for every arm.")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run; timing '{FPS_NAME}', {FPS_FRAMES} frames per sample)", "",
                 f"gate: {GATE}", "", DECLARED + ".", "",
                 (f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}). "
                  f"{clean_text}") if declared else
                 f"No decision: the gate is not declared. The declared gate would read {result.verdict}, "
                 f"{result.passed}/{result.total} tiers. {clean_text}", "",
                 "Where a network runs: always on the GPU, in the tool's compute shader, FP32. The gated V2: the network "
                 "runs only when the camera leaves the validity zone of the stored list; inside the zone the stored list is "
                 "drawn with no network run. v1, v3, v4 are reported beside it.", "",
                 "## Every variant against the live baseline and the whole mesh, pooled per tier, worst seed "
                 "(V2 is the gated variant; the other three are reported beside it)", "",
                 "| tier | variant | vs live (median) | vs live (CI upper) | vs whole mesh (median) | vs whole mesh (CI upper) "
                 "| role | no room (pre-check) |", "|---|---|---:|---:|---:|---:|---|---|"]
        for unit, u in units.items():
            for v in V.VARIANTS:
                vl, vw = u["vs_live"][v], u["vs_whole"][v]
                lines.append(f"| {unit} | {v.upper()} | {V.pct(vl['median'])} | {_f(vl['ci_upper'])} | "
                             f"{V.pct(vw['median'])} | {_f(vw['ci_upper'])} | {'gated' if v == gated else 'reported'} | "
                             f"{'yes' if unit in no_room else ''} |")
        lines += ["", "## What makes V2 specific: cache hit rate (share of frames that reuse the stored list; no network run)", "",
                  f"Camera path: {CFG['path_amp_deg']:g} degrees out and back, {CFG['frames']} frames per cold pass and per warm "
                  f"pass; zone (validity ball) {CFG['zone_deg']:g} degrees: a stored answer holds while the eye stays inside "
                  "its ball (angle and distance limits of visibility_core.inside_ball).", "",
                  "| tier | hit rate measured, cold pass | warm pass | expected by the rule, cold | warm | "
                  f"at {CFG['zone_sensitivity_deg'][0]:g} deg zone, cold / warm | at {CFG['zone_sensitivity_deg'][1]:g} deg zone, cold / warm |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            ms = u["meshes"]
            meas_c = 1.0 - float(np.mean([per_mesh[m]["arms"][V.arm_name("v2", seeds[0])]["net_runs_per_frame_cold"] for m in ms]))
            meas_w = 1.0 - float(np.mean([per_mesh[m]["arms"][V.arm_name("v2", seeds[0])]["net_runs_per_frame_warm"] for m in ms]))
            exp_c = float(np.mean([per_mesh[m]["v2_hit_expected"]["cold"] for m in ms]))
            exp_w = float(np.mean([per_mesh[m]["v2_hit_expected"]["warm"] for m in ms]))
            sens = []
            for z in CFG["zone_sensitivity_deg"]:
                key = f"{float(z):g}"
                sc = float(np.mean([per_mesh[m]["v2_hit_zone_sensitivity"][key]["cold"] for m in ms]))
                sw = float(np.mean([per_mesh[m]["v2_hit_zone_sensitivity"][key]["warm"] for m in ms]))
                sens.append(f"{100 * sc:.1f} % / {100 * sw:.1f} %")
            lines.append(f"| {unit} | {100 * meas_c:.1f} % | {100 * meas_w:.1f} % | {100 * exp_c:.1f} % | {100 * exp_w:.1f} % | "
                         f"{sens[0]} | {sens[1]} |")
        lines += ["", "The expected column is the cache rule run on the recorded camera paths (no GPU); the measured column is "
                  "the tool's count for seed " + str(seeds[0]) + ". The sensitivity columns re-run the same rule at other zone "
                  "sizes, and are not measured timings.", ""]
        lines += ["", "A/A control per tier (live twice): " + "; ".join(
            f"{unit} median {_f(u['control']['median'])}, half-width {100.0 * u['control']['half_width']:.3f} %"
            for unit, u in units.items()) + ".",
                  "Whole mesh against live: " + "; ".join(f"{unit} {V.pct(u['whole_vs_live']['median'])}"
                                                         for unit, u in units.items()) + ".", ""]
        lines += ["", "## Per mesh (first seed): microseconds per frame, network runs per frame (cold pass, warm pass), "
                  "parts drawn, holes (reported, never gated)", "",
                  "| mesh | parts | truly visible | arm | us per frame (cold, warm) | network runs per frame | parts drawn | "
                  "visible parts wrongly hidden | their pixels |", "|---|---:|---:|---|---|---|---:|---:|---:|"]
        for m, s in per_mesh.items():
            for a in ["whole", "live", *[V.arm_name(v, seeds[0]) for v in V.VARIANTS]]:
                r = s["arms"][a]
                drawn = "100 %" if a == "whole" else f"{100.0 * r['drawn_part_share']:.1f} %"
                holes = "0" if a == "whole" else f"{100.0 * r['hole_part_share']:.2f} %"
                hole_px = "0" if a == "whole" else f"{100.0 * r['hole_pixel_share']:.3f} %"
                lines.append(f"| {m} | {s['parts']} | {100.0 * s['truly_visible_part_share']:.1f} % | {a} | "
                             f"{r['us_per_frame']:.1f} ({r['cold_us']:.1f}, {r['warm_us']:.1f}) | "
                             f"{r['net_runs_per_frame_cold']:.3f}, {r['net_runs_per_frame_warm']:.3f} | {drawn} | {holes} | {hole_px} |")
        guard = json.loads((ctx.root / ctx.out["guard"]).read_text(encoding="utf-8"))
        lines += ["", "## Networks against the per-part prior (guard, held views; holes reported, never gated)", "",
                  "| mesh | seed | kind | trained | cut | calibrated wrong share | hides | wrongly hidden | prior hides | "
                  "prior wrongly hidden | beats prior |", "|---|---|---|---|---:|---:|---:|---:|---:|---:|---|"]
        not_beating = []
        for m, seeds_of in guard.items():
            for s, kinds in seeds_of.items():
                if s == "prior":
                    continue
                for kind, g in kinds.items():
                    cal = g["calibration"]
                    lines.append(f"| {m} | {s} | {kind} | {'yes' if g['trained'] else 'NO'} | {g['cut']:.3f} | "
                                 f"{100 * cal['wrong_hidden_share']:.2f} % | {100 * g['hidden_share']:.2f} % | "
                                 f"{100 * g['held_hole_share']:.2f} % | {100 * g['prior_hidden_share']:.2f} % | "
                                 f"{100 * g['prior_wrong_hidden_share']:.2f} % | {'yes' if g['beats_prior'] else 'NO (flagged)'} |")
                    if not g["beats_prior"]:
                        not_beating.append(f"{m} seed {s} {kind}")
        lines += ["", "Networks that do not beat the per-part prior: " + (", ".join(not_beating) if not_beating else "none") + ".", ""]
        lines += ["", "## What this does not say", "",
                  "- A frame here is one mesh on an offscreen 1024 x 1024 target, flat shading; not a game frame.",
                  "- The path cost of a view is the mean of a cold pass (caches empty) and a warm pass over the same path.",
                  "- The live baseline tests against the depth pyramid of the last frame (one phase); it can show a part one "
                  "frame late. Its holes are counted like every arm's.",
                  "- Holes are parts with pixels in the exact render that an arm did not draw, on audited frames only.",
                  "- One laptop and GPU model (RTX 3080 Laptop). Quick runs use one mesh, one seed, a few views.",
                  f"- {host_text}", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        if ctx.mode == "quick":
            _write_quick_rates(ctx)
            raise Incomplete("quick run: wiring and rates only, never a verdict (the verdict is the full run's); the "
                             f"report is written: {_rel(ctx, report)}")
        if not declared:
            raise Incomplete("the gate is not declared in configs (gate.declared); the report is written: "
                             f"{_rel(ctx, report)}")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=f"{DECLARED}; {clean_text} {host_text}")
    return Stage("summary", guarded(fn), "gate_summary.md; the decision by GateSpec once the gate is declared")


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 96's 9 merged meshes, 3 seeds, every held-out far cap view.
    full=dict(mesh_names=Z.group_names(), expected_units=V.UNITS_EXPECTED, seeds=list(CFG["seeds"]),
              repeats=int(CFG["repeats"]), views=0, train_poses=int(TR["train_poses"]), epochs=int(TR["epochs"])),
    # Quick: one mesh, one seed, a few views and training cameras. Wiring only, never a verdict.
    quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(CFG["quick_repeats"]), views=int(CFG["quick_views"]), train_poses=int(TR["quick_train_poses"]),
               epochs=int(TR["quick_epochs"])),
)

STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), export_stage(), guard_stage(), estimate_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

def main() -> None:
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()


if __name__ == "__main__":
    main()
