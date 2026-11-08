# nosp_pred_eval (tree) -- bunny_seed1337_cal3

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.292552 |
| costRatio (GATE, < 1) | 1.022701 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.971148 |
| medianEta | -1.227151 |
| p10Eta | -3.973214 |
| regressionCount (pred > SAH) | 109 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.128005 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
