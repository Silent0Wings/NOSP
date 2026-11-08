# 62_classifier_rejittered_rays - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
views: 12 of idea 56's cap_holdout over 1080 directions; seeds [1337, 7, 42]; constant cell 73  
grids: jitter seeds [1, 2, 3, 4] pooled (gated); jitter 0 is idea 56's label grid (reported)  
CI: idea 56's percentile bootstrap over whole directions, 200 resamples, seed 20261105, the same draws for every seed and arm  
gate: for every seed of idea 56's cap_holdout split, on ray grids with jitter seeds 1-4 pooled: pooled classifier cost / pooled SAH cost < 1, the upper bound of its 95 % bootstrap CI < 1, and the upper bound of the same CI on pooled classifier / pooled best-constant cost < 1  
Gate declared 2026-11-07 under owner round 7 (owner_decisions.md, 'Round 7 confirmation-idea gates' item 4), before any code or run.

**Verdict: FAIL - 2/3 seeds pass**

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | constant / SAH [95 % CI] | classifier / SAH, label grid (these trees) | idea 56's verdict | classifier / SAH per grid | rejected picks | passes |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1337 | 0.99468 [0.99156, 0.99762] | 0.99514 [0.99016, 0.99984] | 0.99954 [0.99778, 1.00142] | 0.99536 | 0.99459 | 0.99393 / 0.99506 / 0.99526 / 0.99449 | 0 | yes |
| 7 | 0.99823 [0.99767, 0.99883] | 0.99869 [0.99742, 0.99988] | 0.99954 [0.99778, 1.00142] | 0.99872 | 0.99641 | 0.99674 / 0.99858 / 0.99873 / 0.99886 | 0 | yes |
| 42 | 1.00143 [0.99763, 1.00547] | 1.00189 [0.99985, 1.00405] | 0.99954 [0.99778, 1.00142] | 1.00191 | 0.99773 | 0.99975 / 1.00176 / 1.00240 / 1.00180 | 0 | no |

The label-grid column is recomputed from the very trees counted here; the flow refused to go on unless every tree's label-grid cost matched idea 56's arms.json, so it equals idea 56's number up to rounding.

## What this does not show

- **The proxy, not time.** Idea 58 already timed these trees and found no wall-clock gain.
- **One mesh, one region, idea 56's models.** The directions are the ones idea 56 held out, next to idea 51's.
