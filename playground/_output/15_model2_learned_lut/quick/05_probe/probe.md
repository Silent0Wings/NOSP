# Idea 15 off-trajectory probe (measured)

30 anchors x 9 shells = 270 collected views (16x16 rays); best constant = axis 0, t 0.56 (chosen on the anchors). Efficiency = LUT cost / oracle cost at the perturbed pose; fallback = efficiency > 1.2 (measured per view); proximity gate = dd > 0.25R or dtheta > 15.0 deg (reported, not the trigger).

| shell | views | in trust region | LUT C/SAH | best-const C/SAH | oracle C/SAH | LUT eta pooled | LUT eta mean | LUT efficiency | fallback frac | proximity frac |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| anchor | 30 | yes | 0.9794 | 1.0148 | 0.9734 | 0.7737 | 0.7455 | 1.0066 | 0.000 | 0.000 |
| radial_0.05 | 30 | yes | 1.0151 | 1.0156 | 0.9785 | -0.7025 | -0.3839 | 1.0292 | 0.000 | 0.000 |
| radial_0.10 | 30 | yes | 1.0218 | 1.0148 | 0.9789 | -1.0337 | -0.6633 | 1.0357 | 0.000 | 0.000 |
| radial_0.25 | 30 | yes | 1.0268 | 1.0187 | 0.9789 | -1.2721 | -1.3055 | 1.0438 | 0.000 | 0.000 |
| angular_5 | 30 | yes | 1.0185 | 1.0207 | 0.9804 | -0.9470 | -0.8523 | 1.0380 | 0.000 | 0.000 |
| angular_10 | 30 | yes | 1.0309 | 1.0153 | 0.9773 | -1.3599 | -3.2245 | 1.0384 | 0.000 | 0.000 |
| angular_15 | 30 | yes | 1.0315 | 1.0178 | 0.9764 | -1.3348 | -6.7600 | 1.0451 | 0.000 | 0.000 |
| outside_r0.40 | 30 | no | 1.0171 | 1.0155 | 0.9634 | -0.4666 | -2.9714 | 1.0497 | 0.000 | 1.000 |
| outside_a25 | 30 | no | 1.0175 | 1.0110 | 0.9653 | -0.5038 | -0.9369 | 1.0409 | 0.000 | 1.000 |

probe_passed (LUT mean efficiency <= 1.2 on every in-trust-region shell): True
Model 1 column: unavailable (no bound Model 1 for these views).
