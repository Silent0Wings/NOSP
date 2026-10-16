# nosp_pred_eval (tree) -- interleaved fixed tree of view 866 on train

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 800 |
| etaPooled (GATE) | -0.993071 |
| costRatio (GATE, < 1) | 1.021548 |
| oracleCostRatio | 0.978301 |
| meanEta | -1.574493 |
| medianEta | -1.013094 |
| p10Eta | -2.536527 |
| regressionCount (pred > SAH) | 730 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 707 |
| population b meanEta | -1.007597 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
