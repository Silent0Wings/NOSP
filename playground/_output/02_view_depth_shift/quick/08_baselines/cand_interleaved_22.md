# nosp_pred_eval (root)

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 192 |
| etaPooled (GATE) | 3.545802 |
| costRatio (GATE, < 1) | 1.067888 |
| oracleCostRatio | 1.019146 |
| meanEta | -1.660501 |
| medianEta | 0.000000 |
| p10Eta | -1.570629 |
| regressionCount (pred > SAH) | 149 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 47 |
| population b meanEta | -0.880930 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
