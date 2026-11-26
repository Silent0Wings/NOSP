# nosp_pred_eval (root) -- early_seed42 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.746849 |
| costRatio (GATE, < 1) | 0.968208 |
| oracleCostRatio | 0.957432 |
| meanEta | -1.553042 |
| medianEta | 0.477959 |
| p10Eta | -0.686594 |
| regressionCount (pred > SAH) | 85 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.625225 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
