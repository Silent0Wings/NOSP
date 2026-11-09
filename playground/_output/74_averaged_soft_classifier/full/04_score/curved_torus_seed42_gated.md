# nosp_pred_eval (root) -- curved_torus_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | -0.899740 |
| costRatio (GATE, < 1) | 1.003688 |
| oracleCostRatio | 0.995901 |
| meanEta | -5.111117 |
| medianEta | 0.144977 |
| p10Eta | -0.783698 |
| regressionCount (pred > SAH) | 64 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 32 |
| population b meanEta | 0.259889 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
