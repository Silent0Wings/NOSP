# Pre-check: existing narrow-band view-depth labels

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` (240 records)

Headroom = (C_SAH - C_viewdepth_best) / C_SAH. The narrow band only sweeps t in [0.05, 0.95] of the object's own depth extent (19 stations); it never samples the camera-to-object gap.

| group | views | mean | median | > 0 | > 1 % | beats axis family |
|---|---:|---:|---:|---:|---:|---:|
| shell 0 | 40 | -2.982 % | -2.741 % | 12.5 % | 10.0 % | 0.0 % |
| shell 1 | 40 | -3.642 % | -3.703 % | 17.5 % | 10.0 % | 0.0 % |
| shell 2 | 40 | -2.521 % | -2.827 % | 20.0 % | 17.5 % | 0.0 % |
| shell 3 | 40 | 0.069 % | -0.230 % | 50.0 % | 47.5 % | 2.5 % |
| shell 4 | 40 | 2.650 % | 2.341 % | 72.5 % | 67.5 % | 2.5 % |
| shell 5 | 40 | 0.253 % | 0.000 % | 22.5 % | 17.5 % | 5.0 % |
| **pooled** | 240 | -1.029 % | -0.899 % | 32.5 % | 28.3 % | 1.7 % |

**Narrow-band verdict: NEGATIVE.** Training waits for the wide sweep (stage 3).
