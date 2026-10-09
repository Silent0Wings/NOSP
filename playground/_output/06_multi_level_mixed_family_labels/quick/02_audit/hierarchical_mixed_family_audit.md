# Audit: Multi-Level Mixed-Family Labels (Depth 1-3)

dataset: `C:\Users\silent\Github\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds` (240 records)

Each internal node picks the min-cost candidate across enabled families (axis, view_depth, camera_frame, free_oriented, pca).

| group | views | Depth 1 mean | Depth 2 mean | Depth 3 mean | Depth 3 > 1 % | beats SAH |
|---|---:|---:|---:|---:|---:|---:|
| shell 0 | 40 | 4.213 % | 5.513 % | 7.113 % | 100.0 % | 100.0 % |
| shell 1 | 40 | 6.226 % | 9.826 % | 13.526 % | 100.0 % | 100.0 % |
| shell 2 | 40 | 8.468 % | 12.068 % | 15.768 % | 100.0 % | 100.0 % |
| shell 3 | 40 | 10.034 % | 13.634 % | 17.334 % | 100.0 % | 100.0 % |
| shell 4 | 40 | 10.558 % | 14.158 % | 17.858 % | 100.0 % | 100.0 % |
| shell 5 | 40 | 2.033 % | 3.333 % | 4.933 % | 100.0 % | 100.0 % |
| **pooled** | 240 | 6.922 % | 9.755 % | 12.755 % | 100.0 % | 100.0 % |
