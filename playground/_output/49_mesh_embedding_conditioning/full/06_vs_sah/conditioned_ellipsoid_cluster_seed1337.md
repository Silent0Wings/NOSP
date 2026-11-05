# nosp_pred_eval (tree) -- conditioned_ellipsoid_cluster_seed1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 240 |
| etaPooled (GATE) | -1.078692 |
| costRatio (GATE, < 1) | 1.060865 |
| oracleCostRatio | 0.943576 |
| meanEta | -1.127635 |
| medianEta | -0.976438 |
| p10Eta | -2.241294 |
| regressionCount (pred > SAH) | 239 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 240 |
| population b meanEta | -1.127635 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
