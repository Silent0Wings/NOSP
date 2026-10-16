"""
Idea 04 - free-oriented split family (family 3: 21 icosphere normals x 25
offsets), declared on the shared pipeline engine
(rebuild: .ignore/implementation/plan_fake_data_idea_04.md).

The stages are the shared root-split flow (_shared/family_root.py), plus
`ordering_residual` before the audit: an oriented root orders its children by
the dominant normal axis only (`oriented-root-ordering-is-approximate`), so the
fraction of rays visiting the far child first is MEASURED on every view's
oracle plane (nosp_pred_eval's order_mismatch_frac) and printed beside G1.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
import csv
import json
import sys
from pathlib import Path
from typing import List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import family_root as F  # type: ignore # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import stages as S  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

FAM = F.FREE_ORIENTED
CAVEAT_FRAC = 0.05   # plan §3 stage 2: > 5 % of rays on the winning normals is a caveat


def ordering_residual() -> Stage:
    def fn(ctx: Context):
        import predict_onnx as po
        exe = S.require_binary("nosp_pred_eval.exe", "measured-prediction-evaluator")
        try:
            lab = F.load_labels(Path(ctx.out["dataset"]), FAM)
        except F.LabelError as exc:
            raise Incomplete(f"no family-{FAM.id} labels: {exc}")
        views = [int(v) for v in np.flatnonzero(lab.valid)]
        sha = po.sha256_file(Path(ctx.out["dataset"]))
        pred = ctx.stage_dir / "oracle_params.csv"
        po.write_predictions_csv(pred, "root", [[v, FAM.id, int(lab.normal[v]), float(lab.t[v]), 0.0, 0.0]
                                                for v in views],
                                 onnx=Path("none"), model_sha256="oracle-params",
                                 train_sha256=sha, eval_sha256=sha)
        prefix = ctx.stage_dir / "oracle"
        proc = fc.run([exe, "--labels", ctx.out["dataset"], "--predictions", pred, "--out", prefix],
                      log=ctx.stage_dir / "oracle.log", ok_codes=(0, 1, 3))
        if proc.returncode == 3:
            tail = ((proc.stderr or proc.stdout or "").strip().splitlines() or ["?"])[-1]
            raise Incomplete(f"nosp_pred_eval could not score the oracle planes: {tail}")
        with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if "order_mismatch_frac" not in rows[0]:
            raise Incomplete("nosp_pred_eval predates order_mismatch_frac; rebuild it")
        frac = np.array([float(r["order_mismatch_frac"]) for r in rows])
        not_exact = sum(1 for r in rows if r["pred_cost"] != r["opt_cost"] or r["degenerate"] != "0")
        out = {"views": len(rows), "oracle_not_reproduced": not_exact,
               "mean_frac": float(frac.mean()), "max_frac": float(frac.max()),
               "views_over_caveat": int((frac > CAVEAT_FRAC).sum()), "caveat_frac": CAVEAT_FRAC}
        (ctx.stage_dir / "ordering_residual.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(json.dumps(out, indent=2))
        if not_exact:
            raise fc.StepFailed(f"{not_exact}/{len(rows)} oracle planes did not reproduce the sidecar "
                                f"bestCost through nosp_pred_eval")
        ctx.metrics["ordering_mismatch_mean_frac"] = round(out["mean_frac"], 5)
        return {"ordering_residual": out}
    return Stage("ordering_residual", fn, "far-child-first ray fraction on every oracle plane (nosp_pred_eval)")


def residual_lines(ctx, lab, prov) -> List[str]:
    r = ctx.out["ordering_residual"]
    line = (f"ordering residual on the oracle planes: mean {100 * r['mean_frac']:.2f} % of rays visit the far "
            f"child first, max {100 * r['max_frac']:.2f} %; {r['views_over_caveat']}/{r['views']} views over "
            f"{100 * r['caveat_frac']:.0f} %  ")
    if r["views_over_caveat"]:
        line = "**Caveat:** " + line + " (part of a measured gain may be an ordering artifact)  "
    return [line]


_stages = F.stages(FAM, audit_extra=residual_lines)
_stages.insert(1, ordering_residual())

PIPE = Pipeline(
    IDEA,
    gate=F.gate_text(FAM),
    params=Params(**F.PARAMS),
    stages=_stages,
    gate_spec=F.gate_spec(FAM),
)

if __name__ == "__main__":
    PIPE.main()
