"""
Idea 127 - onion inference hysteresis: the network's last answer is reused while the camera stays inside a validity envelope
(a 16-bin anisotropic map of radius and angle, fitted on training paths only). Judged on inference removed at kept fidelity,
per network, in front of idea 56's classifier, idea 100's node-pruning network and idea 106's tile light-list network.
Plan: .ignore/implementation/plan_onion_inference_hysteresis.md (sections 1 to 4). The gate is PROPOSED [ambigious] [need
revision]; the owner confirms it by multiple choice before any run.

How the reuse works. The host networks and their finished runs are read by path and pinned (configs/hysteresis.json). Their
feature builders and decode rules are called by path (scripts/onion_reference.py); nothing of theirs is edited or copied.
Idea 106 has no ONNX: its torch state dict is exported here (scripts/onion_export_106.py), checked against torch.

    source      the pins (host states, norm stats, the 106 mlp config, idea 96's state), each network's meshes and rigs
    tool        the C++ timing tool at its pin, then --self-check (INCOMPLETE until cpp/ is built and its pin is filled)
    paths       per network, mesh, model seed: held-out paths (seed S) and training paths (seed S + offset), every speed
    reference   per network, mesh, seed: the every-frame answers of the host network along each path (the reference); 106 is
                exported to ONNX first; the tool's inputs (poses and features) are written for the held-out gate speed
    calibrate   per network, mesh, seed: the envelope (16 bins) and the isotropic ablation, on TRAINING pairs only
    guard       replayed skip rate on the calibration paths, every network, mesh and seed first; constant reference answers
                are reported (CONSTANT_ANSWERS, unearned); otherwise a degenerate layer is INCOMPLETE. Saves the fixed K.
    timing      the tool replays each held-out path at the gate speed (every_frame, every_frame_b, hysteresis, hysteresis_iso,
                fixed_interval, drift_budget); its recompute flags must equal the replay; fidelity from the reference answers
    score       per network: joint path bootstrap (worst seed per mesh, median over meshes), fidelity, A/A pooled, unearned
    summary     the gate (GateSpec, one row per network) and gate_summary.md with the failure breakdown

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

2026-11-16 (owner request, performance rework): idea 100's network is read from idea 136's run (idea 100's layout; the ONNX
file each seed recorded, e.g. T100k_1 seed 1337 kept train seed 1340); the per-frame check is O(1) on constants the last
recompute cached (the network runs only on a miss); the tool times check, feature copy, run, decode and idea 100's walk apart,
with a measured ONNX Runtime thread count and the reason of every recompute; the reference runs batched with build_threads
threads; the summary reports "lookup + miss inference (+ walk) per frame" and the fallback shares beside the gate.

Reference contract: ctx.out["ref_files"] maps "<net>|<mesh>|<seed>|<kind>|<speed>" to an npz with `answers` (paths, frames, K)
uint8. ctx.out["feat_files"] maps the held-out gate-speed key to the raw poses (.poses.f64) and features (.feats.f32) of the tool.
"""
from __future__ import annotations

import csv
import functools
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import onion_hysteresis_core as Q  # noqa: E402  (this idea's gate, paths, envelope, replay, guard, joint bootstrap)
import onion_reference as R  # noqa: E402  (host feature builders and decode rules, loaded by path)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "hysteresis.json").read_text(encoding="utf-8"))
NETS: Dict[str, Any] = CFG["networks"]
GATE = Q.GATE
GATE_SPEC = Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
GATE_SPEED = CFG["paths"]["gate_speed"]
TRAIN_OFFSET = int(CFG["paths"]["train_seed_offset"])
BUILD_THREADS = int(CFG["timing"]["build_threads"])   # untimed reference sessions (recorded in the stage outputs)


def _rel(ctx: Context, path: Any) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _key(*parts: Any) -> str:
    return "|".join(str(p) for p in parts)


def _subst(template: str, mesh: str = "", seed: Any = "") -> str:
    return template.replace("{mesh}", str(mesh)).replace("{seed}", str(seed))


