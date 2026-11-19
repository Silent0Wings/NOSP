# nosp_pred_eval (tree) -- bunny_seed1337_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.298390 |
| costRatio (GATE, < 1) | 1.022804 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.970870 |
| medianEta | -1.229217 |
| p10Eta | -3.669207 |
| regressionCount (pred > SAH) | 109 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.140278 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
