"""
Idea 119 - learned reflection probe choice per region from the camera position. Per size tier, on idea 96's 9 merged meshes,
the GPU time per view of the frame drawn with the learned probe choice (one probe sample per fragment) against the frame of the
nearest-containing-probe blend baseline (two samples where two influence volumes overlap, else one), timed by idea 119's tool
(build-variants/x119). Plan: .ignore/implementation/plan_reflection_probe_choice.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: CSV reader, header and renderer
checks, disk check), idea 92's write_rows (F92), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI
constants (BAR), idea 95's configs (CFG95: the image size and the tier geometry). Idea 100's node_core is loaded by path for
its camera_features (the 5 network inputs, plan 3.5); nothing else of it is used.

    source      the pins (idea 96's code, config, state.json and inputs) and idea 96's recorded inputs and check
    tool        idea 119's tool at its pin, then --self-check
    probes      per mesh: the synthetic probe layout and atlas (split_*, fixed seed), the baseline choices, the view rows
    labels      per mesh: the tool's labels mode on the training poses; the label is the argmin of the measured errors
    train       per mesh and seed: the MLP on (camera position -> label), ONNX export (torch, CPU)
    choices     per mesh and seed: the learned choice of each held-out view (onnxruntime, offline)
    draw        per mesh: the tool's draw mode, arms baseline, baseline_b (A/A) and learned_seedS, checked
    score       per tier: the pooled A/A control and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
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

import reflection_probe_core as Q  # noqa: E402  (this idea's gate, choices and CSV files)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "reflection_probe_choice.json").read_text(encoding="utf-8"))

POSE_COLUMNS = ("eye_x", "eye_y", "eye_z", "target_x", "target_y", "target_z")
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
N100 = _load("idea100_node_core", "playground/100_occlusion_node_pruning/scripts/node_core.py")

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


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


def load_poses(path: Any) -> np.ndarray:
    """(N, 6) float64: eye and target of each pose, read from the pose file (the tool's layout, plan 3.6).
    TODO(main session): confirm idea 96's pose file has this layout; otherwise write the converter here."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = tuple(next(reader, ()))
        if header != POSE_COLUMNS:
            raise fc.StepFailed(f"{path}: header {header}, expected {POSE_COLUMNS}")
        rows = [[float(x) for x in r] for r in reader if r]
    if not rows:
        raise fc.StepFailed(f"{path}: no poses")
    return np.asarray(rows, np.float64)


def _unit_radius(info: Dict[str, Any]) -> float:
    if "unit_radius" not in info:
        raise Incomplete("idea 96's inputs carry no unit_radius; TODO(main session): name the key the probe layout scales by")
    return float(info["unit_radius"])


def _train_rows(info: Dict[str, Any]) -> List[int]:
    if "train_rows" not in info:
        raise Incomplete("idea 96's inputs carry no train_rows; TODO(main session): name the training split's pose rows "
                         "(idea 100's label rows)")
    return [int(r) for r in info["train_rows"]]


def tool_args(info: Dict[str, Any], mode: str, folder: Path, extra: List[str]) -> List[str]:
    """The tool's command line for one mesh (plan 3.6). The mesh arguments come from idea 96's inputs as idea 97 passes them."""
    return [str(TOOL), *info["mesh_args"], "--mode", mode,
            "--poses", str(info["poses"]), "--view-rows", str(folder / ("view_rows.txt" if mode == "draw" else "train_rows.txt")),
            "--atlas", str(folder / "probes_atlas.bin"), "--probes", str(int(CFG["probes"])),
            "--atlas-size", str(int(CFG["atlas_size"])), "--width", str(int(CFG95["width"])),
            "--height", str(int(CFG95["height"])), "--fovy", str(info["fovy"]), "--out", str(folder / ("train" if mode == "labels" else "draw")), *extra]


# -- stages -----------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json
    and inputs, and the files of idea 100 the features come from), then idea 96's inputs and check taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run["input_pins"], **F96.CFG["pins"],
                f"{run96['root']}/state.json": run96["state_sha256"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check, read, not re-run")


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
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 119's tool at its pin, then its --self-check")


def probes_stage() -> Stage:
    """Per mesh: the synthetic probe layout and atlas (split_*, fixed seed), the baseline choices of the held-out views and
    of the training poses, and the row files the tool reads (plan 3.2, 3.3)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            unit = _unit_radius(info)
            positions, radii = Q.split_probes(info["rig_centre"], unit, int(CFG["probes"]), int(CFG["seed_probes"]))
            atlas = Q.split_probe_atlas(int(CFG["probes"]), int(CFG["atlas_size"]), int(CFG["seed_probes"]))
            atlas.tofile(folder / "probes_atlas.bin")
            poses = load_poses(info["poses"])
            held_rows = [int(r) for r in info["cap_far_rows"]]
            train_rows = _train_rows(info)
            held_eyes, train_eyes = poses[held_rows, :3], poses[train_rows, :3]
            baseline_held = Q.baseline_choice(held_eyes, positions, radii)
            baseline_train = Q.baseline_choice(train_eyes, positions, radii)
            Q.write_choice(folder / "choice_baseline_heldout.csv", baseline_held)
            Q.write_choice(folder / "choice_reference_train.csv", baseline_train)
            F92.write_rows(folder / "view_rows.txt", held_rows)
            F92.write_rows(folder / "train_rows.txt", train_rows)
            (folder / "probes.json").write_text(json.dumps({"positions": positions.tolist(), "radii": radii.tolist(),
                                                            "unit_radius": unit}, indent=1), encoding="utf-8")
            out[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "unit_radius": unit,
                         "blend_share_heldout": float(np.mean(baseline_held["samples"] == 2))}
            print(f"  {mesh}: {len(held_rows)} held-out views, {len(train_rows)} training poses, "
                  f"{100.0 * out[mesh]['blend_share_heldout']:.1f} % of held-out views blend two probes")
        return {"probes": out}
    return Stage("probes", guarded(fn), "the synthetic probe layout and atlas, the baseline choices and the row files")


def labels_stage() -> Stage:
    """Per mesh: the tool's labels mode on the training poses. The label of a pose is the argmin of its measured per-probe
    errors against the baseline frame (plan 3.4); nothing is computed from a rule here."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            views = len(_train_rows(info))
            args = tool_args(info, "labels", folder, ["--reference", f"baseline=choice:{folder / 'choice_reference_train.csv'}"])
            proc = fc.run(args, log=folder / "labels.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            errors_path = folder / "train_labels.csv"
            if not errors_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {errors_path.name} (exit {proc.returncode})")
            errors = Q.read_label_errors(errors_path, views, int(CFG["probes"]))
            labels = Q.label_from_errors(errors)
            (folder / "train_labels.json").write_text(json.dumps(labels.tolist()), encoding="utf-8")
            out[mesh] = {"labels": (folder / "train_labels.json").relative_to(ctx.root).as_posix(),
                         "distinct_labels": int(np.unique(labels).size)}
            print(f"  {mesh}: {views} poses labelled, {out[mesh]['distinct_labels']} of {int(CFG['probes'])} probes "
                  f"are a best probe somewhere")
        return {"labels": out}
    return Stage("labels", guarded(fn), "the tool's labels mode on the training poses; the argmin of the measured errors")


def train_probe_mlp(torch: Any, features: np.ndarray, labels: np.ndarray, classes: int, seed: int, cfg: Dict[str, Any],
                    onnx_path: Path) -> Dict[str, float]:
    """One seed of plan 3.5: MLP 5 -> hidden -> hidden -> classes, cross-entropy, Adam, early stop on the last tenth of the
    poses (the held-out part, taken in order), ONNX export with input "camera" and output "probe_logits". Returns the
    held-out loss and accuracy (reported). Random draws are allowed here only because the function name starts with train."""
    x = torch.tensor(features, dtype=torch.float32)
    y = torch.tensor(labels, dtype=torch.long)
    n = int(x.shape[0])
    n_hold = max(1, int(round(n * float(cfg["held_out_fraction"]))))
    if n - n_hold < 1:
        raise fc.StepFailed(f"{n} training poses are too few for a held-out tenth")
    x_tr, y_tr, x_ho, y_ho = x[:-n_hold], y[:-n_hold], x[-n_hold:], y[-n_hold:]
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
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            eyes = load_poses(info["poses"])[_train_rows(info), :3]
            features = N100.camera_features(eyes, info["rig_centre"], _unit_radius(info))
            labels = np.asarray(json.loads((ctx.root / ctx.out["labels"][mesh]["labels"]).read_text(
                encoding="utf-8")), np.int64)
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
    """Per mesh and seed: the learned choice of each held-out view, by onnxruntime, written as the draw's choice CSV. The
    agreement with the baseline is reported, never gated."""
    def fn(ctx: Context):
        try:
            import onnxruntime as ort  # noqa: WPS433
        except ImportError as exc:
            raise Incomplete(f"onnxruntime is missing ({exc}); the learned choices are not made, which is INCOMPLETE")
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            eyes = load_poses(info["poses"])[[int(r) for r in info["cap_far_rows"]], :3]
            features = N100.camera_features(eyes, info["rig_centre"], _unit_radius(info))
            baseline = Q.read_choice(folder / "choice_baseline_heldout.csv")
            out[mesh] = {}
            for seed in ctx.p["seeds"]:
                model_path = ctx.root / ctx.out["train"][mesh][str(int(seed))]["onnx"]
                session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
                logits = session.run(["probe_logits"], {"camera": features})[0]
                choice = Q.learned_choice(logits)
                path = Q.write_choice(folder / f"choice_learned_seed{int(seed)}.csv", choice)
                out[mesh][str(int(seed))] = {"choice": path.relative_to(ctx.root).as_posix(),
                                             "agreement": Q.agreement(baseline, choice)}
        return {"choices": out}
    return Stage("choices", guarded(fn), "the learned choice per held-out view (onnxruntime, offline), one CSV per seed")


def draw_stage() -> Stage:
    """Per mesh: the tool's draw mode with arms baseline, baseline_b (A/A) and learned_seedS, header and rows checked."""
    def fn(ctx: Context):
        picked: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.root / ctx.out["probes"][mesh]["dir"]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            base = f"choice:{folder / 'choice_baseline_heldout.csv'}"
            arms = ["--arm", f"baseline={base}", "--arm", f"baseline_b={base}"]
            for s in ctx.p["seeds"]:
                arms += ["--arm", f"learned_seed{int(s)}=choice:{folder / f'choice_learned_seed{int(s)}.csv'}"]
            extra = [*arms, "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                     "--draws", str(int(CFG["draws"])), "--order-seed", str(int(CFG["order_seed"]))]
            if CFG["allow_battery"]:
                extra.append("--allow-battery")
            proc = fc.run(tool_args(info, "draw", folder, extra), log=folder / "draw.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            path = folder / "draw_draw.csv"
            if not path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {path.name} (exit {proc.returncode})")
            header, rows = G.read_draw_csv(path)
            renderer = G.renderer_problem(header, CFG["renderer_required"])
            if renderer:
                raise Incomplete(f"{mesh}: {renderer}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=int(ctx.p["repeats"]), allow_battery=bool(CFG["allow_battery"]))
            if header.get("draws") != str(int(CFG["draws"])):
                problems.append(f"draws {header.get('draws')!r}, expected {CFG['draws']}")
            if problems:
                raise fc.StepFailed(f"{mesh}: draw.csv header: " + "; ".join(problems))
            expected = {(k, a) for k in range(len(info["cap_far_rows"])) for a in Q.arm_names(ctx.p["seeds"])}
            got = {(int(r["view"]), r["arm"]) for r in rows}
            if got != expected:
                raise fc.StepFailed(f"{mesh}: draw rows do not cover every (view, arm) once: {len(got)} of {len(expected)}")
            picked[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "draw": path.relative_to(ctx.root).as_posix(),
                            "header": dict(header)}
            print(f"  {mesh}: {len(rows)} draw rows timed")
        return {"draw": picked}
    return Stage("draw", guarded(fn), "per mesh: the tool's draw mode with the baseline, its A/A twin and each learned arm; "
                                      "header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = Q.arm_names(seeds)
        learned = [f"learned_seed{s}" for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            _, rows = G.read_draw_csv(ctx.root / ctx.out["draw"][mesh]["draw"])
            directions = np.asarray(info["direction_id"], np.int64)
            per_view: Dict[str, np.ndarray] = {}
            for arm in arms:
                vals = np.zeros(len(info["cap_far_rows"]), np.float64)
                for r in rows:
                    if r["arm"] == arm:
                        vals[int(r["view"])] = float(r["gpu_ns_median"])
                per_view[arm] = vals
            sums[mesh] = {arm: Q.direction_sums(per_view[arm], directions, ids) for arm in arms}
            ratios = [float(sums[mesh][a].sum() / sums[mesh]["baseline"].sum()) for a in learned]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "worst_seed_ratio": max(ratios),
                              "agreement": {str(s): ctx.out["choices"][mesh][str(s)]["agreement"] for s in seeds}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["baseline_b"] for m in meshes}, {m: sums[m]["baseline"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(learned, "baseline", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / baseline {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %")
        for mesh in order:
            renderer = G.renderer_problem(ctx.out["draw"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_baseline": u["gate"]["median"],
                         "ci_upper_vs_baseline": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / baseline (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['draws']} draws per timer query, order seed "
                  f"{CFG['order_seed']}.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | worst-seed ratio | probe-choice agreement per seed |", "|---|---|---:|---:|---|"]
        for m, s in per_mesh.items():
            agree = ", ".join(f"{k}: {v:.3f}" for k, v in s["agreement"].items())
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | {agree} |")
        lines += ["", "## What this does not say", "",
                  "- The baseline and the learned frame differ only in the number of probe fetches per fragment; the rest of "
                  "the draw is the same, so the ratio measures that fetch, not a whole frame.",
                  "- Image quality is reported as the labels' errors (the training poses), not on the held-out views; a cheaper "
                  "but wrong probe passes the gate.",
                  "- The probes are synthetic (split_*, fixed seed); captured probes would change the labels.",
                  f"- Quick runs use one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 draws per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["train"]["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["train"]["seeds"][:1]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), probes_stage(), labels_stage(), train_stage(), choices_stage(), draw_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
