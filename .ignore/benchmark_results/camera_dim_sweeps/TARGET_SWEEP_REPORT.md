# TARGET sweep report (Phase A)

Measured scope only: bunny, 1x shell, N = 250 directions, axis-root family, 64x64 rays.

**Verdict: NOT DECIDED BY THE PLAN'S RULE.** Rule: INFORMATION-BEARING needs pooled gain CI lower bound >= 1.0 % and mean off-diagonal regret >= 0.5 %; HEADROOM-ONLY means headroom varies but regret < 0.5 %.

**Owner ruling 2026-11-06 (owner_decisions.md, round 5), thresholds unchanged: NOT INFORMATION-BEARING at the measured scope.** The pooled gain CI [0.714, 0.843] % stays below the declared 1 % bar, so the target offset does not enter a training set. Caveat: regret 0.613 % >= 0.5 %. The verdict line above is the measured one, kept as written.

Mean off-diagonal transfer regret: 0.613 % (max 2.609 %, 600 pairs).

## Pooled information gain (oracle vs best constant per configuration)

Bootstrap over shared view indices, B = 2000, seed 1337.

| set | gain | CI 95 % |
|---|---:|---|
| all | 0.778 % | [0.714, 0.843] % |

Phase B: does not run (needs a pooled CI lower bound >= 1.0 %).

## Per configuration

| configuration | gain vs best constant | CI 95 % | CI verdict | phi mean | phi P10 |
|---|---:|---|---|---:|---:|
| target_ref | 0.729 % | [0.646, 0.816] % | nothing | 1.000000 | 1.000000 |
| target_d0.25_b0 | 0.680 % | [0.603, 0.757] % | nothing | n/a | n/a |
| target_d0.25_b45 | 0.660 % | [0.579, 0.738] % | nothing | n/a | n/a |
| target_d0.25_b90 | 0.716 % | [0.638, 0.795] % | nothing | n/a | n/a |
| target_d0.25_b135 | 0.665 % | [0.589, 0.746] % | nothing | n/a | n/a |
| target_d0.25_b180 | 0.644 % | [0.568, 0.725] % | nothing | n/a | n/a |
| target_d0.25_b225 | 0.674 % | [0.599, 0.757] % | nothing | n/a | n/a |
| target_d0.25_b270 | 0.721 % | [0.639, 0.807] % | nothing | n/a | n/a |
| target_d0.25_b315 | 0.692 % | [0.610, 0.780] % | nothing | n/a | n/a |
| target_d0.5_b0 | 0.653 % | [0.573, 0.732] % | nothing | n/a | n/a |
| target_d0.5_b45 | 0.679 % | [0.595, 0.765] % | nothing | n/a | n/a |
| target_d0.5_b90 | 0.744 % | [0.658, 0.838] % | nothing | n/a | n/a |
| target_d0.5_b135 | 0.629 % | [0.558, 0.709] % | nothing | n/a | n/a |
| target_d0.5_b180 | 0.678 % | [0.603, 0.759] % | nothing | n/a | n/a |
| target_d0.5_b225 | 0.719 % | [0.639, 0.801] % | nothing | n/a | n/a |
| target_d0.5_b270 | 0.675 % | [0.591, 0.763] % | nothing | n/a | n/a |
| target_d0.5_b315 | 0.702 % | [0.622, 0.786] % | nothing | n/a | n/a |
| target_d1_b0 | 1.206 % | [1.073, 1.343] % | LEARNABLE | n/a | n/a |
| target_d1_b45 | 0.979 % | [0.863, 1.101] % | nothing | n/a | n/a |
| target_d1_b90 | 1.455 % | [1.278, 1.614] % | LEARNABLE | n/a | n/a |
| target_d1_b135 | 0.993 % | [0.879, 1.113] % | nothing | n/a | n/a |
| target_d1_b180 | 1.351 % | [1.220, 1.487] % | LEARNABLE | n/a | n/a |
| target_d1_b225 | 0.863 % | [0.760, 0.968] % | nothing | n/a | n/a |
| target_d1_b270 | 1.400 % | [1.252, 1.550] % | LEARNABLE | n/a | n/a |
| target_d1_b315 | 0.786 % | [0.693, 0.885] % | nothing | n/a | n/a |

## What is proven / not proven

- Proven at this scope: the numbers above, on the datasets listed below.
- Not proven: any other mesh, shell, split family or ray grid; any model result (no model was trained).
- The tool's exit 5 and its NOTHING TO LEARN headline describe only the first dataset listed, the 45 degree reference, not the sweep.

Regret matrix: `TARGET_sweep_audit_regret.csv`. Audit: `TARGET_sweep_audit.md`.

## Commands

