# 56_classifier_vs_sah - gate summary (quick run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v30_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 7], epochs: 2, resamples: 200  
gate: for every seed: on the held-out unseen directions, pooled classifier cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1  
PROVISIONAL: the gate is proposed and awaits owner confirmation.

**Verdict: FAIL - 0/2 seeds pass**

A fixed plane clears the same test here: best constant cell / SAH is below 1 and so is its CI's upper bound. A PASS therefore does not show the classifier learned anything. Read classifier / constant for that.

## Gated: cap_holdout, unseen directions outside the training region

18 views over 3 directions. Oracle / SAH 0.97108 [0.95480, 0.98862]. Best constant cell / SAH 0.99740 [0.99522, 0.99989].

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | rejected picks |
|---:|---:|---:|---:|
| 1337 | 1.00110 [0.99991, 1.00213] | 1.00372 [1.00224, 1.00472] | 10 |
| 7 | 1.05502 [1.04518, 1.06859] | 1.05778 [1.04529, 1.07372] | 0 |

Per shell, against SAH (cap_holdout). Shell 0 is the nearest. The pooled ratio is mostly the near shells: see the SAH share.

| | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| share of pooled SAH cost | 0.502 | 0.306 | 0.120 | 0.038 | 0.020 | 0.014 |
| constant / SAH | 0.9985 | 0.9994 | 0.9882 | 0.9970 | 0.9941 | 1.0000 |
| classifier seed 1337 / SAH | 1.0000 | 1.0000 | 1.0000 | 1.0240 | 1.0073 | 1.0026 |
| classifier seed 7 / SAH | 1.0519 | 1.0713 | 1.0367 | 1.0575 | 1.0283 | 1.0000 |

## Reported, not gated: interleaved, unseen directions between training directions

18 views over 3 directions. Oracle / SAH 0.96495 [0.95820, 0.97169]. Best constant cell / SAH 1.00431 [1.00102, 1.01131].

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | rejected picks |
|---:|---:|---:|---:|
| 1337 | 1.00370 [1.00018, 1.01016] | 0.99939 [0.98938, 1.00895] | 12 |
| 7 | 1.05526 [1.03147, 1.08004] | 1.05073 [1.03024, 1.06796] | 0 |

Per shell, against SAH (interleaved). Shell 0 is the nearest. The pooled ratio is mostly the near shells: see the SAH share.

| | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| share of pooled SAH cost | 0.482 | 0.330 | 0.117 | 0.039 | 0.018 | 0.013 |
| constant / SAH | 1.0034 | 1.0004 | 1.0208 | 0.9998 | 1.0062 | 1.0000 |
| classifier seed 1337 / SAH | 1.0036 | 1.0015 | 1.0110 | 1.0000 | 1.0135 | 0.9949 |
| classifier seed 7 / SAH | 1.0422 | 1.0626 | 1.1100 | 1.0415 | 0.9887 | 0.9975 |

## What this does not show

A CI here covers which directions were sampled, on one mesh, one cap, fixed rays and one trained model per seed. Cost is the frozen Ct * box + Ci * tri proxy, not wall time. Inference is not charged. A rejected pick costs the SAH tree's.
