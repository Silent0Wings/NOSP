"""
Idea 119 - learned reflection probe choice per region from the camera position. Per size tier, on idea 96's 9 merged meshes, the
image error of the frame drawn with the learned probe choice (one probe sample per fragment) against a ground-truth reflection
rendered from each fragment's own position, on every held-out far cap view, next to the nearest-probe rule's frame (one probe
sample per fragment, the probe nearest the camera) at the same cost. The GPU time of the same frames is reported beside it.
Timed and rendered by idea 119's tool (build-variants/x119). Plan: .ignore/implementation/plan_reflection_probe_choice.md
(REDESIGNED 2026-11-13: owner round 51 item 5, then the coordinator's re-audit).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); nothing of theirs is rebound or edited. Used from them: idea 96's inputs (meshes, held-out far cap views, direction
ids), idea 95's prepare and costs stages (unit radius, cap height, the recorded dataset), idea 87's disk check (G), idea 92's
bootstrap constants (BAR), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 95's mesh source (MS: poses and the
training split) and its size tiers (Z). Idea 100's node_core is loaded by path for camera_features (the 5 network inputs).

    source      the pins and the recorded inputs of idea 96 and idea 95
    tool        idea 119's tool at its pin, then --self-check
    probes      per mesh: the probe layout on the held-out cap cone (split_*), the ground-truth environment file, the probes'
                baked tiles, the choices and the row and pose files; BLOCKED when the blend baseline blends too little
    labels      per mesh: the tool's labels mode on the training poses against the truth; BLOCKED when one probe wins everywhere
    train       per mesh and seed: the MLP on (camera position -> label), ONNX export (torch, CPU)
    choices     per mesh and seed: the learned choice of each held-out view (onnxruntime, offline); BLOCKED when the choice is
                one probe on every view or copies the baseline's nearer probe on every view
    draw        per mesh: the tool's draw mode (timing), arms baseline, baseline_b, learned_seedS, ablation_constant and
                ablation_distance; header and rows checked (the times are reported beside the gate)
    quality     per mesh: the tool's quality mode, each arm's frame against the ground-truth frame of the same view
    score       per tier: the pooled quality gate (learned / nearest-probe rule), its A/A control, and the reported ratios
    summary     the gate (GateSpec, one row per tier), gate_summary.md, and the unearned mark where a rule is at least as good

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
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

import reflection_probe_core as Q  # noqa: E402  (this idea's gate, choices, guards and CSV files)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "reflection_probe_choice.json").read_text(encoding="utf-8"))
PATIENCE = 20  # epochs without a better held-out loss before the training stops (plan 3.5)


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92, G, Z = F96.F95, F96.F93, F96.F92, F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
MS = F95.MS      # idea 95's mesh source (bound by bind() below)
N100 = _load("idea100_node_core", CFG["idea100_node_core"])

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its recorded costs (the dataset and the poses of
    each merged mesh). Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose index per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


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


def _unit_radius(info: Dict[str, Any]) -> float:
    if "unit_radius" not in info:
        raise Incomplete("idea 95's prepare stage records no unit_radius for this mesh")
    return float(info["unit_radius"])


def _cap_min_y(info: Dict[str, Any]) -> float:
    if "cap_min_y" not in info:
        raise Incomplete("idea 95's prepare stage records no cap_min_y for this mesh")
    return float(info["cap_min_y"])


def _train_rows(mesh: str) -> np.ndarray:
    """The training split's pose rows of a merged mesh (idea 79's data.train_rows, through idea 95's mesh source)."""
    rows = np.asarray(MS.load_mesh(mesh).train_rows, np.int64).reshape(-1)
    if rows.size == 0:
        raise Incomplete(f"{mesh}: the training split is empty")
    return rows


