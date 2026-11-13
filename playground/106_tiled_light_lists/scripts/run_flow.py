"""
Idea 106 - a learned light list per screen tile from the camera position. Per size tier, on idea 96's 9 merged meshes, the
CPU time per view of the tiled light list build (the lights a small network keeps per tile, tested exactly) against the
exact per-tile frustum test of every light (the usual tiled light culling pass), with idea 93's pooled statistic and joint
whole-direction CI, and a pooled A/A control of the exact baseline. Plan: .ignore/implementation/plan_tiled_light_lists.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 92's gpu_core helpers (G: CSV reader, renderer
and header checks, the arm names, the disk check), idea 93's pooled_core and mesh_sums (P, F93), idea 56's bootstrap draws
(K), idea 73's CI constants (BAR), and idea 95's size tiers (through idea 96's flow, Z). The scene (lights) is the
synthetic light set of plan 3.2, shared by every mesh; the network is trained on synthetic training views, once per seed.

    source      the pins (idea 96's code, config, state.json and recorded outputs), read, not re-run
    tool        this idea's tool at its pin, then --self-check
    labels      the calibration and training views through the tool in --mode labels (the exact lists)
    train       one small MLP per seed on the training labels (torch, CPU)
    calibrate   tau per seed: the largest threshold whose list drops at most the budget of the visible pairs
    probs       per mesh and seed, the keep probabilities of the held-out views (float32 (views, tiles, lights))
    time        per mesh, the tool in --mode time: the exact baseline, its A/A twin, and one learned arm per seed
    score       per tier: the pooled A/A control of the exact baseline and the pooled worst-seed ratio with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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

import tiled_light_lists_core as Q  # noqa: E402  (this idea's gate, scene, tiles and threshold rule)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "tiled_light_lists.json").read_text(encoding="utf-8"))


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

W, H, TILE = int(CFG["image"]["width"]), int(CFG["image"]["height"]), int(CFG["image"]["tile"])


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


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


def _scene_lights() -> np.ndarray:
    return Q.split_lights(CFG["scene"]["seed"], Q.LIGHTS, CFG["scene"]["centre"], float(CFG["scene"]["region_radius"]))


def _views(seed: int, count: int) -> np.ndarray:
    return Q.split_views(seed, count, CFG["scene"]["centre"], CFG["scene"]["view_distances"])


def _features(cameras: np.ndarray) -> np.ndarray:
    return Q.tile_features(cameras, Q.tile_rects(W, H, TILE), W, H, CFG["scene"]["centre"],
                           float(CFG["scene"]["region_radius"]))


def _tiles() -> int:
    across, down = Q.grid_shape(W, H, TILE)
    return across * down


def _labels(ctx: Context, name: str) -> np.ndarray:
    info = ctx.out["labels"][name]
    raw = np.fromfile(ctx.root / info["labels"], np.uint8)
    return raw.reshape(info["views"], _tiles(), Q.LIGHTS).astype(bool)


def _mlp(torch: Any, inputs: int, outputs: int) -> Any:
    layers: List[Any] = []
    width = inputs
    for h in CFG["mlp_hidden"]:
        layers += [torch.nn.Linear(width, int(h)), torch.nn.ReLU()]
        width = int(h)
    layers.append(torch.nn.Linear(width, outputs))
    return torch.nn.Sequential(*layers)


def _infer(torch: Any, net: Any, feats: np.ndarray) -> np.ndarray:
    """(V, tiles, lights) float32 keep probabilities of the feature rows (V, tiles, 7)."""
    v = feats.shape[0]
    with torch.no_grad():
        p = torch.sigmoid(net(torch.from_numpy(feats.reshape(-1, feats.shape[-1])))).numpy()
    return p.reshape(v, _tiles(), Q.LIGHTS).astype(np.float32)


def _held_out_cameras(info: Dict[str, Any]) -> np.ndarray:
    """(V, 7) camera rows of the mesh's held-out far cap views (idea 96's cap_far_rows through its poses)."""
    # TODO(main session): convert idea 96's held-out poses (the nosp poses CSV at info["poses"], read by
    # nosp::spatial::ReadPosesCsv on the C++ side) at info["cap_far_rows"] to the camera rows of plan section 3.5. The Python
    # reader is not confirmed, so the flow stops here until it is written.
    raise Incomplete("held-out camera rows are not converted yet (TODO main session, see run_flow._held_out_cameras)")


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (idea 96's code and config, its state.json,
    the merged meshes and poses), then idea 96's inputs and check outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run["input_pins"], **F96.CFG["pins"],
                f"{run96['root']}/state.json": run96["state_sha256"], **run96["mask_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"],
               "direction_ids": stages["check"]["outputs"]["direction_ids"],
               "hole_shares": stages["check"]["outputs"]["hole_shares"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes read")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded inputs and check outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/106_tiled_light_lists/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/tiled_light_lists.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def labels_stage() -> Stage:
    """The scene's lights, then the calibration and training views labelled by the tool (exact lists, uint8)."""
    def fn(ctx: Context):
        lights_csv = Q.write_lights(ctx.stage_dir / "lights.csv", _scene_lights())
        out: Dict[str, Any] = {"lights": _rel(ctx, lights_csv), "lights_count": Q.LIGHTS}
        for name, seed, count in (("calibrate", Q.CALIB_SEED, int(CFG["calibrate_views"])),
                                  ("train", Q.TRAIN_SEED, int(CFG["train_views"]))):
            cams = _views(seed, count)
            cams_csv = Q.write_cameras(ctx.stage_dir / f"{name}_cameras.csv", cams)
            prefix = ctx.stage_dir / name
            fc.run([TOOL, "--lights", lights_csv, "--cameras", cams_csv, "--out", prefix, "--mode", "labels",
                    "--width", str(W), "--height", str(H), "--tile", str(TILE)], log=ctx.stage_dir / f"{name}_labels.log")
            bin_path = Path(f"{prefix}_labels.bin")
            expected = count * _tiles() * Q.LIGHTS
            if not bin_path.is_file() or bin_path.stat().st_size != expected:
                raise fc.StepFailed(f"{name}: the tool wrote no {bin_path.name} of {expected} bytes")
            out[name] = {"cameras": _rel(ctx, cams_csv), "labels": _rel(ctx, bin_path), "views": count}
        return {"labels": out}
    return Stage("labels", guarded(fn), "the calibration and training views through the tool in --mode labels (exact lists)")


