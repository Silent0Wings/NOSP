# Idea 15 off-trajectory probe (measured)

30 anchors x 9 shells = 270 collected views (16x16 rays); best constant = axis 0, t 0.56 (chosen on the anchors). Efficiency = LUT cost / oracle cost at the perturbed pose; fallback = efficiency > 1.2 (measured per view); proximity gate = dd > 0.25R or dtheta > 15.0 deg (reported, not the trigger).

| shell | views | in trust region | LUT C/SAH | best-const C/SAH | oracle C/SAH | LUT eta pooled | LUT eta mean | LUT efficiency | fallback frac | proximity frac |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| anchor | 30 | yes | 0.9790 | 1.0148 | 0.9734 | 0.7894 | 0.7525 | 1.0050 | 0.000 | 0.000 |
| radial_0.05 | 30 | yes | 1.0215 | 1.0156 | 0.9785 | -0.9995 | -0.4583 | 1.0341 | 0.000 | 0.000 |
| radial_0.10 | 30 | yes | 1.0350 | 1.0148 | 0.9789 | -1.6621 | -2.0160 | 1.0458 | 0.033 | 0.000 |
| radial_0.25 | 30 | yes | 1.0224 | 1.0187 | 0.9789 | -1.0634 | -1.3884 | 1.0479 | 0.000 | 0.000 |
| angular_5 | 30 | yes | 1.0293 | 1.0207 | 0.9804 | -1.4984 | -1.0884 | 1.0344 | 0.000 | 0.000 |
| angular_10 | 30 | yes | 1.0186 | 1.0153 | 0.9773 | -0.8166 | -2.8347 | 1.0308 | 0.000 | 0.000 |
| angular_15 | 30 | yes | 1.0142 | 1.0178 | 0.9764 | -0.6011 | -2.7368 | 1.0382 | 0.000 | 0.000 |
| outside_r0.40 | 30 | no | 1.0219 | 1.0155 | 0.9634 | -0.5986 | -7.8816 | 1.0513 | 0.000 | 1.000 |
| outside_a25 | 30 | no | 1.0150 | 1.0110 | 0.9653 | -0.4305 | -1.0181 | 1.0396 | 0.000 | 1.000 |

probe_passed (on every in-trust-region shell: LUT mean efficiency <= 1.2 AND pooled eta > 0): False
Model 1 column: unavailable (no bound Model 1 for these views).
