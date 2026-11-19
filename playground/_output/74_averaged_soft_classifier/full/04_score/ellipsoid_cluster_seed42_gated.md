# nosp_pred_eval (root) -- ellipsoid_cluster_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.986133 |
| costRatio (GATE, < 1) | 0.951729 |
| oracleCostRatio | 0.951051 |
| meanEta | 0.697124 |
| medianEta | 1.000000 |
| p10Eta | 0.217675 |
| regressionCount (pred > SAH) | 12 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 182 |
| population b meanEta | 0.891049 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
