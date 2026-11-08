# nosp_pred_eval (tree) -- bunny_seed1337_cal1

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.293346 |
| costRatio (GATE, < 1) | 1.022715 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.959112 |
| medianEta | -1.229217 |
| p10Eta | -3.786580 |
| regressionCount (pred > SAH) | 109 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.137070 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
