# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/contrasting_mesh_headroom_20261017/curved_torus_v40_r64_shells.nospds` |
| dataset SHA-256 | `41f0af8b6548ac936f3f627021135c8ff2176f54d74ee840c9ccfd18cd55bf74` |
| records | 240 (schema v2, CRC32 0x3C58831D) |
| scene source | file |
| mesh SHA-256 | `0ed75106721700c13f0379fed5350b86aae305655643593c9a7f603441e80b43` |
| triangles | 768 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/contrasting_mesh_headroom_20261017/curved_torus_v40_r64_shells.nospds --out .ignore/benchmark_results/contrasting_mesh_headroom_20261017/curved_torus_v40_r64_shells --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.976% and the best constant cell by 1.971% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 240 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.9758 % |
| oracle gain vs best constant cell (view-dependence index) | 1.9710 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 240 | 0 | 0.98024 | 0.99073 | 0.95320 | 1.00000 | 100.00 % | 47.50 % |
| best constant cell (Z, t=0.48) | 240 | 0 | 0.99995 | 1.00000 | 0.99598 | 1.00418 | 55.42 % | 1.25 % |
| spatial median (X, t=0.50) | 240 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 240 | 0 | 1.03291 | 1.02353 | 0.99917 | 1.07970 | 12.50 % | 4.58 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 135 / 153 |
| near-tie views (2nd best within 1 %) | 89.17 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 3.92 % / 15.69 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 1.03578 | 40 | 0.94402 | 5.598 % | 5.557 % | LEARNABLE |
| 1.55367 | 40 | 0.97589 | 2.411 % | 2.404 % | LEARNABLE |
| 2.58944 | 40 | 0.98424 | 1.576 % | 1.568 % | LEARNABLE |
| 5.17889 | 40 | 0.99001 | 0.999 % | 0.990 % | nothing to learn |
| 10.35777 | 40 | 0.99443 | 0.557 % | 0.550 % | nothing to learn |
| 20.71555 | 40 | 0.99286 | 0.714 % | 0.714 % | nothing to learn |
| **pooled (all shells)** | 240 | 0.98024 | 1.976 % | 1.971 % | LEARNABLE |

