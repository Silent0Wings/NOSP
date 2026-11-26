# nosp_pred_eval (root) -- early_seed2024 part 0

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.227629 |
| costRatio (GATE, < 1) | 0.994805 |
| oracleCostRatio | 0.977177 |
| meanEta | -14.594257 |
| medianEta | 0.499148 |
| p10Eta | -1.616830 |
| regressionCount (pred > SAH) | 126 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 288 |
| population b meanEta | 0.142543 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