def train_stage() -> Stage:
    """One MLP per seed on the training labels (BCE with a positive weight from the label balance)."""
    def fn(ctx: Context):
        import torch  # the training stage only

        feats = _features(np.loadtxt(ctx.root / ctx.out["labels"]["train"]["cameras"], delimiter=",", skiprows=1))
        labels = _labels(ctx, "train")
        x = torch.from_numpy(feats.reshape(-1, feats.shape[-1]))
        y = torch.from_numpy(labels.reshape(-1, Q.LIGHTS).astype(np.float32))
        pos = y.mean(dim=0).clamp(min=1e-6)
        pos_weight = ((1.0 - pos) / pos).clamp(max=float(CFG["max_pos_weight"]))
        models: Dict[str, str] = {}
        for seed in ctx.p["seeds"]:
            seed = int(seed)
            torch.manual_seed(seed)
            net = _mlp(torch, x.shape[1], Q.LIGHTS)
            loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=pos_weight)
            opt = torch.optim.Adam(net.parameters(), lr=float(CFG["learning_rate"]))
            gen = torch.Generator().manual_seed(seed)
            n = x.shape[0]
            for _epoch in range(int(CFG["epochs"])):
                perm = torch.randperm(n, generator=gen)
                for i in range(0, n, int(CFG["batch"])):
                    idx = perm[i:i + int(CFG["batch"])]
                    opt.zero_grad()
                    loss = loss_fn(net(x[idx]), y[idx])
                    loss.backward()
                    opt.step()
            path = ctx.stage_dir / f"net_seed{seed}.pt"
            torch.save(net.state_dict(), path)
            models[str(seed)] = _rel(ctx, path)
            print(f"  seed {seed}: trained on {n} tile rows, last batch loss {float(loss):.4f}")
        return {"models": models}
    return Stage("train", guarded(fn), "one MLP per seed on the training labels (torch, CPU); no run is started here")


def calibrate_stage() -> Stage:
    """tau per seed on the calibration views: at most the budget of the visible pairs dropped (plan 3.3)."""
    def fn(ctx: Context):
        import torch

        feats = _features(np.loadtxt(ctx.root / ctx.out["labels"]["calibrate"]["cameras"], delimiter=",", skiprows=1))
        visible = _labels(ctx, "calibrate")
        taus: Dict[str, float] = {}
        for seed in ctx.p["seeds"]:
            net = _mlp(torch, feats.shape[-1], Q.LIGHTS)
            net.load_state_dict(torch.load(ctx.root / ctx.out["models"][str(int(seed))], map_location="cpu"))
            net.eval()
            taus[str(int(seed))] = Q.choose_tau(_infer(torch, net, feats), visible, float(CFG["budget"]))
        print("  tau per seed: " + ", ".join(f"{k} {v:.6f}" for k, v in taus.items()))
        return {"taus": taus, "budget": float(CFG["budget"])}
    return Stage("calibrate", guarded(fn), "tau per seed: the largest threshold dropping at most the budget of the visible pairs")


