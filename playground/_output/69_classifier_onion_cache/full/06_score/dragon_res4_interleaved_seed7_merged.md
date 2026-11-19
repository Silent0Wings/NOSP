# nosp_pred_eval (root) -- dragon_res4_interleaved_seed7_merged

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.896446 |
| costRatio (GATE, < 1) | 0.967862 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.623659 |
| medianEta | 0.830992 |
| p10Eta | 0.014190 |
| regressionCount (pred > SAH) | 55 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.726893 |
| requiredEta | 0.850000 |
| verdict | PASS (etaPooled >= requiredEta && costRatio < 1) |
