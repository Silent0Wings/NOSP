# Losers hunt findings (2026-11-25), running notes of the main session

Hunters: read-only haiku, brief in `losers_hunt_brief_2026-11-25.md`. Not yet audited: every line below is a hunter's claim.

Legend: REAL = real loss; IMPL = implementation suspect; COND = conditions suspect; GATE = gate suspect; ? = unclear.

| idea | hunter verdict | conf | key claim | cheapest retry named |
|---|---|---|---|---|
| 20 | IMPL | med | failing cap seeds kept checkpoints from epoch 1 and 11; stale 0.514 threshold | retrain cap_holdout for seeds 7, 1337 with a minimum-epoch rule |
| 21 | GATE | high | every-seed rule on a 0.4 % margin; 7/8 | none (idea 23 passed 8/8) |
| 25 | REAL | high | 0/24, gross gain negative | none |
| 29 | GATE | med | 0.35 coverage floor above the 0.226 ceiling on cap units | none under this gate |
| 10 | GATE | med | W_cull 5.0 % on one shell, pooled 0.84 %; bunny only; W_ray structurally zero | W_cull on a second mesh |
| 11 | COND | med | 384 poses at 32x32 rays vs 6144 at 64x64 for siblings | k2, k4 W_cull at sibling settings |
| 12 | REAL | high | 0/24, gross negative | none |
| 13 | COND | med | 3 of the plan's entrants measured; bunny only | none for these entrants |
| 36 | ? | med | kNN hit rule accepts nothing even on idea 32's lossless reference (0 hits) | none while 32/36 stay closed |
| 37 | COND | med | every-scene gate; gain only on high_depth_complexity (view ceiling +6.27 %), bunny ceiling negative | new gate on H03/H04 alone |
| 38 | COND | med | pre-check on bunny_v240 only, 0.011 % vs 2 % | pre-check on high_depth_complexity |
| 39 | GATE | high | pre-check bar 2 % above the 1.94 % SAH cap: cannot pass | re-declared bar (owner) |
| 50 | REAL | high | 3/15 units; held-out mesh generalisation failure | none |
| 51 | COND | med | gate includes cap_holdout with about 1.3 % of room; surrogate weaker than same-size classifier | restate gate on interleaved rows, no new run |
| 52 | REAL | med | oracle pre-check -11.3 %, 0/48; bunny only | pre-check on a second mesh |
| 53 | ? | low | never tested; leans on idea 26's record (178 re-checks it) | none |
| 01 | REAL | high | model worse than best constant; kNN beats it | none |
| 02 | REAL | med | fair upper bound 0.172 % | none |
| 03 | ? | low | G1 excludes SAH as a candidate | recompute G1 with SAH from existing labels |
| 04 | IMPL | med | G1 missed by 0.031 points; family grid lacks the axis planes; conflicting stale reports | rebuild family on the 51-step grid, audit only |
| 05 | COND | low | bunny only; PCA needs anisotropic meshes; conflicting stale outputs | G1-only audit on anisotropic meshes (owner closed it) |
| 06 | IMPL | med | G1 passed (2.19 % headroom), model failed: loss ignores cost, family head at majority share | retrain with cost-weighted loss |
| 07 | REAL | med | best gain under 1 % on all 3 meshes | none |
| 08 | REAL | med | 0.318 % pooled; bunny only | G1-only on a contrasting mesh |
| 156 | ? | med | measurement gate, one A/A unit over the limit | none |
| 159 | IMPL | med | per-frame GPU select redone; label budget sums errors as additive; gate ignores whole mesh (at rest) | mixed-image label check |
| 31 | GATE | med | 80 views vs 256 minimum; same-mesh self arm fails 2/5 folds, gate unpassable; room about 0.2 % | none |
| 32 | REAL | high | hit rule accepts nothing; signal anti-correlated | none |
| 33 | GATE | high | G1 headroom passed (28 to 39 % of splats removed); scalar head fails only at the poles (0.9862 vs 0.99, 0.993 without the cap, ill-conditioned azimuth feature); teleport criterion cannot pass even for the oracle | fix pole feature; quality-aware teleport comparison; rescore existing rows |
| 34 | IMPL | med | builder overfits its label rays (+5.65 % own rays, -2.17 % fresh); kMin 1, leaf size forced to 16 | Gate 0 with separate build/selection rays, kMin 16-64 |
| 54 | ? | low | misses by 0.0008 to 0.007; 240 views vs 256 minimum; one mesh | rerun with at least 256 views |
| 55 | GATE | med | fails only on cap_holdout (ties); wins 6 % on interleaved; baseline chosen on held-out views | new gate with train-best baseline, splits scored apart |
| 57 | REAL | med | 2/3; Suzanne loses 0.3 % to a single tree | none |
| 58 | REAL | high | wall clock ties SAH; perfect picker gains about 1.4 % | none |
| 127 | COND | med | never timed; reuse envelope zero because idea 100's network answer flips nearly every frame; 0.1 % tolerance | none under this tolerance |
| 129 | REAL | med | kNN offset cap eta 0.41 vs 0.514; family at rest | none |
| 130 | IMPL | med | misses SAH by 0.19 %; offset head hits the oracle cell 3/600 (joint 21x25 arm: 224); planned variant offset-bins never run | 21x25 offset-bin head with expected-regret loss |
| 132 | ? | med | superseded by winners 145, 146 | none |
| 115 | ? | low | never timed; blocked by idea 100's degenerate seed network | none |
| 116 | REAL | high | 57 to 72 % slower, all ablations slower | none |
| 117 | COND | med | never timed; 1 % coverage budget saturates, radius fixed at 3 % of diagonal | larger hole budget or larger radius vs cell |
| 118 | IMPL | low | 84 to 125 % slower with no per-phase timers; A/A fails at one tier; growth-threshold arm built but never run | per-phase timers + the growth arm |
| 66 | IMPL | low | 2/3, bunny misses by 0.00007 CI; cell fill keeps the pick with the largest summed SAH cost, not its own cost; headroom 1.36 % | refill cells by lowest measured cost |
| 67 | IMPL | low | candidates exclude SAH; model trained on CPU; no headroom per owner audit | none |
| 68 | REAL | med | cache reproduces the model; model trees lose to SAH | none |
| 70 | REAL | med | onion alone misses on every cap row | none |
| 15 | REAL | med | probe fails off-trajectory; 40 views | none |
| 16 | COND | med | oracle only 1.1 % under SAH on bunny | none |
| 18 | IMPL | med | cap checkpoints chosen on non-cap views | superseded by 23 (PASS 8/8) |
| 19 | GATE | med | stale 0.514 bar; seed 1337 misses by 0.004 | superseded by 23 |
| 71 | COND | med | wins 11 % on bunny; both dragons have under 0.1 % of room; every-mesh rule | none (144 retried, failed do-no-harm) |
| 73 | GATE | med | **8/9 meshes pass** (e.g. sponza 8 % better); only curved_torus fails, which has 0.41 % oracle room; counted cost, not timed | conditional-good pattern: disclaimer gate (owner) |
| 74 | GATE | med | **8/9 pass** (0.91 to 0.995); only curved_torus (0.41 % room) | same as 73 |
| 76 | GATE | med | **8/9 pass** (0.948 to 0.995); only curved_torus | same as 73 |
| 104 | COND | med | ties front-to-back (1.0003) on far views with 1.25-1.48 overdraw; variant 104b (near views, heavier shader) at rest, never run | 104b overdraw-only pre-gate |
| 109 | COND | med | baseline keeps 94.5 % at shell 1.75 (no room); CPU ONNX inference outside the ratio; later winners 146/162 are the table versions | none (covered by 146, 162) |
| 112 | IMPL | med | 13 to 36 % slower; 3-bucket cut makes 70 state switches vs 23; overdraw never measured; CPU inference outside ratio | one depth bucket + overdraw count |
| 113 | GATE | med | never timed; 2 % budget does not bind on 5/9 meshes; synthetic textures | 1 % budget (owner option) |
| 95 | GATE | med | blocked by a hole rule; idea 96 re-ran and passed | none (96 passed) |
| 99 | IMPL | med | 17x slower: CPU miss path (features, ONNX, mask over all triangles, index upload); rebuilt as winner 125 | none (125) |
| 102 | IMPL | med | walk stops at the root: labels whole-mesh by construction, no per-node signal; CPU training; line at rest | below-root label-variation check on recorded labels |
| 103 | ? | med | blocked by idea 100's degenerate network; diagnostic shows a tie | none |
| 120 | REAL | med | still fails 2/3 tiers with inference free (sweep 2026-11-18) | none |
| 121 | GATE | med | gated arm has no per-triangle back-face cull; the reported "cells" arm is 0.58 to 1.00 of the baseline on all 9 meshes | re-score existing draws with the cells arm (owner: gate change) |
| 122 | GATE | med | 17 to 63 % slower; mutex hand-off inside the timed region; superseded (125 won, 155 failed) | none |
| 124 | IMPL | med | 1/3 tiers; CPU ONNX 0.79 ms per view outside the gate; 6 to 78 % of views under 40 dB; **variant 154 (GPU inference + quality fixes) BUILT, NEVER RUN, at rest** | run 154 |
| 45 | GATE | low | never scored; pre-check rate depends on frame count | owner redefines the pre-check |
| 46 | REAL | med | wins 5 % on interleaved, cap fold has no room; regret arm ties CE | none |
| 48 | REAL | med | curriculum ties control; 240 views vs 256 | none |
| 49 | REAL | med | 5 meshes too few for a mesh embedding | none |
| 40 | IMPL | med | fallback never fired on any held-out unit; retried as 141 (FAIL 4/6) | none (fix gate first) |
| 41 | REAL | med | best-case arm gains 0.04 to 0.49 % vs 1 % | none |
| 42 | REAL | med | 1.0 to 1.5 % vs 2 % bar; ceiling 0.95 to 1.52 % | none |
| 44 | REAL | high | charged oracle above the bar on cap folds | none |
| 78 | GATE | med | **20/25 meshes pass**; 4 of 5 misses within 0.3 % of a fixed arm; every-mesh rule; counted cost | conditional-good pattern (owner closed at 1.6 % room) |
| 82 | IMPL | high | 17/20; timing order asymmetry of 1.8 to 2.8 %; fixed and re-timed as idea 84 (PASS 3/3) | none (84) |
| 88 | REAL | med | no scene-type advantage; 8 meshes per type | none |
| 89 | GATE | med | 24/35; hole limit later dropped by the owner; ideas 96, 98 pass | none (96, 98) |
| 60 | REAL | high | oracle only 0.11 to 0.15 % better than SAH | none |
| 63 | ? | low | 6/8; seed 1606 cap checkpoint from epoch 1 of 31 (same near-untrained-checkpoint pattern as 20) | retrain that seed's cap run |
| 64 | ? | low | 7/8; one member at -0.09 sinks one ensemble; a member with -inf eta | retrain member 2026 cap |
| 65 | COND | med | bunny wins 5 to 14 % (counted); dragons have no room; time-priced bunny reading is worse (1.18) | none |
| 141 | GATE | med | 4/6; both cap misses are against a baseline chosen over the whole sidecar incl. held-out views (about 14 % cheaper than the training-chosen best single) | re-score stored cap views vs training-chosen best single, no run |
| 144 | IMPL | med | bunny passes; dragon_res4 unseen 1.0057; 828/900 cap views in cells with no training view; owner-ordered tighter abstain rule never built | re-score with tighter abstain, no run |
| 148 | ? | med | BLOCKED by 33 % table coverage (rule 50 %); gated ratios pass (0.79 to 0.80) | coverage-aware table pre-check on stored data |
| 155 | REAL | high | fixed mask 3.3 to 8.6x faster | none |

