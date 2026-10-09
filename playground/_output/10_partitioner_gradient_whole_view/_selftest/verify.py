"""Scratch verification harness for idea 10 (deleted after the run)."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
IDEA = HERE.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))
sys.path.insert(0, str(IDEA.parent / "10_partitioner_gradient_whole_view" / "scripts"))

import flow_common as fc  # noqa: E402
import plot_partitioner_gradient as pg  # noqa: E402
import run_flow as rf  # noqa: E402
import stages as S  # noqa: E402
from pipeline import Context  # noqa: E402

FAILURES = []


def check(label, ok, detail=""):
    print(f"  [{'ok' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(label)


def make_ctx(name):
    ctx = Context(rf.IDEA, "quick", {"seed": 1337}, None)
    # Keep the harness out of the real mode root: only a genuine run_all.bat writes
    # playground/_output/<idea>/quick/.
    ctx.root = HERE / "out"
    ctx.root.mkdir(parents=True, exist_ok=True)
    ctx.out["dataset"] = str(HERE / name)
    ctx.enter_stage(99, f"selftest_{name}")
    return ctx


def tournament_doc(mode):
    """A tournament.json shaped like the real one (rows + outcomes + recommendation)."""
    if mode == "gain":
        per_workload = {"W_ray": {"pooled": 7.5, "0": 15.0, "1": 0.0, "vdi": 0.5, "flat": 0.5,
                                  "best": 0},
                        "W_cull": {"pooled": 0.0, "0": 0.0, "1": 0.0, "vdi": 0.0, "flat": 1.0,
                                   "best": 0}}
        outcomes = [{"variant": "whole-view_both", "workload": "W_ray",
                     "pooledNetGainPct": 7.5, "nothingToLearn": False, "dropped": False},
                    {"variant": "whole-view_both", "workload": "W_cull",
                     "pooledNetGainPct": 0.0, "nothingToLearn": True, "dropped": False}]
        recommendation, all_ntl = "W_ray", False
    else:
        # In the "nothing" fixture slot 1 (99.6) beats slot 0 (100) over the whole
        # dataset, so the workload-wide global-best slot is 1 for W_ray.
        per_workload = {"W_ray": {"pooled": 0.0, "0": 0.0, "1": 0.0, "vdi": 0.5, "flat": 1.0,
                                  "best": 1},
                        "W_cull": {"pooled": 0.0, "0": 0.0, "1": 0.0, "vdi": 0.0, "flat": 1.0,
                                   "best": 0}}
        outcomes = [{"variant": "whole-view_both", "workload": w, "pooledNetGainPct": 0.0,
                     "nothingToLearn": True, "dropped": False} for w in ("W_ray", "W_cull")]
        recommendation, all_ntl = None, True
    rows = []
    for workload, values in per_workload.items():
        rows.append({"variant": "whole-view_both", "workload": workload, "depthLevel": -1,
                     "poses": 16, "netGainPct": values["pooled"],
                     "viewDependenceIndex": values["vdi"], "flatShare": values["flat"],
                     "globalBestSlot": values["best"], "memoryBytes": 10485760})
        for level in (0, 1):
            rows.append({"variant": "whole-view_both", "workload": workload, "depthLevel": level,
                         "poses": 8, "netGainPct": values[str(level)],
                         "viewDependenceIndex": values["vdi"], "flatShare": values["flat"],
                         "globalBestSlot": values["best"], "memoryBytes": 10485760})
    return {"gate": "Gate 1", "rows": rows, "outcomes": outcomes,
            "recommendation": recommendation, "allNothingToLearn": all_ntl}


print("== 1. table readers on the fixture ==")
gain_dir = HERE / "gain"
coll = pg.load_collection(gain_dir)
check("cells.csv rows", len(coll["cells"]) == 32, str(len(coll["cells"])))
check("costs.csv rows", len(coll["costs"]) == 128, str(len(coll["costs"])))
check("bucket slots", [s["slot"] for s in coll["bucket"]["slots"]] == [0, 1, 2, 3])
check("bucket memory", sum(s["memoryBytes"] for s in coll["bucket"]["slots"]) == 10485760)
geo, source = pg.pose_geometry(coll["manifest"], sorted({c.pose for c in coll["cells"]}))
check("pose geometry from manifest", geo is not None and len(geo) == 8, source)

print("== 2. a wrong cells.csv header is a loud error ==")
bad = HERE / "badheader"
bad.mkdir(exist_ok=True)
(bad / "cells.csv").write_text("workload,depth,poseId\na,0,0\n", encoding="utf-8")
try:
    pg.read_cells(bad)
    check("TableError raised", False, "no exception")
except pg.TableError as exc:
    check("TableError raised", True, str(exc)[:90])

print("== 3. plots stage, training venv without matplotlib (degradation) ==")
ctx = make_ctx("gain")
ctx.out["tournament"] = tournament_doc("gain")
os.environ.pop("NOSP_PLOT_PY", None)
plots = rf.PIPE.stages[2].fn(ctx)
status = json.loads(Path(plots["plots_status"]).read_text(encoding="utf-8"))
check("text tables written", (Path(ctx.stage_dir) / "gradient_W_ray_d0.txt").is_file())
check("win_share.csv written", (Path(ctx.stage_dir) / "win_share.csv").is_file())
check("png skipped and reported", status["png"] is False and bool(status["png_skipped_reason"]),
      str(status["png_skipped_reason"])[:80])

print("== 4. plots stage with NOSP_PLOT_PY (matplotlib present) ==")
system_python = r"C:\Users\silent\AppData\Local\Programs\Python\Python312\python.exe"
if Path(system_python).is_file():
    ctx = make_ctx("gain")
    os.environ["NOSP_PLOT_PY"] = system_python
    plots = rf.PIPE.stages[2].fn(ctx)
    status = json.loads(Path(plots["plots_status"]).read_text(encoding="utf-8"))
    made = [f for f in status["files"] if f.endswith(".png")]
    check("png maps written", status["png"] is True and len(made) == 8, str(sorted(made)))
    check("margin map written", (Path(ctx.stage_dir) / "margin_W_ray_d0.png").is_file())
    os.environ.pop("NOSP_PLOT_PY", None)
else:
    print("  [skip] no second interpreter")

print("== 5. demo table (sketch style) ==")
print((Path(ctx.stage_dir) / "gradient_W_ray_d0.txt").read_text(encoding="utf-8"))

print("== 6. Gate 1 decision — a workload with something to learn ==")
ctx = make_ctx("gain")
ctx.out["tournament"] = tournament_doc("gain")
out = rf.PIPE.stages[3].fn(ctx)
decision = out["_decision"]
rules = json.loads(Path(out["gate1_rules"]).read_text(encoding="utf-8"))
check("verdict PASS", decision["verdict"] == "PASS", json.dumps(decision))
check("passed 1 of 2", decision["passed"] == 1 and decision["total"] == 2)
check("cross-check matched", rules["crossCheck"]["status"] == "match",
      json.dumps(rules["crossCheck"])[:160])
check("W_ray pooled gain 7.5 %", abs(rules["pooled"]["W_ray"]["netOracleGainPct"] - 7.5) < 1e-9,
      str(rules["pooled"]["W_ray"]["netOracleGainPct"]))
check("W_ray level 0 gain 15 %",
      abs(next(r for r in rules["perLevel"]
               if r["workload"] == "W_ray" and r["level"] == 0)["netOracleGainPct"] - 15.0) < 1e-9,
      str([(r["workload"], r["level"], r["netOracleGainPct"]) for r in rules["perLevel"]]))
check("W_cull nothing to learn", rules["recomputedRules"]["nothingToLearn"]["W_cull"] is True)
check("recommendation W_ray", rules["recommendedWorkload"] == "W_ray")
check("memory summed", rules["memoryBytes"] == 10485760, str(rules["memoryBytes"]))
check("metrics set", ctx.metrics.get("netGainPct_pooled_W_ray") == 7.5
      and ctx.metrics.get("survivingWorkloads") == 1, json.dumps(ctx.metrics))

print("== 7. Gate 1 decision — nothing to learn under both workloads ==")
ctx = make_ctx("nothing")
ctx.out["tournament"] = tournament_doc("nothing")
out = rf.PIPE.stages[3].fn(ctx)
decision = out["_decision"]
rules = json.loads(Path(out["gate1_rules"]).read_text(encoding="utf-8"))
check("verdict FAIL", decision["verdict"] == "FAIL", json.dumps(decision)[:200])
check("passed 0 of 2", decision["passed"] == 0 and decision["total"] == 2)
check("nothing to learn both",
      all(rules["recomputedRules"]["nothingToLearn"][w] for w in ("W_ray", "W_cull")))
check("cross-check matched", rules["crossCheck"]["status"] == "match",
      json.dumps(rules["crossCheck"])[:160])
check("rules from tournament.json", rules["rulesSource"] == "tournament.json")
check("no recommendation", rules["recommendedWorkload"] is None)

print("== 7b. no usable tournament rules -> the recomputation decides ==")
ctx = make_ctx("gain")
ctx.out["tournament"] = {}
out = rf.PIPE.stages[3].fn(ctx)
rules = json.loads(Path(out["gate1_rules"]).read_text(encoding="utf-8"))
check("fallback verdict PASS", out["_decision"]["verdict"] == "PASS",
      json.dumps(out["_decision"])[:160])
check("rules from recomputation", rules["rulesSource"] == "recomputed")
check("fallback recommends W_ray", rules["recommendedWorkload"] == "W_ray")

print("== 8. missing workload rows -> FAIL, not a crash ==")
partial = HERE / "partial"
partial.mkdir(exist_ok=True)
cells = (HERE / "gain" / "cells.csv").read_text(encoding="utf-8").splitlines()
kept = [cells[0]] + [line for line in cells[1:] if line.startswith("W_ray")]
(partial / "cells.csv").write_text("\n".join(kept) + "\n", encoding="utf-8")
for name in ("costs.csv", "bucket_table.json", "manifest.json"):
    (partial / name).write_bytes((HERE / "gain" / name).read_bytes())
ctx = make_ctx("partial")
ctx.out["tournament"] = {}
out = rf.PIPE.stages[3].fn(ctx)
check("verdict FAIL on incomplete rows", out["_decision"]["verdict"] == "FAIL",
      json.dumps(out["_decision"])[:200])

print("== 9. preflight: flag reconciliation and nothing-to-learn exit code ==")
ctx = make_ctx("gain")
cases = {
    "Exit codes: 0 ok, 5 nothing to learn, 2 bad arguments": {5},
    "  exit 5 = nothing to learn": {5},
    "nothing to learn: exit code 7": {7},
    "usage: tool --rays N   (no exit documentation here)": set(),
    "Exit codes:\n  0  success\n  5  nothing to learn\n": {5},
}
for text, expected in cases.items():
    got = S.nothing_to_learn_codes(text)
    check(f"nothing-to-learn code from {text.splitlines()[0][:42]!r}", got == expected,
          f"got {got}, expected {expected}")
try:
    S.gradient_preflight(ctx, "collect", ("--variant", "--workload", "--out"), exe=fc.PY)
    check("flag mismatch raises StepFailed", False, "no exception")
except fc.StepFailed as exc:
    check("flag mismatch raises StepFailed", True, str(exc)[:120])
try:
    S.gradient_preflight(ctx, "collect", exe=fc.BIN / "nosp_partitioner_gradient_absent.exe")
    check("missing binary raises StepFailed", False, "no exception")
except fc.StepFailed as exc:
    check("missing binary raises StepFailed", "--variant" in str(exc), str(exc)[:120])
if (fc.BIN / "nosp_partitioner_gradient.exe").is_file():
    codes = S.gradient_preflight(ctx, "collect_real")
    check("the real binary passes preflight and documents no nothing-to-learn code",
          codes == set(), str(codes))
else:
    print("  [skip] the real binary is not built yet")

print("== 10. quick and full outputs are separate ==")
check("separate roots", fc.output_root(rf.IDEA, "quick") != fc.output_root(rf.IDEA, "full"),
      f"{fc.output_root(rf.IDEA, 'quick')} vs {fc.output_root(rf.IDEA, 'full')}")

print()
print("FAILURES:", FAILURES if FAILURES else "none")
sys.exit(1 if FAILURES else 0)
