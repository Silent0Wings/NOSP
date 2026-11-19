# nosp_pred_eval (root) -- interleaved_seed7_surrogate

Every predicted cost below is MEASURED (rebuild + ray trace of the model's own plane).

| metric | value |
|---|---|
| views | 18 |
| etaPooled (GATE) | -0.347154 |
| costRatio (GATE, < 1) | 1.012169 |
| oracleCostRatio | 0.964947 |
| meanEta | -0.762305 |
| medianEta | -0.062500 |
| p10Eta | -1.214586 |
| regressionCount (pred > SAH) | 11 |
| degenerateCount | 0 |
| sahParityMaxRelErr | 0.000000 |
| population b views (headroom >= 1 %) | 14 |
| population b meanEta | -0.161690 |
| requiredEta | 0.850000 |
| verdict | FAIL (etaPooled >= requiredEta && costRatio < 1) |
