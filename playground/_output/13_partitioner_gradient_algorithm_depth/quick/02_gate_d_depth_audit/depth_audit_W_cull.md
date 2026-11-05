# Gate D: depth audit (whole-view_both, W_cull)

Verdict: **fixed rungs suffice** (1 level(s) reach the threshold)

| level | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | depth gain % | Phase1 gain % |
|---|---|---|---|---|---|---|---|
| 0 | 16 | 74648.000 | 77368.000 | 78783.000 | 79504.000 | 3.516 | 5.249 |
| 1 | 16 | 79504.000 | 79504.000 | 79504.000 | 79504.000 | 0.000 | 0.000 |
| pooled | 32 | 154152.000 | 156872.000 | 158287.000 | 159008.000 | 1.734 | 2.612 |

(b) best fixed rung per entrant and (e) depth spread (share of cells whose best rung differs):

| entrant | best fixed rung | spread 0 | spread 1 | spread pooled |
|---|---|---|---|---|
| bruteforce | 0 | 0.0000 | 0.0000 | 0.0000 |
| flatbvh-sah | 1 | 0.7500 | 1.0000 | 0.8750 |
| pca-oriented | 0 | 0.7500 | 0.0000 | 0.3750 |

Best fixed pair (d): bruteforce rung 0 (slot 0)

Fixed per-algorithm best rungs suffice: hand the (b) rungs back to Phase 1 and do not train Model 5.
