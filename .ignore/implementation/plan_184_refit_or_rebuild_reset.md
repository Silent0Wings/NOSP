# Plan: idea 184, refit or rebuild with features that reset (retry of loser 118)

Status: PLAN, 2026-11-25. **OWNER'S CHOICE (multiple choice, 2026-11-25): gate A, strict, two references: the network faster than the growth rule and than the engine rule (CI upper end below 1), SAH at most both.** (The line that follows was written before that choice.) Folder `playground/184_refit_or_rebuild_reset/`. Gate NOT decided: the options in section 7
wait for the owner's multiple choice. Nothing built, nothing run.

## 1. What 118 did and why it lost

118 timed one tree update per frame on 9 meshes and 8 held-out motion paths. The learned arm refits, scores 31 candidate
nodes (depth 4 or less) with a 6-weight logistic, and rebuilds the marked subtrees. The baseline refits and rebuilds the
whole tree when SAH passes 1.2 times its last-rebuild value.

Result (`playground/_output/118_refit_or_rebuild/full/verdict.json`, `07_score/scores.json`):

| Tier | Learned / baseline time (CI upper) | Learned SAH / baseline | Growth arm time | Growth arm SAH |
|---|---|---|---|---|
| T100k | 2.25 (2.88) | 0.98 | 0.59 | 1.009 |
| T250k | 2.08 (2.58) | 1.01 | 0.50 | 1.026 |
| T500k | 1.84 (2.37) | 1.03 | 0.65 | 1.036 |

**Why INCOMPLETE:** the A/A control failed at T100k (1.0041, half-width 0.537 %; limits 0.25 % and 0.5 %). A T100k block
lasts only about 1.2 ms, and A and B medians differ by up to 1.7 % on one path.

**Why it lost:**
- **Growth feature never resets.** It is measured against frame 0 (`cpp/src/nosp_x118_refit_or_rebuild.cpp:364`,
  `scripts/refit_or_rebuild_core.py:400`). A rebuild does not shrink a moved box back to its frame-0 size, so a marked
  node stays marked.
- **Frame count never resets.** It counts from the path start (`cpp:350`, `core:401`).
- **Rebuild counts show it.** Learned rebuilt 1.7 to 3.2 roots per frame, the growth arm 0.25 to 0.51, the baseline 0.03 to 0.09.
- **Labels never saw a rebuilt tree.** They use the frame-0 topology only (`core:358-414`; the open TODO at `scripts/run_flow.py:381`).
- **Tau ignored SAH and time.** It came from a fixed budget, "rebuild at most 5 % of refit-ok nodes" (`core:77`, `core:458-485`).

## 2. Where the code contradicts the backlog brief

1. **"118 measured growth against frame 0"** is true only for the learned feature. The no-network growth arm already uses
   the since-last-rebuild reference (`cpp:88`, `cpp:323`, `cpp:334`; `core:227-248`). That arm is not new, and it already
   beat both the learned arm and the baseline on time.
2. **The growth arm missed quality, not time.** Its tau came from a proxy on the frame-0 topology. The proxy said SAH at
   most 1; the measured value was 1.009 to 1.036.
3. **"CPU only" cannot hold for the fit.** 118 fitted its network in numpy on the CPU (`core:423-446`), which the
   no-CPU-training rule forbids. In 184 the fit runs on the GPU; everything else is CPU.
4. **No arm in 118 met both time below 1 and SAH at most 1.** "SAH at most the baseline's" is a tight bar against a
   baseline that rebuilds the whole tree.
5. **Stage timeouts do not exist in shared code** (`_shared/pipeline.py:297`, `_shared/flow_common.py:145`). 184 needs its
   own wrapper in its folder.
6. **The shared phase schema has no rebuild phase.** 184 writes its own detailed phase file and maps it onto the shared columns.
7. **"About 1 hour" is generous.** 118 took 57 min, of which 37 min was Python label building. 184 moves that into the
   tool: about 35 min.

## 3. What 184 changes

- **Features reset on rebuild.** Per candidate, the tool keeps the box area, the diagonal and the frame number at its last
  rebuild, and resets them for every candidate under a rebuilt root.
- **Labels come from live trees.** A `--dump` mode runs the growth rule at three thresholds on the training and
  calibration paths and writes, per frame and candidate, the features, the refit SAH of the subtree and the SAH of a
  fresh split of the same groups.
- **Target is a number, not a class:** log(refit SAH / fresh-split SAH).
- **Tau by measurement, the same rule for both arms.** On the 4 calibration paths the tool replays each tau of a grid.
  The chosen tau is the fastest measured one whose measured SAH sum is at most the baseline's. None qualifies: INCOMPLETE.
- **Per-phase timers.** A profile pass after the gated rounds times refit, SAH sum, features, inference, root choice,
  rebuild and second refit. The sum must be within 5 % of the gated time.
- **A/A fix.** Each timed block repeats the path K times so the block lasts at least 5 ms. A second A/A pair on the growth arm.
- **More bootstrap units:** 32 paths instead of 24. Paths 0 to 23 are identical to 118's; held out: paths 16 to 31.

## 4. Data, model, features, device

- **Data:** idea 96's 9 merged meshes and idea 95's `groups.csv` files, read at their pins. Motion from 118's
  `split_motion_paths`, loaded by path. Split: 12 training, 4 calibration, 16 held-out paths.
