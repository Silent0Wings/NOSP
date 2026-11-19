# Gate D: depth audit (whole-view_both, W_cull)

Verdict: **fixed rungs suffice** (1 level(s) reach the threshold)

| level | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | depth gain % | Phase1 gain % |
|---|---|---|---|---|---|---|---|
| 0 | 1024 | 4765400.000 | 5088256.000 | 5032707.000 | 5088256.000 | 6.345 | 5.311 |
| 1 | 1024 | 5088256.000 | 5088256.000 | 5088256.000 | 5088256.000 | 0.000 | 0.000 |
| 2 | 1024 | 5088256.000 | 5088256.000 | 5088256.000 | 5088256.000 | 0.000 | 0.000 |
| 3 | 1024 | 5088256.000 | 5088256.000 | 5088256.000 | 5088256.000 | 0.000 | 0.000 |
| 4 | 1024 | 5088256.000 | 5088256.000 | 5088256.000 | 5088256.000 | 0.000 | 0.000 |
| 5 | 1024 | 5088256.000 | 5088256.000 | 5088256.000 | 5088256.000 | 0.000 | 0.000 |
| pooled | 6144 | 30206680.000 | 30529536.000 | 30473987.000 | 30529536.000 | 1.058 | 0.877 |

(b) best fixed rung per entrant and (e) depth spread (share of cells whose best rung differs):

| entrant | best fixed rung | spread 0 | spread 1 | spread 2 | spread 3 | spread 4 | spread 5 | spread pooled |
|---|---|---|---|---|---|---|---|---|
| bruteforce | 0 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| flatbvh-sah | 0 | 0.8916 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.1486 |
| pca-oriented | 0 | 0.8457 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.1410 |

Best fixed pair (d): bruteforce rung 0 (slot 0)

Fixed per-algorithm best rungs suffice: hand the (b) rungs back to Phase 1 and do not train Model 5.
