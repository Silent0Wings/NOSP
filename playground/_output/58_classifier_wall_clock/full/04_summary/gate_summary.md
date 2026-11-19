# 58_classifier_wall_clock - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
views: 972 of idea 56's cap_holdout over 1080 directions; seeds [1337, 7, 42]; constant cell 73  
timing: cwc_arm_timer, TraverseRay<false> (uncounted), one thread, 20 warm-up + 50 timed passes per view and arm, median; schedule `blocks`, arm order rotating per view  
CI: idea 56's percentile bootstrap over whole directions, 10000 resamples, seed 20261105, the same draws for every seed and arm  
gate: idea 56's classifier, on every seed of idea 56's unseen-direction test split: pooled wall-clock classifier / pooled wall-clock SAH < 1, the upper bound of its 95 % CI < 1, and the upper bound of the same CI on pooled classifier / pooled best-constant-tree wall clock < 1.  
Gate, timing and outcomes declared by the owner on 2026-11-06 (owner_decisions.md, 'Owner decisions, round 2' items 1-2 and 'round 4' item 3), before any code or run.

**Verdict: FAIL - 0/3 seeds pass**

Owner's outcome for FAIL: the classifier line closes; idea 56 stays a proxy-only PASS.

## Gated: wall clock on idea 56's unseen-direction test split

| seed | classifier / SAH, wall clock [95 % CI] | classifier / constant, wall clock [95 % CI] | constant / SAH, wall clock [95 % CI] | classifier / SAH, proxy (these trees) | idea 56's proxy | rejected picks | passes |
|---:|---:|---:|---:|---:|---:|---:|---|
| 1337 | 0.99928 [0.99061, 1.00800] | 0.99254 [0.98341, 1.00165] | 1.00679 [0.99634, 1.01763] | 0.99459 | 0.99459 | 0 | no |
| 7 | 0.99427 [0.98294, 1.00586] | 1.00414 [0.99491, 1.01382] | 0.99018 [0.98135, 0.99900] | 0.99641 | 0.99641 | 0 | no |
| 42 | 1.00458 [0.99806, 1.01129] | 1.00791 [1.00107, 1.01510] | 0.99670 [0.99031, 1.00310] | 0.99773 | 0.99773 | 0 | no |

The proxy column is recomputed from the counted pass of the very trees timed here; the flow refused to go on unless every tree's proxy matched idea 56's arms.json, so it equals idea 56's number up to rounding.

## Per shell, wall clock against SAH

| | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| share of pooled SAH time | 0.403 | 0.332 | 0.150 | 0.053 | 0.035 | 0.027 |
| constant / SAH (seed 1337's timing) | 1.0115 | 1.0037 | 1.0184 | 0.9662 | 1.0009 | 0.9982 |
| classifier seed 1337 / SAH | 1.0019 | 0.9997 | 1.0028 | 0.9674 | 1.0010 | 0.9954 |
| classifier seed 7 / SAH | 0.9866 | 1.0046 | 0.9966 | 0.9975 | 1.0017 | 0.9903 |
| classifier seed 42 / SAH | 1.0092 | 1.0022 | 1.0003 | 0.9884 | 1.0015 | 1.0056 |

## Timing order

Classifier / SAH over the views where the classifier ran first, second and third. A large spread means the order, not the tree, moved the time.

| seed | first | second | third |
|---:|---:|---:|---:|
| 1337 | 0.99674 | 1.00362 | 0.99749 |
| 7 | 0.99713 | 0.99240 | 0.99330 |
| 42 | 0.99228 | 1.00490 | 1.01671 |

## Inference (reported, not gated)

One pick: idea 51's pick_direct on idea 56's graph, onnxruntime on one thread, called from Python, so the call overhead is in it. 20 warm-up calls, then the median of 50 calls per view.

| seed | median per pick (us) | pooled inference / pooled classifier traversal | (classifier traversal + inference) / SAH traversal |
|---:|---:|---:|---:|
| 1337 | 15.88 | 0.0249 | 1.02414 |
| 7 | 16.90 | 0.0294 | 1.02349 |
| 42 | 16.30 | 0.0288 | 1.03350 |

## What this does not show

- **Traversal only.** Build time is not charged to any arm, and inference is not charged to the classifier: the gate is the owner's traversal-only test.
- **One mesh, one ray grid per view, one machine.** The CI covers which directions were sampled, not machine noise between runs; every arm's time is a median of the same number of passes.
- **The trees and views are idea 56's.** A pick idea 56 rejected is timed as the SAH tree, as idea 56 scored it.
