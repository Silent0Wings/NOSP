# Instance-culling headroom on bunny instances, 1k and 10k

Each section is one `nosp_instance_oracle_bench` run under `tools/bench/run_measured.py`: records `instance_oracle/oracle_bench_1000.md` and `instance_oracle/oracle_bench_10000.md`, both VALID. MinGW build in `build-variants/gcc`, so query times are for that build.

Written by `nosp_instance_oracle_bench`.

- Scene: 1000 bunny instances, uniform, seed 20261006, mesh sha256 e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c
- Views: 300 fly-through poses; repetitions 5; labels .ignore/benchmark_results/instance_oracle/bunny_uniform_1000.nospinst

### Headroom over dominant-axis (AABB tests + returned instances)

| Row | Poses | Mean oracle cost | Mean dominant-axis cost | Headroom |
|---|---|---|---|---|
| Own argmin (ceiling) | 300 | 662.9 | 1108.5 | 40.20 % |
| Held out: odd poses from the even poses' labels | 150 | 768.1 | 1110.0 | 30.80 % |

Axis differs from dominant-axis on 288 of 300 poses.

### Backends on the same views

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

Written by `nosp_instance_oracle_bench`.

- Scene: 10000 bunny instances, uniform, seed 20261006, mesh sha256 e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c
- Views: 300 fly-through poses; repetitions 5; labels .ignore/benchmark_results/instance_oracle/bunny_uniform_10000.nospinst

### Headroom over dominant-axis (AABB tests + returned instances)

| Row | Poses | Mean oracle cost | Mean dominant-axis cost | Headroom |
|---|---|---|---|---|
| Own argmin (ceiling) | 300 | 6288.8 | 10198.7 | 38.34 % |
| Held out: odd poses from the even poses' labels | 150 | 7237.9 | 10213.9 | 29.14 % |

Axis differs from dominant-axis on 275 of 300 poses.

### Backends on the same views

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
