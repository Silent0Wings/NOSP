# nosp_pred_eval (root) -- early_seed11 part 1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.774757 |
| costRatio (GATE, < 1) | 0.967020 |
| oracleCostRatio | 0.957432 |
| meanEta | -1.034353 |
| medianEta | 0.627359 |
| p10Eta | 0.000000 |
| regressionCount (pred > SAH) | 63 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 183 |
| population b meanEta | 0.592813 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