```
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds --views 250 --rays 64 --seed 1337
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b0.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 0
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b45.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 45
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b90.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 90
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b135.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 135
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b180.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 180
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b225.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 225
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b270.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 270
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b315.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.25 --target-bearing-deg 315
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b0.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 0
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b45.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 45
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b90.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 90
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b135.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 135
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b180.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 180
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b225.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 225
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b270.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 270
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b315.nospds --views 250 --rays 64 --seed 1337 --target-offset 0.5 --target-bearing-deg 315
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b0.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 0
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b45.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 45
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b90.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 90
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b135.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 135
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b180.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 180
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b225.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 225
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b270.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 270
build/bin/nosp_datagen --out .ignore\benchmark_results\camera_dim_sweeps\target_d1_b315.nospds --views 250 --rays 64 --seed 1337 --target-offset 1 --target-bearing-deg 315
build/bin/nosp_headroom_audit --datasets .ignore\benchmark_results\camera_dim_sweeps\target_ref.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b0.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b45.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b90.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b135.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b180.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b225.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b270.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.25_b315.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b0.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b45.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b90.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b135.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b180.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b225.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b270.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d0.5_b315.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b0.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b45.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b90.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b135.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b180.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b225.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b270.nospds,.ignore\benchmark_results\camera_dim_sweeps\target_d1_b315.nospds --group-by file --ci --transfer-regret --framing --out .ignore\benchmark_results\camera_dim_sweeps\TARGET_sweep_audit
```

## Dataset SHA-256

| dataset | SHA-256 |
|---|---|
| target_ref | `486a5b77c4f52d938487aa8f43a0b52ed059754219ec5c6936174c9491dbf973` |
| target_d0.25_b0 | `a8fa6d9b648bb558b8be4001ef39feae2151467ac9bb03f50191eabdd32dc278` |
| target_d0.25_b45 | `39d668ea2d03d10b8ce43ea735e439628665efa3711562b3d45afe3489a70b15` |
| target_d0.25_b90 | `5b6fb4b57bf02bbbdba49696de82b266c03fd62cf4facccd20e4cabbffd42c92` |
| target_d0.25_b135 | `c8842bf54da2f1eb43f4e472bfb7c208cf05ffef4fc8f71d0d03807c7ad8ecf0` |
| target_d0.25_b180 | `17f40224d8731f0f6bd1e324d192bce2448ecf28fa0b161d646907d66669c959` |
| target_d0.25_b225 | `48ef53bbe758de7d11fe2965123675f41d46673e8b4e1ef31039cf822acd651b` |
| target_d0.25_b270 | `f91848a3ccc097bc171b13158fcee9048a5c678b2ccb92d3e1e609fe8afbda7f` |
| target_d0.25_b315 | `89986bd21354c26b419ab9ea3ffe7ba7a6e917a32dc781c3a61410b9eaa91b89` |
| target_d0.5_b0 | `6f3fc5b910652513c5082ff64ab2a8b98993e19906b2086a77270960cff170ad` |
| target_d0.5_b45 | `4626b18275ef41bc6dd888e4b1d6820b72e1e4ccfbc51542a0a8d98505c04b5f` |
| target_d0.5_b90 | `b07a55c0788c628ccdb3ec6469707129d8cbfb36b5f17b4a128c2b9c051df552` |
| target_d0.5_b135 | `1e6bbc2701b77cae37b729ddd07b90f40a1fd4904e073553aa729c6398fc8f51` |
| target_d0.5_b180 | `d336cbb159ab627205a379951258ff9b1eae499544ad2ec0dcd6ad9d63dbe17c` |
| target_d0.5_b225 | `39d4e59090c22d6606dbd4abc6e3e4a8cb387f004a671353a5557f2c6b8e0597` |
| target_d0.5_b270 | `da1360ff5d4511b4a2cefcec535476131b23bd0e7d138719a08964fbadeb7abb` |
| target_d0.5_b315 | `868d2e3241e89655cb7ae95b2c98ce82e11830b8ea41e805b111bff4e8014e37` |
| target_d1_b0 | `91f7b46dd82d7e7b54cc2eb03371055cf24958e8ab40288a4cfe0b6ea57e6b5d` |
| target_d1_b45 | `178686fdf9ab5ce0869f831c5c5715fc583fb23cf7020376b912b24291fd98f8` |
| target_d1_b90 | `ec90763e1a275b4487280397fa22f414f57312ec188c1892818156d63e835ca2` |
| target_d1_b135 | `8f7e6eec953241b5da9738e6dfc79c2cce8d26cc1abaf4945a195dbb61c0f5db` |
| target_d1_b180 | `aca9dda469da760402c25368500f5bcdda76689138b12b3973362023d11cd881` |
| target_d1_b225 | `f1b0fc4302779079d487beedd6dad64fa77eb204c1ffa88b24cc97a4fca8a2b2` |
| target_d1_b270 | `f228184307e31b57f0030759b48df99a2c41a307915340f25327723b676addf7` |
| target_d1_b315 | `17cbe6566a1a88178a2aa4d80bdadc3e27239daace229174616e13b62e4cad0d` |
