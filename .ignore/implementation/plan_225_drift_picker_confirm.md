# Plan: idea 225, confirmation of idea 224 on three more fresh mesh draws

Owner's pick, decision 370 (2026-11-28). Todo and queue id: `idea-224-confirm`.

## 1. Why

Idea 224 passed gate C's four legs (6.2 % faster than the growth rule, tree +0.08 % on the worst mesh). The pass is
not clean: the same picker without the net had the same tree on those meshes and was 8.6 to 9.4 % faster, and the
net repaired 3 to 6 of 62 to 69 poor rebuilds. The picker broke the worst-mesh limit on two earlier draws (idea 217:
+8.04 %; idea 221: +5.04 %) and held it on idea 224's. One passing draw is weak evidence.

## 2. What is run

Nothing is trained, nothing is re-picked. Idea 224's tool, models, picker threshold (0.4055) and net setting
(M = 0.1, K = 32, R = 3) are fixed and pinned. Three NEW draws of 12 fresh held meshes each (new mesh seeds, new
held path ids, none used by ideas 217, 221 or 224), each draw timed as idea 224 timed its one draw.

Arms per draw: `baseline`, `baseline_twin`, `growth`, the picker with the net (three seed models), the picker
without the net (three seed models), `perfect`. Dropped: idea 217's setting with the net, the growth rule with the
net (read in idea 224, not needed here). No count stage (nothing is picked).

## 3. Gate (the owner's pick)

PASS when on EVERY one of the three draws gate C's four legs hold for the picker with the net, worst of the three
seed models: faster than the growth rule (median over meshes and 95 % range end below 1), below the engine rule's
time, tree at most 1 % worse at the median and no mesh more than 3 % worse, control within 1.5 % (a failed control
ends the run INCOMPLETE). The picker without the net is reported with the same four legs per draw, beside it.

A pass graduates idea 224 (confirmed by idea 225). A fail on any draw leaves idea 224 a recorded pass that is not a
winner.

## 4. Inference

On the CPU inside the frame, counted, as in idea 224 (0.93 microseconds with inputs; the net's reads 0.21).

## 5. Time

Idea 224: 15 minutes for one draw with 11 arms. Three draws with 9 arms: about 40 minutes, no training.

## 6. Not covered

Rays are not traced; drift only; T100k meshes only; the draws are new groupings of the same source models.
