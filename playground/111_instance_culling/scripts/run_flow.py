"""
Idea 111 - per-instance culling of many copies of one mesh (extends idea 37): the flow. Per size tier, on idea 96's 9 merged
meshes, each with its own instance scene, the per-instance culling network's cull pass (its keep rule, then the sphere test
of the unsure instances) against the usual baseline (a CPU bounding-sphere test of every instance), CPU time only, on idea
89's held-out far cap views (all of idea 96's cap_far_rows, pooled per direction). The network's inference is timed per view
and reported beside the saving; a PASS whose inference exceeds the saving is marked unearned as a saving. Idea 100's network
(node_core features, train_nodes trainer) is loaded by path and trained per mesh and seed on idea 79's training poses; the band
is calibrated on the held-out far tenth of those poses. Idea 93's pooled core gives the joint direction CI and the A/A control.
Plan: .ignore/implementation/plan_instance_culling.md (REDESIGNED 2026-11-13, owner round 51). DRAFT: gate tagged [ambigious]
[need revision]; the owner confirms it before any run.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); idea 100's node_core and train_nodes, and idea 93's pooled_core, are loaded by path too. Nothing of theirs is
rebound or edited; idea 95's mesh source (MS) is bound to idea 95's output root of this mode, as idea 100 does.

    source      the pins (idea 96, idea 95, idea 100, idea 93 code and configs), idea 96's and idea 95's state.json, per mesh
                the rig centre, fovy, cap rows, direction ids, unit radius (read, not re-run); the machine (RTX 3080, nvidia-smi)
    tool        idea 111's tool at its pin, then --self-check
    data        per mesh: the instance scene (split_scene from the mesh's bounds and a per-mesh seed), the timed poses (every
                cap row, with its direction id), the training poses' frustum labels, the constant probs
    train       per mesh and seed: idea 100's train_node_net on the training poses, the band and the distance band on the held
                far tenth of that seed's split, the timed probabilities; per mesh the distance probabilities of the timed views
    timing      per mesh and seed: the tool (learned arm, baseline, its A/A twin, allsend, both ablations), the rows checked,
                the Python reference's counts, the guards, the wrong-drop counts, the per-view inference time
    score       per tier: per direction sums (idea 93's direction_sums), the worst seed per mesh, the joint CI and the A/A control
                (idea 93's pooled_core), the ablations (worst seed), the inference against the saving
    summary     the gate (GateSpec, one row per tier), the marks, gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import statistics
import subprocess
import sys
import time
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

import instance_culling_core as Q  # noqa: E402  (this idea's gate, scene, rules and checks)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "instance_culling.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95 = F96.F95
Z = F96.Z
MS = F95.MS  # idea 95's mesh source (bound by bind() below)
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's camera features
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # idea 100's trainer, held-out split, ONNX inference
P93 = _load("idea93_pooled_core", CFG["idea93_pooled_core"])  # idea 93's per-direction sums, joint CI, A/A control

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
TIERS = ("T100k", "T250k", "T500k")
I_COUNT = int(CFG["instances"])
INFERENCE_REPEATS = 5


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return path.relative_to(ctx.root).as_posix()


def _pin_problems(pins: Dict[str, str]) -> List[str]:
    out: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            out.append(f"{rel} is not pinned")
        elif not path.is_file():
            out.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            out.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return out


def _tier_of(mesh: str) -> str:
    return mesh.split("_")[0]


def _source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its recorded costs (as idea 100 does).
    Run first in every stage that reads a mesh's poses or training split."""
    MS.bind(_source95_root(ctx), ctx.out.get("recorded", {}))


