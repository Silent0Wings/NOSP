# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v80_r32_seed1337.nospds` |
| dataset SHA-256 | `2507dff4308c359b3e70d36f2259be45bd3a8a9b975ad30bd4ee69a13b518ea3` |
| records | 80 (schema v2, CRC32 0xDB386F42) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v80_r32_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\full\03_audit\audit_bunny --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.334% and the best constant cell by 1.350% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 80 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.3336 % |
| oracle gain vs best constant cell (view-dependence index) | 1.3497 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 80 | 0 | 0.98666 | 0.98792 | 0.97279 | 0.99963 | 90.00 % | 57.50 % |
| best constant cell (Y, t=0.44) | 80 | 0 | 1.00016 | 0.99910 | 0.99343 | 1.00786 | 55.00 % | 3.75 % |
| spatial median (X, t=0.50) | 80 | 0 | 1.03105 | 1.03056 | 1.00471 | 1.05852 | 3.75 % | 0.00 % |
| random finite cell (seed 1337) | 80 | 0 | 1.03739 | 1.03885 | 1.00574 | 1.06948 | 5.00 % | 2.50 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 90.00 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |
