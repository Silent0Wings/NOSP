# FOV sweep report (Phase A)

Measured scope only: bunny, 1x shell, N = 250 directions, axis-root family, 64x64 rays.

**Verdict: NOT DECIDED BY THE PLAN'S RULE.** Rule: INFORMATION-BEARING needs pooled gain CI lower bound >= 1.0 % and mean off-diagonal regret >= 0.5 %; HEADROOM-ONLY means headroom varies but regret < 0.5 %.

**Owner ruling 2026-11-06 (owner_decisions.md, round 5), thresholds unchanged: NOT INFORMATION-BEARING at the measured scope.** The pooled gain CI stays below the declared 1 % bar under both protocols, so FOV does not enter a training set. Caveats: regret >= 0.5 %, and the FOV 75 and 90 degree rows are LEARNABLE under both protocols. The verdict line above is the measured one, kept as written.

Mean off-diagonal transfer regret: 0.649 % (max 1.381 %, 132 pairs).

## Pooled information gain (oracle vs best constant per configuration)

Bootstrap over shared view indices, B = 2000, seed 1337.

| set | gain | CI 95 % |
|---|---:|---|
| P1 (fixed radius) | 0.722 % | [0.643, 0.803] % |
| P2 (re-fit) | 0.817 % | [0.738, 0.897] % |

Phase B: does not run (needs a pooled CI lower bound >= 1.0 %).

## Per configuration

| configuration | gain vs best constant | CI 95 % | CI verdict | phi mean | phi P10 |
|---|---:|---|---|---:|---:|
| fov_45_p1 | 0.729 % | [0.646, 0.816] % | nothing | 1.000000 | 1.000000 |
| fov_20_p1 | 0.752 % | [0.646, 0.866] % | nothing | 0.811871 | 0.718116 |
| fov_30_p1 | 0.578 % | [0.498, 0.662] % | nothing | 0.999675 | 1.000000 |
| fov_60_p1 | 0.837 % | [0.750, 0.932] % | nothing | 1.000000 | 1.000000 |
| fov_75_p1 | 1.108 % | [1.003, 1.219] % | LEARNABLE | 1.000000 | 1.000000 |
| fov_90_p1 | 1.257 % | [1.135, 1.382] % | LEARNABLE | 1.000000 | 1.000000 |
| fov_20_p2 | 0.542 % | [0.464, 0.619] % | nothing | 1.000000 | 1.000000 |
| fov_30_p2 | 0.578 % | [0.501, 0.650] % | nothing | 1.000000 | 1.000000 |
| fov_45_p2 | 0.729 % | [0.646, 0.816] % | nothing | 1.000000 | 1.000000 |
| fov_60_p2 | 0.909 % | [0.808, 1.013] % | nothing | 1.000000 | 1.000000 |
| fov_75_p2 | 1.158 % | [1.028, 1.281] % | LEARNABLE | 1.000000 | 1.000000 |
| fov_90_p2 | 1.477 % | [1.320, 1.643] % | LEARNABLE | 1.000000 | 1.000000 |

## What is proven / not proven

- Proven at this scope: the numbers above, on the datasets listed below.
- Not proven: any other mesh, shell, split family or ray grid; any model result (no model was trained).
- The tool's exit 5 and its NOTHING TO LEARN headline describe only the first dataset listed, the 45 degree reference, not the sweep.

Regret matrix: `FOV_sweep_audit_regret.csv`. Audit: `FOV_sweep_audit.md`.

## Commands

```
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_20_p1.nospds --views 250 --rays 64 --seed 1337 --fovy 20 --fit-mode fixed_radius
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_30_p1.nospds --views 250 --rays 64 --seed 1337 --fovy 30 --fit-mode fixed_radius
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds --views 250 --rays 64 --seed 1337 --fovy 45 --fit-mode fixed_radius
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_60_p1.nospds --views 250 --rays 64 --seed 1337 --fovy 60 --fit-mode fixed_radius
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_75_p1.nospds --views 250 --rays 64 --seed 1337 --fovy 75 --fit-mode fixed_radius
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_90_p1.nospds --views 250 --rays 64 --seed 1337 --fovy 90 --fit-mode fixed_radius
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_20_p2.nospds --views 250 --rays 64 --seed 1337 --fovy 20 --fit-mode refit
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_30_p2.nospds --views 250 --rays 64 --seed 1337 --fovy 30 --fit-mode refit
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_45_p2.nospds --views 250 --rays 64 --seed 1337 --fovy 45 --fit-mode refit
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_60_p2.nospds --views 250 --rays 64 --seed 1337 --fovy 60 --fit-mode refit
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_75_p2.nospds --views 250 --rays 64 --seed 1337 --fovy 75 --fit-mode refit
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\fov_90_p2.nospds --views 250 --rays 64 --seed 1337 --fovy 90 --fit-mode refit
build/bin/nosp_headroom_audit --datasets .ignore\benchmark_results\camera_dim_sweeps\fov_45_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_20_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_30_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_60_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_75_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_90_p1.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_20_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_30_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_45_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_60_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_75_p2.nospds,.ignore\benchmark_results\camera_dim_sweeps\fov_90_p2.nospds --group-by file --ci --transfer-regret --framing --out .ignore\benchmark_results\camera_dim_sweeps\FOV_sweep_audit
```

## Dataset SHA-256

| dataset | SHA-256 |
|---|---|
| fov_45_p1 | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| fov_20_p1 | `ec2e3de88404b2427d1408b3e76684e537e4ddabb4adcec714d38c4249bde3d6` |
| fov_30_p1 | `fad0e3d4f60399e5d927f191031582e2773dc82b9099b7f122f49bb231b9b741` |
| fov_60_p1 | `03547962e2be2d174451dc3ecd289072b495c94f1ee627818516235be479ff76` |
| fov_75_p1 | `49bf4f733f6786180df857ef6bcc4f26332a846a7405fc178223606692af49f1` |
| fov_90_p1 | `c47eb88147b28fcfd53daf6d4dfa447c7e4316ac9e8cea10eaee3c14c6c6c365` |
| fov_20_p2 | `6c24c9ca6e4b1f4e7f342e81babb65b0ce584e83f803c3305b853fbe963020de` |
| fov_30_p2 | `5ce04c523350398c837e98c0b2f3cb83233e46ed19f3076ccdcb573fa49e89d5` |
| fov_45_p2 | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| fov_60_p2 | `1e49c525aac28887a42274fb22e5ce7fbc7717bd807cbbee1678be6b09d9080a` |
| fov_75_p2 | `ce8780d1fa2a1344f464ee0b297ec2c3c2851b050f59e0c7403aee4a6f8d9570` |
| fov_90_p2 | `9087e2cb92e068b3c020ef91b35eb88c66b18933d0fae800c18994d37994861e` |
