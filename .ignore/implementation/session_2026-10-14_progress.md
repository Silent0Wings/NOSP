# Session progress: 2026-10-14 (halted on the user's request, battery at 4 %)

Base commit `729d36d` plus uncommitted changes (no git commands were run that change anything). Every entry below links its plan or evidence; details live in the todo entries themselves.

## Closed (ticked with evidence)
- `cmake-glob-hygiene` (+ `glob-lacks-configure-depends`, `guard-covers-only-core-glob`, `benchmark-gui-demo-fragile-exclusion`): `cmake/NospEntryPointGuard.cmake`, explicit entry-point allowlist, 123-target sweep, lint.
- `train-model1-export-console-utf8`: cp1252 tests with a negative control.
- `onnx-test-dll-shadowing`: a run on the wrong DLL now shows as Skipped (exit 77); `nosp_register_onnx_test`; verified on a fresh tree.
- `partition-gizmo-vs-visualizer-name-collision`: role comments + lint.
- `reconfigure-triggers-full-rebuild`: a corrupt `.ninja_deps` was fixed with `ninja -t recompact`.
- `view-parameter-predictor-ort-path-untested`, `view-parameter-predictor-hot-path-allocates` (100 → 0 allocations per 100 calls).
- `heuristic-cache-validity-audit`: 6 Unbounded stale-state bugs fixed, each red→green.
- `metrics-collector-order-flake`: unreproducible (100 standalone + 10 full sweeps).
- `harness-heredoc-backslash-halving`, `render-demo-link-graph-latent-gap`, `geometry-pins-for-staleness-blind-spot`.
- `depth-sweep-cache-perf-recheck` (−24 % corrected to ≈3 %), `depth-sweep-latency-budget` (re-scoped to throughput).
- `scaling-guard-headroom-drift`: battery throttling, not code (snapshot probes back to 2026-10-07).

## Implemented, partly open
- `perf-budget-tests-serial`: 9 sites behind `--perf`, lint, formula budgets; open: 10-sweep proof on AC.
- `test-suite-load-flakiness`: code fixes + induced-load run; open: owner choice on the `playground_integrity_selftest` timeout.
- `orbit-repulsion-relaxation`: seed stability, spec, datagen spacing telemetry, Shells stats fix; open: provenance keys, e2e.
- `jitter-label-stability`: bunny study + K-seed mitigation; open: owner decision (master reopened).
- `cost-vector-degenerate-candidates-policy`: the loss no longer rewards degenerate spans; open: exploit measurement, retraining (AC).
- `mode-head-eval-split-unbalanced`: stratified split, per-class metrics, baseline; open: real-data report (AC).
- `view-depth-mode-label-skew`: balance table, docstring, decision, rule tests; open: the labeler-side C++ comment.

## Findings that change how numbers should be read
- ~~Every absolute timing taken 2026-10-14 was on battery (~3× throttled).~~ **Superseded 2026-10-15:** all timings were re-measured on AC (`perf-remeasure-on-ac-power`, closed). Not every 2026-10-14 figure was throttled, so treat the earlier absolutes as unverified and use the AC ones.
- ~~Not yet compiled: the comment in `OptimalSliceEvaluator.cpp`.~~ **Superseded 2026-10-15:** built on AC; `-LE perf` 147/147, `-L perf` all green, 10-sweep proof 9/10 (the one red fixed).
- A corrupt `.ninja_deps` can cause permanent full rebuilds; after any killed build run `ninja -C build -t recompact` (saved to memory).

## Owner questions (opened as entries in `todo.md`, section "Open questions for the owner (2026-10-14)")
See that section; each is one decision.

