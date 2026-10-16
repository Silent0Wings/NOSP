<!-- family-comparison-report E row, generated 2026-10-15 -->

> **How produced (counts only, no timing):**
> `nosp_datagen --out b64.nospds --views 64 --rays 32 --families view_depth,camera_frame,free_oriented,pca` (canonical bunny, Fibonacci scatter, relax 50; orbit min NN 22.27 -> 24.78 deg), then `nosp_family_compare --dataset b64.nospds --out ...`.
> **Scope:** 64 views x 32x32 rays, one seed (1337), tie tolerance 0.1 %. A 16-view / 16x16 run gave the same ordering (axis first at both budgets). **Not yet in this report:** orientation-angle histograms and per-level hierarchical wins (entry sub-items still open).

# Split-family comparison

Source: `C:/Users/silent/AppData/Local/Temp/claude/c--Users-silent-Github-NOSP-/7483d263-def5-4261-ada9-4af7e66201b2/scratchpad/fc/b64.nospds`, 64 views. Costs are the shared composite traversal cost; +inf candidates are excluded. Ties: within 0.1 % of the view's best.

## Full budget

| family | candidates | valid views | mean oracle cost | mean headroom vs SAH % | outright wins | shared wins | best fixed candidate | its mean cost | view dependence % |
|---|---|---|---|---|---|---|---|---|---|
| axis | 153 | 64 | 9770.4624 | 1.260 | 36 | 18 | 73 | 9902.9312 | 1.338 |
| view_depth | 19 | 64 | 10279.1500 | -3.821 | 0 | 0 | 12 | 10543.2688 | 2.505 |
| camera_frame | 75 | 64 | 10061.2562 | -1.636 | 1 | 1 | 66 | 10543.2688 | 4.572 |
| free_oriented | 525 | 64 | 9801.6125 | 0.941 | 9 | 18 | 87 | 9965.1125 | 1.641 |
| pca | 75 | 64 | 10202.0375 | -3.123 | 0 | 0 | 16 | 10305.2313 | 1.001 |

Equal budget: every family subsampled deterministically (evenly spaced) to 19 candidates.

## Equal budget

| family | candidates | valid views | mean oracle cost | mean headroom vs SAH % | outright wins | shared wins | best fixed candidate | its mean cost | view dependence % |
|---|---|---|---|---|---|---|---|---|---|
| axis | 19 | 64 | 9859.9687 | 0.338 | 50 | 3 | 76 | 10015.0187 | 1.548 |
| view_depth | 19 | 64 | 10279.1500 | -3.821 | 0 | 1 | 12 | 10543.2688 | 2.505 |
| camera_frame | 19 | 64 | 10153.2374 | -2.551 | 3 | 1 | 65 | 10561.0624 | 3.862 |
| free_oriented | 19 | 64 | 10009.3000 | -1.164 | 8 | 1 | 511 | 10147.9563 | 1.366 |
| pca | 19 | 64 | 10338.7063 | -4.485 | 0 | 0 | 13 | 10516.1813 | 1.688 |

## Verdict

- At full budget, axis has the lowest mean oracle cost (9770.4624) and wins 36 of 64 views outright.
- At equal budget (19 candidates each), axis has the lowest mean oracle cost (9859.9687) and wins 50 of 64 views outright.
- The most view-dependent family is camera_frame: its per-view oracle beats its best single fixed candidate by 4.572% on average (the most a view-conditioned model choosing within it could gain).