def _dig(obj: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        obj = obj[part]
    return obj


def _state_rel(net: str, mode: str) -> str:
    c = NETS[net]
    return c["state"] if mode == "full" or "state_quick" not in c else c["state_quick"]


def _mode_key(c: Dict[str, Any], key: str, mode: str) -> str:
    """c[key], or c[key + '_quick'] in quick mode when the network has one."""
    return c[f"{key}_quick"] if mode == "quick" and f"{key}_quick" in c else c[key]


def _node_model(c: Dict[str, Any], state: Any, m: str, seed: Any, mode: str) -> Path:
    """Idea 136's network of one mesh and seed: the ONNX file the seed recorded (relative to its run root); the model
    pattern is the fallback for a state without the key."""
    try:
        rel = _dig(state, _subst(c["onnx_key"], m, seed))
    except (KeyError, TypeError):
        rel = ""
    if rel:
        return fc.REPO / f"{_mode_key(c, 'run_root', mode)}/{rel}"
    return fc.REPO / _subst(_mode_key(c, "model", mode), m, seed)


def _net_pins(ctx: Context) -> Dict[str, str]:
    """Every file the active networks read by path, with its recorded digest ('' = not pinned yet)."""
    rels: List[str] = []
    for net in ctx.p["networks"]:
        c = NETS[net]
        rels.append(_state_rel(net, ctx.mode))
        if "stats" in c:
            rels.append(c["stats"])
        if "mlp_config" in c:
            rels.append(c["mlp_config"])
        if c.get("rig") == "node_state" or c.get("tau_path", "").startswith("stages.train"):
            rels.append(NETS["node_100"]["state_quick" if ctx.mode == "quick" else "state"])
    seen = list(dict.fromkeys(rels))
    return {rel: CFG["pins"].get(rel, "") for rel in seen}


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE: the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/hysteresis.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _pinned_digests() -> Dict[str, str]:
    out = {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in CFG["pins"]}
    out[CFG["tool"]] = fc.sha256_file(TOOL) if TOOL.is_file() else ""
    for run in CFG["source_runs"].values():
        p = f"{run['root']}/state.json"
        out[p] = fc.sha256_file(fc.REPO / p) if (fc.REPO / p).is_file() else ""
    return out


def guarded(fn: Any) -> Any:
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _npz(path: Path) -> Dict[str, np.ndarray]:
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


def _envelope(ctx: Context, net: str, m: str, seed: Any, variant: str) -> Q.Envelope:
    data = _load_json(ctx.root / ctx.out["envelopes"][_key(net, m, seed, variant)])
    return Q.Envelope(r=np.asarray(data["r"], float), beta=np.asarray(data["beta"], float),
                      n_pairs=np.asarray(data["n_pairs"], int), isotropic=bool(data["isotropic"]))


def _paths_npz(ctx: Context, net: str, m: str, seed: Any, kind: str, speed: str) -> np.ndarray:
    return _npz(ctx.root / ctx.out["paths_files"][_key(net, m, seed, kind, speed)])["poses"]


def _ref_npz(ctx: Context, net: str, m: str, seed: Any, kind: str, speed: str) -> np.ndarray:
    return _npz(ctx.root / ctx.out["ref_files"][_key(net, m, seed, kind, speed)])["answers"]


def _eps_kwargs() -> Dict[str, Any]:
    e = CFG["envelope"]
    return {"eps": float(e["eps"]), "min_pairs": int(e["min_pairs"]), "n_r": int(e["n_r"]), "n_beta": int(e["n_beta"])}


def _read_tool_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return list(csv.DictReader(lines))


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """The pins, then each network's meshes (the idea 96 order, the expected count) and rigs from the hosts' own states."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        pins = {**_net_pins(ctx), f"{run['root']}/state.json": run["state_sha256"]}
        _pin_check(pins)
        st96 = _load_json(fc.REPO / f"{run['root']}/state.json")["stages"]
        if "inputs" not in st96:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks the inputs stage")
        order = list(st96["inputs"]["outputs"]["order"])
        net_meshes: Dict[str, List[str]] = {}
        rigs: Dict[str, Dict[str, Any]] = {}
        node_state = None
        for net in ctx.p["networks"]:
            c = NETS[net]
            if c["meshes"] == "idea96":
                want = int(CFG["quick"]["mesh_count"]) if ctx.mode == "quick" else int(c["expected_meshes"])
                if len(order) < want:
                    raise Incomplete(f"idea 96's {ctx.mode} run draws {len(order)} meshes, {net} needs {want}")
                meshes = order[:want]
            else:
                meshes = list(c["meshes"])
            net_meshes[net] = meshes
            if c.get("rig") == "stats":
                stats = _load_json(fc.REPO / c["stats"])
                for m in meshes:
                    rigs[_key(net, m)] = {"rig_centre": [float(x) for x in stats["center"]],
                                          "unit_radius": float(stats["radius"])}
            else:
                if node_state is None:
                    node_state = _load_json(fc.REPO / _state_rel("node_100", ctx.mode))["stages"]["source"]["outputs"]["meshes"]
                for m in meshes:
                    if m not in node_state:
                        raise Incomplete(f"mesh {m} is not in idea 100's {ctx.mode} source stage")
                    rigs[_key(net, m)] = {"rig_centre": [float(x) for x in node_state[m]["rig_centre"]],
                                          "unit_radius": float(node_state[m]["unit_radius"])}
        print("  meshes: " + ", ".join(f"{n}={len(v)}" for n, v in net_meshes.items()))
        return {"net_meshes": net_meshes, "rigs": rigs}
    return Stage("source", guarded(fn), "the pins, each network's meshes (idea 96's order and count) and rigs from the hosts' states")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check({CFG["tool"]: CFG["tool_sha256"]})
        if not TOOL.is_file():
            raise Incomplete(f"tool not built: {CFG['tool']} (build cpp/build_tool.bat; its pin is then filled)")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "the C++ timing tool at its pin, then its --self-check")


def paths_stage() -> Stage:
    """Per network, mesh and model seed: held-out paths (seed S) and training paths (seed S + offset), every speed."""
    def fn(ctx: Context):
        p = CFG["paths"]
        files: Dict[str, str] = {}
        for net in ctx.p["networks"]:
            units = float(NETS[net]["orbit_radius_units"])
            for m in ctx.out["net_meshes"][net]:
                rig = ctx.out["rigs"][_key(net, m)]
                radius = units * rig["unit_radius"]
                for seed in ctx.p["seeds"][net]:
                    for kind, pseed in (("held", int(seed)), ("train", int(seed) + TRAIN_OFFSET)):
                        for speed, step in p["speeds"].items():
                            poses = Q.split_hysteresis_paths(rig["rig_centre"], radius, pseed, int(ctx.p["paths_per_mesh"]),
                                                             int(ctx.p["frames"]), float(step), float(p["rotation_rad"]),
                                                             float(p["height_share"]))
                            path = ctx.stage_dir / net / m / f"paths_{kind}_{seed}_{speed}.npz"
                            path.parent.mkdir(parents=True, exist_ok=True)
                            np.savez(path, poses=poses)
                            files[_key(net, m, seed, kind, speed)] = _rel(ctx, path)
        print(f"  {len(files)} path files")
        return {"paths_files": files}
    return Stage("paths", guarded(fn), "per network, mesh and seed: held-out and training camera paths, every speed")


def reference_stage() -> Stage:
    """The every-frame answers of each host network along every path, with the host's own feature builders and decode."""
    def fn(ctx: Context):
        import onnxruntime as ort  # host runtime; not imported at module load

        out_dir = ctx.stage_dir
        ref_files: Dict[str, str] = {}
        feat_files: Dict[str, Dict[str, Any]] = {}
        for net in ctx.p["networks"]:
            c = NETS[net]
            for m in ctx.out["net_meshes"][net]:
                rig = ctx.out["rigs"][_key(net, m)]
                state = _load_json(fc.REPO / _state_rel(net, ctx.mode)) if "state" in c else None
                for seed in ctx.p["seeds"][net]:
                    ctx_mesh: Dict[str, Any] = {}
                    if net == "classifier_56":
                        model = fc.REPO / _subst(c["model"], m, seed)
                        ctx_mesh = {"stats_path": fc.REPO / c["stats"]}
                    elif net == "node_100":
                        model = _node_model(c, state, m, seed, ctx.mode)
                        tree_npz = fc.REPO / _subst(_mode_key(c, "tree", ctx.mode), m, seed)
                        tree, removable = R.tree_from_npz(tree_npz)
                        ctx_mesh = {"rig_centre": rig["rig_centre"], "unit_radius": rig["unit_radius"],
                                    "tau": float(_dig(state, _subst(c["tau_path"], m, seed))), "tree": tree,
                                    "removable": removable}
                    else:
                        ctx_mesh = {"centre": rig["rig_centre"],
                                    "region_radius": float(_dig(state, _subst(c["region_path"], m, seed))),
                                    "tau": float(_dig(state, _subst(c["tau_path"], m, seed))), "lights": int(c["lights"])}
                        model = None  # exported below
                    if model is not None and not model.is_file():
                        raise Incomplete(f"host model missing: {model.relative_to(fc.REPO).as_posix()}")

                    # the held-out gate-speed poses and features of this seed
                    kind_speed = [("held", GATE_SPEED), ("train", GATE_SPEED)] + [
                        (k, s) for k in ("held", "train") for s in CFG["paths"]["speeds"] if s != GATE_SPEED]
                    if net == "tiles_106":
                        import torch  # host training runtime; the export is checked against it
                        from onion_export_106 import export_tile_net
                        pt = fc.REPO / _subst(c["model"], m, seed)
                        if not pt.is_file():
                            raise Incomplete(f"host state dict missing: {pt.relative_to(fc.REPO).as_posix()}")
                        hidden = _load_json(fc.REPO / c["mlp_config"])["mlp_hidden"]
                        sample_poses = _paths_npz(ctx, net, m, seed, "held", GATE_SPEED)[0]
                        pos, dirs = R.flatten_cameras(sample_poses[None])
                        sample = R.features_106(pos[:1], dirs[:1], ctx_mesh["centre"], ctx_mesh["region_radius"])[0]
                        onnx_path = out_dir / net / m / f"net_seed{seed}.onnx"
                        info = export_tile_net(torch, ort, pt, onnx_path, hidden, sample, outputs=int(c["lights"]),
                                               inputs=int(c["input_dim"]))
                        batch_path = out_dir / net / m / f"net_seed{seed}_batch.onnx"
                        export_tile_net(torch, ort, pt, batch_path, hidden, sample, outputs=int(c["lights"]),
                                        inputs=int(c["input_dim"]), dynamic_rows=True)
                        model = onnx_path
                        print(f"  exported {m} seed {seed}: max diff {info['max_abs_diff']:.2e} (fixed for the tool, "
                              f"dynamic rows for the batched reference)")
                    else:
                        batch_path = model
                    # The untimed reference: batched, BUILD_THREADS threads (recorded); the tool reads `model` (fixed shape).
                    session = R.build_session(ort, batch_path, BUILD_THREADS)
                    tool_session = session if batch_path == model else R.build_session(ort, model, 1)
                    out_dim = int(c.get("output_dim", 0)) or (int(c["lights"]) if net == "tiles_106" else
                                                              int(len(ctx_mesh["tree"].left)))
                    for kind, speed in kind_speed:
                        poses = _paths_npz(ctx, net, m, seed, kind, speed)
                        answers, feats = R.reference_answers(net, poses, session=session, mesh_ctx=ctx_mesh)
                        path = out_dir / net / m / f"ref_{kind}_{seed}_{speed}.npz"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        np.savez(path, answers=answers.astype(np.uint8))
                        key = _key(net, m, seed, kind, speed)
                        ref_files[key] = _rel(ctx, path)
                        if kind == "held" and speed == GATE_SPEED:
                            bins = R.write_binaries(out_dir / net / m / f"tool_{seed}", poses, feats)
                            decode = "argmax" if net == "classifier_56" else f"threshold:{float(ctx_mesh['tau'])!r}"
                            tree_bin = ""
                            if net == "node_100":
                                # idea 100's tree for the tool's walk (timed apart; its answer is the reference's)
                                tb = out_dir / net / m / f"tree_{seed}.bin"
                                tb.write_bytes(Q.pack_tree(ctx_mesh["tree"].left, ctx_mesh["tree"].right,
                                                           ctx_mesh["tree"].group, ctx_mesh["removable"]))
                                tree_bin = _rel(ctx, tb)
                            feat_files[key] = {
                                "poses": _rel(ctx, bins["poses"]), "features": _rel(ctx, bins["features"]),
                                "model": str(model), "input": tool_session.get_inputs()[0].name,
                                "output": tool_session.get_outputs()[0].name, "rows": int(feats.shape[2]),
                                "in_dim": int(feats.shape[3]), "out_dim": out_dim, "decode": decode,
                                "tolerance": float(c["tolerance"]), "tree": tree_bin,
                            }
                        print(f"  {net} {m} seed {seed} {kind} {speed}: K={answers.shape[-1]}")
        return {"ref_files": ref_files, "feat_files": feat_files, "build_threads": BUILD_THREADS}
    return Stage("reference", guarded(fn), "per network, mesh, seed and path: the host's every-frame answers (the reference)")


def calibrate_stage() -> Stage:
    """Per network, mesh and seed: the envelope and the isotropic ablation, on TRAINING pairs only."""
    def fn(ctx: Context):
        out_dir = ctx.stage_dir
        envelopes: Dict[str, str] = {}
        texts: Dict[str, str] = {}
        for net in ctx.p["networks"]:
            tol = float(NETS[net]["tolerance"])
            for m in ctx.out["net_meshes"][net]:
                for seed in ctx.p["seeds"][net]:
                    parts = []
                    for speed in CFG["paths"]["speeds"]:
                        poses = _paths_npz(ctx, net, m, seed, "train", speed)
                        answers = _ref_npz(ctx, net, m, seed, "train", speed)
                        parts.append(Q.pair_table(poses, answers, tol))
                    pairs = {k: np.concatenate([q[k] for q in parts]) for k in parts[0]}
                    for variant, iso in (("hyst", False), ("iso", True)):
                        env = Q.calibrate_envelope(pairs, isotropic=iso, **_eps_kwargs())
                        stem = out_dir / net / m / f"envelope_{seed}_{variant}"
                        stem.parent.mkdir(parents=True, exist_ok=True)
                        stem.with_suffix(".json").write_text(json.dumps({**env.to_dict(), "pairs": int(pairs["dist"].size)},
                                                                        indent=1), encoding="utf-8")
                        stem.with_suffix(".txt").write_text(env.to_text(), encoding="utf-8")
                        k = _key(net, m, seed, variant)
                        envelopes[k] = _rel(ctx, stem.with_suffix(".json"))
                        texts[k] = _rel(ctx, stem.with_suffix(".txt"))
        print(f"  {len(envelopes)} envelopes fitted on training pairs")
        return {"envelopes": envelopes, "envelope_txt": texts}
    return Stage("calibrate", guarded(fn), "per network, mesh and seed: the 16-bin envelope and the isotropic ablation")


def guard_stage() -> Stage:
    """Every network, mesh and seed is replayed on its calibration paths first. Saves each layer's fixed-interval K."""
    def fn(ctx: Context):
        statuses: Dict[str, str] = {}
        fixed: Dict[str, int] = {}
        report: Dict[str, Any] = {}
        tol_frames = int(ctx.p["frames"])
        for net in ctx.p["networks"]:
            for m in ctx.out["net_meshes"][net]:
                for seed in ctx.p["seeds"][net]:
                    env = _envelope(ctx, net, m, seed, "hyst")
                    skips: List[float] = []
                    constant = True
                    first = None
                    for speed in CFG["paths"]["speeds"]:
                        answers = _ref_npz(ctx, net, m, seed, "train", speed)
                        if first is None:
                            first = answers.flat[0]
                        constant = constant and bool(np.all(answers == first))
                        poses = _paths_npz(ctx, net, m, seed, "train", speed)
                        for path_poses in poses:
                            rec, _ = Q.replay(path_poses, env)
                            skips.append(Q.skip_rate(rec))
                    k = _key(net, m, seed)
                    statuses[k] = Q.guard_decision(skips, constant, float(CFG["guard"]["skip_min"]),
                                                   float(CFG["guard"]["skip_max"]))
                    mean_skip = float(np.mean(skips))
                    fixed[k] = Q.fixed_k_from_skip(mean_skip, tol_frames)
                    report[k] = {"status": statuses[k], "mean_skip_rate": mean_skip, "constant_answers": constant,
                                 "fixed_k": fixed[k]}
        out = ctx.stage_dir / "guard_report.json"
        out.write_text(json.dumps(report, indent=1), encoding="utf-8")
        bad = {k: v for k, v in statuses.items() if v not in Q.GUARD_OK_STATUSES}
        if bad:
            raise Incomplete("degenerate envelopes, timing not run: " + "; ".join(f"{k} {v}" for k, v in bad.items()))
        return {"guard_status": statuses, "fixed_k": fixed, "guard_report": _rel(ctx, out)}
    return Stage("guard", guarded(fn), "the replayed skip rate on the calibration paths (constant answers reported), every layer")


def timing_stage() -> Stage:
    """Per network, mesh and seed at the gate speed: the tool times the arms; the flags must equal the replay; fidelity is
    computed here from the reference answers."""
    def fn(ctx: Context):
        out_dir = ctx.stage_dir
        t = CFG["timing"]
        drift_k = int(CFG["drift"]["k_frames"])
        rows_all: List[Dict[str, Any]] = []
        phases_all: List[Dict[str, Any]] = []
        threads_by_net: Dict[str, int] = {}
        thread_log: Dict[str, Dict[str, float]] = {}
        for net in ctx.p["networks"]:
            tol = float(NETS[net]["tolerance"])
            for m in ctx.out["net_meshes"][net]:
                for seed in ctx.p["seeds"][net]:
                    k = _key(net, m, seed)
                    fe = ctx.out["feat_files"][_key(net, m, seed, "held", GATE_SPEED)]
                    stem = out_dir / net / m / f"tool_{seed}"
                    hyst_txt = (ctx.root / ctx.out["envelope_txt"][_key(net, m, seed, "hyst")]).as_posix()
                    iso_txt = (ctx.root / ctx.out["envelope_txt"][_key(net, m, seed, "iso")]).as_posix()
                    fixed_k = int(ctx.out["fixed_k"][k])
                    base = [TOOL, "--onnx", fe["model"], "--input-name", fe["input"], "--output-name", fe["output"],
                            "--poses", ctx.root / fe["poses"], "--features", ctx.root / fe["features"],
                            "--paths", int(ctx.p["paths_per_mesh"]), "--frames", int(ctx.p["frames"]),
                            "--rows", fe["rows"], "--in-dim", fe["in_dim"], "--out-dim", fe["out_dim"],
                            "--decode", fe["decode"], "--order-seed", int(t["order_seed"]), "--note", str(t["note"])]
                    if fe.get("tree"):
                        base += ["--tree", ctx.root / fe["tree"]]
                    if net not in threads_by_net:
                        # The tool's ONNX Runtime thread count, picked by measurement on the network's first mesh and seed
                        # (every-frame arm only, a short run); it then serves every arm of every mesh and seed (A/A too).
                        measured: Dict[int, float] = {}
                        for th in t["thread_candidates"]:
                            pick = stem.parent / f"{stem.name}_threads{int(th)}"
                            fc.run([str(a) for a in base + ["--threads", int(th), "--warmup", int(t["warmup"]),
                                                            "--repeats", int(t["thread_pick_repeats"]), "--inner", 1,
                                                            "--arm", "every_frame=every", "--out", pick]],
                                   log=pick.with_suffix(".log"))
                            ph = [r for r in _read_tool_csv(pick.parent / (pick.name + "_phases.csv"))
                                  if r["arm"] == "every_frame"]
                            if not ph:
                                raise fc.StepFailed(f"{k}: thread pick {th} wrote no every_frame phase row")
                            measured[int(th)] = float(ph[0]["run_ns"]) + float(ph[0]["decode_ns"])
                        threads_by_net[net] = Q.pick_threads(measured)
                        thread_log[net] = {str(a): b for a, b in measured.items()}
                        print(f"  {net}: tool threads {threads_by_net[net]} (every-frame run + decode ns: {measured})")
                    args = base + ["--threads", threads_by_net[net],
                            "--arm", "every_frame=every", "--arm", "every_frame_b=every_b",
                            "--arm", f"hysteresis=envelope:{hyst_txt}", "--arm", f"hysteresis_iso=envelope:{iso_txt}",
                            "--arm", f"fixed_interval=fixed:{fixed_k}", "--arm", f"drift_budget=drift:{hyst_txt}:{drift_k}",
                            "--warmup", int(t["warmup"]), "--repeats", int(t["repeats"]), "--inner", int(t["inner"]),
                            "--out", stem]
                    fc.run([str(a) for a in args], log=stem.with_suffix(".log"))
                    frames = _read_tool_csv(stem.parent / (stem.name + "_frames.csv"))
                    phases = _read_tool_csv(stem.parent / (stem.name + "_phases.csv"))
                    for ph in phases:
                        phases_all.append({"network": net, "mesh": m, "seed": seed, **ph})

                    env_h = _envelope(ctx, net, m, seed, "hyst")
                    env_i = _envelope(ctx, net, m, seed, "iso")
                    poses = _paths_npz(ctx, net, m, seed, "held", GATE_SPEED)
                    answers = _ref_npz(ctx, net, m, seed, "held", GATE_SPEED)
                    every_reason = np.full(poses.shape[1], Q.REASON_EVERY, np.int64)
                    expected = {
                        Q.ARM_EVERY: lambda p: (np.ones(poses.shape[1], bool), np.arange(poses.shape[1]), every_reason),
                        Q.ARM_EVERY_B: lambda p: (np.ones(poses.shape[1], bool), np.arange(poses.shape[1]), every_reason),
                        Q.ARM_HYST: lambda p: Q.replay_reasons(p, env_h),
                        Q.ARM_ISO: lambda p: Q.replay_reasons(p, env_i),
                        Q.ARM_FIXED: lambda p: Q.replay_reasons(p, fixed_k=fixed_k),
                        Q.ARM_DRIFT: lambda p: Q.replay_reasons(p, env_h, drift_k=drift_k),
                    }
                    # The tool's served answer hash per frame against the reference answer the frame served (its anchor's):
                    # a check of the native decode (and walk), counted and reported, not a gate.
                    ref_hash = np.stack([Q.fnv1a64_rows(answers[p]) for p in range(poses.shape[0])])
                    by_arm: Dict[str, Dict[tuple, Dict[str, str]]] = defaultdict(dict)
                    for r in frames:
                        by_arm[r["arm"]][(int(r["path"]), int(r["frame"]))] = r
                    for arm, fn_expected in expected.items():
                        cells = by_arm.get(arm)
                        if cells is None or len(cells) != poses.shape[0] * poses.shape[1]:
                            raise fc.StepFailed(f"{k}: the tool's frames for arm {arm} are incomplete")
                        for p in range(poses.shape[0]):
                            rec_want, anc_want, why_want = fn_expected(poses[p])
                            anc_got = np.array([int(cells[(p, f)]["anchor"]) for f in range(poses.shape[1])])
                            rec_got = np.array([int(cells[(p, f)]["recompute"]) for f in range(poses.shape[1])], bool)
                            why_got = np.array([int(cells[(p, f)]["reason"]) for f in range(poses.shape[1])], np.int64)
                            if not (np.array_equal(rec_got, rec_want) and np.array_equal(anc_got, anc_want)):
                                raise fc.StepFailed(f"{k} {arm} path {p}: the tool's recompute flags differ from the replay")
                            if not np.array_equal(why_got, why_want):
                                raise fc.StepFailed(f"{k} {arm} path {p}: the tool's recompute reasons differ from the replay")
                            ok, mism = Q.frame_fidelity(answers[p], anc_got, tol)
                            for f in range(poses.shape[1]):
                                r = cells[(p, f)]
                                hash_ok = int(int(r["out_hash"], 16) == int(ref_hash[p, anc_got[f]]))
                                rows_all.append({"network": net, "mesh": m, "seed": seed, "speed": GATE_SPEED, "path": p,
                                                 "frame": f, "arm": arm, "recompute": int(rec_got[f]),
                                                 "anchor": int(anc_got[f]), "check_ns": float(r["check_ns"]),
                                                 "infer_ns": float(r["infer_ns"]), "frame_ok": int(ok[f]),
                                                 "mismatch": float(mism[f]), "feat_ns": float(r["feat_ns"]),
                                                 "walk_ns": float(r["walk_ns"]), "reason": int(why_got[f]),
                                                 "hash_ok": hash_ok})
                    print(f"  timed {k}: {len(frames)} frame rows")
        frames_csv = Q.write_frames(out_dir / "frames.csv", rows_all)
        phase_path = out_dir / "phases.csv"
        if phases_all:
            with phase_path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(phases_all[0].keys()))
                w.writeheader()
                w.writerows(phases_all)
        pick_path = out_dir / "thread_pick.json"
        pick_path.write_text(json.dumps({"picked": threads_by_net, "every_run_decode_ns_sum": thread_log}, indent=1),
                             encoding="utf-8")
        return {"frames_csv": _rel(ctx, frames_csv), "phases_csv": _rel(ctx, phase_path), "tool_threads": threads_by_net,
                "thread_pick": _rel(ctx, pick_path)}
    return Stage("timing", guarded(fn), "per network, mesh and seed at the gate speed: the C++ tool's arms, checked against the replay")


