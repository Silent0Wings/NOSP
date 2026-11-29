# Plan: idea 226, the drift picker that keeps the old subtree when a rebuild comes out worse

Owner's pick, decision 373 (2026-11-28). Todo and queue id: `idea-225-reject-poor-rebuilds`.

## 1. Why

Five mesh draws (ideas 217, 221, 224 and draws A, B, C of idea 225) say the same thing: the picker is 5 to 11 %
faster than the growth rule with an equal or better tree at the median, and on three of the five draws one mesh ends
5 to 17 % worse. The cause is on record: on one path a rebuild lands on an unlucky frame and the fresh subtree is far
worse than the one it replaced (1439 to 4958 in idea 221's case). Idea 224's net noticed these rebuilds and rebuilt
again some frames later; that repaired 2 to 7 of 37 to 66 poor rebuilds per model, because the same builder on almost
the same boxes builds almost the same tree. It lowered the worst mesh (16.97 % to 10.30 % on draw C) and did not
bound it.

## 2. The change: keep the better of the two

On a frame where a subtree is to be rebuilt:

1. its cost (the SAH sum of the subtree, the tool's own `SubtreeSah`) is read on the old subtree, with this frame's
   boxes (already refit);
2. the old subtree (its nodes and its triangle order) is copied aside into scratch memory reserved once;
3. the subtree is rebuilt and its cost is read again;
4. if the new cost is higher than the old cost, the old subtree is copied back. The rebuild is "rejected".

After a rejected rebuild the subtree's references (the areas the picker's inputs and the growth rule measure growth
from) are reset exactly as after an accepted rebuild, so the picker does not ask for the same rebuild on the next
frame; it asks again when the subtree has grown again.

No parameter: "higher than" is a plain comparison (margin 0). So nothing is tuned or picked, and there is no count
stage. Everything (the two cost reads, the copy aside, the wasted build of a rejected rebuild, the copy back) happens
on rebuild frames only and is inside the timed number.

With this rule a rebuild can never make a subtree's cost worse on the frame it happens. It does not promise the
gate's worst-mesh limit: the old subtree keeps degrading until a later rebuild is accepted.

## 3. Arms

`baseline`, `baseline_twin`, `growth` (growth:2.5, the reference, unchanged), the gated arm = idea 221's picker
(mlp_ratio_h8_k0 at 0.4055, three seed models) with keep-better; reported only: the same picker with no net
(idea 221's arm), the same picker with idea 224's retry net (M 0.1, K 32, R 3), the growth rule with keep-better (to
show whether the rule helps the growth rule as much, which would change what "faster than the growth rule" means),
`perfect`.

## 4. Gate (the owner's pick: gated on three fresh draws from the start)

PASS when on every draw of the 3 draws gate C's four legs hold for the picker with keep-better, worst of the three
seed models within the draw: faster than the growth rule (median over the draw's 12 meshes and 95 % range end below
1), below the engine rule's time, tree at most 1 % worse at the median and no mesh more than 3 % worse, control within
1.5 % (a failed control ends INCOMPLETE). Three NEW draws: mesh seeds and path ids unused by ideas 217, 221, 224, 225.

## 5. Reuse (faster runs)

No training: idea 217's models by path, pinned. C++: a copy of idea 224's tool source in the new folder, built as
`build-variants/x226`; the arm suffix `:keep` added; without it the tool behaves as idea 224's. Flow: idea 225's
per-draw stages by path.

## 6. Inference

On the CPU inside the frame, counted (0.92 microseconds with inputs in idea 225).

## 7. Time

Idea 225: 38 minutes for three draws with 10 arms. Here 14 arms: about 50 minutes.

## 8. Not covered, and stated up front

Rays are not traced; drift only; T100k meshes only; the draws are new groupings of the same source models. This is
the fourth idea on this line; the three before it failed or did not confirm.
