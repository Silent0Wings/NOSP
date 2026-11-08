# 70_onion_kmeans_fallback - gate summary (full run)

gate: for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out unseen directions (cap_holdout), pooled combo cost / pooled SAH cost <= 0.99

Gate written in .ignore/implementation/plan_merge_ideas_66_70.md (idea 70), before any code or run; its threshold is CFG gate_max_ratio.

Gated row per mesh: the worst of the k-means seeds on cap_holdout.

| mesh | worst combo / SAH (gated) | row ok |
|---|---:|---|
| bunny | 1.00054 | fail |
| dragon_res4 | 0.97382 | pass |
| dragon_res3 | 0.98753 | pass |

## Per split, seed (reported)

| mesh | split | seed | combo / SAH [95 % CI] | onion / SAH | k-means / SAH | best single / SAH | per-view oracle / SAH | hit rate | agreement, distance | held-out views |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| bunny | interleaved | 1 | 0.98761 [0.98568, 0.98943] | 0.98768 | 0.99341 | 1.00000 | 0.98499 | 0.687 | 0.4, 0.1327 | 1200 |
| bunny | interleaved | 2 | 0.98745 [0.98554, 0.98927] | 0.98752 | 0.99333 | 1.00000 | 0.98499 | 0.689 | 0.4, 0.1222 | 1200 |
| bunny | interleaved | 3 | 0.98768 [0.98575, 0.98950] | 0.98772 | 0.99322 | 1.00000 | 0.98499 | 0.684 | 0.4, 0.1352 | 1200 |
| bunny | cap_holdout | 1 | 0.99789 [0.99643, 0.99929] | 0.99349 | 0.99922 | 1.00000 | 0.98643 | 0.144 | 0.4, 0.1238 | 900 |
| bunny | cap_holdout | 2 | 1.00054 [0.99918, 1.00192] | 0.99343 | 1.00266 | 1.00000 | 0.98643 | 0.152 | 0.4, 0.1423 | 900 |
| bunny | cap_holdout | 3 | 0.99833 [0.99667, 0.99996] | 0.99334 | 0.99992 | 1.00000 | 0.98643 | 0.159 | 0.4, 0.1248 | 900 |
| dragon_res4 | interleaved | 1 | 0.96631 [0.96403, 0.96856] | 0.96623 | 0.96996 | 0.97896 | 0.96403 | 0.724 | 0.4, 0.1327 | 1200 |
| dragon_res4 | interleaved | 2 | 0.96608 [0.96382, 0.96831] | 0.96598 | 0.96982 | 0.97896 | 0.96403 | 0.724 | 0.4, 0.1222 | 1200 |
| dragon_res4 | interleaved | 3 | 0.96605 [0.96377, 0.96827] | 0.96592 | 0.97073 | 0.97896 | 0.96403 | 0.733 | 0.4, 0.1352 | 1200 |
| dragon_res4 | cap_holdout | 1 | 0.97294 [0.97005, 0.97577] | 0.97155 | 0.97370 | 0.97618 | 0.96853 | 0.161 | 0.4, 0.1238 | 900 |
| dragon_res4 | cap_holdout | 2 | 0.97382 [0.97083, 0.97684] | 0.97157 | 0.97498 | 0.97618 | 0.96853 | 0.169 | 0.4, 0.1423 | 900 |
| dragon_res4 | cap_holdout | 3 | 0.97280 [0.97003, 0.97556] | 0.97151 | 0.97353 | 0.97618 | 0.96853 | 0.173 | 0.4, 0.1248 | 900 |
| dragon_res3 | interleaved | 1 | 0.98016 [0.97851, 0.98176] | 0.98021 | 0.98350 | 0.99168 | 0.97785 | 0.676 | 0.4, 0.1327 | 1200 |
| dragon_res3 | interleaved | 2 | 0.98028 [0.97864, 0.98187] | 0.98018 | 0.98430 | 0.99168 | 0.97785 | 0.677 | 0.4, 0.1222 | 1200 |
| dragon_res3 | interleaved | 3 | 0.98084 [0.97918, 0.98246] | 0.98029 | 0.98359 | 0.99168 | 0.97785 | 0.363 | 0.6, 0.1352 | 1200 |
| dragon_res3 | cap_holdout | 1 | 0.98567 [0.98405, 0.98727] | 0.98473 | 0.98648 | 0.98529 | 0.98042 | 0.153 | 0.4, 0.1238 | 900 |
| dragon_res3 | cap_holdout | 2 | 0.98753 [0.98585, 0.98917] | 0.98478 | 0.98846 | 0.98529 | 0.98042 | 0.154 | 0.4, 0.1423 | 900 |
| dragon_res3 | cap_holdout | 3 | 0.98714 [0.98560, 0.98862] | 0.98476 | 0.98810 | 0.98529 | 0.98042 | 0.166 | 0.4, 0.1248 | 900 |

## What this does not say

- The method needs one stored tree per plane it uses. The memory of those trees and the cost of switching between them are not counted.
- Costs are counted composites from the recorded cost vectors, not timed.
- The per-view oracle is the cheapest plane on each held-out view, found by trying all of them; no selector can beat it.
- The baseline is SAH (the sahCost recorded per view). Best single plane is reported beside it.
