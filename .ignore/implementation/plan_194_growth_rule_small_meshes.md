# Plan: idea 194, the growth rule on small meshes (no network; from idea 184's run)

Status: PLAN, 2026-11-26. Folder `playground/194_growth_rule_small_meshes/`. **OWNER'S CHOICE (multiple choice, 2026-11-25,
decision 285): speed gate, 2 % quality loss allowed.** Nothing built, nothing run.

## 1. Where it comes from

Idea 184 timed three ways to keep a moving mesh's tree usable, per frame:

- **Engine rule:** refit every box; rebuild the whole tree when its SAH sum passes 1.2 times its value after the last rebuild.
- **Growth rule (no network):** refit every box; rebuild only the subtrees (top five levels, 31 candidates) whose box area
  has grown past a factor tau times its area at its last rebuild.
- **Learned rule:** the network of 184. It lost; it is not part of this idea.

184's reported-only numbers for the growth rule against the engine rule (`playground/_output/184_refit_or_rebuild_reset/full/10_score/scores.json`, `reported.growth`):

| Tier | Time, growth / engine | CI upper | SAH sum, growth / engine |
|---|---|---|---|
| T100k | 0.53 (47 % faster) | 0.75 | 1.010 |
| T250k | 1.17 (17 % slower) | - | 0.997 |
| T500k | 1.13 (13 % slower) | - | 1.000 |

So the rule pays on small meshes only, with a tree about 1 % worse. In 184 it was a reported arm on 3 meshes whose tau
was tuned to match the engine rule's quality; it was never the gated claim.

## 2. The claim

On small meshes (about 100k triangles), the growth rule updates the tree faster than the engine rule, with tree quality
at most 2 % worse. Under the owner's rule of 2026-11-25 (quality may drop for a stated, measured speed-up; the loss is
always reported beside the gain).

## 3. Gate (the owner's choice) and what in it is mine

**Gate:** on fresh small meshes and new motion paths, the pooled single-thread update time of the growth rule divided by
the engine rule's is below 1, with the upper end of its 95 % bootstrap CI over whole motion paths below 1; and the pooled
SAH sum of the growth rule divided by the engine rule's is at most 1.02. Median over the meshes; every mesh's own ratio
is reported.

Parts that are my additions, in plain words (the owner approved them in the question; they are not his wording):

1. **The 2 % quality limit.** 184 measured 1.0 %; 2 % leaves room for other meshes. Without a limit the rule could win by
   never rebuilding (the always-refit arm is 76 % faster with a tree 4.5 % worse).
2. **Fresh meshes and new motion paths.** 184's three T100k meshes and its paths 16 to 31 were already read. Without fresh
   data the gate would only re-read 184's number.
3. **One tau for all meshes, chosen before the test.** tau is chosen on calibration paths of the calibration meshes only
   (largest speed-up whose SAH ratio stays at most 1.02), then frozen. Without this a per-mesh tau would be tuned on the
   data it is tested on.
4. **A/A control** (the engine rule timed twice) with limits 1.5 % on the ratio and on the half-width, the limits the
   owner set for idea 192. A failed control gives INCOMPLETE.
5. **Degenerate guard:** if the growth rule never rebuilds, or the engine rule never rebuilds, on a mesh, the verdict is
   INCOMPLETE (the comparison would be against nothing).

Reported only, never gated: where the rule stops paying as size grows (T250k and T500k, timed the same way), the
always-refit and interval arms, the per-mesh spread.

## 4. Data

- **Calibration meshes:** 184's three T100k meshes (idea 96's merged meshes at idea 95's T100k tier), paths 12 to 15.
- **Test meshes:** at least 6 fresh meshes near 100k triangles that 184 never timed. Source, in order of preference:
  (a) further merged meshes built with idea 95's T100k recipe from mesh sets idea 96 did not use; (b) single meshes of
  80k to 130k triangles from `external/3d`. The list is fixed in the config, with sha256 pins, before any timing.
  OPEN POINT for the build: confirm at least 6 such meshes exist; if fewer than 4 exist, stop and bring it to the owner.
- **Motion paths:** new paths 32 to 63 of the same generator (`split_motion_paths` of 184, new ids, same construction), 32
  frames each. Paths 0 to 31 are not used for the test.

## 5. Code

- No new C++ if 184's tool is enough: `build-variants/x184/bin/nosp_x184_refit_reset.exe` already times
  `baseline`, `growth:TAU`, `always_refit`, `interval:K` with phase timers. The new idea calls it (pinned sha256) and never
  edits 184. If the tool cannot take path ids above 31 or the fresh meshes need a different tree export, the flow builds
  its own copy of the tool in its folder (x194); 184's folder stays untouched.
- `scripts/run_flow.py`: stages source (pins, mesh list) -> tree and motion export -> calibrate (tau on calibration
  meshes and paths) -> timing (Turbo, power guard before and after, 60 timed rounds, arms: baseline, baseline_b, growth,
  always_refit, interval_8) -> score -> summary. Every stage has an estimate from 184's measured rates (about 6 minutes
  per T100k mesh at 150 rounds on 11 arms; here 5 arms and 60 rounds, about 1.5 minutes per mesh) and a timeout of twice
  that.
- Breakdown in every report: time per part (refit, SAH terms, root choice, rebuild, second refit) with shares, one
  sentence naming the part that decides. No network, so no inference; the report says so.
- Tests: gate arithmetic, tau choice on toy numbers, the control limits, pins, no random outside split functions.

## 6. Run order

Build by a worker, audit, small tests, quick run, then one full timed run alone (no other work, no session activity).
Expected full time: about 30 minutes for 9 small meshes plus the reported larger tiers.

## 7. What a result means

- PASS: a no-network winner for small moving meshes; it graduates; the book page states the quality loss beside the gain
  and the size above which it stops paying.
- FAIL on time: 184's 47 % did not carry to fresh meshes; loser, with the per-mesh spread.
- FAIL on quality: report the speed at the 2 % limit and the limit at which it would pass; no change to the gate after
  the run.
