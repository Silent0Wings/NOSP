# Gradient maps — C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\quick\01_collect\whole-view_both

- cells: 64 rows, workloads: W_cull, W_ray, cell index: 0
- PNG maps: no
- table style: 6 (latitude) x 12 (longitude) majority winner

| slot | entrant | name | status | memory (bytes) |
|---:|---:|---|---|---:|
| 0 | 0 | bruteforce | - | ? |
| 1 | 3 | flatbvh-sah-leaf4 | - | ? |
| 2 | 3 | flatbvh-sah-leaf8 | - | ? |
| 3 | 3 | flatbvh-sah-leaf16 | - | ? |

| workload | level | cell | cells | winning slots (share) | ties | mean margin % |
|---|---:|---:|---:|---|---:|---:|
| W_cull | 0 | 0 | 16 | x_00 37.5%, x_03 62.5% | 1 | 6.0143 |
| W_cull | 1 | 0 | 16 | x_00 100.0% | 0 | 18.0720 |
| W_ray | 0 | 0 | 16 | x_01 100.0% | 0 | 6.2995 |
| W_ray | 1 | 0 | 16 | x_00 31.2%, x_01 68.8% | 16 | 0.0000 |

- slot table notes: bucket_table.json is not valid JSON (Invalid \escape at line 4); read after escaping stray backslashes (unescaped Windows path in the tool's output); slot 0: no per-slot memory column found; slot 1: no per-slot memory column found; slot 2: no per-slot memory column found; slot 3: no per-slot memory column found
- geometry: cells.csv posX/posY/posZ (look direction towards the sampled-position centroid)
- degradations: matplotlib unavailable in C:\Users\silent\Github\NOSP-\tools\training\.venv\Scripts\python.exe: No module named 'matplotlib'; PNG maps skipped, text tables/CSV/Markdown written instead