## Audit A (fable, read-only): 73, 74, 76, 78, 37, 55: RETRY_WORTH none

- 73, 76: ALREADY_COVERED by winner 75 (same kNN lookup on the better substrate; 75 beats them on 7 of 9 meshes, torus included). Hunter's "sponza 8 % better" was the constant plane (0.9187 vs 0.9192).
- 74: NOT_WORTH; soft labels add nothing over hard cross-entropy; 58 timed the same kind of tree and tied SAH. Residue: on high_depth_complexity the network picker (0.88 to 0.91) beats 75's kNN picker (0.944): a new variant of 75, not a retry.
- 78: ALREADY_COVERED; its conditional reading is winner 81 (PASS 26/26, timed).
- 37: NOT_WORTH; measured gain on H03/H04 is 1.6 % counted with culling 3.8 % worse. Redesign lead (finer cells, SAH as a variant) would be a new idea.
- 55: ALREADY_COVERED negatively; the interleaved win rests on one price for all structures (uniform grid measured 18.05 ns vs the 11.84 ns used); 156 measured no room in real time.
- Tracker: todo.md lines for multi-mesh-rerun-37 and -55 look stale against decision item 139.

## Audit B (fable, read-only): 33, 34, 06, 20, 63, 64, 112, 04, 66: RETRY_WORTH 33, 34 (weak)

