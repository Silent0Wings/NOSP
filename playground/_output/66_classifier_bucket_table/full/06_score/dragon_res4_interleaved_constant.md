# nosp_pred_eval (root) -- dragon_res4_interleaved_constant

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 600 |
| etaPooled (GATE) | 0.590820 |
| costRatio (GATE, < 1) | 0.978819 |
| oracleCostRatio | 0.964149 |
| meanEta | 0.386975 |
| medianEta | 0.587846 |
| p10Eta | -0.222932 |
| regressionCount (pred > SAH) | 107 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 536 |
| population b meanEta | 0.524948 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
