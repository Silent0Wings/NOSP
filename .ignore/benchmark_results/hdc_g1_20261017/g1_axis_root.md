# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore/benchmark_results/hdc_g1_20261017/hdc_v1000.nospds` |
| dataset SHA-256 | `58ab84ad3d038f9f98b2ec97729c7ded8a4be3c5134a0bb8a1d67695fe97a4d5` |
| records | 6000 (schema v2, CRC32 0xBAD4EFD4) |
| scene source | file |
| mesh SHA-256 | `8c44b1312f28ba8cc5e298357888559a45ed50a995ab4ee473097ca28d2cf2d8` |
| triangles | 192 |
| command | `nosp_headroom_audit --dataset .ignore/benchmark_results/hdc_g1_20261017/hdc_v1000.nospds --out .ignore/benchmark_results/hdc_g1_20261017/g1_axis_root --min-headroom-pct 1.000 --seed 1337 --group-by-radius` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 4.015% and the best constant cell by 3.941% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 6000 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 4.0148 % |
| oracle gain vs best constant cell (view-dependence index) | 3.9409 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 6000 | 0 | 0.95985 | 0.97800 | 0.89526 | 0.99735 | 100.00 % | 71.85 % |
| best constant cell (Y, t=0.34) | 6000 | 0 | 0.99926 | 0.99831 | 0.96712 | 1.03386 | 53.32 % | 34.80 % |
| spatial median (Y, t=0.50) | 6000 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 6000 | 0 | 1.25330 | 1.03452 | 0.99787 | 1.99062 | 20.30 % | 6.25 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 149 / 153 |
| near-tie views (2nd best within 1 %) | 87.98 % |
| rejected (+inf) cells, X / Y / Z | 1.96 % / 3.92 % / 1.96 % |
## Per-distance breakdown (6 shells)

| shell radius | views | oracle x SAH | oracle gain vs SAH | oracle gain vs best constant | verdict |
|---:|---:|---:|---:|---:|---|
| 0.62390 | 1000 | 0.92909 | 7.091 % | 7.091 % | LEARNABLE |
| 0.93585 | 1000 | 0.93781 | 6.219 % | 5.947 % | LEARNABLE |
| 1.55976 | 1000 | 0.94909 | 5.091 % | 4.799 % | LEARNABLE |
| 3.11951 | 1000 | 0.96821 | 3.179 % | 2.892 % | LEARNABLE |
| 6.23903 | 1000 | 0.98326 | 1.674 % | 1.470 % | LEARNABLE |
| 12.47806 | 1000 | 0.99165 | 0.835 % | 0.558 % | nothing to learn |
| **pooled (all shells)** | 6000 | 0.95985 | 4.015 % | 3.941 % | LEARNABLE |

