# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/contrasting_mesh_headroom_20261017/high_depth_complexity_v40_r64_shells.nospds` |
| dataset SHA-256 | `5fde960a16ba1f695cc5e3db587a365d7d48082e32a47f54db212777949c78d8` |
| records | 240 (schema v2, CRC32 0x525C4E6D) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/contrasting_mesh_headroom_20261017/high_depth_complexity_v40_r64_shells.nospds --out .ignore/benchmark_results/contrasting_mesh_headroom_20261017/high_depth_complexity_v40_r64_shells --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.932% and the best constant cell by 3.932% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 240 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.9325 % |
| oracle gain vs best constant cell (view-dependence index) | 3.9325 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 240 | 0 | 0.96068 | 0.97897 | 0.90754 | 0.99817 | 100.00 % | 72.50 % |
| best constant cell (Y, t=0.48) | 240 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (Y, t=0.50) | 240 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 240 | 0 | 1.26481 | 1.03754 | 0.99978 | 1.98494 | 17.92 % | 7.08 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 149 / 153 |
| near-tie views (2nd best within 1 %) | 88.75 % |
| rejected (+inf) cells, X / Y / Z | 1.96 % / 3.92 % / 1.96 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.62390 | 40 | 0.92893 | 7.107 % | 7.107 % | LEARNABLE |
| 0.93585 | 40 | 0.93877 | 6.123 % | 6.023 % | LEARNABLE |
| 1.55976 | 40 | 0.94873 | 5.127 % | 4.714 % | LEARNABLE |
| 3.11951 | 40 | 0.97102 | 2.898 % | 2.837 % | LEARNABLE |
| 6.23903 | 40 | 0.98244 | 1.756 % | 1.617 % | LEARNABLE |
| 12.47806 | 40 | 0.99416 | 0.584 % | 0.567 % | nothing to learn |
| **pooled (all shells)** | 240 | 0.96068 | 3.932 % | 3.932 % | LEARNABLE |

