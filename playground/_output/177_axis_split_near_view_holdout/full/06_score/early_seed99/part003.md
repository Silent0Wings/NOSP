# nosp_pred_eval (root) -- early_seed99 part 3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.827001 |
| costRatio (GATE, < 1) | 0.971355 |
| oracleCostRatio | 0.965362 |
| meanEta | -0.042757 |
| medianEta | 1.000000 |
| p10Eta | -0.643354 |
| regressionCount (pred > SAH) | 151 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 254 |
| population b meanEta | 0.797239 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
