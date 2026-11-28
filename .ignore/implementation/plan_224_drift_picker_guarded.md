# Plan: idea 224, the drift picker with a safety net (variant of ideas 217 and 221)

Owner's pick, decision 366 (2026-11-28). Todo and queue id: `idea-221-guarded-variant`.

## 1. Why

Ideas 217 and 221 both failed on the same leg. The picker is 8 to 11 % faster than the growth rule with an equal or
better tree at the median, but each time one mesh ends 5 to 8 % worse than the growth rule's tree (limit 3 %). Which
mesh breaks changes with the mesh set and the seed, and a threshold picked on validation meshes did not carry over
(idea 221). So the fix cannot be another pick: it has to act at run time, on the mesh at hand.

## 2. The safety net (to be designed in the build step, then fixed before any run)

While the picker runs, a cheap running measure of the tree's cost is kept per subtree (the area terms the refit
already computes). When a subtree's cost has grown past a set margin over its cost at its last rebuild, that subtree
is handed back to the growth rule's decision for that frame. The margin is set on validation meshes only. The cost of
the net (its bookkeeping) is inside the timed number.

Open design points, mine to settle from the code and the records before the build (not the owner's): which quantity
the growth rule already tracks can serve as the measure at no extra pass; whether idea 217's tool takes the net as an
arm option or needs a small tool change in a new build variant (idea 217's folder is not edited).

## 3. Gate

Gate C with four legs, unchanged from idea 221 (decision 358): faster than the growth rule (median and 95 % range end
below 1), below the engine rule's time, tree at most 1 % worse at the median and no mesh more than 3 % worse, control
within 1.5 %; worst of the timed seeds; fresh held meshes no idea has read.

## 4. Reuse (faster runs)

No training: idea 217's models by path, pinned. The arm under the net: to be picked on validation by a rule fixed
before the run (candidates: idea 221's cautious pick and idea 217's setting, both with the net). The graph network
stays dropped. Idea 221's merge, count and scoring code by path.

## 5. Inference

On the CPU inside the frame, counted (0.9 to 1.2 microseconds with inputs in ideas 217 and 221; the GPU was 267
microseconds or more per call).

## 6. Time

About 35 minutes (idea 221: 32 minutes), plus the net's validation sweep in the count stage.

## 7. Not covered

Rays are not traced; drift only; T100k meshes only; fresh meshes are new groupings of the same source models.

## Design of the net (settled 2026-11-28 from the records, before any build)

What the records show (read only, ideas 217 and 221): every bad mesh comes from ONE path of 16. On idea 221's bad mesh
(H2_T100k_2, path 3) the picker rebuilt the whole tree at frame 274 and the tree cost went from 1439 to 4958 in that
one frame; the picker then did not rebuild again for the remaining 126 frames. The engine rule got the same poor tree
from a rebuild two frames later and a later rebuild repaired it. Idea 217's two bad paths look the same. So the fault
is a rebuild that lands on an unlucky frame and is never corrected; it is not a slow drift. A cap on area growth
cannot see it (the reference is reset by the rebuild itself).

The net, therefore: **check every rebuild, and retry a poor one.**

- On a frame where a subtree is rebuilt, its tree cost (the SAH sum of that subtree, the tool's own `SubtreeSah`) is
  read just before and just after the rebuild. Both reads happen only on rebuild frames and are inside the timed
  number.
- If the cost after is more than (1 + M) times the cost before, the subtree is marked poor and is rebuilt again K
  frames later whatever the score says, at most R times in a row, until the cost is back within (1 + M) of the cost
  before the first poor rebuild.
- M, K are picked on validation paths only (grid: M in 0.10, 0.25, 0.50; K in 4, 16, 32; R fixed at 3), by a rule
  fixed before the run: among the settings whose tree holds half the tolerance on every validation mesh AND whose
  worst single validation PATH is at most 10 % worse than the growth rule's (my guard, named as mine: the failures
  are single paths, a per-mesh sum can hide them), the fastest predicted one.
- Arms: `baseline`, `baseline_twin`, `growth`, the gated picker with the net (the picker under it: idea 221's
  cautious pick, mlp_ratio_h8_k0 at 0.4055, fixed, no new pick), and reported only: the same picker without the net
  (idea 221's arm, to show the difference), idea 217's setting with the net, the growth rule with the net (to show
  whether the net is a general repair), `perfect`.
- C++: a copy of idea 217's tool source in the new folder, built as `build-variants/x224`; idea 217's picker files
  compiled by path, read only. The cap flag (`--safety-ratio`) stays at 6.0 as in ideas 217 and 221.

Not known before the run: whether a retry K frames later builds a better tree on these paths (it did for the engine
rule in the one case on record), and what the SAH reads cost on rebuild frames.

Pick rule changed after the audit, before any full run (2026-11-28): among the eligible settings with a predicted net
saving of at least 3 %, those within half a point of the best are taken as equal and the most protective is picked
(smallest M, then largest K). The first rule (largest saving, ties to the larger M) favoured the weakest net.