def probs_stage() -> Stage:
    """Per mesh and seed, the keep probabilities of the held-out views (float32 (views, tiles, lights), camera row order)."""
    def fn(ctx: Context):
        import torch

        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            cams = _held_out_cameras(info)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            cams_csv = Q.write_cameras(folder / "cameras.csv", cams)
            feats = _features(cams)
            files: Dict[str, str] = {}
            for seed in ctx.p["seeds"]:
                net = _mlp(torch, feats.shape[-1], Q.LIGHTS)
                net.load_state_dict(torch.load(ctx.root / ctx.out["models"][str(int(seed))], map_location="cpu"))
                net.eval()
                path = folder / f"probs_seed{int(seed)}.bin"
                _infer(torch, net, feats).tofile(path)
                files[str(int(seed))] = _rel(ctx, path)
            out[mesh] = {"cameras": _rel(ctx, cams_csv), "probs": files, "views": int(cams.shape[0])}
        return {"probs": out}
    return Stage("probs", guarded(fn), "per mesh and seed, the keep probabilities of the held-out views (offline)")


def time_stage() -> Stage:
    """Per mesh, the tool in --mode time: the exact baseline, its A/A twin and one learned arm per seed."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            folder = ctx.stage_dir / mesh
            prefix = folder / "run"
            info = ctx.out["probs"][mesh]
            args = [TOOL, "--lights", ctx.root / ctx.out["labels"]["lights"], "--cameras", ctx.root / info["cameras"],
                    "--out", prefix, "--mode", "time", "--width", str(W), "--height", str(H), "--tile", str(TILE),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                    "--inner", str(int(CFG["inner"])), "--order-seed", str(int(CFG["order_seed"]))]
            for seed in ctx.p["seeds"]:
                tau = ctx.out["taus"][str(int(seed))]
                args += ["--arm", f"{G.net_arm(int(seed))}=learned:{ctx.root / info['probs'][str(int(seed))]}:{tau}"]
            proc = fc.run([str(a) for a in args], log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            lights_path = Path(f"{prefix}_lights.csv")
            if not lights_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {lights_path.name} (exit {proc.returncode})")
            header, rows = G.read_draw_csv(lights_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if header.get("picks") != str(int(CFG["inner"])):
                problems.append(f"builds per sample {header.get('picks')!r}, expected {CFG['inner']}")
            if problems:
                raise fc.StepFailed(f"{mesh}: lights.csv header: " + "; ".join(problems))
            arms = ["full", "full_b"] + [G.net_arm(int(s)) for s in ctx.p["seeds"]]
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            want = {(v, a) for v in range(info["views"]) for a in arms}
            if seen != want:
                raise fc.StepFailed(f"{mesh}: the rows do not cover every (view, arm): {len(seen)} of {len(want)}")
            timed[mesh] = {"lights": _rel(ctx, lights_path), "header": dict(header)}
            print(f"  {mesh}: {info['views']} views timed for {len(arms)} units")
        return {"timed": timed}
    return Stage("time", guarded(fn), "per mesh, the tool in --mode time (exact baseline, its A/A twin, one learned arm per seed)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [G.net_arm(s) for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, rows = G.read_draw_csv(ctx.root / ctx.out["timed"][mesh]["lights"])
            sums[mesh] = F93.mesh_sums(rows, views, directions, ids, seeds)
            full_kept = float(np.mean([float(r["kept_lights"]) for r in rows if r["arm"] == "full"]))
            holes = {a: float(np.mean([float(r["holes"]) for r in rows if r["arm"] == a])) for a in nets}
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "tested_full": float(np.mean([float(r["tests"]) for r in rows if r["arm"] == "full"])),
                              "tested_net": float(np.mean([float(r["tests"]) for r in rows if r["arm"] in nets])),
                              "kept_full": full_kept, "holes_net_mean": float(np.mean(list(holes.values()))),
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["full"].sum()) for a in nets)}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den: Dict[str, Dict[str, np.ndarray]],
                   den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: den[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, nets, sums, "full", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / exact build {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control or a short tier says nothing about the learned list.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the exact baseline, the pooled worst-seed "
                                       "ratio and its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, shares = scores["units"], scores["per_mesh"], scores["hole_shares"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / exact build (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['inner']} builds per sample, tau per seed {ctx.out['taus']}.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | lights tested, exact | lights tested, learned (mean) | kept, exact | "
                  "holes, learned (mean) | worst-seed ratio | idea 89's worst hole share |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['tested_full']:.1f} | {s['tested_net']:.1f} | "
                         f"{s['kept_full']:.1f} | {s['holes_net_mean']:.1f} | {_f(s['worst_seed_ratio'])} | "
                         f"{_f(shares.get(m))} |")
        lines += ["", "## What this does not say", "",
                  "- The baseline is a CPU stand-in for GPU tiled light culling; the GPU pass is not timed.",
                  "- The frusta are built outside the timed part; shading is not timed.",
                  "- The network sees one synthetic light set; a moved light needs new labels and training.",
                  "- Holes are reported as raw data, not a caveat.",
                  f"- Quick runs use the quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, the configured timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, a few timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), calibrate_stage(), probs_stage(), time_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