def tool_args(info: Dict[str, Any], mode: str, folder: Path, extra: List[str]) -> List[str]:
    """The tool's command line for one mesh (plan 3.6). The mesh arguments come from idea 96's inputs as idea 97 passes them."""
    rows = "train_rows.txt" if mode == "labels" else "view_rows.txt"
    prefix = {"labels": "train", "draw": "draw", "quality": "quality"}[mode]
    rig = ",".join(f"{float(v):.9g}" for v in info["rig_centre"])
    radius = Q.ENV_RADIUS_UNITS * _unit_radius(info)
    return [str(TOOL), *info["mesh_args"], "--mode", mode, "--poses", str(folder / "poses_tool.csv"),
            "--view-rows", str(folder / rows), "--atlas", str(folder / "probes_atlas.bin"), "--env", str(folder / "env.csv"),
            "--rig", rig, "--env-radius", f"{radius:.9g}", "--probes", str(int(CFG["probes"])),
            "--atlas-size", str(int(CFG["atlas_size"])), "--width", str(int(CFG95["width"])),
            "--height", str(int(CFG95["height"])), "--fovy", str(info["fovy"]), "--out", str(folder / prefix), *extra]


def arm_arguments(folder: Path, seeds: List[int]) -> List[str]:
    """The --arm arguments of the draw and quality modes: the baseline, its A/A twin, each learned arm, the two ablations."""
    base = f"choice:{folder / 'choice_baseline_heldout.csv'}"
    out = ["--arm", f"baseline={base}", "--arm", f"baseline_b={base}"]
    for s in seeds:
        out += ["--arm", f"learned_seed{s}=choice:{folder / f'choice_learned_seed{s}.csv'}"]
    for a in Q.ABLATIONS:
        out += ["--arm", f"ablation_{a}=choice:{folder / f'choice_{a}_heldout.csv'}"]
    return out


# -- stages -----------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs and check) and idea 95's (prepare, costs), read: every pinned file
    checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["input_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]], "distances": [float(v) for v in e["distances"]],
                         "mesh_args": [str(a) for a in e["mesh_args"]], "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]), "cap_min_y": float(prep95[m]["cap_min_y"])}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes read")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"]}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded inputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/119_reflection_probe_choice/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/reflection_probe_choice.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([str(TOOL), "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 119's tool at its pin, then its --self-check")


def probes_stage() -> Stage:
    """Per mesh: the probe layout on the held-out cap cone (split_*), the ground-truth environment file, the probes' baked tiles,
    the choices of the held-out views (blend baseline, constant and nearest-probe rules) and of the training poses, the row and
    pose files. BLOCKED when the blend baseline blends on too few held-out views."""
    def fn(ctx: Context):
        bind(ctx)
        out: Dict[str, Any] = {}
        probes = int(CFG["probes"])
        env = Q.split_env(int(CFG["seed_env"]))
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            unit = _unit_radius(info)
            rig = np.asarray(info["rig_centre"], np.float64)
            positions, radii = Q.split_probes(rig, unit, probes, int(CFG["seed_probes"]), _cap_min_y(info))
            Q.write_env(folder / "env.csv", env)
            tiles = Q.split_probe_atlas(positions, rig, Q.ENV_RADIUS_UNITS * unit, int(CFG["atlas_size"]), env)
            tiles.tofile(folder / "probes_atlas.bin")
            poses = Q.read_tool_poses(MS.measured_dir(mesh) / "poses.csv")
            Q.write_tool_poses(folder / "poses_tool.csv", poses)
            held_rows = np.asarray(info["cap_far_rows"], np.int64)
            train_rows = _train_rows(mesh)
            held_eyes, train_eyes = poses[held_rows, :3], poses[train_rows, :3]
            baseline_held = Q.baseline_choice(held_eyes, positions, radii)
            problems = Q.coverage_problems(baseline_held, float(CFG["min_blend_share"]))
            if problems:
                raise Incomplete(f"BLOCKED: degenerate baseline on {mesh}: " + "; ".join(problems))
            Q.write_choice(folder / "choice_baseline_heldout.csv", baseline_held)
            Q.write_choice(folder / "choice_distance_heldout.csv", Q.distance_choice(held_eyes, positions))
            Q.write_choice(folder / "choice_reference_train.csv", Q.baseline_choice(train_eyes, positions, radii))
            write_rows(folder / "view_rows.txt", held_rows)
            write_rows(folder / "train_rows.txt", train_rows)
            (folder / "probes.json").write_text(json.dumps({"positions": positions.tolist(), "radii": radii.tolist(),
                                                            "unit_radius": unit}, indent=1), encoding="utf-8")
            share = float(Q.blend_mask(baseline_held).mean())
            out[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "unit_radius": unit,
                         "blend_share_heldout": share, "train_views": int(train_rows.size),
                         "choice_baseline": (folder / "choice_baseline_heldout.csv").relative_to(ctx.root).as_posix()}
            print(f"  {mesh}: {held_rows.size} held-out views, {train_rows.size} training poses, "
                  f"{100.0 * share:.1f} % of held-out views blend two probes")
        return {"probes": out}
    return Stage("probes", guarded(fn), "the probe layout on the cap cone, the truth environment, the baked tiles, the choices "
                                        "and the row files; BLOCKED when the blend baseline blends on too few held-out views")


