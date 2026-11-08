# nosp_pred_eval (root) -- dragon_res4_interleaved_seed7_table

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.842068 |
| costRatio (GATE, < 1) | 0.969811 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.566971 |
| medianEta | 0.751064 |
| p10Eta | -0.029842 |
| regressionCount (pred > SAH) | 68 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.670727 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