- 33: RETRY_WORTH. Oracle removes 29.4 % of keys on held-out views; the teleport criterion compares keys only and the oracle itself fails it (run_flow.py:393-395); pole feature defect confirmed (feature_encoder.py:87-92). But the scalar head also misses eta (0.5245 vs 0.70), which the pole fix alone cannot close. Retry = new variant on the existing dataset: pole-safe features, pinball loss with separate selection and calibration splits, teleport test at matched quality (owner declares the gate). CPU minutes to an hour. Counted keys on bunny-derived splats only, no timing. Diagnosis medium, pass low.
- 34: RETRY_WORTH (weak). Candidates built and scored on the same rays (DsbCollect.hpp:215-218), kMin 1 confirmed; "leaf forced to 16" wrong (cold leaves only); "-2.17 % fresh" unverified. Gate-0-only rerun in a variant folder: one C++ rebuild + about 30 CPU minutes; likely 2 to 4 %, still under the 5 % bar; value is a clean answer.
- 06: ALREADY_COVERED by winner 09; extra families add 0.27 points; owner declined reopening.
- 20, 63, 64: ALREADY_COVERED by 177 (checkpoint question settled; far bands stay under 0.514 with the early stop fixed).
- 112: NOT_WORTH; the one-bucket fix is the baseline itself; depth ordering buys at most about 3 % on far views.
- 04: ALREADY_COVERED by 157 (graduated). 66: ALREADY_COVERED (fill by measured cost is the plain table of 65/73).