def labels_stage() -> Stage:
    """Per mesh: the tool's labels mode on the training poses. Each single-probe frame is compared with the ground-truth frame
    (plan 3.4); the label is the argmin of those errors. BLOCKED when one probe wins on every training pose."""
    def fn(ctx: Context):
        bind(ctx)
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            views = _train_rows(mesh).size
            proc = fc.run(tool_args(info, "labels", folder, []), log=folder / "labels.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            errors_path = folder / "train_labels.csv"
            if not errors_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {errors_path.name} (exit {proc.returncode})")
            errors = Q.read_label_errors(errors_path, views, int(CFG["probes"]))
            label_values = Q.label_from_errors(errors)
            distinct = int(np.unique(label_values).size)
            if distinct < 2:
                raise Incomplete(f"BLOCKED: degenerate labels on {mesh}: one probe is the best on every training pose, so the "
                                 "network has nothing to decide")
            (folder / "train_labels.json").write_text(json.dumps(label_values.tolist()), encoding="utf-8")
            constant = Q.best_constant_probe(errors)
            Q.write_choice(folder / "choice_constant_heldout.csv",
                           Q.constant_choice(len(info["cap_far_rows"]), int(CFG["probes"]), constant))
            labels[mesh] = {"labels": (folder / "train_labels.json").relative_to(ctx.root).as_posix(),
                            "distinct_labels": distinct, "constant_probe": constant}
            print(f"  {mesh}: {views} poses labelled against the truth, {distinct} of {int(CFG['probes'])} probes are a best "
                  f"probe somewhere; the best constant probe on the training labels is {constant}")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "the tool's labels mode on the training poses against the truth; the argmin of the errors")


