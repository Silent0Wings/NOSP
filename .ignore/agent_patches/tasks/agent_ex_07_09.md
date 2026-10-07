# Directive: pipeline-stage examples E07–E09

You are a senior C++20 / Raylib engineer. Your repository is
`C:\Users\silent\Github\NOSP-` on Windows. The shell is Windows PowerShell 5.1
(no `pwsh`); the compiler is MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`;
the CMake generator is Ninja.

## Your goal

Build pipeline-stage examples **E07, E08 and E09** as delay-stepped,
self-verifying architectural snapshots, per
`.ignore/implementation/plan_pipeline_stage_examples.md`, on top of the shared
framework from `.ignore/implementation/plan_example_step_player_framework.md`.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_pipeline_stage_examples.md` — your rows are E07, E08, E09 in section 1.2, and section 1.3 lists what is honestly unavailable.
2. The framework headers `C:\Users\silent\Github\NOSP-\include\nosp\render\example\*.hpp` and the worked model `src/render/example/FrameworkSelftestExample.cpp`. **Read them; they are your API.**
3. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` (frozen helper) and `cmake/examples/10_example_framework.cmake` (CMake shape to copy).
4. Real modules and real data:
   - `include/nosp/spatial/HeadroomEvaluator.hpp` — the headroom audit.
   - `.ignore/benchmark_results/headroom_audit_bunny.csv` — the real audit output. **This is E08's ground truth.** Its header is `row,axis,t,n,non_finite,mean,median,p10,p90,beats_sah_pct,beats_sah_by1_pct` and its rows are `oracle`, `best_constant`, `spatial_median`, `random`.
   - `tools/training/runs/*/` — real training run directories. Each contains `config.yaml`, `manifest.json` and `summary.json`.
   - `assets/neural/` — contains only `nosp_model2_lut.onnx` and int8 variants; **`nosp_model1_general.onnx` does not exist**.

## Hard constraints

- **NEVER run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` / `git diff` are fine.
- All code comments, docs and test assertions in **English**.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- **Build only in `build-e/`**: `cmake -B build-e -S . -DNOSP_BUILD_BENCHMARKS=OFF`. Do **not** touch `build/`, `build-b/`, `build-c/`, `build-d/` — other agents own those.
- If a configure fails inside a file you do not own, wait 30 seconds and retry.
- **No synthetic data, ever.** No stand-ins, no invented numbers.
- **Never re-implement production logic**; call the real code.
- **Zero heap allocation per frame after warm-up.**

## Exclusive file ownership

Create and edit **only**:

- `src/examples/spatial_indexing/SplitGalleryExample.cpp`
- `src/examples/training_evaluation/HeadroomAuditExample.cpp`
- `src/examples/training_evaluation/TrainingReplayExample.cpp`
- `include/nosp/render/example/models/SplitGalleryModel.hpp`
- `include/nosp/render/example/models/HeadroomAuditModel.hpp`
- `include/nosp/render/example/models/TrainingReplayModel.hpp`
- `src/render/example/models/SplitGalleryModel.cpp`
- `src/render/example/models/HeadroomAuditModel.cpp`
- `src/render/example/models/TrainingReplayModel.cpp`
- `tests/render/examples/test_split_gallery_model.cpp`
- `tests/render/examples/test_headroom_audit_model.cpp`
- `tests/render/examples/test_training_replay_model.cpp`
- `cmake/examples/22_e07_e09.cmake`

Do **not** edit `CMakeLists.txt`, `cmake/NospExamples.cmake`, the framework
sources, `scripts/*`, or any other `cmake/examples/*.cmake`. Other agents own those.

## The three examples

### E07 — `nosp_ex_split_gallery`, category `Spatial Indexing`, ORDER `700`, EXAMPLE_ID `E07`

This **absorbs the planned `split-gallery-viewer` entry** — same example, and
your design is what that entry asked for.

Pipeline piece: split families side by side. Step levels: per pose, then per family.
What the user sees: small multiples per family, a ranking bar, a candidate
scrubber, a forward-slide panel.

**The `split-family-registry` feature has not landed**, so the families do not
exist yet. This example must therefore:
- render an **"unavailable: split-family-registry"** panel that names that backlog entry as the blocker;
- draw **no substitute family in its place** — no stand-in, no placeholder rows, no empty axes pretending to be data;
- still be a working, delay-stepped example that shows the *pose* stepping and whatever genuine axis/view-depth candidates the existing code does provide.

The plan makes this an explicit lint: `unavailable_not_substituted`. Verify that
slug is a real backlog entry (search `.ignore/todo/todo*.md`); if the real entry
has a different name, use the real one and say so.

### E08 — `nosp_ex_headroom_audit`, category `Training & Evaluation`, ORDER `800`, EXAMPLE_ID `E08`

Pipeline piece: the audit that runs **before** training. Step level: per view
(accumulating), and per distance shell where supported.

What the user sees: per-view bars comparing oracle / best constant / random
against SAH, running means, and a verdict line that updates as rows accumulate.

Live invariant — the plan's `e08_matches_audit_csv`: the final per-row means must
equal the real `nosp_headroom_audit` output for the same dataset to 1e-9. Read
`.ignore/benchmark_results/headroom_audit_bunny.csv` as the reference. If
reproducing the audit end-to-end is not practical here, say exactly which part you
compared and which part you could not, with numbers — never substitute a weaker
check while claiming the strong one.

### E09 — `nosp_ex_training_replay`, category `Training & Evaluation`, ORDER `900`, EXAMPLE_ID `E09`

Pipeline piece: training + export replay. Step levels: per epoch, then per
held-out view. What the user sees: loss/accuracy curves growing, predictions
against labels on the Lambert viewpoint radar, and a provenance MATCH badge
chaining dataset → run → ONNX.

**Important reality check you must handle honestly:** the plan refers to a run's
`metrics.csv`, but the run directories in this repository contain
`config.yaml`, `manifest.json` and `summary.json` — **there is no `metrics.csv`**.
So:
- read what actually exists and drive the replay from the real per-epoch data you find in those files;
- if there is genuinely no per-epoch series anywhere, render the per-epoch level as an explicit "unavailable: no per-epoch metrics in this run" state rather than fabricating a curve, and drive the example from the data that does exist;
- **state plainly in your report which source you actually read.**

Live invariants:
- the curve equals the real run data you loaded;
- the fingerprint chain reports MATCH for a bound run;
- an **unbound** run directory produces a **red** fingerprint invariant and makes `--verify` exit 1 (the plan's `e09_unbound_run_red`). Construct that case from real files, honestly — do not fake it by hard-coding a failure.

Make the run directory configurable (e.g. `--run-dir`) and default to the newest
run under `tools/training/runs/`.

## Registration

Register all three in `cmake/examples/22_e07_e09.cmake` via the frozen
`nosp_add_example()`, with category, `ORDER` 700/800/900, `EXAMPLE_ID` E07/E08/E09,
`VERIFY`, and explicit `LIBS` (including `nosp_example_framework raylib` and the
real modules each model needs). Register CTest entries named `split_gallery_model`,
`headroom_audit_model` and `training_replay_model`.

## Verification you must perform and report

1. `cmake -B build-e -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly; your fragment is picked up with no edit to `CMakeLists.txt`.
2. Builds with **zero new warnings**.
3. `ctest --test-dir build-e -R "split_gallery_model|headroom_audit_model|training_replay_model" --output-on-failure` — all pass.
4. `ctest --test-dir build-e -R "smoke_nosp_ex_|verify_nosp_ex_" --output-on-failure` — all six pass.
5. Run each example's `--verify` from the repository root; paste the tail of each table.
6. **E07**: prove the unavailable panel is shown and that no substitute family is drawn (`unavailable_not_substituted`). Report how you verified it.
7. **E08**: report the final per-row means your example computed next to the CSV values, and the maximum absolute difference.
8. **E09**: name the run directory you used and the exact files you parsed; report the MATCH/MISMATCH result, and paste the exit code and failing invariant name for the deliberately unbound run.
9. Paste the `examples` rows your three examples add to `build-e/examples/examples_manifest.json`.

## Reporting

Finish with a summary beginning with the line `AGENT RESULT: agent_ex_07_09`, then
for each verification step the exact command and observed result. Name every step
that failed, paste the error, and say what you tried. **Honesty about what could
not be verified is the most valuable thing you can report** — a claim of success
that the grader can falsify is far worse than a stated blocker. Also list your
final model class names and CMake target names.
