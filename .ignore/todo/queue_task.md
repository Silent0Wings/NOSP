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

### New findings from the run queue

- **T6 / `hardware_preflight_selftest` under -j8:** the existing PowerShell `sample_load` reported a live foreign load of **129.7 %** (`FAIL live foreign-load sample is a percentage`); 1.8 % when quiet. The per-process CPU accounting can exceed 100 % under load. Feeds T19 (`load-sampler-measure`).
- **T6 / `playground_integrity_selftest`:** after the full rebuild, ideas 02–06 report `BROKEN: binary build/bin/nosp_datagen.exe was rebuilt after the run` (sources changed on 2026-10-16, after those runs). The recorded verdicts of ideas 02–06 are no longer trusted by the integrity check until those ideas are re-run.
- **T6 / `examples_manifest_lint`:** stray `build/examples/nosp_splat_datagen.exe` in the flat root (left by idea 33's build), not in the manifest.
- **T6 / `examples_manifest_deterministic`:** NOT a project failure. The -j8 suite was launched without the vcvars environment, so its scratch configure could not find `rc.exe`. Rerun solo inside vcvars64: Passed (94.9 s). Run CTest from a vcvars shell.
