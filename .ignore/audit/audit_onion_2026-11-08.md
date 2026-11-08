# Audit: the onion cache's 0 % hit rate (ideas 32 and 36)

**Date:** 2026-11-08. **Asked by:** the owner, who found a flat 0 % suspicious and asked whether the onion was too sparse.

**Method:** three independent read-only audits (hit rule and calibration, C++ implementation, design and density), plus two read-only analyses of recorded datasets. Nothing was re-run.

## Verdict

**The 0 % is real, and it is not a bug.** It is mainly the result of a bar that this data cannot meet. Density helps only slowly.

| Suspicion | Finding |
|---|---|
| Bug in the C++ | **No defect found.** All 450 recorded calibration rows of one unit were reproduced by an independent reimplementation, with 0 mismatches. |
| Bug in calibration | **None.** No NaN, wrong fold or inverted threshold. An exhaustive search over every observed signal value finds no workable region the grid missed. |
| Too sparse | **Not the main cause.** Density was never varied in 32 or 36, but idea 30 did vary it on the same mesh and shells. |
| The bar | **The main cause.** See below. |

## Why it is 0 %

- **A pass means keeping 97 % of the possible gain over SAH.** The formula is `rho = (cSah - cHeld) / (cSah - cOpt)`, `src/spatial/PlaneRetentionProbe.cpp:60-76`.
- **That is almost an exact-answer test.** On non-flat views, typically only 1 of the 153 planes passes (exactly 1 on at least 75 % of the calibration views audited; never more than 3). Median headroom is about 1.4 %, so a reused plane must land within about 0.05 % of the best cost.
- **The rule also needs statistical proof.** The Clopper-Pearson 95 % lower bound must reach 0.97, which needs at least 99 accepted views with no failure. The best anywhere was 15 of 16 (lower bound 0.736).
- **When the rule is infeasible, the tool accepts nothing:** `KnnPrototypeMain.cpp:1011`. So 0 hits is the mechanical result of infeasible calibration.
- **The bar was set on easier data.** The motivating probe was single-distance (5-NN 66 %, constant 43 %). The gate was run on a three-distance dataset, where the constant plane passes 0.9-2.9 % and 1-NN 20-37 %.

## Density

| Evidence | Result |
|---|---|
| Density used | 2100 anchors (700 per shell), condensed to about 1150. Idea 36: 350-866. Never increased. |
| Idea 30 (same mesh and shells, varying labelled anchors) | About +5 points per doubling. 200 anchors: 21 %. 4002 anchors: 49-53 %. |
| Sweep on the v1000 6-shell bunny (this audit, 1-NN, non-flat) | 50 anchors per shell: 19.6 %. 800 per shell: 26.7 %. |
| Closer anchors | Closest-quartile test views do not pass more often than the rest: 0.21 / 0.30 / 0.36 / 0.50 from closest to farthest in one unit. |
| cap_holdout | The test views lie outside the anchors' region, so density cannot help there. Its 0 % says nothing about sparsity. |

Reaching 97 % by density alone would take on the order of 500-1000 times more anchors. That is an extrapolation.

**A direct check is available and not yet run:** idea 32's condense, signals and held-out stages on the cached `bunny_v6670_r64_seed1337_shells0.4-1-4.nospds` (6.67 times the anchors per shell).

## What the 0 % does not show

The gate asks for a per-view guarantee. Judged instead on total cost over held-out views, reusing the nearest stored answer does well (exploratory, interleaved only, 3 seeds, `costVector` of the v1000 datasets):

| Mesh | Onion alone / SAH | Best possible / SAH | Share of the possible gain |
|---|---:|---:|---:|
| bunny | 0.98772 | 0.98499 | about 82 % |
| dragon_res4 | 0.96611 | 0.96403 | about 94 % |
| dragon_res3 | 0.98029 | 0.97785 | about 89 % |

Limits: interleaved test views sit about 6 degrees from stored views, cap_holdout was not looked at, and the memory and switching cost of stored trees are not counted. Idea 70 tests this on cap_holdout under a gate declared first.

## Other observations

- The three "seed" datasets in idea 32's `verdict.json` have an identical sha256: its units differ only by split, not by dataset.
- Neighbours are poor predictors even when they all agree: on calibration rows where all neighbours keep the plane (`s_agree >= 1.0`), only 75-80 % pass.
- Idea 36's medoid sets serve only 36-57 % of training anchors, and are worse than idea 32 at the same test.

## Recommendation

Leave the verdicts of 32 and 36 as FAIL: the runs were sound. Judge any future cache on total cost as well as per-view retention, and decide its gate from the same dataset it will run on.
