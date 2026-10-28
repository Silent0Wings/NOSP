# Run queue: backlog entries that need running (no human review)

Created 2026-10-28 by session c226c6d8 on owner request: collect every open todo whose remaining work is running (collect, train, measure, reproduce, validate) and that needs no human review, order them, and execute them one at a time.

Rules for the executor:
- Run tasks strictly in order, one at a time; never two heavy jobs at once.
- Before starting a task, prefix its backlog entry with `[currently being worked on , avoid edits ]`; after it, record the evidence (command, exit code, key numbers, output path) under the backlog entry and here.
- A failed sub-task stops that task (mark `[!]` with the reason) and the queue moves on to the next task.
- Never commit or push. Never tick an owner-gated item.
- Builds needed by a task go in `build-variants/queue/` when `build/` is locked by another session.

Status markers: `[ ]` queued · `[~]` running · `[x]` done · `[!]` failed / stopped · `[-]` skipped (reason given)

Environment at creation: training venv `tools/training/.venv` has torch 2.8.0+cpu; `build/bin` has 36 binaries incl. `nosp_datagen`, `nosp_structsel`, `nosp_knn_*`, `nosp_svm_surface`, `nosp_pred_eval`.

## Queue

```
[
 T1  validate-tracker-baseline        [run validate-tracker.mjs, run --json, rerun for stability, record baseline],
 T2  utf8-test-two-torch              [pytest console_utf8 on torch 2.8 venv, record; torch 2.14 leg -> skipped (not installed)],
 T3  p6-bench-tests                   [pytest tools/bench/tests/test_preflight_p6.py, preflight.py --self-test],
 T4  ablations-unit-tests             [pytest tools/training/tests/test_ablations.py, run_ablations.py --plan],
 T5  view-depth-bunny-figure-stale    [build + run ctest bunny_view_depth_headroom, compare with -4.13 % / -1.48 %, record cause],
 T6  flaky-tests-reproduce            [neural_index_demo_bench_shot_parity x10 solo + under -j8, candidate_sweep_model x10 with --output-on-failure, model_hot_reload x10 solo + under load, classify each],
 T7  e09-bound-run-regenerate         [make_bound_run_fixture --no-datagen --epochs 24, held-out accuracy vs recorded 473/500, record],
 T8  e09-heldout-vs-val-accuracy      [recompute val vs interleaved-test axis accuracy from the M2 run, explain 0.948 vs 0.824],
 T9  e09-fixture-does-not-learn       [fixture dataset at rays 16 vs 64, train 12 / 20 epochs, held-out accuracy per setting, record cause],
 T10 view-depth-mode-label-skew       [headroom distribution of viewDepthHeadroomPct on current datasets, VIEW_DEPTH branch rate, record],
 T11 model1-offset-head-low-bias      [re-measure split_offset bias on a fixed-builder dataset, close or confirm the premise],
 T12 fourier-band-count-more-seeds    [model1_tune 3/4/6 bands x >= 8 seeds, cap_holdout eta mean +- CI, record],
 T13 idea06-metric-drift-across-runs  [rerun idea 06 twice on the same binary, compare mean eta, attribute to nondeterminism vs toolchain],
 T14 measure-view-depth-traversal-headroom [run bunny traversal headroom criterion, check >= 15 % reduction, record],
 T15 oracle-parity-trajectory-families [oracle parity on equatorial / helical / polar trajectories x 1,024 poses, record],
 T16 view-aligned-occlusion-measurement [S_ff at bounded coverage loss P on bunny + dragon per plan_occlusion_aware_near_far_split, record],
 T17 idea19-planar-oracle-below-floor [idea 19 Stage 0 Item 2 B-sensitivity smoke, G1 audit, confirm or refute S_ff 2.1 % / 3.2 %],
 T18 svm-g1c-complexity-smoke         [sigma_x x D complexity smoke on seed 9101 only (full run is owner-gated)],
 T19 load-sampler-measure             [--sample-interval 5 vs 600, --sampler powershell vs ctypes, quiet + loaded, record cost],
 T20 p6-loaded-run-check              [one measured run on the loaded RTX 3080, read pre-run and after-run P6 rows, record whether after-run is ever P0/P2],
 T21 measured-wrappers-live-validation [run_benchmarks.ps1 via run_measured.py end to end, playground\run_measured.bat with a real idea],
 T22 unordered-query-latency-measurement [build pre-change tree in build-variants/emit-before, median-of-runs per backend before/after, AC power],
 T23 nvidia-drawmesh-cpu-overhead     [CPU Draw Submit on RTX 3080 vs Radeon at caps 500..2000, isolate per-call cost, record],
 T24 frame-plateau-diagnosis          [per-pass GPU sum, glFinish per CPU phase, --swap-interval 1, exclusive fullscreen, frame-time histogram; record],
 T25 cross-gpu-transfer-benchmark     [run_cross_gpu.ps1 on the discrete GPU (30 s warm-up, 5 passes), compare rankings with Intel],
 T26 run-playground-14                [pytest idea-14 tests, run_all.bat --quick, full run, verify >= 7/10 entrants Ok + 100 % parity, record verdict],
 T27 ablation-matrix-run              [run_ablations.py --seeds 1337,2024,7 (11 runs x 3 seeds), write ablation_study.md, record],
 T28 knn-xm-run-and-validate          [free-disk check, build nosp_knn_cross_mesh + tests, ctest mesh_descriptor, run_all.bat --quick, full run_all.bat, validate, record verdict],
 T29 splat-idea33-quick               [playground\33 run_all.bat --quick only (full run needs owner approval)]
]
```

