# 70_onion_kmeans_fallback - gate summary (quick run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled combo cost / pooled SAH cost <= 0.99

Gate written in .ignore/implementation/plan_merge_ideas_66_70.md (idea 70), before any code or run; its threshold is CFG gate_max_ratio.

Gated row per mesh: the worst of the k-means seeds on cap_holdout.

| mesh | worst combo / SAH (gated) | row ok |
|---|---:|---|
| bunny | 1.00039 | fail |
| dragon_res4 | 0.99089 | fail |
| dragon_res3 | 0.99151 | fail |

## Per split, seed (reported)

| mesh | split | seed | combo / SAH [95 % CI] | onion / SAH | k-means / SAH | best single / SAH | per-view oracle / SAH | hit rate | agreement, distance | held-out views |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| bunny | interleaved | 1 | 0.98943 [0.97883, 0.99962] | 0.98926 | 0.99419 | 1.00000 | 0.98145 | 0.556 | 0.4, 0.2813 | 36 |
| bunny | interleaved | 2 | 0.99190 [0.98555, 0.99852] | 0.98558 | 0.99398 | 1.00000 | 0.98145 | 0.444 | 0.4, 0.1459 | 36 |
| bunny | interleaved | 3 | 0.99717 [0.98767, 1.00777] | 0.99598 | 0.99887 | 1.00000 | 0.98145 | 0.194 | 0.6, 0.1483 | 36 |
| bunny | cap_holdout | 1 | 1.00039 [0.99718, 1.00271] | 0.99090 | 1.00164 | 1.02628 | 0.98049 | 0.056 | 0.6, 0.1690 | 36 |
| bunny | cap_holdout | 2 | 0.99054 [0.98551, 0.99515] | 0.99076 | 0.99054 | 1.00000 | 0.98049 | 0.000 | 0.8, 0.1233 | 36 |
| bunny | cap_holdout | 3 | 0.99054 [0.98551, 0.99515] | 0.99076 | 0.99054 | 1.00000 | 0.98049 | 0.139 | 0.4, 0.2443 | 36 |
| dragon_res4 | interleaved | 1 | 0.96893 [0.95896, 0.98060] | 0.96723 | 0.97658 | 0.97956 | 0.96386 | 0.722 | 0.4, 0.2813 | 36 |
| dragon_res4 | interleaved | 2 | 0.97118 [0.95955, 0.98390] | 0.96686 | 0.97286 | 0.97956 | 0.96386 | 0.639 | 0.4, 0.1744 | 36 |
| dragon_res4 | interleaved | 3 | 0.96985 [0.96246, 0.97761] | 0.96956 | 0.97420 | 0.97956 | 0.96386 | 0.694 | 0.4, 0.2503 | 36 |
| dragon_res4 | cap_holdout | 1 | 0.99089 [0.98524, 0.99557] | 0.95970 | 0.99382 | 0.99398 | 0.95875 | 0.139 | 0.4, 0.2393 | 36 |
| dragon_res4 | cap_holdout | 2 | 0.96666 [0.96380, 0.96948] | 0.95941 | 0.96732 | 0.99398 | 0.95875 | 0.111 | 0.4, 0.2193 | 36 |
| dragon_res4 | cap_holdout | 3 | 0.96699 [0.96389, 0.96982] | 0.95941 | 0.96732 | 0.99398 | 0.95875 | 0.111 | 0.6, 0.2443 | 36 |
| dragon_res3 | interleaved | 1 | 0.98714 [0.98012, 0.99405] | 0.98380 | 0.99081 | 0.99420 | 0.98043 | 0.333 | 0.6, 0.2813 | 36 |
| dragon_res3 | interleaved | 2 | 0.98497 [0.97928, 0.98936] | 0.98384 | 0.98799 | 0.99420 | 0.98043 | 0.333 | 0.4, 0.1744 | 36 |
| dragon_res3 | interleaved | 3 | 0.98874 [0.97990, 1.00036] | 0.98417 | 0.98910 | 0.99420 | 0.98043 | 0.250 | 0.4, 0.1267 | 36 |
| dragon_res3 | cap_holdout | 1 | 0.99151 [0.98800, 0.99387] | 0.97864 | 0.99320 | 0.99927 | 0.97707 | 0.056 | 0.4, 0.2393 | 36 |
| dragon_res3 | cap_holdout | 2 | 0.97875 [0.97638, 0.98049] | 0.97827 | 0.97875 | 0.99927 | 0.97707 | 0.056 | 0.6, 0.2193 | 36 |
| dragon_res3 | cap_holdout | 3 | 0.97749 [0.97529, 0.97949] | 0.97827 | 0.97749 | 0.99927 | 0.97707 | 0.083 | 0.4, 0.2443 | 36 |

## What this does not say

- The method needs one stored tree per plane it uses. The memory of those trees and the cost of switching between them are not counted.
- Costs are counted composites from the recorded cost vectors, not timed.
- The per-view oracle is the cheapest plane on each held-out view, found by trying all of them; no selector can beat it.
- The baseline is SAH (the sahCost recorded per view). Best single plane is reported beside it.
