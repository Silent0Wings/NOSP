# Gradient maps — C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\_selftest\gain

- cells: 32 rows, workloads: W_cull, W_ray
- PNG maps: yes (matplotlib 3.11.1)
- table style: 6 (latitude) x 12 (longitude) majority winner

| slot | entrant | name | status | memory (bytes) |
|---:|---:|---|---|---:|
| 0 | 0 | BVHIndex | Ok | 1048576 |
| 1 | 3 | OctreeIndex | Ok | 2097152 |
| 2 | 5 | UniformGridIndex | Ok | 3145728 |
| 3 | 9 | BruteForceIndex | Ok | 4194304 |

| workload | level | cells | winning slots (share) | ties | mean margin % |
|---|---:|---:|---|---:|---:|
| W_cull | 0 | 8 | x_00 100.0% | 0 | 0.0000 |
| W_cull | 1 | 8 | x_00 100.0% | 0 | 0.0000 |
| W_ray | 0 | 8 | x_03 100.0% | 0 | 15.0000 |
| W_ray | 1 | 8 | x_00 100.0% | 0 | 9.0909 |

- slot table notes: none
- geometry: manifest.json:poses (matched by poseId)
- degradations: none
