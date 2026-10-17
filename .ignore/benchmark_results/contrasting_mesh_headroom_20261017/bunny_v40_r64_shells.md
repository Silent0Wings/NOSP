# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `playground/_cache/datasets/bunny_v40_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds` |
| dataset SHA-256 | `fe497ac5a9d701ef7e7e18a8565ec71101c98bed34b7db488a1fd6db4af6cea1` |
| records | 240 (schema v2, CRC32 0x1D51D8F6) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset playground/_cache/datasets/bunny_v40_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds --out .ignore/benchmark_results/contrasting_mesh_headroom_20261017/bunny_v40_r64_shells --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.267% and the best constant cell by 1.279% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 240 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.2670 % |
| oracle gain vs best constant cell (view-dependence index) | 1.2787 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 240 | 0 | 0.98733 | 0.98916 | 0.97595 | 0.99947 | 90.83 % | 53.75 % |
| best constant cell (Y, t=0.44) | 240 | 0 | 1.00012 | 0.99970 | 0.99536 | 1.00553 | 54.58 % | 2.50 % |
| spatial median (X, t=0.50) | 240 | 0 | 1.01876 | 1.01706 | 0.99632 | 1.04638 | 15.00 % | 3.33 % |
| random finite cell (seed 1337) | 240 | 0 | 1.02239 | 1.01866 | 0.99781 | 1.05416 | 13.75 % | 4.58 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| near-tie views (2nd best within 1 %) | 97.92 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.14988 | 40 | 0.97845 | 2.155 % | 2.209 % | LEARNABLE |
| 0.22482 | 40 | 0.99090 | 0.910 % | 0.915 % | nothing to learn |
| 0.37470 | 40 | 0.99249 | 0.751 % | 0.739 % | nothing to learn |
| 0.74940 | 40 | 0.98909 | 1.091 % | 1.195 % | LEARNABLE |
| 1.49880 | 40 | 0.98507 | 1.493 % | 1.485 % | LEARNABLE |
| 2.99760 | 40 | 0.98798 | 1.202 % | 1.029 % | LEARNABLE |
| **pooled (all shells)** | 240 | 0.98733 | 1.267 % | 1.279 % | LEARNABLE |

