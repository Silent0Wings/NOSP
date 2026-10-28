# 31_knn_cross_mesh_transfer

**Status: NOT RUN YET. Code built, flow not executed.** (owner 2026-10-16: shared machine; the run is tracked as a high-priority todo.)

**Idea:** Borrow labelled poses from geometrically similar meshes. A two-level kNN (family variant E, cross-mesh transfer) first picks the nearest training meshes by a 24D descriptor, then the nearest labelled poses inside them. The winning plane bin is borrowed in AABB-normalised coordinates (axis, t) and re-measured on the held-out mesh. No neural training.

- **Backlog entry:** `knn-cross-mesh-transfer` in `.ignore/todo/todo.md` (§ kNN family).
- **Plan:** `.ignore/implementation/plan_knn_cross_mesh_transfer.md`
- **Comparison baseline:** idea 17 (`playground/17_cross_mesh_generalization/`), FAIL, exit 4: mean eta = -13.76, pooled eta = -4.08, cost ratio = 1.19, regression rate 81.8 %. Cited from its `reports/verdict.json`, never rerun.
- **Rules:** `playground/PLAYGROUND_RULES.md` (rule 9 from day one: every number is measured by `nosp_knn_cross_mesh.exe` or the datasets).

## Owner decisions

| # | Decision |
|---|---|
| D1 | kNN is used for transfer: two-level kNN. First the nearest training meshes by descriptor, then the nearest poses inside those meshes. The winning plane bin is borrowed in AABB-normalised coordinates (axis, t in [0,1]) and re-measured on the target mesh. |
| D2 | Comparability with idea 17: same 5-mesh LOMO protocol, same datasets and same thresholds (eta 0.20, cost ratio 1.05). **Not the same gate.** Idea 17 decides one run-level row (mean LOMO mean eta >= 0.20). Idea 31 decides per held-out mesh: pooled eta >= 0.20 AND cost ratio <= 1.05 on every fold (plan Stage 0 Item 1, the frozen gate). The numbers read against idea 17's FAIL (mean eta -13.76, cost ratio 1.19); the verdicts do not. |
| D3 | A few-shot arm (m measured views of the held-out mesh added to the index, m in {8, 16, 32}) is reported next to zero-shot. |
| D4 | Independent backlog entry and playground idea 31. |
| D5 | (2026-10-11, confirmed) Keep idea 17's strict gate even though a FAIL is the likely outcome with 5 meshes: comparability matters more than a pass. |

## Gate (declared before any result, rule 4)

> Zero-shot kNN transfer: pooled eta >= 0.20 and cost ratio <= 1.05 for every held-out mesh of the 5 LOMO folds

Declared in `scripts/run_flow.py` as the free-text `gate=` and as `GateSpec(quantifier="every", unit="held-out mesh", criteria=(eta_pooled >= 0.20, cost_ratio <= 1.05), quantifier_phrase="for every held-out mesh of the 5 LOMO folds", min_units=5, model_scored=True)`. The baseline is the training-majority constant bin, and SAH (eta = 0). Few-shot arms and the dragon sanity group are reported, not gated.

Settings are in `configs/gate.yaml`. The thresholds are copied from idea 17 for comparability, but the decision is per fold (see D2), not the single run-level row idea 17 used.

**Rejected bins.** The tool votes a plane bin from the pool, then measures its cost on the held-out mesh. If that measured cost is non-finite (a rejected bin), the fold falls back to the SAH cost, so that view has eta = 0, and the event is counted in `rejected_fallbacks`. Idea 17 would have propagated the inf into its averages. A high `rejected_fallbacks` count therefore lowers eta toward 0 and is visible in report section 2b.

**Prior expectation:** a FAIL is likely. Five meshes is a tiny set for choosing a nearest mesh, and the same LOMO protocol gave idea 17 a mean eta of -13.76. The measured eta distribution, and how it compares with idea 17, is the result either way.

## How to run

```
playground\31_knn_cross_mesh_transfer\run_all.bat            full (80 views, 32 rays)  -> exit 0 PASS / 4 FAIL / 3 INCOMPLETE / 1 ERROR / 2 env
playground\31_knn_cross_mesh_transfer\run_all.bat --quick    smoke run (20 views, 16 rays, few-shot m in {8,16}), never a verdict
```

