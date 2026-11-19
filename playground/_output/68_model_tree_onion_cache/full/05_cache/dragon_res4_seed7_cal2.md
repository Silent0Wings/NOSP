# nosp_pred_eval (tree) -- dragon_res4_seed7_cal2

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 115 |
| etaPooled (GATE) | 0.008213 |
| costRatio (GATE, < 1) | 0.999657 |
| oracleCostRatio | 0.958176 |
| meanEta | -0.042474 |
| medianEta | 0.021648 |
| p10Eta | -0.650716 |
| regressionCount (pred > SAH) | 54 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 114 |
| population b meanEta | -0.043265 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
