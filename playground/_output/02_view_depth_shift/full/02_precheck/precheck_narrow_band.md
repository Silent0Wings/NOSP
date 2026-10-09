# Pre-check: existing narrow-band view-depth labels

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` (6000 records)

Headroom = (C_SAH - C_viewdepth_best) / C_SAH. The narrow band only sweeps t in [0.05, 0.95] of the object's own depth extent (19 stations); it never samples the camera-to-object gap.

| group | views | mean | median | > 0 | > 1 % | beats axis family |
|---|---:|---:|---:|---:|---:|---:|
| shell 0 | 1000 | -3.463 % | -3.619 % | 8.9 % | 4.8 % | 0.2 % |
| shell 1 | 1000 | -4.538 % | -4.855 % | 3.6 % | 2.0 % | 0.0 % |
| shell 2 | 1000 | -4.433 % | -4.616 % | 2.9 % | 0.5 % | 0.1 % |
| shell 3 | 1000 | -3.109 % | -3.040 % | 5.2 % | 1.2 % | 0.2 % |
| shell 4 | 1000 | -0.925 % | -1.003 % | 26.4 % | 11.5 % | 0.3 % |
| shell 5 | 1000 | 0.102 % | 0.030 % | 51.5 % | 11.3 % | 1.8 % |
| **pooled** | 6000 | -2.728 % | -2.527 % | 16.4 % | 5.2 % | 0.4 % |

**Narrow-band verdict: NEGATIVE.** Training waits for the wide sweep (stage 3).
