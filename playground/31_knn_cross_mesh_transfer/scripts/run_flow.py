"""
Idea 31 -- kNN cross-mesh transfer, declared on the shared pipeline engine.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

Two-level kNN (plan_knn_cross_mesh_transfer.md, D1): the nearest LOMO training meshes by
a 24D descriptor, then the nearest labelled poses inside them; the winning plane bin is
borrowed in AABB-normalised coordinates and re-measured on the held-out mesh by
nosp_knn_cross_mesh.exe. No training happens anywhere in this flow.

Gate (same as idea 17, configs/gate.yaml): zero-shot kNN transfer, pooled eta >= 0.20 and
cost ratio <= 1.05 for every held-out mesh of the 5 LOMO folds. The dragon sanity group is
reported, never gated.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
SHARED = PLAYGROUND / "_shared"

for _p in (SHARED, REPO / "scripts", IDEA / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402
import geometry_descriptors as gd  # noqa: E402
import transfer as tr  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Params, Pipeline, Stage  # noqa: E402

TOOL = fc.BIN / "nosp_knn_cross_mesh.exe"
DATASET_CACHE = PLAYGROUND / "_cache" / "datasets"
IDEA17_VERDICT = PLAYGROUND / "17_cross_mesh_generalization" / "reports" / "verdict.json"
DESCRIPTOR_TOL = 1e-5
LOMO_FOLDS = 5
REQUIRED_ETA = 0.20
MAX_COST_RATIO = 1.05

GATE_TEXT = ("Zero-shot kNN transfer: pooled eta >= 0.20 and cost ratio <= 1.05 for every "
             "held-out mesh of the 5 LOMO folds")
QUANTIFIER_PHRASE = "for every held-out mesh of the 5 LOMO folds"

# Declared before the first full run (rule 4). Mirrors configs/gate.yaml.
GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out mesh",
    criteria=(Criterion("eta_pooled", ">=", REQUIRED_ETA), Criterion("cost_ratio", "<=", MAX_COST_RATIO)),
    quantifier_phrase=QUANTIFIER_PHRASE, min_units=LOMO_FOLDS, model_scored=True, min_seeds_full=1,
    baseline="training-majority constant bin (and SAH: eta = 0)")

# Same five meshes, paths and order as idea 17 (CANONICAL order = fold order).
CANONICAL_MESHES = {
    "bunny": REPO / "external" / "3d" / "bunny.obj.txt",
    "elongated_diagonal": REPO / "assets" / "models" / "elongated_diagonal.obj.txt",
    "high_depth_complexity": REPO / "assets" / "models" / "high_depth_complexity.obj.txt",
    "curved_torus": REPO / "assets" / "models" / "curved_torus.obj.txt",
    "ellipsoid_cluster": REPO / "assets" / "models" / "ellipsoid_cluster.obj.txt",
}
DRAGON_MESHES = {f"dragon_res{i}": REPO / "external" / "3d" / f"dragon_res{i}.obj.txt" for i in range(1, 5)}


def dragon_plan(quick: bool) -> Tuple[str, List[str], Optional[int]]:
    """(target, pool, k_mesh override). Quick: one pool mesh, so k_mesh 1."""
    if quick:
        return "dragon_res3", ["dragon_res4"], 1
    return "dragon_res1", ["dragon_res2", "dragon_res3", "dragon_res4"], None


def needed_datasets(quick: bool) -> List[str]:
    target, pool, _ = dragon_plan(quick)
    return list(CANONICAL_MESHES) + [target] + pool


def _cache_ok(out_file: Path, mesh_sha: str) -> bool:
    """A cached dataset is reused only when its provenance is complete and was made from
    this mesh file (same mesh_sha256)."""
    prov = Path(str(out_file) + ".provenance.json")
    if not (out_file.is_file() and prov.is_file()):
        return False
    try:
        rec = json.loads(prov.read_text(encoding="utf-8"))
    except ValueError:
        return False
    return rec.get("complete") is True and rec.get("mesh_sha256") == mesh_sha


def few_shot_arm_names(ctx: Context) -> List[str]:
    """Arm names the tool reports for the configured m values, e.g. 8,16 -> few_shot_8, few_shot_16."""
    return [f"few_shot_{int(m)}" for m in str(ctx.p["few_shot"]).split(",") if m.strip()]


def _run_transfer(ctx: Context, target: str, pool: List[str], k_mesh: int, out_dir: Path,
                  log_name: str) -> Dict[str, Any]:
    """One nosp_knn_cross_mesh transfer; checks the id audit before the result is used."""
    p = ctx.p
    mesh_paths, ds = ctx.out["mesh_paths"], ctx.out["dataset_paths"]
    # Leakage guard: the target's labels must never reach the pool (LOMO, plan section 2).
    # The tool refuses the same case, but the flow checks it first, by name and by dataset hash.
    dsha = ctx.out["dataset_sha256"]
    if target in pool or dsha[target] in [dsha[n] for n in pool]:
        raise fc.StepFailed(f"leakage guard: target {target} appears in its own pool")
    cmd: List[Any] = [TOOL, "transfer",
                      "--target-name", target, "--target-mesh", mesh_paths[target], "--target-ds", ds[target]]
    for name in pool:
        cmd += ["--pool-name", name, "--pool-mesh", mesh_paths[name], "--pool-ds", ds[name]]
    cmd += ["--k-mesh", str(k_mesh), "--k", str(p["k"]), "--eps", str(p["eps"]),
            "--few-shot", str(p["few_shot"]), "--out-dir", out_dir]
    out_dir.mkdir(parents=True, exist_ok=True)
    fc.run(cmd, log=ctx.stage_dir / f"{log_name}.log")
    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    audit = tr.need(summary, "id_audit", target)
    leaked = tr.need(audit, "target_entries_in_zero_shot_index", f"{target} id_audit")
    if leaked != 0:
        raise fc.StepFailed(f"id audit failed for {target}: {leaked} target entries in the zero-shot index")
    summary["held_out_mesh"] = target
    summary["pool_meshes"] = list(pool)
    summary["out_dir"] = str(out_dir)
    return summary


# -----------------------------------------------------------------------------
# Stage 1: assets and tool
# -----------------------------------------------------------------------------
def assets_stage(name: str = "assets") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 1: Mesh Assets & Tool Check")
        if not TOOL.is_file():
            raise fc.StepFailed(f"tool not built: {TOOL} (build it first; this flow never fakes a transfer)")
        meshes = {**CANONICAL_MESHES, **DRAGON_MESHES}
        missing = [n for n, pth in meshes.items() if not pth.is_file()]
        if missing:
            raise fc.StepFailed(f"mesh file(s) missing: {missing}")
        sha = {n: fc.sha256_file(pth) for n, pth in meshes.items()}
        for n, digest in sha.items():
            print(f"  {n:<24} sha256 {digest[:16]}...")
        return {"mesh_paths": {n: str(pth) for n, pth in meshes.items()},
                "mesh_sha256": sha,
                "tool_sha256": fc.sha256_file(TOOL)}

    return Stage(name, fn, "Verify the 5 LOMO meshes and the 4 dragon resolutions; hash them")


# -----------------------------------------------------------------------------
# Stage 2: datasets (idea-17 cache names; regenerated when the mesh hash differs)
# -----------------------------------------------------------------------------
def datasets_stage(name: str = "datasets") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 2: Datasets (shared cache with idea 17)")
        if ctx.dataset_override is not None:
            raise fc.StepFailed("--dataset is not supported: this flow uses the LOMO meshes and dragon group")
        p = ctx.p
        views, rays, seed = p["views"], p["rays"], p["seed"]
        DATASET_CACHE.mkdir(parents=True, exist_ok=True)
        mesh_paths, mesh_sha = ctx.out["mesh_paths"], ctx.out["mesh_sha256"]
        ds_paths: Dict[str, str] = {}
        ds_sha: Dict[str, str] = {}
        for mesh in needed_datasets(ctx.mode == "quick"):
            # Idea 17's cached files (the un-suffixed names) are NEVER overwritten by this flow.
            # If that name is absent, stale or from another mesh hash, this flow generates under
            # the distinct name "..._idea31.nospds" and reuses that on later runs.
            shared_name = DATASET_CACHE / f"{mesh}_v{views}_r{rays}_seed{seed}.nospds"
            own_name = DATASET_CACHE / f"{mesh}_v{views}_r{rays}_seed{seed}_idea31.nospds"
            if _cache_ok(shared_name, mesh_sha[mesh]):
                out_file = shared_name
                print(f"  {mesh}: reusing cached dataset {out_file.name}")
            elif _cache_ok(own_name, mesh_sha[mesh]):
                out_file = own_name
                print(f"  {mesh}: reusing idea-31 dataset {out_file.name}")
            else:
                out_file = own_name
                print(f"  {mesh}: generating {views} views, {rays} rays -> {out_file.name}")
                fc.run([fc.BIN / "nosp_datagen.exe", "--mesh", mesh_paths[mesh], "--out", out_file,
                        "--views", str(views), "--rays", str(rays), "--seed", str(seed)],
                       log=ctx.stage_dir / f"datagen_{mesh}.log")
                if not _cache_ok(out_file, mesh_sha[mesh]):
                    raise fc.StepFailed(f"generated dataset does not match the mesh hash: {out_file}")
            ds_paths[mesh] = str(out_file)
            ds_sha[mesh] = fc.sha256_file(out_file)
        return {"dataset_paths": ds_paths, "dataset_sha256": ds_sha}

    return Stage(name, fn, "Reuse or generate the idea-17 datasets (and dragon group)")


# -----------------------------------------------------------------------------
# Stage 3: descriptors (tool vs Python parity, z-scored distances)
# -----------------------------------------------------------------------------
def descriptors_stage(name: str = "descriptors") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 3: Descriptors (C++ vs idea-17 Python parity)")
        names = list(CANONICAL_MESHES)
        mesh_paths = ctx.out["mesh_paths"]
        tool_vecs: Dict[str, List[float]] = {}
        mismatches: List[str] = []
        for mesh in names:
            out_json = ctx.stage_dir / f"tool_descriptor_{mesh}.json"
            fc.run([TOOL, "descriptor", "--mesh", mesh_paths[mesh], "--out", out_json],
                   log=ctx.stage_dir / f"descriptor_{mesh}.log")
            rec = json.loads(out_json.read_text(encoding="utf-8"))
            vec = tr.need(rec, "descriptor", f"descriptor {mesh}")
            tool_vecs[mesh] = [float(x) for x in vec]
            py_vec = [float(x) for x in gd.extract_mesh_descriptors(Path(mesh_paths[mesh]))]
            mismatches += tr.descriptor_parity(mesh, tool_vecs[mesh], py_vec, DESCRIPTOR_TOL)
        if mismatches:
            raise fc.StepFailed("descriptor parity failed: " + "; ".join(mismatches))
        _, dist = tr.zscore_matrix(names, tool_vecs)
        dist_list = dist.tolist()
        md = tr.descriptor_markdown(names, tool_vecs, dist_list, DESCRIPTOR_TOL)
        (ctx.stage_dir / "descriptor_distances.md").write_text("# Descriptors\n\n" + md, encoding="utf-8")
        (ctx.stage_dir / "mesh_descriptors.json").write_text(json.dumps({
            "names": names, "descriptor_dim": tr.DESCRIPTOR_DIM, "parity_tolerance": DESCRIPTOR_TOL,
            "descriptor": tool_vecs, "distance_z24": dist_list}, indent=2), encoding="utf-8")
        return {"descriptors": tool_vecs, "distance_matrix": dist_list, "descriptor_md": md}

    return Stage(name, fn, "Tool 24D descriptors; parity with idea 17 (8D, 1e-5); distance matrix")


# -----------------------------------------------------------------------------
# Stage 4: leave-one-mesh-out transfer (5 folds)
# -----------------------------------------------------------------------------
def lomo_stage(name: str = "lomo") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 4: LOMO kNN transfer (5 folds)")
        p = ctx.p
        names = list(CANONICAL_MESHES)
        folds: List[Dict[str, Any]] = []
        provenance: List[Dict[str, Any]] = []
        for target in names:
            pool = [n for n in names if n != target]
            out_dir = ctx.stage_dir / f"fold_{target}"
            summary = _run_transfer(ctx, target, pool, p["k_mesh"], out_dir, f"fold_{target}")
            folds.append(summary)
            csv_path = out_dir / "predictions.csv"
            if not csv_path.is_file():
                raise fc.StepFailed(f"predictions.csv missing for fold {target}")
            zs = tr.arm(summary, "zero_shot")
            pool_sha = [ctx.out["dataset_sha256"][n] for n in pool]
            model_sha = tr.index_identity(pool_sha, p["k_mesh"], p["k"], p["eps"],
                                          ctx.out["tool_sha256"])
            provenance.append(tr.prediction_provenance(
                csv_path=csv_path, rows=tr.need(zs, "views", f"{target} zero_shot"),
                model_sha256=model_sha, train_sha256=pool_sha,
                eval_sha256=ctx.out["dataset_sha256"][target]))

        ctx.metrics.update({
            "zero_shot_eta_pooled_mean": tr.mean_of([tr.arm(f, "zero_shot")["eta_pooled"] for f in folds]),
            "zero_shot_mean_eta_mean": tr.mean_of([tr.arm(f, "zero_shot")["mean_eta"] for f in folds]),
            "zero_shot_cost_ratio_mean": tr.mean_of([tr.arm(f, "zero_shot")["cost_ratio"] for f in folds]),
            "zero_shot_regression_pct_mean": tr.mean_of([tr.arm(f, "zero_shot")["regression_pct"] for f in folds]),
            "few_shot_16_eta_pooled_mean": tr.mean_of([tr.arm(f, "few_shot_16")["eta_pooled"] for f in folds]),
        })
        return {"folds": folds, "prediction_provenance": provenance}

    return Stage(name, fn, "Five LOMO folds: zero-shot, few-shot 8/16/32, self, constant")


# -----------------------------------------------------------------------------
# Stage 5: dragon tessellation sanity (never gated)
# -----------------------------------------------------------------------------
def dragon_stage(name: str = "dragon_sanity") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 5: Dragon tessellation sanity (not gated)")
        target, pool, k_override = dragon_plan(ctx.mode == "quick")
        k_mesh = k_override if k_override is not None else ctx.p["k_mesh"]
        summary = _run_transfer(ctx, target, pool, k_mesh, ctx.stage_dir / f"transfer_{target}",
                                f"transfer_{target}")
        return {"dragon": {"target": target, "pool": pool, "k_mesh": k_mesh, "summary": summary}}

    return Stage(name, fn, "Dragon group: target res1 (full) / res3 (quick); reported, not gated")


# -----------------------------------------------------------------------------
# Stage 6: gate decision and report
# -----------------------------------------------------------------------------
def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        fc.banner("Stage 6: Gate Decision & Report")
        folds = ctx.out["folds"]
        dragon = ctx.out["dragon"]
        rows = []
        for f in folds:
            zs = tr.arm(f, "zero_shot")
            rows.append({"unit": f["held_out_mesh"],
                         "eta_pooled": tr.need(zs, "eta_pooled", f["held_out_mesh"]),
                         "cost_ratio": tr.need(zs, "cost_ratio", f["held_out_mesh"])})
        result = GATE_SPEC.evaluate(rows, expected=LOMO_FOLDS)

        p = ctx.p
        conclusion = (f"gate verdict {result.verdict}: {result.detail}. Zero-shot per-fold pooled eta: "
                      + ", ".join(f"{r['unit']} {r['eta_pooled']:.4f}" for r in rows)
                      + "; cost ratio: " + ", ".join(f"{r['unit']} {r['cost_ratio']:.4f}" for r in rows)
                      + ". Dragon sanity (not gated): " + f"{dragon['target']} zero-shot eta_pooled "
                      + f"{tr.arm(dragon['summary'], 'zero_shot')['eta_pooled']:.4f}, self "
                      + f"{tr.arm(dragon['summary'], 'self')['eta_pooled']:.4f}.")
        meta = {"gate_text": GATE_TEXT, "verdict": result.verdict, "passed": result.passed,
                "total": result.total, "detail": result.detail, "mode": ctx.mode, "views": p["views"],
                "rays": p["rays"], "seed": p["seed"], "k_mesh": p["k_mesh"], "k": p["k"],
                "eps": float(p["eps"]), "few_shot": p["few_shot"]}
        text = tr.render_report(
            meta=meta, descriptor_md=ctx.out["descriptor_md"], folds=folds, dragon=dragon,
            idea17=tr.read_idea17(IDEA17_VERDICT), idea17_path=IDEA17_VERDICT,
            gate_row=GATE_SPEC.unit_passes, conclusion=conclusion,
            few_shot_arms=few_shot_arm_names(ctx))

        stage_report = ctx.stage_dir / "knn_lomo_summary.md"
        stage_report.write_text(text, encoding="utf-8")
        if ctx.mode == "full":
            tracked = IDEA / "reports" / "knn_lomo_summary.md"
            tracked.parent.mkdir(parents=True, exist_ok=True)
            tracked.write_text(text, encoding="utf-8")
            report_rel = "reports/knn_lomo_summary.md"
        else:
            # Quick runs never overwrite the tracked full-mode report (rule 5).
            report_rel = ctx.stage_dir.relative_to(ctx.root).as_posix() + "/knn_lomo_summary.md"
        print(f"\nReport written to: {stage_report}")

        mean_eta_pooled = ctx.metrics["zero_shot_eta_pooled_mean"]
        note = (f"zero-shot eta_pooled mean over folds {mean_eta_pooled:.4f}, cost ratio mean "
                f"{ctx.metrics['zero_shot_cost_ratio_mean']:.4f}; dragon sanity (not gated) "
                f"target {dragon['target']}")
        return ctx.decide_gate(result, report=report_rel, note=note)

    return Stage(name, fn, "Evaluate the declared gate on the 5 folds; write the report")


PIPE = Pipeline(
    IDEA,
    gate=GATE_TEXT,
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(seed=1337, k_mesh=2, k=5, eps=1e-3, few_shot="8,16,32"),
        full=dict(views=80, rays=32),
        # Quick: 20 views cannot hold m=32 shots, so quick runs m in {8, 16} (16 stays: lomo reads it).
        quick=dict(views=20, rays=16, few_shot="8,16"),
    ),
    stages=[
        assets_stage(),
        datasets_stage(),
        descriptors_stage(),
        lomo_stage(),
        dragon_stage(),
        gate_stage(),
    ],
)

if __name__ == "__main__":
    PIPE.main()
