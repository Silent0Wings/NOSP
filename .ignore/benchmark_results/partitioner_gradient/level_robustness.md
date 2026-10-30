# Gate 1 per-level robustness audit (idea 10, W_cull, whole-view)

Source: `C:\Users\Gica\Github_Clones\NOSP-\playground\_output\10_partitioner_gradient_whole_view\full\01_collect\whole-view_both\records.bin` (sha256 `8df81a7d5293dc8e...`), 6144 poses, 1 cell(s), slots ['bruteforce', 'flatbvh-sah-leaf4', 'flatbvh-sah-leaf8', 'flatbvh-sah-leaf16', 'pca-oriented', 'pca-oriented']. Workload `W_cull`, global-best slot 0 (`bruteforce`).
Bootstrap: B=2000, seed=1337, resampling poses within each level (percentile 95 % CI). Threshold for the verdict: net gain >= 1.0 %, alpha = 0.05.

## Reproduction (asserted before reporting)

Recomputed from raw counters: level 0 = **5.0172 %** (recorded 5.0172), pooled = **0.8362 %** (recorded 0.8362). PASS.

## Per level

| level | poses | poses with oracle < global | net gain % | 95 % CI | p (gain <= thr) | Holm p | Bonferroni p |
|---:|---:|---:|---:|---|---:|---:|---:|
| 0 | 1024 | 641 | 5.0172 | [4.6710, 5.3482] | 0.0005 | 0.0030 | 0.0030 |
| 1 | 1024 | 0 | 0.0000 | [0.0000, 0.0000] | 1.0000 | 1.0000 | 1.0000 |
| 2 | 1024 | 0 | 0.0000 | [0.0000, 0.0000] | 1.0000 | 1.0000 | 1.0000 |
| 3 | 1024 | 0 | 0.0000 | [0.0000, 0.0000] | 1.0000 | 1.0000 | 1.0000 |
| 4 | 1024 | 0 | 0.0000 | [0.0000, 0.0000] | 1.0000 | 1.0000 | 1.0000 |
| 5 | 1024 | 0 | 0.0000 | [0.0000, 0.0000] | 1.0000 | 1.0000 | 1.0000 |

## Selection bias of the max over levels

- Observed max = 5.0172 % (level 0); bootstrap mean of the max = 5.0114 % (bias -0.0059 pp), 95 % interval of the max [4.6710, 5.3482].
- Westfall-Young max-statistic null (all levels at 1.0 %): p = 0.0005.
- Label-permutation null (poses shuffled across levels, sizes kept): max-over-levels mean 0.9540 %, 95th pct 1.0388 %; p(max >= observed) = 0.0005.

## Verdict: best level >= 1 %

- Holm-adjusted (6 levels): SUPPORTED (adjusted p = 0.0030).
- Bonferroni: SUPPORTED. Max-T: SUPPORTED.

## Caveats

- One mesh, one workload family: every level's gain lives on the same bunny geometry; the audit covers sampling noise over poses, not workload/mesh generalisation.
- Poses are 1024 directions per shell on one sphere, and neighbouring directions are correlated; the pose bootstrap treats them as independent, so CIs are probably slightly optimistic (narrow).
- A gain of exactly 0 at a level means the oracle equals the global best on every pose there (degenerate bootstrap, CI [0, 0]); the multiplicity correction is then driven by the other levels.
- Bootstrap p-values are floored at 1/(B+1).
