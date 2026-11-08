# nosp_pred_eval (tree) -- heuristic

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 6 |
| etaPooled (GATE) | -0.244709 |
| costRatio (GATE, < 1) | 1.019735 |
| oracleCostRatio | 0.919351 |
| meanEta | -0.344945 |
| medianEta | -0.149568 |
| p10Eta | -0.948785 |
| regressionCount (pred > SAH) | 5 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 6 |
| population b meanEta | -0.344945 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
