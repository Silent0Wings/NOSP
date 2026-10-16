# nosp_pred_eval (tree) -- interleaved fixed tree of view 267 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.973969 |
| costRatio (GATE, < 1) | 1.021134 |
| oracleCostRatio | 0.978301 |
| meanEta | -1.691824 |
| medianEta | -1.024631 |
| p10Eta | -2.879109 |
| regressionCount (pred > SAH) | 668 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -0.977866 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
