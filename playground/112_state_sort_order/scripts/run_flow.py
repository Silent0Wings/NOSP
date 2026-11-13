"""
Idea 112 - a material and state sort learned together with the draw order: the state sort (the usual engine key) against a
learned key per group and view, on idea 96's 9 merged meshes, per size tier, timed on the GPU by idea 112's tool
(build-variants/x112, a copy of idea 97's tool with the arms changed). Plan: .ignore/implementation/plan_state_sort_order.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV reader,
header and row checks, series), idea 93's mesh_sums and pooled_core (P), idea 92's write_rows (F92), idea 56's bootstrap
draws (K), idea 73's CI constants (BAR), idea 95's configs/size_tiers.json (the bucket geometry and image size).

    source      the pins (idea 96's code and config, its state.json and input files), read, not re-run
    tool        idea 112's tool at its pin, then --self-check
    labels      per mesh, the tool's --mode depth on the training poses: the closest-hit depth per group (the oracle target)
    train       per mesh and seed (1337, 2024, 7): an MLP on the pair features, regressing the oracle rank (torch, CPU)
    orders      per mesh and seed: ONNX inference per held-out view, the keys written as a float32 (views, G) file
    timing      per mesh: the tool with arms statesort, statesort_b (A/A) and learned_seedS, the header and rows checked
    score       per tier: the pooled A/A control and the pooled worst-seed median with its joint CI (idea 93's pooled_core)
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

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

import state_sort_order_core as Q  # noqa: E402  (this idea's gate, baseline, targets and features)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "state_sort_order.json").read_text(encoding="utf-8"))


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

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded

BASE_ARM = "statesort"
BASE_ARM_B = "statesort_b"  # the A/A control: the state sort timed again on a second upload


def learned_arm(seed: int) -> str:
    return f"learned_seed{int(seed)}"


def arm_names(seeds: List[int]) -> List[str]:
    return [BASE_ARM, BASE_ARM_B, *(learned_arm(s) for s in seeds)]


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


def load_groups(info: Dict[str, Any]) -> Dict[str, np.ndarray]:
    """Idea 79's groups of one mesh: centroids (G, 3), normals (G, 3), triangles (G,).
    TODO(main session): the per-mesh info keys this flow reads are not in idea 96's inputs yet and must be wired from
    idea 96 or idea 95: mesh_index, train_poses, train_cameras (the training poses' camera positions), poses_of_views (the
    held-out views' camera positions), unit_radius, and groups (this function). The file name and columns of groups are
    idea 79's prepare output (playground/79_view_culled_imposter_buckets/cpp/src/nosp_x79_buckets.cpp, prepare mode)."""
    if "groups" not in info:
        raise Incomplete("the groups of idea 79 are not wired yet (TODO(main session) in run_flow.load_groups)")
    return info["groups"]


def write_state(path: Path, shader: np.ndarray, texture: np.ndarray) -> Path:
    """int32 (G, 2), row-major: shader and texture id per group (the tool's --state file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(np.stack([shader, texture], axis=1).astype(np.int32)).tofile(path)
    return path


def write_matrix(path: Path, rows: np.ndarray) -> Path:
    """float32 (V, G), row-major (the tool's learned arm reads it row by row)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(np.asarray(rows, np.float32)).tofile(path)
    return path


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json,
    the merged meshes and poses the tool reads), then idea 96's inputs and check outputs taken as they are."""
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
        missing = [s for s in ("source", "inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"merged": stages["source"]["outputs"]["merged"], "meshes": stages["inputs"]["outputs"]["meshes"],
               "order": stages["inputs"]["outputs"]["order"], "direction_ids": stages["check"]["outputs"]["direction_ids"],
               "hole_shares": stages["check"]["outputs"]["hole_shares"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes, {len(run['input_pins'])} input files pinned")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/112_state_sort_order/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/state_sort_order.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 112's tool at its pin, then its --self-check")


def labels_stage() -> Stage:
    """Per mesh: the closest-hit depth of every group on the training poses (the tool's --mode depth). The draw set and the
    state ids are written here too, so later stages read them from this folder."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            groups = load_groups(info)
            shader, texture = Q.split_materials(groups["centroids"].shape[0], info["mesh_index"], CFG["shaders"],
                                                CFG["textures"], CFG["state_seed"])
            folder = ctx.stage_dir / mesh
            state = write_state(folder / "state.bin", shader, texture)
            prefix = folder / "run"
            args = [TOOL, "--mode", "depth", *info["mesh_args"], "--state", state, "--poses", info["train_poses"],
                    "--fovy", str(info["fovy"]), "--rays", str(CFG["rays"]), "--out", prefix]
            fc.run(args, log=folder / "tool.log")
            depth_path = Path(f"{prefix}_depth.bin")
            if not depth_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {depth_path.name}")
            out[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "state": state.relative_to(ctx.root).as_posix(),
                         "depth": depth_path.relative_to(ctx.root).as_posix()}
            print(f"  {mesh}: depth labels on the training poses")
        return {"labels": out}
    return Stage("labels", guarded(fn), "per mesh, the tool's --mode depth on the training poses (closest-hit depth per group)")


def _train_one(X: np.ndarray, y: np.ndarray, seed: int, onnx_path: Path) -> float:
    """One MLP (plan 3.4): 3 hidden layers of 128 (config), ReLU, MSE, Adam, early stop on a held-out tenth of the rows.
    Exports ONNX (input "pairs", output "key"). Returns the held-out MSE. TODO(main session): confirm the trainer against
    playground/100_occlusion_node_pruning/scripts/train_nodes.py (the same style, CPU torch)."""
    import torch  # lazy: --list and the pure tests never need torch
    from torch import nn

    tc = CFG["train"]
    torch.manual_seed(int(seed))
    rng = np.random.default_rng(int(seed))
    perm = rng.permutation(X.shape[0])
    cut = int(X.shape[0] * (1.0 - float(tc["held_out"])))
    tr, va = perm[:cut], perm[cut:]
    xt, yt = torch.from_numpy(X[tr]), torch.from_numpy(y[tr]).reshape(-1, 1)
    xv, yv = torch.from_numpy(X[va]), torch.from_numpy(y[va]).reshape(-1, 1)
    layers: List[Any] = []
    width_in = X.shape[1]
    for w in tc["hidden"]:
        layers += [nn.Linear(width_in, int(w)), nn.ReLU()]
        width_in = int(w)
    layers.append(nn.Linear(width_in, 1))
    net = nn.Sequential(*layers)
    opt = torch.optim.Adam(net.parameters(), lr=float(tc["lr"]))
    loss_fn = nn.MSELoss()
    best, best_state, stale = float("inf"), None, 0
    for _ in range(int(tc["epochs"])):
        net.train()
        order = torch.randperm(xt.shape[0])
        for i in range(0, xt.shape[0], int(tc["batch"])):
            idx = order[i:i + int(tc["batch"])]
            opt.zero_grad()
            loss_fn(net(xt[idx]), yt[idx]).backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            v = float(loss_fn(net(xv), yv))
        if v < best - 1e-7:
            best, best_state, stale = v, {k: t.clone() for k, t in net.state_dict().items()}, 0
        else:
            stale += 1
            if stale >= int(tc["patience"]):
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros((1, X.shape[1]), dtype=torch.float32)
    torch.onnx.export(net, dummy, str(onnx_path), input_names=["pairs"], output_names=["key"],
                      dynamic_axes={"pairs": {0: "batch"}, "key": {0: "batch"}}, opset_version=int(tc["opset"]))
    return best


def train_stage() -> Stage:
    """Per mesh and seed: the training rows (pair features of every training pose and group) and the oracle targets, one
    MLP, exported to ONNX. Rows are built per pose, so memory grows with the pose count only (config max_rows)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        onnx: Dict[str, Dict[str, str]] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            groups = load_groups(info)
            lab = ctx.out["labels"][mesh]
            depth = np.fromfile(fc.REPO / lab["depth"], np.float32)
            state = np.fromfile(fc.REPO / lab["state"], np.int32).reshape(-1, 2)
            shader, texture = state[:, 0].astype(np.int64), state[:, 1].astype(np.int64)
            train_cams = info["train_cameras"]
            depth = depth.reshape(len(train_cams), -1)
            y = Q.rank_targets(depth, shader, texture, float(CFG["window"]))
            X = np.stack([Q.pair_features(cam, groups["centroids"], groups["normals"], groups["triangles"], shader, texture,
                                          info["rig_centre"], info["unit_radius"], CFG["shaders"], CFG["textures"])
                          for cam in train_cams])
            if X.shape[0] * X.shape[1] > int(CFG["train"]["max_rows"]):
                raise Incomplete(f"{mesh}: {X.shape[0] * X.shape[1]} training rows, above the limit {CFG['train']['max_rows']}")
            X2, y2 = X.reshape(-1, Q.FEATURES), y.reshape(-1)
            onnx[mesh] = {}
            for s in seeds:
                path = ctx.stage_dir / mesh / f"net_seed{s}.onnx"
                held = _train_one(X2, y2, s, path)
                onnx[mesh][str(s)] = path.relative_to(ctx.root).as_posix()
                print(f"  {mesh} seed {s}: held-out MSE {held:.5f}")
        return {"onnx": onnx}
    return Stage("train", guarded(fn), "per mesh and seed: an MLP on the pair features regressing the oracle rank (torch, CPU), ONNX")


def orders_stage() -> Stage:
    """Per mesh and seed: ONNX inference per held-out view (offline), the keys of every group written as float32 (V, G),
    the time of each view's inference recorded (reported, never gated)."""
    def fn(ctx: Context):
        import onnxruntime as ort  # lazy, as the trainer
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            groups = load_groups(info)
            lab = ctx.out["labels"][mesh]
            state = np.fromfile(fc.REPO / lab["state"], np.int32).reshape(-1, 2)
            shader, texture = state[:, 0].astype(np.int64), state[:, 1].astype(np.int64)
            views = info["cap_far_rows"]
            out[mesh] = {}
            for s in [int(x) for x in ctx.p["seeds"]]:
                sess = ort.InferenceSession(str(fc.REPO / ctx.out["onnx"][mesh][str(s)]), providers=["CPUExecutionProvider"])
                keys = np.empty((len(views), groups["centroids"].shape[0]), np.float32)
                ms: List[float] = []
                for k, cam in enumerate(info["poses_of_views"]):
                    X = Q.pair_features(cam, groups["centroids"], groups["normals"], groups["triangles"], shader, texture,
                                        info["rig_centre"], info["unit_radius"], CFG["shaders"], CFG["textures"])
                    t0 = time.perf_counter()
                    keys[k] = sess.run(["key"], {"pairs": X})[0].reshape(-1)
                    ms.append((time.perf_counter() - t0) * 1e3)
                path = write_matrix(ctx.stage_dir / mesh / f"keys_seed{s}.bin", keys)
                out[mesh][str(s)] = {"keys": path.relative_to(ctx.root).as_posix(),
                                     "inference_ms_median": float(np.median(ms)) if ms else float("nan")}
        return {"keys": out}
    return Stage("orders", guarded(fn), "per mesh and seed: ONNX inference per held-out view, keys written as float32 (V, G)")


def _timing_args(ctx: Context, mesh: str, info: Dict[str, Any], folder: Path) -> List[str]:
    """The tool's arguments for one mesh: idea 92's flags (G.tool_arguments) with the three arms and the state file."""
    rows_file = F92.write_rows(folder / "view_rows.txt", info["cap_far_rows"])
    arms: List[str] = ["--arm", f"{BASE_ARM}=statesort", "--arm", f"{BASE_ARM_B}=statesort"]
    for s in ctx.p["seeds"]:
        keys = ctx.out["keys"][mesh][str(int(s))]["keys"]
        arms += ["--arm", f"{learned_arm(s)}=learned:{fc.REPO / keys}"]
    state = fc.REPO / ctx.out["labels"][mesh]["state"]
    return [TOOL, *info["mesh_args"],
            *G.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                              directions=CFG95["directions"], max_group=CFG95["max_group"], margin=CFG95["margin"],
                              poses=info["poses"], view_rows=rows_file, out=folder / "run", width=CFG95["width"],
                              height=CFG95["height"], fovy=info["fovy"], warmup=int(CFG["warmup"]),
                              repeats=ctx.p["repeats"], order_seed=int(CFG["order_seed"]), arms=arms),
            "--state", str(state), "--draws", str(int(CFG["draws"]))]


def timing_stage() -> Stage:
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            proc = fc.run(_timing_args(ctx, mesh, info, folder), log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            order_path = Path(f"{folder / 'run'}_order.csv")
            if not order_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {order_path.name} (exit {proc.returncode})")
            header, rows = G.read_draw_csv(order_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if header.get("draws") != str(int(CFG["draws"])):
                problems.append(f"draws {header.get('draws')!r}, expected {CFG['draws']}")
            if problems:
                raise fc.StepFailed(f"{mesh}: order.csv header: " + "; ".join(problems))
            # TODO(main session): G.check_rows assumes idea 92's arm names; confirm it accepts arm_names(seeds) here.
            G.check_rows(rows, info["cap_far_rows"], arm_names([int(s) for s in ctx.p["seeds"]]))
            timed[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "order": order_path.relative_to(ctx.root).as_posix(),
                           "header": dict(header)}
            print(f"  {mesh}: order timed on {len(info['cap_far_rows'])} views")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with statesort, statesort_b and the learned arms, header and rows "
                                        "checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = arm_names(seeds)
        learned = [learned_arm(s) for s in seeds]
        sums: Dict[str, Dict[str, Dict[str, np.ndarray]]] = {}
        per_mesh: Dict[str, Any] = {}
        problems: List[str] = []
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, rows = G.read_draw_csv(ctx.root / ctx.out["timed"][mesh]["order"])
            # TODO(main session): F93.mesh_sums builds its arm names from idea 92's flags; confirm it takes these arm names.
            sums[mesh] = F93.mesh_sums(rows, views, directions, ids, seeds)
            switches = {a: float(np.mean([float(r["state_switches"]) for r in rows if r["arm"] == a])) for a in arms}
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "switches": switches,
                              "gpu_ns_mean_base": float(G.series(rows, BASE_ARM, views).mean()),
                              "gpu_ns_mean_learned": {a: float(G.series(rows, a, views).mean()) for a in learned}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m][BASE_ARM_B] for m in meshes}, {m: sums[m][BASE_ARM] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(learned, BASE_ARM, meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"learned_vs_statesort_each_seed": {a: pooled([a], BASE_ARM, meshes) for a in learned}}}
            ctx.metrics[f"median_ratio_vs_statesort_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_statesort_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / state sort {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(ctx.out["timed"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the state sort, the pooled worst-seed median of the "
                                       "learned order and its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_statesort": u["gate"]["median"],
                         "ci_upper_vs_statesort": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / state sort (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['draws']} draws per sample, order "
                  f"seed {CFG['order_seed']}; the state ids are synthetic (plan section 3.2).", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | state switches (state sort) | state switches (learned, seed 1337) | "
                  "state sort GPU ns per draw (mean) | learned GPU ns per draw (seed 1337, mean) |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        first = f"{learned_arm(int(CFG['train_seeds'][0]))}"
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['switches'][BASE_ARM]:.1f} | "
                         f"{s['switches'][first]:.1f} | {s['gpu_ns_mean_base']:.1f} | "
                         f"{s['gpu_ns_mean_learned'][first]:.1f} |")
        lines += ["", "## What this does not say", "",
                  "- The state ids are synthetic (section 3.2); a real scene's material count and bind cost are not measured.",
                  "- The state sort is the usual engine key, not the best one; the learned order must beat it, not an "
                  "oracle.",
                  "- Overdraw is not counted; the GPU time includes it implicitly, no per-pixel counter is read.",
                  "- Image quality (pixel differences against the state sort) is reported by the tool, never gated.",
                  "- The timing is hot, as in ideas 92 and 97; one RTX 3080 Laptop.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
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
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 draws.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["train_seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_train_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), orders_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
