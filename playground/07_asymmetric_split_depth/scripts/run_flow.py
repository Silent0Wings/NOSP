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
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Incomplete, Params, Pipeline, Stage  # noqa: E402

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
        # A missing tool is INCOMPLETE (exit 3), never ERROR: no gate decision exists yet.
        raise Incomplete(
            f"sweep: the tool binary is missing: {exe} (expected after a Release build of "
            f"nosp_depth_budget_sweep; no source or CMake target exists yet). The flow cannot "
            f"fabricate these numbers itself.")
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
    required = ["--out", "--shells", "--directions", "--mode", "--report"]
    missing = [f for f in required if f not in documented]
    if missing:
        raise fc.StepFailed(
            f"sweep: {exe.name} --help does not document {missing}; this flow programs against "
            f"the documented interface. Help text: {ctx.stage_dir / 'sweep_help.txt'}")

    p = ctx.p
    mesh_flag = "--mesh" if "--mesh" in documented else "--meshes"
    if mesh_flag not in documented:
        raise fc.StepFailed(f"sweep: no mesh flag documented by {exe.name}")
    # The mesh names are the tool's, not ours: every name this flow drives must appear in --help.
    unlisted = [m for m in MESHES if not re.search(rf"\b{re.escape(m)}\b", help_text)]
    if unlisted:
        raise fc.StepFailed(
            f"sweep: {exe.name} --help does not list mesh(es) {unlisted}; MESHES must match the tool")

    out_root = ctx.stage_dir / "sweep"
    per_mesh = {}
    for mesh in MESHES:
        out = out_root / mesh
        cmd = [exe, mesh_flag, mesh,
               "--shells", str(p["shells"]),
               "--directions", str(p["directions"]),
               "--mode", str(p["mode"]),
               "--report",
               "--out", str(out)]
        fc.run(cmd, log=ctx.stage_dir / f"sweep_{mesh}.log")
        # The gate is decided from the tool's JSON only. Prose (report.md) and stdout are never parsed.
        candidate = next((c for c in (out / "verdict.json", out / "report.json") if c.is_file()), None)
        if candidate is None:
            raise fc.StepFailed(
                f"sweep: {mesh}: no verdict.json or report.json under {out}; "
                f"the gate cannot be decided without the tool's JSON")
        per_mesh[mesh] = json.loads(candidate.read_text(encoding="utf-8"))

    return {"sweep_dir": str(out_root), "per_mesh": per_mesh}


REQUIRED_GATE_KEYS = ("gatePassed", "bestGainPct", "passingShells", "buildTimeIncreasePct")


def _mesh_verdict(data) -> dict:
    """Read the computed gate fields from one mesh's sweep JSON. No prose fallback."""
    missing = [k for k in REQUIRED_GATE_KEYS if k not in data]
    if missing:
        raise fc.StepFailed(f"sweep JSON lacks required gate key(s) {missing}")
    empty = [k for k in REQUIRED_GATE_KEYS if data[k] is None]
    if empty:
        raise fc.StepFailed(f"sweep measured no exact-budget asymmetric cell: {empty} are null")
    return {
        "gatePassed": bool(data["gatePassed"]),
        "bestGainPct": float(data["bestGainPct"]),
        "passingShells": int(data["passingShells"]),
        "buildTimeIncreasePct": float(data["buildTimeIncreasePct"]),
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
    for mesh, v in rows:
        lines.append(f"| {mesh} | {v['bestGainPct']:.3f} | {v['passingShells']}/6 | "
                     f"{'useful' if v['gatePassed'] else 'not useful'} |")
    lines.append("")

    result = GATE_SPEC.evaluate([{"unit": mesh, "gatePassed": bool(v["gatePassed"])}
                                 for mesh, v in rows])
    useful = result.verdict == "PASS"
    meaning = ("USEFUL at equal budget (plan section 5 met)" if useful else
               "NOT useful at equal budget (negative result, idea closed per plan section 5)")
    lines.append(f"**Verdict: {'PASS' if useful else 'FAIL'} — asymmetric budgets are {meaning}**")

    report = ctx.stage_dir / "gate_summary.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(),
                           note="per-mesh verdicts computed by nosp_depth_budget_sweep (plan section 5)")


# The flow verdict over the per-mesh verdicts the C++ sweep computed: the bunny must
# be useful, and at least one contrasting mesh too.
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=1, unit="mesh",
    criteria=(Criterion("gatePassed", ">=", 1),),
    quantifier_phrase="on the bunny and >= 1 contrasting mesh",
    required_units=("bunny",), min_units=len(MESHES),
    baseline="best symmetric setting at equal plane/node budget", min_seeds_full=1)


PIPE = Pipeline(
    IDEA,
    gate=(f"computed by nosp_depth_budget_sweep (plan section 5): at equal plane/node budget, some "
          f"asymmetric setting beats the best symmetric setting by >= {GATE_GAIN_PCT} % mean C/C_SAH "
          f"on >= {GATE_PASSING_SHELLS}/6 shells, on the bunny and >= 1 contrasting mesh, build time "
          f"reported alongside"),
    gate_spec=GATE_SPEC,
    params=Params(
        common=dict(shells="0.4,0.6,1,2,4,8", mode="both"),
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
