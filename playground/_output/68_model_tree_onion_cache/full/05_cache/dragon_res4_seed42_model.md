# nosp_pred_eval (tree) -- dragon_res4_seed42_model

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 256 |
| etaPooled (GATE) | 0.064367 |
| costRatio (GATE, < 1) | 0.997332 |
| oracleCostRatio | 0.958555 |
| meanEta | 0.043631 |
| medianEta | 0.073849 |
| p10Eta | -0.487474 |
| regressionCount (pred > SAH) | 101 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 256 |
| population b meanEta | 0.043631 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
