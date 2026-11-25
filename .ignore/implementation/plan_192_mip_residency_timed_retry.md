# Plan: idea 192, timed retry of loser 113 at a 1 % budget

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): gate A (decision time plus stall beats feedback in every tier, CI upper end below 1, coarse path; charged upload time at most 1.5 times feedback's); the count on fresh texture seeds runs first and the tool is built only with room of 2 % or more; the fine path is timed and reported only.** (The next sentence was written before that choice.) Folder `playground/192_mip_residency_timed_retry/`. Gate NOT decided: the options in section 6 **GATE CHANGED BY THE OWNER BEFORE ANY TIMED RUN (multiple choice, 2026-11-25, after the step 1 count): gate A WITHOUT the upload cap. Pass = decision time plus stall beats previous-frame feedback in every tier, CI upper end below 1, on the coarse path. Upload totals (stall plus prefetch) and the fine path are timed and reported beside it and do not decide. The cap and the fine path were additions of the plan, not the owner's rules.**
and the questions in section 10 wait for the owner's multiple choice. Nothing built, nothing run.

## 1. What the code says (checked)

- **113's tool times only what a CSV lists.** `playground/113_mip_residency_prefetch/cpp/src/nosp_x113_mip_residency_prefetch.cpp`
  replays one view's upload list at least 64 times with `glTexSubImage2D`, then one `glFinish`.
- **So it can time prefetch uploads today**, if the flow writes them as another arm's CSV. It cannot time inference, the
  plan step (the greedy sort), or stall and prefetch as separate columns of one arm.
- **113's stored models are not reusable.** One output per texture of seed 20261313, so they cannot score fresh texture
  seeds; they were fitted in numpy on the CPU (`core:320-337`); idea 187 already read their scores on the stored path.
- **Prefetch moves uploads; it does not remove them.** In 187's `06_summary/breakdown.json` the oracle's prefetch bytes
  equal feedback's (T100k_1: 48.4k against 47.7k per view). A learned arm adds wrong guesses on top.
- **Consequence:** a gate on total upload time (stall plus prefetch) is close to a loss by construction. The possible gain
  is on the synchronous path only.
- **187's prefetch count double-charges feedback** (a mip uploaded in a stall is charged again as prefetch next view).
  192 fixes the accounting.
- **Misses are mostly small mips** (mip 3, 64 px, 16 KB; for example 54 of 77 on T100k_3). Stall time will follow call
  count more than bytes.
- **Decision cost may match the stall.** Estimate, not measured: a stall is tens to hundreds of microseconds per view,
  and so is a small network plus a sort.

## 2. Reused and new

Reused, read only, loaded by path:
- `playground/113_mip_residency_prefetch/scripts/mip_residency_prefetch_core.py` (texture split, wanted mips, need masks,
  path order and features, the feedback rule, the residency plan, the binding and degeneracy guards, the distance rule).
- `playground/_output/113_mip_residency_prefetch/full/03_data/<mesh>/data.npz` (poses, rig, radius, fovy, direction index);
  pins from 187's config.
- `playground/187_mip_residency_headroom/scripts/headroom_core.py` (residency plans, tier statistic, direction draws).
- `_shared`: `power_guard.py`, `gpu_train.py`, `flow_common`, `pipeline`, `gate_spec`, `thermal`.
- x113's source as the model for the new tool: copied, never edited.

New:
- Tool `build-variants/x192/bin/nosp_x192_mip_residency_timed.exe`, built from 192's own `cpp/`.
- GPU training, with a float32 weight export.
- A fine camera path and its training path generator.
- Charged-upload accounting: a mip present after the previous view, planned or stall-uploaded, is not charged again.

## 3. Data, model, device per stage

| Stage | Data | Model | Device |
|---|---|---|---|
| labels | 113's stored poses; fresh texture seeds 20280100, 20280200, 20280300 | none | GPU, checked equal to 113's `wanted_mips` on a sample |
| train | 2000-view synthetic path per mesh and path kind | MLP 16-64-(textures x 8), 3 seeds stacked | GPU via `gpu_train.py`; no GPU ends BLOCKED |
| plans | scored views | batched forward | GPU |
| timed decision | one view | the same weights as a flat float32 file, plain C++ loops in x192 | CPU (its answer feeds CPU-side upload calls) |
| uploads | CSV rows | none | RTX 3080, GL |

- The tool's plan must equal the flow's plan on every view, else INCOMPLETE.
- Feedback's own plan step is timed the same way as the network's.

## 4. Stages

| # | Stage | Estimate | Timeout |
|---|---|---|---|
| 0 | power guard (Turbo), mains, RTX 3080, quiet check | 10 s | 1 min |
| 1 | source: pins of 113's data and core | 5 s | 2 min |
| 2 | tool: pin and `--self-check` | 10 s | 2 min |
| 3 | labels: 9 meshes x 3 texture seeds x 2 paths; binding guard | 2 min | 10 min |
| 4 | train: 54 stacked fits | 10 min | 30 min |
| 5 | pre-check count, untimed: missed and charged bytes per arm and path; room per tier | 3 min | 15 min |
| 6 | schedule: CSVs, degeneracy guard, estimate from the quick run's rate | 2 min | 10 min |
| 7 | timing, coarse path: decide, stall and prefetch columns | 45 min | 70 min |
| 8 | timing, fine path, only if gated or asked | 60 min | 90 min |
| 9 | score: A/A first, then ratios and CIs | 1 min | 5 min |
| 10 | summary, with the power plan read again | 10 s | 2 min |

- Whole run: about 2 h 05 with stage 8, 1 h 05 without. Limit 3 h.
- Quick run first: one mesh, one texture seed, 36 views, about 5 min. It writes the measured upload rate.
- Stage 5 can stop the idea before any timing: room under 2 % on the gated path means 192 rests.

## 5. Arms and baseline

- **Baseline:** previous-frame feedback at 1 %, 113's rule, timed twice for the A/A control.
- **Learned:** 3 model seeds x 3 texture seeds per mesh; the worst of the 9 is the mesh's value.
- **Reported only:** the distance rule; the oracle (prefetch column only); the constant plan (count only); 113's stored
  models, untimed, as a check that the GPU retrain lands near 187's 9.2 to 11.5 points.
- **Fine path:** each step of 113's walk split into 8 (about 1.7 degrees per view, about 850 views). Costs a second label
  and train set (5 min) and about 60 min of timing.

## 6. Proposed gate: options for the owner

Common: per tier, the median over 3 meshes of the worst-seed pooled ratio; 95 % bootstrap over the 36 direction ids;
A/A half-width at most 0.5 % and ratio within 0.25 % of 1; BLOCKED on a degenerate learned arm or a budget that does not
bind; INCOMPLETE without RTX 3080, Turbo, or plan parity.

- **A (recommended): sync path gated, waste capped.** Timed number per view = decision time plus stall. Ratio and CI upper
  end below 1 in every tier, on the coarse path. Also required: the learned arm's charged upload time (stall plus
  prefetch) at most 1.5 times feedback's per tier. The fine path is reported, and a pass carries the words "at steps near
  13.6 degrees per view".
