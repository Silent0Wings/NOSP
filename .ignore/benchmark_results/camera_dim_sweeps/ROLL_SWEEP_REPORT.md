# ROLL sweep report (Phase A)

Measured scope only: bunny, 1x shell, N = 250 directions, axis-root family, 64x64 rays.

**Verdict: NO EFFECT.** Rule: INFORMATION-BEARING needs pooled gain CI lower bound >= 1.0 % and mean off-diagonal regret >= 0.5 %; HEADROOM-ONLY means headroom varies but regret < 0.5 %.

**Owner ruling 2026-11-06 (owner_decisions.md, round 5), thresholds unchanged: HEADROOM-ONLY, not NO EFFECT.** By the plan's own definition: the per-configuration gain varies (0.580-0.940 %, none learnable) and the regret 0.334 % is below 0.5 %, so the split choice transfers across roll. Roll stays out of the model, as before. The verdict line above is the measured one, kept as written.

Mean off-diagonal transfer regret: 0.334 % (max 0.824 %, 110 pairs).

## Pooled information gain (oracle vs best constant per configuration)

Bootstrap over shared view indices, B = 2000, seed 1337.

| set | gain | CI 95 % |
|---|---:|---|
| aspect 1.0 | 0.626 % | [0.559, 0.698] % |
| aspect 16:9 | 0.818 % | [0.749, 0.886] % |

Phase B: does not run (needs a pooled CI lower bound >= 1.0 %).

## Per configuration

| configuration | gain vs best constant | CI 95 % | CI verdict | phi mean | phi P10 |
|---|---:|---|---|---:|---:|
| roll_a1_0 | 0.729 % | [0.646, 0.816] % | nothing | 1.000000 | 1.000000 |
| roll_a1_90 | 0.729 % | [0.646, 0.816] % | nothing | n/a | n/a |
| roll_a1_180 | 0.729 % | [0.646, 0.816] % | nothing | n/a | n/a |
| roll_a1_15 | 0.608 % | [0.533, 0.686] % | nothing | n/a | n/a |
| roll_a1_30 | 0.580 % | [0.509, 0.658] % | nothing | n/a | n/a |
| roll_a1_45 | 0.656 % | [0.584, 0.737] % | nothing | n/a | n/a |
| roll_a1_60 | 0.606 % | [0.532, 0.685] % | nothing | n/a | n/a |
| roll_a1_75 | 0.614 % | [0.539, 0.692] % | nothing | n/a | n/a |
| roll_a16x9_0 | 0.940 % | [0.851, 1.034] % | nothing | 1.000000 | 1.000000 |
| roll_a16x9_45 | 0.689 % | [0.610, 0.770] % | nothing | n/a | n/a |
| roll_a16x9_90 | 0.903 % | [0.805, 0.997] % | nothing | n/a | n/a |

## What is proven / not proven

- Proven at this scope: the numbers above, on the datasets listed below.
- Not proven: any other mesh, shell, split family or ray grid; any model result (no model was trained).
- The tool's exit 5 and its NOTHING TO LEARN headline describe only the first dataset listed, the 45 degree reference, not the sweep.

Regret matrix: `ROLL_sweep_audit_regret.csv`. Audit: `ROLL_sweep_audit.md`.

## Commands

```
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds --views 250 --rays 64 --seed 1337 --roll-deg 0
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_90.nospds --views 250 --rays 64 --seed 1337 --roll-deg 90
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_180.nospds --views 250 --rays 64 --seed 1337 --roll-deg 180
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_15.nospds --views 250 --rays 64 --seed 1337 --roll-deg 15
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_30.nospds --views 250 --rays 64 --seed 1337 --roll-deg 30
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_45.nospds --views 250 --rays 64 --seed 1337 --roll-deg 45
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_60.nospds --views 250 --rays 64 --seed 1337 --roll-deg 60
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a1_75.nospds --views 250 --rays 64 --seed 1337 --roll-deg 75
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_0.nospds --views 250 --rays 64 --seed 1337 --aspect 1.7777778 --roll-deg 0
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_45.nospds --views 250 --rays 64 --seed 1337 --aspect 1.7777778 --roll-deg 45
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_90.nospds --views 250 --rays 64 --seed 1337 --aspect 1.7777778 --roll-deg 90
python tools/pipeline/camera_dim_sweep.py --check-provenance .ignore\benchmark_results\camera_dim_sweeps
build/bin/nosp_headroom_audit --datasets .ignore\benchmark_results\camera_dim_sweeps\roll_a1_0.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_90.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_180.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_15.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_30.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_45.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_60.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a1_75.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_0.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_45.nospds,.ignore\benchmark_results\camera_dim_sweeps\roll_a16x9_90.nospds --group-by file --ci --transfer-regret --framing --out .ignore\benchmark_results\camera_dim_sweeps\ROLL_sweep_audit
```

## Dataset SHA-256

| dataset | SHA-256 |
|---|---|
| roll_a1_0 | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| roll_a1_90 | `4d25f768d66a35f63728da143cb316de62aa29049ee4ec2e331a012310299f6a` |
| roll_a1_180 | `8d05ee2c525fbe648345fa02ce119a288385bae1aeb233661314d1abef84b858` |
| roll_a1_15 | `230cbb5c4898994b2b02b2e3a109f6d47661fbfe49a4d100194481822facbed1` |
| roll_a1_30 | `8d2972e9840d66f6f20ed14b287a23cbf121765ec8b0de47b1000948bf87e2d0` |
| roll_a1_45 | `6662bf813d6a7b58045ebb979be2c9ac0799de004fcd54edb05960b97f2b9b22` |
| roll_a1_60 | `77d7928f2e24159c3f966e08213716df30ad6be8d2672f8d5aa48970219969b2` |
| roll_a1_75 | `81877c9b4c39015834558737244e6bd104584694db763bb41fc3af1c03f8866e` |
| roll_a16x9_0 | `b16da9f00e5db9c5d53d82a6d8fadc6f89598a6d549a1fc2635292f4f227fb28` |
| roll_a16x9_45 | `493e070c65bbecc033d70b548f56ae14f8b4a35b8bf431746500d2f26b48802f` |
| roll_a16x9_90 | `5e8380072ffc0a43e76194e82701ddb42b6514348af8370b529ab6751a6464a6` |