Requires `build\bin\nosp_knn_cross_mesh.exe` (with `descriptor` and `transfer` subcommands), `build\bin\nosp_datagen.exe`, and the training venv. Missing tool: the flow stops with ERROR (never fakes a transfer). Outputs go to `playground\_output\31_knn_cross_mesh_transfer\{full,quick}\`.

Engine flags: `--from STAGE`, `--only STAGE`, `--force`, `--list`, `--describe-gate`. `--dataset` is not supported (the flow uses the LOMO meshes and the dragon group).

## Stages

| # | Stage | What it does |
|---|---|---|
| 1 | `assets` | Checks the tool exists and the 5 LOMO meshes plus `dragon_res1..4` exist. Records sha256 of each mesh and of the tool. |
| 2 | `datasets` | Reuses the idea-17 cache (`playground/_cache/datasets/{mesh}_v{views}_r{rays}_seed{seed}.nospds`) when its provenance is complete and its `mesh_sha256` matches. It never overwrites those files: otherwise it generates under `..._seed{seed}_idea31.nospds` with `nosp_datagen.exe`. Quick mode needs all five LOMO datasets at v20_r16, plus dragon res3 and res4. |
| 3 | `descriptors` | Runs `nosp_knn_cross_mesh descriptor` per LOMO mesh. Dims 0..7 must match `geometry_descriptors` within 1e-5 (any mismatch stops the flow with the numbers). Writes the 24D descriptors and the pairwise distance matrix (z-scored over the 5 LOMO meshes). |
| 4 | `lomo` | Five folds (target = held-out mesh, pool = the other four in canonical order). Each runs `nosp_knn_cross_mesh transfer`. Checks `id_audit.target_entries_in_zero_shot_index == 0`. Records one prediction provenance per fold. A leakage guard stops the fold if the target's dataset hash, or its name, appears in the pool. |
| 5 | `dragon_sanity` | Full: target dragon_res1, pool res2..4. Quick: target dragon_res3, pool res4, k_mesh 1. Reported only. |
| 6 | `gate` | Evaluates `GATE_SPEC` on the zero-shot rows (one per fold). Writes `reports/knn_lomo_summary.md` and decides. |

The report has five sections: (1) descriptor table and distance matrix, (2) per-fold tables in idea 17's column layout, zero-shot first, then each arm (few-shot 8/16/32 with their zero-shot same-view pair, self, constant), (3) which meshes each fold borrowed from, (4) comparison with idea 17 (read from its verdict; absent means "not available"), (5) dragon sanity.

Quick runs write their report under the stage folder, not `reports/`, so the tracked full-mode report is never overwritten (rule 5).

## Results

**Full run 2026-10-28** (MSVC `build/bin`, `run_all.bat`, 80 views × rays 32, seed 1337, k_mesh 2, k 5; evidence copied to `.ignore/benchmark_results/knn_cross_mesh_transfer/`). **Verdict: FAIL (exit 4), 0 / 5 held-out meshes pass.**

| Held-out mesh | Zero-shot pooled η | Cost ratio (C_pred / C_opt) |
|---|---:|---:|
| bunny | -1.945 | 1.039 |
| elongated_diagonal | -160.801 | 3.714 |
| high_depth_complexity | -14.445 | 1.805 |
| curved_torus | -2.807 | 1.055 |
| ellipsoid_cluster | -0.707 | see report |

- Mean over folds: mean η -40.13, pooled η -36.14, cost ratio 1.736, worse than idea 17's ResMLP (mean η -13.76, pooled -4.08, cost ratio 1.192).
- Descriptor parity (dims 0..7 vs `geometry_descriptors`, abs 1e-5): passed. Id audit: 0 target entries in every zero-shot index.
- Dragon tessellation sanity (not gated): zero-shot pooled η 0.248, cost ratio 1.017, so the transfer path itself works on near-duplicate shapes.
- `check_integrity.bat 31`: launcher / verdict-matches-gate / verdict-is-legitimate OK; `verdict-is-not-trivial` REVIEW (80 views < 256), as expected.

Conclusion: kNN lookup does not transfer across distinct shapes with this 24D descriptor; few-shot arms are in the report.

Expected integrity output: `verdict-is-not-trivial` will report REVIEW, not BROKEN, because the run uses 80 views, below the GateSpec default `min_views_full` of 256. The baseline is declared, so no other REVIEW is expected.
