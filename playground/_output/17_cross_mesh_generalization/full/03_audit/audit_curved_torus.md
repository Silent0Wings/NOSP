# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\curved_torus_v80_r32_seed1337.nospds` |
| dataset SHA-256 | `c12a7af6d07814ef20341b30bdb317f74df84dec45e5b60a8fa973b4ed7d1c64` |
| records | 80 (schema v2, CRC32 0xDAC28CF4) |
| scene source | file |
| mesh SHA-256 | `14ceb731fbf2b9db10bb3e23b727657b27b58c60dac7782d63cba7721534ab3c` |
| triangles | 768 |
| command | `nosp_headroom_audit --dataset C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\curved_torus_v80_r32_seed1337.nospds --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\17_cross_mesh_generalization\full\03_audit\audit_curved_torus --min-headroom-pct 1.000 --seed 1337` |

## Verdict: LEARNABLE

the per-view oracle beats SAH by 1.760% and the best constant cell by 1.752% (>= 1.000% threshold).

| | Value |
|---|---:|
| views | 80 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 1.7597 % |
| oracle gain vs best constant cell (view-dependence index) | 1.7522 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 80 | 0 | 0.98240 | 0.98436 | 0.96201 | 1.00000 | 100.00 % | 58.75 % |
| best constant cell (Z, t=0.48) | 80 | 0 | 0.99993 | 1.00000 | 0.99505 | 1.00466 | 53.75 % | 0.00 % |
| spatial median (X, t=0.50) | 80 | 0 | 1.00000 | 1.00000 | 1.00000 | 1.00000 | 100.00 % | 0.00 % |
| random finite cell (seed 1337) | 80 | 0 | 1.03856 | 1.03969 | 1.00069 | 1.07443 | 10.00 % | 7.50 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 135 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 3 of 135 scored |
| near-tie views (2nd best within 1 %) | 73.75 % |
| rejected (+inf) cells, X / Y / Z | 15.69 % / 3.92 % / 15.69 % |
