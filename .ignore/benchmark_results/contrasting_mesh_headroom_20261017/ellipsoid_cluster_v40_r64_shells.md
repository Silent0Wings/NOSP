# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/contrasting_mesh_headroom_20261017/ellipsoid_cluster_v40_r64_shells.nospds` |
| dataset SHA-256 | `092985a7d928aac8309c6f039ea131ceb446877f6eac7bc9f0defc2058da6c15` |
| records | 240 (schema v2, CRC32 0x7CF8781F) |
| scene source | file |
| mesh SHA-256 | `8d669b54ff19fead7371cda07939df13ff26ad566eaee1dc2465f4dc0c254479` |
| triangles | 720 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/contrasting_mesh_headroom_20261017/ellipsoid_cluster_v40_r64_shells.nospds --out .ignore/benchmark_results/contrasting_mesh_headroom_20261017/ellipsoid_cluster_v40_r64_shells --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.168% and the best constant cell by 1.841% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 240 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.1679 % |
| oracle gain vs best constant cell (view-dependence index) | 1.8406 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 240 | 0 | 0.96832 | 0.97317 | 0.93821 | 0.99164 | 100.00 % | 81.67 % |
| best constant cell (Y, t=0.28) | 240 | 0 | 0.98673 | 0.99000 | 0.96836 | 1.00046 | 89.58 % | 50.00 % |
| spatial median (X, t=0.50) | 240 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 240 | 0 | 1.02458 | 1.01404 | 0.99025 | 1.07082 | 24.17 % | 10.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 135 / 153 |
| near-tie views (2nd best within 1 %) | 86.67 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 3.92 % / 15.69 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.77984 | 40 | 0.93139 | 6.861 % | 4.505 % | LEARNABLE |
| 1.16977 | 40 | 0.96083 | 3.917 % | 2.430 % | LEARNABLE |
| 1.94961 | 40 | 0.96265 | 3.735 % | 1.508 % | LEARNABLE |
| 3.89922 | 40 | 0.97656 | 2.344 % | 0.805 % | nothing to learn |
| 7.79844 | 40 | 0.98758 | 1.242 % | 0.765 % | nothing to learn |
| 15.59688 | 40 | 0.99092 | 0.908 % | 0.433 % | nothing to learn |
| **pooled (all shells)** | 240 | 0.96832 | 3.168 % | 1.841 % | LEARNABLE |

