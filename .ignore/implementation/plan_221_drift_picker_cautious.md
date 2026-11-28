# Plan: idea 221, the cautious drift picker (variant of idea 217)

Owner's pick, decision 356 (2026-11-28). Todo and queue id: `idea-217-cautious-variant`.

## 1. Why

Idea 217 was 11.1 % faster than the growth rule on 12 new meshes but its tree was +2.75 % at the median and +8.04 %
on the worst mesh (limits 1 % and 3 %). Two things were seen in its record:

- The threshold was picked on cross-fitted models, where the tree looked fine (-0.98 % median, +0.88 % worst mesh).
  The three models actually timed (fitted on all meshes) already showed +8.47 % on one validation mesh. That reading
  was reported but the go rule did not use it.
- The seeds disagree: seed 2024 held the median (-0.31 %) and nearly the worst mesh (+3.48 %); seeds 1337 and 7 did
  not. One model's pick is unstable.

## 2. What changes against idea 217 (and nothing else)

1. **The threshold is picked on the models that are timed.** For each candidate arm and threshold, the tree cost of
   the timed models on the validation paths must be within the tolerance on the median AND on the worst validation
   mesh, for every seed, with a safety margin (question 2). Among the settings that hold this, the fastest predicted
   one is gated. If none holds, the run stops at the count with a no-go.
2. **A vote arm.** The three seed models of one setting are merged into one forest (their scores averaged). For the
   random forest of 2 trees this is a 6-tree forest in the same flat file format; no C++ change.
3. **Fresh held meshes**: new seeds no idea has read. Idea 217's held meshes are now spent.

## 3. What is reused (faster runs, decision 357)

- New folder `playground/221_drift_picker_cautious/`. Idea 217's folder is not edited.
- **No training.** Idea 217's trained models (round 2: random forest, boosted trees, small network) are read by path
  and pinned by sha256. Idea 217 spent 2.7 of its 4.1 hours training.
- **The graph network is left out**: it took most of that training and ended 3.4 % slower than the growth rule.
- Idea 217's tool (`build-variants/x217`, pinned) is called by path. Its mesh draw, motion and scoring code are
  imported by path, read only.

## 4. Arms

`baseline` (engine rule), `baseline_twin` (control), `growth` (the reference, growth rule 2.5), the gated picker
(chosen as in section 2), and reported only: the single-seed models at their cautious thresholds, the vote arms of
the other families, idea 217's own setting (rf_ratio_t2_d4 at 0.6405, to show the difference), `perfect`.

## 5. Inference

On the CPU inside the frame, counted in the time (the picker's answer is used on the CPU; idea 217 measured the GPU
at 267 microseconds a call, 11.5 times the whole update). A 6-tree vote costs about three times the 2-tree model:
estimated 0.6 (inputs) + 1.2 = 1.8 microseconds against the limit of 1.5 that idea 217 used. So the limit is
question 3. Whatever the limit, the cost is inside the timed number.

## 6. Gate

Gate C of idea 217, unchanged: faster than the growth rule (median and 95 % range end below 1), below the engine
rule's time, tree at most 1 % worse at the median and no mesh more than 3 % worse, worst of the timed seeds (a vote
arm is one model, so it has no seed spread; then the 12 meshes carry the range), control within 1.5 %. The plain
drift-tuned threshold came out equal to the growth rule in idea 217, so that pair of legs is dropped as a repeat
(question 1 asks the owner to confirm).

## 7. Questions for the owner (multiple choice; none picked here)

1. **Gate.** (A) gate C with the repeated pair of legs dropped (four legs); (B) gate C exactly as written (six legs).
2. **Safety margin of the threshold pick.** (a) half the tolerance on validation (0.5 % median, 1.5 % worst mesh);
   (b) the tolerance itself (1 % and 3 %); (c) zero: the tree may not be worse than the growth rule on any
   validation mesh.
3. **Inference limit for the vote arm.** (a) keep 1.5 microseconds: a vote arm above it cannot be gated, the single
   cautious model is gated instead; (b) no limit: the cost is inside the timed number anyway.

## 8. Stages and time (target: about 1 hour, against 4.1 hours for idea 217)

| stage | estimate |
|---|---:|
| source, pins | 1 min |
| meshes (12 new held meshes) and motion | 2 min |
| merge the vote forests, parity check | 1 min |
| count on validation (timed models, about 60 arm and threshold pairs instead of 406) | 12 min |
| inference bench | 1 min |
| timing on the held paths (idea 217: 14.5 min for 12 arms) | 15 min |
| score, summary | 1 min |

The calibration ceiling replay (27 min in idea 217) is read from idea 217's record, not redone. Each stage limit is
twice its estimate and is checked against the quick run before the full run.

## 9. Not covered

Rays are not traced (tree cost stands in). Drift only, T100k meshes only. Held meshes are new groupings of the same
source models. The models were trained by idea 217 with its held meshes unseen; nothing is refitted here.

## Owner's picks (multiple choice, 2026-11-28, decision 358)

Threshold pick on the timed models with half the tolerance on validation (tree at most 0.5 % worse at the median and 1.5 % on the worst validation mesh, every seed); no separate inference cost limit (the cost is inside the timed number); gate C with the repeated pair of legs dropped: faster than the growth rule (median and 95 % range end below 1), below the engine rule's time, tree at most 1 % worse at the median and no mesh more than 3 % worse on the fresh held meshes, control within 1.5 %.
