# nosp_pred_eval (root) -- ellipsoid_cluster_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | -0.103133 |
| costRatio (GATE, < 1) | 1.005048 |
| oracleCostRatio | 0.951051 |
| meanEta | 0.071186 |
| medianEta | 0.186173 |
| p10Eta | -0.628740 |
| regressionCount (pred > SAH) | 77 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 182 |
| population b meanEta | 0.183515 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
