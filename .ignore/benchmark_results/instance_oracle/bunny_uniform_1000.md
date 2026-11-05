# Instance-culling headroom on bunny instances

Written by `nosp_instance_oracle_bench`.

- Scene: 1000 bunny instances, uniform, seed 20261006, mesh sha256 e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c
- Views: 300 fly-through poses; repetitions 5; labels .ignore/benchmark_results/instance_oracle/bunny_uniform_1000.nospinst

## Headroom over dominant-axis (AABB tests + returned instances)

| Row | Poses | Mean oracle cost | Mean dominant-axis cost | Headroom |
|---|---|---|---|---|
| Own argmin (ceiling) | 300 | 662.9 | 1108.5 | 40.20 % |
| Held out: odd poses from the even poses' labels | 150 | 768.1 | 1110.0 | 30.80 % |

Axis differs from dominant-axis on 288 of 300 poses.

## Backends on the same views

| Backend | Parity | Mismatching frames | Visible, summed | Build us | Mean query us | Median | P95 | Memory bytes |
|---|---|---|---|---|---|---|---|---|
| brute-force(direct) | pass | 0 | 98975 | 7.1 | 4.79 | 4.20 | 8.20 | 24000 |
| UniformGridIndex (sparse_spatial_hash grid; refit: cell re-place on dirty update) | pass | 0 | 98975 | 187.4 | 13.55 | 12.05 | 21.31 | 183128 |
| OctreeIndex (OrthoTree box octree; refit: leaf re-place + MBR refit upward) | pass | 0 | 98975 | 190.3 | 5.40 | 4.60 | 10.40 | 107936 |
| BVHIndex (madmann91/bvh binned-SAH; rebuild-on-dirty in Update) | pass | 0 | 98975 | 230.3 | 2.97 | 2.50 | 6.50 | 47456 |
| PCAOrientedIndex (PCA median split, rebuild-on-update) | pass | 0 | 98975 | 178.7 | 3.13 | 2.30 | 7.30 | 108000 |
| DominantAxisIndex | pass | 0 | 98975 | 20.4 | 5.38 | 4.70 | 9.10 | 49624 |
| IndexiconKDTree | pass | 0 | 98975 | 71.0 | 4.41 | 3.90 | 7.70 | 24080 |
| IndexiconQuadtree | pass | 0 | 98975 | 81.9 | 4.39 | 3.80 | 7.70 | 24080 |
| IndexiconRTreeMBR | pass | 0 | 98975 | 542.7 | 4.47 | 3.90 | 7.90 | 24080 |
| NOSPOracle | pass | 0 | 98975 | 45.7 | 3.94 | 3.50 | 7.90 | 49624 |
