"""
Idea 59 - CONFIRMATION of idea 09 (passing-ideas review 2026-11-07, owner round 7; gate in
.ignore/owner_decisions.md "Round 7 confirmation-idea gates" item 1, declared before any code or run).
The ONLY change vs idea 09: 1024 views with 256 held out (was 240 / 60), so the gate is judged on
at least 256 held-out views. Same split rule, 120 epochs, rays, heuristic and gate. Idea 09 is untouched.
Plan: .ignore/implementation/plan_passing_ideas_confirmations.md.

09_recursive_node_wise_predictor — Version 2 shared node model, applied
recursively down the partition tree:

    h_child = f_psi(h_parent, g_local, v_cam)

Backlog entry: `recursive-node-wise-predictor`
Plan:         `.ignore/implementation/plan_recursive_node_wise_predictor.md`
Contract:     `CONTRACT.md` (frozen interfaces, feature order, ONNX step graph)

Flow (PLAYGROUND_RULES.md rule 8: a Pipeline declaration, no hand-written loop):

    1 dataset         flat v2 ground truth for the orbit (shared cache)
    2 hier-datagen    NOSPHIE v1 multi-level label trees for the same orbit
    3 audit           is there anything to learn at the root at all?
    4 train           supervised imitation of the per-node (axis, t), per seed
    5 eval            measured depth-2 vs depth-1 cost on held-out views
    6 summary         the ONE deciding stage

GATE (RE-DECLARED 2026-10-16, owner decision, rule 4 -- recorded in the todo entry
`playground-issue-idea-09`): the old gate "depth-2 cost < depth-1 cost" compared
against a truncated depth-1 tree (all triangles in two leaves), nested in the model's
own choices and near-unfailable (measured 0.614). New:
    for every seed, pooled depth-2 model cost / pooled depth-2 heuristic cost
    (longest axis, t = 0.5) on the held-out views < 1.0
The label-tree ratio and the old depth-2 / depth-1 ratio stay reported, not gated.

Exit codes: 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment
(PLAYGROUND_RULES.md section 2); verdict.json via flow_common.write_verdict.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))          # idea folder
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))  # _shared

import stages as S  # noqa: E402  (playground/_shared/stages.py)
import stages_recursive as R  # noqa: E402  (idea-local stages)
from gate_spec import RUN_UNIT, Criterion, GateSpec  # noqa: E402
from pipeline import Params, Pipeline  # noqa: E402

IDEA = Path(__file__).resolve().parents[1]

GATE = ("for every seed: pooled depth-2 model cost / pooled depth-2 heuristic cost (longest axis, t = 0.5) "
        "on the held-out views < 1.0")

# One pooled row. The depth-1 baseline is the depth-2 tree's own root, so depth-2
# contains it (baseline_nested): check_integrity flags this for human review.
GATE_SPEC = GateSpec(
    quantifier="every", unit="seed",
    criteria=(Criterion("ratio_vs_heuristic", "<", 1.0),),
    quantifier_phrase="for every seed:",
    min_units=3, model_scored=True, min_seeds_full=3,
    baseline="depth-2 heuristic tree (longest axis, t = 0.5)")

PARAMS = Params(
    common={
        # The mesh is deliberately not pinned: the C++ CLIs fall back to the
        # canonical Stanford Bunny (SHA-256 verified), exactly like nosp_datagen.
        "mesh": None,
        "datagen_seed": 1337,
        "seeds": [1337, 7, 42],
        "levels": 2,
        "baseline_levels": 1,
        "latency_repeats": 200,
        # The shared cache key every other idea uses, so stage 1 reuses an
        # existing multi-shell dataset instead of regenerating one. Note the
        # scope of what that feeds: `audit` is a COARSE pre-check on this
        # multi-shell orbit, while the gate is measured entirely inside the
        # `.hier` trees from `hier-datagen` (one single-radius auto-fit orbit,
        # its own rays). See CONTRACT.md 7 for why the two orbits differ today.
        "shells": "0.4,0.6,1,2,4,8",
    },
    full={"views": 1024, "rays": 64, "epochs": 120, "views_holdout": 256},
    quick={"views": 6, "rays": 8, "epochs": 2, "views_holdout": 2, "latency_repeats": 20},
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[
        S.datagen(),
        R.hier_datagen(),
        # The audit is a pre-check, not a formality: if the root split has no
        # measurable view-dependent headroom there is nothing for a per-node
        # model to imitate either, and PLAYGROUND_RULES.md rule 4 lets a
        # pre-check end the flow with FAIL instead of training a model that
        # cannot beat the baseline it is measured against.
        S.headroom_audit(stop_if_nothing_to_learn=True),
        R.train_recursive(),
        R.recursive_eval(),
        R.gate_summary(GATE_SPEC, 1.0),
    ],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