def train_probe_mlp(torch: Any, features: np.ndarray, labels: np.ndarray, classes: int, seed: int, cfg: Dict[str, Any],
                    onnx_path: Path) -> Dict[str, float]:
    """One seed of plan 3.5: MLP 5 -> hidden -> hidden -> classes, cross-entropy, Adam, early stop on a seeded held-out part of
    the poses (Q.split_holdout), ONNX export with input "camera" and output "probe_logits". Returns the held-out loss and
    accuracy (reported)."""
    x = torch.tensor(features, dtype=torch.float32)
    y = torch.tensor(labels, dtype=torch.long)
    train_idx, hold_idx = Q.split_holdout(int(x.shape[0]), float(cfg["held_out_fraction"]), int(cfg["split_seed"]))
    x_tr, y_tr = x[torch.as_tensor(train_idx)], y[torch.as_tensor(train_idx)]
    x_ho, y_ho = x[torch.as_tensor(hold_idx)], y[torch.as_tensor(hold_idx)]
    hidden = int(cfg["hidden"])
    torch.manual_seed(int(seed))
    net = torch.nn.Sequential(torch.nn.Linear(5, hidden), torch.nn.ReLU(), torch.nn.Linear(hidden, hidden), torch.nn.ReLU(),
                              torch.nn.Linear(hidden, int(classes)))
    opt = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    loss_fn = torch.nn.CrossEntropyLoss()
    best_loss, best_state, stale, epoch = float("inf"), None, 0, -1
    for epoch in range(int(cfg["epochs"])):
        net.train()
        perm = torch.randperm(int(x_tr.shape[0]))
        for i in range(0, int(x_tr.shape[0]), int(cfg["batch"])):
            idx = perm[i:i + int(cfg["batch"])]
            opt.zero_grad()
            loss = loss_fn(net(x_tr[idx]), y_tr[idx])
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            val = float(loss_fn(net(x_ho), y_ho))
        if val < best_loss - 1e-6:
            best_loss, stale = val, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            stale += 1
            if stale >= PATIENCE:
                break
    net.load_state_dict(best_state)
    net.eval()
    torch.onnx.export(net, torch.zeros(1, 5), str(onnx_path), input_names=["camera"], output_names=["probe_logits"],
                      dynamic_axes={"camera": {0: "batch"}, "probe_logits": {0: "batch"}}, opset_version=17)
    with torch.no_grad():
        accuracy = float((net(x_ho).argmax(dim=1) == y_ho).float().mean())
    return {"held_out_loss": best_loss, "held_out_accuracy": accuracy, "epochs_run": epoch + 1}


def train_stage() -> Stage:
    """Per mesh and seed: the network of plan 3.5 on the measured labels. A missing torch is Incomplete, never a random
    fallback (rule 9)."""
    def fn(ctx: Context):
        try:
            import torch  # noqa: WPS433 (imported here so --list and the pure tests run without torch)
        except ImportError as exc:
            raise Incomplete(f"torch is missing ({exc}); the network is not trained, which is INCOMPLETE, not a result")
        bind(ctx)
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            train_rows = _train_rows(mesh)
            poses = Q.read_tool_poses(MS.measured_dir(mesh) / "poses.csv")
            features = N100.camera_features(poses[train_rows, :3], info["rig_centre"], _unit_radius(info))
            labels = np.asarray(json.loads((ctx.root / ctx.out["labels"][mesh]["labels"]).read_text(encoding="utf-8")), np.int64)
            out[mesh] = {}
            for seed in ctx.p["seeds"]:
                onnx_path = folder / f"model_seed{int(seed)}.onnx"
                stats = train_probe_mlp(torch, features, labels, int(CFG["probes"]), int(seed), CFG["train"], onnx_path)
                out[mesh][str(int(seed))] = {"onnx": onnx_path.relative_to(ctx.root).as_posix(), **stats}
                print(f"  {mesh} seed {int(seed)}: held-out accuracy {stats['held_out_accuracy']:.3f} after "
                      f"{stats['epochs_run']} epochs")
        return {"train": out}
    return Stage("train", guarded(fn), "the MLP on the measured labels, 3 seeds, ONNX export (torch on CPU)")


