# nosp_pred_eval (tree) -- interleaved fixed tree of view 67 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -1.684944 |
| costRatio (GATE, < 1) | 1.036561 |
| oracleCostRatio | 0.978301 |
| meanEta | -2.987733 |
| medianEta | -1.781986 |
| p10Eta | -4.821817 |
| regressionCount (pred > SAH) | 703 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -1.754401 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
