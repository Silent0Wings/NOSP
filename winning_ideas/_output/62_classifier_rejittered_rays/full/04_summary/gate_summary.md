# 62_classifier_rejittered_rays - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
views: 972 of idea 56's cap_holdout over 1080 directions; seeds [1337, 7, 42]; constant cell 73  
grids: jitter seeds [1, 2, 3, 4] pooled (gated); jitter 0 is idea 56's label grid (reported)  
CI: idea 56's percentile bootstrap over whole directions, 10000 resamples, seed 20261105, the same draws for every seed and arm  
gate: for every seed of idea 56's cap_holdout split, on ray grids with jitter seeds 1-4 pooled: pooled classifier cost / pooled SAH cost < 1, the upper bound of its 95 % bootstrap CI < 1, and the upper bound of the same CI on pooled classifier / pooled best-constant cost < 1  
Gate declared 2026-11-07 under owner round 7 (owner_decisions.md, 'Round 7 confirmation-idea gates' item 4), before any code or run.

**Verdict: PASS - 3/3 seeds pass**

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | constant / SAH [95 % CI] | classifier / SAH, label grid (these trees) | idea 56's verdict | classifier / SAH per grid | rejected picks | passes |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1337 | 0.99467 [0.99381, 0.99549] | 0.99511 [0.99410, 0.99605] | 0.99956 [0.99934, 0.99980] | 0.99459 | 0.99459 | 0.99470 / 0.99477 / 0.99463 / 0.99459 | 0 | yes |
| 7 | 0.99637 [0.99548, 0.99723] | 0.99681 [0.99578, 0.99777] | 0.99956 [0.99934, 0.99980] | 0.99641 | 0.99641 | 0.99639 / 0.99638 / 0.99646 / 0.99626 | 0 | yes |
| 42 | 0.99777 [0.99671, 0.99893] | 0.99821 [0.99704, 0.99943] | 0.99956 [0.99934, 0.99980] | 0.99773 | 0.99773 | 0.99778 / 0.99779 / 0.99790 / 0.99764 | 0 | yes |

The label-grid column is recomputed from the very trees counted here; the flow refused to go on unless every tree's label-grid cost matched idea 56's arms.json, so it equals idea 56's number up to rounding.

## What this does not show

- **The proxy, not time.** Idea 58 already timed these trees and found no wall-clock gain.
- **One mesh, one region, idea 56's models.** The directions are the ones idea 56 held out, next to idea 51's.
