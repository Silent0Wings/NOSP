# nosp_pred_eval (root) -- early_seed99 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.225127 |
| costRatio (GATE, < 1) | 0.994862 |
| oracleCostRatio | 0.977177 |
| meanEta | -4.342203 |
| medianEta | 0.363194 |
| p10Eta | -1.286644 |
| regressionCount (pred > SAH) | 126 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.023924 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
