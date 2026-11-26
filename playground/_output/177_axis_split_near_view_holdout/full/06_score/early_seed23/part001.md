# nosp_pred_eval (root) -- early_seed23 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.804408 |
| costRatio (GATE, < 1) | 0.965758 |
| oracleCostRatio | 0.957432 |
| meanEta | -1.016834 |
| medianEta | 0.672444 |
| p10Eta | -0.146555 |
| regressionCount (pred > SAH) | 82 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.724193 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
