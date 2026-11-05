"""
Idea 37 -- per-instance view bucket (one shared bucket of 12 view-optimized trees; each instance picks by its own angle).
Plan: .ignore/implementation/plan_per_instance_view_bucket.md (Stage 3 Items 2-3).

  run_all.bat             full run: pivb_build per mesh, pivb_bench on H01-H06, the declared gate.
  run_all.bat --quick     smoke run: H01 with 16 instances, one path, reduced search. Wiring only, never a verdict.
  run_all.bat --list      list the stages

Stages (the engine numbers the output folders 01_bucket ... 03_gate):

  bucket   pivb_build per mesh, from the mesh alone. Missing binary or mesh -> Incomplete
  bench    pivb_bench over the scenes: all seven entrants on identical frames. Parity miss -> StepFailed
  gate     the one deciding stage + reports/summary.md

Every number that reaches the gate is read from a binary's output (the counted two-level kernels on real meshes).
Python only pools those numbers (PLAYGROUND_RULES.md rule 9). No random numbers, no stand-ins.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA.parent / "_shared"))
import flow_common as fc  # noqa: E402
import stages as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

BUILD_EXE = "pivb_build.exe"
BENCH_EXE = "pivb_bench.exe"
SCENES = IDEA / "configs" / "scenes.json"
POLICY = IDEA / "configs" / "policy.json"
EVIDENCE_DIR = fc.REPO / ".ignore" / "benchmark_results" / "per_instance_view_bucket"
ENTRANTS = ("E0", "E1", "E2", "E3", "E4", "C1", "C2")
ENTRANT_ROLE = {"E0": "gate baseline: one static SAH tree", "E1": "gated entrant: camera direction + hysteresis",
                "E2": "reported: camera direction + keep cone", "E3": "reported: camera direction, nearest",
                "E4": "reported: per-ray nearest (ray only)", "C1": "gated control: best single variant",
                "C2": "reported control: random fixed variant"}
REVIEW_C2_NEAR_E1 = 0.01           # E1 within 1 % of C2 -> REVIEW note; never changes the verdict
PROVISIONAL = "Provisional: the owner has not confirmed this gate."

# ---- the gate, declared in code before any result exists (PLAYGROUND_RULES.md rule 4) ------------------
GATE = ("PASS when, on the held-out scenes H01 to H06, per-instance camera-selected variants with hysteresis (E1) "
        "reduce the mean composite ray cost versus one static SAH tree shared by all instances (E0) by at least 5 % "
        "pooled over the six scenes and versus the best single variant shared by all instances (C1) by at least 1 % "
        "pooled over the six scenes, and on every held-out scene E1's mean composite ray cost and mean culling cost "
        "are each no more than 1 % worse than E0.")
GATE_SPEC = GateSpec(
    quantifier="every", unit="held-out scene",
    criteria=(Criterion("pooled_ray_reduction", ">=", 0.05),
              Criterion("pooled_ray_reduction_vs_c1", ">=", 0.01),
              Criterion("ray_worse_frac", "<=", 0.01),
              Criterion("cull_worse_frac", "<=", 0.01)),
    quantifier_phrase="on every held-out scene", min_units=6,
    baseline="E0 static SAH (BuildDefaultSAH, one tree shared by all instances)",
    baseline_nested=True,   # a variant's search can return {Sah, alpha 0, leaf 4}, which IS the static tree
    model_scored=False,
    notes="pooled_ray_reduction = 1 - sum(E1 C_ray) / sum(E0 C_ray), repeated on every row; "
          "pooled_ray_reduction_vs_c1 = 1 - sum(E1 C_ray) / sum(C1 C_ray), repeated on every row; "
          "ray_worse_frac / cull_worse_frac = E1 / E0 - 1 per scene.")


# ---- helpers ------------------------------------------------------------------------------------------------

def _load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise fc.StepFailed(f"missing {path.name}: the binary wrote no such file")
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _digest(path: Path) -> str:
    return fc.sha256_file(path) if path.is_file() else ""


def _num(text: str) -> float:
    """A cell of bench.csv; an empty cell (not applicable) is NaN and fails any criterion that reads it."""
    return float(text) if text != "" else float("nan")


def _ratio(num: float, den: float) -> float:
    return num / den - 1.0 if den > 0 and math.isfinite(num) else float("nan")


def _pct(v: float) -> str:
    return "n/a" if not math.isfinite(v) else f"{100.0 * v:+.2f} %"


def _f(v: float, nd: int = 1) -> str:
    return "n/a" if not math.isfinite(v) else f"{v:.{nd}f}"


def _scene_ids(mode: str) -> List[str]:
    return list(_load_json(POLICY)[mode]["scenes"])


def _scene_specs(mode: str) -> List[Dict[str, Any]]:
    ids = _scene_ids(mode)
    by_id = {s["id"]: s for s in _load_json(SCENES)["scenes"]}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise fc.StepFailed(f"policy names scenes that scenes.json does not have: {missing}")
    return [by_id[i] for i in ids]


def _meshes(mode: str) -> Dict[str, Tuple[str, str]]:
    """mesh name -> (path, sha256). Only these two fields of a scene reach pivb_build, which never opens scenes.json."""
    out: Dict[str, Tuple[str, str]] = {}
    for s in _scene_specs(mode):
        out[s["mesh"]] = (s["path"], s["sha256"])
    return out


# ---- 01 bucket ------------------------------------------------------------------------------------------------

def bucket_stage(name: str = "bucket") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(BUILD_EXE, "per-instance-view-bucket (pivb_build)")
        S.require_binary(BENCH_EXE, "per-instance-view-bucket (pivb_bench)")
        p = ctx.p
        meshes = _meshes(ctx.mode)
        missing = [m for m, (path, _sha) in meshes.items() if not (fc.REPO / path).is_file()]
        if missing:
            raise Incomplete(f"mesh file(s) missing for {missing}; a stand-in mesh is never used (rule 9)")
        reports: Dict[str, Any] = {}
        for mesh, (path, sha) in meshes.items():
            out = ctx.stage_dir / mesh
            proc = fc.run([exe, "--mesh", path, "--sha256", sha, "--grid-m", p["grid_m"], "--shells", p["shells"],
                           "--directions", p["directions"], "--seed", p["seed"], "--search", p["search"], "--out", out],
                          cwd=fc.REPO, log=ctx.stage_dir / f"{mesh}.log", ok_codes=(0, 5))
            if proc.returncode == 5:
                raise fc.StepFailed(f"pivb_build exit 5 on {mesh}: a variant differs from brute force; the numbers "
                                    f"are not trustworthy (see {mesh}.log)")
            for f in ("bucket.json", "view_table.csv", "build_report.json"):
                if not (out / f).is_file():
                    raise fc.StepFailed(f"pivb_build wrote no {f} for {mesh}")
            reports[mesh] = _load_json(out / "build_report.json")
        ctx.metrics["ceiling_gain_mean"] = sum(r["ceiling_gain"] for r in reports.values()) / len(reports)
        return {"buckets_dir": str(ctx.stage_dir), "build_reports": reports}
    return Stage(name, fn, "pivb_build per mesh: 12 searched variants, view table, keep cones, best single variant, parity")


# ---- 02 bench -------------------------------------------------------------------------------------------------

def bench_stage(name: str = "bench") -> Stage:
    def fn(ctx: Context):
        exe = S.require_binary(BENCH_EXE, "per-instance-view-bucket (pivb_bench)")
        out = ctx.stage_dir / "bench"
        proc = fc.run([exe, "--scenes", SCENES, "--buckets", ctx.out["buckets_dir"], "--policy", POLICY,
                       "--mode", ctx.mode, "--out", out],
                      cwd=fc.REPO, log=ctx.stage_dir / "bench.log", ok_codes=(0, 5))
        if proc.returncode == 5:
            raise fc.StepFailed("pivb_bench exit 5: oracle parity below 100 % (closest hit or culled set differs "
                                "from brute force); the numbers are not trustworthy (see bench.json)")
        for f in ("bench.csv", "bench.json", "bench.md", "bench_timing.json"):
            if not (out / f).is_file():
                raise fc.StepFailed(f"pivb_bench wrote no {f}")
        return {"bench_dir": str(out)}
    return Stage(name, fn, "pivb_bench: E0-E4, C1, C2 on identical frames along the scripted paths, oracle parity")


# ---- 03 gate (the deciding stage) -----------------------------------------------------------------------------

class Bench:
    """Index over bench.csv: per (scene, entrant, path)."""

    def __init__(self, rows: List[Dict[str, str]]):
        self.rows = {(r["scene"], r["entrant"], r["path"]): r for r in rows}

    def val(self, scene: str, entrant: str, col: str, path: str = "all") -> float:
        r = self.rows.get((scene, entrant, path))
        if r is None:
            raise fc.StepFailed(f"bench.csv has no row for {entrant} on {scene} ({path})")
        return _num(r[col])


def _gate_rows(B: Bench, scenes: Sequence[str]) -> Tuple[List[Dict[str, Any]], Dict[str, float]]:
    sums = {e: sum(B.val(s, e, "c_ray") for s in scenes) for e in ENTRANTS}
    pooled_e0 = 1.0 - sums["E1"] / sums["E0"] if sums["E0"] > 0 else float("nan")
    pooled_c1 = 1.0 - sums["E1"] / sums["C1"] if sums["C1"] > 0 else float("nan")
    rows = [{"unit": s, "pooled_ray_reduction": pooled_e0, "pooled_ray_reduction_vs_c1": pooled_c1,
             "ray_worse_frac": _ratio(B.val(s, "E1", "c_ray"), B.val(s, "E0", "c_ray")),
             "cull_worse_frac": _ratio(B.val(s, "E1", "c_cull"), B.val(s, "E0", "c_cull"))} for s in scenes]
    return rows, {"pooled_e0": pooled_e0, "pooled_c1": pooled_c1,
                  "e1_vs_c2": _ratio(sums["E1"], sums["C2"]), **{f"sum_{e}": sums[e] for e in ENTRANTS}}


def _reading(pooled_e0: float, pooled_c1: float, verdict: str) -> str:
    """How to read the verdict, written before any result (plan Stage 3 Item 3)."""
    if verdict == "PASS":
        return ("PASS: per-instance view choice is supported on these counted workloads, at the memory cost reported "
                "below. The gate does not cap memory.")
    if pooled_e0 >= 0.05 and pooled_c1 < 0.01:
        return ("E1 beats E0 by 5 % but not C1 by 1 %: FAIL. The gain comes from a generally better tree, not from "
                "per-instance view choice, so that one tree is the useful finding and storing 12 is not justified.")
    return "FAIL: see the failing criteria above; the controls and the view table below say what caused it."


def gate_stage(name: str = "gate") -> Stage:
    def fn(ctx: Context):
        scenes = _scene_ids(ctx.mode)
        bench_dir = Path(ctx.out["bench_dir"])
        rows = _read_csv(bench_dir / "bench.csv")
        bj = _load_json(bench_dir / "bench.json")
        timing = _load_json(bench_dir / "bench_timing.json")
        par = bj.get("parity_total") or {}
        if not par.get("full") or not par.get("ray_n") or not par.get("cull_n"):
            raise fc.StepFailed(f"oracle parity {par}: not 100 %, or nothing was checked")
        if sum(int(sc["oracle_ray_hits"]) for sc in bj["scenes"]) == 0:
            raise fc.StepFailed("no sampled parity ray hit anything, so the ray oracle checked nothing")
        B = Bench(rows)
        g_rows, g = _gate_rows(B, scenes)
        result = GATE_SPEC.evaluate(g_rows, expected=len(scenes))

        review: List[str] = []
        if ctx.mode == "full" and abs(g["e1_vs_c2"]) <= REVIEW_C2_NEAR_E1:
            review.append("REVIEW: E1 is within 1 % of C2 (random fixed variant): the angle mapping adds nothing.")
        reports = ctx.out["build_reports"]
        low_ceiling = [m for m, r in reports.items() if float(r["ceiling_gain"]) < 0.01]
        if ctx.mode == "full" and low_ceiling:
            review.append(f"REVIEW: the view-table ceiling is below 1 % on {low_ceiling}: these meshes have no view "
                          "dependence to exploit, whatever the selection rule.")

        def put(key: str, value: float) -> None:
            if math.isfinite(value):
                ctx.metrics[key] = float(value)

        put("pooled_ray_reduction_e1_vs_e0", g["pooled_e0"])
        put("pooled_ray_reduction_e1_vs_c1", g["pooled_c1"])
        put("pooled_ray_e1_vs_c2", g["e1_vs_c2"])

        # ---- report ----
        report = ctx.stage_dir / "reports" / "summary.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        lines: List[str] = [f"# Idea 37 summary ({ctx.mode} run): per-instance view bucket", ""]
        if ctx.mode == "full":
            lines += [f"**Verdict (declared gate): {result.verdict}.** {result.detail}", "", PROVISIONAL, "",
                      _reading(g["pooled_e0"], g["pooled_c1"], result.verdict), ""]
        else:
            lines += ["**Verdict:** not stated. A quick run is a smoke test of the wiring (rule 5), never a result.", ""]
        lines += [f"Gate: {GATE}", "",
                  "A flip performs no box or triangle test and adds nothing to the count; every frame served by a "
                  "non-ideal variant pays its measured extra tests. Draw time and early-Z are neither measured nor claimed.", "",
                  "## Gated scenes (mean over path frames)", "",
                  "| scene | E1 C_ray | E0 C_ray | C1 C_ray | E1 vs E0 ray | E1 vs E0 cull | row meets every criterion |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for r in g_rows:
            s = r["unit"]
            lines.append(f"| {s} | {_f(B.val(s, 'E1', 'c_ray'))} | {_f(B.val(s, 'E0', 'c_ray'))} | "
                         f"{_f(B.val(s, 'C1', 'c_ray'))} | {_pct(r['ray_worse_frac'])} | {_pct(r['cull_worse_frac'])} | "
                         f"{'yes' if GATE_SPEC.unit_passes(r) else 'no'} |")
        lines += ["", f"Pooled ray reduction (ratio of sums): E1 vs E0 {100.0 * g['pooled_e0']:.2f} % (gate needs >= 5 %); "
                      f"E1 vs C1 {100.0 * g['pooled_c1']:.2f} % (gate needs >= 1 %); E1 vs C2 {_pct(g['e1_vs_c2'])}.", ""]

        lines += ["## All entrants (mean over path frames)", "",
                  "| scene | entrant | role | C_ray | top level | local level | C_cull | top level | local level | "
                  "flips per instance frame | groups per frame |", "|---|---|---|" + "---:|" * 8]
        for s in scenes:
            for e in ENTRANTS:
                lines.append(f"| {s} | {e} | {ENTRANT_ROLE[e]} | {_f(B.val(s, e, 'c_ray'))} | {_f(B.val(s, e, 'c_ray_top'))} | "
                             f"{_f(B.val(s, e, 'c_ray_local'))} | {_f(B.val(s, e, 'c_cull'))} | {_f(B.val(s, e, 'c_cull_top'))} | "
                             f"{_f(B.val(s, e, 'c_cull_local'))} | {_f(B.val(s, e, 'flips_per_instance_frame'), 5)} | "
                             f"{_f(B.val(s, e, 'groups_per_frame'), 2)} |")
        lines.append("")

        select_ms = {(sc["id"], e["id"]): e.get("select_ms_per_frame") for sc in timing.get("scenes", [])
                     for e in sc.get("entrants", [])}
        lines += ["## Selection time (ms per frame; wall clock, reported, never gated)", "",
                  "| scene | E1 | E2 | E3 | C1 | C2 |", "|---|---:|---:|---:|---:|---:|"]
        for s in scenes:
            cells = [_f(float(select_ms.get((s, e)) or float("nan")), 4) for e in ("E1", "E2", "E3", "C1", "C2")]
            lines.append(f"| {s} | " + " | ".join(cells) + " |")
        lines.append("")

        lines += ["## Memory (bytes, from measured sizes)", "",
                  "| scene | instances | bucket (12 trees) | one tree | N x one tree | instances | top-level tree |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for sc in bj["scenes"]:
            lines.append(f"| {sc['id']} | {sc['instances']} | {sc['bucket_bytes']} | {sc['one_tree_bytes']} | "
                         f"{sc['n_times_one_tree_bytes']} | {sc['instance_bytes']} | {sc['top_tree_bytes']} |")
        lines.append("")

        lines += ["## Variant histogram of E1 (instance-frames per variant)", "",
                  "| scene | " + " | ".join(str(k) for k in range(12)) + " |", "|---|" + "---:|" * 12]
        for sc in bj["scenes"]:
            e1 = next(e for e in sc["entrants"] if e["id"] == "E1")
            lines.append(f"| {sc['id']} | " + " | ".join(str(v) for v in e1["variant_histogram"]) + " |")
        lines.append("")

        lines += ["## View table per mesh (mesh-only directions, reported only)", "",
                  "| mesh | ceiling gain | nearest gain | best-single gain | nearest regret | gain at normal | gain at cell edge | "
                  "antipodal diff | antipodal regret | best single |", "|---|" + "---:|" * 9]
        for m, r in reports.items():
            lines.append(f"| {m} | {_pct(r['ceiling_gain'])} | {_pct(r['nearest_gain'])} | {_pct(r['best_single_gain'])} | "
                         f"{_pct(r['nearest_regret'])} | {_pct(r['mean_gain_at_normal'])} | {_pct(r['mean_gain_at_cell_edge'])} | "
                         f"{_pct(r['antipodal_diff'])} | {_pct(r['antipodal_regret'])} | {r['best_single_variant']} |")
        lines.append("")
        lines += ["A near-zero ceiling means the mesh has no view dependence to exploit, whatever the selection rule. "
                  "Antipodal numbers say whether 6 stored trees might serve 12 cells.", ""]

        lines += ["## Parity", "",
                  f"- two-level oracle: ray {par.get('ray_ok')}/{par.get('ray_n')}, cull {par.get('cull_ok')}/{par.get('cull_n')}",
                  "- oracle ray hits per scene (the check is not vacuous): "
                  + ", ".join(f"{sc['id']} {sc['oracle_ray_hits']}" for sc in bj["scenes"]), ""]
        for m, r in reports.items():
            bp = r["parity"]
            lines.append(f"- {m} bucket: ray {bp['ray_ok']}/{bp['ray_n']} ({bp['ray_hits']} oracle hits), "
                         f"cull {bp['cull_ok']}/{bp['cull_n']}, {r['refused_candidates']} refused candidates")
        lines += ["", "## Review notes", ""] + ([f"- {n}" for n in review] or ["- none"]) + [""]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")

        if ctx.mode == "full":
            EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
            for src in (report, bench_dir / "bench.csv", bench_dir / "bench.md", bench_dir / "bench.json"):
                shutil.copyfile(src, EVIDENCE_DIR / src.name)
            for m in reports:
                mesh_dir = Path(ctx.out["buckets_dir"]) / m
                for f in ("bucket.json", "view_table.csv", "build_report.json"):
                    shutil.copyfile(mesh_dir / f, EVIDENCE_DIR / f"{m}_{f}")
        note = "; ".join([PROVISIONAL] + review)
        return {**ctx.decide_gate(result, report=f"{ctx.stage_dir.name}/reports/summary.md", note=note),
                "summary_report": str(report), "gate_rows": g_rows}
    return Stage(name, fn, "declared gate over the held-out scenes (GateSpec) + reports/summary.md")


# ---- pipeline declaration -------------------------------------------------------------------------------------

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    gate_spec=GATE_SPEC,
    params=Params(
        # The configs are inputs of every stage; a changed file must invalidate the resume state.
        common=dict(shells="1,2,4", seed=37, scenes_sha256=_digest(SCENES), policy_sha256=_digest(POLICY)),
        full=dict(grid_m=32, directions=256, search="full"),
        quick=dict(grid_m=16, directions=64, search="quick"),
    ),
    stages=[bucket_stage(), bench_stage(), gate_stage()],
)

if __name__ == "__main__":
    PIPE.main()
