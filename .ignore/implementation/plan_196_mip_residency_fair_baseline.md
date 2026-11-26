# Plan: idea 196, winner 192 re-timed against a feedback baseline written for speed

Status: PLAN, 2026-11-26. Folder `playground/196_mip_residency_fair_baseline/`. **OWNER'S CHOICE (multiple choice,
2026-11-26): "Yes, fair re-time".** Winner 192 and its folder are not edited. Nothing built, nothing run.

## 1. Why

192's gated number is decision plus stall uploads, learned against previous-frame feedback. In its third timed pass the
plan step (the same `PlanStep` template for both arms) took, per view, learned against feedback: 15.3 against 25.3
microseconds (T100k), 61.8 against 69.2 (T250k), 173.0 against 223.7 (T500k). The network forward costs 6.4, 14.3, 30.2.

Read from the code (`playground/192_mip_residency_timed_retry/cpp/src`): the feedback arm's scores are doubles and take a
few distinct values (3 x need of the previous view + 2 x the previous plan + the coarse weight), so the ordering inside
`PlanStep` meets many ties and each tie runs the comparator's second and third tests; the learned arm's scores are floats
with few ties. Not timed yet: this is the suspect, not a finding.

Arithmetic on 192's record if feedback's plan step cost what the learned arm's does: T100k about 20 % slower than
feedback, T250k about 7 % faster, T500k about a tie. So part of 192's margin may be an unoptimised baseline.

## 2. What is built

- A copy of 192's tool in this folder (x196), with one more arm kind, `feedback_fast`: the same feedback score and the
  same plan rule (score order, ties to the coarser mip then the lower texture index, zero scores never kept, entries that
  do not fit are skipped), written for speed: float32 scores; the order produced without a comparison sort where the score
  set allows it (a counting pass over the distinct score values, entries inside one value visited in the tie order); no
  allocation per view.
- **Parity, before any timing:** for every run and every view the plan of `feedback_fast` equals the plan of 192's
  `feedback` byte for byte (the tool exits non-zero otherwise). The speed-up may not change one decision.
- The learned arm is 192's, unchanged. If the same rewrite can also speed the learned arm's plan step with identical
  plans, it is given the same treatment as a second learned arm (`learned_fast`), so both sides get their best code.
- Inputs: 192's exported run inputs and schedules (`playground/_output/192_mip_residency_timed_retry/full/06_export`,
  `07_schedule`) and stored weights, pinned by sha256. Nothing is trained.

## 3. Gate

192's gate, unchanged, with the baseline replaced by the fastest feedback arm: for every tier, the pooled ratio of the
best learned arm's decision plus stall time over `feedback_fast`'s is below 1 and its CI upper end is below 1; 3 model
seeds x 3 texture seeds per mesh, worst of 9 per mesh, median over the 3 meshes; bootstrap over the 36 direction ids;
A/A control (feedback_fast timed twice) within 1.5 % on the ratio and the half-width (the owner's limits for 192); 60
timed rounds; Turbo with the power guard; coarse path. A failed control, parity failure or missing tier is INCOMPLETE.

Reported only: 192's original `feedback` arm in the same rounds (so the size of the baseline's speed-up is measured),
prefetch upload time and bytes, the total with prefetch counted, the time by part with shares.

## 4. What a result means

- PASS: 192's win stands against a baseline written for speed; 196 graduates as its confirmation.
- FAIL in some tier: 192's margin there came from the baseline's code. Recorded on 192's page; the owner decides by
  multiple choice what happens to 192's winner status (no change to a winner without his answer).

## 5. Run

Worker builds, read-only audit, tool built by the main session, small tests, quick, one full timed run alone (about 30
to 45 minutes of timing at 60 rounds, from 192's third pass), no session activity during timing.
