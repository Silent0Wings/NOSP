"""
Idea 117 - a learned search radius per cell for nearby-object queries. Per size tier, on idea 96's 9 merged meshes (their
vertices are the objects of a uniform grid), the CPU time of a learned radius query (each query's search radius is read from
its grid cell, a small network trained on query positions) against the same grid's exact radius query.
Plan: .ignore/implementation/plan_proximity_query_radius.md. The tool: cpp/ (build-variants/x117). PROPOSED gate, not yet
confirmed by the owner: nothing here is run until the owner confirms it.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 93's pooled_core (P), idea 56's bootstrap
draws (K), idea 73's CI constants (BAR) and idea 96's tier check (Z).

    source      the pinned merged meshes (idea 95's finished run), checked by sha256
    tool        idea 117's tool at its pin, then --self-check
    queries     per mesh, synthetic query paths: train (4 x paths) and test (paths), split_query_paths, as CSV
    labels      per mesh, the tool's labels on the train paths (the farthest object within the radius, per query)
    train       per mesh and seed, a small network per grid cell (torch, CPU, pinball loss at tau = 1 - budget); the
                radius table for every cell, float32 (learned radius = network fraction x radius)
    timing      per mesh, the tool on the test paths: arms baseline, baseline_b (the A/A pair) and one learned arm per seed
    score       per tier: the pooled A/A control of the exact query and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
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

import proximity_query_radius_core as Q  # noqa: E402  (this idea's gate, grid, query paths and loss)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "proximity_query_radius.json").read_text(encoding="utf-8"))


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
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
guarded = F95.guarded

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
FULL_MESHES = [m for m, v in CFG["meshes"].items() if v["tier"] != CFG["quick_tier"]]


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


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


def _vertices(path: Path) -> np.ndarray:
    """The 'v' lines of an OBJ file as (n, 3) float64 (the tool reads the same lines)."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("v "):
                parts = line.split()
                rows.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if not rows:
        raise fc.StepFailed(f"{path.name} has no vertices")
    return np.asarray(rows, np.float64)


def _write_queries(path: Path, walk: np.ndarray) -> None:
    n, s, _ = walk.shape
    ids = np.repeat(np.arange(n), s)
    steps = np.tile(np.arange(s), n)
    rows = np.column_stack([ids, steps, walk.reshape(-1, 3)])
    np.savetxt(path, rows, delimiter=",", header="path,step,x,y,z", comments="",
               fmt=["%d", "%d", "%.9g", "%.9g", "%.9g"])


def train_radius_net(x: np.ndarray, y: np.ndarray, tau: float, seed: int) -> Any:
    """A 5-input, 2-hidden-layer network with a sigmoid output (the fraction of the radius), trained full batch on the pinball
    loss at tau. torch is imported here, so --list and the pure tests do not need it."""
    import torch  # noqa: WPS433  (CPU only, as idea 100's trainer)

    torch.manual_seed(int(seed))
    width = int(CFG["hidden"])
    net = torch.nn.Sequential(torch.nn.Linear(5, width), torch.nn.ReLU(), torch.nn.Linear(width, width), torch.nn.ReLU(),
                              torch.nn.Linear(width, 1), torch.nn.Sigmoid())
    xt = torch.tensor(x, dtype=torch.float32)
    yt = torch.tensor(y, dtype=torch.float32).reshape(-1, 1)
    opt = torch.optim.Adam(net.parameters(), lr=float(CFG["learning_rate"]))
    for _ in range(int(CFG["epochs"])):
        opt.zero_grad()
        err = yt - net(xt)
        loss = torch.maximum(tau * err, (tau - 1.0) * err).mean()
        loss.backward()
        opt.step()
    net.eval()
    return net


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """The pinned merged meshes of idea 95's finished run, checked by sha256. An empty pin ends the run INCOMPLETE."""
    def fn(ctx: Context):
        names = list(ctx.p["mesh_names"])
        empty = [m for m in names if not CFG["meshes"][m]["sha256"]]
        if empty:
            raise Incomplete("configs/proximity_query_radius.json: sha256 is empty for " + ", ".join(empty) +
                             "; pin the finished idea 95 meshes")
        problems = _pin_problems({CFG["meshes"][m]["obj"]: CFG["meshes"][m]["sha256"] for m in names})
        if problems:
            raise fc.StepFailed("pinned meshes changed or are missing: " + "; ".join(problems))
        print(f"  {len(names)} merged meshes pinned")
        return {"order": names,
                "meshes": {m: {"tier": CFG["meshes"][m]["tier"], "obj": CFG["meshes"][m]["obj"]} for m in names}}
    return Stage("source", guarded(fn), "the pinned merged meshes (idea 95's finished run), checked by sha256")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/117_proximity_query_radius/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/proximity_query_radius.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 117's tool at its pin, then its --self-check")