Order: cheap verification first, then analysis and training, then GPU / timing benchmarks (quiet machine, AC power), then long playground collections.

## Excluded: need human review or decision (not queued)

| Entry | Why excluded |
|---|---|
| V-E11, V-E12, V-L01..V-L17 | visual confirmation by the owner |
| `knn-proto-run-and-validate`, `knn-ws-run-and-validate`, `knn-cg-run-and-validate`, `knn-al-run-and-validate` | step 1 is an owner gate freeze (rule 4) |
| `svm-idea27-full-run` | owner said "keep waiting"; needs gate freeze |
| `path-segment-swap-scheduler-run` | "ask the owner first" |
| `splat-idea33-full-run` (`--full`) | needs user approval and owner threshold confirmation |
| `svm-g1c-complexity-smoke-then-full` (full part) | owner decides the gate first |
| `svm-envelope-margin-tightening` | needs the trained field from idea 27 |
| `ci-first-push` | needs a git push (owner only) |
| `setup-deps-fresh-machine` | needs a second machine without `external/` |
| `utf8-test-two-torch` torch 2.14 leg | torch 2.14 not installed (environment, not review) |
| `model1-single-distance-out-of-range`, `headroom-cost-basis-audit` | next step is a design decision / code, not a run |

## Execution log

| Task | Status | Started | Result / evidence |
|---|---|---|---|
| T1 validate-tracker-baseline | [x] | 2026-10-28 | `node .ignore/scripts/validate-tracker.mjs` exit 1 (text and `--json`); two `--json` runs identical (stable). Baseline: orphan-reference FAIL, 5 dead links, all pre-existing (todo.md:29 `hardware_run.md`, :92/:94/:1819 `VENDOR.md`, :2432 `UNBOUND_RUNS.md`), planned 34, placeholders 17, valid 1246; orphan-plan PASS (0 / 223); stats open 1138, closed 1510, withPlan 395. |
| T2 utf8-test-two-torch | [x] partial | 2026-10-28 | torch 2.8.0+cpu: `pytest tools/training/tests/test_train_model1_console_utf8.py` 5 passed (11 s), exit 0. torch 2.14 leg `[-]`: not installed. |
| T3 p6-bench-tests | [x] | 2026-10-28 | `pytest tools/bench/tests/test_preflight_p6.py` 19 passed; `preflight.py --self-test` PASSED (incl. idle SW power cap PASS, idle SW thermal WARN). |
| T4 ablations-unit-tests | [x] | 2026-10-28 | `pytest tools/training/tests/test_ablations.py` 7 passed; `run_ablations.py --plan` exit 0, 11 configs per seed listed, nothing trained. |
| T5 view-depth-bunny-figure-stale | [x] | 2026-10-28 | MSVC 14.44 (`build/`, `ctest -R ^bunny_view_depth_headroom$` Passed 21.9 s): top-quartile box tests depth vs median axis mean **-1.48 %**, VERDICT UNMET. MinGW g++ 14.2 (`build-variants/gcc`, rebuilt target, ran exe): mean **-1.481 %** (n=14). Both toolchains agree, so the -4.13 % record is stale because of later code (builder / guard) changes, not the toolchain. Bisecting the exact commit not done. |
| T6 flaky-tests-reproduce | [x] | 2026-10-28 | Full `cmake --build build` (MSVC, exit 0; only vendored tinybvh AVX pragma warnings). Solo ×10: `neural_index_demo_bench_shot_parity` 10/10, `neural_index_demo_bench_smoke` 10/10, `candidate_sweep_model` 10/10, **`model_hot_reload` 8/10**: in-place model.onnx rewrite race (Protobuf parse of a half-written file), not load. Full `ctest -LE perf -j8` (247 tests, 354 s): the 3 flaky tests passed. 4 other failures (new findings below). Evidence written under each backlog entry. |
| T7 e09-bound-run-regenerate | [x] | 2026-10-28 | `--no-datagen --epochs 24` exit 0, 18 s; held-out 474/500 = 0.948 vs recorded 473/500 (tie-aware 496/500). Sub-entry ticked. |
| T8 e09-heldout-vs-val-accuracy | [x] | 2026-10-28 | 412/500 came from an UNBOUND pairing (run dir + `.ignore/benchmark_results/m2_predictions_interleaved.csv` of another model; that CSV scores exactly 412/500). Bound run: val 0.938, test 0.948, consistent. Ticked. |
| T9 e09-fixture-does-not-learn | [x] measured | 2026-10-28 | rays 16 → tie-aware 71 %, rays 64 → 97 % (2000 views); 400 views: 0.45 → 0.575. Datagen +3 s at 400 views. Recommendation `--rays 64`; owner decides (entry left open). |
| T10 view-depth-mode-label-skew | [x] | 2026-10-28 | Already completed in `todo_models_ml.md` (2026-10-14); `mode_label_balance.py` reproduces VIEW 5/5000 and 26/6000 exactly; stale todo.md mirror ticked. |
| T11 model1-offset-head-low-bias | [x] | 2026-10-28 | Fresh fixed-builder 5000-view dataset: bias +0.0041 ± 0.0122 (not low); shifting t does not lower cost. Old pre-fix dataset: +0.0288 (high). Entry closed. |
| T12 fourier-band-count-more-seeds | [x] | 2026-10-28 | HDC dataset regenerated into `playground/_cache` (46 s). Idea 21 full (3 bands × 8 seeds): FAIL (exit 4, seed 1337). cap_holdout pooled η: 3 bands 0.693 ± 0.142, 4 bands 0.454 ± 0.246, 6 bands 0.475 ± 0.227 (8 seeds each). 3 > 4 significant (8/8 seeds); 3 > 6 not significant; 4 ≈ 6. Claim confirmed for 3 bands, monotone trend withdrawn. Ticked. |
| T13 idea06-metric-drift-across-runs | [x] | 2026-10-28 | Run 1 (fresh, 17 min) and run 2 (`--from train`) on MSVC: identical (interleaved -1.5248, cap_holdout -2.9726, every per-seed row). Equal to the 10-11 MSVC re-run; original -1.5866 / -2.8419 was MinGW. Toolchain, not nondeterminism. Ticked. (A plain re-run resumes every stage and proves nothing.) |
| T14 measure-view-depth-traversal-headroom | [x] measured | 2026-10-28 | Same measurement as T5: -1.48 % vs the ≥ 15 % target, UNMET. Evidence in `.agents/todo.md`; entry left open (target not met). |
| T15 oracle-parity-trajectory-families | [x] | 2026-10-28 | `ctest -R view_aligned_depth_slicing` Passed: equatorial / helical / polar 1024 poses × 19 candidates, parity 100 %. Ticked in `.agents/todo.md`. |
| T16 view-aligned-occlusion-measurement | [-] skipped | 2026-10-28 | Not a pure run: no existing tool scores S_ff / P for the view-aligned plane vs the best world axis (the `nosp_svm_surface audit` planar oracle is the exact max-S depth cut, not the view-aligned family). Needs code first; left open. |
| T17 idea19-planar-oracle-below-floor | [x] | 2026-10-28 | Seed 9001, 256 views: planar oracle S_ff bunny 3.0 / 4.1 / 5.1 / 7.0 %, dragon_res4 2.3 / 3.4 / 4.6 / 6.5 % at B = 0.1 / 0.25 / 0.5 / 1.0 %: far below the 15 % floor at every B. Confirmed; ticked. |
| T18 svm-g1c-complexity-smoke | [x] smoke | 2026-10-28 | Seed 9101, σ_x × D grid (20 cells × 2 meshes, ~60 s per fit). Bunny never reaches 10 pp (best 7.85 at σ 0.05 / D 256; 7.03 at frozen 0.15 / 256): not limited by the σ_x floor. dragon_res4 20.61 pp at frozen. Owner decision (both meshes required, freeze, full run) still open. |
| T19 load-sampler-measure | [x] | 2026-10-28 | 24 measured runs. PowerShell i=5 costs +0.7 s (~3 %) vs i=600 quiet; ctypes no measurable cost and ~1.5 s shorter overall. Under a 57 % synthetic load ctypes reads ~60 %, PowerShell ~64 %. Recommend ctypes default (not flipped). Sub-entry ticked. |
| T20 p6-loaded-run-check | [x] | 2026-10-28 | dgpu demo on RTX 3080 (10k instances, 3000 frames) under run_measured: after-run reading P0 62 °C 1860 MHz reasons 0x0, so the after-run row is judged; no in-run sampling needed. Idle 0x4 noise not seen today. Relative exe path under the wrapper exited 3 (absolute path fine). Sub-entry ticked. |
| T21 measured-wrappers-live-validation | [-] skipped | 2026-10-28 | Entry says "ask before running" (a live run overwrites tracked `benchmark_latest.json`): owner gate. |
| T22 unordered-query-latency-measurement | [-] needs code | 2026-10-28 | Pre-change commit `729d36d` has no `BM_BunnyLatency_Query`, and swapping the old `SpatialIndex.hpp` into HEAD breaks newer headers (TinyBVH, Indexicon exports). A before/after needs the latency benchmark ported to the old tree. Variant removed. |
| T23 nvidia-drawmesh-cpu-overhead | [x] | 2026-10-28 | NOT reproduced: CPU Draw Submit at 500 / 1000 / 2000 draws Radeon 0.26 / 0.51 / 0.91 ms, RTX 0.09 / 0.18 / 0.34 ms (NVIDIA now ~2.6× cheaper; 10-11 had 6.72 ms). Closed in both files. Side effect: `rtx3080-gpu-cost-unmeasurable` premise gone (CPU 0.34 ms vs GPU Bunnies 3.3 ms), evidence added; its A6 confirm needs `gpu_timer_a6.py --approved` (owner). Profiling not possible (no admin for ETW, Tracy is interactive). |
| T24 frame-plateau-diagnosis | [-] skipped | 2026-10-28 | Entry: the ~18 ms plateau does not occur on this AMD laptop; the diagnosis must run on the Intel 155U (other machine). |
| T26 run-playground-14 | [x] | 2026-10-28 | pytest 20 passed; quick PASS; full PASS (exit 0): 9/11 entrants Ok, global best uniform-grid, VDI 0.4962, per-view oracle gain 4.369 %. README Results written; follow-up `structure-class-model` opened. |
| T27 ablation-matrix-run | [x] | 2026-10-28 | 33 runs, 523 s; `ablation_study.md` regenerated with measured results + provenance. L=2 cheapest (E[C]/C_best 1.00223), L=6 most accurate (94.1 %); hard_ce worst cost (+1.7 % regret); < 2048 views −10 pp. Open check: hard_ce and multi_task give identical per-seed axis accuracy. Sub-entries and `ablations-fabricated-metrics` ticked. |
| T28 knn-xm-run-and-validate | [x] | 2026-10-28 | Full run FAIL (exit 4), 0/5 folds; zero-shot pooled η −0.7 … −160.8, mean η −40.1 vs idea 17's −13.8. Descriptor parity passed, id audit 0, integrity OK (REVIEW 80 < 256 as expected), dragon sanity η 0.248. README Results + `.ignore/benchmark_results/knn_cross_mesh_transfer/`. Sub-entry ticked. |
| T29 splat-idea33-quick | [x] | 2026-10-28 | Quick run: all 6 stages ran in 16 s, integrity OK, G1 PASS, ONNX parity 1.19e-7; G2/G3 FAIL expected in smoke. `--full` still needs owner approval. |

