"""
Idea 177 - axis-split Model 1 tested on views close to the trained ones (variant of idea 22), declared on the
shared pipeline engine. Plan: .ignore/implementation/plan_177_axis_split_near_view_holdout.md

Idea 22 (4 Fourier bands, 8 seeds) failed 5/8 on a cap of directions 6 to 44 degrees from any trained one, which is
an extrapolation test; two of its three failing seeds had stopped at epoch 1 and epoch 11. This idea asks the
question the owner asked afterwards: train on many views, test on views that are close to trained ones but were
never trained, sorted by their angle to the nearest trained view, and say up to which angle the model works.

    one dense lattice (4000 directions x 6 distances) holds everything
    training      about 800 directions, about 5 to 6 degrees apart, minus six 20-degree holes
    near views    test directions closer than 6 degrees to a trained one (the gate)
    far bands     6 to 15 and over 15 degrees, inside the holes (reported only)
    the network   idea 22's model and loss, trained on the GPU only, early stop with a minimum epoch count and a
                  smoothed signal; picks scored by nosp_pred_eval (rebuild and trace) against SAH on the same rays
    beside it     the best fixed plane, the nearest-trained-view lookup, the oracle, fixed epochs with no selection

GATE (confirmed by the owner on 2026-11-24, option 1 of the plan; configs/gate.yaml): see GATE below. Far bands,
the old cap, the lookup, bunny and dragon are reported only. Nothing is culled, so wrongly hidden parts do not
apply; they would be reported only.

Every command a stage starts has a time limit and a stall check (scripts/watched_run.py, limits in
configs/near_view.json). Training that is not on CUDA ends the flow ERROR.

  run_all.bat [--quick] [--dataset P] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
_shared = IDEA.parent / "_shared"
_scripts = Path(__file__).resolve().parent
for _p in (str(_shared), str(_scripts)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import near_view_stages as V  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG = V.CFG
G = V.GATE_CFG
SEEDS_FULL = [1337, 2024, 7, 11, 23, 42, 99, 314]

GATE = (f"for every seed: on the near views of {G['mesh']} (test directions closer than 6 degrees to the nearest "
        f"trained direction, never trained), pooled eta >= {G['min_eta']}, "
        "and the upper end of the 95 % bootstrap range, resampling whole directions, of pooled model cost / pooled "
        f"best-fixed-plane cost < {G['max_ratio_vs_fixed_plane_ci_upper']:g}, "
        f"and the upper end of the same range of pooled model cost / pooled SAH cost < {G['max_ratio_vs_sah_ci_upper']:g}")

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("eta", ">=", G["min_eta"]),
              Criterion("ratio_vs_constant_ci_upper", "<", G["max_ratio_vs_fixed_plane_ci_upper"]),
              Criterion("ratio_vs_sah_ci_upper", "<", G["max_ratio_vs_sah_ci_upper"])),
    quantifier_phrase="for every seed:",
    min_units=int(G["seeds_required"]), model_scored=True, min_seeds_full=int(G["seeds_required"]),
    baseline_nested=True,  # a rejected pick is scored as the SAH tree, so SAH is among the model's outcomes
    baseline="SAH traced by nosp_pred_eval on the same views and rays, and the best fixed plane of the training views; "
             "oracle, nearest-trained-view lookup, fixed-epochs arm and far bands reported",
    notes="pooled nosp_pred_eval pred_cost over the scored near test views (at most 300 directions per band x 6 "
          "distances) of one 4000-direction lattice; eta = (SAH - model) / (SAH - oracle); gated arm: smoothed early "
          "stop; owner confirmed 2026-11-24 (option 1), before any run")

CONFIRMED = "Gate confirmed by the owner on 2026-11-24 (option 1), before any run"
QUICK_NOTE = "quick run: wiring only, never a result (the gate table is printed to check the wiring; nothing is decided)"


def verdict_line(mode: str, result) -> str:
    """The summary's verdict text. Only a full run has a verdict; a quick run shows what its rows would give, marked
    as wiring only, and the flow then ends INCOMPLETE (exit 3)."""
    head = f"gate: {GATE}  \n{CONFIRMED}.\n\n"
    if mode != "full":
        return (head + f"**Verdict: none - {QUICK_NOTE}.**  \n"
                f"Wiring check of the gate rows: {result.passed}/{result.total} seeds would pass on this tiny run "
                "(2 seeds, 3 epochs, 16 x 16 rays); this says nothing about the idea.")
    return head + f"**Verdict: {result.verdict} - {result.passed}/{result.total} seeds pass**"


def summary() -> Stage:
    def fn(ctx: Context):
        if ctx.p["mesh"] != G["mesh"]:
            raise V.fc.StepFailed(f"the gate is declared on {G['mesh']}; this flow was given {ctx.p['mesh']}")
        report = V.build_report(ctx)
        seeds = report["seeds"]
        result = GATE_SPEC.evaluate(report["rows"], expected=len(seeds))
        text = "\n".join(report["lines"]).replace("VERDICT_LINE", verdict_line(ctx.mode, result))
        path = ctx.stage_dir / "gate_summary.md"
        path.write_text(text, encoding="utf-8")
        print(text)
        if ctx.mode != "full":
            # Wiring only: no verdict, no reported_arms.json (the run queue reads that file as a result).
            raise V.Incomplete(QUICK_NOTE)
        V.write_reported_arms(ctx, report, path.relative_to(ctx.root).as_posix())
        notes = "; ".join(f"{r['unit']} eta {r['eta']:.4f}" for r in report["rows"])
        return ctx.decide_gate(result, report=path.relative_to(ctx.root).as_posix(),
                               note=f"{notes}; {report['works']['sentence']}; {report['lookup']['line']} {CONFIRMED}")
    return Stage("summary", fn, "gate_summary.md (bands, near views, works-up-to sentence) + PASS/FAIL decision (GateSpec); "
                                "a quick run ends INCOMPLETE (wiring only)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The config is a parameter so that editing it re-runs the flow.
        common=dict(mesh=G["mesh"], shells=CFG["collection"]["shells"], datagen_seed=CFG["collection"]["datagen_seed"],
                    config=json.loads(V.CONFIG.read_text(encoding="utf-8")),
                    model_config=(IDEA / CFG["train"]["config"]).read_text(encoding="utf-8")),
        full=dict(views=4000, rays=64, seeds=SEEDS_FULL, bootstrap_resamples=10000),
        quick=dict(views=240, rays=16, seeds=SEEDS_FULL[:2], bootstrap_resamples=200),
    ),
    stages=[
        Stage("dataset", V.stage_dataset, "one dense lattice per mesh (nosp_datagen, shared cache, time limit + stall check)"),
        Stage("split", V.stage_split, "geometry only: training / validation / test directions, d and band; refuses leaks and thin gate data"),
        Stage("headroom", V.stage_headroom, "oracle against the best fixed plane per band; under 1 % near = FAIL before training"),
        Stage("train", V.stage_train, "Model 1 per seed on CUDA only (not CUDA = ERROR); smoothed early stop + fixed-epochs arm; ONNX"),
        Stage("predict", V.stage_predict, "the exported graphs' picks on the scored test views; fixed-plane and lookup picks"),
        Stage("score", V.stage_score, "nosp_pred_eval (rebuild and trace) in chunks, every arm on the same views and rays"),
        Stage("infer_time", V.stage_infer_time, "single-view inference time on the processor, run alone (reported)"),
        summary(),
    ],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