def _read_poses(path: Path) -> np.ndarray:
    """(rows, 3) camera positions of a poses.csv (px, py, pz), indexed by its `index` column (comment lines skipped)."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise fc.StepFailed(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    eye = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    out = np.zeros((int(index.max()) + 1, 3), np.float64)
    out[index] = eye
    return out


def _write_poses(path: Path, eyes: np.ndarray, target: np.ndarray, fovy: float) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["view", "ex", "ey", "ez", "tx", "ty", "tz", "fovy"])
        for v in range(eyes.shape[0]):
            e = eyes[v]
            w.writerow([v, repr(float(e[0])), repr(float(e[1])), repr(float(e[2])), repr(float(target[0])),
                        repr(float(target[1])), repr(float(target[2])), repr(float(fovy))])


def _write_instances(path: Path, scene: Dict[str, np.ndarray]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["x", "y", "z", "scale", "radius"])
        for c, s, r in zip(scene["centres"], scene["scale"], scene["radius"]):
            w.writerow([repr(float(c[0])), repr(float(c[1])), repr(float(c[2])), repr(float(s)), repr(float(r))])


def _read_instances(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    centres = np.asarray([[float(r["x"]), float(r["y"]), float(r["z"])] for r in rows], np.float64)
    radii = np.asarray([float(r["radius"]) for r in rows], np.float64)
    if centres.shape[0] != I_COUNT:
        raise fc.StepFailed(f"{path.name} holds {centres.shape[0]} instances, expected {I_COUNT}")
    return centres, radii


def _read_timed(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(eyes (V, 3), targets (V, 3), fovy (V,)) of the timed poses CSV."""
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    eyes = np.asarray([[float(r["ex"]), float(r["ey"]), float(r["ez"])] for r in rows], np.float64)
    targets = np.asarray([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows], np.float64)
    fovy = np.asarray([float(r["fovy"]) for r in rows], np.float64)
    return eyes, targets, fovy


