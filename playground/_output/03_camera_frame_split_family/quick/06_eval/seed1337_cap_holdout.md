# nosp_pred_eval (root) -- cap_holdout seed=1337

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 30 |
| etaPooled (GATE) | 137.978165 |
| costRatio (GATE, < 1) | 1.082182 |
| oracleCostRatio | 1.000596 |
| meanEta | -1.159214 |
| medianEta | -0.191873 |
| p10Eta | -4.079635 |
| regressionCount (pred > SAH) | 25 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 17 |
| population b meanEta | -1.982198 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