def choices_stage() -> Stage:
    """Per mesh and seed: the learned choice of each held-out view, by onnxruntime, written as the draw's choice CSV. BLOCKED
    when the choice is one probe on every view or copies the baseline's nearer probe on every view (the network decides
    nothing). The agreement with the baseline is reported, never gated."""
    def fn(ctx: Context):
        try:
            import onnxruntime as ort  # noqa: WPS433
        except ImportError as exc:
            raise Incomplete(f"onnxruntime is missing ({exc}); the learned choices are not made, which is INCOMPLETE")
        bind(ctx)
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            poses = Q.read_tool_poses(MS.measured_dir(mesh) / "poses.csv")
            features = N100.camera_features(poses[info["cap_far_rows"], :3], info["rig_centre"], _unit_radius(info))
            baseline = Q.read_choice(folder / "choice_baseline_heldout.csv")
            out[mesh] = {}
            for seed in ctx.p["seeds"]:
                model_path = ctx.root / ctx.out["train"][mesh][str(int(seed))]["onnx"]
                session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
                logits = session.run(["probe_logits"], {"camera": features})[0]
                choice = Q.learned_choice(logits)
                problems = Q.decision_problems(choice, baseline)
                if problems:
                    raise Incomplete(f"BLOCKED: degenerate network output on {mesh} seed {int(seed)}: " + "; ".join(problems))
                path = Q.write_choice(folder / f"choice_learned_seed{int(seed)}.csv", choice)
                # Reported only (audit S2-1): the probes the network picks on the training poses as well; the guard above
                # stays on the held-out views and is never loosened by this figure.
                train_features = N100.camera_features(poses[_train_rows(mesh), :3], info["rig_centre"], _unit_radius(info))
                train_choice = Q.learned_choice(session.run(["probe_logits"], {"camera": train_features})[0])
                out[mesh][str(int(seed))] = {"choice": path.relative_to(ctx.root).as_posix(),
                                             "agreement": Q.agreement(baseline, choice),
                                             "probes_used": int(np.unique(choice["probe0"]).size),
                                             "probes_used_train": int(np.unique(train_choice["probe0"]).size)}
        return {"choices": out}
    return Stage("choices", guarded(fn), "the learned choice per held-out view (onnxruntime, offline), one CSV per seed")


