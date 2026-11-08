# nosp_pred_eval (tree) -- bunny_seed1337_cal4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.307397 |
| costRatio (GATE, < 1) | 1.022962 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.992609 |
| medianEta | -1.227151 |
| p10Eta | -4.153730 |
| regressionCount (pred > SAH) | 109 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.151039 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
