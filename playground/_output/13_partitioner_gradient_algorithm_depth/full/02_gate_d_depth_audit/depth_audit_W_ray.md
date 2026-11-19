# Gate D: depth audit (whole-view_both, W_ray)

Verdict: **fixed rungs suffice** (0 level(s) reach the threshold)

| level | cells | (a) pair oracle | (b) best fixed rungs | (c) default rungs | (d) best fixed pair | depth gain % | Phase1 gain % |
|---|---|---|---|---|---|---|---|
| 0 | 1024 | 170346730.000 | 170346730.000 | 170346730.000 | 170346730.000 | 0.000 | 0.000 |
| 1 | 1024 | 117478886.000 | 117478886.000 | 117478886.000 | 117478886.000 | 0.000 | 0.000 |
| 2 | 1024 | 42906198.800 | 42906198.800 | 42906198.800 | 42906198.800 | 0.000 | 0.000 |
| 3 | 1024 | 13472287.200 | 13472287.200 | 13472287.200 | 13472287.200 | 0.000 | 0.000 |
| 4 | 1024 | 6478250.400 | 6478250.400 | 6478250.400 | 6478250.400 | 0.000 | 0.000 |
| 5 | 1024 | 4769262.000 | 4769332.000 | 4769332.000 | 4769332.000 | 0.001 | 0.001 |
| pooled | 6144 | 355451614.400 | 355451684.400 | 355451684.400 | 355451684.400 | 0.000 | 0.000 |

(b) best fixed rung per entrant and (e) depth spread (share of cells whose best rung differs):

| entrant | best fixed rung | spread 0 | spread 1 | spread 2 | spread 3 | spread 4 | spread 5 | spread pooled |
|---|---|---|---|---|---|---|---|---|
| bruteforce | 0 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| flatbvh-sah | 4 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0303 | 0.0050 |
| pca-oriented | 4 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

Best fixed pair (d): flatbvh-sah rung 4 (slot 5)

Fixed per-algorithm best rungs suffice: hand the (b) rungs back to Phase 1 and do not train Model 5.
