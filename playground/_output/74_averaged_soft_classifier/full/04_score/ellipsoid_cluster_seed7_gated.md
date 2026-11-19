# nosp_pred_eval (root) -- ellipsoid_cluster_seed7_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.985281 |
| costRatio (GATE, < 1) | 0.951771 |
| oracleCostRatio | 0.951051 |
| meanEta | 0.714402 |
| medianEta | 1.000000 |
| p10Eta | 0.215909 |
| regressionCount (pred > SAH) | 14 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 182 |
| population b meanEta | 0.887177 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
