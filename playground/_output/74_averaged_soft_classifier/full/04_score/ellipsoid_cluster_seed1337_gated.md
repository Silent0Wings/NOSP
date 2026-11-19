# nosp_pred_eval (root) -- ellipsoid_cluster_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.983758 |
| costRatio (GATE, < 1) | 0.951846 |
| oracleCostRatio | 0.951051 |
| meanEta | 0.612378 |
| medianEta | 1.000000 |
| p10Eta | 0.101102 |
| regressionCount (pred > SAH) | 18 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 182 |
| population b meanEta | 0.867607 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