def score_stage() -> Stage:
    """Per network: the joint path bootstrap of the pooled ratio (worst seed per mesh, median over meshes), fidelity, the
    pooled A/A control, the fixed-interval comparison and the stale streak. One gate row per network."""
    def fn(ctx: Context):
        rows = Q.read_frames(ctx.root / ctx.out["frames_csv"])
        out_rows: List[Dict[str, Any]] = []
        for net in ctx.p["networks"]:
            rnet = [r for r in rows if r["network"] == net and r["speed"] == GATE_SPEED]
            if not rnet:
                raise Incomplete(f"no timing rows for {net}")
            meshes = list(ctx.out["net_meshes"][net])
            seeds = [str(s) for s in ctx.p["seeds"][net]]
            paths = sorted({int(r["path"]) for r in rnet})
            idx = Q.split_bootstrap_indices(len(paths), int(CFG["bootstrap"]["resamples"]), int(CFG["bootstrap"]["seed"]))
            # every mesh x seed x path combination of every arm must be present (arm_tensor raises MissingCombination)
            try:
                den = Q.arm_tensor(rnet, Q.ARM_EVERY, meshes, seeds, paths)
                num_h = Q.arm_tensor(rnet, Q.ARM_HYST, meshes, seeds, paths)
                num_f = Q.arm_tensor(rnet, Q.ARM_FIXED, meshes, seeds, paths)
                num_b = Q.arm_tensor(rnet, Q.ARM_EVERY_B, meshes, seeds, paths)
            except Q.MissingCombination as exc:
                raise Incomplete(f"{net}: {exc}") from exc
            point, lo, hi = Q.joint_ratio_ci(num_h, den, idx)
            fixed_point = Q.joint_ratio_ci(num_f, den, idx)[0]
            aa = Q.aa_control(num_b, den, idx)

            def shares(arm: str, field: str) -> List[float]:
                acc: Dict[tuple, List[float]] = defaultdict(list)
                for r in rnet:
                    if r["arm"] == arm:
                        acc[(r["mesh"], r["seed"])].append(float(r[field]))
                return [float(np.mean(v)) for v in acc.values()]

            fid_h = shares(Q.ARM_HYST, "frame_ok")
            fid_f = shares(Q.ARM_FIXED, "frame_ok")
            rec_h = shares(Q.ARM_HYST, "recompute")
            streak = 0
            per_path: Dict[tuple, List[int]] = defaultdict(list)
            for r in sorted((r for r in rnet if r["arm"] == Q.ARM_HYST), key=lambda r: (r["mesh"], r["seed"], int(r["path"]), int(r["frame"]))):
                per_path[(r["mesh"], r["seed"], r["path"])].append(int(r["recompute"]))
            for flags in per_path.values():
                streak = max(streak, Q.longest_run(~np.asarray(flags, bool)))
            guard = {k: v for k, v in ctx.out["guard_status"].items() if k.startswith(net + "|")}
            row = Q.network_row(net, time_ratio=point, time_ci_upper=hi, fidelity_frac=min(fid_h),
                                fixed_time_ratio=fixed_point, fixed_fidelity_frac=min(fid_f), aa_ok=aa["ok"],
                                guard_status=guard, skip_rate_mean=1.0 - float(np.mean(rec_h)),
                                stale_streak_max=int(streak), meshes=len(meshes), seeds=len(seeds))
            # Reported beside the gate (never gated): lookup + miss inference (+ walk) per frame, the fallback shares
            # (why each frame recomputed) and the native hash check.
            cost = {arm: Q.cost_breakdown(rnet, arm) for arm in Q.REUSE_ARMS}
            fallback = {arm: Q.reason_shares([int(r["reason"]) for r in rnet if r["arm"] == arm]) for arm in Q.REUSE_ARMS}
            hash_share = float(np.mean([int(r["hash_ok"]) for r in rnet]))
            row.update({"time_ci_lower": lo, "aa": aa, "paths": len(paths), "cost": cost, "fallback_shares": fallback,
                        "hash_match_share": hash_share})
            out_rows.append(row)
        report = ctx.stage_dir / "scores.json"
        report.write_text(json.dumps(out_rows, indent=1), encoding="utf-8")
        return {"score_rows": out_rows, "scores": _rel(ctx, report)}
    return Stage("score", guarded(fn), "per network: joint pooled ratio CI, fidelity, pooled A/A, fixed-interval, streak")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        rows = ctx.out["score_rows"]
        not_aa = [r["unit"] for r in rows if not r["aa_ok"]]
        if not_aa:
            raise Incomplete(f"A/A control failed for {not_aa}: the timing is not precise enough to read a ratio")
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = [r["unit"] for r in rows if r["unearned"]]
        constant = [r["unit"] for r in rows if r["constant_answers"]]
        lines = ["# Idea 127 - onion inference hysteresis: gate summary", "",
                 f"Mode: {ctx.mode}. Gate ({Q.QUANTIFIER_PHRASE}): PROPOSED [ambigious] [need revision].", "",
                 "| network | time ratio (joint, median over meshes) | CI upper | fidelity (min) | skip rate | longest stale run | "
                 "fixed-interval ratio | unearned |", "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {r['time_ratio_median']:.3f} | {r['time_ci_upper']:.3f} | "
                         f"{r['fidelity_frac']:.4f} | {r['skip_rate_mean']:.3f} | {r['stale_streak_max']} | "
                         f"{r['fixed_time_ratio']:.3f} | {'yes' if r['unearned'] else 'no'} |")
        lines += ["", "## Lookup + miss inference per frame (reported beside the gate, never gated)", "",
                  f"Tool ONNX Runtime threads (measured pick): {ctx.out.get('tool_threads', {})}; reference: "
                  f"{BUILD_THREADS} threads, batched. The gated number is lookup + miss inference (run + decode); the walk "
                  "of idea 100 and the feature copy are timed apart and added in the last ratio.", "",
                  "| network | arm | lookup ns / frame | miss inference ns / frame | walk ns / frame | gated ns / frame | "
                  "every-frame ns | gated ratio | with walk + copy ratio | reuse share | native hash match |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for r in rows:
            for arm, c in r.get("cost", {}).items():
                lines.append(f"| {r['unit']} | {arm} | {c['lookup_ns_per_frame']:.1f} | {c['miss_inference_ns_per_frame']:.1f} | "
                             f"{c['miss_walk_ns_per_frame']:.1f} | {c['gated_ns_per_frame']:.1f} | "
                             f"{c['every_gated_ns_per_frame']:.1f} | {c['gated_ratio']:.4f} | {c['with_walk_ratio']:.4f} | "
                             f"{c['reuse_share']:.3f} | {r.get('hash_match_share', float('nan')):.4f} |")
        lines += ["", "Fallback shares (why each frame ran the network; reuse = the cached answer was served):", ""]
        for r in rows:
            for arm, sh in r.get("fallback_shares", {}).items():
                lines.append(f"- {r['unit']} {arm}: " + ", ".join(f"{name} {v:.3f}" for name, v in sh.items() if v > 0))
        lines += ["", f"Verdict: {result.verdict} ({result.passed}/{result.total}). {result.detail}", "",
                  "## Failure breakdown", ""]
        lines += [f"- {u} fails the gate" for u in result.failing_units] or ["- none"]
        if constant:
            lines += ["", f"Constant reference answers (100 % reuse is correct; marked unearned): {constant}"]
        lines += ["", "## What this does not say", "",
                  "- The reference is the network's own every-frame answer, not the true optimum.",
                  "- Synthetic orbit paths; abrupt real camera motion lowers the skip rate.",
                  "- The tree walk of idea 100 is outside the gated number; it is timed apart and reported above.",
                  "- The frame-time effect depends on the downstream work after a recompute: reported only.",
                  "- The gate is PROPOSED and [ambigious] [need revision]; the owner confirms it before any run.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        note = f"unearned: {unearned}" if unearned else ""
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md (with the failure breakdown) and the PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256=_pinned_digests()),
    full=dict(networks=list(Q.NETWORKS), seeds={n: list(NETS[n]["seeds"]) for n in Q.NETWORKS},
              paths_per_mesh=int(CFG["paths"]["paths_per_mesh"]), frames=int(CFG["paths"]["frames"]),
              expected_units=int(CFG["full_expected_units"])),
    # Quick: one network, one seed, two paths of 60 frames on two meshes. It proves the wiring and is never a verdict.
    quick=dict(networks=list(CFG["quick"]["networks"]), seeds=dict(CFG["quick"]["seeds"]),
               paths_per_mesh=int(CFG["quick"]["paths_per_mesh"]), frames=int(CFG["quick"]["frames"]),
               expected_units=int(CFG["quick"]["expected_units"])),
)

STAGES = [source_stage(), tool_stage(), paths_stage(), reference_stage(), calibrate_stage(), guard_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
