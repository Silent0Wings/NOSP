# nosp_pred_eval (tree) -- cap_holdout seed=2024

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 150 |
| etaPooled (GATE) | -2.066014 |
| costRatio (GATE, < 1) | 1.047838 |
| oracleCostRatio | 0.976845 |
| meanEta | -2.783231 |
| medianEta | -2.178697 |
| p10Eta | -5.042942 |
| regressionCount (pred > SAH) | 148 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 138 |
| population b meanEta | -2.221833 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
