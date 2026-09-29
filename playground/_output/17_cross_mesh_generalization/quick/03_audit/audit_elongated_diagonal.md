# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\elongated_diagonal_v20_r16_seed1337.nospds` |
| dataset SHA-256 | `c2759c63d5653f4b7a30b3549803455cf73a6ff4986d97364a8906dae7118d34` |
| records | 20 (schema v2, CRC32 0x1B3BD884) |
| scene source | file |
| mesh SHA-256 | `27054315dd4443b34ea9357d8908c983362d2ac1bbcc20942efa7ce33c129419` |
| triangles | 260 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\elongated_diagonal_v20_r16_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\quick\03_audit\audit_elongated_diagonal --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 3.147% and the best constant cell by 3.147% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 20 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 3.1465 % |
| oracle gain vs best constant cell (view-dependence index) | 3.1465 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 20 | 0 | 0.96853 | 0.97133 | 0.94782 | 0.99655 | 100.00 % | 85.00 % |
| best constant cell (X, t=0.50) | 20 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| spatial median (X, t=0.50) | 20 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 20 | 0 | 1.77817 | 1.04195 | 0.99252 | 4.30830 | 15.00 % | 10.00 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 136 / 153 |
| near-tie views (2nd best within 1 %) | 75.00 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 1.96 % / 15.69 % |
