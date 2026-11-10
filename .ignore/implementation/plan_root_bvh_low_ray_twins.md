# Plan: why idea 75's gain vanishes at 32 rays per side (idea 84)

**Plan Status:** DONE 2026-11-10: PASS 3/3.

**Source:** the owner's goal of 2026-11-09 (`doc/NEXT_SESSION.md` section 1, work item 2). Backlog: `root-bvh-practical`. Folder, once built: `playground/84_root_bvh_low_ray_twins/`.

## 1. Why

Idea 82 timed idea 75's pick at 32 rays per side and lost the gain against the default SAH on the bunny and both dragons (0.997-1.000, CI upper at or above 1). Its own figures narrow the cause:

- Counted cost still shows the gain at 32 rays: pick / SAH is 0.975, 0.968 and 0.977, the same as at 64 rays. So the picks are still good.
- The pick still beats plain bvh-index in time at 32 rays on the bunny and dragon_res4 (0.985, 0.991).
- What moved is plain bvh-index against the SAH. On the bunny, from idea 82's table, it is about 0.996 at 128 rays, 0.999 at 64 and 1.014 at 32.

**Hypothesis.** In ideas 80 to 82 the default SAH tree is the only tree timed as two copies, for the A/A control. Its branch pattern is therefore replayed twice per round, and every other tree's once. A branch predictor can hold more of a short pass than of a long one, so the SAH arms gain most at 32 rays. Idea 80's README names this risk and says it would cause a false FAIL, not a false PASS.

**Test.** Time every tree as two copies, so that every tree is replayed equally. If the gain against the SAH returns at 32 rays, the three failures were the measurement's asymmetry. If it does not, the gain is really gone at 32 rays.

This idea changes no verdict of another idea. Idea 82 stays FAIL 17/20.

## 2. Gate (declared before any code or run)

Chosen by the owner by multiple choice on 2026-11-10: the gain must return under the symmetric design, against the SAH only, at 32 rays, with 16, 64 and 128 rays reported.

for every mesh (bunny, dragon_res4, dragon_res3), at 32 rays per side on the held-out unseen directions (cap_holdout), with the default SAH tree, plain bvh-index and the picked tree each timed as two separate copies: pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree < 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two arms of one tree never timed back to back. An A/A control of the two copies of each of the three trees must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, the verdict is INCOMPLETE, recorded BLOCKED.

GateSpec: every `mesh`, 3 units, `model_scored=False`. Row criteria: `ratio_vs_sah < 1`, `ci_upper_vs_sah < 1`.

## 3. Recipe (fixed before any run)

**Tool and method.** Idea 80's built tool, unchanged and pinned by sha256: every arm on a fresh tree copy, two arms of one tree never adjacent, 216 cap views per mesh, 20 warm-up and 50 timed rounds, idea 56's bootstrap (10000 resamples, seed 20261109, level 0.95), bucket 4, bins 16, Ct 1.0, Ci 1.2. Order seed 20261115.

**Picks.** Idea 75's, recomputed from its recorded 64-ray matrix and checked against the recorded ratio within 1e-9, at every density, as in idea 82.

**Symmetric design.** Per cap view the arms are `sah`, `sah_b`, `plain`, `plain_b`, `pick`, `pick_b`. On a view whose picked plane is rejected, the pick is plain bvh-index, so only the first four arms are timed and the pick takes plain's two times. The time of a tree on a view is the sum of its two copies' medians. The three A/A controls are `sah_b / sah`, `plain_b / plain` and `pick_b / pick`, the last over the views with a usable plane.

**Units, per mesh:** the symmetric design at 32 rays (gated) and at 16, 64 and 128 rays (reported), and idea 82's one-twin design (`sah`, `sah_b`, `plain`, `pick`) at 32 rays in the same session (reported).

Counted parity against the recorded costs is checked at 64 rays, where costs are recorded. Quick mode: the bunny's 32-ray symmetric unit only, 5 timed rounds, never a verdict.

## 4. Reported, not gated

- Per unit: pick / plain, plain / SAH, each with its CI; the three A/A ratios and half-widths; the counted pick / SAH from the tool's counted pass.
- The one-twin design at 32 rays beside the symmetric one, and their ratio per mesh.
- The trend of pick / SAH and plain / SAH across 16, 32, 64 and 128 rays under the symmetric design.
- A reported unit whose control fails is flagged and does not block the verdict.

## 5. Code

A new folder that calls existing code by path, pinned by sha256, and edits no other idea, the engine or `playground/_shared`. No new C++.

- `scripts/twin_core.py`: the arms file of the symmetric design and its reading, as pure functions with unit tests in `tests/`.
- `scripts/run_flow.py`: a `Pipeline` using idea 81's `sweep_core.py` for the pins, the picks and the mesh arguments, with its own timing, scoring and summary stages. The gated units are timed in their own stage.
- An independent read-only audit before the full run.

## 6. Limits

- A PASS shows the gain is there when every tree is replayed equally. It does not prove the predictor is the mechanism; the one-twin unit beside it only shows whether the asymmetry reproduces.
- A real renderer traces a tree once per frame, with no replay at all. Neither design is that case, and idea 83's swap measurement is the closer one.
- Traversal only, single thread, one laptop, three single-object meshes.

## 7. Execution log

2026-11-10, full run: PASS 3/3 (full run 2026-11-10, 947 s). With every tree timed as two copies at 32 rays per side, the pick / default SAH is bunny 0.979, dragon_res4 0.972, dragon_res3 0.981, every CI upper below 1, and all nine A/A controls clean (ratio 0.998-1.001, half-width at most 0.32 %). Idea 82's one-twin design, re-timed in the same session, again loses the gain: 0.996, 0.999, 1.000, with CI uppers above 1. So idea 82's three failures at 32 rays came from the measurement's asymmetry, not from the picks: the one-twin design reads 1.8-2.8 % higher than the symmetric one on the same day. The symmetric design keeps the gain at 16, 64 and 128 rays too (reported, 0.970-0.990). Idea 82's FAIL 17/20 stands as recorded. Which part of the processor causes the asymmetry is not shown. Reported units with a failed control: bunny 128 rays, dragon_res4 16 rays, dragon_res3 64 rays. Foreign load during the run 1.3-7.8 %, end sample 10.1 %.

2026-11-10: built. An independent read-only audit found no S0 and one S1, fixed before any run: the only counted parity check sits on the 64-ray units, which are reported, so a parity failure would have been flagged and the gated 32-ray units would still have decided. A parity failure now ends the flow INCOMPLETE. Known limit, as in ideas 80 to 82: a view with a rejected plane has four arms of two trees, so only alternating orders are legal.

2026-11-10: gate chosen by the owner by multiple choice and recorded in `.ignore/owner_decisions.md`, round 23.
