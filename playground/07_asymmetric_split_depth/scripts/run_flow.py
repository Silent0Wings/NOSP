"""
Idea 07 — asymmetric split depth (near side vs far side), declared on the shared
pipeline engine.

REBUILT 2026-10-09 on real measurements. The previous flow was voided under
PLAYGROUND_RULES.md rule 9: its audit numbers were invented (hard-coded
`near_advantage` 2.8/1.1) and its eval scored simulated model costs instead of
the model's own predictions. Every verdict that flow produced is VOID.

This flow replaces it with the approved measurement plan
(`.ignore/implementation/plan_asymmetric_split_depth_experiment.md`):

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]

  sweep  -> nosp_depth_budget_sweep: for every view, build every (dNear, dFar) in
            {0..3}^2 view-optimized-level tree (mode A) and every per-side SAH
            granularity pair (mode B); every tree is scored by
            ViewpointMetricProfiler on the frozen metric; every row carries a
            symmetric equal-budget reference. No simulated costs anywhere.
  summary -> PASS/FAIL taken from the sweep's computed verdict (never re-derived
            here with different arithmetic).

Gate (fixed in README.md before the first run, and it does not move):
  per plan section 5 — asymmetric budgets are useful only if, at equal
  plane/node budget, some asymmetric setting beats the best symmetric setting
  by >= 1 % mean C/C_SAH on >= 2 of 6 shells, on the bunny AND at least one
  contrasting mesh, with the build-time increase reported alongside.
"""
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common as fc  # noqa: E402
from pipeline import GateFailed, Params, Pipeline, Stage  # noqa: E402

SWEEP_BIN = "nosp_depth_budget_sweep.exe"

# The plan's full grid (section 1.4): 6 shells, >= 256 directions, modes A and B,
# on the bunny plus two contrasting meshes. Quick is a smoke grid only
# (PLAYGROUND_RULES.md rule 5): 2 shells x 16 directions, mode A.
MESHES = ["bunny", "elongated_diagonal", "high_depth_complexity"]

# Decision gate thresholds (plan section 5; fixed, not tuned to results).
GATE_GAIN_PCT = 1.0
GATE_PASSING_SHELLS = 2


def sweep_preflight(exe: Path, stage_dir: Path) -> str:
    """The binary must exist and document the flags this flow drives."""
    if not exe.is_file():
        raise fc.StepFailed(
            f"sweep: the tool binary is missing: {exe} (expected after a Release build of "
            f"nosp_depth_budget_sweep). The flow cannot fabricate these numbers itself.")
    proc = fc.run([exe, "--help"], log=stage_dir / "sweep_help.txt", ok_codes=(0, 1, 2))
    text = (proc.stdout or "") + (proc.stderr or "")
    if not text.strip():
        raise fc.StepFailed(f"sweep: {exe.name} --help printed nothing")
    return text


def run_sweep(ctx):
    """Run nosp_depth_budget_sweep once per mesh; keep every mesh's output dir."""
    exe = fc.BIN / SWEEP_BIN
    help_text = sweep_preflight(exe, ctx.stage_dir)
    documented = set(re.findall(r"--[a-z0-9][a-z0-9-]*", help_text))
    required = ["--out", "--shells", "--directions", "--mode"]
    missing = [f for f in required if f not in documented]
    if missing:
        raise fc.StepFailed(
            f"sweep: {exe.name} --help does not document {missing}; this flow programs against "
            f"the documented interface. Help text: {ctx.stage_dir / 'sweep_help.txt'}")

    p = ctx.p
    mesh_flag = "--mesh" if "--mesh" in documented else "--meshes"
    if mesh_flag not in documented:
        raise fc.StepFailed(f"sweep: no mesh flag documented by {exe.name}")

    out_root = ctx.stage_dir / "sweep"
    per_mesh = {}
    for mesh in MESHES:
        out = out_root / mesh
        cmd = [exe, mesh_flag, mesh,
               "--shells", str(p["shells"]),
               "--directions", str(p["directions"]),
               "--mode", str(p["mode"]),
               "--seed", str(p["sweep_seed"]),
               "--out", str(out)]
        fc.run(cmd, log=ctx.stage_dir / f"sweep_{mesh}.log")
        for candidate in (out / "verdict.json", out_root / mesh / "report.json"):
            if candidate.is_file():
                per_mesh[mesh] = json.loads(candidate.read_text(encoding="utf-8"))
                break
        if mesh not in per_mesh:
            report = out / "report.md"
            if not report.is_file():
                raise fc.StepFailed(
                    f"sweep: {mesh}: no verdict.json or report.md under {out}; "
                    f"the gate cannot be decided from the tool's stdout")
            per_mesh[mesh] = {"_report_md": report.read_text(encoding="utf-8")}

    return {"sweep_dir": str(out_root), "per_mesh": per_mesh}


