# 221_drift_picker_cautious - the count (quick run; validation paths of idea 217, the timed models, nothing held)

Deciding number: quick run only: wiring arm (single::gbt_ratio_t8_l4_r10::1), NOT eligible, not a result; its predicted net saving is 3.56 % of the update.

Eligible: tree at most 0.5 % worse at the median over 2 validation meshes and at most 1.5 % on the worst mesh; a single-seed arm needs every one of its seeds, a vote arm is one model. Thresholds: idea 217's recorded values plus 4 lower ones per setting (a lower threshold rebuilds more, so the tree stays closer to the growth rule). Cost = input build + model alone, CPU, natively.

## Eligibility table (every arm and threshold)

| arm | setting | threshold | eligible | rebuilt nodes avoided | tree median (worst model) | tree worst mesh (worst model) | inputs + model, us | predicted net saving |
|---|---|---:|---|---:|---:|---:|---:|---:|
| single | rf_ratio_t2_d3 | 0.0007815 | no, unusable | -4984.9 % | -3.61 % | -1.71 % | 1.09 | -1510.61 % |
| vote | rf_ratio_t2_d3 | 0.0007815 | yes | -1926.3 % | -3.61 % | -1.71 % | 1.62 | -589.63 % |
| single | rf_ratio_t2_d3 | 0.1475 | yes | -647.4 % | -3.05 % | -1.20 % | 1.09 | -200.86 % |
| vote | rf_ratio_t2_d3 | 0.1475 | yes | -448.8 % | -3.89 % | -1.29 % | 1.62 | -143.48 % |
| single | rf_ratio_t2_d4 | 0.0001591 | yes | -2079.6 % | -3.61 % | -1.71 % | 1.22 | -633.94 % |
| vote | rf_ratio_t2_d4 | 0.0001591 | yes | -2079.6 % | -3.61 % | -1.71 % | 2.00 | -637.76 % |
| single | rf_ratio_t2_d4 | 0.2527 | yes | 19.4 % | -1.84 % | +1.16 % | 1.22 | -0.11 % |
| vote | rf_ratio_t2_d4 | 0.2527 | yes | 20.7 % | -1.95 % | +1.28 % | 2.00 | -3.53 % |
| single | rf_ratio_t2_d6 | 0.0001683 | no, unusable | -4984.7 % | -3.77 % | -3.07 % | 1.52 | -1512.65 % |
| vote | rf_ratio_t2_d6 | 0.0001683 | no, unusable | -4984.7 % | -4.29 % | -3.07 % | 2.97 | -1519.72 % |
| single | rf_ratio_t2_d6 | 0.2613 | yes | 15.8 % | -2.25 % | +0.34 % | 1.52 | -2.71 % |
| vote | rf_ratio_t2_d6 | 0.2613 | yes | 17.6 % | -2.64 % | +0.09 % | 2.97 | -9.23 % |
| single | rf_ratio_t4_d3 | 0.0007123 | yes | -1926.3 % | -3.61 % | -1.71 % | 1.33 | -588.21 % |
| vote | rf_ratio_t4_d3 | 0.0007123 | yes | -1991.7 % | -4.07 % | -2.64 % | 2.40 | -613.19 % |
| single | rf_ratio_t4_d3 | 0.1469 | yes | -600.1 % | -2.47 % | -0.19 % | 1.33 | -187.73 % |
| vote | rf_ratio_t4_d3 | 0.1469 | yes | -569.9 % | -2.47 % | -1.20 % | 2.40 | -183.85 % |
| single | rf_ratio_t4_d4 | 0.0001399 | yes | -2079.6 % | -3.61 % | -1.71 % | 1.63 | -635.98 % |
| vote | rf_ratio_t4_d4 | 0.0001399 | yes | -2289.5 % | -4.22 % | -2.95 % | 3.27 | -707.35 % |
| single | rf_ratio_t4_d4 | 0.2471 | yes | 8.8 % | -1.74 % | +1.33 % | 1.63 | -5.37 % |
| vote | rf_ratio_t4_d4 | 0.2471 | yes | 14.9 % | -2.49 % | -0.32 % | 3.27 | -11.53 % |
| single | gbt_ratio_t8_l4_r10 | 0.01406 | no, unusable | -4984.9 % | -4.29 % | -3.07 % | 1.19 | -1511.06 % |
| vote | gbt_ratio_t8_l4_r10 | 0.01406 | no, unusable | -4984.9 % | -4.29 % | -3.07 % | 1.93 | -1514.71 % |
| single (gated) | gbt_ratio_t8_l4_r10 | 0.1862 | no | 31.0 % | -1.30 % | +2.77 % | 1.19 | 3.56 % |
| vote | gbt_ratio_t8_l4_r10 | 0.1862 | no | 31.0 % | -1.27 % | +2.79 % | 1.93 | -0.11 % |
| single | gbt_ratio_t8_l4_r30 | 0.001812 | no, unusable | -4984.9 % | -4.29 % | -3.07 % | 1.24 | -1511.33 % |
| vote | gbt_ratio_t8_l4_r30 | 0.001812 | no, unusable | -4984.7 % | -4.29 % | -3.07 % | 2.09 | -1515.45 % |
| single | gbt_ratio_t8_l4_r30 | 0.2428 | yes | 24.9 % | -1.83 % | +0.15 % | 1.24 | 1.44 % |
| vote | gbt_ratio_t8_l4_r30 | 0.2428 | no | 25.5 % | -0.88 % | +1.70 % | 2.09 | -2.56 % |
| single | gbt_ratio_t16_l4_r10 | 0.006005 | no, unusable | -4984.9 % | -4.29 % | -3.07 % | 1.63 | -1513.23 % |
| vote | gbt_ratio_t16_l4_r10 | 0.006005 | no, unusable | -4984.9 % | -4.29 % | -3.07 % | 3.18 | -1520.81 % |
| single | gbt_ratio_t16_l4_r10 | 0.2332 | no | 25.6 % | -1.09 % | +1.76 % | 1.63 | -0.25 % |
| vote | gbt_ratio_t16_l4_r10 | 0.2332 | yes | 27.1 % | -1.60 % | +1.03 % | 3.18 | -7.37 % |
| single | gbt_ratio_t16_l4_r30 | 0.0001359 | no, unusable | -4899.0 % | -3.77 % | -2.04 % | 1.86 | -1488.43 % |
| vote | gbt_ratio_t16_l4_r30 | 0.0001359 | no, unusable | -4843.0 % | -4.27 % | -3.04 % | 3.87 | -1481.40 % |
| single | gbt_ratio_t16_l4_r30 | 0.2558 | yes | 29.9 % | -2.03 % | +1.47 % | 1.86 | -0.10 % |
| vote | gbt_ratio_t16_l4_r30 | 0.2558 | no | 29.7 % | -1.91 % | +1.70 % | 3.87 | -10.03 % |
| single | mlp_ratio_h8_k0 | 0.001926 | no, unusable | -4808.7 % | -3.87 % | -3.04 % | 0.92 | -1456.56 % |
| single | mlp_ratio_h8_k0 | 0.242 | yes | 15.0 % | -3.13 % | -0.21 % | 0.92 | 0.02 % |

## Best eligible arm per family

- gbt: single::gbt_ratio_t8_l4_r30::1 (setting gbt_ratio_t8_l4_r30, threshold 0.2428), predicted net saving 1.44 %
- mlp: single::mlp_ratio_h8_k0::1 (setting mlp_ratio_h8_k0, threshold 0.242), predicted net saving 0.02 %
- rf: single::rf_ratio_t2_d4::1 (setting rf_ratio_t2_d4, threshold 0.2527), predicted net saving -0.11 %

Notes: quick run only: wiring arm, NOT eligible, not a result (the largest predicted saving among usable arms, taken so the wiring can continue)

The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result.