## Audit C (fable, read-only): 121, 141, 144, 148, 124/154, 118, 117, 113, 104: RETRY_WORTH 118, 113 (pre-check only)

- 118: RETRY_WORTH. Hunter wrong that the growth arm was never run: it is in the full run and reads 0.59 / 0.50 / 0.65 of the baseline time (CI upper 0.71 / 0.58 / 0.86) with SAH quality 1.009 / 1.026 / 1.036 against a limit of 1.0 (07_score/scores.json). Suspected defect in the learned arm: its growth feature is measured against frame 0 (nosp_x118_refit_or_rebuild.cpp:364) while the growth arm resets its reference after a rebuild (:334), so a moved subtree stays "bad" and is rebuilt every later frame (read from code, not profiled). Retry: variant with since-last-rebuild features, tau chosen by measured SAH, per-phase timers. CPU minutes (train about 37 min, timing about 20 min). Honest best case: the learned arm reaches 0.5 to 0.65; the no-network threshold may match it (then UNEARNED). Gate counts update time and SAH sum, not query time.
- 113: RETRY_WORTH as an untimed pre-check only: count missed mip bytes at a 1 % budget (binds on all 9 meshes), feedback plan vs oracle, on the stored path; time only if room is above 2 %. Needs the owner's yes on the budget. Expectation low (sibling 105 lost 50 to 92 %).
- 121: ALREADY_COVERED by 147/125/145; the "cells" arm gets an untimed CPU back-face strip, so it is not a fair arm.
- 141, 144: NOT_WORTH; a re-score against the training-chosen single would read 6/6 but is hollow (that single is 16.4 % worse than tinybvh on the cap; real room 0.003 %); 156 measured no room in time; family rested.
- 148: ALREADY_COVERED by winner 164.
- 124/154: NOT_WORTH; 154 quick run exists (FAIL on a 1160-triangle mesh, nothing to judge); 159 showed the labels fail the picture floor (25 to 55 % of best-case views under 40 dB); line rested.
- 117: NOT_WORTH (a larger miss budget is matched by a no-network quantile table). 104: NOT_WORTH (learned order has more overdraw than front-to-back on all 9 meshes).
- Tracker: todo.md run-failure-audit-probes (104b, 105b) still open and high priority although rested 2026-11-20.

## Final shortlist after audit

1. 118 (variant, CPU about 1 h), 2. 33 (variant, CPU up to 1 h, owner gate), 3. 34 (Gate-0-only, CPU about 30 min + rebuild, weak), 4. 113 (untimed pre-check, owner budget, low expectation).
New-idea leads (not retries): a network picker over winner 75's joined trees; idea 37 with finer direction cells and SAH kept as a variant.
Everything else: real loss, or already covered by a later idea, or rested for a measured reason.