## Resumed 2026-10-15 on AC power
- Closed: `cost-vector-degenerate-candidates-policy` (retrained: no accuracy change; exploit latent in the default config; E[C]/C_best ≥ 1 on all 11,000 records), `mode-head-eval-split-unbalanced` (real-data report; header bug fixed), `view-depth-mode-label-skew` (C++ labeler comment, built), `perf-budget-tests-serial` (determinism proof 9/10; the red was a 10th, Python timing site, moved behind `--perf`), `perf-remeasure-on-ac-power`, `wallclock-lint-python-coverage`, `decide-collector-run-serial` (its "cost" was battery throttling: 95 s on AC).
- Corrected: not every 2026-10-14 timing was throttled (forced-split sweep 246 → 257 ms on AC), so the earlier absolutes are "unverified", not "uniformly 3×".
- Still open for the owner: jitter label policy / K-seed averaging, the selftest timeout under full saturation, the ONNX node-namespace metadata, the neural-index ordering.
- Also closed 2026-10-15: `eta-gate-conditioning` (conditioning table in every `nosp_eval` report; `--eta-flat-rel-tol`; fixture tests; bunny evidence: **on `bunny_dataset_5000` the model costs 1.0049-1.0071 × SAH vs the best constant cell's 1.00002 on every seed**, a ranking per-view mean eta had hidden). New owner question: `decide-idea17-mean-eta-gate`.
- Last full correctness sweep (AC): 147/147, 96 s.
- Also closed 2026-10-15: `example-pfa-counts-pinned-all` (all 13 examples pinned from measurement; the E01 "contradiction" was a `--verify` vs `--verify-all-levels` mode mismatch; a stale E10 n/a comment was corrected; mutation proof), and `invariant-not-applicable-status` (re-ticked: full suite incl. perf 153/153).
- Also closed 2026-10-15: `example-top-edge-garbled-label`. E12 declared 43 overlay rects into a 32-slot `overlays_` buffer. `RectSink` silently dropped the last 11, and the view drew the summary, the parity line and two BVH cells at (0,0). Per-view capacity constants are now in `OverlayLayout.hpp`, and `test_example_overlay_layout` holds every example's true count to its view's buffer (red 29 → green 0 of 21411 checks). Re-snapshot viewed clean. This also corrects the earlier `e12-backend-table-column-layout` snapshot claim: that frame was missing the BVH row and the summary lines.
- New entry: `candidate-sweep-model-unexplained-fail`. One failure in a full `-j8` suite with no captured output, not reproduced in 11 more executions. From now on, full suites run with `--output-on-failure`.
- `runtime-latency-zero-alloc-bridge`: `claim-verification-pass` done (plan §1.2.1). `stamp-wrap-test` done: T8 plus a `SetQueryGenerationForTest` hook on BVH and grid. A mutation proof showed the first draft was vacuous; fixed and re-proven. Full suite 147/147.
- `alloc-guard-first` done: the `zero_alloc_runtime_bridge` ratchet records the failing baseline (bridge inference 5 allocations per call, ONNX refit 7, stub refit 2, queries 0) and holds every seam to it.
- New entry: `neural-index-shot-parity-timeout-under-load`. One 120 s timeout in a full `-j8` suite; 2.95 s alone; next suite 148/148.
- `onnx-zeroalloc-binding-cache` done: bridge inference 5 -> 0 allocations per call, ONNX refit 7 -> 2; output parity bit-exact and mutation-proven; 148/148.
- `fixed-prediction-arrays` done; on the way I found and fixed stale logits carried across predictor calls (mutation-proven test). 148/148.
- `double-buffered-bvh-refit` done for allocations: warm refit 2 -> 0, including varying trees (mutation-proven). Every runtime seam the ratchet measures is now at 0 allocations per warm call. 148/148.
- `set-exact-parity`: test half done (grid/octree/BVH match the oracle as sets on 364 bunny-instance frusta). The doc half stays open: `BenchmarkGuiDemo.cpp:618/:864` depend on ascending order.
- `set-exact-parity` closed: the GUI demo compares sorted sets, and the interface doc says the order is unspecified. Gap: the GUI `--selftest` has no CTest (run by hand: parity OK).
- New CTest `benchmark_gui_demo_selftest` covers the GUI demo's set-parity self-test. Suite 149/149.
- `unordered-query-production` done: the O(N) emit sweep is removed from grid/octree/BVH and set parity holds. T8 was re-proven for the new failure mode, and one order-dependent test was found and fixed. 149/149. The latency comparison is deferred: the machine switched to battery mid-session, so that measurement was discarded.
- Owner Q (screenshot): E06's planar ray fan is a drawing-stride artifact (left image column only). New entry `e06-ray-fan-single-column`.
- `e06-ray-fan-single-column` fixed (8x8 sample; re-snapshot viewed). 149/149.
- `dispatch-debris-cleanup`: listed debris was already gone. Found that E06 recreated root `build-d/` on every run; it now writes `build/e06_live/` (verified; old `build-d/` quarantined in the scratchpad, not deleted). `build-mock-check/` awaits an owner decision.
- `neural-index-shot-parity-timeout-under-load`: the sibling smoke test also stalls, including solo (1/3), so it is not load contention. Diagnosis deferred to AC power.
- `dispatch-debris-cleanup` closed: build-mock-check/ and the build-d copy deleted at the owner's answer; 149/149.
- `refit-amortization-and-cooldown` done (cooldown, T_build telemetry, break-even helper; test 13). A third windowed demo stalled once (trajectory smoother, 1.34 s alone); the stall entry is widened to all windowed demos.
- `thread-safe-scratch-and-wrap` done for grid and BVH: per-thread `QueryScratch` and concurrency test T9. The shared path shows about 6100 BVH mismatches; the scratch path 0. Octree split out as `octree-query-scratch`.
- `octree-query-scratch` done: all three stamped backends now support per-thread scratch queries (T9: 0 mismatches; shared path about 6000).
- `robust-frustum-coherency` degenerate half done: before the fix, NaN boxes broke set parity on every backend and an infinite box made the grid throw. Now a NaN box is never visible, unplaceable boxes are exact-tested on every query, and hostile updates rebuild. 149/149. The speed half waits for AC power.
- `bunny-latency-rows`: benchmark cases added. The query frusta were narrowed after a smoke run showed no culling. Measurement waits for AC power. Also: the `FrustumExtractor` degenerate-frustum docs now match the negated plane test (all-zero planes still accept every FINITE box; suite 149/149 confirms).
- `benchmark-option-default-mismatch` closed. The alignment was mostly already in place. Fixed the stale `-EnableBenchmarks` callers in `run_benchmarks.*` (silently ignored by PowerShell) and extended the lint to catch undeclared switches; offline guard verified ON red / OFF green.
- `neural-index-center-proxy-classification` closed. Extent-aware `ClassifyViewDepthBox` added; the centre-proxy buffer was removed. Policy A failed the pre-set tightness gate (0.1997 vs 0.1915), so the owner chose centre-side straddlers. Parity 0/5120. Evidence: `neural_index_extent_classification.md`.
- `orbit-generator-reconciliation` Stage 3: the `OrbitTrajectory` great circle and helix are in, with tests (equal steps, monotone helix, pole-safe up, determinism; path vs sorted scatter 5.6 vs 56.7 deg). The memorisation validity flag is written. Open: the datagen `--path` flag and the demo `P` key.
- Orbit demo: the `T` key cycles scatter / great circle / helix (screenshots viewed). The datagen `--path` flag is blocked on the shared provenance-v3 key-set design.
- PAUSED 2026-10-15 at the owner's request. Resume index: `.ignore/implementation/session_2026-10-15_resume.md`. Last suite 151/151.