- **B: A on both paths.** A pass on the coarse path only is a conditional win with the step size stated. Costs stage 8.
- **C: everything in the number.** Decision, stall and prefetch summed, ratio below 1. Strictest; a loss is expected by
  construction (section 1).

## 7. Risks, and what would make a pass unearned

- Prefetch uploads left out without a cap, so the method uploads much more for free.
- Decision time outside the number, or timed for the learned arm only.
- Scoring on seed 20261313 or on 187's five seeds, or choosing seeds after seeing results.
- A pass on the coarse path stated without its step size. Feedback is weak at 13.6 degrees.
- The cap or the 8-way split changed after stage 5 has been read.
- The stall is microseconds per view against a 16.7 ms frame: a ratio below 1 may be no visible gain. Absolute times per
  view must be reported.
- Each timed sample replays the same uploads 64 times; driver caching may flatter all arms.
- The network memorises one scene's texture set: a per-scene fit, not a general predictor.
- Synthetic textures and a centre-only visibility test, as in 113.
- T250k_1 and T250k_3 sit 0.25 points from the binding edge: a fresh seed may block the run.

## 8. Files (all inside `playground/192_mip_residency_timed_retry/`)

- `README.md`, `run_all.bat`
- `configs/mip_residency_timed_retry.json`
- `scripts/run_flow.py`, `scripts/timed_retry_core.py`, `scripts/train_gpu.py`
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`, `cpp/src/nosp_x192_mip_residency_timed.cpp`
- `tests/test_mip_residency_timed_retry.py`

## 9. Tests (pure, no binaries, no GPU)

- Charged accounting: a stall-uploaded mip is not charged again; a hand-computed toy case.
- Feedback and oracle plans equal 187's on a toy path.
- Fine path: end points equal 113's poses, steps are 1/8 of the segment, direction ids are inherited.
- Weight export round trip; the float32 forward equals the torch forward on a sample.
- The gate spec, the cap, the A/A limits and the worst-of-9 rule.
- Binding and degeneracy guards block.
- Config: budget 0.01, fresh seeds differ from 20261313 and from 187's five.
- Static scan: no write under ideas 113, 187 or `_shared`; the power guard is the first call; the tool path is under
  `build-variants/x192/`.

## 10. Open questions for the owner

1. Gate: A, B or C.
2. Fine path: reported only in the same run, gated too, or left out.
3. Waste cap on charged upload time: 1.5 times feedback, 1.25, 2, or none.
4. Stage 5 before the tool is built: run labels, training and the count first, and build x192 only with room of 2 % or
   more on the gated path.
