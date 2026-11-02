# Gradient maps — C:\Users\Gica\Github_Clones\NOSP-\playground\_output\10_partitioner_gradient_whole_view\full\01_collect\whole-view_both

- cells: 12288 rows, workloads: W_cull, W_ray, cell index: 0
- PNG maps: yes (matplotlib 3.9.4)
- table style: 6 (latitude) x 12 (longitude) majority winner

| slot | entrant | name | status | memory (bytes) |
|---:|---:|---|---|---:|
| 0 | 0 | bruteforce | - | ? |
| 1 | 3 | flatbvh-sah-leaf4 | - | ? |
| 2 | 3 | flatbvh-sah-leaf8 | - | ? |
| 3 | 3 | flatbvh-sah-leaf16 | - | ? |
| 4 | 8 | pca-oriented | - | ? |
| 5 | 8 | pca-oriented | - | ? |

| workload | level | cell | cells | winning slots (share) | ties | mean margin % |
|---|---:|---:|---:|---|---:|---:|
| W_cull | 0 | 0 | 1024 | x_00 37.4%, x_03 62.6% | 11 | 6.0681 |
| W_cull | 1 | 0 | 1024 | x_00 100.0% | 0 | 17.9753 |
| W_cull | 2 | 0 | 1024 | x_00 100.0% | 0 | 18.0720 |
| W_cull | 3 | 0 | 1024 | x_00 100.0% | 0 | 18.0720 |
| W_cull | 4 | 0 | 1024 | x_00 100.0% | 0 | 18.0720 |
| W_cull | 5 | 0 | 1024 | x_00 100.0% | 0 | 18.0720 |
| W_ray | 0 | 0 | 1024 | x_01 100.0% | 0 | 6.3820 |
| W_ray | 1 | 0 | 1024 | x_01 100.0% | 0 | 5.9760 |
| W_ray | 2 | 0 | 1024 | x_01 100.0% | 0 | 5.4575 |
| W_ray | 3 | 0 | 1024 | x_01 100.0% | 0 | 4.0955 |
| W_ray | 4 | 0 | 1024 | x_01 100.0% | 0 | 2.1084 |
| W_ray | 5 | 0 | 1024 | x_01 100.0% | 8 | 0.7110 |

- slot table notes: slot 0: no per-slot memory column found; slot 1: no per-slot memory column found; slot 2: no per-slot memory column found; slot 3: no per-slot memory column found; slot 4: no per-slot memory column found; slot 5: no per-slot memory column found
- geometry: cells.csv posX/posY/posZ (look direction towards the sampled-position centroid)
- degradations: none
