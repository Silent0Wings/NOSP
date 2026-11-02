# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\elongated_diagonal_v80_r32_seed1337.nospds` |
| dataset SHA-256 | `0b769f7893cd64ecdf0217658a2277da5513f789888ad6ced83b9c896badc5b5` |
| records | 80 (schema v2, CRC32 0x2389235A) |
| scene source | file |
| mesh SHA-256 | `27054315dd4443b34ea9357d8908c983362d2ac1bbcc20942efa7ce33c129419` |
| triangles | 260 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\elongated_diagonal_v80_r32_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\full\03_audit\audit_elongated_diagonal --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.785% and the best constant cell by 1.709% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 80 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.7849 % |
| oracle gain vs best constant cell (view-dependence index) | 1.7088 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 80 | 0 | 0.98215 | 0.99081 | 0.95253 | 1.00000 | 100.00 % | 46.25 % |
| best constant cell (Z, t=0.50) | 80 | 0 | 0.99924 | 0.99805 | 0.96235 | 1.04675 | 51.25 % | 36.25 % |
| spatial median (X, t=0.50) | 80 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 80 | 0 | 1.65171 | 1.07864 | 1.01085 | 4.12079 | 5.00 % | 2.50 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 136 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 1 of 136 scored |
| near-tie views (2nd best within 1 %) | 63.75 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 1.96 % / 15.69 % |
