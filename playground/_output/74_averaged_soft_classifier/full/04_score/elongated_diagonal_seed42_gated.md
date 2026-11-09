# nosp_pred_eval (root) -- elongated_diagonal_seed42_gated

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 216 |
| etaPooled (GATE) | 0.769202 |
| costRatio (GATE, < 1) | 0.994459 |
| oracleCostRatio | 0.992796 |
| meanEta | 0.163586 |
| medianEta | 1.000000 |
| p10Eta | -0.028171 |
| regressionCount (pred > SAH) | 42 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 43 |
| population b meanEta | 0.860465 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
