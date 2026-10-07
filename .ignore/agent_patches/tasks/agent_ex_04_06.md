# Directive: pipeline-stage examples E04–E06

You are a senior C++20 / Raylib engineer. Your repository is
`C:\Users\silent\Github\NOSP-` on Windows. The shell is Windows PowerShell 5.1
(no `pwsh`); the compiler is MSYS2 UCRT64 g++ at `C:/msys64/ucrt64/bin/c++.exe`;
the CMake generator is Ninja.

## Your goal

Build pipeline-stage examples **E04, E05 and E06** as delay-stepped,
self-verifying architectural snapshots, per
`.ignore/implementation/plan_pipeline_stage_examples.md`, on top of the shared
framework from `.ignore/implementation/plan_example_step_player_framework.md`.

These three are the heart of the project: they make the splitting algorithm, the
forced tree build and the dataset collection loop visible and falsifiable. Each
must call the **real** production code path and check its own behaviour both on
screen and headlessly.

## Read these first, in order

1. `C:\Users\silent\Github\NOSP-\.ignore\implementation\plan_pipeline_stage_examples.md` — the authoritative catalogue; your rows are E04, E05, E06 in section 1.2.
2. The framework headers `C:\Users\silent\Github\NOSP-\include\nosp\render\example\*.hpp` and the worked model in `src/render/example/FrameworkSelftestExample.cpp`. **Read them; they are your API.**
3. `C:\Users\silent\Github\NOSP-\cmake\NospExamples.cmake` (frozen helper) and `cmake/examples/10_example_framework.cmake` (CMake shape to copy).
4. The real modules to drive — read the headers and call the actual functions:
   - `include/nosp/spatial/OptimalSliceEvaluator.hpp` — plane scoring (`scorePlane`-style API).
   - `include/nosp/spatial/MeshSplitter.hpp` — triangle classification and stats.
   - `include/nosp/spatial/SplitConstrainedBuilder.hpp` — the forced SAH-root build.
   - `include/nosp/spatial/TraversalKernel.hpp` — the instrumented traversal (box/triangle counters).
   - `include/nosp/spatial/BatchDataCollector.hpp` — `EvaluatePoseForDataset`, the record writer, provenance and CRC.
   - `include/nosp/spatial/BruteForceIndex.hpp` — the oracle for parity.
5. Existing real data you should cross-check against (do not invent formats; read the code that writes them):
   - `.ignore/benchmark_results/bunny_dataset_5000.nospds` — collected records, including `costVector`.
   - `.ignore/benchmark_results/m1_dataset_5000.nospds` and their `.provenance.json` files.

## Hard constraints

- **NEVER run a mutating git command** (`add`, `commit`, `push`, `checkout`, `branch`, `merge`, `rebase`, `reset`, `stash`, `clean`, `tag`, `pull`). `git status` / `git diff` are fine.
- All code comments, docs and test assertions in **English**.
- Production C++ only in `include/nosp/` and `src/`, namespace `nosp::render::example`.
- **Build only in `build-d/`**: `cmake -B build-d -S . -DNOSP_BUILD_BENCHMARKS=OFF`. Do **not** configure or build in `build/`, `build-b/`, `build-c/` or any other `build*` directory — other agents own those.
- If a configure fails inside a file you do not own, wait 30 seconds and retry: other agents are editing the repository concurrently.
- **No synthetic data, ever.** Bunny via `MeshAsset::LoadBunnyMesh()` or an explicit `--mesh`; a missing mesh is exit 2, never a fallback.
- **Never re-implement production logic.** E04's cost for candidate *k* must come from the same scorer the collector uses; E06's record must come from the same function `BatchDataCollector` uses. A private re-implementation is an explicit lint failure (`real_code_path_lint`).
- **Zero heap allocation per frame after warm-up** in the draw loop.

## Exclusive file ownership

Create and edit **only**:

- `src/examples/spatial_indexing/CandidateSweepExample.cpp`
- `src/examples/spatial_indexing/ForcedBuildTraverseExample.cpp`
- `src/examples/data_collection/CollectionLoopExample.cpp`
- `include/nosp/render/example/models/CandidateSweepModel.hpp`
- `include/nosp/render/example/models/ForcedBuildTraverseModel.hpp`
- `include/nosp/render/example/models/CollectionLoopModel.hpp`
- `src/render/example/models/CandidateSweepModel.cpp`
- `src/render/example/models/ForcedBuildTraverseModel.cpp`
- `src/render/example/models/CollectionLoopModel.cpp`
- `tests/render/examples/test_candidate_sweep_model.cpp`
- `tests/render/examples/test_forced_build_model.cpp`
- `tests/render/examples/test_collection_loop_model.cpp`
- `cmake/examples/21_e04_e06.cmake`