def queries_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        paths, steps = int(ctx.p["paths"]), int(CFG["steps"])
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            verts = _vertices(fc.REPO / ctx.out["meshes"][mesh]["obj"])
            lo, hi = verts.min(axis=0), verts.max(axis=0)
            step_len = float(CFG["step_frac"]) * float(np.linalg.norm(hi - lo))
            walks = {"train": Q.split_query_paths("train", CFG["query_seed"], lo, hi, 4 * paths, steps, step_len),
                     "test": Q.split_query_paths("test", CFG["query_seed"], lo, hi, paths, steps, step_len)}
            out[mesh] = {}
            for split, walk in walks.items():
                csv_path = folder / f"queries_{split}.csv"
                _write_queries(csv_path, walk)
                out[mesh][split] = csv_path.relative_to(ctx.root).as_posix()
        print(f"  queries: {paths} test paths and {4 * paths} train paths of {steps} steps per mesh")
        return {"queries": out}
    return Stage("queries", guarded(fn), "per mesh, synthetic query paths (train and test splits), as CSV")


def labels_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            prefix = folder / "train"
            args = [TOOL, "--mode", "labels", "--mesh", fc.REPO / ctx.out["meshes"][mesh]["obj"],
                    "--queries", ctx.root / ctx.out["queries"][mesh]["train"],
                    "--radius-frac", str(CFG["radius_frac"]), "--cell-frac", str(CFG["cell_frac"]), "--out", prefix]
            fc.run(args, log=folder / "labels.log")
            labels = Path(f"{prefix}_labels.csv")
            if not labels.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {labels.name}")
            out[mesh] = labels.relative_to(ctx.root).as_posix()
            print(f"  {mesh}: labels on {len(Q.read_table(labels)[1])} train queries")
        return {"labels": out}
    return Stage("labels", guarded(fn), "per mesh, the tool's labels on the train paths (farthest object within the radius)")


