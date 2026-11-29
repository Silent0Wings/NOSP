# Plan: idea 227, keep-better replayed on the draws where the picker broke the limit

Owner's pick, decision 375 (2026-11-28). Todo and queue id: `idea-226-known-bad-replay`.

## 1. Why

Idea 226 passed its gate on three fresh draws, but on those draws the plain picker also held every leg. The rule was
built for the draws where the plain picker did NOT hold the tree limit, and it has never been run on them:

- idea 217's held draw (its gated arm, another picker family, ended +8.04 % on the worst mesh);
- idea 221's held draw (this picker, no net: +5.04 %);
- idea 225's draw A (this picker, no net: +6.04 %) and draw C (+16.97 %; +10.30 % with the retry net).

## 2. What is run

A replay, untimed: the tree cost (SAH sum over the 400 frames of every held path) is a deterministic count, so no
stopwatch is needed and no fresh mesh is needed either. Idea 226's tool (pinned) replays, on the held meshes and held
motion files those ideas wrote (read by path, pinned by sha256 of their mesh files), these arms: `growth` (the
reference), the plain picker (three seed models), the picker with keep-better (three seed models), and the picker
with idea 224's retry net (three seed models). Seven draws in all, for the full picture: idea 217's, idea 221's,
idea 224's, idea 225's A, B, C, and (already read, repeated as a consistency check against idea 226's own record)
nothing of idea 226's.

A consistency line before anything is judged: the replayed tree cost of the plain picker and of the retry net must
reproduce the per-mesh numbers on record in ideas 221, 224 and 225 (same tool lineage, same models, same paths)
within 0.01 points. If it does not, the run ends INCOMPLETE.

## 3. Gate (the owner's pick)

PASS when on every draw of the 4 draws where the plain picker broke the tree limit (idea 217's, idea 221's, idea
225's A and C) the picker with keep-better holds the tree leg, worst of the three seed models: at most 1 % worse than
the growth rule at the median over the draw's 12 meshes and no mesh more than 3 % worse. A pass graduates idea 226
(confirmed by idea 227). A fail leaves idea 226 a recorded pass that is not a winner.

Which draws count as "broke the limit" is fixed here from the records, before the replay. If the consistency replay
shows the plain mlp picker did not break the limit on idea 217's draw (idea 217 gated another family there), that
draw still counts: the gate needs keep-better to hold on it either way.

## 4. Not timed, and why that is enough

Time was gated on fresh draws in idea 226 (5.4 to 6.5 % faster on three draws). This idea adds only the tree leg on
the hard draws. The time of keep-better on these draws is not measured and is not claimed.

## 5. Inference

None timed here. The picker is scored on the CPU inside the replay as in every idea of this line.

## 6. Time

About 15 minutes: 84 meshes, 10 arms, replay only (idea 224's count replayed 27 arm settings on 8 meshes in 25 s).

## 7. Not covered

Rays are not traced; drift only; T100k meshes only. These draws are not fresh: they are the known-bad ones on purpose.