Do **not** edit `CMakeLists.txt`, `cmake/NospExamples.cmake`, the framework
headers/sources, `scripts/*`, `cmake/examples/1*.cmake`, `cmake/examples/20_*.cmake`
or `cmake/examples/2[2-9]_*.cmake`. Other agents own those.

## The three examples

### E04 — `nosp_ex_candidate_sweep`, category `Spatial Indexing`, ORDER `400`, EXAMPLE_ID `E04`

Pipeline piece: candidate scoring for **one** pose. Step level: **per candidate**.

What the user sees at each step: the candidate plane sliding through the bunny,
triangles coloured by which side they fall on, a flash when the guard rejects a
candidate (below the ~5 % balance threshold), the cost curve growing point by
point against the SAH reference line, and the current best candidate marked.

The split **families** from `split-family-registry` are not implemented yet: show
an "unavailable: split-family-registry" panel naming that entry, and draw no
substitute family in its place.

Live invariants (the same ones `--verify` evaluates):
- the candidate count matches what the real provider enumerates;
- a cost of `+∞` occurs **exactly** when the guard rejects — the two must agree at every step;
- when a dataset is supplied, every recomputed cost equals that pose's record `costVector[k]` **bit-for-bit**;
- the marked best candidate is the `argmin` of the costs computed so far.

The plan's HTP row `e04_cost_equals_dataset` requires this over 16 bunny poses:
every candidate cost equals the `.nospds` record. If you can load the real
dataset, do it; if the format makes that impractical in this session, say so
explicitly and report exactly how far you got rather than quietly weakening the check.

### E05 — `nosp_ex_forced_build_and_traverse`, category `Spatial Indexing`, ORDER `500`, EXAMPLE_ID `E05`

Pipeline piece: forced-root build + traversal. Two step levels:
(a) **per build level** — the root plane, the child boxes appearing, the near slot
highlighted, SAH expansion growing level by level;
(b) **per traversal step** of a chosen ray — box tests, near-first ordering, and
pruning against the closest hit so far.

Live invariants:
- the forced SAH-root partition reproduces the SAH cost **exactly**;
- for every forced node in the walkthrough, the **near child is the lower side on that node's axis** (this is the child-order contract the plan calls `e05_slot_contract_visible`);
- the closest hit found by traversal equals brute force;
- the box/triangle test counters are consistent with the nodes actually visited.

### E06 — `nosp_ex_collection_loop`, category `Data Collection`, ORDER `600`, EXAMPLE_ID `E06`

This **absorbs the planned `collection-flow-viewer` entry** — same example, and
your design is the one that entry asked for.

Pipeline piece: the full per-pose collection loop. Step levels: per pose across
the orbit, with sub-levels stepping through rays → SAH baseline → candidates →
record.

What the user sees: the record's fields filling in one at a time, appended to the
output with a running CRC; and in replay mode, reading an existing `.nospds` with
a **parity badge** per pose.

Live invariants:
- the live record `memcmp`-equals the record the real collector produces for the same pose (the plan's `e06_live_equals_collector`, 8 poses);
- pose reconstruction round-trips to within 1e-6;
- the running CRC at the end equals the file CRC.

## Registration

Register all three in `cmake/examples/21_e04_e06.cmake` through the frozen
`nosp_add_example()`, with the category, `ORDER` 400/500/600, `EXAMPLE_ID`
E04/E05/E06, `VERIFY`, and `LIBS nosp_example_framework raylib` plus the real
modules each model needs (list them explicitly — `src/render/example/` is
excluded from the core glob, so nothing is picked up implicitly). Also build your
three model unit-test executables there and register CTest entries named
`candidate_sweep_model`, `forced_build_model` and `collection_loop_model`.

## Verification you must perform and report

1. `cmake -B build-d -S . -DNOSP_BUILD_BENCHMARKS=OFF` configures cleanly and your fragment is picked up with no edit to `CMakeLists.txt`.
2. Your targets build with **zero new warnings**.
3. `ctest --test-dir build-d -R "candidate_sweep_model|forced_build_model|collection_loop_model" --output-on-failure` — all pass.
4. `ctest --test-dir build-d -R "smoke_nosp_ex_|verify_nosp_ex_" --output-on-failure` — all six pass.
5. Run each example's `--verify` from the repository root; paste the tail of each table.
6. **E04**: report the strongest cost-vs-dataset comparison you actually achieved, with the exact numbers or the exact reason you could not. Do not round a failure into a pass.
7. **E05**: report the SAH-root parity result as a fraction (e.g. "24/24 nodes") from a real run.
8. **E06**: report the `memcmp` result over the poses you compared.
9. Paste the `examples` rows your three examples add to `build-d/examples/examples_manifest.json`.

## Reporting

Finish with a summary beginning with the line `AGENT RESULT: agent_ex_04_06`,
then for each verification step the exact command and observed result. Name any
step that failed, paste the error, and say what you tried. An honest blocker is
far more useful than a claim of success. Also list your final model class names
and CMake target names.
