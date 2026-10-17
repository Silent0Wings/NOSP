# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/contrasting_mesh_headroom_20261017/elongated_diagonal_v40_r64_shells.nospds` |
| dataset SHA-256 | `a21e2c2d3c00e14fe46c6b99e8ce9b24f021a027b31ca36a5f5577eced000768` |
| records | 240 (schema v2, CRC32 0xCA72D147) |
| scene source | file |
| mesh SHA-256 | `27054315dd4443b34ea9357d8908c983362d2ac1bbcc20942efa7ce33c129419` |
| triangles | 260 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/contrasting_mesh_headroom_20261017/elongated_diagonal_v40_r64_shells.nospds --out .ignore/benchmark_results/contrasting_mesh_headroom_20261017/elongated_diagonal_v40_r64_shells --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.235% and the best constant cell by 1.235% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 240 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.2345 % |
| oracle gain vs best constant cell (view-dependence index) | 1.2345 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 240 | 0 | 0.98765 | 0.99502 | 0.96522 | 1.00000 | 100.00 % | 32.92 % |
| best constant cell (X, t=0.50) | 240 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (X, t=0.50) | 240 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 240 | 0 | 1.55042 | 1.07929 | 1.00088 | 2.77316 | 9.17 % | 1.67 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 136 / 153 |
| near-tie views (2nd best within 1 %) | 76.67 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 1.96 % / 15.69 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.65088 | 40 | 0.97565 | 2.435 % | 2.435 % | LEARNABLE |
| 0.97632 | 40 | 0.98298 | 1.702 % | 1.702 % | LEARNABLE |
| 1.62720 | 40 | 0.98593 | 1.407 % | 1.352 % | LEARNABLE |
| 3.25440 | 40 | 0.98917 | 1.083 % | 0.639 % | nothing to learn |
| 6.50879 | 40 | 0.99456 | 0.544 % | 0.544 % | nothing to learn |
| 13.01759 | 40 | 0.99763 | 0.237 % | 0.237 % | nothing to learn |
| **pooled (all shells)** | 240 | 0.98765 | 1.235 % | 1.235 % | LEARNABLE |

