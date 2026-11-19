# 56_classifier_vs_sah - gate summary (full run)

dataset: `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds`  
seeds: [1337, 7, 42], epochs: 60, resamples: 10000  
gate: for every seed: on the held-out unseen directions, pooled classifier cost / pooled SAH cost < 1, and the upper bound of its 95 % bootstrap CI, resampling whole directions, < 1, and the upper bound of the same CI on pooled classifier cost / pooled best-constant cost < 1  
Gate confirmed by the owner on 2026-11-06, before any full run.

**Verdict: PASS - 3/3 seeds pass**

A fixed plane clears the same test here: best constant cell / SAH is below 1 and so is its CI's upper bound. So the gate also requires classifier / constant below 1 at its CI's upper bound.

## Gated: cap_holdout, unseen directions outside the training region

972 views over 162 directions. Oracle / SAH 0.98644 [0.98519, 0.98765]. Best constant cell / SAH 0.99958 [0.99935, 0.99983].

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | rejected picks |
|---:|---:|---:|---:|
| 1337 | 0.99459 [0.99370, 0.99543] | 0.99501 [0.99398, 0.99598] | 0 |
| 7 | 0.99641 [0.99549, 0.99730] | 0.99683 [0.99578, 0.99782] | 0 |
| 42 | 0.99773 [0.99664, 0.99890] | 0.99814 [0.99696, 0.99937] | 0 |

Per shell, against SAH (cap_holdout). Shell 0 is the nearest. The pooled ratio is mostly the near shells: see the SAH share.

| | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| share of pooled SAH cost | 0.495 | 0.313 | 0.119 | 0.039 | 0.020 | 0.015 |
| constant / SAH | 0.9986 | 1.0005 | 1.0007 | 1.0004 | 1.0000 | 1.0003 |
| classifier seed 1337 / SAH | 0.9942 | 0.9943 | 0.9952 | 0.9972 | 0.9979 | 0.9982 |
| classifier seed 7 / SAH | 0.9958 | 0.9974 | 0.9955 | 0.9969 | 0.9983 | 0.9998 |
| classifier seed 42 / SAH | 0.9982 | 0.9976 | 0.9958 | 0.9975 | 0.9984 | 0.9992 |

## Reported, not gated: interleaved, unseen directions between training directions

648 views over 108 directions. Oracle / SAH 0.98525 [0.98255, 0.98779]. Best constant cell / SAH 1.00029 [0.99951, 1.00110].

| seed | classifier / SAH [95 % CI] | classifier / constant [95 % CI] | rejected picks |
|---:|---:|---:|---:|
| 1337 | 0.98916 [0.98652, 0.99167] | 0.98888 [0.98651, 0.99105] | 0 |
| 7 | 0.98937 [0.98670, 0.99189] | 0.98909 [0.98670, 0.99129] | 0 |
| 42 | 0.98919 [0.98653, 0.99168] | 0.98890 [0.98654, 0.99108] | 0 |

Per shell, against SAH (interleaved). Shell 0 is the nearest. The pooled ratio is mostly the near shells: see the SAH share.

| | shell 0 | shell 1 | shell 2 | shell 3 | shell 4 | shell 5 |
|---|---:|---:|---:|---:|---:|---:|
| share of pooled SAH cost | 0.477 | 0.330 | 0.121 | 0.039 | 0.019 | 0.014 |
| constant / SAH | 1.0005 | 1.0001 | 1.0001 | 0.9997 | 0.9999 | 1.0003 |
| classifier seed 1337 / SAH | 0.9833 | 0.9934 | 0.9950 | 0.9987 | 0.9974 | 1.0003 |
| classifier seed 7 / SAH | 0.9840 | 0.9932 | 0.9948 | 0.9982 | 0.9986 | 0.9992 |
| classifier seed 42 / SAH | 0.9835 | 0.9934 | 0.9947 | 0.9976 | 0.9973 | 1.0008 |

## What this does not show

A CI here covers which directions were sampled, on one mesh, one cap, fixed rays and one trained model per seed. Cost is the frozen Ct * box + Ci * tri proxy, not wall time. Inference is not charged. A rejected pick costs the SAH tree's.
