# nosp_pred_eval (tree) -- dragon_res4_seed1337_cal4

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | -0.065308 |
| costRatio (GATE, < 1) | 1.002731 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.164457 |
| medianEta | -0.077618 |
| p10Eta | -0.788843 |
| regressionCount (pred > SAH) | 68 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.142111 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