def _read_tool_csv(path: Path) -> Tuple[Dict[str, str], Dict[str, Dict[str, np.ndarray]], int]:
    """(header keys, arm -> per-view arrays, views) from the tool's CSV. Views are the rows' view ids, which must be 0..V-1."""
    lines = path.read_text(encoding="utf-8").splitlines()
    header = Q.parse_header(lines[0])
    reader = list(csv.DictReader(lines[1:]))
    Q.check_csv(tuple(lines[1].split(",")), reader, instances=I_COUNT)
    views = sorted({int(r["view"]) for r in reader})
    if views != list(range(len(views))):
        raise fc.StepFailed(f"{path.name}: view ids are not 0..V-1")
    n = len(views)
    arms: Dict[str, Dict[str, np.ndarray]] = {}
    for r in reader:
        arm = arms.setdefault(r["arm"], {"drawn": np.zeros(n, np.int64), "tests": np.zeros(n, np.int64),
                                         "median": np.zeros(n), "min": np.zeros(n)})
        v = int(r["view"])
        arm["drawn"][v] = int(r["instances_drawn"])
        arm["tests"][v] = int(r["tests_run"])
        arm["median"][v] = float(r["cull_ns_median"])
        arm["min"][v] = float(r["cull_ns_min"])
    return header, arms, n


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"]}
        problems = _pin_problems(pins)
        if not run["root"]:
            problems.append(f"source_runs.{ctx.mode}.root is empty (idea 96's finished run is not pinned)")
        if problems:
            raise Incomplete("; ".join(problems))
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        shared = [int(v) for v in st96["check"]["outputs"]["direction_ids"]]
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            if len(e["direction_id"]) != len(e["cap_far_rows"]):
                raise fc.StepFailed(f"{m}: cap_far_rows and direction_id differ in length")
            try:
                Q.shared_view_order(e["direction_id"], shared)  # every shared direction has a cap row on this mesh
            except ValueError as exc:
                raise Incomplete(f"BLOCKED: {m}: {exc}") from exc
            meshes[m] = {"tier": e["tier"], "fovy": float(e["fovy"]), "rig_centre": [float(v) for v in e["rig_centre"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"])}
        try:
            machine = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                                     text=True)
            named, code = machine.stdout.strip(), machine.returncode
        except OSError:
            named, code = "", 1
        if code != 0 or CFG["renderer_required"] not in named:
            raise Incomplete(f"BLOCKED: the machine is not the {CFG['renderer_required']} laptop "
                             f"(nvidia-smi says {named or 'nothing'})")
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes, {len(shared)} shared cap directions; machine {named}")
        return {"meshes": meshes, "order": order, "direction_ids": shared,
                "recorded": st95["costs"]["outputs"]["recorded"], "machine": named}
    return Stage("source", guarded(fn), "the pins, idea 96's and idea 95's recorded outputs, the machine")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/111_instance_culling/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/instance_culling.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 111's tool at its pin, then its --self-check")


def data_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        data: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            rig = np.asarray(info["rig_centre"], np.float64)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            # Every held-out far cap row (three shells per direction); the direction of each row is kept for the pooling.
            cap_rows = np.asarray(info["cap_far_rows"], np.int64)
            poses = _read_poses(MS.measured_dir(m) / "poses.csv")
            cap_eyes = poses[cap_rows]
            scene = Q.split_scene(rig, info["unit_radius"], Q.mesh_seed(CFG["instance_seed"], m), I_COUNT,
                                  float(CFG["scene_extent_units"]))
            inst_csv = folder / "instances.csv"
            _write_instances(inst_csv, scene)
            timed_csv = folder / "timed_poses.csv"
            _write_poses(timed_csv, cap_eyes, rig, info["fovy"])
            V = cap_eyes.shape[0]
            const_path = folder / "constant_timed.bin"
            Q.constant_keep(V, I_COUNT).tofile(const_path)
            train_rows = np.asarray(MS.load_mesh(m).train_rows, np.int64).reshape(-1)
            if train_rows.size < 2:
                raise Incomplete(f"BLOCKED: {m} has {train_rows.size} training poses; the trainer needs at least 2")
            labels = Q.frustum_labels(poses[train_rows], np.broadcast_to(rig, (train_rows.size, 3)),
                                      np.full(train_rows.size, float(info["fovy"])), scene["centres"], scene["radius"])
            labels_path = folder / "train_labels.npz"
            np.savez(labels_path, rows=train_rows, labels=labels)
            data[m] = {"dir": _rel(ctx, folder), "instances": _rel(ctx, inst_csv), "timed_poses": _rel(ctx, timed_csv),
                       "constant": _rel(ctx, const_path), "train_labels": _rel(ctx, labels_path), "views": int(V),
                       "directions": [int(d) for d in info["direction_id"]], "train_count": int(train_rows.size),
                       "train_visible_share": float(labels.mean())}
            print(f"  {m}: {V} timed cap rows, {train_rows.size} training poses, visible share {labels.mean():.3f}")
        return {"data": data}
    return Stage("data", guarded(fn), "per mesh: the instance scene, every held-out far cap row, the training labels")


def train_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]),
               "val_fraction": float(CFG["val_fraction"]), "threads": int(CFG["threads"])}
        trained: Dict[str, Any] = {}
        distance: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, d = ctx.out["meshes"][m], ctx.out["data"][m]
            rig = np.asarray(info["rig_centre"], np.float64)
            scene = Q.split_scene(rig, info["unit_radius"], Q.mesh_seed(CFG["instance_seed"], m), I_COUNT,
                                  float(CFG["scene_extent_units"]))
            lab = np.load(ctx.root / d["train_labels"])
            rows, labels = lab["rows"], lab["labels"].astype(bool)
            poses = _read_poses(MS.measured_dir(m) / "poses.csv")
            feats = NODE.camera_features(poses[rows], rig, info["unit_radius"])
            cap_eyes, _tg, _fv = _read_timed(ctx.root / d["timed_poses"])
            cap_feats = NODE.camera_features(cap_eyes, rig, info["unit_radius"])
            shell = np.asarray(MS.load_mesh(m).shell_id)[rows]
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                out = ctx.stage_dir / m / f"seed{int(seed)}"
                res = TN.train_node_net(feats, labels, seed=int(seed), cfg=cfg, out_dir=out)
                # The band on the held tenth of this seed's split, its far-shell poses (as idea 100; all held if none are far).
                _, held = TN.split_holdout(rows.size, int(seed), float(CFG["val_fraction"]))
                far = np.isin(shell[held], np.asarray(CFG95["far_shell_indices"]))
                if far.any():
                    held = held[far]
                probs_held = TN.predict_keep(res["onnx"], feats[held])
                try:
                    tau_lo, tau_hi = Q.choose_band(probs_held, labels[held], float(CFG["budget_visible_lo"]),
                                                   float(CFG["budget_hidden_hi"]))
                    dist_held = Q.distance_keep(poses[rows[held]], scene["centres"])
                    dist_lo, dist_hi = Q.choose_band(dist_held, labels[held], float(CFG["budget_visible_lo"]),
                                                     float(CFG["budget_hidden_hi"]))
                except ValueError as exc:
                    raise Incomplete(f"BLOCKED: {m} seed {seed}: the calibration band is unusable ({exc})") from exc
                probs_timed = TN.predict_keep(res["onnx"], cap_feats).astype(np.float32)
                probs_path = ctx.stage_dir / m / f"keep_timed_seed{int(seed)}.bin"
                probs_timed.tofile(probs_path)
                per_seed[str(seed)] = {"onnx": _rel(ctx, Path(res["onnx"])), "probs": _rel(ctx, probs_path),
                                       "tau_lo": tau_lo, "tau_hi": tau_hi, "dist_lo": dist_lo, "dist_hi": dist_hi,
                                       "held_rows": int(held.size), "first_loss": float(res["first_loss"]),
                                       "final_loss": float(res["final_loss"]), "val_loss": float(res["val_loss"]),
                                       "best_step": int(res["best_step"]), "steps_run": int(res["steps_run"]),
                                       "parameters": int(res["parameters"]), "fit_rows": int(res["fit_rows"]),
                                       "threads": int(res["threads"]), "torch_version": str(res["torch_version"])}
                print(f"  {m} seed {seed}: loss {res['first_loss']:.4f} -> {res['final_loss']:.4f}, best step "
                      f"{res['best_step']} of {res['steps_run']}, band [{tau_lo:.6g}, {tau_hi:.6g}]")
            trained[m] = per_seed
            dist_timed = Q.distance_keep(cap_eyes, scene["centres"]).astype(np.float32)
            dist_path = ctx.stage_dir / m / "distance_timed.bin"
            dist_timed.tofile(dist_path)
            distance[m] = {"probs": _rel(ctx, dist_path)}
        return {"trained": trained, "distance": distance}
    return Stage("train", guarded(fn), "per mesh and seed: idea 100's trainer on the training poses, the bands on the held "
                                       "far tenth of that seed's split, the timed probabilities; per mesh the distance ablation")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        if not ctx.out.get("trained"):
            raise Incomplete("timing needs the train stage's networks (train stage)")
        timing_csv: Dict[str, Dict[str, str]] = {}
        checks: Dict[str, Any] = {}
        for mesh in ctx.p["mesh_names"]:
            d = ctx.out["data"][mesh]
            info = ctx.out["meshes"][mesh]
            rig = np.asarray(info["rig_centre"], np.float64)
            dist = ctx.out["distance"][mesh]
            timing_csv[mesh] = {}
            centres, radii = _read_instances(ctx.root / d["instances"])
            timed_eyes, targets, fovy = _read_timed(ctx.root / d["timed_poses"])
            V = timed_eyes.shape[0]
            planes_all = [Q.pose_planes(timed_eyes[v], targets[v], fovy[v]) for v in range(V)]
            for seed in ctx.p["seeds"]:
                s = str(seed)
                rec = ctx.out["trained"][mesh][s]
                tlo, thi = float(rec["tau_lo"]), float(rec["tau_hi"])
                dlo, dhi = float(rec["dist_lo"]), float(rec["dist_hi"])
                probs_path = ctx.root / rec["probs"]
                prefix = ctx.stage_dir / f"{mesh}_s{seed}"
                args = [TOOL, "--instances", ctx.root / d["instances"], "--poses", ctx.root / d["timed_poses"],
                        "--out", prefix, "--near", f"{CFG['near']:.9g}", "--far", f"{CFG['far']:.9g}",
                        "--aspect", f"{CFG['aspect']:.9g}", "--warmup", str(CFG["warmup"]), "--repeats", str(ctx.p["repeats"]),
                        "--batch", str(CFG["batch"]), "--order-seed", str(CFG["order_seed"]),
                        "--probs", f"net{s}={probs_path}", "--probs", f"constant={ctx.root / d['constant']}",
                        "--probs", f"distance={ctx.root / dist['probs']}",
                        "--arm", "baseline=baseline", "--arm", "baseline_b=baseline",
                        "--arm", f"learned_{s}=learned:net{s}:{tlo:.9g}:{thi:.9g}", "--arm", "allsend=allsend",
                        "--arm", "ablation_constant=learned:constant:0:1",
                        "--arm", f"ablation_distance=learned:distance:{dlo:.9g}:{dhi:.9g}"]
                if CFG["allow_battery"]:
                    args.append("--allow-battery")
                fc.run([str(a) for a in args], log=ctx.stage_dir / f"{mesh}_s{seed}.log")
                csv_path = Path(f"{prefix}_instancing.csv")
                header, arms, n = _read_tool_csv(csv_path)
                if header["ac_power"] != "1" or int(header["instances"]) != I_COUNT or int(header["views"]) != V:
                    raise fc.StepFailed(f"{csv_path.name}: header does not match the run (power, instances, views)")
                probs = np.fromfile(probs_path, np.float32).reshape(V, I_COUNT)
                worst = 0
                visible_total, wrong_total = 0, 0
                for v in range(V):
                    drawn_py, _ = Q.learned_draw(probs[v], planes_all[v], centres, radii, tlo, thi)
                    worst = max(worst, abs(int(drawn_py.sum()) - int(arms[f"learned_{s}"]["drawn"][v])))
                    vis, wrong = Q.wrong_drops(probs[v], planes_all[v], centres, radii, tlo, thi)
                    visible_total += vis
                    wrong_total += wrong
                if worst > max(2, int(0.005 * I_COUNT)):
                    raise fc.StepFailed(f"{mesh} seed {seed}: the tool's learned counts differ from the reference by {worst}")
                reasons = Q.network_guard(probs, tlo, thi, arms[f"learned_{s}"]["drawn"], arms[f"learned_{s}"]["tests"], I_COUNT)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate network output on {mesh} seed {seed}: " + "; ".join(reasons))
                b_reasons = Q.baseline_guard(arms["baseline"]["drawn"], I_COUNT)
                if b_reasons:
                    raise Incomplete(f"BLOCKED: {mesh} seed {seed}: " + "; ".join(b_reasons))
                inference_ns = inference_per_view(ctx, rec, info, rig, timed_eyes)
                timing_csv[mesh][s] = _rel(ctx, csv_path)
                checks[f"{mesh}_s{seed}"] = {
                    "learned_drawn_share": float(arms[f"learned_{s}"]["drawn"].mean()) / I_COUNT,
                    "learned_tests_share": float(arms[f"learned_{s}"]["tests"].mean()) / I_COUNT,
                    "wrong_drop_share": (wrong_total / visible_total) if visible_total else 0.0,
                    "visible_total": visible_total, "inference_ns": inference_ns, "reference_gap": worst, "views": n}
        return {"timing_csv": timing_csv, "timing_check": checks}
    return Stage("timing", guarded(fn), "per mesh and seed: the tool with the learned arm, the baseline and the ablations; "
                                        "the guards, the wrong drops and the per-view inference time")