def train_stage() -> Stage:
    def fn(ctx: Context):
        import torch  # noqa: WPS433  (the only stage that needs torch)

        seeds = [int(s) for s in ctx.p["seeds"]]
        tables: Dict[str, Dict[str, str]] = {}
        cover: Dict[str, Dict[str, float]] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            hdr, rows = Q.read_table(ctx.root / ctx.out["labels"][mesh])
            dims, lo = Q.header_ints(hdr, "dims"), Q.header_floats(hdr, "lo")
            cell, radius = float(hdr["cell_size"]), float(hdr["radius"])
            # The grid's box is lo + dims x cell; the features scale the centres to it (the same box in the tool's table).
            hi_grid = lo + np.asarray(dims, np.float64) * cell
            counts = Q.cell_counts(_vertices(fc.REPO / ctx.out["meshes"][mesh]["obj"]), lo, cell, dims)
            feats = Q.cell_features(Q.cell_centres(lo, cell, dims), lo, hi_grid, Q.local_counts(counts, dims))
            cells = np.asarray([int(r["cell"]) for r in rows], np.int64)
            need = np.asarray([float(r["need_frac"]) for r in rows], np.float64)
            tables[mesh], cover[mesh] = {}, {}
            for seed in seeds:
                net = train_radius_net(feats[cells], need, 1.0 - float(CFG["budget"]), seed)
                with torch.no_grad():
                    frac = net(torch.tensor(feats, dtype=torch.float32)).numpy().ravel()
                table = Q.radius_from_fraction(frac, radius).astype("<f4")
                path = folder / f"table_seed{seed}.f32"
                table.tofile(path)
                tables[mesh][str(seed)] = path.relative_to(ctx.root).as_posix()
                # The share of the train queries whose learned radius covers their need (a training fit, reported only).
                cover[mesh][str(seed)] = float(np.mean(frac[cells] >= need))
            print(f"  {mesh}: {len(seeds)} networks, train cover " +
                  ", ".join(f"{k} {100.0 * v:.2f} %" for k, v in cover[mesh].items()))
        return {"tables": tables, "train_cover": cover}
    return Stage("train", guarded(fn), "per mesh and seed, a small network on the cells and its radius table (float32)")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        if not CFG["cpu_required"]:
            raise Incomplete("configs/proximity_query_radius.json cpu_required is empty; name the laptop's processor")
        seeds = [int(s) for s in ctx.p["seeds"]]
        out: Dict[str, Any] = {}
        paths = int(ctx.p["paths"])
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            prefix = folder / "test"
            arms = ["--arm", "baseline=baseline", "--arm", "baseline_b=baseline"]
            for s in seeds:
                table = ctx.root / ctx.out["tables"][mesh][str(s)]
                arms += ["--arm", f"{Q.learned_name(s)}=learned:{table}"]
            args = [TOOL, "--mode", "timing", "--mesh", fc.REPO / ctx.out["meshes"][mesh]["obj"],
                    "--queries", ctx.root / ctx.out["queries"][mesh]["test"],
                    "--radius-frac", str(CFG["radius_frac"]), "--cell-frac", str(CFG["cell_frac"]), *arms,
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--order-seed", str(int(CFG["order_seed"])), "--out", prefix]
            fc.run(args, log=folder / "timing.log")
            timing = Path(f"{prefix}_timing.csv")
            if not timing.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {timing.name}")
            hdr, rows = Q.read_table(timing)
            if CFG["cpu_required"] not in hdr.get("processor", ""):
                raise Incomplete(f"{mesh}: the processor is '{hdr.get('processor')}', not the laptop's CPU; BLOCKED")
            label_dims = Q.header_ints(Q.read_table(ctx.root / ctx.out["labels"][mesh])[0], "dims")
            if Q.header_ints(hdr, "dims") != label_dims:
                raise fc.StepFailed(f"{mesh}: the grid of the timing run differs from the labels' grid")
            if len(rows) != paths * (2 + len(seeds)):
                raise fc.StepFailed(f"{mesh}: {len(rows)} timing rows, expected {paths * (2 + len(seeds))}")
            out[mesh] = {"timing": timing.relative_to(ctx.root).as_posix(), "objects": int(hdr["objects"])}
            print(f"  {mesh}: {paths} paths timed, {len(seeds)} learned arms")
        return {"timed": out}
    return Stage("timing", guarded(fn), "per mesh, the tool on the test paths: exact query twice, one learned arm per seed")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        paths = int(ctx.p["paths"])
        order = list(ctx.out["order"])
        arms = Q.arm_names(seeds)
        nets = [Q.learned_name(s) for s in seeds]
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        draws = K.split_bootstrap_draws(paths, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        ns: Dict[str, Dict[str, np.ndarray]] = {}
        cells: Dict[str, Dict[str, np.ndarray]] = {}
        found: Dict[str, Dict[str, np.ndarray]] = {}
        oracle: Dict[str, np.ndarray] = {}
        per_mesh: Dict[str, Any] = {}
        problems: List[str] = []
        for mesh in order:
            hdr, rows = Q.read_table(ctx.root / ctx.out["timed"][mesh]["timing"])
            ns[mesh] = {a: Q.path_values(rows, a, "ns_median", paths) for a in arms}
            cells[mesh] = {a: Q.path_values(rows, a, "cells_scanned", paths) for a in arms}
            found[mesh] = {a: Q.path_values(rows, a, "found", paths) for a in arms}
            oracle[mesh] = Q.path_values(rows, "baseline", "oracle_found", paths)
            # Correctness is reported, never gated: the exact query must find the oracle's objects, and a learned query can
            # only miss some (its cells are a subset of the exact query's cells).
            if np.any(found[mesh]["baseline"] != oracle[mesh]):
                raise fc.StepFailed(f"{mesh}: the exact query does not find the oracle's objects")
            for n in nets:
                if np.any(found[mesh][n] > oracle[mesh]):
                    raise fc.StepFailed(f"{mesh}: {n} finds more objects than the oracle")
            per_mesh[mesh] = {"tier": ctx.out["meshes"][mesh]["tier"], "objects": ctx.out["timed"][mesh]["objects"],
                              "miss_share": {n: float((oracle[mesh] - found[mesh][n]).sum() / oracle[mesh].sum())
                                             for n in nets},
                              "ns_mean_baseline": float(ns[mesh]["baseline"].mean()),
                              "ns_mean_net": {n: float(ns[mesh][n].mean()) for n in nets}}
        tier_names = [*CFG["tiers"], CFG["quick_tier"]]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            base = {m: ns[m]["baseline"] for m in meshes}
            control = P.pooled_control({m: ns[m]["baseline_b"] for m in meshes}, base, draws, level, limit, half)
            gate = P.pooled_median_ci({m: [ns[m][n] for n in nets] for m in meshes}, base, draws, level)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {
                               "cells_vs_baseline": P.pooled_median_ci({m: [cells[m][n] for n in nets] for m in meshes},
                                                                       {m: cells[m]["baseline"] for m in meshes},
                                                                       draws, level),
                               "found_vs_oracle": P.pooled_median_ci({m: [found[m][n] for n in nets] for m in meshes},
                                                                     {m: oracle[m] for m in meshes}, draws, level)}}
            ctx.metrics[f"median_ratio_vs_baseline_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_baseline_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / exact CPU {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "train_cover": ctx.out["train_cover"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control or a short tier says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the exact query, the pooled worst-seed median "
                                       "and its joint CI; reported figures")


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
                 "| tier | meshes | learned / exact CPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the query paths resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Grid: cell {CFG['cell_frac']} x the query radius "
                  f"({CFG['radius_frac']} x the mesh diagonal); order seed {CFG['order_seed']}.", "",
                  "## Per tier, reported with the gate", "",
                  "| tier | cells scanned, learned / exact | found, learned / oracle |", "|---|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['cells_vs_baseline']['median'])} | {_f(r['found_vs_oracle']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | objects | mean CPU ns per path (exact) | mean CPU ns per path, learned (per seed) | "
                  "share of oracle objects missed (per seed) |", "|---|---|---:|---:|---|---|"]
        for m, s in per_mesh.items():
            net = ", ".join(f"{k} {v:.1f}" for k, v in s["ns_mean_net"].items())
            miss = ", ".join(f"{k} {100.0 * v:.3f} %" for k, v in s["miss_share"].items())
            lines.append(f"| {m} | {s['tier']} | {s['objects']} | {s['ns_mean_baseline']:.1f} | {net} | {miss} |")
        lines += ["", "## What this does not say", "",
                  "- The objects are the mesh's vertices and the queries are synthetic walks; a game's agents, objects and "
                  "motion are not measured.",
                  "- The cell radius is learned from query positions only; objects that move need new labels and training.",
                  "- CPU time is timed hot, single thread, one tool process per mesh; the learned arm also pays one cell "
                  "index and one table read per query, which the exact arm does not.",
                  "- Misses (neighbours beyond the learned radius) are reported as data, not as a caveat; no fallback is "
                  "run, so a learned answer can be incomplete.",
                  f"- Quick runs use one mesh, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, tool_sha256=CFG["tool_sha256"],
                pinned_sha256={v["obj"]: (fc.sha256_file(fc.REPO / v["obj"]) if (fc.REPO / v["obj"]).is_file() else "")
                               for v in CFG["meshes"].values()}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of the test paths.
    full=dict(mesh_names=FULL_MESHES, units=FULL_MESHES, expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"]), paths=int(CFG["paths"])),
    # Quick: one mesh, one seed, 3 timed rounds, few paths. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=["quick_pair"], units=["quick_pair"], expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"]), paths=int(CFG["quick_paths"])),
)

STAGES = [source_stage(), tool_stage(), queries_stage(), labels_stage(), train_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
