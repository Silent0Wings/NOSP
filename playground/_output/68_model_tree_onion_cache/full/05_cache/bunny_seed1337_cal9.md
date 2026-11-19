# nosp_pred_eval (tree) -- bunny_seed1337_cal9

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -1.280436 |
| costRatio (GATE, < 1) | 1.022489 |
| oracleCostRatio | 0.982437 |
| meanEta | -1.935374 |
| medianEta | -1.164025 |
| p10Eta | -3.968853 |
| regressionCount (pred > SAH) | 111 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 91 |
| population b meanEta | -1.145846 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
