# nosp_pred_eval (tree) -- seed1337_curriculum

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 60 |
| etaPooled (GATE) | -1.263597 |
| costRatio (GATE, < 1) | 1.023640 |
| oracleCostRatio | 0.981292 |
| meanEta | -2.448657 |
| medianEta | -1.254352 |
| p10Eta | -5.045654 |
| regressionCount (pred > SAH) | 56 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 51 |
| population b meanEta | -1.272039 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
