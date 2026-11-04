# Headroom Audit

**Tool:** `nosp_headroom_audit` (backlog `headroom-ceiling-precheck`)

| Input | Value |
|---|---|
| dataset | `.ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds` |
| dataset SHA-256 | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| records | 250 (schema v2, CRC32 0xB50BF51C) |
| scene source | file |
| mesh SHA-256 | `e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c` |
| triangles | 4968 |
| command | `nosp_headroom_audit --dataset .ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds --out .ignore\benchmark_results\camera_dim_sweeps\ROLL_sweep_audit --min-headroom-pct 1.000 --seed 1337 --group-by file --datasets .ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_90.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_180.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_15.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_30.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_45.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_60.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_75.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_0.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_45.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_90.nospds --ci --ci-samples 2000 --ci-seed 1337 --transfer-regret --framing` |

## Verdict: NOTHING TO LEARN

the per-view oracle beats SAH by only 0.708% (< 1.000% threshold).

| | Value |
|---|---:|
| views | 250 |
| threshold (min headroom) | 1.000 % |
| oracle gain vs SAH | 0.7083 % |
| oracle gain vs best constant cell (view-dependence index) | 0.7286 % |

## Baseline rows (C / C_SAH per view; 1.00000 = SAH; lower is better)

| row | n | non-finite | mean | median | P10 | P90 | <= SAH | <= 0.99 SAH |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle (per-view best cell) | 250 | 0 | 0.99292 | 0.99477 | 0.98196 | 1.00079 | 85.20 % | 31.20 % |
| best constant cell (Y, t=0.44) | 250 | 0 | 1.00020 | 1.00013 | 0.99580 | 1.00442 | 48.80 % | 0.00 % |
| spatial median (X, t=0.50) | 250 | 0 | 1.02936 | 1.02751 | 1.01078 | 1.05157 | 0.40 % | 0.00 % |
| random finite cell (seed 1337) | 250 | 0 | 1.03304 | 1.03222 | 1.00433 | 1.06287 | 4.40 % | 1.20 % |

## Label diagnostics

| | Value |
|---|---:|
| cells finite on every view | 121 / 153 |
| fixed cells with mean C/C_SAH < 1.000 | 0 of 121 scored |
| near-tie views (2nd best within 1 %) | 97.20 % |
| rejected (+inf) cells, X / Y / Z | 17.65 % / 15.69 % / 29.41 % |

## Opt-in statistics

Grouping: file; verdict columns: `point` = AuditHeadroom's rule, `CI verdict` = bootstrap lower bound >= threshold (B=2000, seed 1337; best constant re-selected per resample; gain = oracle vs best constant, % of C_SAH).

| group | views | oracle x SAH | gain vs best const | CI 95 % | point | CI verdict | phi mean | phi P10 | phi min |
|---|---:|---:|---:|---|---|---|---:|---:|---:|
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds | 250 | 0.99292 | 0.729 % | [0.646, 0.816] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_90.nospds | 250 | 0.99292 | 0.729 % | [0.646, 0.816] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_180.nospds | 250 | 0.99292 | 0.729 % | [0.646, 0.816] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_15.nospds | 250 | 0.99397 | 0.608 % | [0.533, 0.686] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_30.nospds | 250 | 0.99418 | 0.580 % | [0.509, 0.658] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_45.nospds | 250 | 0.99358 | 0.656 % | [0.584, 0.737] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_60.nospds | 250 | 0.99411 | 0.606 % | [0.532, 0.685] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a1_75.nospds | 250 | 0.99369 | 0.614 % | [0.539, 0.692] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_0.nospds | 250 | 0.99089 | 0.940 % | [0.851, 1.034] % | nothing | not shown | 1.0000 | 1.0000 | 1.0000 |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_45.nospds | 250 | 0.99320 | 0.689 % | [0.610, 0.770] % | nothing | not shown | - | - | - |
| .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_90.nospds | 250 | 0.99092 | 0.903 % | [0.805, 0.997] % | nothing | not shown | - | - | - |

phi = share of triangle centroids inside the view frustum (eye = pose, aim = scene centre, world-up; fovy and aspect from each group's own provenance); no occlusion, no near/far.

phi not computed for:
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_90.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_180.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_15.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_30.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_45.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_60.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a1_75.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_45.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)
- .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_90.nospds: roll / pan dataset (phi models a roll-0, pan-0 orbit only)

### Transfer regret rho_AB = mean_v[C(cell*_A(v)|B,v) / C(cell*_B(v)|B,v)] - 1

Row A = whose per-view best cell is applied, column B = whose view/costs it is applied to. 0 means the choice transfers. Views paired by viewpointId rank (equal group sizes required; NaN = not pairable). Best-cell agreement % is tie-sensitive and is not an information measure.

| A \ B | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds) | 0.00000 | 0.00000 | 0.00000 | 0.00238 | 0.00242 | 0.00294 | 0.00254 | 0.00269 | 0.00567 | 0.00352 | 0.00480 |
| 1 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_90.nospds) | 0.00000 | 0.00000 | 0.00000 | 0.00238 | 0.00242 | 0.00294 | 0.00254 | 0.00269 | 0.00567 | 0.00352 | 0.00480 |
| 2 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_180.nospds) | 0.00000 | 0.00000 | 0.00000 | 0.00238 | 0.00242 | 0.00294 | 0.00254 | 0.00269 | 0.00567 | 0.00352 | 0.00480 |
| 3 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_15.nospds) | 0.00252 | 0.00252 | 0.00252 | 0.00000 | 0.00193 | 0.00225 | 0.00181 | 0.00175 | 0.00577 | 0.00292 | 0.00585 |
| 4 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_30.nospds) | 0.00263 | 0.00263 | 0.00263 | 0.00183 | 0.00000 | 0.00183 | 0.00140 | 0.00152 | 0.00588 | 0.00249 | 0.00545 |
| 5 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_45.nospds) | 0.00268 | 0.00268 | 0.00268 | 0.00225 | 0.00175 | 0.00000 | 0.00194 | 0.00203 | 0.00636 | 0.00276 | 0.00561 |
| 6 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_60.nospds) | 0.00258 | 0.00258 | 0.00258 | 0.00210 | 0.00159 | 0.00179 | 0.00000 | 0.00184 | 0.00601 | 0.00279 | 0.00545 |
| 7 (.ignore\benchmark_results\camera_dim_sweeps\roll_a1_75.nospds) | 0.00263 | 0.00263 | 0.00263 | 0.00190 | 0.00181 | 0.00239 | 0.00193 | 0.00000 | 0.00593 | 0.00290 | 0.00584 |
| 8 (.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_0.nospds) | 0.00470 | 0.00470 | 0.00470 | 0.00475 | 0.00433 | 0.00493 | 0.00444 | 0.00456 | 0.00000 | 0.00569 | 0.00819 |
| 9 (.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_45.nospds) | 0.00369 | 0.00369 | 0.00369 | 0.00301 | 0.00288 | 0.00297 | 0.00270 | 0.00295 | 0.00704 | 0.00000 | 0.00694 |
| 10 (.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_90.nospds) | 0.00371 | 0.00371 | 0.00371 | 0.00448 | 0.00447 | 0.00445 | 0.00421 | 0.00435 | 0.00824 | 0.00553 | 0.00000 |

