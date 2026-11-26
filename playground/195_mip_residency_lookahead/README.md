# Idea 195: mip residency with look-ahead prefetch (step 1, the untimed count, revised)

<!-- idea-card:start -->

**Abstract:** Idea 192 cut the stall uploads but moved four to five times the bytes of the previous-frame feedback. This idea asks whether a look-ahead batch of the next K views can choose the prefetches so that fewer bytes move. It also counts six simpler rules on the same stored network: hold, confidence threshold, feedback plus confident extras, averaged scores, level hysteresis, and nearest-level service. This step counts bytes and calls per view, untimed.

**Current status:** not run to a verdict. Step 1 built and revised; the count has not been run here.

**Scope (the owner's decision, 2026-11-26):** the count runs on idea 192's texture seeds 20280100, 20280200 and 20280300, which have stored networks. The test views of these texture seeds were already read by idea 192. This is a measurement, not a win claim. A timed step would use fresh seeds with newly trained networks.

**Formal declaration**

> Idea 195, step 1 (the untimed count) of plan_195: validity of the count against idea 192's stored count. Scope: idea 192's texture seeds; a measurement, not a win claim. Validity, for every run (one per mesh and texture seed, coarse path): every pinned file matches its pin. PASS means only that the count is valid. It never means that any arm wins.

- **Folder:** [`playground/195_mip_residency_lookahead/`](./)
- **Flow:** [`scripts/run_flow.py`](./scripts/run_flow.py)
- **Plan:** [`plan_195_mip_residency_lookahead_two_copies.md`](../../.ignore/implementation/plan_195_mip_residency_lookahead_two_copies.md), sections 3, 6 and 8

<!-- idea-card:end -->

Result: **COUNT DONE 2026-11-26 (valid; 5 minutes; 9 meshes x 3 texture seeds x 3 model seeds, coarse path; parity with idea 192's stored count holds on all three seeds; bytes and stalls, not time). Scope: 192's texture seeds, whose test views 192 already read; settings tuned on the path 192's networks were trained on; a measurement, not a win. Against previous-frame feedback (total charged bytes, then stall bytes; T100k / T250k / T500k): 192's network as it is 4.25 / 4.79 / 4.67 times the bytes with 0.38 / 0.27 / 0.23 of the stalls. LEVEL HYSTERESIS with P = 4 (the owner's suggestion: a texture keeps its loaded level unless the wanted one is two or more levels away or wanted for 4 views in a row) is the only arm BELOW feedback on both: 0.97 / 0.84 / 0.82 of the bytes and 0.76 / 0.61 / 0.67 of the stalls; with P = 2: 1.17 / 1.01 / 0.96 of the bytes, 0.74 / 0.48 / 0.54 of the stalls. AVERAGED SCORES (alpha 0.3) keep 192's low stalls (0.38 / 0.22 / 0.24) at 1.14 / 1.37 / 1.33 of feedback's bytes, a quarter of 192's. HOLD for 8 views: 1.69 / 1.78 / 1.83 of the bytes, stalls 0.52 / 0.46 / 0.44. NEAREST LEVEL in place of a stall: bytes as 192, stalls 0.27 / 0.18 / 0.16, with 5.8 / 8.8 / 16.6 MB served one level off. CONFIDENT-ONLY prefetch has MORE stalls than feedback (1.8 to 2.9 times): worse. LOOK-AHEAD with boosted scores: 2.51 / 2.70 / 2.77 of the bytes, stalls 0.51 / 0.36 / 0.34. Two arms tested nothing and are not findings: the strict look-ahead vote and feedback-plus-extras only add into budget left over, and at a 1 % budget the base plan always fills it, so they equal 192 and feedback exactly. The look-ahead idea could not work on this path at all: the constant-velocity guess of the next views is off by 61 degrees at the median (95th percentile 138); the walk is jumpy, so this is the wrong test condition for look-ahead, not evidence against it. GPU inference for the batch: about 300 to 317 microseconds per call whatever the size (batch 1: 306 per view, batch 4: 79 per view). Read with idea 196: every arm here still runs the network every view (6 to 30 microseconds), more than the upload time the best arm saves, so on a time metric against the fast feedback baseline none of them wins unless inference is skipped on most views. Not a win, not graduated.**

## Arms counted

Every arm is counted beside `feedback` (113's rule) and `learned_192` (192's rule, unchanged), for every model seed.

| Arm | Rule on idea 192's stored network |
|---|---|
| `lookahead_boost` | the plan step on scores boosted for held entries (uploaded within H views) and for prefetch candidates (voted by at least ceil(M K) of the next K predicted views). Tuned: 16 settings. |
| `lookahead_vote` | strict: the current decision is always kept; held entries, then candidates, fill only the budget left over. Tuned: 16 settings. |
| `hold_H` (H = 2, 4, 8) | no eviction for H views after an upload unless the budget forces it |
| `confident_t` (t = 0.5, 0.7, 0.9) | only entries with score above t; the budget may stay unused |
| `feedback_plus_t` | feedback's set first, then the network's entries above t fill what is left, most confident first |
| `averaged_a` (alpha = 0.3, 0.5, 0.7) | the plan step on an exponential average of the scores |
| `hysteresis_P` (P = 2, 4) | a texture keeps its loaded level unless the wanted level is two or more steps away, or one step away and wanted for P consecutive views |
| `nearest_level` | a missing level is served by a loaded neighbour one step away (coarser preferred); no upload is charged for the served level |

The quality loss is reported beside the bytes: the share of (view, texture) pairs served one level off (coarser and
finer separately), and the longest run of consecutive views a texture stays off. For the hysteresis arms this is a
would-be loss, since their stalls are still charged.

## Timing of the look-ahead batch

The batch computed at view b uses the poses up to b. It is therefore used from view b + 1, as idea 192's network and
feedback use only the poses up to b - 1. The first batch can only be used from the view after it.

## Stop rule (per arm)

Go only if the arm's total charged bytes are below `learned_192`'s in every tier, and its stall bytes are at most
`feedback`'s in every tier. The summary also prints, per arm, whether its total charged bytes are at or below
`feedback`'s. That is what a win with uploads counted would need.

## Network scores and parity

The parity arms (`feedback`, `learned_192`) on all three seeds are compared with idea 192's stored count (charged and
missed bytes, relative tolerance 1e-9). Scores come from idea 192's `predict_stacked` on CUDA when available, as idea
192's count did; otherwise from the numpy float32 forward. The summary names which one was used. The look-ahead votes
always use the numpy copy. A mismatch ends INCOMPLETE and names the run, the arm, the size of the difference and, when
CUDA is present, the first view whose decision differs. Idea 192 stores totals only.

## Tuning

Idea 192's networks were trained on the tuning path, so the tuned settings are optimistic. The 16 settings per
tuned arm are K in {4, 8}, N in {1, 2}, M in {0.5, 1.0}, H in {0, 4}. One setting per tier and arm: the lowest charged
bytes whose total stall is at most feedback's.

## Speed and run-time estimates (not measured)

The plan step is an exact vectorised version of idea 187's greedy rule (it drops entries that can no longer fit, then
takes the fitting prefix and skips one entry). Costs assumed from measurement: 0.12 ms per plan call at 744 entries,
0.23 ms at 1856 and 0.45 ms at 3720 (the three tiers, about 93, 232 and 465 textures).

- Count path: 108 views (106 scored) per mesh and seed; 9 combinations per tier; about 8900 plan calls per combination
  (votes, decisions, the approximation arms, both look-ahead arms, three model seeds). Estimate: about 10 s, 18 s and
  36 s per tier, about 65 s in all. Stage estimate 120 s, timeout 300 s.
- Tuning path: 2000 views per mesh; 3 meshes per tier; about 348k plan calls per tier. Estimate: about 42 s, 80 s and
  157 s per tier, about 280 s in all. Stage estimate 300 s, timeout 600 s.

These numbers assume the per-call costs above and the stated view counts; neither was measured in this step.

## What this does not say

- Bytes and calls, not time. Upload time is not measured in this step.
- A valid count is never a win. The seeds were already read by idea 192.
- The extrapolation of the next poses is constant velocity; its pose errors are reported.

## Files

- `scripts/run_flow.py`: the stages, run through the shared pipeline. Loads idea 113, 187 and 192 modules by path; never edits them.
- `scripts/lookahead_core.py`: the plan step, the vote tables, the arms, the accounting and the quality measures.
- `configs/lookahead.json`: meshes, tiers, seeds, the tuning grid, the approximation parameters, pins (empty until the main session fills them), stage estimates and timeouts.
- `configs/weights_pins.json`: sha256 of each stored network file the flow loads (empty until filled).
- `tests/test_lookahead_core.py`: toy tests for each rule, exactness of the plan step, parity of the accounting, text checks.
