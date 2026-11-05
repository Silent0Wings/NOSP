# Instance-culling headroom on bunny instances

Written by `nosp_instance_oracle_bench`.

- Scene: 10000 bunny instances, uniform, seed 20261006, mesh sha256 e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c
- Views: 300 fly-through poses; repetitions 5; labels .ignore/benchmark_results/instance_oracle/bunny_uniform_10000.nospinst

## Headroom over dominant-axis (AABB tests + returned instances)

| Row | Poses | Mean oracle cost | Mean dominant-axis cost | Headroom |
|---|---|---|---|---|
| Own argmin (ceiling) | 300 | 6288.8 | 10198.7 | 38.34 % |
| Held out: odd poses from the even poses' labels | 150 | 7237.9 | 10213.9 | 29.14 % |

Axis differs from dominant-axis on 275 of 300 poses.

## Backends on the same views

| Backend | Parity | Mismatching frames | Visible, summed | Build us | Mean query us | Median | P95 | Memory bytes |
|---|---|---|---|---|---|---|---|---|
| brute-force(direct) | pass | 0 | 1359020 | 59.4 | 57.35 | 55.85 | 85.50 | 240000 |
| UniformGridIndex (sparse_spatial_hash grid; refit: cell re-place on dirty update) | pass | 0 | 1359020 | 1365.7 | 140.32 | 145.65 | 190.91 | 1149812 |
| OctreeIndex (OrthoTree box octree; refit: leaf re-place + MBR refit upward) | pass | 0 | 1359020 | 1290.1 | 34.61 | 35.50 | 58.90 | 753200 |
| BVHIndex (madmann91/bvh binned-SAH; rebuild-on-dirty in Update) | pass | 0 | 1359020 | 2583.2 | 25.16 | 27.00 | 41.10 | 472768 |
| PCAOrientedIndex (PCA median split, rebuild-on-update) | pass | 0 | 1359020 | 2723.8 | 46.20 | 45.80 | 84.40 | 1080000 |
| DominantAxisIndex | pass | 0 | 1359020 | 168.5 | 69.33 | 69.55 | 124.91 | 490624 |
| IndexiconKDTree | pass | 0 | 1359020 | 775.2 | 52.66 | 50.45 | 78.41 | 240080 |
| IndexiconQuadtree | pass | 0 | 1359020 | 948.9 | 54.03 | 52.45 | 80.30 | 240080 |
| IndexiconRTreeMBR | pass | 0 | 1359020 | 38447.9 | 52.43 | 50.20 | 78.10 | 240080 |
| NOSPOracle | pass | 0 | 1359020 | 459.2 | 52.54 | 50.10 | 88.81 | 490624 |
