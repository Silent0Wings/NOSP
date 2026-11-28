# Secondary benefits: wins outside the optimized goal

Several ideas missed the metric they were built to optimize but measurably improved a different one. This note collects those cases so they are not lost behind a FAIL verdict. Each row cites where the numbers come from. Nothing here changes a gate or a verdict (PLAYGROUND_RULES rule 4); it records what else each idea is good for.

Related: `session_2026-10-16_findings.md` §6.33–6.34, §6.40–6.41, §6.54, §6.59–6.60.

## Summary

| Idea | Target metric (result) | Secondary benefit (measured) | Strength |
|---|---|---|---|
| View-aligned depth plane | ≥ 15 % fewer box tests on high-depth views (unmet: −1.48 % to −3.57 %) | Long-range views: beats SAH on 39 % of views ≥ 9 bunny radii away; smaller near cell (18.6 % vs 33.5 %) | Weak, and the real use case is unmeasured |
| Model 1, c_best cost scale | Readable stage-2 loss (met) | Label fidelity vs the raw scale: axis accuracy 83.8 % vs 80.1 %, offset MAE 0.083 vs 0.111 | Solid, 3 seeds |
| Model 1, raw cost scale | (rejected) | Lower cost regret: E[C]/C_best 1.0095 vs 1.0137 | Solid, but it trades away label fidelity |
| Model 1, fewer Fourier bands | Interleaved gate on every seed (missed on 1 seed) | Extrapolation: cap_holdout η 0.715 (3 bands) vs 0.604 (4) vs 0.514 (6) | Moderate; per-seed spread is as large as the effect |
| Model 1 on the high-depth mesh | Axis-accuracy gate | Cost: every model beats the best constant cell (cost ratio ~0.953 vs 1.000, pooled η 0.85–0.90) | Solid |
| Model 1 cap holdout | Extrapolation gate (3/32 seeds fail) | Beats the constant that is actually deployable (η 0.22–0.89 vs −0.41) | Solid against that baseline |
| Model 1 tuning sweep | Gate: axis accuracy > 0.90 and MAE < 0.05 (0/3 seeds for every config) | `expected_cost` with 1 Fourier band: lowest cost of any run (E[C]/C_best 1.0068 vs ~1.014 for `hard_ce`) and lowest MAE (0.073); the model picks one of the near-tied best axes 97-99.8 % of the time | Single seed for the cost figure |
| INT8 Model 2 | Faster inference (it is slower, 0.30–0.73×) | Smaller artifacts: 2.0× (dynamic), 1.17× (static) | Solid, but nothing loads INT8 today |
| MSVC port | Zero `/W4` warnings (met) | Found real portability bugs, see below | Solid |
| First Debug pass | Exercise assert-only code (met) | Found 2 latent defects | Solid |
| Per-view structure selection (grid DDA oracle test) | Counted uniform-grid entrant with 100% brute-force parity | ⭐ SIDE BENEFIT: found a latent bug in the SHARED slab test `detail::SlabTestInv` (`TraversalKernel.cpp`): a ray direction component of `-0.0f` was ordered as positive while its reciprocal is `-inf`, so such rays missed every box they did not straddle on that axis (189/2958 bunny hits lost in one view). Fixed by ordering on `invDir`'s sign (bit-identical for every non-zero component); regression test `TestSignedZeroDirection` in `test_traversal_kernel.cpp`. `MeshChunkLayout.cpp:76-87` has its own copy of the same slab code and is NOT fixed (other idea's file) | Solid (CTests) |
| kNN active labelling (idea 30) audit | `--ids` labelling tool + flow (implemented, not run) | Found that `nosp_datagen --seed` never changes the poses (`BatchDataCollector.cpp:192-204`: `OrbitParamsFor` ignores `config.seed`; provenance-only), so per-seed datasets with the same views/shells are byte-identical pseudo-replicates. Idea 30 now uses disjoint subsets of one master pool (owner D6, 2026-10-16) | Solid (code read); other ideas counting datagen seeds as replicates not yet re-checked |
| Path segment swap scheduler (idea 26) | Model 5 swap-event network (implemented, NOT RUN) | First on-disk format for `FlatBVH` (`FlatBvhSerialize.hpp`: NOSPFBV + CRC32, allocation-free deserialize into a reserved slot, 52 checks) — any tool that caches or ships built trees can reuse it; `PathWeightedBuilder` (section M) exists now, alpha = 0 bit-identical to BuildDefaultSAH; the audit also showed a frame-level realized cost lets a late policy beat the planning oracle (fixed by segment-granular realization) | Code-level only, nothing measured |
| Ablation honesty fix (`ablations-fabricated-metrics`, 2026-10-28) | Remove fabricated ablation metrics; route ablations through the real Model 1 pipeline (code done, NOT RUN) | ⭐ SIDE BENEFIT: `nosp_train/eval.py:2` imported `run_ablation_matrix`, which did not exist in `ablations.py`, so `import nosp_train.eval` was broken; the rewritten `ablations.py` exports it (verified by the fable 5.1 conformity audit) | Code-level only (import resolves; nothing run) |
| Shared frustum extractor migration (`shared-frustum-extractor`, 2026-10-28) | One camera→Frustum implementation for every backend (13 of 14 local copies migrated, plus 1 new call site; 253/253 CTests incl. byte-exact shot parity) | ⭐ SIDE BENEFIT: for a zero view direction (position == target) the local copies returned a reject-ALL plane set (zero / NaN normals from normalising a zero vector; for up parallel to forward they accepted the forward near/far slab instead), the opposite of the Frustum header's accept-all contract; every migrated call site now gets the documented all-zero accept-all frustum. No current call site was found to reach the degenerate case (orbit clamps), so this is a latent-bug fix | Code-level (no degenerate pose observed in practice) |
| Tracker mirror sync + AGENTS.md layout (batch 17, 2026-10-28) | Close stale todo.md mirrors; add `nosp::math` / `tests/` to AGENTS.md | ⭐ SIDE BENEFIT: (1) `.agents/AGENTS.md` told agents that flows write `reports/verdict.json` inside the idea folder, but `flow_common.write_verdict` writes `playground/_output/<idea>/<mode>/verdict.json`; corrected. (2) The sync cleared 11 grandfathered tick-consistency violations (`tests/lint/todo_tick_baseline.txt` shrank 63 → 52 rows). (3) Two ticked mirrors carried wrong text (`straddle-policy` still recommended NEAR after the owner chose centre side; `indexicon-adapter` still said deferred / untested); corrected. | Low |
| Datagen run config (`run-config-and-determinism`, batch 18, 2026-10-28) | `--config` / `--key=value` + byte-identical replay from `PATH.config.json` | ⭐ SIDE BENEFIT: `nosp_datagen --seed` has NO effect on the collected data: `DatasetGenConfig::seed` is only copied into the provenance (`BatchDataCollector.cpp:504`); a 6-view bunny dataset with seed 7 was byte-identical to seed 4242. The usage text calls it the "scene/orbit determinism seed". Recorded as backlog `datagen-seed-is-provenance-only`; no behaviour changed. | Low |
| Eigen-solver tests (`core-geometry-math` covariance-3x3, batch 22, 2026-10-28) | Direct tests for the shared SymmetricEigen3 | ⭐ SIDE BENEFIT: `src/neural/ViewParameterPredictor.cpp:44` still has a private copy of the 3x3 eigen solver that the 2026-10-15 pca-frame-dedupe missed; recorded as `view-predictor-eigen-duplicate`. | Low |
| Fresh-machine setup check (`setup-deps-fresh-machine`, batch 32, 2026-10-28) | Prove the pinned dependency fetch on a checkout without external/ | ⭐ SIDE BENEFIT: two setup bugs a fresh machine would hit: setup_dependencies.ps1 extracted a raylib-master.zip that no longer exists, and nothing created tools/training/.venv although CMake (E09 fixture) requires it and its error message pointed at setup_dependencies.ps1. Both fixed (FetchContent notice; opt-in -TrainingVenv). Also found: the bunny's download host was unreachable. | Medium |
| tinybvh revision check (`vendor-docs-reconcile`, batch 34, 2026-10-28) | Reconcile vendor docs | ⭐ SIDE BENEFIT: the local tinybvh is byte-identical to 53076ad6, 24 commits newer than the bfd3e819 pin the setup script fetches, so fresh machines get a different tinybvh than the one every recorded tinybvh number used. Owner decision recorded on the entry. Also fixed: dependencies.md listed Model 1's input as [1, 28] (it is 7 raw floats). | Medium |
| Batch 42 relink check (`partitioner-gradient` etc., 2026-10-28) | New runtime / training code without relinking any playground binary | ⭐ SIDE BENEFIT: `nosp_structsel` (recorded by idea 14's verdict) links `nosp_core`, so every new `nosp_core` source relinks it; `nosp_datagen` / `nosp_depthplane_datagen` list sources explicitly and did not relink. The full integrity re-measure also showed 20 ideas' verdicts already stale from earlier flow / `_shared` edits (list under `rerun-kept-verdicts`). | Measured (timestamps + sha256 + `integrity.py`) |

## Details

### View-aligned depth plane (`view-aligned-depth-slicing`)

**Target:** the view-aligned root plane gives ≥ 15 % fewer box tests than the median world-axis root on the top-quartile depth-complexity views. **Unmet** on every mesh measured:

| Mesh | Triangles | Box-test reduction vs median axis (top quartile) | Pose wins vs best world axis |
|---|---|---|---|
| Stanford Bunny | 4,968 | −1.48 % (n = 14) | 0 / 48 |
| Stanford Dragon res4 | 11,102 | −3.57 % (n = 13) | 0 / 48 |
| Stanford Dragon res3 | 47,794 | −3.07 % (n = 16) | 0 / 48 |

**Secondary observations:**

1. **Long range.** On `bunny_dataset_multidist.nospds` (6,000 views, 1.2–24 bunny radii), the share of views where the view-aligned plane beats unconstrained SAH depends on distance:

   | Camera distance (bunny radii) | Views | View plane beats SAH | Mean view-plane headroom | Mean best-axis headroom |
   |---|---|---|---|---|
   | 1.2 or less | 461 | 8.0 % | −3.85 % | +1.61 % |
   | 1.2–2 | 1,539 | 5.7 % | −4.05 % | +1.48 % |
   | 2–3 | 417 | 3.1 % | −4.81 % | +0.59 % |
   | 3–5 | 583 | 2.7 % | −4.16 % | +0.74 % |
   | 5–9 | 1,000 | 5.2 % | −3.11 % | +1.03 % |
   | 9 or more | 2,000 | **39.0 %** | **−0.41 %** | +1.32 % |

   Far away, the plane reaches near parity with SAH and wins on 39 % of views. It still loses to the best world axis (it wins on only 1.05 % of those views), so this is a "not harmful at range" result, not a reason to prefer it.

2. **Asymmetric near cell.** On the dragon (res4), the view-aligned winner puts 18.6 % of the triangles on its smaller side, against 33.5 % for the best world axis. A small near cell is what front-to-back traversal and early-Z want. **This is a hint, not a measurement.**

**What was never measured:** the reason this plane exists is near/far ordering for early-Z and occlusion culling. Box-test count does not measure that. `plan_occlusion_aware_near_far_split.md` defines the right metric: S_ff, the share of front-facing frustum-surviving triangles skipped, at a bounded coverage loss P. Running that benchmark is the test that can show a real win.

**Reproduce:** `python scripts/fetch_dragon.py`, then set `NOSP_EXTRA_CONTRAST_MESH=external/3d/dragon_res4.obj.txt`, `NOSP_EXTRA_CONTRAST_POSES=48` and run `build/tests/nosp_bunny_headroom_tests.exe` (see `external/3d/DRAGON.md`).

### Model 1 cost scale (`hybrid-curriculum-raw-cost-objective`)

**Target:** a stage-2 loss whose value is readable at every curriculum weight. Met by `cost_scale="c_best"` (E[C]/C_best).

Measured on `bunny_dataset_5000.nospds`, 8 epochs (warmup 5), seeds 42 / 1337 / 2024, at α = 1:

| Scale | Val loss | E[C]/C_best | Offset MAE | Axis accuracy |
|---|---|---|---|---|
| raw | 39,744 / 39,839 / 39,761 | 1.0096 / 1.0098 / 1.0090 | 0.087 / 0.149 / 0.098 | 82.9 / 75.5 / 82.0 % |
| c_best | 1.41 / 1.36 / 1.38 | 1.0133 / 1.0141 / 1.0138 | 0.084 / 0.082 / 0.084 | 82.4 / 84.6 / 84.4 % |

- **c_best's secondary win:** better and steadier labels (mean axis accuracy 83.8 % vs 80.1 %, mean MAE 0.083 vs 0.111, no bad seed).
- **Raw's secondary win:** about 0.4 percentage points lower cost regret. The raw term drowns out the supervised terms, so the model chases cost at the expense of labels. Worth remembering if cost regret ever becomes the deployment metric.

### Model 1 Fourier band count (playground ideas 18–20)

**Target:** pass the interleaved gate on every seed. Three bands lost one seed's interleaved pass (seed 2024: 0.8813 → 0.8240).

**Secondary win:** extrapolation to the held-out top cap improves as bands drop: cap_holdout mean η is 0.514 (6 bands), 0.604 (4) and 0.715 (3). The per-seed spread (0.49–0.80 within one setting) is as large as the effect, so more seeds are needed before relying on it (findings §6.33–6.34).

### Model 1 on the high-depth-complexity mesh (ideas 18–24)

**Target:** the axis-accuracy gate. **Secondary wins:**

- **Interleaved:** every model beats the best constant cell on cost (cost ratio about 0.953 vs 1.000; pooled η 0.85–0.90) (findings §6.41).
- **Cap holdout:** models score η 0.22–0.89, against −0.41 for the constant fitted on training views, which is the constant you could actually deploy. They learned that the optimum moves toward t = 0.94 for top-down views. No model beats the constant picked on the test labels (findings §6.40).

### INT8 Model 2 (`int8-model2-artifacts-stale`)

**Target (implied):** faster inference. INT8 is slower for this tiny graph (0.57–0.73× dynamic, 0.30× static). **Secondary win:** smaller files (2.00× dynamic, 1.17× static). The decoded labels did not match fp32 (28/32 and 18/32), and the artifacts were deleted (findings §6.54, §6.61).

### MSVC port and first Debug pass (`warning-levels-unenforced-and-msvc-unverified`, `debug-build-never-tested`)

**Targets:** zero MSVC `/W4` warnings, and running the assert-only code once. Both met. **Secondary wins:** each pass found real defects that the main build hid:

- A missing `<algorithm>` in `SymmetricEigen3.hpp`, and a missing `<cassert>` in `OptimalSliceEvaluator.cpp`.
- A coherence assert that fired wrongly on filtered ray subsets.
- An Indexicon `FixedVector` redefinition.
- Five tests and tools that broke on Python 3.9, or on newer CMake's test-name syntax.
- A `-Wrange-loop-construct` copy that g++ 16.1 had not flagged.

## Suggested follow-ups (not started)

1. **Run the occlusion benchmark** (`plan_occlusion_aware_near_far_split.md`, S_ff at bounded P) on the view-aligned plane. It is the one test that can turn the near-cell hint into a measured win.
2. **Add more seeds** to the band-count result before using fewer bands for extrapolation.
3. **Report cost regret beside axis accuracy** in Model 1 runs. `model1.evaluate` now reports `cost_ratio_sah` and `regret_vs_best_constant` for this purpose.

## 2026-11-03: the ablation study's dataset is not the canonical bunny

Found while running `dataset-size-curve`. `m1_dataset_5000.nospds` comes from the older built-in scene (orbit radius 7.33, axis winners 3777 / 692 / 531), not `assets` bunny at radius 0.386 (7183 / 8816 / 1). With today's code and seed 1337: 5k full C/C_SAH 0.99997; bunny at N = 4000 1.00640. So `.ignore/benchmark_results/ablation_study.md` does not describe the bunny, and its better-than-SAH reading does not carry over.

## 2026-11-04: `nosp_structsel --rays` under 16 misreports its ray count

Found while building idea 44. `src/tools/StructSelectMain.cpp` documents `--rays` clamped to [8,128], but `GenerateRayGrid` in `src/camera/ViewpointMetricProfiler.cpp` clamps M to at least 16, so `--rays 8` traces 256 rays and the sidecar header records the wrong count. A `--rays 8` run gives composites identical to `--rays 16`. Fixed 2026-11-04: `--rays` now clamps to [16,128], so the header records the count traced. Test: `tests/tools/test_structsel_rays_header.py`. The comments in ideas 14 and 44 that mention the old bound were left alone, because their `scripts/` are hashed.

## 2026-11-04: `nosp_structsel --no-nosp-oracle` keeps the selector's costs and is about 3.4 times faster

Found while building idea 45. On the 720-frame great circle at 64 x 64 rays and 16 threads, a run took 32.7 s with the `nosp-oracle` entrant and 9.5 s without it. Composites of `flatbvh-sah`, `uniform-grid`, `tinybvh` and `bvh-index`, and the winner of every view, were identical. That entrant is reported as Uncounted, so it can never win. Measured on that one path only. Ideas 40, 44 and 46 could use the flag; they are not changed, because that would re-run them.

## 2026-11-04: stray control characters in two more idea launchers

Found while fixing idea 40's comment. `playground/39_recursive_node_wise_adaptive_depth/run_all.bat` and `playground/52_frustum_cell_node_wise/run_all.bat` have the same shell-escape damage in line 7 (`build<BS>in`, plus a lost `\3` and a form feed). Comment only, so nothing misbehaves. Not fixed: outside the batch.

## 2026-11-04: `tools/bench/tests` had no CTest entry

Found while fixing `run_measured.py`. The new launch-failure and A/B report tests now run as CTest `bench_tools_pytest` (label `lint`). `test_preflight_p6.py` and `test_gradient_level_robustness.py` in the same folder are still not registered.
| Cache lookup comparison (`cache-interpolation-and-hysteresis`, batch B, 2026-11-04) | Nearest-cell versus blended lookup | ⭐ SIDE BENEFIT: a bake of 512 poses, the size of `PopulatedInferenceCache::kCapacity`, gave 0 % coverage of 500 held-out sphere poses in both modes on a 0.05R / 2.5 deg cell. Coverage needs tens of thousands of cells (49.6 % nearest at 32,345). This is a likely reading of idea 36's hit rate of 0, not a proof of it. |
| Instanced renderer check (`raylib-instanced-renderer`, batch B, 2026-11-04) | Prove 100k instances with a backend count | ⭐ SIDE BENEFIT: `nosp_instanced_renderer_demo --smoke` now fails if its culled list differs from `BruteForceIndex`, so every example smoke run also checks culling wiring. Only smoke runs pay for it; the interactive frame loop stays allocation-free. |
| Occlusion comparison (`view-aligned-occlusion-measurement`, batch B, 2026-11-04) | S_ff and P against the best world axis | ⭐ SIDE BENEFIT: the new tool's view-aligned rows reproduce the recorded G1 audit independently (bunny 0.0396, dragon_res4 0.0340, feasible 2042 of 2048), a cross-check of `occ_split_audit.md` that did not exist before. |
| View-depth report restatement (`view-depth-report-md-restatement`, batch C, 2026-11-04) | Regenerate the report from the CSV | ⭐ SIDE BENEFIT: a conclusion changed, not only figures. The old report's one positive cell (+8.646 % composite cost, stacked plates) is gone on the current CSV: all 24 mean and median cells vs the best world axis are negative. CTest `view_depth_report_drift_lint` now fails when the report and the CSV differ. |
| Gizmo overlays (`frustum-wireframe-drawer`, batch C, 2026-11-04) | Frustum from the inverse view-projection | ⭐ SIDE BENEFIT: the demo drew the frustum of its own viewing camera, so it could only be seen from inside. It now draws a probe camera's frustum, visible from outside. |
| Recursive tuner (`hparam-tuning`, batch C, 2026-11-04) | Tune without touching the gate | ⭐ SIDE BENEFIT: the tuner's default arm is an independent reproduction of idea 09: 3 of 3 ONNX models byte-identical to the recorded run, and the same gate ratios. It also shows seed spread falling from std 0.01869 to 0.00228 with 120 epochs. |
| Timing tool smoke (`wall-clock-correlation`, code batch, 2026-11-05) | Build the proxy vs wall-clock tool | ⭐ SIDE BENEFIT: a 25-pair, 3-repeat smoke on bunny_dataset_5000 gave Pearson 0.978 and a pooled fitted Ci/Ct of 7.2, by family 2.1 to 14.5, against the labels' 1.2. NOT a result: the tool itself marks it NOT REPORTABLE. It is a reason to run `cost-basis-audit-run` soon, since `verdict-sensitivity` turns on that ratio. |
| Idea diagrams regenerated (`doc/repport/diagrams/`, all 58, 2026-11-06) | One PlantUML diagram per idea from today's code and verdict.json | ⭐ SIDE BENEFIT: reading every idea against its verdict found stale docs. (1) The old idea 15 diagram said PASS 5/5; the current verdict is FAIL (4 of 5 criteria, off-trajectory probe fails). (2) README status lines say "not run" / "no full run" for ideas 15, 16, 28, 29, 30, 33, 44, 49 and 56, which all have full verdicts. (3) Ideas 01 and 02 READMEs give a 6000-view dataset; the code sets 1000. (4) Idea 28's README says it shares cache tags with idea 29, but their seeds differ (1337/7331/9101 vs 1337/2027/4242). (5) Idea 17's README and summary header still mention cost ratio <= 1.05; the declared gate is mean LOMO eta >= 0.20 only. (6) Idea 33's README and flow disagree on the full-run view count. Not fixed: README edits belong to each idea; reported to the owner. |
| Passing-ideas review (`passing-ideas-review`, 2026-11-07) | Re-check the 7 PASS ideas | ⭐ SIDE BENEFIT: (1) two latent shared bugs fixed with tests, though neither had fired yet: the nosp-oracle entrant row was Ok whatever its view statuses (`src/tools/StructSelectMain.cpp`), and `summarize` could pick nosp-oracle as global best (`tools/training/nosp_struct_schema.py`). (2) The rjr_scorer tool (idea 62) gives any later idea a way to count a fixed tree on fresh ray grids. (3) Idea 55's own consistency check caught a stale timer binary that predated an engine fix, which shows the check works. Source: `.ignore/review/passing_ideas_2026-11-07.md`. | Solid (each has a test or a recorded run) |
| Recording idea 117 (`proximity-query-radius`, 2026-11-15) | Commit the run's outputs | ⭐ SIDE BENEFIT: git warned it would convert line endings in a binary .f32 table: core.autocrlf is true and .gitattributes had no binary rule, so a fresh checkout could turn 0x0A bytes inside committed float tables, masks, arrays and models into 0x0D 0x0A and corrupt them. Added binary rules for *.f32, *.f64, *.bin, *.npy, *.npz, *.onnx, *.pt, *.mask, *.nospds, *.nospvis. Stored blobs are unchanged (checked on one table: same sha256 in the working copy and the commit). |
| Rework of idea 131 (`rework-131-127-fast`, Opus worker, 2026-11-16) | Cheap per-frame Locate, idea 136 networks | ⭐ SIDE BENEFIT: idea 131 decoded the tree answer as "kept AND not removable", so its fidelity check compared only groups that can never be removed. Fixed to idea 100's drawn mask, "kept OR not removable", in Python and C++; the self-check checks the tree decode. Also measured: the new Locate is 94 ns vs 197 ns per pose (131) and the reuse test 8.4 vs 37 ns per frame (127). | Solid (self-check and tests) |
| Idea 140 written (`new-140-tiled-lights-counted`, Opus worker, 2026-11-16) | Rework idea 106 with inference counted | ⭐ SIDE BENEFIT: idea 106's full verdict.json has `provenance.predictions == []` although its GateSpec is `model_scored=True`; `playground/_shared/integrity.py` (about lines 388-392) marks that combination BROKEN under verdict-is-legitimate. Not fixed here (106 is recorded); idea 140 records prediction provenance per model file. Owner to decide whether 106's integrity status needs a re-check. | Reported, unchecked |
| Thermal guard (`thermal-pause-resume`, Opus worker, 2026-11-16) | Pause when hot, read throttle reasons | ⭐ SIDE BENEFIT: `tools/bench/preflight.py`'s NV_SLOWDOWN table seems to mislabel the NVML throttle bits (worker's reading, from memory of NVML: 0x20 SW thermal, 0x40 HW thermal, 0x80 HW power brake, 0x100 display clock; preflight calls 0x40 SW thermal, 0x80 HW thermal, 0x100 HW power brake, and treats 0x20 as sync boost), so a real SW thermal slowdown may never be flagged. Not fixed; the new `_shared/thermal.py` uses NVML's values. Check against the NVML header before changing preflight. | Reported, unchecked |
| Idea 219 full run (`idea-215-large-scene`, 2026-11-28) | Constant depth cutoff on four real splat scenes | ⭐ SIDE BENEFIT: the reported guard arm stop_t03 (no depth cut; a pixel stops blending when 97 % opaque) is 25.8 / 31.9 / 30.2 / 28.4 % faster than the full sort on bonsai, truck, garden, stump, with every one of 96 judged views per scene at 36.98 dB or more and no part lost. Not gated here; a candidate for its own timed idea. | Done: idea 220, PASS 4 of 4, graduated (decision 364) |
| Idea 218 full run (`idea-204-sine-timed`, 2026-11-28) | Sine field timed against winner 183's atlas | ⭐ SIDE BENEFIT: the 2 x 32 sine file is 5448 bytes against the atlas's 1879140 (345 times smaller) while the frame time is faster or equal on 4 of 5 statues (sine / field 0.9624 to 1.0096, worst seed) and the wrong-pixel match holds; it skips 2.4 to 3.5 points fewer triangles on 4 statues. Not gated on size here; a candidate for a variant gated faster or equal with the smaller file as the added benefit. | Done: idea 222, PASS 4 of 5, graduated (decision 368) |
| Idea 216 full run (`idea-197-shadow-timed`, 2026-11-28) | Shadow rays with the learned surface, timed | ⭐ SIDE BENEFIT: the reported arm surface_static (the surface scored once for a light, no scoring pass per frame) is 9.2 to 19.7 % faster than plain any-hit shadow rays on all five statues, every upper end below 1 (0.8769 to 0.9348), with the same wrong-shadow share as the gated arm. Not gated here; a candidate for a variant that rescores only when a light moves (the cache of winner 183). | Closed: owner's pick, decision 362, no variant |
