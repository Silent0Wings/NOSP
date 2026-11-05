# nosp_pred_eval (tree) -- adaptive_cap15_seed7

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 3 |
| etaPooled (GATE) | -0.741192 |
| costRatio (GATE, < 1) | 1.060529 |
| oracleCostRatio | 0.918336 |
| meanEta | -1.225033 |
| medianEta | -1.731883 |
| p10Eta | -1.900950 |
| regressionCount (pred > SAH) | 2 |
| degenerateCount | 1 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 3 |
| population b meanEta | -1.225033 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
