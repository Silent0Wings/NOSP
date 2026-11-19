"""
Idea 14 - per-view structure selection (plan_per_view_structure_selection.md, Stage 3 row E),
declared on the shared pipeline engine (PLAYGROUND_RULES.md rule 8).

  01_poses   nosp_datagen --dump-poses: the ONE pose generator (same orbit flags as idea 03:
             1000 directions x 6 distance shells; quick = 32 directions)
  02_select  nosp_structsel: every pose traced through every entrant by the counted kernel
             -> structures.nospstruct + entrants.csv
  03_report  stage_report.build_report: entrant table, winner histogram, view-dependence index,
             oracle gain, grid variants, and the plain-language answer -> structure_selection_bunny.md
  04_gate    G1 + G2 through GateSpec (stage_report.G1_SPEC); the index is a finding, not a gate

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
import math
import os
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
_scripts = IDEA / "scripts"
for _p in (_shared, _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import stage_report as R  # noqa: E402
import stages as S  # type: ignore # noqa: E402
from nosp_struct_schema import STATUS_OK, read_nospstruct, summarize  # noqa: E402
from pipeline import Params, Pipeline, Stage  # type: ignore # noqa: E402

SHELLS = "0.4,0.6,1,2,4,8"       # the distance shells idea 03 uses (family_root PARAMS)
DATAGEN_SEED = 1337
# nosp_structsel rays per view: full 64 x 64, quick 32 x 32 (clamped [8,128] by the tool).
# The sidecar is thread-invariant, so the thread count only changes wall time.
THREADS = max(1, os.cpu_count() or 1)
BUCKET, DEPTH, BINS, CT, CI = 8, 12, 16, 1.0, 1.2


def _finite(x) -> bool:
    return x is not None and math.isfinite(float(x))


def poses() -> Stage:
    def fn(ctx):
        exe = S.require_binary("nosp_datagen.exe", "nosp_datagen --dump-poses (pose generator)")
        p = ctx.p
        csv = ctx.stage_dir / "poses.csv"
        fc.run([exe, "--dump-poses", csv, "--views", str(p["views"]),
                "--radius-scales", p["shells"], "--seed", str(p["datagen_seed"])],
               log=ctx.stage_dir / "dump_poses.log")
        if not csv.is_file():
            raise fc.StepFailed(f"nosp_datagen wrote no pose list at {csv}")
        rows = [ln for ln in csv.read_text(encoding="utf-8").splitlines()
                if ln and not ln.startswith("#") and not ln.startswith("index")]
        want = int(p["views"]) * len(p["shells"].split(","))
        if len(rows) != want:
            raise fc.StepFailed(f"pose list has {len(rows)} poses, expected {want} "
                                f"({p['views']} directions x {len(p['shells'].split(','))} shells)")
        ctx.metrics["poses"] = len(rows)
        return {"poses": str(csv)}
    return Stage("poses", fn, "nosp_datagen --dump-poses (1000 x 6 shells full; 32 views quick)")


def select() -> Stage:
    def fn(ctx):
        exe = S.require_binary("nosp_structsel.exe", "nosp_structsel (plan_per_view_structure_selection.md)")
        p = ctx.p
        out = ctx.stage_dir
        fc.run([exe, "--poses", ctx.out["poses"], "--out", out, "--rays", str(p["rays"]),
                "--threads", str(THREADS), "--bucket", str(BUCKET), "--depth", str(DEPTH),
                "--bins", str(BINS), "--ct", str(CT), "--ci", str(CI)],
               log=out / "structsel.log")
        side = out / "structures.nospstruct"
        if not side.is_file():
            raise fc.StepFailed(f"nosp_structsel wrote no sidecar at {side}")
        return {"sidecar": str(side), "entrants_csv": str(out / "entrants.csv")}
    return Stage("select", fn, "nosp_structsel: every entrant per pose -> .nospstruct sidecar")


def report() -> Stage:
    def fn(ctx):
        ds = read_nospstruct(ctx.out["sidecar"])
        summ = summarize(ds)
        text = R.build_report(summ, ds)
        path = ctx.stage_dir / R.REPORT_NAME
        path.write_text(text, encoding="utf-8")
        print(text)
        vdi = summ["view_dependence_index"]
        if _finite(vdi):
            ctx.metrics["view_dependence_index"] = round(float(vdi), 4)
        if _finite(summ["oracle_gain_pct"]):
            ctx.metrics["oracle_gain_pct"] = round(float(summ["oracle_gain_pct"]), 3)
        ctx.metrics["applicable_entrants_ok"] = sum(
            1 for e in ds["entrants"] if e["name"] not in R.EXCLUDED and e["status"] == STATUS_OK)
        return {"report": str(path)}
    return Stage("report", fn, "structure_selection_bunny.md (entrants, histogram, VDI, oracle gain, grid)")


def gate() -> Stage:
    def fn(ctx):
        ds = read_nospstruct(ctx.out["sidecar"])
        summ = summarize(ds)
        path = Path(ctx.out["report"])
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        report_ok = path.is_file() and R.report_has_vdi(text, summ)
        result = R.gate_result(ds, report_ok)
        vdi = summ["view_dependence_index"]
        note = (f"view-dependence index {float(vdi):.4f} (finding, not gated)" if _finite(vdi)
                else "view-dependence index undefined (no global best)")
        return ctx.decide_gate(result, report=path.relative_to(ctx.root).as_posix(), note=note)
    return Stage("gate", fn, "G1 coverage (>= 7 of 10 applicable Ok) + G2 report with VDI -> PASS/FAIL")


PARAMS = Params(
    common=dict(shells=SHELLS, datagen_seed=DATAGEN_SEED),
    full=dict(views=1000, rays=64),
    quick=dict(views=32, rays=32),
)

PIPE = Pipeline(
    IDEA,
    gate=R.GATE_TEXT,
    params=PARAMS,
    stages=[poses(), select(), report(), gate()],
    gate_spec=R.G1_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