def draw_stage() -> Stage:
    """Per mesh: the tool's draw mode (the GPU times, reported beside the gate) with the baseline, its A/A twin, each learned arm
    and the two ablations; header and rows checked."""
    def fn(ctx: Context):
        bind(ctx)
        picked: Dict[str, Any] = {}
        seeds = [int(s) for s in ctx.p["seeds"]]
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            extra = [*arm_arguments(folder, seeds), "--warmup", str(int(CFG["warmup"])),
                     "--repeats", str(int(ctx.p["repeats"])), "--draws", str(int(CFG["draws"])),
                     "--order-seed", str(int(CFG["order_seed"]))]
            if CFG["allow_battery"]:
                extra.append("--allow-battery")
            proc = fc.run(tool_args(info, "draw", folder, extra), log=folder / "draw.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            path = folder / "draw_draw.csv"
            if not path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {path.name} (exit {proc.returncode})")
            header, rows = Q.read_draw_csv(path)
            renderer = Q.renderer_problem(header, CFG["renderer_required"])
            if renderer:
                raise Incomplete(f"BLOCKED: {mesh}: {renderer}; the GPU must be the RTX 3080")
            problems = Q.draw_header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                              repeats=int(ctx.p["repeats"]), draws=int(CFG["draws"]),
                                              allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: draw.csv header: " + "; ".join(problems))
            try:
                Q.check_draw_rows(rows, range(len(info["cap_far_rows"])), Q.arm_names(seeds))
            except ValueError as exc:
                raise fc.StepFailed(f"{mesh}: draw rows do not cover every (view, arm) once: {exc}") from exc
            picked[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "draw": path.relative_to(ctx.root).as_posix(),
                            "header": dict(header)}
            print(f"  {mesh}: {len(rows)} draw rows timed")
        return {"draw": picked}
    return Stage("draw", guarded(fn), "per mesh: the tool's draw mode with the baseline, its A/A twin, each learned arm and the "
                                      "two ablations; header and rows checked")


def quality_stage() -> Stage:
    """Per mesh: the tool's quality mode. Each arm's frame of every held-out view is compared with the ground-truth frame of
    the same view (mean absolute byte difference). Every arm is one sample per fragment except the blend baseline."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        picked: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            views = len(info["cap_far_rows"])
            proc = fc.run(tool_args(info, "quality", folder, arm_arguments(folder, seeds)), log=folder / "quality.log",
                          ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            path = folder / "quality_quality.csv"
            if not path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {path.name} (exit {proc.returncode})")
            try:
                Q.read_quality_csv(path, views, Q.arm_names(seeds))
            except ValueError as exc:
                raise fc.StepFailed(f"{mesh}: quality rows: {exc}") from exc
            picked[mesh] = {"quality": path.relative_to(ctx.root).as_posix()}
            print(f"  {mesh}: quality of {views} views x {len(Q.arm_names(seeds))} arms")
        return {"quality": picked}
    return Stage("quality", guarded(fn), "per mesh: each arm's image error against the ground-truth frame of each held-out view")


def score_stage() -> Stage:
    """Per tier: the quality gate (learned frame error / nearest-probe frame error, pooled worst seed, joint CI), its pooled A/A
    control (the blend baseline against its own second render), and the reported ratios (quality against the blend baseline and
    the constant rule, the GPU times on the blend views). The unearned check is in summary."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = Q.arm_names(seeds)
        learned = [f"learned_seed{s}" for s in seeds]
        problems: List[str] = []
        qsums: Dict[str, Dict[str, np.ndarray]] = {}
        tsums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            directions = np.asarray(info["direction_id"], np.int64)
            n = len(info["cap_far_rows"])
            errors = Q.read_quality_csv(ctx.root / ctx.out["quality"][mesh]["quality"], n, arms)
            qsums[mesh] = {a: Q.direction_sums(errors[a], directions, ids) for a in arms}
            _, rows = Q.read_draw_csv(ctx.root / ctx.out["draw"][mesh]["draw"])
            mask = Q.blend_mask(Q.read_choice(ctx.root / ctx.out["probes"][mesh]["choice_baseline"]))
            per_view = {a: np.zeros(n, np.float64) for a in arms}
            for r in rows:
                per_view[r["arm"]][int(r["view"])] = float(r["gpu_ns_median"])
            tsums[mesh] = {a: Q.direction_sums(Q.masked_values(per_view[a], mask), directions, ids) for a in arms}
            q_ratio = [float(qsums[mesh][a].sum() / qsums[mesh]["ablation_constant"].sum()) for a in learned]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "blend_share": float(mask.mean()),
                              "worst_seed_quality_ratio": max(q_ratio),
                              "quality_vs_baseline": float(qsums[mesh][learned[0]].sum() / qsums[mesh]["baseline"].sum()),
                              "time_ratio_vs_baseline": max(float(tsums[mesh][a].sum() / tsums[mesh]["baseline"].sum())
                                                            for a in learned),
                              "time_ratio_distance": float(tsums[mesh]["ablation_distance"].sum() / tsums[mesh]["baseline"].sum()),
                              "agreement": {str(s): ctx.out["choices"][mesh][str(s)]["agreement"] for s in seeds}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(sums_by: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums_by[m][a] for a in num_arms] for m in meshes},
                                      {m: sums_by[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: qsums[m]["baseline_b"] for m in meshes}, {m: qsums[m]["baseline"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(qsums, learned, "ablation_constant", meshes)
            vs_distance = pooled(qsums, learned, "ablation_distance", meshes)
            vs_baseline = pooled(qsums, learned, "baseline", meshes)
            timed = pooled(tsums, learned, "baseline", meshes)
            timed_distance = pooled(tsums, ["ablation_distance"], "baseline", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "vs_distance": vs_distance,
                           "vs_baseline": vs_baseline, "timed": timed, "timed_distance": timed_distance}
            ctx.metrics[f"quality_ratio_vs_nearest_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_nearest_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_quality_ratio_{unit}"] = round(float(control["median"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, quality learned / best constant {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), A/A {_f(control['median'])}; time learned / blend {_f(timed['median'])} (reported)")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %")
        for mesh in order:
            renderer = Q.renderer_problem(ctx.out["draw"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the network.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the quality gate against the nearest-probe rule, its A/A control, and the "
                                        "reported ratios")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        unearned: Dict[str, List[str]] = {}
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_nearest": u["gate"]["median"],
                         "ci_upper_vs_nearest": u["gate"]["ci_upper"]})
            # The network earns its PASS only if neither ablation is at least as good: a ratio of learned / rule of 1 or more.
            beats = []
            if np.isfinite(u["gate"]["median"]) and u["gate"]["median"] >= 1.0:
                beats.append("best constant probe")
            if np.isfinite(u["vs_distance"]["median"]) and u["vs_distance"]["median"] >= 1.0:
                beats.append("nearest-to-camera probe")
            if beats:
                unearned[unit] = beats
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        note = DECLARED + ("" if not (result.verdict == "PASS" and unearned) else
                           "; UNEARNED: a rule is at least as good as the network in " +
                           ", ".join(f"{t} ({', '.join(v)})" for t, v in unearned.items()))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).",
                 f"Unearned mark: {'none' if not unearned else 'UNEARNED in ' + ', '.join(unearned)}.", "",
                 "| tier | meshes | quality learned / best constant (pooled, worst seed) | CI lower | CI upper | A/A (determinism) | gate | unearned |",
                 "|---|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | "
                         f"{'UNEARNED' if row['unit'] in unearned else 'no'} |")
        lines += ["", "## Reported beside the gate (never gated)", "",
                  "| tier | learned / nearest-to-camera (quality) | learned / blend baseline (quality) | learned / blend (GPU time) | "
                  "nearest / blend (GPU time) |", "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            lines.append(f"| {unit} | {_f(u['vs_distance']['median'])} | {_f(u['vs_baseline']['median'])} | "
                         f"{_f(u['timed']['median'])} | {_f(u['timed_distance']['median'])} |")
        lines += ["", "CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Quality: mean absolute byte difference against the ground-truth "
                  f"frame, every held-out far view. GPU time: {CFG['draws']} draws per timer query, order seed {CFG['order_seed']}, "
                  "on the views where the blend baseline blends.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | blend share | worst-seed quality ratio | time learned / blend | agreement per seed |",
                  "|---|---|---:|---:|---:|---:|---|"]
        for m, s in per_mesh.items():
            agree = ", ".join(f"{k}: {v:.3f}" for k, v in s["agreement"].items())
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {100.0 * s['blend_share']:.1f} % | "
                         f"{_f(s['worst_seed_quality_ratio'])} | {_f(s['time_ratio_vs_baseline'])} | {agree} |")
        lines += ["", "## What this does not say", "",
                  "- The quality gate compares two one-sample frames of the same cost; the GPU time ratio on the blend views is the "
                  "cost of the blend baseline, reported beside it.",
                  "- The probes are synthetic (split_*), placed on the held-out cap cone; the truth is a synthetic environment on a "
                  "sphere; captured probes and a real environment would change the errors.",
                  "- The A/A control is a determinism check: the blend baseline is rendered twice from the same choice file.",
                  "- There is no render-noise control: the quality figures come from one deterministic render per view and arm, "
                  "so the CI covers the spread over directions, not render-to-render noise.",
                  "- Probes the network uses per seed, held-out / training poses (reported only; the guard reads the held-out "
                  "views): " + "; ".join(f"{m} seed {k}: {c['probes_used']} / {c.get('probes_used_train', '-')}"
                                         for m, seeds_ in ctx.out["choices"].items() for k, c in seeds_.items()) + ".",
                  f"- Quick runs use one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier), with the "
                                         "unearned mark")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(f"{r['idea95_root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 draws per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["train"]["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["train"]["seeds"][:1]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), probes_stage(), labels_stage(), train_stage(), choices_stage(), draw_stage(),
          quality_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