**Queue finished 2026-10-28.** Done: T1–T15, T17–T20, T23, T26–T29. Skipped / need code or owner: T16, T21, T22, T24, T25. Next: remaining open backlog entries (goal phase 2).
| T25 cross-gpu-transfer-benchmark | [-] needs code | 2026-10-28 | `scripts/run_cross_gpu.ps1` (metadata, 30 s warm-up, 5 passes, 1 % / 0.1 % low, CV) does not exist yet. |

### New findings from the run queue

- **T6 / `hardware_preflight_selftest` under -j8:** the existing PowerShell `sample_load` reported a live foreign load of **129.7 %** (`FAIL live foreign-load sample is a percentage`); 1.8 % when quiet. The per-process CPU accounting can exceed 100 % under load. Feeds T19 (`load-sampler-measure`).
- **T6 / `playground_integrity_selftest`:** after the full rebuild, ideas 02–06 report `BROKEN: binary build/bin/nosp_datagen.exe was rebuilt after the run` (sources changed on 2026-10-16, after those runs). The recorded verdicts of ideas 02–06 are no longer trusted by the integrity check until those ideas are re-run.
- **T6 / `examples_manifest_lint`:** stray `build/examples/nosp_splat_datagen.exe` in the flat root (left by idea 33's build), not in the manifest.
- **T6 / `examples_manifest_deterministic`:** NOT a project failure. The -j8 suite was launched without the vcvars environment, so its scratch configure could not find `rc.exe`. Rerun solo inside vcvars64: Passed (94.9 s). Run CTest from a vcvars shell.

## Phase 2: other open entries (goal set 2026-10-28)

Same protocol as `.agents/parallel_prompt.md`: Haiku workers on disjoint files, fable 5.1 medium audit, central MSVC (+ MinGW where relevant) build and tests by this session. Entries this session decided without the owner carry `[ambigious] [need revision]` and are left unticked.

| Batch | Entries | Result |
|---|---|---|
| 2 | bench-out-build-dir, model-hot-reload-flaky-under-load, bench-tests-collected, preflight-collect-sampler, vendor-docs-reconcile, utf8-hard-leg, model1-yaml-seeds-comment, panel-text-fitting-table-stale, camera-quaternion-golden-toolchain, ci-cmake-labels; ambiguous: e09-fixture-does-not-learn (rays 64), hybrid-loss-default-scale-ambiguity (c_best) | audit REVISE (windows.h NOGDI/NOUSER) then PASS; hot reload 10/10; quaternion passes on MinGW 14.2; pytest 19 + 37 green |
| 3 | headroom gates ×3, meshchunk-slab-signed-zero, icosphere-generator-consolidation, view-parameter-predictor-ort-path-untested; ambiguous: neural-degenerate-root-silent-noop, onnx-export-hash (+decide), integrity-relink gap 1, decide-selftest-saturation-timeout, ctest-python-version-mismatch; open: gpu-timer-residual-checks | audit PASS; headroom verdict −1.30 % UNMET (production config); ONNX script vs import hash identical; ideas 02–06 re-run (FAIL as before) so the integrity selftest passes again |
| 4 | strict-warning-vendored-header-noise, msvc-mingw-demo-compile-verification, e09-docs-run-dir, legacy-report-exporter-unbuilt (moot); ambiguous: e07 ties, e08 wording, e06 depth column, shell-red-at-start-pause, example-keys-docs-stale, bench-no-cull-double-draw | audit REVISE (3 UI fit defects) then fixed; full non-perf suite 247/249 → 249/249 after removing a stale artifact and fixing tick consistency; headroom evidence republished |
| 5 (decisions) | ambiguous: decide-jitter-label-policy, k-seed-label-averaging-adoption, decide-idea17-mean-eta-gate, sequence-neural-index-entries, model1-cost-gate, model1-tie-aware-criterion, e07-free-oriented-contains-axis, e05-plane-fixed-by-design, release-preset-compiler-unpinned, model1-single-distance-out-of-range, e07-camera-tilted-family, example-shell-open-questions Q1/Q2/Q4/Q5; ticked: commit-gpu-timer-and-preflight-work, commit-visual-confirmation-work (already committed) | decisions recorded with reasons; no code |
| 6 (process) | ambiguous: concurrent-agent-collisions (isolation rule), agent-shell-backslash-halving, subagent-writes-outside-its-brief, concurrent-unattributed-writes-to-backlog; note: headroom-compression-roundtrip-overhead (harness-side) | 'AGENT WORKFLOW RULES' added to `.agents/parallel_prompt.md` |
| 7 | split-temporal-stabilizer (3/4 subs), nosp-neural-index (parity test, repartition timing, PrepareBackendForView), critical-path-graph-regeneration (script + generated block in todo.md), headroom-cost-basis-audit (cost-source trace doc) | audit PASS / minor REVISE fixed; 10 affected CTests pass; `critical-path.mjs --check` OK |
| 8 | nosp-neural-index harness registration (E12 5th backend NOSPNeural + PrepareBackendForView outside the timed window; CMake sources added), critical-path drift CTest `todo_critical_path_drift_lint`, critical-path-graph-regeneration ticked | full non-perf suite 250/250 after fixing a missing CMake source and a stale VERIFY expectation |
| 9 | split-temporal-stabilizer `rebuild-budget` (E10 narration line for stabilizer telemetry) | E10 + stabilizer CTests pass; parent open only for its offline cost measurement (a run) |
| 10 | stale-entry sweep (20 big entries: none done; state notes + 4 contradicting [x] mirrors flagged); prediction-cache Done-when test; instanced-renderer 100k + visible-count tests; shared-frustum-extractor matrix path + `frustum_extractor` CTest | 7 affected CTests pass; parents left open with exact remaining parts |
| 11 | raylib-instanced-renderer (real-backend visible-count test), unit-test-framework (`scripts/run_tests.ps1`/`.bat`), placeholder-elimination-guard (`placeholder_guard_lint` ratchet), onnx-exporter-validator (100-sample torch-vs-ORT parity test) | all pass; verified through the new run_tests script |
| 10-11 audit | fable: 5 PASS, 2 REVISE (frustum comment honesty; placeholder lint scope + allowlist reason) | fixed; placeholder_guard_lint + frustum_extractor pass |
| 12-13 | placeholder-guard self-tests (+ CTest `placeholder_guard_selftest`); Model 2 exporters on opset 17 (32 pytest pass); shared-frustum-extractor DONE: survey found 14 copies, 13 of 14 migrated to MakeFrustumFromCamera (+1 new call site), ⭐ zero-view-direction reject-all bug removed | full correctness suite 253/253 incl. byte-exact shot parity |

### New finding (2026-10-28, batch 13 MinGW check)

- **`nosp_view_depth_ab` does not build with MinGW g++ 14.2 + `-Werror`:** `src/spatial/PathRaySet.cpp` triggers `-Werror=free-nonheap-object` inside `<bits/new_allocator.h>` ("'operator delete' called on pointer with nonzero offset"). Pre-existing (the file was not touched today); likely a GCC 14 false positive on an inlined std::vector path. MSVC builds it clean. Needs a backlog entry and a look at the allocation pattern in PathRaySet.cpp.
- The batch-13 migration itself left three unused helpers in `tests/spatial/test_pca_oriented_index.cpp` that only GCC -Werror caught (MSVC did not); removed, MinGW build of all nine migrated targets now passes.
| 14 | inference-cache-interface seam (InferenceCache + NoOp + Populated + PredictionCache adapter; CTest `inference_cache`), core-geometry-math Stage 1 (nosp::math Geometry.hpp, 240k bit-exact parity checks; CTest `geometry`) | both pass on MSVC and MinGW; owner questions recorded (in-band miss policy, box-area rule) |
| 15 | inference-cache-interface controller wiring (ambiguous: infer on any non-hit, no re-insert of offline hits); core-geometry-math Stage 2 (24 call sites migrated, bit-identical) | 255/255 MSVC, MinGW targets pass; fable audit PASS + 4 doc/telemetry fixes |
| 16 | oriented-bsp-builder Stage 1 (ambiguous: d drives the split, Bsp mode refused; CTest `oriented_bsp_builder`: 1000-case fuzz, determinism, oracle parity, zero alloc; run sub-entry for the 100k fuzz added); core-geometry-math TraversalKernel slab / triangle now forward to nosp::math (bit-identical) | MSVC + MinGW pass; fable audit PASS (signed-zero completeness fixed); playground ideas 02-06 re-run again because nosp_datagen was rebuilt |
| 16b | verification after the ideas 02-06 re-run (all exit 4 = normal FAIL verdict) | playground_integrity_selftest Passed; full correctness suite 256/256 (MSVC) |
| 17 | tracker mirror sync (25 todo.md + 3 .agents/todo.md children ticked from todo_spatial_splitting.md; 2 stale texts fixed); namespace-list (AGENTS.md: nosp::math, math/ row, new tests/ section); Win32 pattern doc verified; compile-smoke (cmake/HeaderSmoke.cmake, 161 one-header TUs, collision guard); rule9 lint follows flow imports into tools/ (9 grandfathered, shrink-only; the two named proxy-cost functions are NOT caught -> entry stays open); ideas 16/17 reports moved under _output (ambiguous: the old committed reports/ files are kept) | MSVC full build + MinGW header smoke clean; fable audit: 2 PASS, 3 minor REVISE, all applied; tick baseline 63 -> 52; suite 255/256 then 256/256 after the baseline shrink |
| 18 | cmake-target-architecture: nosp_core STATIC library (7 glob-recompiling executables now link it; ambiguous: global include dirs kept, subset test targets still compile their own copies), cmake/ThirdParty.cmake nosp::{octree,bvh,spatial_hash,indexicon} SYSTEM, raylib pinned to debc1f6, warning-policy + tools-targets verified; GCC -Werror fix in BenchmarkMain (deprecated const DoNotOptimize); root hygiene lint + allowlist (ambiguous: .dsh, PDF, audits, doc, notebooks, knowledge-graph.md, committed Testing/), test_onnx_validation.py moved to tools/training/scratch; nosp_datagen --config / --key=value + PATH.config.json replay (CTest datagen_config_replay byte-identical; ambiguous: no Config.hpp / BenchmarkConfig); scripts/ restructured into build, setup, run, dashboard, ml + root wrappers | MSVC full build + 256/256 (before the replay test), MinGW full build 1824 steps; fable audit: 4 PASS, 1 REVISE (scripts/build/ was gitignored -> fixed), minor doc fixes applied; finding: datagen --seed only reaches provenance; ideas 02-06 re-run again (datagen rebuilt) |
| 19 | tracker verification: unit-test-framework (test-layout, alloc-guard-utility + its Done-when snippet, script-integration ticked; ambiguous: gtest-fetch not adopted, golden-fixture-loader not built), scripts-specialization-scaffolding (directory-skeleton + #pragma once ticked; ambiguous: SpatialSplit stays axis-only), test-suite-load-flakiness (timing-budget-robustness verified, not-run-diagnosis closed as not reproduced; ambiguous: no build/bin fixture; 🔥 induced-load-rerun added) | fable audit PASS (one CTest-name imprecision fixed) |
| 20 | header batch: one CRC-32 utility `nosp/math/Crc32.hpp` replacing 7 copies (bit-identical: verbatim-HEAD parity test, datagen dataset sha unchanged e0bbea26); Frustum / FrustumPlane moved to `nosp/math/Frustum.hpp` with using-declarations in nosp::spatial, render code off SpatialIndex.hpp; model_hot_reload load-window widening | MSVC + MinGW full builds clean; fable audit: all PASS, 5 cosmetic fixes applied; full suite 257/259 before fixes (integrity selftest = expected until the 02-06 re-run; model_hot_reload = load flake, fixed, 5/5 repeat); ideas 02-06 re-run started once for batches 18-20 (the earlier batch-18 re-run was stopped after 02 + 03 because batch 20 would void it again) |
| 21 | tracker hygiene: validate-tracker re-run (stable; dead links 5 -> 1, orphaned plans 0, stats open 1014 / closed 1640 / withPlan 398), `.gitattributes` LF rule for the todo files, subcategory-sync measured (219 / 406 unmirrored) and deferred as ambiguous | no code built; tick + critical-path lints pass |