def inference_per_view(ctx: Context, rec: Dict[str, Any], info: Dict[str, Any], rig: np.ndarray, eyes: np.ndarray) -> float:
    """Sum over the timed views of the median inference time (ns) of one ONNX call per view, as idea 100 times its masks
    (session construction is warmed up first and not timed)."""
    feats = NODE.camera_features(eyes, rig, info["unit_radius"])
    onnx = ctx.root / rec["onnx"]
    TN.predict_keep(onnx, feats[:1])
    total = 0.0
    for v in range(feats.shape[0]):
        reps = []
        for _ in range(INFERENCE_REPEATS):
            t0 = time.perf_counter()
            TN.predict_keep(onnx, feats[v:v + 1])
            reps.append((time.perf_counter() - t0) * 1e9)
        total += statistics.median(reps)
    return float(total)


def score_stage() -> Stage:
    def fn(ctx: Context):
        timing = ctx.out.get("timing_csv")
        if not timing:
            raise Incomplete("score needs the timing stage's CSVs (timing stage)")
        ids = np.unique(np.asarray(ctx.out["direction_ids"], np.int64))
        draws = Q.bootstrap_draws(ids.size, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        level = float(CFG["ci_level"])
        num: Dict[str, List[np.ndarray]] = {}
        den: Dict[str, np.ndarray] = {}
        bb: Dict[str, np.ndarray] = {}
        const: Dict[str, List[np.ndarray]] = {}
        dist: Dict[str, List[np.ndarray]] = {}
        worst_info: Dict[str, Dict[str, float]] = {}
        for mesh, per_seed in timing.items():
            dirs = np.asarray(ctx.out["data"][mesh]["directions"], np.int64)
            num[mesh], const[mesh], dist[mesh] = [], [], []
            best = None
            for s, rel in per_seed.items():
                _h, arms, _n = _read_tool_csv(ctx.root / rel)
                base = P93.direction_sums(arms["baseline"]["median"], dirs, ids)
                learned = P93.direction_sums(arms[f"learned_{s}"]["median"], dirs, ids)
                num[mesh].append(learned)
                const[mesh].append(P93.direction_sums(arms["ablation_constant"]["median"], dirs, ids))
                dist[mesh].append(P93.direction_sums(arms["ablation_distance"]["median"], dirs, ids))
                den[mesh] = base
                bb[mesh] = P93.direction_sums(arms["baseline_b"]["median"], dirs, ids)
                ratio = float(learned.sum() / base.sum())
                gap = float(arms["baseline"]["median"].sum() - arms[f"learned_{s}"]["median"].sum())
                if best is None or ratio > best[0]:
                    best = (ratio, s, gap)
            check = ctx.out["timing_check"]
            worst_info[mesh] = {"seed": best[1], "gap_ns": best[2],
                                "inference_ns": float(check[f"{mesh}_s{best[1]}"]["inference_ns"]),
                                "wrong_drop_share": float(check[f"{mesh}_s{best[1]}"]["wrong_drop_share"])}
        rows: List[Dict[str, Any]] = []
        for tier in TIERS:
            meshes = [m for m in num if _tier_of(m) == tier]
            if len(meshes) < 3:
                raise Incomplete(f"BLOCKED: tier {tier} has {len(meshes)} meshes measured; the gate needs 3")
            tnum = {m: num[m] for m in meshes}
            tden = {m: den[m] for m in meshes}
            out = P93.pooled_median_ci(tnum, tden, draws, level)
            aa = P93.pooled_control({m: bb[m] for m in meshes}, tden, draws, level, float(CFG["aa_ratio_max"]),
                                    float(CFG["aa_half_width_max"]))
            c_out = P93.pooled_median_ci({m: const[m] for m in meshes}, tden, draws, level)
            d_out = P93.pooled_median_ci({m: dist[m] for m in meshes}, tden, draws, level)
            inference = float(np.median([worst_info[m]["inference_ns"] for m in meshes]))
            gap = float(np.median([worst_info[m]["gap_ns"] for m in meshes]))
            rows.append({
                "unit": tier, "median_ratio_vs_baseline": out["median"], "ci_upper_vs_baseline": out["ci_upper"],
                "ci_lower_vs_baseline": out["ci_lower"], "aa_ratio": aa["median"], "aa_half_width": aa["half_width"],
                "aa_ok": not aa["fails"], "meshes": len(meshes),
                "inference_ns": inference, "gap_ns": gap, "unearned_saving": bool(inference > gap),
                "wrong_drop_share": float(np.median([worst_info[m]["wrong_drop_share"] for m in meshes])),
                "ablation_constant_ratio": c_out["median"], "ablation_distance_ratio": d_out["median"],
                # Unearned (owner round 51 item 8): an ablation at least as fast as the learned arm (the gate's worst-seed
                # ratio; both ratios share the baseline denominator), not merely as fast as the baseline.
                "ablation_constant_unearned": bool(c_out["median"] <= out["median"]),
                "ablation_distance_unearned": bool(d_out["median"] <= out["median"]),
            })
        return {"score_rows": rows}
    return Stage("score", guarded(fn), "per tier: pooled ratio and joint CI (idea 93), the A/A control, the ablations, the "
                                        "inference against the saving")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        rows = ctx.out.get("score_rows")
        if not rows:
            raise Incomplete("summary needs the score stage (score stage)")
        bad_aa = [r["unit"] for r in rows if not r["aa_ok"]]
        if bad_aa:
            raise Incomplete(f"BLOCKED: the A/A control failed in {', '.join(bad_aa)} (recorded BLOCKED, never a verdict)")
        for r in rows:
            if not (np.isfinite(r["median_ratio_vs_baseline"]) and np.isfinite(r["ci_upper_vs_baseline"])):
                raise fc.StepFailed(f"{r['unit']}: the pooled statistic is not finite; no verdict is read from it")
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = [r["unit"] for r in rows if r["unearned_saving"]]
        faster = [f"{r['unit']} {('constant' if r['ablation_constant_unearned'] else '')}"
                  f"{' distance' if r['ablation_distance_unearned'] else ''}".rstrip()
                  for r in rows if r["ablation_constant_unearned"] or r["ablation_distance_unearned"]]
        note = DECLARED
        if unearned:
            note += f"; unearned as a saving in {', '.join(unearned)} (inference exceeds the cull-time gap)"
        if faster:
            note += f"; an ablation is at least as fast as the learned arm in {', '.join(faster)} (unearned)"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | CPU cull, learned / baseline (pooled, worst seed) | CI lower | CI upper | A/A | "
                 "A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {r['meshes']} | {_f(r['median_ratio_vs_baseline'])} | {_f(r['ci_lower_vs_baseline'])} | "
                         f"{_f(r['ci_upper_vs_baseline'])} | {_f(r['aa_ratio'])} | {100.0 * r['aa_half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(r) else 'fail'} |")
        lines += ["", "## Marks and reported values (never gated)", "",
                  "| tier | inference ns (per pass over views) | cull-time gap ns (baseline - learned) | saving | constant / "
                  "baseline | distance / baseline | wrong-drop share |", "|---|---:|---:|---|---:|---:|---:|"]
        for r in rows:
            mark = "unearned as a saving" if r["unearned_saving"] else "earned"
            lines.append(f"| {r['unit']} | {r['inference_ns']:.0f} | {r['gap_ns']:.0f} | {mark} | "
                         f"{_f(r['ablation_constant_ratio'])}{' (unearned: at least as fast)' if r['ablation_constant_unearned'] else ''} | "
                         f"{_f(r['ablation_distance_ratio'])}{' (unearned: at least as fast)' if r['ablation_distance_unearned'] else ''} | "
                         f"{_f(r['wrong_drop_share'])} |")
        lines += ["", "Hole share on the image is not measurable by this idea (no image is rendered); the wrong-drop share "
                  "above is the frustum-level stand-in: visible instances the network arm drops.", "",
                  f"CI: 95 % percentile bootstrap, the shared cap directions resampled jointly across the tier's meshes "
                  f"({CFG['bootstrap_resamples']} resamples, seed {CFG['bootstrap_seed']}); per direction the three far shells "
                  "are pooled first (idea 93's direction_sums). CPU cull pass only; the instanced draw is outside the timed region.", ""]
        report = ctx.root / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                          for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 96's 9 merged meshes, all three network seeds, 20 timed rounds, the full training budget.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["network_seeds"]), repeats=int(CFG["repeats"]), max_steps=int(CFG["max_steps"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, a short training. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"]), max_steps=int(CFG["quick_max_steps"])),
)

STAGES = [source_stage(), tool_stage(), data_stage(), train_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
