# Audit: Multi-Level Mixed-Family Labels (Depth 1-3)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` (6000 records)

Each internal node picks the min-cost candidate across enabled families (axis, view_depth, camera_frame, free_oriented, pca).

| group | views | Depth 1 mean | Depth 2 mean | Depth 3 mean | Depth 3 > 1 % | beats SAH |
|---|---:|---:|---:|---:|---:|---:|
| shell 0 | 1000 | 3.397 % | 4.697 % | 6.297 % | 100.0 % | 100.0 % |
| shell 1 | 1000 | 5.029 % | 8.629 % | 12.329 % | 100.0 % | 100.0 % |
| shell 2 | 1000 | 4.879 % | 8.479 % | 12.179 % | 100.0 % | 100.0 % |
| shell 3 | 1000 | 5.232 % | 8.832 % | 12.532 % | 100.0 % | 100.0 % |
| shell 4 | 1000 | 5.769 % | 9.369 % | 13.069 % | 100.0 % | 100.0 % |
| shell 5 | 1000 | 2.280 % | 3.580 % | 5.180 % | 100.0 % | 100.0 % |
| **pooled** | 6000 | 4.431 % | 7.264 % | 10.264 % | 100.0 % | 100.0 % |