def _mesh_verdict(data) -> dict:
    """Pull the computed gate fields out of one mesh's verdict payload."""
    if "_report_md" in data:  # fallback: parse the report's verdict section
        text = data["_report_md"]
        gain = re.search(r"best\s+(?:asymmetric\s+)?gain[^|\n]*\|\s*([\d.]+)\s*%", text, re.IGNORECASE)
        shells = re.search(r"passing shells[^|\n]*\|\s*(\d+)\s*/", text, re.IGNORECASE)
        passed = re.search(r"verdict[^|\n]*\|\s*(PASS|FAIL|USEFUL|NOT USEFUL)", text, re.IGNORECASE)
        return {
            "gatePassed": bool(passed and passed.group(1).upper() in ("PASS", "USEFUL")),
            "bestGainPct": float(gain.group(1)) if gain else float("nan"),
            "passingShells": int(shells.group(1)) if shells else 0,
        }
    return {
        "gatePassed": bool(data.get("gatePassed")),
        "bestGainPct": float(data.get("bestGainPct", float("nan"))),
        "passingShells": int(data.get("passingShells", 0)),
    }


def summary(ctx):
    """Combine the per-mesh computed verdicts into the flow verdict (plan section 5)."""
    per_mesh = ctx.out["per_mesh"]
    rows = []
    for mesh in MESHES:
        v = _mesh_verdict(per_mesh[mesh])
        rows.append((mesh, v))
        ctx.metrics[f"gain_pct_{mesh}"] = round(v["bestGainPct"], 3)
        ctx.metrics[f"passing_shells_{mesh}"] = v["passingShells"]

    lines = [f"{ctx.idea.name} — asymmetric split depth gate summary ({ctx.mode} run)", "",
             f"sweep: `{ctx.out['sweep_dir']}'  ",
             f"gate: asymmetric beats best symmetric by >= {GATE_GAIN_PCT} % mean C/C_SAH at equal "
             f"budget on >= {GATE_PASSING_SHELLS}/6 shells, on the bunny AND >= 1 contrasting mesh", "",
             "| mesh | best asymmetric gain (%) | passing shells | computed verdict |", "|---|---:|---:|---|"]
    passed_meshes = 0
    for mesh, v in rows:
        lines.append(f"| {mesh} | {v['bestGainPct']:.3f} | {v['passingShells']}/6 | "
                     f"{'useful' if v['gatePassed'] else 'not useful'} |")
        if v["gatePassed"]:
            passed_meshes += 1
    lines.append("")

    bunny_ok = rows[0][1]["gatePassed"]
    contrasting_ok = passed_meshes - (1 if bunny_ok else 0) >= 1
    useful = bunny_ok and contrasting_ok
    lines.append(f"**Verdict: {'PASS' if useful else 'FAIL'} — asymmetric budgets are "
                 f"{'USEFUL at equal budget (plan section 5 met)' if useful else 'NOT useful at equal "
                 f"budget (negative result, idea closed per plan section 5)'}**")

    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    if not useful and not any(v["gatePassed"] for _, v in rows):
        raise GateFailed("computed verdict: no mesh shows an equal-budget asymmetric win "
                         "(measured negative result)", dict(ctx.metrics))
    return ctx.decide("PASS" if useful else "FAIL",
                      passed=passed_meshes, total=len(rows),
                      report=report.relative_to(ctx.root).as_posix(),
                      detail="plan section 5 decision gate, computed by nosp_depth_budget_sweep")


PIPE = Pipeline(
    IDEA,
    gate=(f"computed by nosp_depth_budget_sweep (plan section 5): at equal plane/node budget, some "
          f"asymmetric setting beats the best symmetric setting by >= {GATE_GAIN_PCT} % mean C/C_SAH "
          f"on >= {GATE_PASSING_SHELLS}/6 shells, on the bunny and >= 1 contrasting mesh, build time "
          f"reported alongside"),
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", sweep_seed=1337, mode="both"),
        full=dict(directions=256),
        quick=dict(directions=16, shells="1,2", mode="A"),
    ),
    stages=[
        Stage("sweep", run_sweep, "nosp_depth_budget_sweep per mesh: real (dNear,dFar) and "
                                  "granularity sweep with equal-budget symmetric references"),
        Stage("summary", summary, "gate_summary.md + PASS/FAIL from the computed verdicts"),
    ],
)

if __name__ == "__main__":
    PIPE.main()
