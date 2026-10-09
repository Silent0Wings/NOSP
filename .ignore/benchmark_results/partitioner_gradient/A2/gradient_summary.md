# Gradient maps — .ignore\benchmark_results\partitioner_gradient\A2

- cells: 6144 rows, workloads: W_cull, W_ray, cell index: 0
- PNG maps: yes (matplotlib 3.11.2)
- table style: 6 (latitude) x 12 (longitude) majority winner

| slot | entrant | name | status | memory (bytes) |
|---:|---:|---|---|---:|
| 0 | 0 | bruteforce | - | ? |
| 1 | 3 | flatbvh-sah-leaf4 | - | ? |
| 2 | 3 | flatbvh-sah-leaf8 | - | ? |
| 3 | 3 | flatbvh-sah-leaf16 | - | ? |

| workload | level | cell | cells | winning slots (share) | ties | mean margin % |
|---|---:|---:|---:|---|---:|---:|
| W_cull | 0 | 0 | 512 | x_00 37.3%, x_03 62.7% | 2 | 6.0709 |
| W_cull | 1 | 0 | 512 | x_00 100.0% | 0 | 17.9787 |
| W_cull | 2 | 0 | 512 | x_00 100.0% | 0 | 18.0720 |
| W_cull | 3 | 0 | 512 | x_00 100.0% | 0 | 18.0720 |
| W_cull | 4 | 0 | 512 | x_00 100.0% | 0 | 18.0720 |
| W_cull | 5 | 0 | 512 | x_00 100.0% | 0 | 18.0720 |
| W_ray | 0 | 0 | 512 | x_01 100.0% | 0 | 6.3764 |
| W_ray | 1 | 0 | 512 | x_01 100.0% | 0 | 5.9495 |
| W_ray | 2 | 0 | 512 | x_01 100.0% | 0 | 5.4603 |
| W_ray | 3 | 0 | 512 | x_01 100.0% | 0 | 4.1871 |
| W_ray | 4 | 0 | 512 | x_01 100.0% | 0 | 2.1487 |
| W_ray | 5 | 0 | 512 | x_01 93.4%, x_02 6.6% | 36 | 0.7573 |

- slot table notes: slot 0: no per-slot memory column found; slot 1: no per-slot memory column found; slot 2: no per-slot memory column found; slot 3: no per-slot memory column found
- geometry: cells.csv posX/posY/posZ (look direction towards the sampled-position centroid)
- degradations: none