- **Model:** one small MLP per mesh and seed, 7 inputs, 8 hidden, 1 output, 3 seeds, MSE loss. About 12k to 36k rows per mesh.
- **Features (all from the arm's own live tree):** log(1 + triangles under the node / mean per group); depth / max depth;
  log(area now / area at last rebuild); centre move since the previous frame / diagonal at last rebuild; log(1 + frames
  since last rebuild); log(area now / area in the previous frame); the parent's area-growth feature.
- **Training device:** GPU, through `playground/_shared/gpu_train.py`, called and not edited.
- **Inference device:** CPU, scalar C++ inside the tool, inside the timed block, because its answer drives CPU tree work.

## 5. Stages (full run)

| # | Stage | Device | Estimate | Timeout |
|---|---|---|---|---|
| 0 | Build tool into `build-variants/x184` (before the flow) | CPU | 2 min | 10 min |
| 1 | source: pins and recorded inputs | CPU | under 1 min | 2 min |
| 2 | tool: pin and `--self-check` | CPU | under 1 min | 2 min |
| 3 | tree: 118's and 100's helpers by path | CPU | under 1 min | 2 min |
| 4 | motion: 32 paths per mesh | CPU | under 1 min | 3 min |
| 5 | dump: features and labels from live trees | CPU | 3 min | 10 min |
| 6 | train: 27 networks, 3 stacked per mesh | GPU | 2 min | 10 min |
| 7 | headroom: oracle arm (true labels, untimed) and growth on calibration paths | CPU | 2 min | 6 min |
| 8 | calibrate: tau grid, growth and 3 learned arms | CPU | 4 min | 12 min |
| 9 | timing: all arms, 5 warm-up and 150 rounds, then the phase pass | CPU | 18 min | 30 min |
| 10 | score: guards, A/A, ratios, CIs | CPU | under 1 min | 3 min |
| 11 | summary: gate, breakdown, guard report, reported arms | CPU | under 1 min | 2 min |

Total about 35 min (queue estimate 40). Quick run: one mesh pair, one seed, 3 rounds, about 2 min, never a verdict.
The timing is CPU work but still a timed run: quiet machine, Turbo, the shared guard first.

## 6. Arms and baseline

Timed in the same rounds: `baseline` and `baseline_b` (the engine rule and its A/A twin); `growth` and `growth_b` (the
no-network threshold with measured tau, and its twin); `learned_seed{1337,2024,7}`; `always_refit` and `interval_8`
(reported only). Replay only (SAH, untimed): `always_rebuild` and the oracle arm.

The gated-against arm is `growth`. The engine `baseline` is the second reference.

## 7. Gate options (PROPOSED; the owner chooses)

Shared: per tier, 3 meshes, worst of 3 seeds, pooled over 16 held-out paths, joint path bootstrap (10000 resamples), both
A/A pairs within 0.25 % and 0.5 %, the degenerate guards.

- **A. Strict, two references (recommended).** Learned / growth time: median below 1 and CI upper below 1. Learned /
  baseline time: CI upper below 1. Learned SAH at most growth's and at most the baseline's. A pass means the network
  beats both the engine rule and the tuned threshold at no quality loss.
- **B. Growth only, with a tolerance.** Learned / growth time CI upper below 1 and learned SAH at most growth's. SAH
  against the baseline may be up to 1.02 and is reported. Easier; a pass says "better than a threshold".
- **C. Margin gate.** As A, but learned / growth CI upper below 0.98, so a tie inside the noise cannot pass.

In every option, if the headroom stage shows the oracle arm gains under 2 % over growth at equal SAH, the run is recorded
as "no headroom"; the owner decides whether that is FAIL or a measurement.

## 8. Risks and what makes a result unearned

- **Most likely outcome: a tie with growth.** The area-growth feature alone is the growth rule. The headroom stage shows
  this in 2 minutes, before the timing stage.
- Unearned if the learned arm equals growth (same roots and SAH on every frame: a degenerate guard, INCOMPLETE).
- Unearned if any reported arm is as fast with SAH no worse.
- Unearned if tau was tuned on held-out paths, or with a different rule than growth's.
- Calibration drift: with only 4 calibration paths, held-out SAH can land above 1 for both arms. That is a FAIL on
  quality, not a rerun with a new tau.
- The A/A may still fail at T100k. The quick run checks the control at full limits first.
- Limits carried over from 118: group boxes are cubes from area, motion is synthetic, one network per mesh (held out by
  path, not by mesh).

## 9. Files in the new folder

- `README.md`, `run_all.bat`
- `configs/refit_reset.json` (pins, split, grids, timeouts)
- `scripts/reset_core.py`, `scripts/run_flow.py`
- `cpp/CMakeLists.txt`, `cpp/build_tool.bat`
- `cpp/src/nosp_x184_refit_reset.cpp`, `cpp/src/x184_tree.hpp`, `cpp/src/x184_tree.cpp` (copied from 118, then changed; 118 untouched)
- `tests/test_refit_reset.py`

## 10. Tests (pure, no binaries)

- After a rebuild, the area-growth and frames-since features are 0 for every covered candidate and unchanged for the
  others. This is the 118 bug.
- Paths 0 to 23 equal 118's; train, calibration and held-out ids are disjoint.
- The tau chooser picks the fastest eligible tau, gives INCOMPLETE when none is eligible, and is the same function for
  growth and learned.
- Guards on hand cases: never rebuilds, always rebuilds, flat score, identical to growth, baseline never rebuilds.
- The unearned mark fires when growth or an ablation is as fast with SAH no worse.
- The weights file round-trips, and the Python reference MLP matches hand numbers.
- The phase mapping sums to the shared columns and trips the 5 % check when it should.
- The config has every pin and an estimate and timeout for every stage.
- The train stage has no CPU fit path.
- Tool `--self-check`: reference reset under a rebuilt root; a hand-built network that copies the area-growth feature
  chooses the same roots as the growth arm.
