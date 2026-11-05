# Gate D: depth audit (whole-view_both, W_ray)

Verdict: **fixed rungs suffice** (0 level(s) reach the threshold)

| level | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | depth gain % | Phase1 gain % |
|---|---|---|---|---|---|---|---|
| 0 | 16 | 165821.200 | 165821.200 | 165821.200 | 165821.200 | 0.000 | 0.000 |
| 1 | 16 | 4192.000 | 4192.000 | 4192.000 | 4202.000 | 0.000 | 0.000 |
| pooled | 32 | 170013.200 | 170013.200 | 170013.200 | 170023.200 | 0.000 | 0.000 |

(b) best fixed rung per entrant and (e) depth spread (share of cells whose best rung differs):

| entrant | best fixed rung | spread 0 | spread 1 | spread pooled |
|---|---|---|---|---|
| bruteforce | 0 | 0.0000 | 0.0000 | 0.0000 |
| flatbvh-sah | 4 | 0.0000 | 0.0000 | 0.0000 |
| pca-oriented | 4 | 0.0000 | 0.0000 | 0.0000 |

Best fixed pair (d): flatbvh-sah rung 4 (slot 5)

Fixed per-algorithm best rungs suffice: hand the (b) rungs back to Phase 1 and do not train Model 5.
