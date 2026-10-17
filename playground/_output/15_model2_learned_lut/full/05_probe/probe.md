# Idea 15 off-trajectory probe (measured)

40 anchors x 9 shells = 360 collected views (64x64 rays); best constant = axis 0, t 0.32 (chosen on the anchors). Efficiency = LUT cost / oracle cost at the perturbed pose; fallback = efficiency > 1.2 (measured per view); proximity gate = dd > 0.25R or dtheta > 15.0 deg (reported, not the trigger).

| shell | views | in trust region | LUT C/SAH | best-const C/SAH | oracle C/SAH | LUT eta pooled | LUT eta mean | LUT efficiency | fallback frac | proximity frac |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| anchor | 40 | yes | 0.9903 | 1.0036 | 0.9855 | 0.6662 | -0.0610 | 1.0045 | 0.000 | 0.000 |
| radial_0.05 | 40 | yes | 0.9990 | 1.0035 | 0.9841 | 0.0628 | -0.5098 | 1.0123 | 0.000 | 0.000 |
| radial_0.10 | 40 | yes | 1.0002 | 1.0031 | 0.9816 | -0.0090 | -0.8430 | 1.0127 | 0.000 | 0.000 |
| radial_0.25 | 40 | yes | 1.0218 | 1.0094 | 0.9781 | -0.9957 | -3.3320 | 1.0233 | 0.000 | 0.000 |
| angular_5 | 40 | yes | 1.0147 | 1.0034 | 0.9831 | -0.8682 | -9.9311 | 1.0216 | 0.000 | 0.000 |
| angular_10 | 40 | yes | 1.0253 | 1.0024 | 0.9818 | -1.3889 | -1.8039 | 1.0257 | 0.000 | 0.000 |
| angular_15 | 40 | yes | 1.0318 | 1.0052 | 0.9852 | -2.1440 | -3.2562 | 1.0262 | 0.000 | 0.000 |
| outside_r0.40 | 40 | no | 1.0261 | 1.0072 | 0.9527 | -0.5514 | -2.4058 | 1.0339 | 0.025 | 1.000 |
| outside_a25 | 40 | no | 1.0104 | 1.0085 | 0.9873 | -0.8191 | -1.1332 | 1.0183 | 0.000 | 1.000 |

probe_passed (on every in-trust-region shell: LUT mean efficiency <= 1.2 AND pooled eta > 0): False
Model 1 column: unavailable (no bound Model 1 for these views).
