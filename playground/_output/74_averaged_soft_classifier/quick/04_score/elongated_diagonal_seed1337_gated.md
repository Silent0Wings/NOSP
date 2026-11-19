# nosp_pred_eval (root) -- elongated_diagonal_seed1337_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.837005 |
| costRatio (GATE, < 1) | 0.993970 |
| oracleCostRatio | 0.992796 |
| meanEta | 0.340341 |
| medianEta | 1.000000 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 50 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 43 |
| population b meanEta | 0.906977 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
